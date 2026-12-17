"""Tests for offline evaluation metrics and probability calibration."""

import numpy as np

from ml.evaluation.evaluate import (
    apply_temperature_scaling,
    evaluate_predictions,
    fit_temperature_scaling,
)


def test_evaluate_predictions_computes_all_metrics_and_calibration() -> None:
    y_true = np.array([0, 1, 2, 3, 4, 0, 1, 2, 3, 4])
    y_probs = np.array(
        [
            [0.85, 0.05, 0.05, 0.03, 0.02],
            [0.10, 0.75, 0.10, 0.03, 0.02],
            [0.05, 0.10, 0.70, 0.10, 0.05],
            [0.02, 0.05, 0.13, 0.72, 0.08],
            [0.01, 0.02, 0.05, 0.12, 0.80],
            [0.80, 0.10, 0.05, 0.03, 0.02],
            [0.08, 0.78, 0.08, 0.04, 0.02],
            [0.04, 0.08, 0.74, 0.10, 0.04],
            [0.03, 0.04, 0.10, 0.73, 0.10],
            [0.02, 0.03, 0.05, 0.10, 0.80],
        ]
    )

    metrics = evaluate_predictions(y_true, y_probs)
    assert metrics["accuracy"] == 1.0
    assert metrics["macro_f1"] == 1.0
    assert metrics["quadratic_weighted_kappa"] == 1.0
    assert metrics["roc_auc_ovr"] == 1.0
    assert metrics["referable_dr"]["sensitivity"] == 1.0
    assert metrics["referable_dr"]["specificity"] == 1.0
    assert len(metrics["confusion_matrix"]) == 5
    assert "expected_calibration_error" in metrics["calibration"]
    assert "multiclass_brier_score" in metrics["calibration"]
    assert len(metrics["calibration"]["reliability_bins"]) > 0


def test_temperature_scaling_fits_positive_scalar_and_produces_valid_probs() -> None:
    val_logits = np.array(
        [
            [4.0, 0.5, 0.1, 0.0, -1.0],
            [0.2, 3.5, 0.4, 0.0, -0.5],
            [-0.5, 0.3, 3.8, 0.5, 0.1],
            [-1.0, 0.0, 0.4, 3.2, 0.6],
            [-1.5, -0.5, 0.1, 0.5, 4.1],
        ]
    )
    val_labels = np.array([0, 1, 2, 3, 4])
    temp = fit_temperature_scaling(val_logits, val_labels)
    assert 0.05 <= temp <= 10.0

    probs = apply_temperature_scaling(val_logits, temp)
    assert probs.shape == (5, 5)
    assert np.allclose(probs.sum(axis=1), 1.0, atol=1e-5)
