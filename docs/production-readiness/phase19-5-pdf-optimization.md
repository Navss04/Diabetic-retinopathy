# Phase 19.5 — PDF Report Optimization

> **Scope:** Optimized temporary image copies embedded by `backend/app/services/report_pdf.py` during PDF generation and replaced the hardcoded `EfficientNetB3` Grad-CAM caption with the active prediction's `model_name`. Original uploaded retinal images and stored Grad-CAM files were not modified.

---

## 1. Original Problem & Root Cause

1. **Full-Resolution Lossless Embedding (`backend/app/services/report_pdf.py`):** `_build_rl_image` previously opened the full-resolution fundus image and Grad-CAM overlay (up to `4288 × 2848` pixels), converted both to `RGB` without downsampling, and re-encoded both as lossless `PNG` inside `BytesIO` before embedding them into `2.6 × 2.2` inch ReportLab frames (`~1649 DPI` effective resolution), producing `~17.6–28.7 MB` PDFs.
2. **Hardcoded Model Attribution:** Line `209` hardcoded `"Grad-CAM Overlay (EfficientNetB3)"` even when the prediction was produced by `drdetect_efficientnet_b0`.

---

## 2. Implementation Details

- **Downsampling (`PDF_IMAGE_TARGET_DPI = 300`):** `_build_rl_image` computes pixel bounds from the actual ReportLab frame (`2.6 × 2.2` inches at `300 DPI` = `780 × 660` max pixels) and downsamples larger images in memory using `PILImage.Resampling.LANCZOS` while preserving aspect ratio (`780 × 518` for `3:2` IDRiD images). Smaller images are never upscaled.
- **Encoding Selection:**
  - **Original retinal fundus photograph (`is_heatmap=False`):** Encoded as `JPEG` (`quality=88, optimize=True`, PDF `/DCTDecode`).
  - **Grad-CAM overlay (`is_heatmap=True`):** Encoded as lossless `PNG` (`optimize=True`, PDF `/FlateDecode`) at `300 DPI` so heatmap color gradients and edges remain free of JPEG chroma artifacts.
- **Resource Cleanup & Immutability:** Original files on disk are opened read-only; all resizing/encoding happens in `io.BytesIO` buffers that are explicitly closed in a `finally:` block after `doc.build(story)`.
- **Model Attribution:** Grad-CAM caption now renders `f"Grad-CAM Overlay ({model_label})"` using `prediction.model_name` (falling back to `"Active Model"` if empty).

---

## 3. Before-and-After PDF Measurements

Measured on representative persisted cases in `backend/data/off_by_one.db` (generating optimized PDFs into an isolated temporary directory so stored originals and existing reports were untouched):

| Case | Original Fundus File | Stored Grad-CAM PNG | Baseline PDF Size | Optimized PDF Size | Absolute Reduction | Percentage Reduction |
|---|---:|---:|---:|---:|---:|---:|
| `IDRiD-005` (`a4a88796...`) | `393,218` B | `9,374,148` B | `28,706,531` B | `899,856` B | `27,806,675` B | **96.87%** |
| `IDRiD-003` (`94d32b0e...`) | `281,144` B | `6,648,008` B | `17,597,578` B | `737,184` B | `16,860,394` B | **95.81%** |

---

## 4. Structural & Visual Integrity Verification

- Inspected the generated `IDRiD-005` PDF (`%PDF-1.4` header):
  - Embedded fundus XObject: `780 × 518` (`/ASCII85Decode /DCTDecode`, `/Length 44368`).
  - Embedded Grad-CAM XObject: `780 × 518` (`/ASCII85Decode /FlateDecode`, `/Length 851316`).
  - Original stored fundus JPEG (`393,218` B) and Grad-CAM PNG (`9,374,148` B) remained untouched.
  - All report sections, `RESEARCH & DECISION-SUPPORT USE ONLY` disclaimer, ordinal regression notes, and `drdetect_efficientnet_b0` attribution remained intact with no `EfficientNetB3` reference.
- **Note on visual inspection:** Embedded image dimensions, encoding filters, aspect ratio, and PDF stream integrity were verified programmatically; interactive desktop PDF viewer rendering was not separately screenshotted.

---

## 5. Backend Test Results

- **PDF Optimization Test (`python -m pytest tests/test_report_pdf.py -v -p no:cacheprovider`):** **`1 passed, 1 warning in 0.48s`**.
- **Full Backend Test Suite (`python -m pytest -v -p no:cacheprovider`):** **`73 passed, 1 warning in 51.70s`** (all 72 existing tests + `test_report_pdf.py`).
