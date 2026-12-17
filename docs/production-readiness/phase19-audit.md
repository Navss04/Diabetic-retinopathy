# Phase 19.0 — Off-by-One 2.0 Production Readiness Audit

> **Audit Only:** No source code, database models, migrations, ML weights, preprocessing, or PDF generation code were modified. No PostgreSQL/Docker packages were installed, and nothing was pushed to GitHub.

---

## 1. Rate Limiting Audit

### Current Implementation
- **Status:** **Not implemented.** Scanning `backend/app/` confirms zero rate-limiting middleware (`slowapi`, Redis counters, HTTP `429`, or `X-Forwarded-For` handling).
- **Exposed Sensitive Endpoints:**
  - `POST /auth/login` (`backend/app/routers/auth.py`) — password brute-force target.
  - `POST /auth/register` (`backend/app/routers/auth.py`) — admin user creation.
  - `POST /screening/upload` (`backend/app/routers/screening.py`) — up to `10 MB` file I/O + SHA-256 hashing.
  - `POST /predict` (`backend/app/routers/predict.py`) — CPU-intensive (`~2.4–3.9 s`) PyTorch inference + Grad-CAM.
  - `POST /reports/generate` (`backend/app/routers/reports.py`) — PIL + ReportLab PDF generation (`~28.7 MB` currently).
- **Multi-Worker & Header Risks:** In-memory Python dicts do not persist across multiple Uvicorn/Gunicorn workers, and naive `X-Forwarded-For` parsing is trivially spoofable unless restricted to trusted reverse-proxy hops.

### Recommendation
- Introduce a lightweight, storage-backed rate limiter:
  - **SQLite / Single-Process Local Dev:** Fixed/sliding window backed by SQLite table (`rate_limits`) or configurable `RATE_LIMIT_ENABLED` flag.
  - **PostgreSQL / Production:** Database-backed or Redis-backed rate-limit store (with `Retry-After` and `HTTP 429 Too Many Requests`), keying `/auth/login` by `(client_ip, normalized_email)` and authenticated endpoints (`/screening/upload`, `/predict`, `/reports/generate`) by `user.id` so legitimate multi-user clinics behind a shared NAT IP are not blocked.
  - Trust `X-Forwarded-For` **only** from explicitly configured `TRUSTED_PROXY_IPS`.

---

## 2. JWT Revocation Audit

### Current Implementation
- **Token Creation (`backend/app/security.py`):** `create_access_token` encodes `sub`, `role`, `iat`, and `exp` (`HS256`, default `JWT_EXPIRE_MINUTES = 10080` = 7 days). **No `jti` (JWT ID) claim is issued.**
- **Logout (`app/api/auth/logout/route.ts`):** Clears the browser's `dr_token` cookie (`clearAuthCookie(response)`), **but does not call FastAPI**. FastAPI has no `/auth/logout` endpoint and no revocation check in `get_current_user` (`backend/app/deps.py`).
- **Security Gap:** Any JWT extracted prior to logout remains valid for up to 7 days on direct `Authorization: Bearer <token>` requests.
- **Additional Cookie Bug Found (`app/api/auth/logout/route.ts` line 6):** `clearAuthCookie(response)` omits `isSecureRequest(request)`, so a `Secure` cookie set under HTTPS may not be cleared by strict browsers on logout.

### Recommendation
- Add a UUID `jti` claim to `create_access_token`.
- Add a `revoked_tokens` table (`jti` PK, `expires_at` indexed) via Alembic (works identically on SQLite and PostgreSQL without requiring Redis).
- Add `POST /auth/logout` in FastAPI to record `jti` + `exp` and log `LOGOUT` in `audit_logs`; update `app/api/auth/logout/route.ts` to call FastAPI `/auth/logout` and pass `isSecureRequest(request)` to `clearAuthCookie`.
- Check `revoked_tokens` in `get_current_user` (plus periodic/opportunistic cleanup of expired rows) and reduce recommended production `JWT_EXPIRE_MINUTES` (e.g., `60–480`).

---

## 3. Production HTTPS & Cookie Security Audit

### Current Implementation
- **BFF Cookies (`lib/server-proxy.ts`):** `setAuthCookie` sets `httpOnly: true`, `sameSite: 'lax'`, `path: '/'`, `maxAge: 604800`, and `secure: isSecureRequest(request)`.
- **Secret Validation (`backend/app/config.py`):** `Settings.validate_production_secrets` rejects `DEV_INSECURE_JWT_SECRET` and `< 32`-char secrets when `ENVIRONMENT=production`.
- **Gaps Identified:**
  1. `config.py` does **not** reject `sqlite:///` or default `postgres:postgres@localhost` `DATABASE_URL` when `ENVIRONMENT=production`, nor does it warn on `http://localhost:3000` in `CORS_ORIGINS`.
  2. `backend/app/main.py` lacks `TrustedHostMiddleware` (configurable `ALLOWED_HOSTS`).
  3. `AUTH_COOKIE_MAX_AGE` in `lib/server-proxy.ts` is hardcoded to `7` days rather than matching `JWT_EXPIRE_MINUTES`.
  4. `clearAuthCookie` in `app/api/auth/logout/route.ts` omits `isSecureRequest(request)`.

### Recommendation
- **Development:** `ENVIRONMENT=development`, `COOKIE_SECURE=false`, `DATABASE_URL=sqlite:///./data/off_by_one.db`.
- **Production:** `ENVIRONMENT=production`, TLS termination at reverse proxy (`X-Forwarded-Proto: https`), `COOKIE_SECURE=true`, `ALLOWED_HOSTS` enforced via `TrustedHostMiddleware`, explicit `CORS_ORIGINS`, and `JWT_SECRET_KEY` `>= 32` random chars.

---

## 4. PostgreSQL Integration Audit

### Current State & Compatibility
- **Schema & Migrations (`models.py`, `alembic/versions/0001_initial_schema.py`, `0002_prediction_ordinal_fields.py`):**
  - Uses `Uuid(as_uuid=True)`, `JSON().with_variant(JSONB, "postgresql")`, `String` + `CheckConstraint`s, and `op.batch_alter_table` for SQLite compatibility.
- **SQLite vs. PostgreSQL Differences:**
  1. **Case-Insensitive Search (`cases.py` `.ilike()`):** PostgreSQL `ILIKE` performs full Unicode case folding; SQLite `LIKE` is ASCII case-insensitive only.
  2. **Timezone-Aware Datetimes (`DateTime(timezone=True)`):** PostgreSQL stores `TIMESTAMPTZ` natively; SQLite stores text strings.
  3. **Concurrency & Locking:** SQLite uses file-level write locks; PostgreSQL supports MVCC concurrent writes.
- **Verification Status:** **Not verified against live PostgreSQL in Phase 19.0** (PostgreSQL and Docker are not installed locally).

### Live PostgreSQL CI Test Plan (No Local Install Required)
- Add a GitHub Actions workflow job (`.github/workflows/postgres-ci.yml`) using a `postgres:16` service container:
  1. Run `python -m alembic upgrade head` and `downgrade 0001_initial_schema` → `upgrade head` against `postgresql+psycopg://...`.
  2. Run `TEST_DATABASE_URL=postgresql+psycopg://... python -m pytest -v`.

---

## 5. PDF Optimization Audit (`backend/app/services/report_pdf.py`)

### Root Cause of `28.7 MB` PDF Size
Inspected `_build_rl_image` (`lines 21–34`) and `generate_case_report_pdf` (`lines 194–215`):
1. **Unresized Full-Resolution Re-encoding:** `_build_rl_image` opens the original `4288×2848` fundus JPEG (`~384 KB–1.8 MB`) and writes it **without downsampling** as a **lossless PNG** (`rgb.save(buf, format="PNG")`) into `BytesIO`, even though ReportLab renders it in a `2.6 × 2.2` inch box (`187 × 158` points)!
2. **Dual Lossless Embedding:** Both the `4288×2848` original image and the `4288×2848` Grad-CAM overlay are embedded as uncompressed/lossless full-resolution PNGs (`~14 MB` each → `28.7 MB` total), causing avoidable memory spikes and slow downloads.
3. **Caption Copy Bug (`line 209`):** `cap_cells.append("Grad-CAM Overlay (EfficientNetB3)")` hardcodes `EfficientNetB3` even when `prediction.model_name` is `drdetect_efficientnet_b0`.

### Recommendations
- Downsample embedded PDF preview images in `_build_rl_image` with `PILImage.Resampling.LANCZOS` to `max_px=(1040, 880)` (`400 DPI` at `2.6×2.2` inches—sharp in print, 16× fewer pixels) and encode as JPEG (`quality=88, optimize=True`). Original full-resolution images remain untouched in private storage.
- Fix line 209 caption to use `prediction.model_name` dynamically.

---

## 6. Independent Clinical Validation Planning

| Stage | Purpose | Status in Off-by-One 2.0 |
|---|---|---|
| **1. Software Functional Testing** | Verify uploads, APIs, DB persistence, auth, PDF export, and UI workflows work without errors. | **Completed** (Phases 7, 16.4, 17.6). |
| **2. Internal Model Evaluation** | Evaluate on splits from the training domain (APTOS 2019 fold 0). | **Excluded** as independent benchmark due to fold reconstruction uncertainty (`matches_checkpoint_14640_steps: false`). |
| **3. External Dataset Evaluation** | Benchmark frozen model on an unseen public dataset (IDRiD `n=406`). | **Completed** (Phase 10–11: QWK `0.8360`, Referable DR ROC-AUC `0.9682`, Mild F1 `0.1867`). |
| **4. Independent Clinical Validation** | Establish real-world clinical safety, generalizability, and diagnostic utility. | **Not performed.** |

**Requirements for Future Independent Clinical Validation:**
- Prospective or multi-center retrospective protocol with IRB/ethics approval.
- Frozen model weights, preprocessing, and thresholds locked prior to data collection.
- Masked reference standard graded independently by ≥ 2–3 board-certified ophthalmologists/retina specialists with adjudication.
- Pre-specified primary endpoints (e.g., Referable DR sensitivity/specificity with 95% CIs), stratified by camera model, pupil dilation, image gradability, and patient demographics.
- Explicit non-commercial **Research Use Only** license replacement or re-trained model clearance (regulatory submission if intended for clinical use).

---

## 7. Recommended Implementation Order & Dependencies

1. **Phase 19.1 — PDF Size & Caption Optimization** (`report_pdf.py`, zero new dependencies; reduces PDFs from `~28.7 MB` to `< 1 MB`).
2. **Phase 19.2 — JWT `jti` Revocation & Logout Cookie Fix** (`security.py`, `models.py`, Alembic `0003`, `auth.py`, `deps.py`, `logout/route.ts`; zero new dependencies).
3. **Phase 19.3 — Rate Limiting & Production Config Guards** (SQLite/PostgreSQL-compatible limiter + `TrustedHostMiddleware` + production `DATABASE_URL` guard).
4. **Phase 19.4 — GitHub Actions CI with Live `postgres:16`** (`.github/workflows/ci.yml` running backend `pytest`, Alembic PostgreSQL migration check, and frontend `tsc`/`next build`).

**Cannot Be Verified Locally:** Live PostgreSQL (`16+`) runtime execution and TLS reverse-proxy (`HTTPS`) termination cannot be verified on this machine without installing PostgreSQL/Docker or deploying behind TLS.
