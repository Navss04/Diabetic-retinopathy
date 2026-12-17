# Phase 19.4 — PostgreSQL Integration Testing

> **Scope & Honesty Note:** No local PostgreSQL, Docker, or Redis installation was performed, the local SQLite database (`backend/data/off_by_one.db`) was preserved untouched, and nothing was pushed to GitHub. Live PostgreSQL 16 execution is configured in `.github/workflows/postgres-ci.yml` and **has not yet run in GitHub Actions**.

---

## 1. PostgreSQL Test Architecture

- **CI Service Container:** `.github/workflows/postgres-ci.yml` provisions `postgres:16-alpine` with `pg_isready` health checks and isolated test databases (`off_by_one_mig` for Alembic step-by-step upgrade/downgrade verification, and `off_by_one_test` for `pytest` via `TEST_DATABASE_URL`).
- **Dual-Backend CI:** Preserves SQLite coverage via `backend-sqlite` alongside `backend-postgresql`.
- **Dialect-Portable Test Fixture (`backend/tests/conftest.py`):** `db_session` already switches to `TEST_DATABASE_URL` when set, while `backend/tests/test_postgres_compatibility.py` adds dialect-portable assertions on `db_session` so schema constraints, indexes, `JSON`/`JSONB`, `UUID`, concurrent `rate_limits` UPSERTs, and `revoked_tokens` cleanup execute on both SQLite locally and PostgreSQL 16 in CI.

---

## 2. Workflow Configuration (`.github/workflows/postgres-ci.yml`)

- **Triggers:** `push` and `pull_request` on `main` and `master`.
- **`backend-sqlite` job:** Installs `backend/requirements.txt` + `alembic` and runs `python -m pytest -v -p no:cacheprovider` against SQLite.
- **`backend-postgresql` job:**
  1. Waits for `postgres:16-alpine` readiness (`pg_isready -U ci_test -d off_by_one_mig`) and creates an isolated `off_by_one_test` database.
  2. Runs `alembic upgrade` step-by-step (`0001_initial_schema` -> `0002_prediction_ordinal_fields` -> `0003_rate_limits` -> `0004_revoked_tokens`), verifies all 8 application tables + `alembic_version` and `JSONB` on `predictions.probabilities_json`, then runs `alembic downgrade 0001_initial_schema` and `alembic upgrade head`.
  3. Runs `python -m pytest -v -p no:cacheprovider` with `TEST_DATABASE_URL` and `DATABASE_URL` pointing to `off_by_one_test`.
- **Secrets:** Uses dedicated CI-only test credentials (`ci_test`) and never prints connection strings or secrets.

---

## 3. Static Compatibility Audit (Migrations, Schema, Rate Limiting, JWT Revocation)

- **Alembic Migrations (`0001`–`0004`):**
  - `0001_initial_schema`: Uses `sa.Uuid(as_uuid=True)`, `sa.JSON().with_variant(postgresql.JSONB(...), "postgresql")`, `sa.DateTime(timezone=True)`, `CheckConstraint`s, and `RESTRICT`/`CASCADE`/`SET NULL` foreign keys.
  - `0002_prediction_ordinal_fields`: Uses `op.batch_alter_table("predictions")` with `server_default="categorical"`.
  - `0003_rate_limits` & `0004_revoked_tokens`: Standard DDL + `create_index` (`ix_rate_limits_expires_at`, `ix_revoked_tokens_expires_at`).
- **Rate Limiting (`backend/app/services/rate_limit.py`):** Uses PostgreSQL-compatible `INSERT INTO rate_limits ... ON CONFLICT (key) DO UPDATE ... RETURNING hit_count, expires_at` and `_coerce_utc()` supporting both PostgreSQL `TIMESTAMPTZ` `datetime` objects and SQLite strings.
- **JWT Revocation (`backend/app/services/token_revocation.py`):** Uses `INSERT INTO revoked_tokens ... ON CONFLICT (jti_hash) DO NOTHING` and prunes `expires_at <= :now_ts`.

---

## 4. Known SQLite vs. PostgreSQL Behavioral Differences

1. **`JSON` vs. `JSONB`:** SQLite stores `JSON` as text; PostgreSQL uses `JSONB` (`with_variant(postgresql.JSONB(...), "postgresql")`).
2. **Case-Insensitive Search (`.ilike()`):** PostgreSQL `ILIKE` performs Unicode case folding, whereas SQLite `LIKE` is ASCII case-insensitive.
3. **Concurrency & Locking:** SQLite serializes writes at the file level; PostgreSQL uses MVCC row-level locking, which will be exercised by `test_concurrent_rate_limit_upsert_on_active_dialect` in CI.
4. **Timezone-Aware Timestamps:** PostgreSQL returns timezone-aware `datetime` objects for `TIMESTAMPTZ`; SQLite returns naive timestamps/strings.

---

## 5. Local Verification Results (SQLite Regression)

- **SQLite Backend Test Suite (`python -m pytest -v -p no:cacheprovider`):** **`72 passed, 1 warning in 60.86s (0:01:00)`** (all 69 existing tests + 3 new dialect-portable tests in `backend/tests/test_postgres_compatibility.py`).

---

## 6. Remaining Limitations (Not Yet Verified Against Live PostgreSQL)

- Live PostgreSQL 16 migration execution (`0001`–`0004` upgrade/downgrade), live `JSONB`/constraint/cascade behavior, live concurrent rate-limit UPSERTs, live JWT revocation persistence/cleanup, and live full-suite `pytest` against PostgreSQL 16 **have not yet run** because PostgreSQL/Docker are not installed locally and the repository has not been pushed to GitHub Actions.
