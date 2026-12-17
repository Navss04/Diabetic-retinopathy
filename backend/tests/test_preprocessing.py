"""Tests for OpenCV retinal preprocessing and image quality assessment."""

import cv2
import numpy as np
import torch

from app.services.preprocessing import (
    PreprocessingConfig,
    assess_image_quality,
    crop_black_borders,
    preprocess_bgr_image,
)


def _make_synthetic_fundus(size: int = 240, border: int = 40) -> np.ndarray:
    """Create a synthetic BGR image with black borders and textured circular retina."""
    img = np.zeros((size, size, 3), dtype=np.uint8)
    center = (size // 2, size // 2)
    radius = (size // 2) - border
    cv2.circle(img, center, radius, (40, 80, 180), -1)
    # Add sharp vessel-like lines for contrast and Laplacian sharpness
    cv2.line(img, (center[0] - 40, center[1]), (center[0] + 40, center[1] + 15), (20, 30, 120), 2)
    cv2.circle(img, (center[0] + 20, center[1] - 15), 8, (220, 220, 240), -1)
    return img


def test_crop_black_borders_reduces_dark_margins() -> None:
    fundus = _make_synthetic_fundus(size=240, border=40)
    cropped = crop_black_borders(fundus, tol=7)
    assert cropped.shape[0] < fundus.shape[0]
    assert cropped.shape[1] < fundus.shape[1]


def test_preprocess_modes_produce_expected_tensor_shape() -> None:
    fundus = _make_synthetic_fundus()
    for mode in ("none", "ben_graham", "clahe"):
        cfg = PreprocessingConfig(target_size=300, enhancement=mode)
        rgb, tensor = preprocess_bgr_image(fundus, cfg)
        assert rgb.shape == (300, 300, 3)
        assert rgb.dtype == np.uint8
        assert isinstance(tensor, torch.Tensor)
        assert tensor.shape == (3, 300, 300)
        assert tensor.dtype == torch.float32


def test_quality_checks_distinguish_sharp_vs_blurry_and_dark() -> None:
    sharp = _make_synthetic_fundus()
    sharp_report = assess_image_quality(sharp)
    assert sharp_report.blur_score > 25.0
    assert sharp_report.is_gradable is True

    blurry = cv2.GaussianBlur(sharp, (31, 31), sigmaX=10.0)
    blurry_report = assess_image_quality(blurry)
    assert blurry_report.blur_score < sharp_report.blur_score
    assert "blurry_image" in blurry_report.issues
    assert blurry_report.is_gradable is False

    dark = np.zeros((100, 100, 3), dtype=np.uint8)
    dark_report = assess_image_quality(dark)
    assert "underexposed" in dark_report.issues
    assert dark_report.is_gradable is False
