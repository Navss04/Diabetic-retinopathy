"""Generate reproducible 70/15/15 group-safe train/val/test manifests for EfficientNetB3."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold

from app.services.model_arch import DR_CLASSES
from ml.dataset import compute_class_weights


def create_effnet_b3_splits(
    manifest_csv: Path,
    output_dir: Path,
    seed: int = 42,
) -> dict:
    """Split aptos_512.csv into 70% train / 15% val / 15% locked test using group_id."""
    df = pd.read_csv(manifest_csv)
    required = {"image_id", "path", "sha256", "label", "group_id"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Manifest missing required columns: {sorted(missing)}")

    # 1. Carve out 15% locked final test set (3/20 folds = 15.0%)
    y = df["label"].astype(int).to_numpy()
    g = df["group_id"].astype(str).to_numpy()
    sgkf_test = StratifiedGroupKFold(n_splits=20, shuffle=True, random_state=seed)
    test_indices: list[int] = []
    for fold_idx, (_, test_idx) in enumerate(sgkf_test.split(np.zeros(len(y)), y, g)):
        if fold_idx < 3:
            test_indices.extend(test_idx.tolist())

    test_mask = df.index.isin(set(test_indices))
    test_df = df.loc[test_mask].copy().reset_index(drop=True)
    train_val_df = df.loc[~test_mask].copy().reset_index(drop=True)

    # 2. Carve out 15% validation set from remaining 85% (3/17 folds = 15.0% of total)
    y_tv = train_val_df["label"].astype(int).to_numpy()
    g_tv = train_val_df["group_id"].astype(str).to_numpy()
    sgkf_val = StratifiedGroupKFold(n_splits=17, shuffle=True, random_state=seed + 1)
    val_indices: list[int] = []
    for fold_idx, (_, val_idx) in enumerate(sgkf_val.split(np.zeros(len(y_tv)), y_tv, g_tv)):
        if fold_idx < 3:
            val_indices.extend(val_idx.tolist())

    val_mask = train_val_df.index.isin(set(val_indices))
    val_df = train_val_df.loc[val_mask].copy().reset_index(drop=True)
    train_df = train_val_df.loc[~val_mask].copy().reset_index(drop=True)

    # Strict zero-overlap assertions
    for name_a, df_a, name_b, df_b in (
        ("train", train_df, "val", val_df),
        ("train", train_df, "test", test_df),
        ("val", val_df, "test", test_df),
    ):
        id_overlap = set(df_a["image_id"]) & set(df_b["image_id"])
        grp_overlap = set(df_a["group_id"]) & set(df_b["group_id"])
        assert not id_overlap, f"Image ID overlap between {name_a} and {name_b}: {len(id_overlap)}"
        assert not grp_overlap, f"Group ID overlap between {name_a} and {name_b}: {len(grp_overlap)}"

    output_dir.mkdir(parents=True, exist_ok=True)
    train_path = output_dir / "effnet_b3_train.csv"
    val_path = output_dir / "effnet_b3_val.csv"
    test_path = output_dir / "effnet_b3_test.csv"
    report_path = output_dir / "effnet_b3_split_report.json"

    train_df.to_csv(train_path, index=False)
    val_df.to_csv(val_path, index=False)
    test_df.to_csv(test_path, index=False)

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

    weights = compute_class_weights(train_df["label"].astype(int).tolist())
    class_weights = {DR_CLASSES[i]: round(float(weights[i].item()), 4) for i in range(5)}

    total_n = len(df)
    report = {
        "source_manifest": str(manifest_csv),
        "source_manifest_sha256": hashlib.sha256(manifest_csv.read_bytes()).hexdigest(),
        "seed": seed,
        "grouping": "group_id (structural perceptual hash)",
        "counts": {
            "total": total_n,
            "train": len(train_df),
            "train_pct": round(len(train_df) / total_n * 100.0, 2),
            "val": len(val_df),
            "val_pct": round(len(val_df) / total_n * 100.0, 2),
            "test_locked": len(test_df),
            "test_pct": round(len(test_df) / total_n * 100.0, 2),
        },
        "class_distribution": {
            "train": _dist(train_df),
            "val": _dist(val_df),
            "test_locked": _dist(test_df),
        },
        "recommended_train_class_weights": class_weights,
        "leakage_checks": {
            "disjoint_image_ids": True,
            "disjoint_group_ids": True,
            "test_locked_for_final_eval_only": True,
        },
        "outputs": {
            "train_csv": str(train_path),
            "val_csv": str(val_path),
            "test_csv": str(test_path),
        },
    }
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Create 70/15/15 EfficientNetB3 APTOS manifests")
    parser.add_argument("--manifest", type=Path, default=Path("ml/manifests/aptos_512.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("ml/manifests"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    report = create_effnet_b3_splits(args.manifest, args.output_dir, seed=args.seed)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
