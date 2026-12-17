"""Tests for drdetect EfficientNet-B0 adapter, 512x512 preprocessing, SHA-256 verification, and production JWT validation."""

from pathlib import Path

import cv2
import numpy as np
import pytest
from pydantic import ValidationError

from app.config import BACKEND_ROOT, DEV_INSECURE_JWT_SECRET, Settings
from app.services.drdetect_adapter import (
    DRDETECT_BEST_CKPT_SHA256,
    decode_ordinal_regression,
)
from app.services.inference import DRInferenceService, ModelUnavailableError
from app.services.model_arch import DR_CLASSES
from app.services.preprocessing import preprocess_drdetect_bgr
from app.services.storage import PrivateStorageService


def _make_synthetic_png_bytes(width: int = 200, height: int = 160) -> bytes:
    img = np.zeros((height, width, 3), dtype=np.uint8)
    cv2.circle(img, (width // 2, height // 2), 60, (45, 90, 185), -1)
    cv2.line(img, (width // 2 - 30, height // 2), (width // 2 + 30, height // 2 + 12), (20, 25, 110), 3)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def test_preprocess_drdetect_produces_512x512_tensor() -> None:
    bgr = np.zeros((240, 320, 3), dtype=np.uint8)
    cv2.circle(bgr, (160, 120), 80, (50, 90, 180), -1)
    rgb, tensor = preprocess_drdetect_bgr(bgr, target_size=512)
    assert rgb.shape == (512, 512, 3)
    assert tensor.shape == (3, 512, 512)


def test_ordinal_regression_decoding_thresholds() -> None:
    # Below 0.5 -> Grade 0 ('None' / No DR)
    assert decode_ordinal_regression(-0.25) == ("None", -0.25)
    assert decode_ordinal_regression(0.0) == ("None", 0.0)
    assert decode_ordinal_regression(0.0105) == ("None", 0.0105)
    assert decode_ordinal_regression(0.4999) == ("None", 0.4999)

    # Boundary 0.5 -> Grade 1 ('Mild')
    assert decode_ordinal_regression(0.50) == ("Mild", 0.5)
    assert decode_ordinal_regression(0.5001) == ("Mild", 0.5001)
    assert decode_ordinal_regression(1.4999) == ("Mild", 1.4999)

    # Boundary 1.5 -> Grade 2 ('Moderate')
    assert decode_ordinal_regression(1.50) == ("Moderate", 1.5)
    assert decode_ordinal_regression(1.5001) == ("Moderate", 1.5001)
    assert decode_ordinal_regression(2.4999) == ("Moderate", 2.4999)

    # Boundary 2.5 -> Grade 3 ('Severe')
    assert decode_ordinal_regression(2.50) == ("Severe", 2.5)
    assert decode_ordinal_regression(2.5001) == ("Severe", 2.5001)
    assert decode_ordinal_regression(3.4999) == ("Severe", 3.4999)

    # Boundary 3.5 -> Grade 4 ('Proliferative')
    assert decode_ordinal_regression(3.50) == ("Proliferative", 3.5)
    assert decode_ordinal_regression(3.5001) == ("Proliferative", 3.5001)
    assert decode_ordinal_regression(4.20) == ("Proliferative", 4.2)


def test_drdetect_fails_safely_on_missing_corrupt_or_bad_sha(tmp_path: Path) -> None:
    # Missing checkpoint
    svc_missing = DRInferenceService(
        weights_path=tmp_path / "missing.ckpt",
        model_backend="drdetect_b0_regression",
        expected_sha256=DRDETECT_BEST_CKPT_SHA256,
    )
    assert svc_missing.is_available is False
    with pytest.raises(ModelUnavailableError):
        svc_missing.predict_from_bytes(_make_synthetic_png_bytes())

    # Corrupted / SHA-256 mismatch
    bad_ckpt = tmp_path / "bad.ckpt"
    bad_ckpt.write_bytes(b"corrupted-not-a-pytorch-checkpoint")
    svc_bad_sha = DRInferenceService(
        weights_path=bad_ckpt,
        model_backend="drdetect_b0_regression",
        expected_sha256=DRDETECT_BEST_CKPT_SHA256,
    )
    assert svc_bad_sha.is_available is False
    assert "SHA-256 mismatch" in svc_bad_sha.unavailable_reason


@pytest.mark.external_assets
def test_real_drdetect_checkpoint_cpu_inference_and_bn2_gradcam(tmp_path: Path) -> None:
    ckpt_path = BACKEND_ROOT / "ml" / "checkpoints" / "drdetect_best.ckpt"
    if not ckpt_path.is_file():
        pytest.skip("drdetect_best.ckpt not downloaded locally")

    storage = PrivateStorageService(base_dir=tmp_path / "storage")
    service = DRInferenceService(
        weights_path=ckpt_path,
        device="cpu",
        storage=storage,
        model_backend="drdetect_b0_regression",
        expected_sha256=DRDETECT_BEST_CKPT_SHA256,
    )
    assert service.is_available is True
    assert service.weights_sha256 == DRDETECT_BEST_CKPT_SHA256

    png_bytes = _make_synthetic_png_bytes(width=200, height=160)
    out = service.predict_from_bytes(png_bytes, generate_gradcam=True)

    assert out.output_type == "ordinal_regression"
    assert out.predicted_grade in DR_CLASSES
    assert out.regression_score is not None
    assert out.probabilities == {}  # Never fabricates 5-class probabilities
    assert out.is_calibrated is False
    assert out.weights_sha256 == DRDETECT_BEST_CKPT_SHA256
    assert out.inference_time_ms >= 1
    assert out.gradcam_storage_key is not None

    cam_path = storage.resolve_key(out.gradcam_storage_key)
    assert cam_path.is_file()
    cam_img = cv2.imread(str(cam_path))
    assert cam_img is not None
    assert cam_img.shape[:2] == (160, 200)


def test_production_jwt_secret_validation() -> None:
    prod_base = dict(
        _env_file=None,
        ENVIRONMENT="production",
        DATABASE_URL="postgresql+psycopg://appuser:strongpass@db.internal:5432/off_by_one",
        ALLOWED_HOSTS="api.offbyone.example",
        CORS_ORIGINS="https://app.offbyone.example",
    )
    with pytest.raises(ValidationError, match="default development secret"):
        Settings(**prod_base, JWT_SECRET_KEY=DEV_INSECURE_JWT_SECRET)

    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(**prod_base, JWT_SECRET_KEY="short-prod-secret-20chars")

    valid = Settings(
        **prod_base,
        JWT_SECRET_KEY="a-very-strong-production-secret-at-least-32-chars",
    )
    assert valid.ENVIRONMENT == "production"
