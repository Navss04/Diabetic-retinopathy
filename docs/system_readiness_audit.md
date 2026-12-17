# System Readiness Audit — Off-by-One 2.0 (Phase 13)

> **Scope & Disclaimer:** This audit evaluates whether **Off-by-One 2.0** is technically consistent, secure, reproducible, and ready for a **research demonstration**. It does **not** establish clinical readiness, diagnostic accuracy, or production/regulatory compliance.

---

## 1. End-to-End Workflow Audit

| Workflow Component | Status | Evidence & Notes |
|---|---|---|
| **User Login & Logout** | **Verified** | `POST /auth/login` (`backend/app/routers/auth.py`), `POST /api/auth/login` (`app/api/auth/login/route.ts`), `httpOnly` cookie `dr_token`, and logout route verified via `tests/test_auth.py` and Next.js route build. |
| **Image Upload & Validation** | **Verified** | `PrivateStorageService.save_fundus_image` (`backend/app/services/storage.py`) validates non-empty payload, size (`<= 10 MB`), extension, MIME type, and magic bytes (`JPEG`, `PNG`, `TIFF`, `WEBP`), writing to UUID keys under `backend/storage/uploads/`. Verified in `tests/test_storage.py` and `tests/test_phase3_api.py`. |
| **Actual EfficientNet-B0 Inference** | **Verified** | `drdetect_adapter.py` loads `backend/ml/checkpoints/drdetect_best.ckpt` (`timm` `efficientnet_b0`, `num_classes=1`, frozen BatchNorm) with `512×512` `preprocess_drdetect_bgr` and thresholds `(0.5, 1.5, 2.5, 3.5)`. Verified in `tests/test_drdetect_integration.py` and Phase 10 (`0` errors across `413` IDRiD images). |
| **Prediction Persistence & Case History** | **Verified** | Case creation, pagination, filtering, status transitions, and `output_type` / `regression_score` persistence verified in `tests/test_phase3_api.py` and `tests/test_alembic_migrations.py` (SQLite test harness). |
| **Grad-CAM Generation** | **Verified** | `backbone.bn2` Grad-CAM overlays generated and stored separately under `backend/storage/gradcam/` (and `backend/storage/eval_gradcam/gradcam/` for Phase 10–11). |
| **Clinician Review & History** | **Verified** | Separate `clinician_reviews` table preserves `clinician_grade`, `agrees_with_ai`, `clinical_notes`, `reviewer_id`, and `reviewed_at` independently from AI predictions (`tests/test_phase3_api.py`). |
| **PDF Report Generation** | **Verified** | ReportLab PDF generation and private storage download verified in `tests/test_phase3_api.py`. |
| **Dashboard Statistics & Audit Logging** | **Verified** | Real backend case counts and `AuditLog` entries (`LOGIN`, `CREATE_USER`, uploads, predictions, reviews, reports) verified in backend integration tests. |
| **Live Browser + Live PostgreSQL E2E (Phase 13 Session)** | **Not verified** | PostgreSQL is not running on `127.0.0.1:5432` (`TcpTestSucceeded: False`) and `backend/.env` / `.env.local` are not present in the workspace during this audit session. |

---

## 2. ML Integration Audit

| Check | Status | Details |
|---|---|---|
| **Pinned Checkpoint & SHA-256** | **Verified** | `DRDETECT_BEST_CKPT_SHA256 = "d68840814a7bfb0673ef965a0aa8d9bb1a3709bc38eb293fc9797ec5ec8a95dc"` verified on load in `load_drdetect_checkpoint`; fails safely with `DrDetectCheckpointError` if missing/corrupted. |
| **Preprocessing & Thresholds** | **Verified** | `drdetect_circle_crop` → `drdetect_ben_graham` → `512×512` `INTER_AREA` → ImageNet norm; `decode_ordinal_regression` uses `(0.5, 1.5, 2.5, 3.5)` with `< 0.5` mapping to `None` (`No DR`). |
| **No Fabricated Probabilities** | **Verified** | `PredictionChart` (`components/prediction-chart.tsx`) renders a `0.0–4.0` continuous scale and explicit `"Ordinal Regression (No 5-Class Probabilities)"` badge for `ordinal_regression` predictions. |
| **Native EfficientNetB3 Training** | **Not verified** | Pipeline and `70/15/15` split exist, but model has not been trained (`effnet_b3_test.csv` locked). |

---

## 3. Frontend Consistency Audit

| Check | Status | Details |
|---|---|---|
| **`No DR` Display Mapping** | **Verified** | `DR_GRADE_LABELS` (`lib/types.ts`) and `GRADE_DISPLAY` (`components/prediction-chart.tsx`) map backend `None` to `"No DR"`. |
| **AI vs. Clinician Separation** | **Verified** | Case types and UI maintain separate `latest_prediction` and `clinician_review` objects. |
| **Landing Page Copy Consistency** | **Requires remediation** | `app/home/page.tsx` removes unsupported `98%` / `HIPAA` / `10k+` claims and displays `"Research & Decision-Support Platform"`, but lines 47 & 85 still describe `EfficientNetB3` and `"Full probability distribution"` rather than noting the `drdetect` EfficientNet-B0 ordinal regression mode. |

---

## 4. Deployment & Reproducibility Audit

| Item | Status | Details |
|---|---|---|
| **Environment Templates** | **Verified** | `.env.example` and `backend/.env.example` exist without committed secrets. |
| **Default `.env.example` for Demo** | **Requires remediation** | `backend/.env.example` defaults `MODEL_BACKEND=efficientnet_b3` with empty `MODEL_WEIGHTS_PATH`; for a `drdetect` demo, operators must explicitly configure `MODEL_BACKEND=drdetect_b0_regression`, `MODEL_WEIGHTS_PATH`, and `MODEL_EXPECTED_SHA256`. |
| **Alembic & PostgreSQL Setup** | **Partially verified** | `backend/alembic.ini` and migrations exist and `tests/test_alembic_migrations.py` passes on SQLite; live PostgreSQL (`localhost:5432`) is unreachable in this environment (`TcpTestSucceeded: False`). |
| **Dependencies & Storage** | **Verified** | `backend/requirements.txt` and `package.json` are consistent; `backend/storage/` is outside `public/`. |
