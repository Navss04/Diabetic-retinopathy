# Phase 17.2 — Screening Page UI Redesign Report

> **Scope:** Redesigned `app/(authenticated)/screening/page.tsx` to match the Phase 17.1 healthcare AI design system (`#F8FAFC` / `#FFFFFF` / `#172B4D` / `#64748B` / `#2563EB` / `#E2E8F0`). No backend endpoints, database models, authentication, preprocessing, or ML weights/thresholds were modified. Both servers were stopped cleanly after verification.

---

## 1. Files Modified & Created

- **Modified:** `app/(authenticated)/screening/page.tsx`
- **Created:** `docs/ui-audit/redesigned/02-screening.png` (`1440 × 1000`)
- **Created:** `docs/ui-audit/redesigned/screening-redesign-report.md`

---

## 2. Before / After Design Summary

- **Before:** Single-column form card with an overlaid `<input type="file">`, `object-cover` preview (`h-48`, which cropped retinal margins), `✓` text bullets, and an `"Upload & Continue"` button.
- **After:**
  - Clean two-column responsive layout (`lg:grid-cols-12`):
    - **Left column:** `Patient & Study Information` card (`patient_name`, `patient_identifier`, `age`, `gender`, `eye_side`) and `Acquisition Guidelines` card using Lucide `CheckCircle2` icons.
    - **Right column:** Prominent drag-and-drop + `Browse Files` upload area (`PNG, JPG, TIFF, WEBP` up to `10 MB`), aspect-ratio-preserving `object-contain` preview container (`max-h-80 w-auto`), filename + size metadata bar with `Replace` / `Remove` buttons, and a `Run Screening` action button (`disabled` when no image is selected or while submitting).
  - **Research Disclaimers:** Subtle header badge (`Research Use Only · EfficientNet-B0 Ordinal Regression`) and footer disclaimer (`"Research Use Only. This system is not a clinically validated diagnostic tool. AI-generated outputs must not be used as a substitute for professional medical judgment."`).
  - **Submission Flow:** `Run Screening` uploads via `apiClient.uploadScreening`, runs `apiClient.runPrediction`, and navigates to `/cases/<id>` (with duplicate-submission prevention via `submitting` state).

---

## 3. Build & Test Results

- **Frontend TypeScript (`npx.cmd tsc --noEmit`):** Exited with code `0`.
- **Frontend Production Build (`npm.cmd run build`):** Exited with code `0` (`Next.js 16.1.6` Turbopack).
- **Backend Test Suite (`python -m pytest -v -p no:cacheprovider`):** **`46 passed, 1 warning in 42.24s`**.

---

## 4. Functional & Responsive Verification

- **Initial & Invalid File Handling (Browser):**
  - Verified `Run Screening` is disabled (`isDisabled: true`) when no image is selected.
  - Attached `invalid_test.txt`; verified error alert `"Unsupported file format. Please select a PNG, JPG, TIFF, or WEBP retinal image."` and `Run Screening` remained disabled.
- **Valid Image Preview (Browser):**
  - Attached `IDRiD_005.jpg` (`384.0 KB · image/jpeg`, CC BY 4.0); verified error cleared, `object-contain` preview rendered without cropping, and `Replace` / `Remove` buttons + `Run Screening` enabled cleanly.
- **Responsive Viewports (Browser):**
  - Verified `1440 × 1000`, `1280 × 800`, `768 × 1024`, and `375 × 812` with **zero horizontal overflow** (`0` console errors; `0` HTTP `500`/`502` responses; `/_vercel/insights/script.js` `404` outside Vercel only).
- **Submission & Inference:**
  - **Browser Webview Limitation:** Clicking `Run Screening` inside `webview_browser` aborted on `POST /api/screening/upload` with `net::ERR_ALPN_NEGOTIATION_FAILED` (`status: 0`), resetting the button and displaying `"Screening submission failed. Please verify the image and try again."` (transient `submitting` state could not be observed due to immediate webview abort).
  - **Next.js BFF Verification (`httpx`):** Submitting the identical `IDRiD_005.jpg` payload to `POST http://127.0.0.1:3000/api/screening/upload` succeeded (`201 Created`, case `a4a88796-e04a-4c8e-bdd8-1a4807bd158f`), and `POST /api/predict` returned `201 Created` (`predicted_grade: "Proliferative"`, `regression_score: 3.665`, `has_gradcam: True`).
