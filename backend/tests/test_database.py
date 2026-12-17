"""Tests for the 6-table database schema, constraints, and seeding."""

from pathlib import Path

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.database import Base, build_engine
from app.models import AuditLog, Case, ClinicianReview, Prediction, Report, User
from app.scripts.init_db import seed_initial_users
from app.security import hash_password


def test_all_six_tables_exist(db_session: Session) -> None:
    inspector = inspect(db_session.bind)
    tables = set(inspector.get_table_names())
    expected = {
        "users",
        "cases",
        "predictions",
        "clinician_reviews",
        "reports",
        "audit_logs",
    }
    assert expected.issubset(tables)


def test_case_and_relational_records_persist(db_session: Session) -> None:
    doctor = User(
        email="doc@example.com",
        password_hash=hash_password("StrongPass123!"),
        name="Dr. Retina",
        role="doctor",
    )
    db_session.add(doctor)
    db_session.flush()

    case = Case(
        doctor_id=doctor.id,
        patient_identifier="PAT-001",
        patient_name="Patient Zero",
        age=54,
        gender="M",
        eye_side="OD",
        status="Pending",
        image_storage_key="uploads/sample.png",
        image_mime_type="image/png",
        image_sha256="a" * 64,
    )
    db_session.add(case)
    db_session.flush()

    prediction = Prediction(
        case_id=case.id,
        predicted_grade="Moderate",
        confidence=0.88,
        probabilities_json={"None": 0.02, "Mild": 0.05, "Moderate": 0.88, "Severe": 0.04, "Proliferative": 0.01},
        quality_score=0.91,
        is_gradable=True,
        gradcam_storage_key="gradcam/sample.png",
        model_name="efficientnet_b3",
        model_version="v0-test",
        inference_time_ms=120,
    )
    db_session.add(prediction)
    db_session.flush()

    review = ClinicianReview(
        case_id=case.id,
        reviewer_id=doctor.id,
        clinician_grade="Moderate",
        agrees_with_ai=True,
        clinical_notes="Confirmed microaneurysms.",
    )
    report = Report(
        case_id=case.id,
        prediction_id=prediction.id,
        report_storage_key="reports/sample.pdf",
        generated_by=doctor.id,
    )
    audit = AuditLog(
        user_id=doctor.id,
        action="UPLOAD_CASE",
        resource_type="case",
        resource_id=str(case.id),
    )
    db_session.add_all([review, report, audit])
    db_session.commit()

    assert db_session.query(Case).count() == 1
    assert db_session.query(Prediction).count() == 1
    assert db_session.query(ClinicianReview).count() == 1
    assert db_session.query(Report).count() == 1
    assert db_session.query(AuditLog).count() == 1


def test_case_check_constraints_reject_invalid_age(db_session: Session) -> None:
    doctor = User(
        email="doc2@example.com",
        password_hash=hash_password("StrongPass123!"),
        name="Dr. Constraint",
        role="doctor",
    )
    db_session.add(doctor)
    db_session.flush()

    invalid_case = Case(
        doctor_id=doctor.id,
        patient_identifier="PAT-BAD",
        patient_name="Invalid Age",
        age=150,
        gender="F",
        status="Pending",
        image_storage_key="uploads/bad.png",
        image_mime_type="image/png",
        image_sha256="b" * 64,
    )
    db_session.add(invalid_case)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_seed_initial_users_is_configurable_and_idempotent(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INITIAL_ADMIN_EMAIL", "seed_admin@offbyone.local")
    monkeypatch.setenv("INITIAL_ADMIN_PASSWORD", "SeedAdmin123!")
    monkeypatch.setenv("INITIAL_DOCTOR_EMAIL", "seed_doc@offbyone.local")
    monkeypatch.setenv("INITIAL_DOCTOR_PASSWORD", "SeedDoc123!")
    get_settings.cache_clear()

    try:
        first = seed_initial_users(db_session)
        assert first["seed_admin@offbyone.local"] == "created"
        assert first["seed_doc@offbyone.local"] == "created"

        second = seed_initial_users(db_session)
        assert second["seed_admin@offbyone.local"] == "existing"
        assert second["seed_doc@offbyone.local"] == "existing"
    finally:
        get_settings.cache_clear()


def test_build_engine_enforces_sqlite_foreign_keys_and_cascades(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{(tmp_path / 'fk_check.db').as_posix()}")
    Base.metadata.create_all(bind=engine)
    SessionMaker = sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session)

    with engine.connect() as conn:
        assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1

    db = SessionMaker()
    try:
        doc = User(
            email="fk_doc@example.com",
            password_hash=hash_password("StrongPass123!"),
            name="FK Doc",
            role="doctor",
        )
        auditor = User(
            email="fk_auditor@example.com",
            password_hash=hash_password("StrongPass123!"),
            name="FK Auditor",
            role="admin",
        )
        db.add_all([doc, auditor])
        db.flush()

        case = Case(
            doctor_id=doc.id,
            patient_identifier="PAT-FK-1",
            patient_name="FK Patient",
            age=45,
            gender="F",
            eye_side="OS",
            status="Pending",
            image_storage_key="uploads/fk.png",
            image_mime_type="image/png",
            image_sha256="c" * 64,
        )
        db.add(case)
        db.flush()

        pred = Prediction(
            case_id=case.id,
            predicted_grade="None",
            output_type="ordinal_regression",
            confidence=0.0,
            regression_score=0.12,
            probabilities_json={},
            is_gradable=True,
            model_name="drdetect_efficientnet_b0",
            model_version="drdetect-b0-v1",
            weights_sha256="d" * 64,
            inference_time_ms=120,
        )
        log = AuditLog(
            user_id=auditor.id,
            action="LOGIN",
            resource_type="user",
            resource_id=str(auditor.id),
        )
        db.add_all([pred, log])
        db.commit()

        # RESTRICT: deleting doc who owns a case must fail and roll back cleanly
        db.delete(doc)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # CASCADE: deleting case must cascade-delete its predictions
        db.delete(case)
        db.commit()
        assert db.query(Prediction).count() == 0

        # SET NULL: deleting auditor must preserve AuditLog with user_id=None
        db.delete(auditor)
        db.commit()
        refreshed_log = db.query(AuditLog).first()
        assert refreshed_log is not None
        assert refreshed_log.user_id is None
    finally:
        db.close()
        engine.dispose()
