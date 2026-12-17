"""Phase 7 negative/error-path tests: invalid images, missing/corrupt checkpoints, auth, DB errors."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_inference_service, get_storage_service
from app.main import app
from app.models import User
from app.services.drdetect_adapter import DRDETECT_BEST_CKPT_SHA256
from app.services.inference import DRInferenceService
from app.services.storage import PrivateStorageService


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_invalid_image_corrupted_checkpoint_and_db_error_handling(
    client: TestClient, seeded_users: dict[str, User], tmp_path: Path
) -> None:
    storage = PrivateStorageService(base_dir=tmp_path / "storage")
    corrupt_ckpt = tmp_path / "corrupt.ckpt"
    corrupt_ckpt.write_bytes(b"corrupt-bytes")
    corrupt_svc = DRInferenceService(
        weights_path=corrupt_ckpt,
        model_backend="drdetect_b0_regression",
        expected_sha256=DRDETECT_BEST_CKPT_SHA256,
        storage=storage,
    )
    app.dependency_overrides[get_storage_service] = lambda: storage
    app.dependency_overrides[get_inference_service] = lambda: corrupt_svc

    token = _login(client, "doctor@test.local", "DoctorPass123!")

    # 1. Invalid image upload -> 400
    bad_up = client.post(
        "/screening/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("bad.png", b"not-a-valid-png", "image/png")},
        data={"patient_name": "Invalid Img", "age": "45", "gender": "M"},
    )
    assert bad_up.status_code == 400

    # 2. Fake PNG header with corrupt pixel body -> upload passes magic bytes, predict fails cleanly
    fake_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRcorruptdata"
    up_ok = client.post(
        "/screening/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("corrupt_body.png", fake_png, "image/png")},
        data={"patient_name": "Corrupt Body", "age": "45", "gender": "M"},
    )
    assert up_ok.status_code == 201
    case_id = up_ok.json()["id"]

    # Corrupted checkpoint -> 503
    pred_corrupt = client.post(
        "/predict",
        headers={"Authorization": f"Bearer {token}"},
        json={"case_id": case_id},
    )
    assert pred_corrupt.status_code == 503

    # 3. Simulated DB error returns 500 without leaking internal exception details
    def broken_db():
        raise OperationalError("SELECT 1", {}, Exception("db down"))

    app.dependency_overrides[get_db] = broken_db
    with TestClient(app, raise_server_exceptions=False) as err_client:
        err_res = err_client.get("/cases", headers={"Authorization": f"Bearer {token}"})
        assert err_res.status_code == 500
        assert err_res.json() == {"detail": "Internal server error"}
