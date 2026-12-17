"""Tests for deterministic fold 0 reconstruction on upstream aptos_512.csv."""

from pathlib import Path

import pandas as pd
import pytest

from app.config import BACKEND_ROOT
from ml.reconstruct_fold0 import reconstruct_fold0


def test_fold0_reconstruction_on_synthetic_manifest(tmp_path: Path) -> None:
    rows = []
    for idx in range(50):
        group_id = f"g_{idx // 2}" if idx < 10 else f"g_{idx}"
        rows.append(
            {
                "image_id": f"img_{idx:03d}",
                "path": f"aptos_512/img_{idx:03d}.jpg",
                "sha256": f"{idx:064x}",
                "dataset": "aptos",
                "label": idx % 5,
                "group_id": group_id,
                "phash": str(idx),
                "width": 512,
                "height": 512,
            }
        )
    manifest = tmp_path / "synthetic_aptos.csv"
    pd.DataFrame(rows).to_csv(manifest, index=False)

    report = reconstruct_fold0(manifest, tmp_path / "out")
    assert report["counts"]["total_images"] == 50
    assert report["verification"]["disjoint_image_ids"] is True
    assert report["verification"]["disjoint_group_ids"] is True


@pytest.mark.external_assets
def test_fold0_reconstruction_matches_upstream_counts(tmp_path: Path) -> None:
    manifest = BACKEND_ROOT / "ml" / "manifests" / "aptos_512.csv"
    if not manifest.is_file():
        pytest.skip("aptos_512.csv manifest not present")

    report = reconstruct_fold0(manifest, tmp_path)
    assert report["counts"]["total_images"] == 3662
    assert report["counts"]["unique_groups"] == 3523
    assert report["counts"]["train_images"] == 2929
    assert report["counts"]["validation_images"] == 733
    assert report["counts"]["train_images"] // 4 == 732  # 732 * 20 = 14640 global_step

    val_dist = report["class_distribution"]["validation"]
    assert val_dist["None"]["count"] == 361
    assert val_dist["Mild"]["count"] == 74
    assert val_dist["Moderate"]["count"] == 200
    assert val_dist["Severe"]["count"] == 39
    assert val_dist["Proliferative"]["count"] == 59
    assert report["verification"]["disjoint_image_ids"] is True
    assert report["verification"]["disjoint_group_ids"] is True
