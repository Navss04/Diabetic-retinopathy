"""Phase 10: Independent external evaluation of drdetect_best.ckpt on IDRiD (413 full / 406 dedup)."""

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    cohen_kappa_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
    roc_auc_score,
)

from app.config import BACKEND_ROOT
from app.services.drdetect_adapter import DRDETECT_BEST_CKPT_SHA256
from app.services.inference import DRInferenceService
from app.services.model_arch import DR_CLASSES, NUM_DR_CLASSES
from app.services.storage import PrivateStorageService

GRADE_TO_IDX = {name: i for i, name in enumerate(DR_CLASSES)}


def wilson_ci(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """95% Wilson score confidence interval for a binomial proportion."""
    if total == 0:
        return 0.0, 0.0
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)


def bootstrap_ci(
    y_true: np.ndarray,
    y_score: np.ndarray,
    metric_fn,
    n_boot: int = 2000,
    seed: int = 42,
) -> tuple[float, float]:
    """Non-parametric percentile 95% bootstrap CI."""
    rng = np.random.default_rng(seed)
    n = len(y_true)
    vals: list[float] = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        yt = y_true[idx]
        ys = y_score[idx]
        if len(np.unique(yt)) < 2:
            continue
        v = metric_fn(yt, ys)
        if not np.isnan(v):
            vals.append(float(v))
    if not vals:
        return 0.0, 0.0
    lo, hi = np.percentile(vals, [2.5, 97.5])
    return round(float(lo), 4), round(float(hi), 4)


def build_deduplicated_cohort(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Keep 1 deterministic rep for same-label dup pairs; exclude both for conflicting-label pairs."""
    excluded_ids: set[str] = set()
    same_label_groups: list[dict[str, Any]] = []
    conflicting_groups: list[dict[str, Any]] = []

    for sha, grp in df.groupby("sha256"):
        if len(grp) <= 1:
            continue
        sorted_grp = grp.sort_values("image_id")
        ids = sorted_grp["image_id"].tolist()
        grades = sorted_grp["ground_truth_grade"].astype(int).tolist()
        if len(set(grades)) == 1:
            kept = ids[0]
            dropped = ids[1:]
            excluded_ids.update(dropped)
            same_label_groups.append(
                {"sha256": sha, "image_ids": ids, "grades": grades, "kept": kept, "excluded": dropped}
            )
        else:
            excluded_ids.update(ids)
            conflicting_groups.append(
                {"sha256": sha, "image_ids": ids, "grades": grades, "kept": None, "excluded": ids}
            )

    dedup_df = df[~df["image_id"].isin(excluded_ids)].copy().reset_index(drop=True)
    assert dedup_df["sha256"].nunique() == len(dedup_df), "Duplicate SHA-256 remains in dedup cohort!"
    return dedup_df, {
        "same_label_duplicate_groups": same_label_groups,
        "conflicting_label_duplicate_groups": conflicting_groups,
        "total_excluded": len(excluded_ids),
    }


def compute_cohort_metrics(df: pd.DataFrame, cohort_name: str) -> dict[str, Any]:
    """Compute all Phase 10 metrics and CIs for a cohort DataFrame."""
    y_true = df["ground_truth_grade"].astype(int).to_numpy()
    y_pred = df["predicted_grade_idx"].astype(int).to_numpy()
    y_score = df["regression_score"].astype(float).to_numpy()

    labels = list(range(NUM_DR_CLASSES))
    cm = confusion_matrix(y_true, y_pred, labels=labels)

    acc = float(accuracy_score(y_true, y_pred))
    acc_ci = wilson_ci(int((y_true == y_pred).sum()), len(y_true))

    p_macro, r_macro, f1_macro, _ = precision_recall_fscore_support(
        y_true, y_pred, labels=labels, average="macro", zero_division=0
    )
    _, _, f1_weighted, _ = precision_recall_fscore_support(
        y_true, y_pred, labels=labels, average="weighted", zero_division=0
    )
    p_cls, r_cls, f1_cls, sup_cls = precision_recall_fscore_support(
        y_true, y_pred, labels=labels, zero_division=0
    )

    qwk = float(cohen_kappa_score(y_true, y_pred, labels=labels, weights="quadratic"))
    qwk_ci = bootstrap_ci(
        y_true, y_pred, lambda yt, yp: cohen_kappa_score(yt, yp, labels=labels, weights="quadratic")
    )

    per_class = {}
    for i, name in enumerate(DR_CLASSES):
        per_class[name] = {
            "grade": i,
            "support": int(sup_cls[i]),
            "precision": round(float(p_cls[i]), 4),
            "recall": round(float(r_cls[i]), 4),
            "f1": round(float(f1_cls[i]), 4),
        }

    # Referable DR: grades 2, 3, 4 positive; grades 0, 1 negative; threshold = 1.5
    ref_true = (y_true >= 2).astype(np.int64)
    ref_pred = (y_score >= 1.5).astype(np.int64)
    tp = int(((ref_true == 1) & (ref_pred == 1)).sum())
    fn = int(((ref_true == 1) & (ref_pred == 0)).sum())
    fp = int(((ref_true == 0) & (ref_pred == 1)).sum())
    tn = int(((ref_true == 0) & (ref_pred == 0)).sum())

    sens = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    spec = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    sens_ci = wilson_ci(tp, tp + fn)
    spec_ci = wilson_ci(tn, tn + fp)

    auc = float(roc_auc_score(ref_true, y_score))
    auc_ci = bootstrap_ci(ref_true, y_score, lambda yt, ys: roc_auc_score(yt, ys))

    return {
        "cohort": cohort_name,
        "n_images": int(len(df)),
        "accuracy": round(acc, 4),
        "accuracy_95_ci": list(acc_ci),
        "macro_precision": round(float(p_macro), 4),
        "macro_recall": round(float(r_macro), 4),
        "macro_f1": round(float(f1_macro), 4),
        "weighted_f1": round(float(f1_weighted), 4),
        "quadratic_weighted_kappa": round(qwk, 4),
        "qwk_95_ci": list(qwk_ci),
        "referable_dr": {
            "definition": "Grades >= 2 positive; Grades 0, 1 negative; threshold = 1.5",
            "positive_count": int(ref_true.sum()),
            "negative_count": int((ref_true == 0).sum()),
            "tp": tp,
            "fn": fn,
            "fp": fp,
            "tn": tn,
            "sensitivity": round(sens, 4),
            "sensitivity_95_ci": list(sens_ci),
            "specificity": round(spec, 4),
            "specificity_95_ci": list(spec_ci),
            "roc_auc": round(auc, 4),
            "roc_auc_95_ci": list(auc_ci),
        },
        "per_class": per_class,
        "confusion_matrix": cm.tolist(),
        "latency_ms": {
            "mean": round(float(df["latency_ms"].mean()), 2),
            "median": round(float(df["latency_ms"].median()), 2),
            "min": int(df["latency_ms"].min()),
            "max": int(df["latency_ms"].max()),
        },
    }


def run_idrid_evaluation(
    manifest_csv: Path,
    checkpoint_path: Path,
    output_dir: Path,
    gradcam_dir: Path,
    expected_sha256: str = DRDETECT_BEST_CKPT_SHA256,
) -> dict[str, Any]:
    """Run full Phase 10 evaluation on IDRiD without modifying weights or thresholds."""
    manifest_df = pd.read_csv(manifest_csv)
    storage = PrivateStorageService(base_dir=gradcam_dir)
    service = DRInferenceService(
        weights_path=checkpoint_path,
        device="cpu",
        storage=storage,
        model_backend="drdetect_b0_regression",
        expected_sha256=expected_sha256,
    )
    if not service.is_available:
        raise RuntimeError(f"Checkpoint failed integrity check: {service.unavailable_reason}")

    rows: list[dict[str, Any]] = []
    for _, row in manifest_df.iterrows():
        img_id = str(row["image_id"])
        img_path = BACKEND_ROOT / str(row["file_path"])
        gt_grade = int(row["ground_truth_grade"])
        sha = str(row["sha256"])

        err_msg = ""
        reg_score = None
        pred_grade = ""
        pred_idx = -1
        latency_ms = 0
        try:
            out = service.predict_from_bytes(img_path.read_bytes(), generate_gradcam=False)
            reg_score = out.regression_score
            pred_grade = out.predicted_grade
            pred_idx = GRADE_TO_IDX[pred_grade]
            latency_ms = out.inference_time_ms
        except Exception as exc:
            err_msg = str(exc)

        rows.append(
            {
                "image_id": img_id,
                "sha256": sha,
                "ground_truth_grade": gt_grade,
                "ground_truth_label": DR_CLASSES[gt_grade],
                "regression_score": reg_score,
                "predicted_grade": pred_grade,
                "predicted_grade_idx": pred_idx,
                "latency_ms": latency_ms,
                "checkpoint_sha256": service.weights_sha256,
                "model_version": service.model_version,
                "error": err_msg,
            }
        )

    pred_df = pd.DataFrame(rows)
    output_dir.mkdir(parents=True, exist_ok=True)
    pred_csv = output_dir / "idrid_predictions.csv"
    pred_df.to_csv(pred_csv, index=False)

    valid_df = pred_df[pred_df["error"] == ""].copy()
    full_metrics = compute_cohort_metrics(valid_df, "idrid_full_413")

    dedup_df, dup_analysis = build_deduplicated_cohort(valid_df)
    dedup_metrics = compute_cohort_metrics(dedup_df, "idrid_dedup_406")

    # Attach duplicate sensitivity details with predictions
    for grp in dup_analysis["same_label_duplicate_groups"] + dup_analysis["conflicting_label_duplicate_groups"]:
        sub = valid_df[valid_df["image_id"].isin(grp["image_ids"])]
        grp["predictions"] = sub[["image_id", "ground_truth_grade", "regression_score", "predicted_grade"]].to_dict(
            orient="records"
        )

    full_metrics["duplicate_sensitivity_analysis"] = dup_analysis
    (output_dir / "idrid_metrics_full_413.json").write_text(
        json.dumps(full_metrics, indent=2), encoding="utf-8"
    )
    (output_dir / "idrid_metrics_dedup_406.json").write_text(
        json.dumps(dedup_metrics, indent=2), encoding="utf-8"
    )

    # Generate representative Grad-CAM samples (correct & incorrect across grades)
    correct_samples = valid_df[valid_df["ground_truth_grade"] == valid_df["predicted_grade_idx"]]
    wrong_samples = valid_df[valid_df["ground_truth_grade"] != valid_df["predicted_grade_idx"]].copy()
    wrong_samples["abs_err"] = (wrong_samples["ground_truth_grade"] - wrong_samples["predicted_grade_idx"]).abs()
    wrong_samples = wrong_samples.sort_values("abs_err", ascending=False)

    selected_samples: list[pd.Series] = []
    # Pick up to 3 representative correct (different grades) and up to 3 notable incorrect
    for g in (0, 2, 4):
        sub = correct_samples[correct_samples["ground_truth_grade"] == g]
        if not sub.empty:
            selected_samples.append(sub.iloc[0])
    for _, wrow in wrong_samples.head(3).iterrows():
        selected_samples.append(wrow)

    gradcam_records = []
    manifest_lookup = manifest_df.set_index("image_id")["file_path"].to_dict()
    for srow in selected_samples:
        iid = str(srow["image_id"])
        ipath = BACKEND_ROOT / str(manifest_lookup[iid])
        cam_out = service.predict_from_bytes(ipath.read_bytes(), generate_gradcam=True)
        gradcam_records.append(
            {
                "image_id": iid,
                "ground_truth_grade": int(srow["ground_truth_grade"]),
                "predicted_grade": cam_out.predicted_grade,
                "regression_score": cam_out.regression_score,
                "correct": int(srow["ground_truth_grade"]) == GRADE_TO_IDX[cam_out.predicted_grade],
                "gradcam_storage_key": cam_out.gradcam_storage_key,
            }
        )

    (output_dir / "idrid_gradcam_samples.json").write_text(
        json.dumps(gradcam_records, indent=2), encoding="utf-8"
    )

    return {
        "predictions_csv": str(pred_csv),
        "full_metrics": full_metrics,
        "dedup_metrics": dedup_metrics,
        "gradcam_samples": gradcam_records,
        "inference_errors": int((pred_df["error"] != "").sum()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Phase 10 IDRiD external evaluation")
    parser.add_argument("--manifest", type=Path, default=BACKEND_ROOT / "ml" / "manifests" / "idrid_manifest.csv")
    parser.add_argument("--checkpoint", type=Path, default=BACKEND_ROOT / "ml" / "checkpoints" / "drdetect_best.ckpt")
    parser.add_argument("--output-dir", type=Path, default=BACKEND_ROOT / "ml" / "evaluation")
    parser.add_argument("--gradcam-dir", type=Path, default=BACKEND_ROOT / "storage" / "eval_gradcam")
    args = parser.parse_args()

    res = run_idrid_evaluation(
        manifest_csv=args.manifest,
        checkpoint_path=args.checkpoint,
        output_dir=args.output_dir,
        gradcam_dir=args.gradcam_dir,
    )
    print(json.dumps({
        "inference_errors": res["inference_errors"],
        "full_413_qwk": res["full_metrics"]["quadratic_weighted_kappa"],
        "dedup_406_qwk": res["dedup_metrics"]["quadratic_weighted_kappa"],
        "gradcam_samples_count": len(res["gradcam_samples"]),
    }, indent=2))


if __name__ == "__main__":
    main()
