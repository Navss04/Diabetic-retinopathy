# Phase 19.1 — API Rate Limiting Implementation

> **Scope:** Implemented atomic, multi-worker-capable API rate limiting for Off-by-One 2.0 using a shared `rate_limits` database table (SQLite-compatible locally, PostgreSQL-compatible in production) and trusted-proxy client IP extraction. No JWT lifecycle, ML architecture/weights, preprocessing, thresholds, PDF generation, or frontend files were modified.

---

## 1. Files Modified & Created

- **Modified:** `backend/app/config.py` — Added `RATE_LIMIT_ENABLED`, `TRUSTED_PROXY_IPS` (validated via `ipaddress.ip_network`), and per-endpoint `RATE_LIMIT_*_MAX` / `RATE_LIMIT_*_WINDOW_SECONDS` (`>= 1`) settings.
- **Modified:** `backend/app/models.py` — Added `RateLimitBucket` (`rate_limits` table).
- **Created:** `backend/alembic/versions/0003_rate_limits.py` — Alembic migration creating `rate_limits` (`key` PK, `window_started_at`, `expires_at` indexed, `hit_count`).
- **Created:** `backend/app/services/rate_limit.py` — `extract_client_ip`, `hash_account_identifier`, `consume_rate_limit`, and `enforce_rate_limit`.
- **Modified:** `backend/app/routers/auth.py` — Protected `POST /auth/login` (IP + SHA-256-hashed normalized email) and `POST /auth/register` (per-admin user).
- **Modified:** `backend/app/routers/screening.py` — Protected `POST /screening/upload` (per-user).
- **Modified:** `backend/app/routers/predict.py` — Protected `POST /predict` (per-user).
- **Modified:** `backend/app/routers/reports.py` — Protected `POST /reports/generate` (per-user).
- **Modified:** `backend/.env.example` — Documented rate-limit and trusted-proxy configuration.
- **Created:** `backend/tests/test_rate_limiting.py` — 8 test suites covering all rate-limiting requirements.
- **Created:** `docs/production-readiness/phase19-1-rate-limiting.md`.

---

## 2. Endpoint-Specific Limits & Rationale

| Endpoint | Key Strategy | Default Limit / Window | Rationale |
|---|---|---|---|
| `POST /auth/login` | `login:ip:{ip}` + `login:acct:{sha256(email)[:32]}` | `20 / 300s` (IP), `10 / 300s` (account) | Mitigates credential stuffing and targeted password brute-forcing without permanently locking accounts or leaking account existence (`429` message is identical for existing and non-existent emails). |
| `POST /auth/register` | `register:user:{admin_id}` | `10 / 3600s` | Limits bulk account creation by admin sessions. |
| `POST /screening/upload` | `upload:user:{user_id}` | `30 / 300s` | Bounds up to `10 MB` file I/O and SHA-256 hashing per user without blocking other users behind shared NAT. |
| `POST /predict` | `predict:user:{user_id}` | `20 / 300s` | Protects CPU-intensive PyTorch + Grad-CAM inference (`~2.4–3.9 s`). |
| `POST /reports/generate` | `report:user:{user_id}` | `30 / 300s` | Bounds PIL + ReportLab PDF generation load per user. |

---

## 3. Storage & Concurrency Strategy

- **Atomic SQL `UPSERT ... RETURNING`:** `consume_rate_limit` executes `INSERT INTO rate_limits ... ON CONFLICT (key) DO UPDATE SET ... RETURNING hit_count, expires_at` inside a dedicated `bind.begin()` transaction, ensuring counters increment atomically under concurrent requests and persist even when `/auth/login` raises `401 Unauthorized`.
- **No Sensitive Data Stored:** Passwords are never stored, and login account keys use a 32-character SHA-256 prefix of the normalized email.
- **Opportunistic Cleanup:** When a bucket resets (`hit_count == 1`), expired rows (`expires_at <= now`) are deleted.
- **Failure Handling:** Storage `SQLAlchemyError`s are logged by exception class (no secrets) and return `HTTP 503 Service temporarily unavailable`.

---

## 4. Trusted Proxy & Client IP Handling

- `extract_client_ip(request)` inspects `X-Forwarded-For` **only** when `request.client.host` matches a CIDR/IP in `TRUSTED_PROXY_IPS`, walking right-to-left to pick the rightmost untrusted IP.
- When `TRUSTED_PROXY_IPS` is empty (default for direct local development), `X-Forwarded-For` is ignored completely to prevent header spoofing.

---

## 5. Validation & Test Results

- **Alembic Migration:** `python -m alembic upgrade head` applied `0002_prediction_ordinal_fields -> 0003_rate_limits` cleanly on `backend/data/off_by_one.db`.
- **Full Backend Test Suite (`python -m pytest -v -p no:cacheprovider`):** **`54 passed, 1 warning in 45.01s`** (46 existing + 8 new tests in `tests/test_rate_limiting.py` covering below/above limits, `429`, `Retry-After`, IP vs. user isolation, login IP + account limits, window expiration/reset, `ThreadPoolExecutor` concurrency, trusted vs. spoofed `X-Forwarded-For`, DB storage failure `503`, and invalid config rejection).

---

## 6. Remaining Limitations

- **PostgreSQL Multi-Worker Runtime:** The SQL `ON CONFLICT ... RETURNING` implementation is verified on SQLite `3.45.1` and uses standard PostgreSQL upsert syntax, but live multi-worker PostgreSQL execution remains unverified locally until CI/PostgreSQL is available.
- **High-Throughput Scaling:** Database-backed counters are ideal for single-instance/small-clinic deployments; high-QPS public deployments should migrate the `rate_limits` store to Redis.
