"""Case management, private image/Grad-CAM streaming, and clinician review routes."""

import math
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.deps import (
    get_authorized_case,
    get_current_user,
    get_storage_service,
    require_roles,
)
from app.models import Case, ClinicianReview, Prediction, User
from app.schemas import (
    CaseListResponse,
    CaseOut,
    CaseStatus,
    CaseUpdateRequest,
    ClinicianReviewOut,
    ClinicianReviewRequest,
    DRGrade,
    EyeSide,
    PredictionOut,
)
from app.services.audit import record_audit
from app.services.serializers import serialize_case, serialize_prediction
from app.services.storage import PrivateStorageService, StorageValidationError

router = APIRouter(prefix="/cases", tags=["cases"])

ALLOWED_STATUS_TRANSITIONS: dict[str, set[str]] = {
    "Pending": {"Pending", "In Progress", "Resolved"},
    "In Progress": {"In Progress", "Resolved"},
    "Resolved": {"Resolved"},
}


@router.get("", response_model=CaseListResponse)
def list_cases(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: CaseStatus | None = Query(default=None, alias="status"),
    eye_side: EyeSide | None = Query(default=None),
    grade: DRGrade | None = Query(default=None),
    q: str | None = Query(default=None, max_length=128),
    current_user: User = Depends(require_roles("doctor", "researcher", "admin")),
    db: Session = Depends(get_db),
) -> CaseListResponse:
    """List screening cases with pagination, filtering, search, and RBAC scoping."""
    query = db.query(Case).options(
        selectinload(Case.predictions),
        selectinload(Case.clinician_review),
    )

    if current_user.role == "doctor":
        query = query.filter(Case.doctor_id == current_user.id)

    if status_filter is not None:
        query = query.filter(Case.status == status_filter)
    if eye_side is not None:
        query = query.filter(Case.eye_side == eye_side)
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Case.patient_name.ilike(term),
                Case.patient_identifier.ilike(term),
            )
        )
    if grade is not None:
        query = query.filter(
            Case.predictions.any(Prediction.predicted_grade == grade)
        )

    total = query.count()
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    items = (
        query.order_by(Case.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return CaseListResponse(
        items=[serialize_case(c) for c in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/{case_id}", response_model=CaseOut)
def get_case(
    case_id: uuid.UUID,
    current_user: User = Depends(require_roles("doctor", "researcher", "admin")),
    db: Session = Depends(get_db),
) -> CaseOut:
    """Retrieve a single screening case with latest prediction and clinician review."""
    case = get_authorized_case(case_id, current_user, db, allow_researcher_read=True)
    return serialize_case(case)


@router.patch("/{case_id}", response_model=CaseOut)
def update_case(
    case_id: uuid.UUID,
    payload: CaseUpdateRequest,
    current_user: User = Depends(require_roles("doctor", "admin")),
    db: Session = Depends(get_db),
) -> CaseOut:
    """Update case metadata or transition status safely."""
    case = get_authorized_case(case_id, current_user, db, allow_researcher_read=False)

    if payload.status is not None:
        allowed = ALLOWED_STATUS_TRANSITIONS.get(case.status, set())
        if payload.status not in allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status transition from '{case.status}' to '{payload.status}'",
            )
        case.status = payload.status
        if payload.status == "Resolved" and case.resolved_at is None:
            case.resolved_at = datetime.now(timezone.utc)

    if payload.patient_identifier is not None:
        case.patient_identifier = payload.patient_identifier.strip()
    if payload.patient_name is not None:
        case.patient_name = payload.patient_name.strip()
    if payload.age is not None:
        case.age = payload.age
    if payload.gender is not None:
        case.gender = payload.gender
    if payload.eye_side is not None:
        case.eye_side = payload.eye_side

    record_audit(
        db,
        user_id=current_user.id,
        action="UPDATE_CASE",
        resource_type="case",
        resource_id=str(case.id),
    )
    db.commit()
    db.refresh(case)
    return serialize_case(case)


@router.put("/{case_id}/resolve", response_model=CaseOut)
def resolve_case(
    case_id: uuid.UUID,
    current_user: User = Depends(require_roles("doctor", "admin")),
    db: Session = Depends(get_db),
) -> CaseOut:
    """Mark a case as Resolved with a server-recorded timestamp."""
    case = get_authorized_case(case_id, current_user, db, allow_researcher_read=False)
    if case.status != "Resolved":
        case.status = "Resolved"
        case.resolved_at = datetime.now(timezone.utc)
        record_audit(
            db,
            user_id=current_user.id,
            action="RESOLVE_CASE",
            resource_type="case",
            resource_id=str(case.id),
        )
        db.commit()
        db.refresh(case)
    return serialize_case(case)


@router.get("/{case_id}/predictions", response_model=list[PredictionOut])
def get_case_predictions(
    case_id: uuid.UUID,
    current_user: User = Depends(require_roles("doctor", "researcher", "admin")),
    db: Session = Depends(get_db),
) -> list[PredictionOut]:
    """Retrieve all predictions recorded for a case (newest first)."""
    case = get_authorized_case(case_id, current_user, db, allow_researcher_read=True)
    ordered = sorted(case.predictions, key=lambda p: p.created_at, reverse=True)
    return [serialize_prediction(p) for p in ordered]


@router.put("/{case_id}/review", response_model=ClinicianReviewOut)
def submit_clinician_review(
    case_id: uuid.UUID,
    payload: ClinicianReviewRequest,
    current_user: User = Depends(require_roles("doctor", "admin")),
    db: Session = Depends(get_db),
) -> ClinicianReviewOut:
    """Record or update clinician assessment without altering original AI predictions."""
    case = get_authorized_case(case_id, current_user, db, allow_researcher_read=False)

    latest_pred = None
    if case.predictions:
        latest_pred = sorted(case.predictions, key=lambda p: p.created_at, reverse=True)[0]

    agrees_with_ai = (
        latest_pred is not None and latest_pred.predicted_grade == payload.clinician_grade
    )
    now = datetime.now(timezone.utc)

    review = db.query(ClinicianReview).filter(ClinicianReview.case_id == case.id).first()
    if review is None:
        review = ClinicianReview(
            case_id=case.id,
            reviewer_id=current_user.id,
            clinician_grade=payload.clinician_grade,
            agrees_with_ai=agrees_with_ai,
            clinical_notes=payload.clinical_notes.strip() if payload.clinical_notes else None,
            reviewed_at=now,
        )
        db.add(review)
    else:
        review.reviewer_id = current_user.id
        review.clinician_grade = payload.clinician_grade
        review.agrees_with_ai = agrees_with_ai
        review.clinical_notes = payload.clinical_notes.strip() if payload.clinical_notes else None
        review.reviewed_at = now

    if payload.resolve_case:
        case.status = "Resolved"
        case.resolved_at = case.resolved_at or now
    elif case.status == "Pending":
        case.status = "In Progress"

    record_audit(
        db,
        user_id=current_user.id,
        action="SUBMIT_REVIEW",
        resource_type="case",
        resource_id=str(case.id),
    )
    db.commit()
    db.refresh(review)
    return ClinicianReviewOut.model_validate(review)


@router.get("/{case_id}/image")
def download_case_image(
    case_id: uuid.UUID,
    current_user: User = Depends(require_roles("doctor", "researcher", "admin")),
    db: Session = Depends(get_db),
    storage: PrivateStorageService = Depends(get_storage_service),
) -> Response:
    """Stream the original private fundus image to an authorized user."""
    case = get_authorized_case(case_id, current_user, db, allow_researcher_read=True)
    try:
        path = storage.resolve_key(case.image_storage_key)
    except StorageValidationError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found") from exc

    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")

    record_audit(
        db,
        user_id=current_user.id,
        action="VIEW_IMAGE",
        resource_type="case",
        resource_id=str(case.id),
    )
    db.commit()

    return Response(
        content=path.read_bytes(),
        media_type=case.image_mime_type,
        headers={"Cache-Control": "private, no-store"},
    )


@router.get("/{case_id}/gradcam")
def download_case_gradcam(
    case_id: uuid.UUID,
    current_user: User = Depends(require_roles("doctor", "researcher", "admin")),
    db: Session = Depends(get_db),
    storage: PrivateStorageService = Depends(get_storage_service),
) -> Response:
    """Stream the latest Grad-CAM overlay PNG for an authorized user."""
    case = get_authorized_case(case_id, current_user, db, allow_researcher_read=True)
    if not case.predictions:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grad-CAM not available")

    latest_pred = sorted(case.predictions, key=lambda p: p.created_at, reverse=True)[0]
    if not latest_pred.gradcam_storage_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grad-CAM not available")

    try:
        path = storage.resolve_key(latest_pred.gradcam_storage_key)
    except StorageValidationError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grad-CAM not found") from exc

    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grad-CAM not found")

    record_audit(
        db,
        user_id=current_user.id,
        action="VIEW_GRADCAM",
        resource_type="prediction",
        resource_id=str(latest_pred.id),
    )
    db.commit()

    return Response(
        content=path.read_bytes(),
        media_type="image/png",
        headers={"Cache-Control": "private, no-store"},
    )
