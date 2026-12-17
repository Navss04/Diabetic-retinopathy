# SQLite Compatibility & Zero-Installation Audit — Off-by-One 2.0 (Phase 16.1)

> **Inspection-Only Audit:** No source code, database configurations, packages, migrations, or model checkpoints were modified or installed.

---

## 1. Current Database Architecture

- **Engine & Session (`backend/app/database.py`):** SQLAlchemy `2.0.35` (`DeclarativeBase`, `sessionmaker`), `build_engine()` with `pool_pre_ping=True` and automatic `connect_args={"check_same_thread": False}` when `DATABASE_URL` starts with `"sqlite"`.
- **ORM Schema (`backend/app/models.py`):** 6 tables (`users`, `cases`, `predictions`, `clinician_reviews`, `reports`, `audit_logs`).
- **Initialization (`backend/app/scripts/init_db.py`):** Idempotent `create_tables()` + `seed_initial_users()` using `SessionLocal`.
- **Migrations (`backend/alembic/`):** Alembic `1.13.3` with `env.py` wired to `get_settings().DATABASE_URL` and `render_as_batch=url.startswith("sqlite")`, plus two revisions: `0001_initial_schema.py` and `0002_prediction_ordinal_fields.py`.

---

## 2. SQLite Compatibility Findings (All 6 Tables & Features)

| Area | Classification | Findings & Evidence |
|---|---|---|
| **Tables (`users`, `cases`, `predictions`, `clinician_reviews`, `reports`, `audit_logs`)** | **Compatible** | All 6 tables use standard SQL types (`String`, `Integer`, `Float`, `Boolean`, `Text`, `CheckConstraint`) supported by SQLite `3.45.1`. |
| **UUID Handling** | **Compatible** | Uses SQLAlchemy 2.0 generic `Uuid(as_uuid=True)` (`models.py`), which stores UUIDs natively on PostgreSQL and as `CHAR(32)`/`NUMERIC` on SQLite transparently. |
| **JSON Columns (`probabilities_json`)** | **Compatible** | Uses `JSON().with_variant(JSONB, "postgresql")` in both `models.py` and `0001_initial_schema.py`, falling back cleanly to SQLite `JSON` (`TEXT`). |
| **Enum Columns** | **Compatible** | No PostgreSQL `ENUM` types are used; roles, grades, gender, and status use `String(...)` + `CheckConstraint` (`ck_cases_age_range`, `ck_cases_gender_valid`, `ck_cases_status_valid`). |
| **Unique Constraints & Indexes** | **Compatible** | `users.email`, `clinician_reviews.case_id`, `ix_cases_doctor_id`, `ix_predictions_case_id`, and `ix_reports_case_id` are standard and supported. |
| **`check_same_thread=False`** | **Compatible** | Already implemented in `build_engine()` (`backend/app/database.py#L20-L21`) whenever `url.startswith("sqlite")`. |
| **Foreign Keys & Cascades (`RESTRICT`, `CASCADE`, `SET NULL`)** | **Compatible with modifications** | SQLite disables foreign-key enforcement per connection by default. `tests/conftest.py` enables `PRAGMA foreign_keys=ON` via `@event.listens_for(engine, "connect")`, **but `backend/app/database.py` does not**. Without adding that listener to `build_engine()`, `ondelete="CASCADE" / "RESTRICT" / "SET NULL"` will not be enforced at runtime on SQLite. |
| **Timestamps (`DateTime(timezone=True)`)** | **Compatible with modifications** | SQLite stores datetimes as text without native timezone-offset enforcement; `utc_now()` supplies `timezone.utc`, but naive/aware comparisons in Python must remain consistent. |
| **SQL Queries (`cases.py` `.ilike()`)** | **Compatible with modifications** | `backend/app/routers/cases.py` uses `Case.patient_name.ilike(term)` and `Case.patient_identifier.ilike(term)`. SQLite `LIKE` is case-insensitive for ASCII by default, though non-ASCII Unicode case folding differs from PostgreSQL `ILIKE`. |
| **Concurrency / Multi-Writer Transactions** | **Compatible with modifications** | SQLite uses file-level write locking (mitigated for single-user local demos, especially if WAL mode `PRAGMA journal_mode=WAL` is enabled; not suitable for multi-worker concurrent writes). |

---

## 3. PostgreSQL-Specific Dependencies

- **Code-Level:** Only `JSONB` variant import (`from sqlalchemy.dialects.postgresql import JSONB` in `models.py` and `0001_initial_schema.py`), which is safely wrapped in `JSON().with_variant(JSONB, "postgresql")` and does **not** require `psycopg` or PostgreSQL at runtime when using `sqlite:///`.
- **Packaging:** `psycopg[binary]==3.2.3` is in `backend/requirements.txt` and already installed, but unused when `DATABASE_URL` uses the `sqlite:///` scheme.

---

## 4. Migration Compatibility (`backend/alembic/`)

| Check | Classification | Details |
|---|---|---|
| **`alembic/env.py`** | **Compatible** | Already sets `render_as_batch=url.startswith("sqlite")` in both `run_migrations_offline()` and `run_migrations_online()`. |
| **`0001_initial_schema.py`** | **Compatible** | Uses `sa.Uuid(as_uuid=True)`, `sa.JSON().with_variant(postgresql.JSONB(...), "postgresql")`, standard `CheckConstraint`s, and standard indexes. No PostgreSQL-specific SQL. |
| **`0002_prediction_ordinal_fields.py`** | **Compatible** | Already uses `with op.batch_alter_table("predictions") as batch_op:` for `add_column` / `drop_column` (`output_type`, `regression_score`), preserving existing rows and constraints. |

---

## 5. Existing Package Availability & Test Suite Compatibility

- **Installed Python Packages (Zero-Installation Verified):**
  - `sqlite3`: `3.45.1` (Python stdlib) — **Compatible**
  - `SQLAlchemy`: `2.0.35` — **Compatible**
  - `alembic`: `1.13.3` — **Compatible**
  - All FastAPI, ML, OpenCV, PyJWT, bcrypt, and ReportLab dependencies — **Compatible** (`DEPS_OK`).
- **Existing 45 Backend Tests (`backend/tests/`):**
  - **Compatible:** `tests/conftest.py` defaults to `sqlite:///{tmp_path / 'test.db'}` when `TEST_DATABASE_URL` is unset, and `tests/test_alembic_migrations.py` explicitly tests `0001` → `0002` → `0001` on SQLite. All **45** existing backend tests pass on SQLite without PostgreSQL.
  - **Not verified (in Phase 16.1):** Live end-to-end Uvicorn + Next.js runtime against a persistent local SQLite file (e.g., `sqlite:///./storage/off_by_one.db`) with `PRAGMA foreign_keys=ON` enabled in `database.py` (requires implementation in a subsequent phase).

---

## 6. Required Code Changes (If Enabling SQLite Local Dev)

1. **`backend/app/database.py`:** Add `@event.listens_for(engine, "connect")` when `url.startswith("sqlite")` to execute `PRAGMA foreign_keys=ON;` (and optionally `PRAGMA journal_mode=WAL;`) so foreign-key `RESTRICT`/`CASCADE`/`SET NULL` rules are enforced identically to `tests/conftest.py`.
2. **`backend/.env` (local only, git-ignored):** Set `DATABASE_URL=sqlite:///./storage/off_by_one_dev.db` (or similar private path) when running locally without PostgreSQL.

---

## 7. Potential Data Integrity Risks

- **Missing `PRAGMA foreign_keys=ON` in `database.py`:** Until added, SQLite would allow orphaned foreign keys or ignore `ondelete="RESTRICT"` / `ondelete="CASCADE"` outside `pytest`.
- **Single-Writer Lock:** SQLite is suitable for single-user local research demos, not concurrent multi-worker production traffic.
- **Timezone Naivety:** SQLite does not enforce timezone offsets on `DateTime(timezone=True)` columns.

---

## 8. Final Recommendation

**Yes — SQLite is suitable and safe for zero-installation local development and research demonstrations** (with all required Python packages already installed and Alembic batch migrations already in place), **provided** `PRAGMA foreign_keys=ON` is enabled on SQLite connections in `backend/app/database.py` and PostgreSQL remains the target architecture for multi-user or production deployments.
