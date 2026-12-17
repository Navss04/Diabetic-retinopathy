"""Authentication and user management routes."""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import (
    bearer_scheme,
    get_current_user,
    require_roles,
    validate_token_and_load_user,
)
from app.models import AuditLog, User
from app.schemas import LoginRequest, RegisterUserRequest, TokenResponse, UserOut
from app.security import create_access_token, hash_password, verify_password
from app.services.rate_limit import (
    enforce_rate_limit,
    extract_client_ip,
    hash_account_identifier,
)
from app.services.token_revocation import revoke_token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(request: Request, payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate user with email and password and issue a JWT."""
    settings = get_settings()
    normalized_email = payload.email.lower().strip()
    client_ip = extract_client_ip(request)
    enforce_rate_limit(
        db,
        key=f"login:ip:{client_ip}",
        limit=settings.RATE_LIMIT_LOGIN_IP_MAX,
        window_seconds=settings.RATE_LIMIT_LOGIN_IP_WINDOW_SECONDS,
        detail="Too many login attempts. Please try again later.",
    )
    enforce_rate_limit(
        db,
        key=f"login:acct:{hash_account_identifier(normalized_email)}",
        limit=settings.RATE_LIMIT_LOGIN_ACCOUNT_MAX,
        window_seconds=settings.RATE_LIMIT_LOGIN_ACCOUNT_WINDOW_SECONDS,
        detail="Too many login attempts. Please try again later.",
    )

    user = db.query(User).filter(User.email == normalized_email).first()

    if user is None or not verify_password(payload.password, user.password_hash):
        logger.warning("Failed login attempt for email=%s", normalized_email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled",
        )

    token = create_access_token(subject=str(user.id), role=user.role)
    db.add(
        AuditLog(
            user_id=user.id,
            action="LOGIN",
            resource_type="user",
            resource_id=str(user.id),
        )
    )
    db.commit()
    logger.info("User logged in: id=%s role=%s", user.id, user.role)

    return TokenResponse(
        access_token=token,
        expires_in=settings.JWT_EXPIRE_MINUTES * 60,
        user=UserOut.model_validate(user),
    )


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    """Return the currently authenticated user's profile."""
    return UserOut.model_validate(current_user)


@router.post("/logout")
def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    """Revoke the current JWT server-side (idempotent)."""
    user, payload = validate_token_and_load_user(credentials, db, check_revoked=False)
    exp_dt = datetime.fromtimestamp(float(payload["exp"]), tz=timezone.utc)
    revoke_token(db, jti=str(payload["jti"]), expires_at=exp_dt)
    db.add(
        AuditLog(
            user_id=user.id,
            action="LOGOUT",
            resource_type="user",
            resource_id=str(user.id),
        )
    )
    db.commit()
    logger.info("User logged out: id=%s", user.id)
    return {"success": True}


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register_user(
    payload: RegisterUserRequest,
    admin_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> UserOut:
    """Create a new user account (admin role required)."""
    settings = get_settings()
    enforce_rate_limit(
        db,
        key=f"register:user:{admin_user.id}",
        limit=settings.RATE_LIMIT_REGISTER_MAX,
        window_seconds=settings.RATE_LIMIT_REGISTER_WINDOW_SECONDS,
        detail="Too many user registration requests. Please try again later.",
    )
    normalized_email = payload.email.lower().strip()
    if db.query(User).filter(User.email == normalized_email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists",
        )

    new_user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        name=payload.name.strip(),
        role=payload.role,
        is_active=True,
    )
    db.add(new_user)
    db.flush()
    db.add(
        AuditLog(
            user_id=admin_user.id,
            action="CREATE_USER",
            resource_type="user",
            resource_id=str(new_user.id),
        )
    )
    db.commit()
    db.refresh(new_user)
    logger.info("Admin %s created user %s (%s)", admin_user.id, new_user.id, new_user.role)
    return UserOut.model_validate(new_user)
