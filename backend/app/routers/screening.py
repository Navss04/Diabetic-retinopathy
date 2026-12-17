"""Authenticated retinal fundus screening image upload route."""

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import get_storage_service, require_roles
from app.models import Case, User
from app.schemas import CaseOut, EyeSide, GenderType
from app.services.audit import record_audit
from app.services.rate_limit import enforce_rate_limit
from app.services.serializers import serialize_case
from app.services.storage import PrivateStorageService, StorageValidationError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/screening", tags=["screening"])


@router.post("/upload", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
async def upload_screening_image(
    file: UploadFile = File(...),
    patient_name: Annotated[str, Form(min_length=1, max_length=255)] = ...,
    age: Annotated[int, Form(ge=0, le=120)] = ...,
    gender: Annotated[GenderType, Form()] = ...,
    patient_identifier: Annotated[str | None, Form(max_length=128)] = None,
    eye_side: Annotated[EyeSide, Form()] = "Unknown",
    current_user: User = Depends(require_roles("doctor", "admin")),
    db: Session = Depends(get_db),
    storage: PrivateStorageService = Depends(get_storage_service),
) -> CaseOut:
    """Upload a retinal fundus image to private storage and create a Pending case."""
    settings = get_settings()
    enforce_rate_limit(
        db,
        key=f"upload:user:{current_user.id}",
        limit=settings.RATE_LIMIT_UPLOAD_MAX,
        window_seconds=settings.RATE_LIMIT_UPLOAD_WINDOW_SECONDS,
        detail="Too many screening upload requests. Please try again later.",
    )
    raw_bytes = await file.read()
    try:
        stored = storage.save_fundus_image(
            data=raw_bytes,
            original_filename=file.filename,
            declared_content_type=file.content_type,
        )
    except StorageValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    resolved_identifier = (
        patient_identifier.strip()
        if patient_identifier and patient_identifier.strip()
        else f"PAT-{uuid.uuid4().hex[:8].upper()}"
    )

    case = Case(
        doctor_id=current_user.id,
        patient_identifier=resolved_identifier,
        patient_name=patient_name.strip(),
        age=age,
        gender=gender,
        eye_side=eye_side,
        status="Pending",
        image_storage_key=stored.storage_key,
        image_mime_type=stored.mime_type,
        image_sha256=stored.sha256,
    )
    try:
        db.add(case)
        db.flush()
        record_audit(
            db,
            user_id=current_user.id,
            action="UPLOAD_CASE",
            resource_type="case",
            resource_id=str(case.id),
        )
        db.commit()
        db.refresh(case)
    except Exception:
        db.rollback()
        storage.delete_key(stored.storage_key)
        raise

    logger.info("Created screening case=%s by user=%s", case.id, current_user.id)
    return serialize_case(case)
