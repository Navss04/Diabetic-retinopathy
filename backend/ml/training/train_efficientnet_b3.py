"""Offline EfficientNetB3 transfer-learning & fine-tuning pipeline for APTOS 2019."""

import argparse
import json
import os
import random
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, WeightedRandomSampler

from app.services.model_arch import DR_CLASSES, NUM_DR_CLASSES, build_efficientnet_b3
from app.services.preprocessing import EnhancementMode, PreprocessingConfig
from ml.dataset import (
    APTOSDataset,
    compute_class_distribution,
    compute_class_weights,
    load_aptos_dataframe,
    split_dataset,
)
from ml.evaluation.evaluate import evaluate_predictions

ImbalanceMode = Literal["none", "class_weights", "weighted_sampler"]


@dataclass
class TrainConfig:
    csv_path: Path
    images_dir: Path
    output_dir: Path = Path("ml/checkpoints/run_default")
    model_version: str = "effnet_b3_aptos_v1"
    epochs: int = 15
    freeze_epochs: int = 3
    batch_size: int = 16
    head_lr: float = 3e-4
    backbone_lr: float = 5e-5
    weight_decay: float = 1e-4
    dropout: float = 0.3
    enhancement: EnhancementMode = "clahe"
    target_size: int = 300
    imbalance_mode: ImbalanceMode = "class_weights"
    val_size: float = 0.15
    test_size: float = 0.15
    seed: int = 42
    num_workers: int = 0
    device: str = "cuda" if torch.cuda.is_available() else "cpu"


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def set_backbone_trainable(model: nn.Module, trainable: bool) -> None:
    for name, param in model.named_parameters():
        if not name.startswith("classifier."):
            param.requires_grad = trainable


def build_optimizer(model: nn.Module, cfg: TrainConfig, backbone_unfrozen: bool) -> torch.optim.Optimizer:
    head_params = [p for n, p in model.named_parameters() if n.startswith("classifier.") and p.requires_grad]
    if not backbone_unfrozen:
        return torch.optim.AdamW(head_params, lr=cfg.head_lr, weight_decay=cfg.weight_decay)

    backbone_params = [p for n, p in model.named_parameters() if not n.startswith("classifier.") and p.requires_grad]
    return torch.optim.AdamW(
        [
            {"params": backbone_params, "lr": cfg.backbone_lr},
            {"params": head_params, "lr": cfg.head_lr},
        ],
        weight_decay=cfg.weight_decay,
    )


def run_training(cfg: TrainConfig) -> dict:
    """Train and fine-tune EfficientNetB3 on APTOS-formatted data and save best checkpoint."""
    set_seed(cfg.seed)
    cfg.output_dir.mkdir(parents=True, exist_ok=True)
    device = torch.device(cfg.device)

    df = load_aptos_dataframe(cfg.csv_path, cfg.images_dir, verify_files=True)
    splits = split_dataset(df, val_size=cfg.val_size, test_size=cfg.test_size, seed=cfg.seed)

    pp_cfg = PreprocessingConfig(
        target_size=cfg.target_size,
        enhancement=cfg.enhancement,
    )

    dist_report = {
        "full": compute_class_distribution(df),
        "train": compute_class_distribution(splits.train),
        "val": compute_class_distribution(splits.val),
        "test": compute_class_distribution(splits.test),
        "used_patient_grouping": splits.used_patient_grouping,
    }
    (cfg.output_dir / "class_distribution.json").write_text(
        json.dumps(dist_report, indent=2), encoding="utf-8"
    )

    train_ds = APTOSDataset(splits.train, preprocessing_config=pp_cfg, augment=True, seed=cfg.seed)
    val_ds = APTOSDataset(splits.val, preprocessing_config=pp_cfg, augment=False)

    sampler = None
    shuffle = True
    if cfg.imbalance_mode == "weighted_sampler":
        class_weights = compute_class_weights(splits.train["diagnosis"].tolist())
        sample_weights = [float(class_weights[lbl]) for lbl in splits.train["diagnosis"].tolist()]
        sampler = WeightedRandomSampler(sample_weights, num_samples=len(sample_weights), replacement=True)
        shuffle = False

    train_loader = DataLoader(
        train_ds,
        batch_size=cfg.batch_size,
        shuffle=shuffle,
        sampler=sampler,
        num_workers=cfg.num_workers,
    )
    val_loader = DataLoader(
        val_ds,
        batch_size=cfg.batch_size,
        shuffle=False,
        num_workers=cfg.num_workers,
    )

    loss_weights = None
    if cfg.imbalance_mode == "class_weights":
        loss_weights = compute_class_weights(splits.train["diagnosis"].tolist()).to(device)
    criterion = nn.CrossEntropyLoss(weight=loss_weights)

    model = build_efficientnet_b3(
        num_classes=NUM_DR_CLASSES,
        pretrained_backbone=True,
        dropout=cfg.dropout,
    ).to(device)

    freeze_initially = cfg.freeze_epochs > 0
    set_backbone_trainable(model, trainable=not freeze_initially)
    optimizer = build_optimizer(model, cfg, backbone_unfrozen=not freeze_initially)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, cfg.epochs))

    serializable_cfg = {k: str(v) if isinstance(v, Path) else v for k, v in asdict(cfg).items()}
    (cfg.output_dir / "training_config.json").write_text(
        json.dumps(serializable_cfg, indent=2), encoding="utf-8"
    )

    best_qwk = -1.0
    history: list[dict] = []
    candidate_path = cfg.output_dir / ".best_candidate.pt"
    tmp_path = cfg.output_dir / ".best_candidate.pt.tmp"
    checkpoint_path = cfg.output_dir / "best_model.pt"

    if cfg.epochs < 1:
        raise ValueError("epochs must be >= 1 to produce a trained checkpoint")

    for epoch in range(1, cfg.epochs + 1):
        if freeze_initially and epoch == cfg.freeze_epochs + 1:
            set_backbone_trainable(model, trainable=True)
            optimizer = build_optimizer(model, cfg, backbone_unfrozen=True)
            scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
                optimizer, T_max=max(1, cfg.epochs - cfg.freeze_epochs)
            )

        model.train()
        running_loss = 0.0
        n_batches = 0
        for images, labels in train_loader:
            images = images.to(device)
            labels = labels.to(device)

            optimizer.zero_grad(set_to_none=True)
            logits = model(images)
            loss = criterion(logits, labels)
            loss.backward()
            optimizer.step()

            running_loss += float(loss.item())
            n_batches += 1

        if n_batches == 0:
            raise RuntimeError("Training loader yielded 0 batches; aborting without saving checkpoint")

        scheduler.step()
        train_loss = running_loss / n_batches

        # Validation pass
        model.eval()
        val_probs: list[np.ndarray] = []
        val_labels: list[np.ndarray] = []
        with torch.no_grad():
            for images, labels in val_loader:
                logits = model(images.to(device))
                probs = F.softmax(logits, dim=1).cpu().numpy()
                val_probs.append(probs)
                val_labels.append(labels.numpy())

        val_metrics = evaluate_predictions(np.concatenate(val_labels), np.concatenate(val_probs))
        val_qwk = float(val_metrics["quadratic_weighted_kappa"])

        epoch_record = {
            "epoch": epoch,
            "train_loss": round(train_loss, 4),
            "val_accuracy": val_metrics["accuracy"],
            "val_macro_f1": val_metrics["macro_f1"],
            "val_qwk": val_qwk,
        }
        history.append(epoch_record)

        if val_qwk >= best_qwk:
            best_qwk = val_qwk
            torch.save(
                {
                    "model_name": "efficientnet_b3",
                    "model_version": cfg.model_version,
                    "num_classes": NUM_DR_CLASSES,
                    "class_names": list(DR_CLASSES),
                    "trained_on_dr": True,
                    "training_completed": False,
                    "is_calibrated": False,
                    "state_dict": model.state_dict(),
                    "preprocessing_config": pp_cfg.to_dict(),
                    "train_config": serializable_cfg,
                    "val_metrics": val_metrics,
                    "epoch": epoch,
                },
                tmp_path,
            )
            os.replace(tmp_path, candidate_path)

    # Promote candidate to best_model.pt only after full training completes cleanly
    final_payload = torch.load(candidate_path, map_location="cpu", weights_only=False)
    final_payload["training_completed"] = True
    final_tmp = cfg.output_dir / "best_model.pt.tmp"
    torch.save(final_payload, final_tmp)
    os.replace(final_tmp, checkpoint_path)
    if candidate_path.exists():
        candidate_path.unlink()

    (cfg.output_dir / "history.json").write_text(json.dumps(history, indent=2), encoding="utf-8")
    return {
        "best_val_qwk": best_qwk,
        "checkpoint_path": str(checkpoint_path),
        "epochs_completed": cfg.epochs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train EfficientNetB3 on APTOS 2019 DR dataset")
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--images-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("ml/checkpoints/run_default"))
    parser.add_argument("--model-version", type=str, default="effnet_b3_aptos_v1")
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--freeze-epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--head-lr", type=float, default=3e-4)
    parser.add_argument("--backbone-lr", type=float, default=5e-5)
    parser.add_argument("--enhancement", choices=["none", "ben_graham", "clahe"], default="clahe")
    parser.add_argument(
        "--imbalance-mode",
        choices=["none", "class_weights", "weighted_sampler"],
        default="class_weights",
    )
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    cfg = TrainConfig(
        csv_path=args.csv,
        images_dir=args.images_dir,
        output_dir=args.output_dir,
        model_version=args.model_version,
        epochs=args.epochs,
        freeze_epochs=args.freeze_epochs,
        batch_size=args.batch_size,
        head_lr=args.head_lr,
        backbone_lr=args.backbone_lr,
        enhancement=args.enhancement,
        imbalance_mode=args.imbalance_mode,
        seed=args.seed,
    )
    summary = run_training(cfg)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
