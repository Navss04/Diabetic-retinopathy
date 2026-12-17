"""Tests for EfficientNetB3 70/15/15 group-safe APTOS split reproducibility and zero leakage."""

from pathlib import Path

import pandas as pd
import pytest

from app.config import BACKEND_ROOT
from ml.design_effnet_b3_split import create_effnet_b3_splits


def test_effnet_b3_split_synthetic_reproducibility_and_zero_leakage(tmp_path: Path) -> None:
    rows = []
    for idx in range(100):
        label = idx % 5
        # Create 10 duplicate group pairs (2 images sharing one group_id) to verify group separation
        group_id = f"g_{idx // 2}" if idx < 20 else f"g_{idx}"
        rows.append(
            {
                "image_id": f"img_{idx:03d}",
                "path": f"aptos_512/img_{idx:03d}.jpg",
                "sha256": f"{idx:064x}",
                "dataset": "aptos",
                "label": label,
                "group_id": group_id,
                "phash": str(idx),
                "width": 512,
                "height": 512,
            }
        )
    manifest = tmp_path / "synthetic_aptos.csv"
    pd.DataFrame(rows).to_csv(manifest, index=False)

    out_a = tmp_path / "syn_a"
    out_b = tmp_path / "syn_b"
    rep_a = create_effnet_b3_splits(manifest, out_a, seed=42)
    rep_b = create_effnet_b3_splits(manifest, out_b, seed=42)

    assert rep_a["counts"] == rep_b["counts"]
    assert rep_a["counts"]["total"] == 100
    assert rep_a["leakage_checks"]["disjoint_image_ids"] is True
    assert rep_a["leakage_checks"]["disjoint_group_ids"] is True
    for fname in ("effnet_b3_train.csv", "effnet_b3_val.csv", "effnet_b3_test.csv"):
        assert (out_a / fname).read_text(encoding="utf-8") == (out_b / fname).read_text(encoding="utf-8")


@pytest.mark.external_assets
def test_effnet_b3_split_reproducibility_and_zero_leakage(tmp_path: Path) -> None:
    manifest = BACKEND_ROOT / "ml" / "manifests" / "aptos_512.csv"
    if not manifest.is_file():
        pytest.skip("aptos_512.csv manifest not present")

    out_a = tmp_path / "run_a"
    out_b = tmp_path / "run_b"

    rep_a = create_effnet_b3_splits(manifest, out_a, seed=42)
    rep_b = create_effnet_b3_splits(manifest, out_b, seed=42)

    assert rep_a["counts"] == rep_b["counts"]
    assert rep_a["counts"]["total"] == 3662
    assert 68.0 <= rep_a["counts"]["train_pct"] <= 72.0
    assert 13.5 <= rep_a["counts"]["val_pct"] <= 16.5
    assert 13.5 <= rep_a["counts"]["test_pct"] <= 16.5
    assert rep_a["leakage_checks"]["disjoint_image_ids"] is True
    assert rep_a["leakage_checks"]["disjoint_group_ids"] is True

    # Byte-for-byte reproducibility of manifests
    for fname in ("effnet_b3_train.csv", "effnet_b3_val.csv", "effnet_b3_test.csv"):
        assert (out_a / fname).read_text(encoding="utf-8") == (out_b / fname).read_text(encoding="utf-8")

    # Verify all 5 grades present in every split
    for fname in ("effnet_b3_train.csv", "effnet_b3_val.csv", "effnet_b3_test.csv"):
        sub = pd.read_csv(out_a / fname)
        assert set(sub["label"].unique()) == {0, 1, 2, 3, 4}
