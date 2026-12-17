"""Tests for APTOS 2019 inspection, data quality checks, leakage audit, and manifest generation."""

from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from ml.aptos_audit import inspect_and_build_manifest, write_manifest_outputs


def _build_mock_aptos_dir(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    train_images = tmp_path / "train_images"
    test_images = tmp_path / "test_images"
    train_images.mkdir()
    test_images.mkdir()

    img_a = np.full((120, 160, 3), 90, dtype=np.uint8)
    img_b = np.full((100, 100, 3), 140, dtype=np.uint8)

    cv2.imwrite(str(train_images / "img_0.png"), img_a)
    cv2.imwrite(str(train_images / "img_1.png"), img_b)
    # Exact duplicate file content under a different ID
    cv2.imwrite(str(train_images / "img_2_dup_hash.png"), img_a)
    # Corrupted image file
    (train_images / "img_3_corrupt.png").write_bytes(b"not-an-image")
    # img_4_missing is intentionally omitted from disk

    train_csv = tmp_path / "train.csv"
    pd.DataFrame(
        [
            {"id_code": "img_0", "diagnosis": 0},
            {"id_code": "img_1", "diagnosis": 2},
            {"id_code": "img_2_dup_hash", "diagnosis": 0},
            {"id_code": "img_3_corrupt", "diagnosis": 3},
            {"id_code": "img_4_missing", "diagnosis": 4},
        ]
    ).to_csv(train_csv, index=False)

    cv2.imwrite(str(test_images / "test_0.png"), img_b)
    test_csv = tmp_path / "test.csv"
    pd.DataFrame([{"id_code": "test_0"}]).to_csv(test_csv, index=False)

    return train_csv, train_images, test_csv, test_images


def test_aptos_audit_detects_missing_corrupt_and_duplicate_hashes(tmp_path: Path) -> None:
    train_csv, train_images, test_csv, test_images = _build_mock_aptos_dir(tmp_path)

    result = inspect_and_build_manifest(
        train_csv=train_csv,
        train_images_dir=train_images,
        test_csv=test_csv,
        test_images_dir=test_images,
        known_training_ids=None,
        checkpoint_trained_on_aptos_unknown_split=True,
    )

    summary = result["summary"]
    assert summary["total_train_rows"] == 5
    assert summary["total_test_rows"] == 1
    assert summary["missing_images_count"] == 1
    assert summary["corrupted_images_count"] == 1
    assert summary["duplicate_sha256_groups_count"] == 1
    # Conservative leakage guard: 0 eligible when training split is unknown
    assert summary["eligible_for_evaluation"] == 0

    manifest_csv, report_json = write_manifest_outputs(result, tmp_path / "out")
    assert manifest_csv.is_file()
    assert report_json.is_file()


def test_aptos_audit_excludes_known_training_ids(tmp_path: Path) -> None:
    train_csv, train_images, _, _ = _build_mock_aptos_dir(tmp_path)

    result = inspect_and_build_manifest(
        train_csv=train_csv,
        train_images_dir=train_images,
        known_training_ids={"img_0", "img_2_dup_hash"},
        checkpoint_trained_on_aptos_unknown_split=True,
    )

    by_id = {row["image_id"]: row for row in result["manifest"]}
    assert by_id["img_0"]["evaluation_eligibility"] == "ineligible_known_training_data"
    assert by_id["img_1"]["evaluation_eligibility"] == "eligible"
    assert by_id["img_3_corrupt"]["evaluation_eligibility"] == "ineligible_missing_or_corrupt"
    assert result["summary"]["eligible_for_evaluation"] == 1
