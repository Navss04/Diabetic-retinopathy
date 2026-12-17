"""Grad-CAM explainability generator for EfficientNetB3."""

import uuid
from dataclasses import dataclass

import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from app.services.model_arch import get_target_conv_layer
from app.services.storage import PrivateStorageService


@dataclass(frozen=True)
class GradCAMResult:
    heatmap: np.ndarray  # float32 [0, 1], shape (H, W)
    overlay_rgb: np.ndarray  # uint8 RGB, shape (H, W, 3)
    storage_key: str | None = None


class GradCAMGenerator:
    """Computes Grad-CAM heatmaps and overlays for EfficientNetB3."""

    def __init__(self, model: nn.Module, target_layer: nn.Module | None = None) -> None:
        self.model = model
        self.target_layer = target_layer or get_target_conv_layer(model)

    def generate(
        self,
        input_tensor: torch.Tensor,
        original_rgb: np.ndarray,
        target_class: int | None = None,
        alpha: float = 0.4,
        storage: PrivateStorageService | None = None,
    ) -> GradCAMResult:
        """Compute Grad-CAM for a single preprocessed image tensor (1, 3, H, W)."""
        if input_tensor.ndim == 3:
            input_tensor = input_tensor.unsqueeze(0)

        activations: list[torch.Tensor] = []
        gradients: list[torch.Tensor] = []

        def forward_hook(_module: nn.Module, _inp: tuple, output: torch.Tensor) -> None:
            activations.append(output.detach())

        def backward_hook(_module: nn.Module, _grad_in: tuple, grad_out: tuple) -> None:
            gradients.append(grad_out[0].detach())

        fwd_handle = self.target_layer.register_forward_hook(forward_hook)
        bwd_handle = self.target_layer.register_full_backward_hook(backward_hook)

        was_training = self.model.training
        self.model.eval()
        try:
            self.model.zero_grad(set_to_none=True)
            logits = self.model(input_tensor)
            class_idx = int(logits.argmax(dim=1).item()) if target_class is None else int(target_class)
            score = logits[0, class_idx]
            score.backward()
        finally:
            fwd_handle.remove()
            bwd_handle.remove()
            if was_training:
                self.model.train()

        act = activations[0][0]  # (C, h, w)
        grad = gradients[0][0]  # (C, h, w)

        weights = grad.mean(dim=(1, 2), keepdim=True)  # Global average pooling over spatial dims
        cam = F.relu((weights * act).sum(dim=0))

        cam_np = cam.cpu().numpy().astype(np.float32)
        max_val = float(cam_np.max())
        if max_val > 1e-8:
            cam_np = cam_np / max_val
        else:
            cam_np = np.zeros_like(cam_np, dtype=np.float32)

        h, w = original_rgb.shape[:2]
        heatmap_resized = cv2.resize(cam_np, (w, h), interpolation=cv2.INTER_LINEAR)
        heatmap_uint8 = np.uint8(np.clip(heatmap_resized * 255.0, 0, 255))

        colored_bgr = cv2.applyColorMap(heatmap_uint8, cv2.COLORMAP_JET)
        colored_rgb = cv2.cvtColor(colored_bgr, cv2.COLOR_BGR2RGB)
        overlay_rgb = cv2.addWeighted(original_rgb, 1.0 - alpha, colored_rgb, alpha, 0)

        storage_key: str | None = None
        if storage is not None:
            overlay_bgr = cv2.cvtColor(overlay_rgb, cv2.COLOR_RGB2BGR)
            ok, encoded = cv2.imencode(".png", overlay_bgr)
            if not ok:
                raise RuntimeError("Failed to encode Grad-CAM overlay as PNG")
            storage_key = f"gradcam/{uuid.uuid4()}.png"
            target_path = storage.resolve_key(storage_key)
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(encoded.tobytes())

        return GradCAMResult(
            heatmap=heatmap_resized,
            overlay_rgb=overlay_rgb,
            storage_key=storage_key,
        )
