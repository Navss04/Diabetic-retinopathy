"""OpenCV retinal fundus preprocessing and image quality assessment."""

from dataclasses import asdict, dataclass
from typing import Literal

import cv2
import numpy as np
import torch

EnhancementMode = Literal["none", "ben_graham", "clahe"]

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


@dataclass(frozen=True)
class PreprocessingConfig:
    """Configuration for reproducible retinal image preprocessing."""

    target_size: int = 300  # EfficientNetB3 standard input size
    crop_tolerance: int = 7
    apply_circle_crop: bool = True
    enhancement: EnhancementMode = "none"
    ben_graham_sigma: float = 10.0
    clahe_clip_limit: float = 2.0
    clahe_tile_grid: int = 8

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class ImageQualityReport:
    """Heuristic OpenCV image quality metrics (not clinically validated gradability)."""

    blur_score: float
    brightness: float
    contrast: float
    quality_score: float
    is_gradable: bool
    issues: list[str]


def crop_black_borders(bgr_image: np.ndarray, tol: int = 7) -> np.ndarray:
    """Remove dark uninformative borders around the retinal fundus field."""
    if bgr_image.ndim != 3 or bgr_image.shape[2] != 3:
        raise ValueError("Expected a 3-channel BGR image")

    gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)
    mask = gray > tol
    if not np.any(mask):
        return bgr_image

    coords = np.argwhere(mask)
    y0, x0 = coords.min(axis=0)
    y1, x1 = coords.max(axis=0) + 1
    cropped = bgr_image[y0:y1, x0:x1]
    return cropped if cropped.size > 0 else bgr_image


def apply_circular_mask(bgr_image: np.ndarray) -> np.ndarray:
    """Mask outer corners outside the inscribed retinal circle."""
    h, w = bgr_image.shape[:2]
    center = (w // 2, h // 2)
    radius = min(h, w) // 2
    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.circle(mask, center, radius, 255, -1)
    return cv2.bitwise_and(bgr_image, bgr_image, mask=mask)


def apply_ben_graham_normalization(bgr_image: np.ndarray, sigma: float = 10.0) -> np.ndarray:
    """Ben Graham-style local illumination normalization."""
    blurred = cv2.GaussianBlur(bgr_image, (0, 0), sigmaX=sigma)
    normalized = cv2.addWeighted(bgr_image, 4.0, blurred, -4.0, 128.0)
    return np.clip(normalized, 0, 255).astype(np.uint8)


def apply_clahe_enhancement(
    bgr_image: np.ndarray, clip_limit: float = 2.0, tile_grid: int = 8
) -> np.ndarray:
    """Apply CLAHE contrast enhancement on the LAB lightness channel."""
    lab = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(tile_grid, tile_grid))
    l_enhanced = clahe.apply(l_chan)
    merged = cv2.merge((l_enhanced, a_chan, b_chan))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def assess_image_quality(
    bgr_image: np.ndarray,
    min_blur_score: float = 25.0,
    min_brightness: float = 20.0,
    max_brightness: float = 235.0,
    min_contrast: float = 12.0,
) -> ImageQualityReport:
    """Evaluate blur (Laplacian variance), brightness, and RMS contrast."""
    gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())
    contrast = float(gray.std())

    issues: list[str] = []
    if blur_score < min_blur_score:
        issues.append("blurry_image")
    if brightness < min_brightness:
        issues.append("underexposed")
    elif brightness > max_brightness:
        issues.append("overexposed")
    if contrast < min_contrast:
        issues.append("low_contrast")

    # Normalized [0, 1] composite quality heuristic
    blur_norm = min(1.0, blur_score / 150.0)
    contrast_norm = min(1.0, contrast / 60.0)
    brightness_norm = max(0.0, 1.0 - abs(brightness - 127.5) / 127.5)
    quality_score = round(0.45 * blur_norm + 0.35 * contrast_norm + 0.20 * brightness_norm, 4)

    return ImageQualityReport(
        blur_score=round(blur_score, 4),
        brightness=round(brightness, 4),
        contrast=round(contrast, 4),
        quality_score=quality_score,
        is_gradable=len(issues) == 0,
        issues=issues,
    )


def preprocess_bgr_image(
    bgr_image: np.ndarray, config: PreprocessingConfig | None = None
) -> tuple[np.ndarray, torch.Tensor]:
    """Run full preprocessing pipeline and return (preprocessed_rgb_uint8, normalized_tensor)."""
    cfg = config or PreprocessingConfig()

    cropped = crop_black_borders(bgr_image, tol=cfg.crop_tolerance)
    resized = cv2.resize(
        cropped, (cfg.target_size, cfg.target_size), interpolation=cv2.INTER_AREA
    )

    if cfg.enhancement == "ben_graham":
        resized = apply_ben_graham_normalization(resized, sigma=cfg.ben_graham_sigma)
    elif cfg.enhancement == "clahe":
        resized = apply_clahe_enhancement(
            resized, clip_limit=cfg.clahe_clip_limit, tile_grid=cfg.clahe_tile_grid
        )

    if cfg.apply_circle_crop:
        resized = apply_circular_mask(resized)

    rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
    float_img = rgb.astype(np.float32) / 255.0
    normalized = (float_img - IMAGENET_MEAN) / IMAGENET_STD
    tensor = torch.from_numpy(normalized.transpose(2, 0, 1)).contiguous()
    return rgb, tensor


def load_bgr_from_bytes(image_bytes: bytes) -> np.ndarray:
    """Decode raw image bytes into a BGR OpenCV array."""
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError("Unable to decode image bytes with OpenCV")
    return bgr


def drdetect_circle_crop(rgb_image: np.ndarray, tol: int = 7) -> np.ndarray:
    """Upstream drdetect circle_crop: trim dark borders, apply inscribed circle mask, re-trim."""
    gray = cv2.cvtColor(rgb_image, cv2.COLOR_RGB2GRAY)
    mask = gray > tol
    if np.any(mask):
        coords = np.argwhere(mask)
        y0, x0 = coords.min(axis=0)
        y1, x1 = coords.max(axis=0) + 1
        cropped = rgb_image[y0:y1, x0:x1]
        if cropped.size > 0:
            rgb_image = cropped

    h, w = rgb_image.shape[:2]
    cx, cy = w // 2, h // 2
    radius = min(h, w) // 2
    circle_mask = np.zeros((h, w), dtype=np.uint8)
    cv2.circle(circle_mask, (cx, cy), radius, color=1, thickness=-1)
    masked = rgb_image * circle_mask[..., None]

    gray2 = cv2.cvtColor(masked, cv2.COLOR_RGB2GRAY)
    mask2 = gray2 > tol
    if np.any(mask2):
        coords2 = np.argwhere(mask2)
        y0, x0 = coords2.min(axis=0)
        y1, x1 = coords2.max(axis=0) + 1
        cropped2 = masked[y0:y1, x0:x1]
        if cropped2.size > 0:
            return cropped2
    return masked


def drdetect_ben_graham(
    rgb_image: np.ndarray, sigma_scale: float = 30.0, weight: float = 4.0
) -> np.ndarray:
    """Upstream scale-invariant Ben Graham illumination normalization before resize."""
    radius = min(rgb_image.shape[:2]) / 2.0
    sigma = max(radius / sigma_scale, 1.0)
    blurred = cv2.GaussianBlur(rgb_image, (0, 0), sigmaX=sigma)
    out = cv2.addWeighted(rgb_image, weight, blurred, -weight, 128)
    return np.clip(out, 0, 255).astype(np.uint8)


def preprocess_drdetect_bgr(
    bgr_image: np.ndarray, target_size: int = 512
) -> tuple[np.ndarray, torch.Tensor]:
    """Exact upstream drdetect 512x512 preprocessing: circle_crop -> ben_graham -> resize -> normalize."""
    rgb = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2RGB)
    cropped = drdetect_circle_crop(rgb)
    enhanced = drdetect_ben_graham(cropped, sigma_scale=30.0, weight=4.0)
    resized = cv2.resize(enhanced, (target_size, target_size), interpolation=cv2.INTER_AREA)

    float_img = resized.astype(np.float32) / 255.0
    normalized = (float_img - IMAGENET_MEAN) / IMAGENET_STD
    tensor = torch.from_numpy(normalized.transpose(2, 0, 1)).contiguous()
    return resized, tensor
