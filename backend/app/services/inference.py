"""Reusable Diabetic Retinopathy inference service supporting EfficientNetB3 and drdetect EfficientNet-B0."""

import hashlib
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import cv2
import torch
import torch.nn.functional as F

from app.services.drdetect_adapter import (
    DrDetectCheckpointError,
    decode_ordinal_regression,
    get_drdetect_target_layer,
    load_drdetect_checkpoint,
)
from app.services.gradcam import GradCAMGenerator
from app.services.model_arch import DR_CLASSES, NUM_DR_CLASSES, build_efficientnet_b3
from app.services.preprocessing import (
    ImageQualityReport,
    PreprocessingConfig,
    assess_image_quality,
    load_bgr_from_bytes,
    preprocess_bgr_image,
    preprocess_drdetect_bgr,
)
from app.services.storage import PrivateStorageService

logger = logging.getLogger(__name__)

ModelBackendType = Literal["efficientnet_b3", "drdetect_b0_regression"]
OutputType = Literal["categorical", "ordinal_regression"]


class ModelUnavailableError(RuntimeError):
    """Raised when inference is requested without a validated DR-trained checkpoint."""


class InvalidCheckpointError(ValueError):
    """Raised when a checkpoint file is missing required DR training metadata."""


@dataclass(frozen=True)
class InferenceOutput:
    """DR inference output. Raw softmax or regression scores are never fabricated probabilities."""

    predicted_grade: str
    output_type: OutputType
    confidence: float
    regression_score: float | None
    probabilities: dict[str, float]
    is_calibrated: bool
    model_name: str
    model_version: str
    weights_sha256: str
    inference_time_ms: int
    quality: ImageQualityReport
    gradcam_storage_key: str | None


class DRInferenceService:
    """Loads a validated DR checkpoint and runs preprocessing, inference, and Grad-CAM."""

    def __init__(
        self,
        weights_path: Path | None = None,
        device: str = "cpu",
        storage: PrivateStorageService | None = None,
        model_backend: ModelBackendType = "efficientnet_b3",
        expected_sha256: str | None = None,
    ) -> None:
        self.device = torch.device(device)
        self.storage = storage
        self.weights_path = Path(weights_path) if weights_path else None
        self.model_backend: ModelBackendType = model_backend
        self.expected_sha256 = expected_sha256

        self.model: torch.nn.Module | None = None
        self.gradcam: GradCAMGenerator | None = None
        self.model_name: str = model_backend
        self.model_version: str = "unavailable"
        self.weights_sha256: str = ""
        self.temperature: float = 1.0
        self.is_calibrated: bool = False
        self.preprocessing_config = PreprocessingConfig()
        self.unavailable_reason: str = "No DR-trained checkpoint path configured"

        if self.weights_path is not None:
            if self.model_backend == "drdetect_b0_regression":
                self._try_load_drdetect_checkpoint(self.weights_path)
            else:
                self._try_load_b3_checkpoint(self.weights_path)

    @property
    def is_available(self) -> bool:
        return self.model is not None

    def _try_load_drdetect_checkpoint(self, path: Path) -> None:
        try:
            model, sha256 = load_drdetect_checkpoint(
                path=path,
                expected_sha256=self.expected_sha256,
                device=self.device,
            )
            target_layer = get_drdetect_target_layer(model)
        except DrDetectCheckpointError as exc:
            self.unavailable_reason = str(exc)
            logger.error("drdetect checkpoint unavailable: %s", self.unavailable_reason)
            return
        except Exception as exc:
            self.unavailable_reason = f"Failed to load drdetect checkpoint: {exc}"
            logger.exception("drdetect checkpoint load error")
            return

        self.model = model
        self.gradcam = GradCAMGenerator(model, target_layer=target_layer)
        self.model_name = "drdetect_efficientnet_b0"
        self.model_version = "drdetect-dr-screening-best-ckpt"
        self.weights_sha256 = sha256
        self.is_calibrated = False
        self.unavailable_reason = ""
        logger.info("Loaded drdetect EfficientNet-B0 checkpoint %s sha256=%s", path, sha256[:12])

    def _try_load_b3_checkpoint(self, path: Path) -> None:
        if not path.is_file():
            self.unavailable_reason = f"Checkpoint file not found at {path}"
            logger.warning("DR model unavailable: %s", self.unavailable_reason)
            return

        raw_bytes = path.read_bytes()
        sha256 = hashlib.sha256(raw_bytes).hexdigest()

        if self.expected_sha256 and sha256.lower() != self.expected_sha256.strip().lower():
            self.unavailable_reason = "Checkpoint SHA-256 mismatch"
            logger.error(self.unavailable_reason)
            return

        try:
            checkpoint = torch.load(path, map_location=self.device, weights_only=False)
        except Exception as exc:
            self.unavailable_reason = f"Failed to deserialize checkpoint: {exc}"
            logger.exception("DR checkpoint load error")
            return

        if (
            not isinstance(checkpoint, dict)
            or checkpoint.get("trained_on_dr") is not True
            or checkpoint.get("training_completed") is not True
        ):
            self.unavailable_reason = (
                "Checkpoint rejected: missing 'trained_on_dr=True' and 'training_completed=True' metadata. "
                "ImageNet-only or interrupted checkpoints cannot be used as a DR classifier."
            )
            logger.error(self.unavailable_reason)
            return

        if checkpoint.get("num_classes") != NUM_DR_CLASSES or "state_dict" not in checkpoint:
            self.unavailable_reason = "Checkpoint rejected: invalid num_classes or missing state_dict"
            logger.error(self.unavailable_reason)
            return

        model = build_efficientnet_b3(num_classes=NUM_DR_CLASSES, pretrained_backbone=False)
        model.load_state_dict(checkpoint["state_dict"], strict=True)
        model.to(self.device)
        model.eval()

        pp_dict = checkpoint.get("preprocessing_config") or {}
        self.preprocessing_config = PreprocessingConfig(**pp_dict) if pp_dict else PreprocessingConfig()
        self.model = model
        self.gradcam = GradCAMGenerator(model)
        self.model_name = str(checkpoint.get("model_name", "efficientnet_b3"))
        self.model_version = str(checkpoint.get("model_version", "unknown"))
        self.temperature = float(checkpoint.get("temperature", 1.0))
        self.is_calibrated = bool(checkpoint.get("is_calibrated", False))
        self.weights_sha256 = sha256
        self.unavailable_reason = ""
        logger.info(
            "Loaded DR checkpoint %s version=%s sha256=%s",
            path,
            self.model_version,
            sha256[:12],
        )

    def predict_from_bytes(
        self, image_bytes: bytes, generate_gradcam: bool = True
    ) -> InferenceOutput:
        """Run quality assessment, preprocessing, DR inference, and Grad-CAM."""
        if not self.is_available or self.model is None:
            raise ModelUnavailableError(
                f"Inference unavailable: {self.unavailable_reason}"
            )

        t0 = time.perf_counter()
        bgr = load_bgr_from_bytes(image_bytes)
        orig_rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        quality = assess_image_quality(bgr)

        if self.model_backend == "drdetect_b0_regression":
            _, tensor = preprocess_drdetect_bgr(bgr, target_size=512)
            batch = tensor.unsqueeze(0).to(self.device)
            with torch.no_grad():
                raw_out = self.model(batch)
                raw_score = float(raw_out.squeeze().item())

            predicted_grade, regression_score = decode_ordinal_regression(raw_score)
            gradcam_key: str | None = None
            if generate_gradcam and self.gradcam is not None:
                cam_result = self.gradcam.generate(
                    input_tensor=batch,
                    original_rgb=orig_rgb,
                    target_class=0,
                    storage=self.storage,
                )
                gradcam_key = cam_result.storage_key

            elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
            return InferenceOutput(
                predicted_grade=predicted_grade,
                output_type="ordinal_regression",
                confidence=0.0,
                regression_score=regression_score,
                probabilities={},
                is_calibrated=False,
                model_name=self.model_name,
                model_version=self.model_version,
                weights_sha256=self.weights_sha256,
                inference_time_ms=elapsed_ms,
                quality=quality,
                gradcam_storage_key=gradcam_key,
            )

        # Default EfficientNetB3 5-class categorical pipeline (unchanged)
        _, tensor = preprocess_bgr_image(bgr, self.preprocessing_config)
        batch = tensor.unsqueeze(0).to(self.device)

        with torch.no_grad():
            logits = self.model(batch)
            scaled_logits = logits / max(1e-4, self.temperature)
            probs_tensor = F.softmax(scaled_logits, dim=1)[0].cpu()

        probs_list = [float(p) for p in probs_tensor.tolist()]
        probabilities = {label: round(prob, 6) for label, prob in zip(DR_CLASSES, probs_list)}
        pred_idx = int(probs_tensor.argmax().item())
        predicted_grade = DR_CLASSES[pred_idx]
        confidence = round(probs_list[pred_idx], 6)

        gradcam_key = None
        if generate_gradcam and self.gradcam is not None:
            cam_result = self.gradcam.generate(
                input_tensor=batch,
                original_rgb=orig_rgb,
                target_class=pred_idx,
                storage=self.storage,
            )
            gradcam_key = cam_result.storage_key

        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
        return InferenceOutput(
            predicted_grade=predicted_grade,
            output_type="categorical",
            confidence=confidence,
            regression_score=None,
            probabilities=probabilities,
            is_calibrated=self.is_calibrated,
            model_name=self.model_name,
            model_version=self.model_version,
            weights_sha256=self.weights_sha256,
            inference_time_ms=elapsed_ms,
            quality=quality,
            gradcam_storage_key=gradcam_key,
        )
