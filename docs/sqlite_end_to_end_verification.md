# Authenticated Application & ML Workflow Verification — Off-by-One 2.0 (Phase 16.4)

> **Final Server State:** Both FastAPI (`uvicorn`) and Next.js (`next start`) were **stopped** cleanly after verification. The persistent SQLite database (`backend/data/off_by_one.db`) and private storage artifacts (`backend/storage/`) remain intact, and test account passwords were rotated to unprinted random values.

---

## 1. Workflow Step Results

| # | Workflow Step | Result | Observed Evidence & Notes |
|---|---|---|---|
| 1 | **Login** | **Passed** | `POST /api/auth/login` (`200 OK`) via `/login` in `1440×1000` browser; `Set-Cookie` verified `HttpOnly` (`httponly=True`). |
| 2 | **Dashboard Navigation** | **Passed** | Redirected to `/dashboard`, rendered 5 summary cards (`0` initially) and `Screening Cases` panel with `0` console/500/502 errors. |
| 3 | **Dashboard Statistics** | **Passed** | After completing case workflow, `/dashboard` updated to `Total Cases: 1`, `Resolved: 1`, `Moderate`, `N/A (Ordinal: 1.76/4.0)`. |
| 4 | **Screening Page** | **Passed** | `/screening` rendered patient fields, Research Use Only subtitle, `IDRiD_003.jpg` preview, and enabled `Upload & Continue`. |
| 5 | **Retinal Image Upload** | **Blocked (webview) / Passed (BFF)** | Clicking `Upload & Continue` inside `webview_browser` failed twice with `net::ERR_ALPN_NEGOTIATION_FAILED` (`status: 0`) on `multipart/form-data`. Uploading the identical `IDRiD_003.jpg` payload directly through Next.js BFF `POST http://127.0.0.1:3000/api/screening/upload` succeeded with `201 Created` (Case `94d32b0e-896a-40b1-8670-28161e670fb2`), confirming a webview multipart transport limitation rather than a backend/BFF defect. |
| 6 | **EfficientNet-B0 Inference** | **Passed** | Triggered in browser on `/cases/94d32b0e-896a-40b1-8670-28161e670fb2` (`POST /api/predict` -> `201 Created`). |
| 7 | **Prediction Persistence (SQLite)** | **Passed** | Persisted in `predictions` table (`drdetect_efficientnet_b0`, `ordinal_regression`, `regression_score=1.7622`, `Moderate`, `3853 ms`) and survived browser reload. |
| 8 | **Retinal Image Viewer** | **Passed** | Private image streamed via `/api/cases/94d32b0e-896a-40b1-8670-28161e670fb2/image` with zoom/pan/fit/reset controls. |
| 9 | **Grad-CAM Generation & Display** | **Passed** | Toggled between `Grad-CAM` (`/api/cases/.../gradcam`, `65%` opacity slider) and `Original`; PNG stored privately under `backend/storage/gradcam/`. |
| 10 | **Case Details Page** | **Passed** | Displayed patient info, viewer, ordinal score (`1.762 / 4.0` / `1.7622 / 4.00`), SHA-256 prefix `d68840814a7b...`, heuristic quality (`Low Quality`, `0.33`), and 4-step timeline. |
| 11 | **Clinician Review Submission** | **Passed** | Submitted `Moderate` + note `Phase 16.4 SQLite E2E verification — research sample only.`; displayed `Agrees with AI`. |
| 12 | **Review History & Persistence** | **Passed** | Survived `page.reload()` (`200 OK`); persisted in `clinician_reviews` (`1` row). |
| 13 | **PDF Report Generation & Download** | **Passed** | Generated report `e47ddd0e-3650-455e-a71f-becd09200a11` and downloaded `DR_Report_94d32b0e-896a-40b1-8670-28161e670fb2.pdf` (`17,597,578` bytes, `application/pdf`). |
| 14 | **Reports Page** | **Passed** | `/reports` displayed `Report e47ddd0e` with `Download PDF` and `Case` links. |
| 15 | **Resolved Cases Page** | **Passed** | Marked case `Resolved`; `/resolved` displayed `IDRiD Research Sample 003`, `Moderate`, `N/A (Ordinal: 1.76/4.0)`, `12/16/2026`. |
| 16 | **Logout** | **Passed** | Clicked `Sign Out` (`POST /api/auth/logout` -> `200 OK`); subsequent `/dashboard` visit redirected to `/login?next=%2Fdashboard` (`GET /api/auth/me` -> `401`). |

---

## 2. Actual Model Output & Database Persistence

- **Input Image:** Permitted CC BY 4.0 IDRiD fundus image `IDRiD_003.jpg`
- **Model:** `drdetect_efficientnet_b0` (`drdetect-dr-screening-best-ckpt`), `output_type: ordinal_regression`
- **Weights SHA-256:** `d68840814a7bfb0673ef965a0aa8d9bb1a3709bc38eb293fc9797ec5ec8a95dc`
- **Predicted Grade / Score:** `Moderate` (`regression_score = 1.7622`), latency `3853 ms` (matches Phase 10 offline `IDRiD_003` score `1.7622` identically).
- **SQLite Counts (`backend/data/off_by_one.db`):** `users=2`, `cases=1`, `predictions=1`, `clinician_reviews=1`, `reports=1`, `audit_logs=17`.
- **Private Storage Verified:** Original image, Grad-CAM PNG, and PDF report files all exist under `backend/storage/`.

---

## 3. Security & Access Control Verification

- **Unauthenticated API Requests:** `GET /api/cases/{id}`, `/image`, `/gradcam`, and `/api/report/{id}/download` all returned `401 Unauthorized`.
- **Cross-User IDOR Protection:** `doctor_live@offbyone.local` attempting `GET /api/cases/{id}`, `/image`, `/gradcam`, and `/api/report/{id}/download` for `admin@offbyone.local`'s case all returned `403 Forbidden`.
- **Cookie Security:** `Set-Cookie` on `/api/auth/login` verified `HttpOnly` (`httponly=True`); raw JWT never returned in JSON response body.

---

## 4. Authenticated Screenshots (`docs/ui-audit/authenticated/`)

- `docs/ui-audit/authenticated/01-dashboard.png`
- `docs/ui-audit/authenticated/02-screening.png`
- `docs/ui-audit/authenticated/03-case-details.png`
- `docs/ui-audit/authenticated/04-reports.png`
- `docs/ui-audit/authenticated/05-resolved.png`

---

## 5. Minor Observations & Remaining Blockers

1. **Webview Multipart Upload (`net::ERR_ALPN_NEGOTIATION_FAILED`):** `webview_browser` failed on `POST /api/screening/upload` (`IDRiD_003.jpg`), whereas `POST http://127.0.0.1:3000/api/screening/upload` via `httpx` succeeded (`201 Created`). Browser-side multipart upload should be re-checked in a standard desktop browser (Chrome/Edge) if demonstrating live uploads.
2. **Case Details Subtitle Copy (`app/(authenticated)/cases/[id]/page.tsx`):** Under `AI Model Output (Research & Decision-Support)`, the subtitle still reads `"Automated EfficientNetB3 screening output — separate from clinician assessment"` even when displaying `drdetect_efficientnet_b0` (`1.762 / 4.0`).
3. **Browser Errors:** `0` uncaught console errors and `0` HTTP `500`/`502` responses across all authenticated pages (`/_vercel/insights/script.js` `404` outside Vercel only).
