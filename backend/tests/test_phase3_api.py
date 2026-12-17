"""Integration tests for Phase 3 Case, Screening, Predict, Review, and PDF Report APIs."""

from pathlib import Path

import cv2
import numpy as np
import torch
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.deps import get_inference_service, get_storage_service
from app.main import app
from app.models import AuditLog, User
from app.security import hash_password
from app.services.inference import DRInferenceService
from app.services.model_arch import DR_CLASSES, NUM_DR_CLASSES, build_efficientnet_b3
from app.services.preprocessing import PreprocessingConfig
from app.services.storage import PrivateStorageService


def _make_png_bytes() -> bytes:
    img = np.zeros((160, 160, 3), dtype=np.uint8)
    cv2.circle(img, (80, 80), 60, (40, 85, 175), -1)
    cv2.line(img, (40, 80), (120, 90), (20, 25, 100), 3)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def _login(client: TestClient, email: str, password: str) -> str:
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_screening_upload_case_crud_idor_and_unavailable_predict(
    client: TestClient, seeded_users: dict[str, User], db_session: Session, tmp_path: Path
) -> None:
    storage = PrivateStorageService(base_dir=tmp_path / "storage")
    unavailable_inf = DRInferenceService(weights_path=None, storage=storage)
    app.dependency_overrides[get_storage_service] = lambda: storage
    app.dependency_overrides[get_inference_service] = lambda: unavailable_inf

    # Add a second doctor and a researcher
    other_doc = User(
        email="doctor2@test.local",
        password_hash=hash_password("Doctor2Pass123!"),
        name="Other Doctor",
        role="doctor",
        is_active=True,
    )
    researcher = User(
        email="researcher@test.local",
        password_hash=hash_password("ResearchPass123!"),
        name="Researcher User",
        role="researcher",
        is_active=True,
    )
    db_session.add_all([other_doc, researcher])
    db_session.commit()

    doc_token = _login(client, "doctor@test.local", "DoctorPass123!")
    doc2_token = _login(client, "doctor2@test.local", "Doctor2Pass123!")
    res_token = _login(client, "researcher@test.local", "ResearchPass123!")

    # Unauthenticated upload rejected
    assert client.post("/screening/upload").status_code == 401

    # Spoofed magic bytes rejected
    bad_upload = client.post(
        "/screening/upload",
        headers={"Authorization": f"Bearer {doc_token}"},
        files={"file": ("fake.png", b"not-a-png-file-at-all", "image/png")},
        data={"patient_name": "Alice", "age": "50", "gender": "F"},
    )
    assert bad_upload.status_code == 400

    # Valid upload succeeds and does not leak private storage_key
    png_bytes = _make_png_bytes()
    upload_res = client.post(
        "/screening/upload",
        headers={"Authorization": f"Bearer {doc_token}"},
        files={"file": ("retina.png", png_bytes, "image/png")},
        data={"patient_name": "Alice Test", "age": "50", "gender": "F", "eye_side": "OD"},
    )
    assert upload_res.status_code == 201
    case_data = upload_res.json()
    case_id = case_data["id"]
    assert "image_storage_key" not in case_data
    assert case_data["status"] == "Pending"
    assert case_data["eye_side"] == "OD"

    # Pagination & search
    list_res = client.get("/cases?q=Alice&page=1&page_size=10", headers={"Authorization": f"Bearer {doc_token}"})
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1

    # IDOR check: doctor2 cannot view or download doctor1's case or image
    assert client.get(f"/cases/{case_id}", headers={"Authorization": f"Bearer {doc2_token}"}).status_code == 403
    assert client.get(f"/cases/{case_id}/image", headers={"Authorization": f"Bearer {doc2_token}"}).status_code == 403

    # Researcher can read case, but cannot mutate/predict/review
    assert client.get(f"/cases/{case_id}", headers={"Authorization": f"Bearer {res_token}"}).status_code == 200
    assert client.post("/predict", headers={"Authorization": f"Bearer {res_token}"}, json={"case_id": case_id}).status_code == 403

    # Owner can view private image
    img_res = client.get(f"/cases/{case_id}/image", headers={"Authorization": f"Bearer {doc_token}"})
    assert img_res.status_code == 200
    assert img_res.content == png_bytes

    # Unavailable model returns 503 and records PREDICTION_FAILED (never fake predictions)
    pred_fail = client.post(
        "/predict",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"case_id": case_id},
    )
    assert pred_fail.status_code == 503
    failed_logs = db_session.query(AuditLog).filter(AuditLog.action == "PREDICTION_FAILED").all()
    assert len(failed_logs) == 1


def test_full_predict_review_pdf_and_resolve_workflow(
    client: TestClient, seeded_users: dict[str, User], db_session: Session, tmp_path: Path
) -> None:
    storage = PrivateStorageService(base_dir=tmp_path / "storage")

    # Build a completed test checkpoint in tmp_path (test-only)
    ckpt_path = tmp_path / "test_dr.pt"
    model = build_efficientnet_b3(num_classes=NUM_DR_CLASSES, pretrained_backbone=False)
    torch.save(
        {
            "model_name": "efficientnet_b3",
            "model_version": "test-phase3-v1",
            "num_classes": NUM_DR_CLASSES,
            "class_names": list(DR_CLASSES),
            "trained_on_dr": True,
            "training_completed": True,
            "is_calibrated": False,
            "state_dict": model.state_dict(),
            "preprocessing_config": PreprocessingConfig(target_size=300, enhancement="clahe").to_dict(),
        },
        ckpt_path,
    )
    inf_service = DRInferenceService(weights_path=ckpt_path, device="cpu", storage=storage)
    app.dependency_overrides[get_storage_service] = lambda: storage
    app.dependency_overrides[get_inference_service] = lambda: inf_service

    doc_token = _login(client, "doctor@test.local", "DoctorPass123!")
    png_bytes = _make_png_bytes()

    # 1. Upload case
    up = client.post(
        "/screening/upload",
        headers={"Authorization": f"Bearer {doc_token}"},
        files={"file": ("eye.png", png_bytes, "image/png")},
        data={"patient_name": "Bob Patient", "age": "62", "gender": "M", "eye_side": "OS"},
    )
    assert up.status_code == 201
    case_id = up.json()["id"]

    # 2. Run prediction
    pred_res = client.post(
        "/predict",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"case_id": case_id, "generate_gradcam": True},
    )
    assert pred_res.status_code == 201
    pred_data = pred_res.json()
    assert pred_data["predicted_grade"] in DR_CLASSES
    assert set(pred_data["probabilities_json"].keys()) == set(DR_CLASSES)
    assert pred_data["has_gradcam"] is True
    assert pred_data["model_version"] == "test-phase3-v1"
    assert "gradcam_storage_key" not in pred_data

    # 3. Stream Grad-CAM
    cam_res = client.get(f"/cases/{case_id}/gradcam", headers={"Authorization": f"Bearer {doc_token}"})
    assert cam_res.status_code == 200
    assert cam_res.headers["content-type"] == "image/png"

    # 4. Submit clinician review (preserving original prediction)
    rev_res = client.put(
        f"/cases/{case_id}/review",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={
            "clinician_grade": "Moderate",
            "clinical_notes": "Clinician assessment recorded.",
            "resolve_case": False,
        },
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["clinician_grade"] == "Moderate"
    assert rev_res.json()["agrees_with_ai"] == (pred_data["predicted_grade"] == "Moderate")

    # Original prediction remains intact
    preds_list = client.get(f"/cases/{case_id}/predictions", headers={"Authorization": f"Bearer {doc_token}"})
    assert preds_list.status_code == 200
    assert len(preds_list.json()) == 1
    assert preds_list.json()[0]["predicted_grade"] == pred_data["predicted_grade"]

    # 5. Generate & download PDF report
    rep_res = client.post(
        "/reports/generate",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"case_id": case_id},
    )
    assert rep_res.status_code == 201
    report_id = rep_res.json()["id"]
    assert "report_storage_key" not in rep_res.json()

    rep_list = client.get("/reports", headers={"Authorization": f"Bearer {doc_token}"})
    assert rep_list.status_code == 200
    assert rep_list.json()["total"] == 1

    dl_res = client.get(f"/reports/{report_id}/download", headers={"Authorization": f"Bearer {doc_token}"})
    assert dl_res.status_code == 200
    assert dl_res.headers["content-type"] == "application/pdf"
    assert dl_res.content[:5] == b"%PDF-"

    # 6. Resolve case and verify invalid backward transition
    res_case = client.put(f"/cases/{case_id}/resolve", headers={"Authorization": f"Bearer {doc_token}"})
    assert res_case.status_code == 200
    assert res_case.json()["status"] == "Resolved"
    assert res_case.json()["resolved_at"] is not None

    bad_transition = client.patch(
        f"/cases/{case_id}",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={"status": "Pending"},
    )
    assert bad_transition.status_code == 400

    # 7. Verify audit log actions recorded
    actions = {row.action for row in db_session.query(AuditLog).all()}
    for expected in (
        "LOGIN",
        "UPLOAD_CASE",
        "RUN_PREDICTION",
        "VIEW_GRADCAM",
        "SUBMIT_REVIEW",
        "GENERATE_REPORT",
        "DOWNLOAD_REPORT",
        "RESOLVE_CASE",
    ):
        assert expected in actions
