"""Phase 11: IDRiD (n=406 deduplicated) error analysis, score distributions, and quality correlation."""

import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu, spearmanr

from app.config import BACKEND_ROOT
from app.services.drdetect_adapter import DRDETECT_BEST_CKPT_SHA256
from app.services.inference import DRInferenceService
from app.services.model_arch import DR_CLASSES
from app.services.preprocessing import assess_image_quality
from app.services.storage import PrivateStorageService
from ml.evaluation.evaluate_idrid import build_deduplicated_cohort


def categorize_error(gt: int, pred: int) -> str:
    if gt == pred:
        return "Correct"
    if gt == 0 and pred == 1:
        return "No DR -> Mild"
    if gt == 1 and pred == 0:
        return "Mild -> No DR"
    if gt == 2 and pred == 1:
        return "Moderate -> Mild"
    if gt == 3 and pred == 2:
        return "Severe -> Moderate"
    if gt == 4 and pred == 3:
        return "Proliferative -> Severe"
    return "Other incorrect"


def run_error_analysis(
    predictions_csv: Path,
    manifest_csv: Path,
    output_json: Path,
    gradcam_dir: Path,
    checkpoint_path: Path,
) -> dict[str, Any]:
    pred_df = pd.read_csv(predictions_csv)
    manifest_df = pd.read_csv(manifest_csv)
    dedup_df, _ = build_deduplicated_cohort(pred_df)

    dedup_df["gt"] = dedup_df["ground_truth_grade"].astype(int)
    dedup_df["pred"] = dedup_df["predicted_grade_idx"].astype(int)
    dedup_df["score"] = dedup_df["regression_score"].astype(float)
    dedup_df["abs_grade_err"] = (dedup_df["gt"] - dedup_df["pred"]).abs()
    dedup_df["signed_score_bias"] = dedup_df["score"] - dedup_df["gt"]
    dedup_df["is_correct"] = dedup_df["gt"] == dedup_df["pred"]
    dedup_df["error_category"] = [
        categorize_error(g, p) for g, p in zip(dedup_df["gt"], dedup_df["pred"])
    ]

    # 1. Error categorization
    errors_df = dedup_df[~dedup_df["is_correct"]].copy()
    cat_counts = errors_df["error_category"].value_counts().to_dict()
    other_df = errors_df[errors_df["error_category"] == "Other incorrect"]
    other_breakdown = {
        f"{DR_CLASSES[g]} ({g}) -> {DR_CLASSES[p]} ({p})": int(cnt)
        for (g, p), cnt in other_df.groupby(["gt", "pred"]).size().items()
    }

    # 2. Regression score distribution per ground-truth grade
    score_distributions: dict[str, dict[str, float | int]] = {}
    for g in range(5):
        sub = dedup_df[dedup_df["gt"] == g]["score"]
        score_distributions[f"{g}_{DR_CLASSES[g]}"] = {
            "count": int(len(sub)),
            "mean": round(float(sub.mean()), 4),
            "std": round(float(sub.std(ddof=1)), 4),
            "min": round(float(sub.min()), 4),
            "q25": round(float(sub.quantile(0.25)), 4),
            "median": round(float(sub.median()), 4),
            "q75": round(float(sub.quantile(0.75)), 4),
            "max": round(float(sub.max()), 4),
            "mean_bias_score_minus_gt": round(float(sub.mean() - g), 4),
        }

    # 3. Image quality metrics at 512px (fast, scale-consistent across 406 images)
    path_lookup = manifest_df.set_index("image_id")["file_path"].to_dict()
    qual_rows = []
    for _, row in dedup_df.iterrows():
        iid = str(row["image_id"])
        img_path = BACKEND_ROOT / str(path_lookup[iid])
        bgr = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
        bgr_512 = cv2.resize(bgr, (512, 512), interpolation=cv2.INTER_AREA)
        q = assess_image_quality(bgr_512)
        qual_rows.append(
            {
                "image_id": iid,
                "blur_score": q.blur_score,
                "brightness": q.brightness,
                "contrast": q.contrast,
                "quality_score": q.quality_score,
                "is_gradable_heuristic": q.is_gradable,
            }
        )
    qual_df = pd.DataFrame(qual_rows)
    merged = dedup_df.merge(qual_df, on="image_id")

    quality_correlations: dict[str, Any] = {}
    for metric in ("blur_score", "brightness", "contrast", "quality_score"):
        corr, p_val = spearmanr(merged[metric], merged["abs_grade_err"])
        c_vals = merged.loc[merged["is_correct"], metric]
        w_vals = merged.loc[~merged["is_correct"], metric]
        _, mw_p = mannwhitneyu(c_vals, w_vals, alternative="two-sided")
        quality_correlations[metric] = {
            "correct_mean": round(float(c_vals.mean()), 4),
            "incorrect_mean": round(float(w_vals.mean()), 4),
            "spearman_r_vs_abs_err": round(float(corr), 4),
            "spearman_p": round(float(p_val), 4),
            "mann_whitney_p": round(float(mw_p), 4),
        }

    # 4. Generate Grad-CAM for adjacent-grade errors (to complement existing correct & large errors)
    storage = PrivateStorageService(base_dir=gradcam_dir)
    service = DRInferenceService(
        weights_path=checkpoint_path,
        device="cpu",
        storage=storage,
        model_backend="drdetect_b0_regression",
        expected_sha256=DRDETECT_BEST_CKPT_SHA256,
    )
    adjacent_targets = [
        ("Moderate -> Mild", errors_df[errors_df["error_category"] == "Moderate -> Mild"].iloc[0]),
        ("Severe -> Moderate", errors_df[errors_df["error_category"] == "Severe -> Moderate"].iloc[0]),
        ("No DR -> Mild", errors_df[errors_df["error_category"] == "No DR -> Mild"].iloc[0]),
    ]
    adjacent_gradcam = []
    for label, srow in adjacent_targets:
        iid = str(srow["image_id"])
        ipath = BACKEND_ROOT / str(path_lookup[iid])
        cam_out = service.predict_from_bytes(ipath.read_bytes(), generate_gradcam=True)
        adjacent_gradcam.append(
            {
                "category": label,
                "image_id": iid,
                "ground_truth_grade": int(srow["gt"]),
                "predicted_grade": cam_out.predicted_grade,
                "regression_score": cam_out.regression_score,
                "gradcam_storage_key": cam_out.gradcam_storage_key,
            }
        )

    summary = {
        "cohort_size": int(len(dedup_df)),
        "correct_count": int(dedup_df["is_correct"].sum()),
        "misclassified_count": int(len(errors_df)),
        "adjacent_1_grade_errors": int((errors_df["abs_grade_err"] == 1).sum()),
        "multi_grade_errors_ge_2": int((errors_df["abs_grade_err"] >= 2).sum()),
        "error_categories": cat_counts,
        "other_incorrect_breakdown": other_breakdown,
        "score_distributions_by_gt": score_distributions,
        "quality_correlations": quality_correlations,
        "adjacent_gradcam_samples": adjacent_gradcam,
    }
    output_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    eval_dir = BACKEND_ROOT / "ml" / "evaluation"
    res = run_error_analysis(
        predictions_csv=eval_dir / "idrid_predictions.csv",
        manifest_csv=BACKEND_ROOT / "ml" / "manifests" / "idrid_manifest.csv",
        output_json=eval_dir / "idrid_error_analysis_406.json",
        gradcam_dir=BACKEND_ROOT / "storage" / "eval_gradcam",
        checkpoint_path=BACKEND_ROOT / "ml" / "checkpoints" / "drdetect_best.ckpt",
    )
    print(json.dumps(res, indent=2))
