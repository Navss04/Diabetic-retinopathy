"""Consistent ORM-to-schema serializers (never expose private storage paths)."""

from app.models import Case, ClinicianReview, Prediction, Report
from app.schemas import CaseOut, ClinicianReviewOut, PredictionOut, ReportOut


def serialize_prediction(pred: Prediction) -> PredictionOut:
    return PredictionOut(
        id=pred.id,
        case_id=pred.case_id,
        predicted_grade=pred.predicted_grade,
        output_type=pred.output_type,
        confidence=pred.confidence,
        regression_score=pred.regression_score,
        probabilities_json=pred.probabilities_json,
        quality_score=pred.quality_score,
        is_gradable=pred.is_gradable,
        has_gradcam=bool(pred.gradcam_storage_key),
        model_name=pred.model_name,
        model_version=pred.model_version,
        weights_sha256=pred.weights_sha256,
        inference_time_ms=pred.inference_time_ms,
        created_at=pred.created_at,
    )


def serialize_case(case: Case) -> CaseOut:
    latest_pred = None
    if case.predictions:
        ordered = sorted(case.predictions, key=lambda p: p.created_at, reverse=True)
        latest_pred = serialize_prediction(ordered[0])

    review_out = (
        ClinicianReviewOut.model_validate(case.clinician_review)
        if case.clinician_review is not None
        else None
    )

    return CaseOut(
        id=case.id,
        doctor_id=case.doctor_id,
        patient_identifier=case.patient_identifier,
        patient_name=case.patient_name,
        age=case.age,
        gender=case.gender,
        eye_side=case.eye_side,
        status=case.status,
        image_mime_type=case.image_mime_type,
        image_sha256=case.image_sha256,
        created_at=case.created_at,
        resolved_at=case.resolved_at,
        latest_prediction=latest_pred,
        clinician_review=review_out,
    )


def serialize_report(report: Report) -> ReportOut:
    return ReportOut(
        id=report.id,
        case_id=report.case_id,
        prediction_id=report.prediction_id,
        generated_by=report.generated_by,
        generated_at=report.generated_at,
        download_url=f"/reports/{report.id}/download",
    )
