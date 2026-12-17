"""DR inference endpoint wired to DRInferenceService (no mock fallback)."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import (
    get_authorized_case,
    get_inference_service,
    get_storage_service,
    require_roles,
)
from app.models import Prediction, User
from app.schemas import PredictionOut, PredictRequest
from app.services.audit import record_audit
from app.services.inference import DRInferenceService, ModelUnavailableError
from app.services.rate_limit import enforce_rate_limit
from app.services.serializers import serialize_prediction
from app.services.storage import PrivateStorageService, StorageValidationError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/predict", tags=["prediction"])


@router.post("", response_model=PredictionOut, status_code=status.HTTP_201_CREATED)
def run_prediction(
    payload: PredictRequest,
    current_user: User = Depends(require_roles("doctor", "admin")),
    db: Session = Depends(get_db),
    storage: PrivateStorageService = Depends(get_storage_service),
    inference_service: DRInferenceService = Depends(get_inference_service),
) -> PredictionOut:
    """Run EfficientNetB3 DR inference and optional Grad-CAM on an existing case."""
    settings = get_settings()
    enforce_rate_limit(
        db,
        key=f"predict:user:{current_user.id}",
        limit=settings.RATE_LIMIT_PREDICT_MAX,
        window_seconds=settings.RATE_LIMIT_PREDICT_WINDOW_SECONDS,
        detail="Too many prediction requests. Please try again later.",
    )
    case = get_authorized_case(payload.case_id, current_user, db, allow_researcher_read=False)

    if not inference_service.is_available:
        record_audit(
            db,
            user_id=current_user.id,
            action="PREDICTION_FAILED",
            resource_type="case",
            resource_id=str(case.id),
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"DR inference unavailable: {inference_service.unavailable_reason}",
        )

    try:
        image_path = storage.resolve_key(case.image_storage_key)
    except StorageValidationError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case image not found") from exc

    if not image_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case image not found")

    try:
        result = inference_service.predict_from_bytes(
            image_bytes=image_path.read_bytes(),
            generate_gradcam=payload.generate_gradcam,
        )
    except ModelUnavailableError as exc:
        record_audit(
            db,
            user_id=current_user.id,
            action="PREDICTION_FAILED",
            resource_type="case",
            resource_id=str(case.id),
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ValueError as exc:
        record_audit(
            db,
            user_id=current_user.id,
            action="PREDICTION_FAILED",
            resource_type="case",
            resource_id=str(case.id),
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Unable to process retinal image for inference",
        ) from exc

    prediction = Prediction(
        case_id=case.id,
        predicted_grade=result.predicted_grade,
        output_type=result.output_type,
        confidence=result.confidence,
        regression_score=result.regression_score,
        probabilities_json=result.probabilities,
        quality_score=result.quality.quality_score,
        is_gradable=result.quality.is_gradable,
        gradcam_storage_key=result.gradcam_storage_key,
        model_name=result.model_name,
        model_version=result.model_version,
        weights_sha256=result.weights_sha256,
        inference_time_ms=result.inference_time_ms,
    )
    db.add(prediction)
    if case.status == "Pending":
        case.status = "In Progress"

    db.flush()
    record_audit(
        db,
        user_id=current_user.id,
        action="RUN_PREDICTION",
        resource_type="prediction",
        resource_id=str(prediction.id),
    )
    db.commit()
    db.refresh(prediction)

    logger.info(
        "Prediction saved id=%s case=%s grade=%s model=%s",
        prediction.id,
        case.id,
        prediction.predicted_grade,
        prediction.model_version,
    )
    return serialize_prediction(prediction)
