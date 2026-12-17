"""PDF report generation, listing, and authorized download routes."""

import math
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import get_authorized_case, get_storage_service, require_roles
from app.models import Case, Report, User
from app.schemas import ReportGenerateRequest, ReportListResponse, ReportOut
from app.services.audit import record_audit
from app.services.rate_limit import enforce_rate_limit
from app.services.report_pdf import generate_case_report_pdf
from app.services.serializers import serialize_report
from app.services.storage import PrivateStorageService, StorageValidationError

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post("/generate", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
def generate_report(
    payload: ReportGenerateRequest,
    current_user: User = Depends(require_roles("doctor", "admin")),
    db: Session = Depends(get_db),
    storage: PrivateStorageService = Depends(get_storage_service),
) -> ReportOut:
    """Generate a PDF screening report in private storage for an authorized case."""
    settings = get_settings()
    enforce_rate_limit(
        db,
        key=f"report:user:{current_user.id}",
        limit=settings.RATE_LIMIT_REPORT_MAX,
        window_seconds=settings.RATE_LIMIT_REPORT_WINDOW_SECONDS,
        detail="Too many PDF report generation requests. Please try again later.",
    )
    case = get_authorized_case(payload.case_id, current_user, db, allow_researcher_read=False)

    latest_pred = None
    if case.predictions:
        latest_pred = sorted(case.predictions, key=lambda p: p.created_at, reverse=True)[0]

    report_key = generate_case_report_pdf(
        case=case,
        prediction=latest_pred,
        review=case.clinician_review,
        storage=storage,
        generated_by_name=current_user.name,
    )

    report = Report(
        case_id=case.id,
        prediction_id=latest_pred.id if latest_pred else None,
        report_storage_key=report_key,
        generated_by=current_user.id,
    )
    try:
        db.add(report)
        db.flush()
        record_audit(
            db,
            user_id=current_user.id,
            action="GENERATE_REPORT",
            resource_type="report",
            resource_id=str(report.id),
        )
        db.commit()
        db.refresh(report)
    except Exception:
        db.rollback()
        storage.delete_key(report_key)
        raise

    return serialize_report(report)


@router.get("", response_model=ReportListResponse)
def list_reports(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    case_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(require_roles("doctor", "researcher", "admin")),
    db: Session = Depends(get_db),
) -> ReportListResponse:
    """List generated reports scoped to the authenticated user's permissions."""
    query = db.query(Report).join(Case, Report.case_id == Case.id)
    if current_user.role == "doctor":
        query = query.filter(Case.doctor_id == current_user.id)
    if case_id is not None:
        query = query.filter(Report.case_id == case_id)

    total = query.count()
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    items = (
        query.order_by(Report.generated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return ReportListResponse(
        items=[serialize_report(r) for r in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/{report_id}/download")
def download_report(
    report_id: uuid.UUID,
    current_user: User = Depends(require_roles("doctor", "researcher", "admin")),
    db: Session = Depends(get_db),
    storage: PrivateStorageService = Depends(get_storage_service),
) -> Response:
    """Stream a generated PDF report to an authorized user."""
    report = db.query(Report).filter(Report.id == report_id).first()
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")

    get_authorized_case(report.case_id, current_user, db, allow_researcher_read=True)

    try:
        path = storage.resolve_key(report.report_storage_key)
    except StorageValidationError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report file not found") from exc

    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report file not found")

    record_audit(
        db,
        user_id=current_user.id,
        action="DOWNLOAD_REPORT",
        resource_type="report",
        resource_id=str(report.id),
    )
    db.commit()

    return Response(
        content=path.read_bytes(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="DR_Report_{report.case_id}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )
