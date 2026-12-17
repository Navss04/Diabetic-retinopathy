"""Tests for IDRiD Disease Grading audit, manifest reproducibility, corrupt/duplicate detection, and preprocessing compatibility."""

from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import pytest

from app.config import BACKEND_ROOT
from app.services.model_arch import DR_CLASSES
from app.services.preprocessing import preprocess_drdetect_bgr
from ml.idrid_audit import inspect_idrid_dataset, write_idrid_manifest


def test_idrid_audit_separates_independent_train_and_upstream_exposed_test(tmp_path: Path) -> None:
    train_imgs = tmp_path / "train_imgs"
    test_imgs = tmp_path / "test_imgs"
    train_imgs.mkdir()
    test_imgs.mkdir()

    img = np.full((100, 120, 3), 110, dtype=np.uint8)
    cv2.imwrite(str(train_imgs / "IDRiD_001.jpg"), img)
    cv2.imwrite(str(train_imgs / "IDRiD_002_dup.jpg"), img)
    (train_imgs / "IDRiD_003_corrupt.jpg").write_bytes(b"corrupt-jpeg-bytes")
    cv2.imwrite(str(test_imgs / "IDRiD_001_test.jpg"), img)

    train_csv = tmp_path / "train_labels.csv"
    pd.DataFrame(
        [
            {"Image name": "IDRiD_001", "Retinopathy grade": 2},
            {"Image name": "IDRiD_002_dup", "Retinopathy grade": 2},
            {"Image name": "IDRiD_003_corrupt", "Retinopathy grade": 3},
            {"Image name": "IDRiD_MISSING", "Retinopathy grade": 1},
        ]
    ).to_csv(train_csv, index=False)

    test_csv = tmp_path / "test_labels.csv"
    pd.DataFrame([{"Image name": "IDRiD_001_test", "Retinopathy grade": 4}]).to_csv(test_csv, index=False)

    result_a = inspect_idrid_dataset(
        train_labels_csv=train_csv,
        train_images_dir=train_imgs,
        test_labels_csv=test_csv,
        test_images_dir=test_imgs,
    )
    result_b = inspect_idrid_dataset(
        train_labels_csv=train_csv,
        train_images_dir=train_imgs,
        test_labels_csv=test_csv,
        test_images_dir=test_imgs,
    )

    assert result_a["summary"]["eligible_independent_external"] == 2
    assert result_a["summary"]["eligible_reproduction_only_upstream_exposed"] == 1
    assert result_a["summary"]["missing_images_count"] == 1
    assert result_a["summary"]["corrupted_images_count"] == 1
    assert result_a["summary"]["duplicate_sha256_groups_count"] == 1

    out_a = tmp_path / "out_a"
    out_b = tmp_path / "out_b"
    m_a, r_a = write_idrid_manifest(result_a, out_a)
    m_b, r_b = write_idrid_manifest(result_b, out_b)
    assert m_a.read_text(encoding="utf-8") == m_b.read_text(encoding="utf-8")
    assert r_a.read_text(encoding="utf-8") == r_b.read_text(encoding="utf-8")


@pytest.mark.external_assets
def test_idrid_real_dataset_manifest_and_preprocessing_compatibility() -> None:
    manifest_csv = BACKEND_ROOT / "ml" / "manifests" / "idrid_manifest.csv"
    if not manifest_csv.is_file():
        pytest.skip("idrid_manifest.csv not present")

    df = pd.read_csv(manifest_csv)
    assert len(df) == 413
    assert set(df["ground_truth_grade"].unique()) == {0, 1, 2, 3, 4}
    assert len(DR_CLASSES) == 5
    assert (df["evaluation_eligibility"] == "eligible_independent_external").all()

    # Verify drdetect 512x512 preprocessing on a real 4288x2848 IDRiD image (no inference/accuracy)
    sample_path = BACKEND_ROOT / df.iloc[0]["file_path"]
    if not sample_path.is_file():
        pytest.skip("Raw IDRiD image not present on disk")

    bgr = cv2.imread(str(sample_path), cv2.IMREAD_COLOR)
    assert bgr is not None
    assert bgr.shape[:2] == (2848, 4288)
    rgb, tensor = preprocess_drdetect_bgr(bgr, target_size=512)
    assert rgb.shape == (512, 512, 3)
    assert tuple(tensor.shape) == (3, 512, 512)
