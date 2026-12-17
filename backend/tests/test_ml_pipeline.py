"""Tests for EfficientNetB3 architecture, checkpoint guard, inference, and Grad-CAM."""

from pathlib import Path

import cv2
import numpy as np
import pytest
import torch

from app.services.gradcam import GradCAMGenerator
from app.services.inference import DRInferenceService, ModelUnavailableError
from app.services.model_arch import DR_CLASSES, NUM_DR_CLASSES, build_efficientnet_b3
from app.services.preprocessing import PreprocessingConfig
from app.services.storage import PrivateStorageService


def _encode_synthetic_png() -> bytes:
    img = np.zeros((160, 160, 3), dtype=np.uint8)
    cv2.circle(img, (80, 80), 60, (50, 90, 180), -1)
    cv2.line(img, (40, 80), (120, 90), (20, 20, 100), 3)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def test_efficientnet_b3_output_dimensions() -> None:
    model = build_efficientnet_b3(num_classes=NUM_DR_CLASSES, pretrained_backbone=False)
    model.eval()
    x = torch.randn(2, 3, 300, 300)
    with torch.no_grad():
        out = model(x)
    assert out.shape == (2, 5)


def test_inference_rejects_missing_and_untrained_checkpoints(tmp_path: Path) -> None:
    # 1. No checkpoint path
    svc_none = DRInferenceService(weights_path=None)
    assert svc_none.is_available is False
    with pytest.raises(ModelUnavailableError):
        svc_none.predict_from_bytes(_encode_synthetic_png())

    # 2. Checkpoint missing trained_on_dr=True (e.g., ImageNet-only weights)
    invalid_ckpt = tmp_path / "imagenet_only.pt"
    model = build_efficientnet_b3(num_classes=NUM_DR_CLASSES, pretrained_backbone=False)
    torch.save({"state_dict": model.state_dict(), "num_classes": 5}, invalid_ckpt)

    svc_invalid = DRInferenceService(weights_path=invalid_ckpt)
    assert svc_invalid.is_available is False
    with pytest.raises(ModelUnavailableError):
        svc_invalid.predict_from_bytes(_encode_synthetic_png())


    # 3. Interrupted training checkpoint (training_completed=False)
    interrupted_ckpt = tmp_path / "interrupted.pt"
    torch.save(
        {"state_dict": model.state_dict(), "num_classes": 5, "trained_on_dr": True, "training_completed": False},
        interrupted_ckpt,
    )
    svc_interrupted = DRInferenceService(weights_path=interrupted_ckpt)
    assert svc_interrupted.is_available is False
    with pytest.raises(ModelUnavailableError):
        svc_interrupted.predict_from_bytes(_encode_synthetic_png())


def test_checkpoint_loading_inference_and_gradcam_separation(tmp_path: Path) -> None:
    storage = PrivateStorageService(base_dir=tmp_path / "storage")
    png_bytes = _encode_synthetic_png()
    orig_info = storage.save_fundus_image(png_bytes, "fundus.png", "image/png")

    ckpt_path = tmp_path / "dr_test_ckpt.pt"
    model = build_efficientnet_b3(num_classes=NUM_DR_CLASSES, pretrained_backbone=False)
    torch.save(
        {
            "model_name": "efficientnet_b3",
            "model_version": "test-dr-v1",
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

    service = DRInferenceService(weights_path=ckpt_path, device="cpu", storage=storage)
    assert service.is_available is True

    result = service.predict_from_bytes(png_bytes, generate_gradcam=True)
    assert result.predicted_grade in DR_CLASSES
    assert 0.0 <= result.confidence <= 1.0
    assert result.is_calibrated is False
    assert set(result.probabilities.keys()) == set(DR_CLASSES)
    assert abs(sum(result.probabilities.values()) - 1.0) < 1e-4
    assert result.model_version == "test-dr-v1"
    assert result.inference_time_ms >= 1
    assert result.gradcam_storage_key is not None
    assert result.gradcam_storage_key.startswith("gradcam/")
    assert result.gradcam_storage_key != orig_info.storage_key
    gradcam_path = storage.resolve_key(result.gradcam_storage_key)
    assert gradcam_path.is_file()
    assert storage.resolve_key(orig_info.storage_key).is_file()
    saved_overlay = cv2.imread(str(gradcam_path))
    assert saved_overlay is not None
    assert saved_overlay.shape[:2] == (160, 160)


def test_gradcam_generator_direct() -> None:
    model = build_efficientnet_b3(num_classes=NUM_DR_CLASSES, pretrained_backbone=False)
    cam_gen = GradCAMGenerator(model)
    inp = torch.randn(1, 3, 300, 300)
    rgb = np.full((300, 300, 3), 120, dtype=np.uint8)
    out = cam_gen.generate(inp, rgb, target_class=2)
    assert out.heatmap.shape == (300, 300)
    assert float(out.heatmap.min()) >= 0.0
    assert float(out.heatmap.max()) <= 1.0 + 1e-5
    assert out.overlay_rgb.shape == (300, 300, 3)
    assert out.overlay_rgb.dtype == np.uint8
