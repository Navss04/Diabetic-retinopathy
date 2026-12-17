"""Pydantic v2 request and response schemas."""

import re
import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

UserRole = Literal["doctor", "researcher", "admin"]
CaseStatus = Literal["Pending", "In Progress", "Resolved"]
GenderType = Literal["M", "F", "O"]
EyeSide = Literal["OD", "OS", "Unknown"]
DRGrade = Literal["None", "Mild", "Moderate", "Severe", "Proliferative"]

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_email(value: str) -> str:
    cleaned = value.strip().lower()
    if not _EMAIL_RE.match(cleaned):
        raise ValueError("Invalid email address format")
    return cleaned


AppEmail = Annotated[str, AfterValidator(_validate_email)]


class LoginRequest(BaseModel):
    email: AppEmail
    password: str = Field(min_length=1, max_length=256)


class RegisterUserRequest(BaseModel):
    email: AppEmail
    password: str = Field(min_length=8, max_length=256)
    name: str = Field(min_length=1, max_length=255)
    role: UserRole = "doctor"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    name: str
    role: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 60 * 60 * 24 * 7
    user: UserOut


class HealthResponse(BaseModel):
    status: str
    database: str
    model_status: str
    message: str


class PredictionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    predicted_grade: str
    output_type: str = "categorical"
    confidence: float
    regression_score: float | None = None
    probabilities_json: dict[str, float]
    quality_score: float | None
    is_gradable: bool
    has_gradcam: bool
    model_name: str
    model_version: str
    weights_sha256: str | None
    inference_time_ms: int
    created_at: datetime


class PredictRequest(BaseModel):
    case_id: uuid.UUID
    generate_gradcam: bool = True


class ClinicianReviewRequest(BaseModel):
    clinician_grade: DRGrade
    clinical_notes: str | None = Field(default=None, max_length=4000)
    resolve_case: bool = False


class ClinicianReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    reviewer_id: uuid.UUID
    clinician_grade: str
    agrees_with_ai: bool
    clinical_notes: str | None
    reviewed_at: datetime


class CaseUpdateRequest(BaseModel):
    patient_identifier: str | None = Field(default=None, min_length=1, max_length=128)
    patient_name: str | None = Field(default=None, min_length=1, max_length=255)
    age: int | None = Field(default=None, ge=0, le=120)
    gender: GenderType | None = None
    eye_side: EyeSide | None = None
    status: CaseStatus | None = None


class CaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    doctor_id: uuid.UUID
    patient_identifier: str
    patient_name: str
    age: int
    gender: str
    eye_side: str | None
    status: str
    image_mime_type: str
    image_sha256: str
    created_at: datetime
    resolved_at: datetime | None
    latest_prediction: PredictionOut | None = None
    clinician_review: ClinicianReviewOut | None = None


class CaseListResponse(BaseModel):
    items: list[CaseOut]
    total: int
    page: int
    page_size: int
    total_pages: int


class ReportGenerateRequest(BaseModel):
    case_id: uuid.UUID


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    prediction_id: uuid.UUID | None
    generated_by: uuid.UUID
    generated_at: datetime
    download_url: str


class ReportListResponse(BaseModel):
    items: list[ReportOut]
    total: int
    page: int
    page_size: int
    total_pages: int
