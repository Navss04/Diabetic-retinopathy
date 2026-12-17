"""APTOS 2019 dataset loading, patient-safe splitting, class distribution, and PyTorch Dataset."""

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np
import pandas as pd
import torch
from sklearn.model_selection import StratifiedGroupKFold, StratifiedShuffleSplit
from torch.utils.data import Dataset

from app.services.model_arch import DR_CLASSES, NUM_DR_CLASSES
from app.services.preprocessing import PreprocessingConfig, preprocess_bgr_image

IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".tif", ".tiff")


@dataclass(frozen=True)
class DatasetSplits:
    train: pd.DataFrame
    val: pd.DataFrame
    test: pd.DataFrame
    used_patient_grouping: bool


def resolve_image_path(images_dir: Path, id_code: str) -> Path:
    """Resolve an APTOS id_code to an existing image file path."""
    direct = images_dir / id_code
    if direct.is_file():
        return direct
    for ext in IMAGE_EXTENSIONS:
        candidate = images_dir / f"{id_code}{ext}"
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"Image for id_code='{id_code}' not found in {images_dir}")


def load_aptos_dataframe(csv_path: Path, images_dir: Path, verify_files: bool = True) -> pd.DataFrame:
    """Load and validate an APTOS 2019-formatted CSV."""
    df = pd.read_csv(csv_path)
    required = {"id_code", "diagnosis"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"CSV missing required columns: {sorted(missing)}")

    df = df.copy()
    df["id_code"] = df["id_code"].astype(str).str.strip()
    if df["id_code"].duplicated().any():
        dups = df.loc[df["id_code"].duplicated(), "id_code"].tolist()[:5]
        raise ValueError(f"CSV contains duplicate id_code entries (e.g. {dups})")
    df["diagnosis"] = df["diagnosis"].astype(int)

    if not df["diagnosis"].between(0, NUM_DR_CLASSES - 1).all():
        raise ValueError("All diagnosis labels must be integers in [0, 4]")

    if verify_files:
        df["image_path"] = [
            str(resolve_image_path(images_dir, code)) for code in df["id_code"]
        ]
    else:
        df["image_path"] = [str(images_dir / f"{code}.png") for code in df["id_code"]]

    return df


def compute_class_distribution(df: pd.DataFrame) -> dict[str, dict[str, float | int]]:
    """Return per-class counts and percentages for diagnosis labels 0..4."""
    total = max(1, len(df))
    counts = df["diagnosis"].value_counts().to_dict()
    report: dict[str, dict[str, float | int]] = {}
    for idx, name in enumerate(DR_CLASSES):
        count = int(counts.get(idx, 0))
        report[name] = {
            "label": idx,
            "count": count,
            "percentage": round((count / total) * 100.0, 2),
        }
    return report


def compute_class_weights(labels: Iterable[int]) -> torch.Tensor:
    """Compute inverse-frequency class weights normalized around 1.0."""
    arr = np.asarray(list(labels), dtype=np.int64)
    counts = np.bincount(arr, minlength=NUM_DR_CLASSES).astype(np.float32)
    counts = np.maximum(counts, 1.0)
    weights = len(arr) / (NUM_DR_CLASSES * counts)
    weights = weights / weights.mean()
    return torch.tensor(weights, dtype=torch.float32)


def split_dataset(
    df: pd.DataFrame,
    val_size: float = 0.15,
    test_size: float = 0.15,
    seed: int = 42,
    patient_col: str | None = None,
) -> DatasetSplits:
    """Create reproducible train/val/test splits with optional patient-level grouping."""
    if val_size <= 0 or test_size <= 0 or (val_size + test_size) >= 1.0:
        raise ValueError("val_size and test_size must be > 0 and sum to < 1.0")

    detected_patient_col = patient_col
    if detected_patient_col is None:
        for candidate in ("patient_id", "patient_identifier"):
            if candidate in df.columns:
                detected_patient_col = candidate
                break

    y = df["diagnosis"].to_numpy()

    if detected_patient_col and detected_patient_col in df.columns:
        groups = df[detected_patient_col].astype(str).to_numpy()
        n_groups = len(np.unique(groups))
        if n_groups < 3:
            raise ValueError("Need at least 3 distinct patient groups for train/val/test split")

        # First carve out test split using StratifiedGroupKFold
        n_splits_test = max(2, round(1.0 / test_size))
        sgkf_test = StratifiedGroupKFold(n_splits=n_splits_test, shuffle=True, random_state=seed)
        train_val_idx, test_idx = next(sgkf_test.split(df, y, groups))

        train_val_df = df.iloc[train_val_idx].reset_index(drop=True)
        test_df = df.iloc[test_idx].reset_index(drop=True)

        rel_val = val_size / (1.0 - test_size)
        n_splits_val = max(2, round(1.0 / rel_val))
        sgkf_val = StratifiedGroupKFold(n_splits=n_splits_val, shuffle=True, random_state=seed + 1)
        tr_idx, val_idx = next(
            sgkf_val.split(
                train_val_df,
                train_val_df["diagnosis"].to_numpy(),
                train_val_df[detected_patient_col].astype(str).to_numpy(),
            )
        )
        train_df = train_val_df.iloc[tr_idx].reset_index(drop=True)
        val_df = train_val_df.iloc[val_idx].reset_index(drop=True)
        return DatasetSplits(train=train_df, val=val_df, test=test_df, used_patient_grouping=True)

    # Stratified split when no patient_id column is provided
    sss_test = StratifiedShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    train_val_idx, test_idx = next(sss_test.split(df, y))
    train_val_df = df.iloc[train_val_idx].reset_index(drop=True)
    test_df = df.iloc[test_idx].reset_index(drop=True)

    rel_val = val_size / (1.0 - test_size)
    sss_val = StratifiedShuffleSplit(n_splits=1, test_size=rel_val, random_state=seed + 1)
    tr_idx, val_idx = next(sss_val.split(train_val_df, train_val_df["diagnosis"].to_numpy()))
    train_df = train_val_df.iloc[tr_idx].reset_index(drop=True)
    val_df = train_val_df.iloc[val_idx].reset_index(drop=True)
    return DatasetSplits(train=train_df, val=val_df, test=test_df, used_patient_grouping=False)


class APTOSDataset(Dataset):
    """PyTorch Dataset for APTOS 2019 retinal fundus images."""

    def __init__(
        self,
        df: pd.DataFrame,
        preprocessing_config: PreprocessingConfig | None = None,
        augment: bool = False,
        seed: int = 42,
    ) -> None:
        self.df = df.reset_index(drop=True)
        self.preprocessing_config = preprocessing_config or PreprocessingConfig()
        self.augment = augment
        self.rng = np.random.default_rng(seed)

    def __len__(self) -> int:
        return len(self.df)

    def _augment_bgr(self, bgr: np.ndarray) -> np.ndarray:
        if self.rng.random() < 0.5:
            bgr = cv2.flip(bgr, 1)
        if self.rng.random() < 0.5:
            bgr = cv2.flip(bgr, 0)
        k_rot = int(self.rng.integers(0, 4))
        if k_rot:
            bgr = np.rot90(bgr, k_rot).copy()
        return bgr

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, int]:
        row = self.df.iloc[idx]
        bgr = cv2.imread(str(row["image_path"]), cv2.IMREAD_COLOR)
        if bgr is None:
            raise FileNotFoundError(f"Could not read image at {row['image_path']}")
        if self.augment:
            bgr = self._augment_bgr(bgr)
        _, tensor = preprocess_bgr_image(bgr, self.preprocessing_config)
        return tensor, int(row["diagnosis"])
