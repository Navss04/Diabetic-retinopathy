"""Tests for APTOS 2019 dataset loading, patient-safe splitting, and class distribution."""

from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import pytest

from ml.dataset import (
    APTOSDataset,
    compute_class_distribution,
    compute_class_weights,
    load_aptos_dataframe,
    split_dataset,
)


def _create_synthetic_aptos(tmp_path: Path, n_patients: int = 15) -> tuple[Path, Path]:
    images_dir = tmp_path / "images"
    images_dir.mkdir()
    rows = []
    for p_idx in range(n_patients):
        label = p_idx % 5
        for eye in ("L", "R"):
            code = f"img_{p_idx}_{eye}"
            img = np.full((64, 64, 3), 80 + label * 20, dtype=np.uint8)
            cv2.imwrite(str(images_dir / f"{code}.png"), img)
            rows.append(
                {
                    "id_code": code,
                    "diagnosis": label,
                    "patient_id": f"patient_{p_idx}",
                }
            )
    csv_path = tmp_path / "train.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)
    return csv_path, images_dir


def test_aptos_loading_and_patient_leakage_prevention(tmp_path: Path) -> None:
    csv_path, images_dir = _create_synthetic_aptos(tmp_path, n_patients=20)
    df = load_aptos_dataframe(csv_path, images_dir, verify_files=True)
    assert len(df) == 40

    splits = split_dataset(df, val_size=0.15, test_size=0.15, seed=42)
    assert splits.used_patient_grouping is True

    train_patients = set(splits.train["patient_id"])
    val_patients = set(splits.val["patient_id"])
    test_patients = set(splits.test["patient_id"])

    assert train_patients.isdisjoint(val_patients)
    assert train_patients.isdisjoint(test_patients)
    assert val_patients.isdisjoint(test_patients)

    train_ids = set(splits.train["id_code"])
    val_ids = set(splits.val["id_code"])
    test_ids = set(splits.test["id_code"])
    assert train_ids.isdisjoint(val_ids)
    assert train_ids.isdisjoint(test_ids)
    assert val_ids.isdisjoint(test_ids)


def test_duplicate_id_code_is_rejected(tmp_path: Path) -> None:
    csv_path, images_dir = _create_synthetic_aptos(tmp_path, n_patients=5)
    df = pd.read_csv(csv_path)
    df_dup = pd.concat([df, df.iloc[[0]]], ignore_index=True)
    dup_csv = tmp_path / "dup.csv"
    df_dup.to_csv(dup_csv, index=False)
    with pytest.raises(ValueError, match="duplicate id_code"):
        load_aptos_dataframe(dup_csv, images_dir, verify_files=True)


def test_split_reproducibility_and_class_distribution(tmp_path: Path) -> None:
    csv_path, images_dir = _create_synthetic_aptos(tmp_path, n_patients=20)
    df = load_aptos_dataframe(csv_path, images_dir, verify_files=True)

    s1 = split_dataset(df, seed=123)
    s2 = split_dataset(df, seed=123)
    assert s1.train["id_code"].tolist() == s2.train["id_code"].tolist()
    assert s1.val["id_code"].tolist() == s2.val["id_code"].tolist()
    assert s1.test["id_code"].tolist() == s2.test["id_code"].tolist()

    dist = compute_class_distribution(df)
    assert sum(v["count"] for v in dist.values()) == len(df)
    weights = compute_class_weights(df["diagnosis"].tolist())
    assert weights.shape == (5,)

    ds = APTOSDataset(s1.train)
    tensor, label = ds[0]
    assert tensor.shape == (3, 300, 300)
    assert 0 <= label <= 4
