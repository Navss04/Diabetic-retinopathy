"""Tests for private image storage validation and path-traversal protection."""

from pathlib import Path

import pytest

from app.services.storage import PrivateStorageService, StorageValidationError

VALID_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
VALID_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00"


def test_save_valid_png_and_jpeg(tmp_path: Path) -> None:
    storage = PrivateStorageService(base_dir=tmp_path, max_upload_bytes=1024 * 1024)

    png_info = storage.save_fundus_image(VALID_PNG, "retina.png", "image/png")
    assert png_info.storage_key.startswith("uploads/")
    assert png_info.storage_key.endswith(".png")
    assert png_info.mime_type == "image/png"
    assert storage.resolve_key(png_info.storage_key).is_file()

    jpg_info = storage.save_fundus_image(VALID_JPEG, "retina.jpg", "image/jpeg")
    assert jpg_info.storage_key.endswith(".jpg")
    assert jpg_info.mime_type == "image/jpeg"


def test_rejects_spoofed_magic_bytes(tmp_path: Path) -> None:
    storage = PrivateStorageService(base_dir=tmp_path, max_upload_bytes=1024 * 1024)
    with pytest.raises(StorageValidationError, match="magic bytes"):
        storage.save_fundus_image(b"not-actually-an-image-file", "fake.jpg", "image/jpeg")


def test_rejects_disallowed_extension_and_oversized_file(tmp_path: Path) -> None:
    storage = PrivateStorageService(base_dir=tmp_path, max_upload_bytes=10)

    with pytest.raises(StorageValidationError, match="extension"):
        storage.save_fundus_image(VALID_PNG[:8], "script.exe", "image/png")

    with pytest.raises(StorageValidationError, match="maximum allowed size"):
        storage.save_fundus_image(VALID_PNG, "large.png", "image/png")


def test_blocks_path_traversal(tmp_path: Path) -> None:
    storage = PrivateStorageService(base_dir=tmp_path)
    with pytest.raises(StorageValidationError, match="path traversal"):
        storage.resolve_key("../../etc/passwd")
