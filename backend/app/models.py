"""PostgreSQL ORM models for Off-by-One 2.0 (6-table schema)."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """Authenticated platform users (clinicians, researchers, administrators)."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(50), nullable=False, default="doctor")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    cases: Mapped[list["Case"]] = relationship("Case", back_populates="doctor")
    reviews: Mapped[list["ClinicianReview"]] = relationship("ClinicianReview", back_populates="reviewer")
    reports: Mapped[list["Report"]] = relationship("Report", back_populates="generator")
    audit_logs: Mapped[list["AuditLog"]] = relationship("AuditLog", back_populates="user")


class Case(Base):
    """Patient retinal screening case."""

    __tablename__ = "cases"
    __table_args__ = (
        CheckConstraint("age >= 0 AND age <= 120", name="ck_cases_age_range"),
        CheckConstraint("gender IN ('M', 'F', 'O')", name="ck_cases_gender_valid"),
        CheckConstraint("status IN ('Pending', 'In Progress', 'Resolved')", name="ck_cases_status_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    doctor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    patient_identifier: Mapped[str] = mapped_column(String(128), nullable=False)
    patient_name: Mapped[str] = mapped_column(String(255), nullable=False)
    age: Mapped[int] = mapped_column(Integer, nullable=False)
    gender: Mapped[str] = mapped_column(String(16), nullable=False)
    eye_side: Mapped[str | None] = mapped_column(String(8), nullable=True, default="Unknown")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Pending")
    image_storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    image_mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    image_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    doctor: Mapped["User"] = relationship("User", back_populates="cases")
    predictions: Mapped[list["Prediction"]] = relationship(
        "Prediction", back_populates="case", cascade="all, delete-orphan"
    )
    clinician_review: Mapped["ClinicianReview | None"] = relationship(
        "ClinicianReview", back_populates="case", uselist=False, cascade="all, delete-orphan"
    )
    reports: Mapped[list["Report"]] = relationship(
        "Report", back_populates="case", cascade="all, delete-orphan"
    )


class Prediction(Base):
    """Deep learning inference output and Grad-CAM metadata."""

    __tablename__ = "predictions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), index=True, nullable=False
    )
    predicted_grade: Mapped[str] = mapped_column(String(32), nullable=False)
    output_type: Mapped[str] = mapped_column(String(32), nullable=False, default="categorical")
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    regression_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    probabilities_json: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), nullable=False
    )
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_gradable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    gradcam_storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    model_version: Mapped[str] = mapped_column(String(128), nullable=False)
    weights_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    inference_time_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    case: Mapped["Case"] = relationship("Case", back_populates="predictions")
    reports: Mapped[list["Report"]] = relationship("Report", back_populates="prediction")


class ClinicianReview(Base):
    """Clinician ground-truth grading and agreement tracking."""

    __tablename__ = "clinician_reviews"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    clinician_grade: Mapped[str] = mapped_column(String(32), nullable=False)
    agrees_with_ai: Mapped[bool] = mapped_column(Boolean, nullable=False)
    clinical_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    case: Mapped["Case"] = relationship("Case", back_populates="clinician_review")
    reviewer: Mapped["User"] = relationship("User", back_populates="reviews")


class Report(Base):
    """Generated PDF screening report metadata."""

    __tablename__ = "reports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), index=True, nullable=False
    )
    prediction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("predictions.id", ondelete="SET NULL"), nullable=True
    )
    report_storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    generated_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    case: Mapped["Case"] = relationship("Case", back_populates="reports")
    prediction: Mapped["Prediction | None"] = relationship("Prediction", back_populates="reports")
    generator: Mapped["User"] = relationship("User", back_populates="reports")


class AuditLog(Base):
    """Server-side audit trail for clinical and security actions."""

    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    user: Mapped["User | None"] = relationship("User", back_populates="audit_logs")


class RateLimitBucket(Base):
    """Shared atomic fixed-window rate-limit counters (SQLite & PostgreSQL)."""

    __tablename__ = "rate_limits"

    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    window_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class RevokedToken(Base):
    """Server-side JWT revocation blocklist storing SHA-256(jti) until token expiry."""

    __tablename__ = "revoked_tokens"

    jti_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    revoked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
