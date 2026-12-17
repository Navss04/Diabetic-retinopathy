"""Private image storage service with extension, MIME, magic-byte, and size validation."""

import hashlib
import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.config import get_settings

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}
ALLOWED_MIME_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/tiff",
    "image/webp",
}

EXTENSION_FOR_FORMAT = {
    "jpeg": ".jpg",
    "png": ".png",
    "tiff": ".tiff",
    "webp": ".webp",
}

MIME_FOR_FORMAT = {
    "jpeg": "image/jpeg",
    "png": "image/png",
    "tiff": "image/tiff",
    "webp": "image/webp",
}


class StorageValidationError(ValueError):
    """Raised when an uploaded file fails security or format validation."""


@dataclass(frozen=True)
class StoredFileInfo:
    storage_key: str
    mime_type: str
    sha256: str
    size_bytes: int


def detect_image_format(data: bytes) -> str | None:
    """Detect image format strictly from magic bytes."""
    if len(data) < 12:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return "tiff"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


class PrivateStorageService:
    """Manages private filesystem storage outside any web-served public directory."""

    def __init__(self, base_dir: Path | None = None, max_upload_bytes: int | None = None) -> None:
        settings = get_settings()
        self.base_dir = (base_dir or settings.PRIVATE_STORAGE_DIR).resolve()
        self.max_upload_bytes = (
            max_upload_bytes if max_upload_bytes is not None else settings.MAX_UPLOAD_SIZE_BYTES
        )

        # Ensure subdirectories exist
        for subdir in ("uploads", "gradcam", "reports"):
            (self.base_dir / subdir).mkdir(parents=True, exist_ok=True)

    def save_fundus_image(
        self,
        data: bytes,
        original_filename: str | None,
        declared_content_type: str | None,
    ) -> StoredFileInfo:
        """Validate and persist a retinal fundus image in private storage."""
        if not data:
            raise StorageValidationError("Uploaded file is empty")

        if len(data) > self.max_upload_bytes:
            raise StorageValidationError(
                f"File exceeds maximum allowed size of {self.max_upload_bytes} bytes"
            )

        if original_filename:
            ext = Path(original_filename).suffix.lower()
            if ext and ext not in ALLOWED_EXTENSIONS:
                raise StorageValidationError(f"Unsupported file extension: {ext}")

        if declared_content_type:
            normalized_mime = declared_content_type.split(";")[0].strip().lower()
            if normalized_mime not in ALLOWED_MIME_TYPES:
                raise StorageValidationError(f"Unsupported MIME type: {normalized_mime}")

        detected_format = detect_image_format(data)
        if detected_format is None:
            raise StorageValidationError(
                "Invalid image file: magic bytes do not match JPEG, PNG, TIFF, or WEBP"
            )

        canonical_ext = EXTENSION_FOR_FORMAT[detected_format]
        canonical_mime = MIME_FOR_FORMAT[detected_format]
        sha256 = hashlib.sha256(data).hexdigest()

        storage_key = f"uploads/{uuid.uuid4()}{canonical_ext}"
        target_path = self.resolve_key(storage_key)
        target_path.write_bytes(data)

        logger.info(
            "Stored private fundus image key=%s size=%d sha256=%s",
            storage_key,
            len(data),
            sha256[:12],
        )
        return StoredFileInfo(
            storage_key=storage_key,
            mime_type=canonical_mime,
            sha256=sha256,
            size_bytes=len(data),
        )

    def resolve_key(self, storage_key: str) -> Path:
        """Resolve a relative storage key safely inside base_dir (blocks path traversal)."""
        candidate = (self.base_dir / storage_key).resolve()
        try:
            candidate.relative_to(self.base_dir)
        except ValueError as exc:
            raise StorageValidationError("Invalid storage key: path traversal blocked") from exc
        return candidate

    def delete_key(self, storage_key: str) -> bool:
        """Delete a file by storage key if it exists."""
        path = self.resolve_key(storage_key)
        if path.is_file():
            path.unlink()
            return True
        return False
