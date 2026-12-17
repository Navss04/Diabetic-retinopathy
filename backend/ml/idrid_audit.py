"""IDRiD Disease Grading dataset inspection, exposure audit, and manifest generator."""

import argparse
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import cv2
import pandas as pd

from app.services.model_arch import DR_CLASSES, NUM_DR_CLASSES

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".tif", ".tiff")


@dataclass(frozen=True)
class IDRiDManifestRecord:
    image_id: str
    official_split: str
    file_path: str
    ground_truth_grade: int | None
    width: int | None
    height: int | None
    image_format: str | None
    sha256: str | None
    evaluation_eligibility: str


def _resolve_image(images_dir: Path, image_id: str) -> Path | None:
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


def _parse_idrid_labels_csv(csv_path: Path) -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    id_col = next((c for c in ("Image name", "image_id", "id_code") if c in df.columns), None)
    grade_col = next(
        (c for c in ("Retinopathy grade", "label", "diagnosis") if c in df.columns), None
    )
    if id_col is None or grade_col is None:
        raise ValueError(f"Unsupported IDRiD labels CSV columns: {list(df.columns)}")
    out = pd.DataFrame(
        {
            "image_id": df[id_col].astype(str).str.strip(),
            "grade": df[grade_col].astype(int),
        }
    )
    return out


def inspect_idrid_dataset(
    train_labels_csv: Path | None = None,
    train_images_dir: Path | None = None,
    test_labels_csv: Path | None = None,
    test_images_dir: Path | None = None,
) -> dict[str, Any]:
    """Inspect local IDRiD Disease Grading splits and assign leakage-aware eligibility."""
    records: list[IDRiDManifestRecord] = []
    missing_images: list[str] = []
    corrupted_images: list[str] = []
    sha256_to_ids: dict[str, list[str]] = {}
    grade_counts: dict[str, dict[int, int]] = {}

    split_specs = [
        ("idrid_grading_train", train_labels_csv, train_images_dir, "eligible_independent_external"),
        ("idrid_grading_test", test_labels_csv, test_images_dir, "eligible_reproduction_only_upstream_exposed"),
    ]

    for split_name, csv_path, img_dir, default_eligibility in split_specs:
        if csv_path is None or img_dir is None:
            continue
        df = _parse_idrid_labels_csv(csv_path)
        counts = {i: 0 for i in range(NUM_DR_CLASSES)}

        for _, row in df.iterrows():
            img_id = str(row["image_id"])
            grade = int(row["grade"])
            if 0 <= grade < NUM_DR_CLASSES:
                counts[grade] += 1

            img_path = _resolve_image(img_dir, img_id)
            if img_path is None:
                missing_images.append(img_id)
                records.append(
                    IDRiDManifestRecord(
                        image_id=img_id,
                        official_split=split_name,
                        file_path="",
                        ground_truth_grade=grade,
                        width=None,
                        height=None,
                        image_format=None,
                        sha256=None,
                        evaluation_eligibility="ineligible_missing_or_corrupt",
                    )
                )
                continue

            img = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
            if img is None:
                corrupted_images.append(img_id)
                records.append(
                    IDRiDManifestRecord(
                        image_id=img_id,
                        official_split=split_name,
                        file_path=str(img_path),
                        ground_truth_grade=grade,
                        width=None,
                        height=None,
                        image_format=img_path.suffix.lower().lstrip("."),
                        sha256=None,
                        evaluation_eligibility="ineligible_missing_or_corrupt",
                    )
                )
                continue

            h, w = img.shape[:2]
            sha = _compute_sha256(img_path)
            sha256_to_ids.setdefault(sha, []).append(img_id)

            records.append(
                IDRiDManifestRecord(
                    image_id=img_id,
                    official_split=split_name,
                    file_path=str(img_path),
                    ground_truth_grade=grade,
                    width=w,
                    height=h,
                    image_format=img_path.suffix.lower().lstrip("."),
                    sha256=sha,
                    evaluation_eligibility=default_eligibility,
                )
            )
        grade_counts[split_name] = counts

    duplicate_sha = {k: v for k, v in sha256_to_ids.items() if len(v) > 1}
    independent_count = sum(
        1 for r in records if r.evaluation_eligibility == "eligible_independent_external"
    )
    reproduction_count = sum(
        1
        for r in records
        if r.evaluation_eligibility == "eligible_reproduction_only_upstream_exposed"
    )

    distributions = {}
    for split_name, counts in grade_counts.items():
        total = max(1, sum(counts.values()))
        distributions[split_name] = {
            DR_CLASSES[i]: {
                "grade": i,
                "count": counts[i],
                "percentage": round((counts[i] / total) * 100.0, 2),
            }
            for i in range(NUM_DR_CLASSES)
        }

    return {
        "summary": {
            "total_records": len(records),
            "eligible_independent_external": independent_count,
            "eligible_reproduction_only_upstream_exposed": reproduction_count,
            "missing_images_count": len(missing_images),
            "corrupted_images_count": len(corrupted_images),
            "duplicate_sha256_groups_count": len(duplicate_sha),
        },
        "class_distribution": distributions,
        "quality_issues": {
            "missing_images": missing_images,
            "corrupted_images": corrupted_images,
            "duplicate_sha256": duplicate_sha,
        },
        "manifest": [asdict(r) for r in records],
    }


def write_idrid_manifest(audit_result: dict[str, Any], output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_csv = output_dir / "idrid_manifest.csv"
    report_json = output_dir / "idrid_audit_report.json"

    pd.DataFrame(audit_result["manifest"]).to_csv(manifest_csv, index=False)
    report_payload = {k: v for k, v in audit_result.items() if k != "manifest"}
    report_json.write_text(json.dumps(report_payload, indent=2), encoding="utf-8")
    return manifest_csv, report_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect IDRiD Disease Grading dataset")
    parser.add_argument("--train-labels-csv", type=Path, default=None)
    parser.add_argument("--train-images-dir", type=Path, default=None)
    parser.add_argument("--test-labels-csv", type=Path, default=None)
    parser.add_argument("--test-images-dir", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=Path("ml/manifests"))
    args = parser.parse_args()

    result = inspect_idrid_dataset(
        train_labels_csv=args.train_labels_csv,
        train_images_dir=args.train_images_dir,
        test_labels_csv=args.test_labels_csv,
        test_images_dir=args.test_images_dir,
    )
    m_csv, r_json = write_idrid_manifest(result, args.output_dir)
    print(json.dumps({"manifest_csv": str(m_csv), "report_json": str(r_json), "summary": result["summary"]}, indent=2))


if __name__ == "__main__":
    main()
