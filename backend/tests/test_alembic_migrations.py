"""Tests for Alembic upgrade and downgrade behavior preserving existing records."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from app.config import BACKEND_ROOT


def test_alembic_upgrade_and_downgrade_preserves_records(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    # 1. Upgrade to baseline 0001
    command.upgrade(cfg, "0001_initial_schema")

    engine = create_engine(db_url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, password_hash, name, role, is_active, created_at) "
                "VALUES ('11111111111111111111111111111111', 'a@b.com', 'hash', 'Dr A', 'doctor', 1, '2026-01-01T00:00:00Z')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO cases (id, doctor_id, patient_identifier, patient_name, age, gender, eye_side, status, image_storage_key, image_mime_type, image_sha256, created_at) "
                "VALUES ('22222222222222222222222222222222', '11111111111111111111111111111111', 'P1', 'Pat', 50, 'M', 'OD', 'Pending', 'uploads/x.png', 'image/png', 'abc', '2026-01-01T00:00:00Z')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO predictions (id, case_id, predicted_grade, confidence, probabilities_json, is_gradable, model_name, model_version, inference_time_ms, created_at) "
                "VALUES ('33333333333333333333333333333333', '22222222222222222222222222222222', 'Mild', 0.85, '{}', 1, 'efficientnet_b3', 'v1', 100, '2026-01-01T00:00:00Z')"
            )
        )

    # 2. Upgrade to head (0002)
    command.upgrade(cfg, "head")
    cols_after_up = {c["name"] for c in inspect(engine).get_columns("predictions")}
    assert "output_type" in cols_after_up
    assert "regression_score" in cols_after_up

    with engine.connect() as conn:
        row = conn.execute(text("SELECT predicted_grade, output_type, regression_score FROM predictions")).fetchone()
        assert row is not None
        assert row[0] == "Mild"
        assert row[1] == "categorical"
        assert row[2] is None

    # 3. Downgrade back to 0001
    command.downgrade(cfg, "0001_initial_schema")
    cols_after_down = {c["name"] for c in inspect(engine).get_columns("predictions")}
    assert "output_type" not in cols_after_down
    assert "regression_score" not in cols_after_down

    with engine.connect() as conn:
        row_down = conn.execute(text("SELECT predicted_grade FROM predictions")).fetchone()
        assert row_down is not None and row_down[0] == "Mild"

    # 4. Re-upgrade to head
    command.upgrade(cfg, "head")
    engine.dispose()
