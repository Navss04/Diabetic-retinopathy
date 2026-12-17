"""Dialect-portable database, constraint, rate-limit, and revocation tests (SQLite + PostgreSQL)."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models import AuditLog, Case, ClinicianReview, Prediction, Report, User
from app.security import hash_password
from app.services.rate_limit import consume_rate_limit
from app.services.token_revocation import is_token_revoked, revoke_token


def test_schema_constraints_cascades_json_and_indexes(db_session: Session) -> None:
    """Verify UUID, JSON/JSONB, unique, check, FK RESTRICT/CASCADE/SET NULL, and indexes."""
    inspector = inspect(db_session.bind)
    expected_indexes = {
        "users": {"ix_users_email"},
        "cases": {"ix_cases_doctor_id"},
        "predictions": {"ix_predictions_case_id"},
        "reports": {"ix_reports_case_id"},
        "rate_limits": {"ix_rate_limits_expires_at"},
        "revoked_tokens": {"ix_revoked_tokens_expires_at"},
    }
    for table, required in expected_indexes.items():
        actual = {idx["name"] for idx in inspector.get_indexes(table)}
        assert required.issubset(actual), f"Missing indexes on {table}: {required - actual}"

    doc = User(
        email="pg_doc@example.com",
        password_hash=hash_password("StrongPass123!"),
        name="PG Doc",
        role="doctor",
    )
    reviewer = User(
        email="pg_rev@example.com",
        password_hash=hash_password("StrongPass123!"),
        name="PG Reviewer",
        role="admin",
    )
    db_session.add_all([doc, reviewer])
    db_session.commit()

    # Unique email constraint + rollback
    dup = User(
        email="pg_doc@example.com",
        password_hash=hash_password("StrongPass123!"),
        name="Dup",
        role="doctor",
    )
    db_session.add(dup)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    case = Case(
        doctor_id=doc.id,
        patient_identifier="PG-PAT-1",
        patient_name="PG Patient",
        age=52,
        gender="M",
        eye_side="OD",
        status="Pending",
        image_storage_key="uploads/pg.png",
        image_mime_type="image/png",
        image_sha256="a" * 64,
    )
    db_session.add(case)
    db_session.flush()
    assert isinstance(case.id, uuid.UUID)

    probs = {"None": 0.1, "Mild": 0.2, "Moderate": 0.5, "Severe": 0.15, "Proliferative": 0.05}
    pred = Prediction(
        case_id=case.id,
        predicted_grade="Moderate",
        output_type="categorical",
        confidence=0.5,
        probabilities_json=probs,
        is_gradable=True,
        model_name="efficientnet_b3",
        model_version="v1",
        inference_time_ms=95,
    )
    db_session.add(pred)
    db_session.flush()

    review = ClinicianReview(
        case_id=case.id,
        reviewer_id=reviewer.id,
        clinician_grade="Moderate",
        agrees_with_ai=True,
    )
    report = Report(
        case_id=case.id,
        prediction_id=pred.id,
        report_storage_key="reports/pg.pdf",
        generated_by=reviewer.id,
    )
    audit = AuditLog(
        user_id=reviewer.id,
        action="GENERATE_REPORT",
        resource_type="report",
        resource_id=str(case.id),
    )
    db_session.add_all([review, report, audit])
    db_session.commit()

    # JSON / JSONB round-trip
    db_session.expire_all()
    loaded_pred = db_session.query(Prediction).filter(Prediction.id == pred.id).one()
    assert loaded_pred.probabilities_json == probs

    # SET NULL on Report.prediction_id when Prediction is deleted
    db_session.delete(pred)
    db_session.commit()
    db_session.refresh(report)
    assert report.prediction_id is None

    # RESTRICT on User -> Case
    db_session.delete(doc)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # CASCADE on Case -> ClinicianReview & Report
    db_session.delete(case)
    db_session.commit()
    assert db_session.query(ClinicianReview).count() == 0
    assert db_session.query(Report).count() == 0

    # SET NULL on AuditLog.user_id when User is deleted
    db_session.delete(reviewer)
    db_session.commit()
    refreshed_audit = db_session.query(AuditLog).one()
    assert refreshed_audit.user_id is None


def test_concurrent_rate_limit_upsert_on_active_dialect(db_session: Session) -> None:
    """Verify atomic UPSERT + RETURNING under concurrent threads on the active DB."""
    bind = db_session.get_bind()
    SessionMaker = sessionmaker(bind=bind, autocommit=False, autoflush=False, class_=Session)

    def _hit(_i: int) -> bool:
        s = SessionMaker()
        try:
            allowed, _ = consume_rate_limit(s, key="dialect:concurrent", limit=5, window_seconds=60)
            return allowed
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_hit, range(12)))

    assert results.count(True) == 5
    assert results.count(False) == 7


def test_revocation_expired_cleanup_on_active_dialect(db_session: Session) -> None:
    """Verify expired revocation rows are pruned while active revocations remain."""
    now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=timezone.utc)
    revoke_token(
        db_session,
        jti="expired-jti-1",
        expires_at=now - timedelta(minutes=5),
        now=now - timedelta(minutes=10),
    )
    revoke_token(
        db_session,
        jti="active-jti-2",
        expires_at=now + timedelta(hours=1),
        now=now,
    )

    assert not is_token_revoked(db_session, jti="expired-jti-1")
    assert is_token_revoked(db_session, jti="active-jti-2")
    remaining = db_session.execute(text("SELECT COUNT(*) FROM revoked_tokens")).scalar()
    assert remaining == 1
