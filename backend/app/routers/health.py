"""Health and system readiness endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import check_db_connection, get_db
from app.schemas import HealthResponse
from app.services.inference import DRInferenceService

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Report backend, database, and ML model availability honestly."""
    db_ok = check_db_connection(db)
    settings = get_settings()
    service = DRInferenceService(
        weights_path=settings.MODEL_WEIGHTS_PATH,
        device=settings.MODEL_DEVICE,
        model_backend=settings.MODEL_BACKEND,
        expected_sha256=settings.MODEL_EXPECTED_SHA256,
    )
    model_status = "available" if service.is_available else "unavailable"
    message = (
        f"DR model loaded ({service.model_version})."
        if service.is_available
        else f"DR inference unavailable: {service.unavailable_reason}"
    )
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        database="connected" if db_ok else "unavailable",
        model_status=model_status,
        message=message,
    )
