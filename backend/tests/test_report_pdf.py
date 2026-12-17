"""Tests for Phase 19.5 PDF report image optimization and model attribution."""

import base64
import hashlib
import re
import uuid
import zlib
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image as PILImage

from app.models import Case, ClinicianReview, Prediction
from app.services.report_pdf import generate_case_report_pdf
from app.services.storage import PrivateStorageService


def _make_sample_image(path: Path, size: tuple[int, int], color: tuple[int, int, int]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = PILImage.new("RGB", size, color=color)
    # Add deterministic gradient/pattern so compression/resizing is realistic
    px = img.load()
    for y in range(0, size[1], 16):
        for x in range(0, size[0], 16):
            px[x, y] = ((x * 3) % 255, (y * 5) % 255, 180)
    img.save(path, format="PNG")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_pdf_optimizes_large_images_preserves_originals_and_uses_actual_model_name(
    tmp_path: Path,
) -> None:
    storage = PrivateStorageService(base_dir=tmp_path)
    orig_rel = "uploads/highres_fundus.png"
    cam_rel = "gradcam/highres_cam.png"

    orig_sha_before = _make_sample_image(storage.resolve_key(orig_rel), (2400, 1600), (80, 30, 20))
    cam_sha_before = _make_sample_image(storage.resolve_key(cam_rel), (2400, 1600), (30, 120, 200))

    now = datetime.now(timezone.utc)
    case_id = uuid.uuid4()
    doctor_id = uuid.uuid4()
    case = Case(
        id=case_id,
        doctor_id=doctor_id,
        patient_identifier="PAT-PDF-OPT",
        patient_name="PDF Optimization Test",
        age=58,
        gender="F",
        eye_side="OD",
        status="Resolved",
        image_storage_key=orig_rel,
        image_mime_type="image/png",
        image_sha256=orig_sha_before,
        created_at=now,
        resolved_at=now,
    )
    pred = Prediction(
        id=uuid.uuid4(),
        case_id=case_id,
        predicted_grade="Moderate",
        output_type="ordinal_regression",
        confidence=0.0,
        regression_score=1.82,
        probabilities_json={},
        quality_score=0.85,
        is_gradable=True,
        gradcam_storage_key=cam_rel,
        model_name="drdetect_efficientnet_b0",
        model_version="drdetect-b0-v1",
        weights_sha256="a" * 64,
        inference_time_ms=1500,
        created_at=now,
    )
    review = ClinicianReview(
        id=uuid.uuid4(),
        case_id=case_id,
        reviewer_id=doctor_id,
        clinician_grade="Moderate",
        agrees_with_ai=True,
        clinical_notes="Verified research output.",
        reviewed_at=now,
    )

    report_key = generate_case_report_pdf(
        case=case,
        prediction=pred,
        review=review,
        storage=storage,
        generated_by_name="Test Clinician",
    )

    pdf_path = storage.resolve_key(report_key)
    assert pdf_path.is_file()
    pdf_bytes = pdf_path.read_bytes()
    assert pdf_bytes.startswith(b"%PDF-")

    # Original stored images must remain byte-for-byte untouched
    assert hashlib.sha256(storage.resolve_key(orig_rel).read_bytes()).hexdigest() == orig_sha_before
    assert hashlib.sha256(storage.resolve_key(cam_rel).read_bytes()).hexdigest() == cam_sha_before

    # Decompress ReportLab ASCII85+FlateDecode PDF content streams to verify text and attribution
    decompressed = bytearray(pdf_bytes)
    for stream in re.findall(rb"stream\r?\n(.*?)endstream", pdf_bytes, re.S):
        raw = stream.strip().removesuffix(b"~>").strip()
        try:
            decompressed.extend(zlib.decompress(base64.a85decode(raw, adobe=False)))
        except Exception:
            try:
                decompressed.extend(zlib.decompress(raw))
            except Exception:
                pass
    searchable = bytes(decompressed)
    assert b"drdetect_efficientnet_b0" in searchable
    assert b"EfficientNetB3" not in searchable
    assert b"RESEARCH & DECISION-SUPPORT USE ONLY" in searchable

    # Embedded image XObjects must be downsampled to <= 780x660 (300 DPI for 2.6x2.2 in)
    xobjects = re.findall(rb"<<[^>]*?/Subtype /Image[^>]*?>>", pdf_bytes, re.S)
    assert len(xobjects) == 2
    assert b"/DCTDecode" in xobjects[0]
    assert b"/FlateDecode" in xobjects[1]
    for obj in xobjects:
        w = int(re.search(rb"/Width (\d+)", obj).group(1))
        h = int(re.search(rb"/Height (\d+)", obj).group(1))
        assert w <= 780 and h <= 660
        assert (w, h) == (780, 520)  # Preserves 3:2 aspect ratio of 2400x1600
