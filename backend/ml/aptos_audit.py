"""APTOS 2019 dataset inspection, leakage audit, and reproducible manifest generator."""

import argparse
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import cv2
import pandas as pd

from app.services.model_arch import DR_CLASSES, NUM_DR_CLASSES

IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".tif", ".tiff")


@dataclass(frozen=True)
class ManifestRecord:
    image_id: str
    file_path: str
    ground_truth_grade: int | None
    width: int | None
    height: int | None
    image_format: str | None
    sha256: str | None
    dataset_split: str
    evaluation_eligibility: str


def _resolve_optional_image(images_dir: Path, image_id: str) -> Path | None:
    direct = images_dir / image_id
    if direct.is_file():
        return direct
    for ext in IMAGE_EXTENSIONS:
        candidate = images_dir / f"{image_id}{ext}"
        if candidate.is_file():
            return candidate
    return None


def _compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_and_build_manifest(
    train_csv: Path,
    train_images_dir: Path,
    test_csv: Path | None = None,
    test_images_dir: Path | None = None,
    known_training_ids: set[str] | None = None,
    checkpoint_trained_on_aptos_unknown_split: bool = True,
) -> dict[str, Any]:
    """Inspect APTOS 2019 files, audit leakage risk, and produce a reproducible manifest.

    Note: When evaluating a checkpoint trained on an unknown subset/fold of APTOS
    (checkpoint_trained_on_aptos_unknown_split=True and known_training_ids is None),
    all APTOS train.csv rows are conservatively marked `ineligible_unknown_fold_overlap`
    to prevent silent data leakage.
    """
    df = pd.read_csv(train_csv)
    if not {"id_code", "diagnosis"}.issubset(df.columns):
        raise ValueError("train.csv must contain 'id_code' and 'diagnosis' columns")

    duplicate_ids = df.loc[df["id_code"].astype(str).str.strip().duplicated(), "id_code"].astype(str).tolist()

    records: list[ManifestRecord] = []
    missing_images: list[str] = []
    corrupted_images: list[str] = []
    sha256_to_ids: dict[str, list[str]] = {}
    dimensions_summary: dict[str, int] = {}
    formats_summary: dict[str, int] = {}
    grade_counts: dict[int, int] = {i: 0 for i in range(NUM_DR_CLASSES)}

    for _, row in df.iterrows():
        img_id = str(row["id_code"]).strip()
        grade = int(row["diagnosis"])
        if 0 <= grade < NUM_DR_CLASSES:
            grade_counts[grade] += 1

        img_path = _resolve_optional_image(train_images_dir, img_id)
        if img_path is None:
            missing_images.append(img_id)
            records.append(
                ManifestRecord(
                    image_id=img_id,
                    file_path="",
                    ground_truth_grade=grade,
                    width=None,
                    height=None,
                    image_format=None,
                    sha256=None,
                    dataset_split="aptos_train_pool",
                    evaluation_eligibility="ineligible_missing_or_corrupt",
                )
            )
            continue

        img = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
        if img is None:
            corrupted_images.append(img_id)
            records.append(
                ManifestRecord(
                    image_id=img_id,
                    file_path=str(img_path),
                    ground_truth_grade=grade,
                    width=None,
                    height=None,
                    image_format=img_path.suffix.lower().lstrip("."),
                    sha256=None,
                    dataset_split="aptos_train_pool",
                    evaluation_eligibility="ineligible_missing_or_corrupt",
                )
            )
            continue

        h, w = img.shape[:2]
        dim_key = f"{w}x{h}"
        dimensions_summary[dim_key] = dimensions_summary.get(dim_key, 0) + 1
        fmt = img_path.suffix.lower().lstrip(".")
        formats_summary[fmt] = formats_summary.get(fmt, 0) + 1

        sha = _compute_sha256(img_path)
        sha256_to_ids.setdefault(sha, []).append(img_id)

        if known_training_ids is not None:
            if img_id in known_training_ids:
                split_name = "known_train"
                eligibility = "ineligible_known_training_data"
            else:
                split_name = "verified_held_out"
                eligibility = "eligible"
        elif checkpoint_trained_on_aptos_unknown_split:
            split_name = "aptos_train_pool"
            eligibility = "ineligible_unknown_fold_overlap"
        else:
            split_name = "verified_held_out"
            eligibility = "eligible"

        records.append(
            ManifestRecord(
                image_id=img_id,
                file_path=str(img_path),
                ground_truth_grade=grade,
                width=w,
                height=h,
                image_format=fmt,
                sha256=sha,
                dataset_split=split_name,
                evaluation_eligibility=eligibility,
            )
        )

    # Optional unlabeled Kaggle test_images inspection
    test_images_count = 0
    if test_csv is not None and test_csv.is_file() and test_images_dir is not None:
        test_df = pd.read_csv(test_csv)
        if "id_code" in test_df.columns:
            for _, row in test_df.iterrows():
                img_id = str(row["id_code"]).strip()
                img_path = _resolve_optional_image(test_images_dir, img_id)
                test_images_count += 1
                if img_path is None:
                    records.append(
                        ManifestRecord(
                            image_id=img_id,
                            file_path="",
                            ground_truth_grade=None,
                            width=None,
                            height=None,
                            image_format=None,
                            sha256=None,
                            dataset_split="aptos_test_unlabeled",
                            evaluation_eligibility="ineligible_missing_or_corrupt",
                        )
                    )
                    continue
                img = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
                w, h = (img.shape[1], img.shape[0]) if img is not None else (None, None)
                sha = _compute_sha256(img_path) if img is not None else None
                records.append(
                    ManifestRecord(
                        image_id=img_id,
                        file_path=str(img_path),
                        ground_truth_grade=None,
                        width=w,
                        height=h,
                        image_format=img_path.suffix.lower().lstrip("."),
                        sha256=sha,
                        dataset_split="aptos_test_unlabeled",
                        evaluation_eligibility="ineligible_unlabeled",
                    )
                )

    duplicate_sha256 = {k: v for k, v in sha256_to_ids.items() if len(v) > 1}
    total_train_rows = len(df)
    eligible_count = sum(1 for r in records if r.evaluation_eligibility == "eligible")

    nonzero_counts = [c for c in grade_counts.values() if c > 0]
    imbalance_ratio = (
        round(max(nonzero_counts) / min(nonzero_counts), 2) if nonzero_counts else 0.0
    )

    class_distribution = {
        DR_CLASSES[i]: {
            "grade": i,
            "count": grade_counts[i],
            "percentage": round((grade_counts[i] / max(1, total_train_rows)) * 100.0, 2),
        }
        for i in range(NUM_DR_CLASSES)
    }

    return {
        "summary": {
            "total_train_rows": total_train_rows,
            "total_test_rows": test_images_count,
            "eligible_for_evaluation": eligible_count,
            "missing_images_count": len(missing_images),
            "corrupted_images_count": len(corrupted_images),
            "duplicate_id_codes_count": len(duplicate_ids),
            "duplicate_sha256_groups_count": len(duplicate_sha256),
            "imbalance_ratio_max_min": imbalance_ratio,
        },
        "class_distribution": class_distribution,
        "quality_issues": {
            "missing_images": missing_images,
            "corrupted_images": corrupted_images,
            "duplicate_id_codes": duplicate_ids,
            "duplicate_sha256": duplicate_sha256,
        },
        "dimensions_summary": dimensions_summary,
        "formats_summary": formats_summary,
        "manifest": [asdict(r) for r in records],
    }


def write_manifest_outputs(audit_result: dict[str, Any], output_dir: Path) -> tuple[Path, Path]:
    """Write reproducible manifest.csv and audit_report.json to output_dir."""
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_csv = output_dir / "aptos_manifest.csv"
    report_json = output_dir / "aptos_audit_report.json"

    manifest_df = pd.DataFrame(audit_result["manifest"])
    manifest_df.to_csv(manifest_csv, index=False)

    report_payload = {k: v for k, v in audit_result.items() if k != "manifest"}
    report_json.write_text(json.dumps(report_payload, indent=2), encoding="utf-8")
    return manifest_csv, report_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect APTOS 2019 dataset and build leakage-safe manifest")
    parser.add_argument("--train-csv", type=Path, required=True)
    parser.add_argument("--train-images-dir", type=Path, required=True)
    parser.add_argument("--test-csv", type=Path, default=None)
    parser.add_argument("--test-images-dir", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=Path("ml/manifests"))
    args = parser.parse_args()

    result = inspect_and_build_manifest(
        train_csv=args.train_csv,
        train_images_dir=args.train_images_dir,
        test_csv=args.test_csv,
        test_images_dir=args.test_images_dir,
        known_training_ids=None,
        checkpoint_trained_on_aptos_unknown_split=True,
    )
    manifest_csv, report_json = write_manifest_outputs(result, args.output_dir)
    print(json.dumps({"manifest_csv": str(manifest_csv), "report_json": str(report_json), "summary": result["summary"]}, indent=2))


if __name__ == "__main__":
    main()
