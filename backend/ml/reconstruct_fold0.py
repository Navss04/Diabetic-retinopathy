"""Reconstruct fold 0 train/validation split from upstream aptos_512.csv manifest."""

import argparse
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold

from app.services.model_arch import DR_CLASSES


def reconstruct_fold0(
    manifest_csv: Path,
    output_dir: Path,
    n_splits: int = 5,
    seed: int = 42,
    fold: int = 0,
) -> dict:
    """Reproduce upstream drdetect load_split(fold=0, n_splits=5, seed=42) on aptos_512.csv."""
    df = pd.read_csv(manifest_csv)
    required = {"image_id", "path", "sha256", "label", "group_id"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Manifest missing required columns: {sorted(missing)}")

    labels = df["label"].astype(int).to_numpy()
    groups = df["group_id"].astype(str).to_numpy()

    splitter = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    folds = [test for _, test in splitter.split(np.zeros(len(labels)), labels, groups)]

    # Verify zero group leakage across all folds
    seen_groups: dict[str, int] = {}
    for f_idx, indices in enumerate(folds):
        for i in indices:
            gid = groups[i]
            prev = seen_groups.setdefault(gid, f_idx)
            if prev != f_idx:
                raise AssertionError(f"Group leakage detected: {gid} in folds {prev} and {f_idx}")

    val_idx = set(folds[fold].tolist())
    is_val = df.index.isin(val_idx)

    train_df = df.loc[~is_val].copy().reset_index(drop=True)
    val_df = df.loc[is_val].copy().reset_index(drop=True)

    assert set(train_df["image_id"]).isdisjoint(set(val_df["image_id"]))
    assert set(train_df["group_id"]).isdisjoint(set(val_df["group_id"]))

    output_dir.mkdir(parents=True, exist_ok=True)
    train_out = output_dir / "fold0_train_ids.csv"
    val_out = output_dir / "fold0_validation_ids.csv"
    report_out = output_dir / "reconstruction_report.json"

    train_df.to_csv(train_out, index=False)
    val_df.to_csv(val_out, index=False)

    def _dist(sub_df: pd.DataFrame) -> dict[str, dict[str, float | int]]:
        counts = Counter(sub_df["label"].astype(int).tolist())
        total = max(1, len(sub_df))
        return {
            DR_CLASSES[i]: {
                "grade": i,
                "count": counts.get(i, 0),
                "percentage": round((counts.get(i, 0) / total) * 100.0, 2),
            }
            for i in range(5)
        }

    manifest_sha256 = hashlib.sha256(manifest_csv.read_bytes()).hexdigest()
    expected_steps_bs4 = math.ceil(len(train_df) / 4)

    report = {
        "source_manifest": str(manifest_csv),
        "source_manifest_sha256": manifest_sha256,
        "algorithm": "StratifiedGroupKFold",
        "parameters": {
            "n_splits": n_splits,
            "shuffle": True,
            "random_state": seed,
            "fold": fold,
            "grouping_column": "group_id (structural perceptual hash)",
        },
        "counts": {
            "total_images": len(df),
            "unique_groups": int(df["group_id"].nunique()),
            "train_images": len(train_df),
            "validation_images": len(val_df),
            "steps_per_epoch_batch4": expected_steps_bs4,
            "checkpoint_global_step_20epochs": expected_steps_bs4 * 20,
        },
        "class_distribution": {
            "full": _dist(df),
            "train": _dist(train_df),
            "validation": _dist(val_df),
        },
        "verification": {
            "disjoint_image_ids": True,
            "disjoint_group_ids": True,
            "matches_checkpoint_14640_steps": (expected_steps_bs4 * 20) == 14640,
            "caveat": (
                "Reconstructed deterministically from aptos_512.csv using upstream "
                "StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42). "
                "Exact bit-for-bit fold equivalence across different scikit-learn versions "
                "cannot be 100% guaranteed without the original split CSV, and fold0 "
                "validation was used for early stopping / model selection."
            ),
        },
        "outputs": {
            "fold0_train_ids_csv": str(train_out),
            "fold0_validation_ids_csv": str(val_out),
        },
    }
    report_out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Reconstruct upstream APTOS fold 0 split")
    parser.add_argument("--manifest", type=Path, default=Path("ml/manifests/aptos_512.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("ml/manifests"))
    args = parser.parse_args()

    report = reconstruct_fold0(args.manifest, args.output_dir)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
