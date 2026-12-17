"""Adapter for upstream adarshcod30/drdetect-dr-screening EfficientNet-B0 ordinal regression."""

import hashlib
from pathlib import Path

import timm
import torch
import torch.nn as nn

from app.services.model_arch import DR_CLASSES

# Pinned SHA-256 of Hugging Face adarshcod30/drdetect-dr-screening best.ckpt
DRDETECT_BEST_CKPT_SHA256 = "d68840814a7bfb0673ef965a0aa8d9bb1a3709bc38eb293fc9797ec5ec8a95dc"
REGRESSION_THRESHOLDS: tuple[float, float, float, float] = (0.5, 1.5, 2.5, 3.5)


class DrDetectCheckpointError(ValueError):
    """Raised when a drdetect checkpoint is missing, corrupted, or fails SHA-256 verification."""


def freeze_batchnorm(model: nn.Module) -> int:
    """Put every BatchNorm layer into eval mode and freeze its affine parameters."""
    frozen = 0
    for module in model.modules():
        if isinstance(module, nn.modules.batchnorm._BatchNorm):
            module.eval()
            if module.weight is not None:
                module.weight.requires_grad_(False)
            if module.bias is not None:
                module.bias.requires_grad_(False)
            frozen += 1
    return frozen


class FundusGrader(nn.Module):
    """Upstream FundusGrader wrapper preserving frozen BatchNorm semantics."""

    def __init__(self, backbone: nn.Module, freeze_bn: bool = True) -> None:
        super().__init__()
        self.backbone = backbone
        self.freeze_bn = freeze_bn
        if freeze_bn:
            self.n_frozen_bn = freeze_batchnorm(self.backbone)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.backbone(x)


def build_drdetect_b0_model(pretrained: bool = False) -> FundusGrader:
    """Construct timm EfficientNet-B0 with 1-output ordinal regression head."""
    backbone = timm.create_model(
        "efficientnet_b0",
        pretrained=pretrained,
        num_classes=1,
        drop_rate=0.2,
    )
    return FundusGrader(backbone, freeze_bn=True)


def get_drdetect_target_layer(model: FundusGrader) -> nn.Module:
    """Return upstream Grad-CAM target layer: backbone.bn2."""
    backbone = getattr(model, "backbone", model)
    if not hasattr(backbone, "bn2"):
        raise AttributeError(f"{type(backbone).__name__} has no 'bn2' layer for Grad-CAM")
    return backbone.bn2


def decode_ordinal_regression(score: float) -> tuple[str, float]:
    """Decode continuous regression output to 5-grade ICDR label using (0.5, 1.5, 2.5, 3.5)."""
    grade_idx = 0
    for threshold in REGRESSION_THRESHOLDS:
        if score >= threshold:
            grade_idx += 1
    return DR_CLASSES[grade_idx], round(float(score), 4)


def load_drdetect_checkpoint(
    path: Path,
    expected_sha256: str | None = DRDETECT_BEST_CKPT_SHA256,
    device: torch.device | str = "cpu",
) -> tuple[FundusGrader, str]:
    """Load and SHA-256-verify best.ckpt; fail safely without initializing random weights."""
    if not path.is_file():
        raise DrDetectCheckpointError(f"drdetect checkpoint not found at {path}")

    raw_bytes = path.read_bytes()
    actual_sha256 = hashlib.sha256(raw_bytes).hexdigest()

    if expected_sha256 and actual_sha256.lower() != expected_sha256.strip().lower():
        raise DrDetectCheckpointError(
            f"SHA-256 mismatch for {path.name}: expected {expected_sha256[:12]}..., got {actual_sha256[:12]}..."
        )

    try:
        ckpt = torch.load(path, map_location=device, weights_only=False)
    except Exception as exc:
        raise DrDetectCheckpointError(f"Failed to deserialize checkpoint {path.name}: {exc}") from exc

    if not isinstance(ckpt, dict):
        raise DrDetectCheckpointError("Invalid checkpoint structure (expected dict)")

    raw_state = ckpt.get("state_dict", ckpt)
    if not isinstance(raw_state, dict):
        raise DrDetectCheckpointError("Invalid state_dict in checkpoint")

    if any(k.startswith("model.") for k in raw_state):
        state = {k.removeprefix("model."): v for k, v in raw_state.items() if k.startswith("model.")}
    else:
        state = raw_state

    if not state:
        raise DrDetectCheckpointError("Checkpoint contains no loadable model weights")

    model = build_drdetect_b0_model(pretrained=False)
    try:
        model.load_state_dict(state, strict=True)
    except Exception as exc:
        raise DrDetectCheckpointError(f"Incompatible checkpoint state_dict: {exc}") from exc

    model.to(device)
    model.eval()
    return model, actual_sha256
