"""Tests for Phase 10 IDRiD cohort deduplication and evaluation metric calculations."""

from pathlib import Path

import pandas as pd
import pytest

from app.config import BACKEND_ROOT
from ml.evaluation.evaluate_idrid import (
    build_deduplicated_cohort,
    compute_cohort_metrics,
    wilson_ci,
)


def test_wilson_ci_bounds() -> None:
    lo, hi = wilson_ci(80, 100)
    assert 0.0 <= lo < 0.8 < hi <= 1.0
    assert wilson_ci(0, 0) == (0.0, 0.0)


def test_dedup_cohort_produces_406_unique_images() -> None:
    pred_csv = BACKEND_ROOT / "ml" / "evaluation" / "idrid_predictions.csv"
    if not pred_csv.is_file():
        pytest.skip("idrid_predictions.csv not generated yet")

    df = pd.read_csv(pred_csv)
    assert len(df) == 413

    dedup_df, analysis = build_deduplicated_cohort(df)
    assert len(dedup_df) == 406
    assert dedup_df["sha256"].nunique() == 406
    assert len(analysis["same_label_duplicate_groups"]) == 3
    assert len(analysis["conflicting_label_duplicate_groups"]) == 2
    assert analysis["total_excluded"] == 7

    metrics = compute_cohort_metrics(dedup_df, "test_dedup")
    assert metrics["n_images"] == 406
    assert len(metrics["confusion_matrix"]) == 5
    assert 0.0 <= metrics["quadratic_weighted_kappa"] <= 1.0
