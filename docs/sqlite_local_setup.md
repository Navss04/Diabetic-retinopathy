# SQLite Local Development Setup — Off-by-One 2.0 (Phase 16.2)

This guide explains how **Off-by-One 2.0** runs locally with SQLite (without installing PostgreSQL or Docker) while preserving full PostgreSQL compatibility for production deployments.

---

## 1. Local SQLite Configuration

`backend/.env` is configured for local development using:
- `ENVIRONMENT=development`
- `DATABASE_URL=sqlite:///./data/off_by_one.db`
- `MODEL_BACKEND=drdetect_b0_regression`
- `MODEL_WEIGHTS_PATH=./ml/checkpoints/drdetect_best.ckpt`
- `MODEL_EXPECTED_SHA256=d68840814a7bfb0673ef965a0aa8d9bb1a3709bc38eb293fc9797ec5ec8a95dc`
- `MODEL_DEVICE=cpu`
- `JWT_SECRET_KEY=<generated locally; never commit>`

In `backend/app/database.py`, `build_engine()` automatically sets `connect_args={"check_same_thread": False}` and attaches a SQLite `connect` event listener executing `PRAGMA foreign_keys=ON` so `RESTRICT`, `CASCADE`, and `SET NULL` constraints are enforced identically to PostgreSQL.

---

## 2. Database Location

- **Local SQLite File:** `backend/data/off_by_one.db`
- `backend/data/` is excluded from Git in `.gitignore`.

---

## 3. Migration Commands (Alembic)

Run from `backend/`:

```powershell
cd backend
python -m alembic upgrade head
python -m alembic current
```

Expected head revision: `0002_prediction_ordinal_fields (head)` creating all 6 application tables (`users`, `cases`, `predictions`, `clinician_reviews`, `reports`, `audit_logs`) plus `alembic_version`.

---

## 4. Backend Startup Command

From `backend/`:

```powershell
cd backend
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

---

## 5. Switching Back to PostgreSQL

No source-code changes are required to switch to PostgreSQL:
1. Provision a PostgreSQL database (e.g., `CREATE DATABASE off_by_one;`).
2. Update `DATABASE_URL` in `backend/.env`:
   ```env
   DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:5432/off_by_one
   ```
3. Run Alembic migrations against PostgreSQL:
   ```powershell
   cd backend
   python -m alembic upgrade head
   ```

---

## 6. Private Files (Never Commit)

The following files are local/private and excluded via `.gitignore`:
- `backend/.env` and `.env.local` (JWT secrets, DB URLs, initial passwords)
- `backend/data/` (SQLite database files and datasets)
- `backend/storage/uploads/*`, `backend/storage/gradcam/*`, `backend/storage/reports/*`
- `backend/ml/checkpoints/*.ckpt` / `*.pt` / `*.pth`
