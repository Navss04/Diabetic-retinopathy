"""Offline evaluation metrics and probability calibration for DR classification."""

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn.functional as F
from sklearn.metrics import (
    accuracy_score,
    cohen_kappa_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
    roc_auc_score,
)
from torch.utils.data import DataLoader

from app.services.model_arch import DR_CLASSES, NUM_DR_CLASSES, build_efficientnet_b3
from app.services.preprocessing import PreprocessingConfig
from ml.dataset import APTOSDataset, load_aptos_dataframe, split_dataset


def fit_temperature_scaling(
    val_logits: np.ndarray, val_labels: np.ndarray, max_iter: int = 50
) -> float:
    """Fit a single positive temperature scalar T on validation logits only."""
    logits_t = torch.tensor(val_logits, dtype=torch.float32)
    labels_t = torch.tensor(val_labels, dtype=torch.long)
    log_temp = torch.nn.Parameter(torch.zeros(1))
    optimizer = torch.optim.LBFGS([log_temp], lr=0.05, max_iter=max_iter)
    nll = torch.nn.CrossEntropyLoss()

    def _closure() -> torch.Tensor:
        optimizer.zero_grad()
        temp = torch.exp(log_temp).clamp(min=0.05, max=10.0)
        loss = nll(logits_t / temp, labels_t)
        loss.backward()
        return loss

    optimizer.step(_closure)
    return round(float(torch.exp(log_temp).clamp(min=0.05, max=10.0).item()), 4)


def apply_temperature_scaling(logits: np.ndarray, temperature: float) -> np.ndarray:
    """Apply fitted temperature T to logits and return calibrated probabilities."""
    logits_t = torch.tensor(logits / max(1e-4, temperature), dtype=torch.float32)
    return F.softmax(logits_t, dim=1).numpy()


def compute_calibration_metrics(
    y_true: np.ndarray, y_probs: np.ndarray, n_bins: int = 10
) -> dict[str, Any]:
    """Compute Expected Calibration Error (ECE), multi-class Brier score, and reliability bins."""
    confidences = y_probs.max(axis=1)
    predictions = y_probs.argmax(axis=1)
    accuracies = (predictions == y_true).astype(np.float64)

    bin_edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    bins_report: list[dict[str, float | int]] = []
    n_samples = max(1, len(y_true))

    for i in range(n_bins):
        low, high = bin_edges[i], bin_edges[i + 1]
        if i == 0:
            mask = (confidences >= low) & (confidences <= high)
        else:
            mask = (confidences > low) & (confidences <= high)
        count = int(mask.sum())
        if count == 0:
            continue
        bin_acc = float(accuracies[mask].mean())
        bin_conf = float(confidences[mask].mean())
        ece += (count / n_samples) * abs(bin_acc - bin_conf)
        bins_report.append(
            {
                "bin_lower": round(float(low), 2),
                "bin_upper": round(float(high), 2),
                "count": count,
                "avg_confidence": round(bin_conf, 4),
                "empirical_accuracy": round(bin_acc, 4),
            }
        )

    one_hot = np.eye(NUM_DR_CLASSES, dtype=np.float64)[y_true]
    brier_score = float(np.mean(np.sum((y_probs - one_hot) ** 2, axis=1)))

    return {
        "expected_calibration_error": round(float(ece), 6),
        "multiclass_brier_score": round(brier_score, 6),
        "reliability_bins": bins_report,
    }


def evaluate_predictions(y_true: np.ndarray, y_probs: np.ndarray) -> dict[str, Any]:
    """Compute full classification, sensitivity/specificity, QWK, ROC-AUC, and calibration."""
    y_true = np.asarray(y_true, dtype=np.int64)
    y_probs = np.asarray(y_probs, dtype=np.float64)
    y_pred = y_probs.argmax(axis=1)

    labels = list(range(NUM_DR_CLASSES))
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=labels, zero_division=0
    )

    per_class: dict[str, dict[str, float | int]] = {}
    total = int(cm.sum())
    for idx, name in enumerate(DR_CLASSES):
        tp = int(cm[idx, idx])
        fn = int(cm[idx, :].sum() - tp)
        fp = int(cm[:, idx].sum() - tp)
        tn = int(total - tp - fn - fp)
        sensitivity = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        specificity = tn / (tn + fp) if (tn + fp) > 0 else 0.0
        per_class[name] = {
            "precision": round(float(precision[idx]), 4),
            "recall": round(float(recall[idx]), 4),
            "f1": round(float(f1[idx]), 4),
            "sensitivity": round(float(sensitivity), 4),
            "specificity": round(float(specificity), 4),
            "support": int(support[idx]),
        }

    # Referable DR (Moderate or worse: label >= 2)
    ref_true = (y_true >= 2).astype(np.int64)
    ref_pred = (y_pred >= 2).astype(np.int64)
    ref_tp = int(((ref_true == 1) & (ref_pred == 1)).sum())
    ref_fn = int(((ref_true == 1) & (ref_pred == 0)).sum())
    ref_fp = int(((ref_true == 0) & (ref_pred == 1)).sum())
    ref_tn = int(((ref_true == 0) & (ref_pred == 0)).sum())
    referable_dr = {
        "sensitivity": round(ref_tp / (ref_tp + ref_fn), 4) if (ref_tp + ref_fn) > 0 else 0.0,
        "specificity": round(ref_tn / (ref_tn + ref_fp), 4) if (ref_tn + ref_fp) > 0 else 0.0,
    }

    roc_auc_ovr: float | None = None
    if len(np.unique(y_true)) == NUM_DR_CLASSES:
        roc_auc_ovr = round(float(roc_auc_score(y_true, y_probs, multi_class="ovr")), 4)

    qwk = cohen_kappa_score(y_true, y_pred, labels=labels, weights="quadratic")

    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)), 4),
        "quadratic_weighted_kappa": round(float(qwk) if not np.isnan(qwk) else 0.0, 4),
        "roc_auc_ovr": roc_auc_ovr,
        "referable_dr": referable_dr,
        "per_class": per_class,
        "confusion_matrix": cm.tolist(),
        "calibration": compute_calibration_metrics(y_true, y_probs),
    }


def _collect_logits_and_labels(
    model: torch.nn.Module, loader: DataLoader, device: str
) -> tuple[np.ndarray, np.ndarray]:
    all_logits: list[np.ndarray] = []
    all_labels: list[np.ndarray] = []
    with torch.no_grad():
        for images, labels in loader:
            logits = model(images.to(device)).cpu().numpy()
            all_logits.append(logits)
            all_labels.append(labels.numpy())
    return np.concatenate(all_logits), np.concatenate(all_labels)


def evaluate_checkpoint(
    checkpoint_path: Path,
    csv_path: Path,
    images_dir: Path,
    split: str = "test",
    batch_size: int = 16,
    device: str = "cpu",
    seed: int = 42,
    fit_calibration_on_val: bool = True,
) -> dict[str, Any]:
    """Run offline evaluation of a saved DR checkpoint on the chosen split."""
    ckpt = torch.load(checkpoint_path, map_location=device, weights_only=False)
    if (
        not isinstance(ckpt, dict)
        or ckpt.get("trained_on_dr") is not True
        or ckpt.get("training_completed") is not True
    ):
        raise ValueError("Checkpoint is not a completed DR-trained checkpoint")

    pp_cfg = PreprocessingConfig(**(ckpt.get("preprocessing_config") or {}))
    df = load_aptos_dataframe(csv_path, images_dir, verify_files=True)
    splits = split_dataset(df, seed=seed)
    target_df = {"train": splits.train, "val": splits.val, "test": splits.test}[split]

    model = build_efficientnet_b3(num_classes=NUM_DR_CLASSES, pretrained_backbone=False)
    model.load_state_dict(ckpt["state_dict"], strict=True)
    model.to(device)
    model.eval()

    dataset = APTOSDataset(target_df, preprocessing_config=pp_cfg, augment=False)
    loader = DataLoader(dataset, batch_size=batch_size, shuffle=False, num_workers=0)
    logits, labels = _collect_logits_and_labels(model, loader, device)
    probs = apply_temperature_scaling(logits, temperature=1.0)

    metrics = evaluate_predictions(labels, probs)
    metrics["split"] = split
    metrics["num_samples"] = len(target_df)
    metrics["model_version"] = ckpt.get("model_version", "unknown")

    # Fit post-hoc temperature scaling strictly on validation data (never test)
    if fit_calibration_on_val and len(splits.val) > 0:
        val_ds = APTOSDataset(splits.val, preprocessing_config=pp_cfg, augment=False)
        val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False, num_workers=0)
        val_logits, val_labels = _collect_logits_and_labels(model, val_loader, device)
        temperature = fit_temperature_scaling(val_logits, val_labels)
        calibrated_probs = apply_temperature_scaling(logits, temperature=temperature)
        metrics["temperature_scaling"] = {
            "fitted_on": "val",
            "temperature": temperature,
            "calibrated_calibration": compute_calibration_metrics(labels, calibrated_probs),
        }

    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate a DR-trained EfficientNetB3 checkpoint")
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--images-dir", type=Path, required=True)
    parser.add_argument("--split", choices=["train", "val", "test"], default="test")
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--device", type=str, default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    results = evaluate_checkpoint(
        checkpoint_path=args.checkpoint,
        csv_path=args.csv,
        images_dir=args.images_dir,
        split=args.split,
        batch_size=args.batch_size,
        device=args.device,
        seed=args.seed,
    )
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
