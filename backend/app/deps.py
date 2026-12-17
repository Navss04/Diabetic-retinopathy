"""FastAPI dependencies for authentication, RBAC, storage, inference, and case access."""

import logging
import uuid
from collections.abc import Callable
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Case, User
from app.security import decode_access_token
from app.services.inference import DRInferenceService
from app.services.storage import PrivateStorageService
from app.services.token_revocation import is_token_revoked

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)


def validate_token_and_load_user(
    credentials: HTTPAuthorizationCredentials | None,
    db: Session,
    *,
    check_revoked: bool = True,
) -> tuple[User, dict]:
    """Validate Bearer JWT signature, expiry, required claims, optional revocation, and active user."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(str(payload.get("sub")))
        jti = payload.get("jti")
        exp = payload.get("exp")
        if not isinstance(jti, str) or not jti.strip() or not isinstance(exp, (int, float)):
            raise ValueError("Missing required token claims")
    except (jwt.PyJWTError, ValueError) as exc:
        logger.warning("Rejected invalid JWT token: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if check_revoked and is_token_revoked(db, jti=jti):
        logger.warning("Rejected revoked JWT token for user=%s", user_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has been revoked",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or does not exist",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user, payload


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Validate Bearer JWT (including revocation) and return the active authenticated User."""
    user, _ = validate_token_and_load_user(credentials, db, check_revoked=True)
    return user


def require_roles(*allowed_roles: str) -> Callable[[User], User]:
    """Dependency factory enforcing role-based access control."""

    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            logger.warning(
                "Authorization denied for user=%s role=%s required=%s",
                current_user.id,
                current_user.role,
                allowed_roles,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this operation",
            )
        return current_user

    return role_checker


@lru_cache(maxsize=1)
def get_storage_service() -> PrivateStorageService:
    """Return shared PrivateStorageService instance."""
    return PrivateStorageService()


@lru_cache(maxsize=1)
def get_inference_service() -> DRInferenceService:
    """Return shared DRInferenceService instance."""
    settings = get_settings()
    return DRInferenceService(
        weights_path=settings.MODEL_WEIGHTS_PATH,
        device=settings.MODEL_DEVICE,
        storage=get_storage_service(),
        model_backend=settings.MODEL_BACKEND,
        expected_sha256=settings.MODEL_EXPECTED_SHA256,
    )


def get_authorized_case(
    case_id: uuid.UUID,
    current_user: User,
    db: Session,
    allow_researcher_read: bool = False,
) -> Case:
    """Load a case and enforce ownership/RBAC to prevent IDOR."""
    case = db.query(Case).filter(Case.id == case_id).first()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")

    if current_user.role == "admin":
        return case
    if allow_researcher_read and current_user.role == "researcher":
        return case
    if case.doctor_id == current_user.id:
        return case

    logger.warning(
        "IDOR blocked: user=%s role=%s attempted access to case=%s",
        current_user.id,
        current_user.role,
        case_id,
    )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to access this case",
    )
