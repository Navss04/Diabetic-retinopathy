# Phase 19.1.1 — Rate Limiting Implementation Review

> **Scope:** Focused review of `POST /auth/register`, SQL dialect compatibility in `backend/app/services/rate_limit.py`, Alembic migration `0003_rate_limits.py`, and fail-closed error behavior. No JWT handling, ML behavior, PDF generation, or frontend files were modified.

---

## 1. Registration Limiting (`POST /auth/register` in `backend/app/routers/auth.py`)

- **Rate-Limit Key:** `register:user:{admin_user.id}`
- **Authentication & Authorization:** `POST /auth/register` is **not** unauthenticated; it requires `admin_user: User = Depends(require_roles("admin"))` (`401` if unauthenticated, `403` for `doctor` / `researcher`).
- **Protection Against Repeated Registrations:** Keying on `admin_user.id` bounds total registrations per admin account regardless of target email addresses or client IP rotation.
- **Email Normalization & Hashing:**
  - `POST /auth/login` normalizes `payload.email.lower().strip()` and hashes it with SHA-256 (`hash_account_identifier`), preventing bypass via casing (`DOCTOR@TEST.LOCAL`) or whitespace (`" doctor@test.local "`).
  - `POST /auth/register` normalizes `payload.email.lower().strip()` before uniqueness checking and persistence.
- **Optional Future Hardening:** A secondary `register:ip:{client_ip}` limit could be added if multiple admin accounts share one deployment, though single-admin abuse is already bounded by `admin_user.id`.

---

## 2. SQL Dialect Compatibility (`backend/app/services/rate_limit.py`)

- **UPSERT & `RETURNING`:** `consume_rate_limit` uses standard SQL `INSERT INTO rate_limits ... ON CONFLICT (key) DO UPDATE SET ... RETURNING hit_count, expires_at`, which is portable across both **SQLite `>= 3.35`** (`3.45.1` verified locally) and **PostgreSQL `>= 9.5`**.
- **Concurrency & Transaction Handling:** Executes inside a dedicated `bind.begin()` transaction on `db.get_bind()`, ensuring atomic counter updates (`ThreadPoolExecutor` 8-worker test verified `5` allowed / `7` blocked out of `12`) and ensuring failed `401` login attempts still increment the rate-limit bucket.
- **SQLite Locking:** Uses Python `sqlite3`'s default `5.0 s` busy timeout; no lost updates observed under concurrent test load.
- **PostgreSQL Caveat:** Live PostgreSQL runtime execution remains **unverified locally** (no local PostgreSQL/Docker installed).

---

## 3. Migration Review (`backend/alembic/versions/0003_rate_limits.py`)

- **Schema:** Creates `rate_limits` with primary key `key` (`String(255)`), `window_started_at` (`DateTime(timezone=True)`), `expires_at` (`DateTime(timezone=True)`), `hit_count` (`Integer`, `server_default="1"`), and index `ix_rate_limits_expires_at`.
- **Upgrade & Downgrade:** Verified on an isolated SQLite DB (`tmp_path`) that `upgrade("0003_rate_limits")` creates `rate_limits` + `ix_rate_limits_expires_at`, and `downgrade("0002_prediction_ordinal_fields")` cleanly drops both without touching `backend/data/off_by_one.db`.

---

## 4. Failure Behavior & Cleanup

- **Fail-Closed `503`:** `SQLAlchemyError` during rate-limit storage access logs only `type(exc).__name__` and raises `HTTP 503 Service temporarily unavailable` (never leaking SQL details or account identifiers).
- **Cleanup:** When a bucket resets (`hit_count == 1`), expired rows (`expires_at <= now_ts`) are deleted in the same transaction.

---

## 5. Additional Tests & Suite Results

Added two tests to `backend/tests/test_rate_limiting.py`:
1. `test_login_rate_limit_normalizes_casing_and_whitespace` — verifies casing/whitespace variations share the same hashed login bucket.
2. `test_alembic_0003_rate_limits_upgrade_and_downgrade` — verifies `0003_rate_limits` upgrade, index creation, and clean downgrade to `0002_prediction_ordinal_fields`.

- **Full Backend Test Suite (`python -m pytest -v -p no:cacheprovider`):** **`56 passed, 1 warning in 45.14s`**.
