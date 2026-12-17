# Phase 19.5.1 — Final Technical Cleanup & Verification

> **Scope:** Focused technical cleanup prior to Phase 19.6. No local PostgreSQL/Docker/Redis was installed, `backend/data/off_by_one.db` was preserved untouched, nothing was committed or pushed to GitHub, and no ML weights, preprocessing, thresholds, or UI designs were changed.

---

## 1. Issues Identified

1. **`.gitignore` coverage gap:** `backend/storage/eval_gradcam/` (Phase 10/11 Grad-CAM evaluation outputs) and generic `*.db` / `*.sqlite` / `*.sqlite3` / `backend/logs/` patterns were not listed in `.gitignore`.
2. **`backend/requirements.txt` missing `alembic`:** `alembic` (`1.13.3` locally) was used by setup/migrations/CI but omitted from `backend/requirements.txt`.
3. **`README.md` outdated setup & limitations:** Listed `6` tables instead of `8`, required local PostgreSQL setup without documenting the default SQLite + `alembic upgrade head` local workflow or `drdetect_best.ckpt` SHA-256 verification, and Section 12 still claimed no trained weights, no Alembic migrations, and no rate limiting / JWT revocation.

---

## 2. Issues Fixed

- **Fixed and tested:** Updated `.gitignore` to ignore `backend/storage/eval_gradcam/`, `*.db`, `*.sqlite`, `*.sqlite3`, and `backend/logs/` while preserving `.env.example` and `.gitkeep` files.
- **Fixed and tested:** Added `alembic==1.13.3` to `backend/requirements.txt`.
- **Fixed:** Updated `README.md` Sections 6, 10, 11, and 12 to document the 8-table schema, SQLite local development + Alembic setup, `drdetect_best.ckpt` SHA-256 verification, accurate test commands, and current research/deployment limitations.

---

## 3. Files Changed

- `.gitignore`
- `backend/requirements.txt`
- `README.md`
- `docs/production-readiness/phase19-5-1-technical-cleanup.md`

---

## 4. Rate-Limit Storage Cleanup Verification (**Passed — Phase 19.5.2 Follow-Up Confirmed**)

- Inspected `backend/app/services/rate_limit.py` (lines 94–126):
  - `ON CONFLICT (key) DO UPDATE` resets an expired bucket's `hit_count` to `1` (`WHEN rate_limits.expires_at <= :now_ts THEN 1`), and new buckets also start at `hit_count = 1`.
  - The Python guard `if row is not None and int(row[0]) == 1:` is strictly an **amortization trigger** so `DELETE FROM rate_limits WHERE expires_at <= :now_ts` runs once per window start/reset rather than on every request.
  - The `DELETE` statement itself has **no** `hit_count` filter: it purges **all** expired buckets (`hit_count = 1` and `hit_count > 1`) while preserving active buckets (`expires_at > :now_ts`), inside the same `bind.begin()` transaction, compatible with both SQLite and PostgreSQL.
- **Added Tests (`backend/tests/test_rate_limiting.py`):**
  - `test_expired_bucket_cleanup_preserves_active_and_purges_all_hit_counts`: confirms expired buckets with `hit_count = 1` and `hit_count = 3` are deleted while active buckets survive.
  - `test_concurrent_requests_during_expired_bucket_cleanup`: confirms 8-worker concurrent requests during cleanup enforce exact limits, delete stale `hit_count = 1` and `hit_count = 3` rows, and preserve active buckets.

---

## 5. Pytest Warning Investigation (**Passed — Dependency Warnings Retained**)

- `starlette\formparsers.py:12: PendingDeprecationWarning: Please use 'import python_multipart' instead.` originates inside `starlette` (bundled with `fastapi==0.115.6`), not application code.
- `pytest_asyncio\plugin.py:208: PytestDeprecationWarning: The configuration option "asyncio_default_fixture_loop_scope" is unset.` originates from `pytest-asyncio` plugin initialization.
- Neither warning affects correctness; neither was suppressed artificially.

---

## 6. Fresh SQLite Migration Results (**Passed**)

- Verified on an isolated temporary SQLite database (`tempfile.TemporaryDirectory`, leaving `backend/data/off_by_one.db` untouched):
  - Upgraded step-by-step: `0001_initial_schema` -> `0002_prediction_ordinal_fields` -> `0003_rate_limits` -> `0004_revoked_tokens`.
  - Downgraded to `0001_initial_schema` and re-upgraded to `head`.
  - Confirmed all 9 tables (`alembic_version`, `audit_logs`, `cases`, `clinician_reviews`, `predictions`, `rate_limits`, `reports`, `revoked_tokens`, `users`) and `predictions.output_type` / `predictions.regression_score` columns.
  - Confirmed `create_app(...)` startup and `GET /health` (`200 ok`) against the freshly migrated database.

---

## 7. PDF Visual Inspection Results (**Not Verified Visually; Programmatic Checks Passed**)

- Programmatic verification (`IDRiD-005` and `test_report_pdf.py`) confirmed `%PDF-1.4` validity, `780 × 518` / `780 × 520` aspect-preserved XObjects (`/DCTDecode` + `/FlateDecode`), `RESEARCH & DECISION-SUPPORT USE ONLY` disclaimer, `drdetect_efficientnet_b0` attribution, and unchanged original stored images.
- **Visual rendering limitation:** No PDF-to-image rendering library (`pymupdf`/`pdf2image`/`poppler`) is installed locally, and headless Microsoft Edge (`--screenshot` on `file:///*.pdf`) produced a blank grey frame (`8,940` B), so interactive visual PDF rendering was **not verified**.

---

## 8. Git Ignore & Sensitive File Audit (**Passed; No Local `.git` Repo**)

- Verified `.gitignore` excludes `.env`, `.env*.local`, `backend/.env`, `backend/data/`, `*.db`, `*.sqlite`, `*.sqlite3`, `backend/logs/`, `backend/storage/uploads/*`, `backend/storage/gradcam/*`, `backend/storage/reports/*`, `backend/storage/eval_gradcam/`, `backend/ml/checkpoints/*.ckpt` (and `.pt`/`.pth`/`.onnx`), `backend/.venv/`, `node_modules/`, `.next/`, and `__pycache__/`, while preserving `.env.example` and `.gitkeep`.
- **Note:** No `.git` directory exists in the workspace yet (`Test-Path .git` = `False`), so tracked-file and Git-history auditing must be performed during GitHub repository preparation before pushing.

---

## 9. Dependency & Configuration Audit (**Fixed and Tested**)

- Audited `backend/requirements.txt`, `package.json`, `.env.example`, and `backend/.env.example`.
- Added missing `alembic==1.13.3` to `backend/requirements.txt`; no unused/duplicate packages or hardcoded secrets were found, and environment variable names are consistent across `.env.example` and `backend/app/config.py`.

---

## 10. README Corrections (**Fixed**)

- Updated `README.md` for 8-table schema accuracy, SQLite local development + `alembic upgrade head`, `drdetect_best.ckpt` SHA-256 verification, `pytest` command, and accurate current limitations.

---

## 11. Backend & Frontend Test Results

- **Backend (`python -m pytest -v -p no:cacheprovider`):** **Passed** — **`75 passed, 1 warning in 52.61s`** (all 73 prior tests + 2 new rate-limit cleanup/concurrency tests in `backend/tests/test_rate_limiting.py`).
- **Frontend (`npx.cmd tsc --noEmit` / `npm.cmd run build`):** **Not re-run in Phase 19.5.1** (**Not applicable** — no frontend source files were modified; last passed in Phase 19.3 with exit code `0`).

---

## 12. Remaining Unverified Items (**Not Verified**)

- Live **PostgreSQL 16** execution of `.github/workflows/postgres-ci.yml` (pending GitHub Actions run).
- Live **production HTTPS** reverse-proxy TLS termination (`COOKIE_SECURE=true`, `ENFORCE_HTTPS=true`).
- Visual desktop rendering of optimized PDFs (`pymupdf`/`poppler` unavailable locally).
