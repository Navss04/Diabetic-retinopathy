# Phase 20.1 — Git Initialization & Repository Structure Audit

> **Preparation Only:** Git was initialized locally on branch `main`. **No files were staged (`git add`), committed, or pushed, and no GitHub remote was configured.**

---

## 1. Verified Project Root & Git Initialization

- **Project Root:** `C:\Users\User\Desktop\diabetic\off_by_one-main\off_by_one-main` (verified presence of `package.json`, `backend/requirements.txt`, `README.md`, `.gitignore`, and `.github/workflows/postgres-ci.yml`; no `.git` directory existed in the root or parent folders prior to initialization).
- **Initialization Command:** `git init -b main`
- **Git Version:** `git version 2.53.0.windows.1`
- **Verified Repo Root (`git rev-parse --show-toplevel`):** `C:/Users/User/Desktop/diabetic/off_by_one-main/off_by_one-main`
- **Current Branch (`git symbolic-ref --short HEAD`):** `main` (unborn/no commits)

---

## 2. Directory & Architecture Overview

| Category | Paths & Count (Trackable) | Purpose | Status |
|---|---|---|---|
| **Frontend** | `app/` (`26`), `components/` (`62`), `hooks/` (`2`), `lib/` (`5`), `public/` (`9`), `styles/` (`1`), `proxy.ts`, `package.json`, `package-lock.json`, `pnpm-lock.yaml`, `tsconfig.json`, `next.config.mjs`, `postcss.config.mjs`, `components.json` | Next.js 16 App Router UI, BFF `/api/*` proxies, Tailwind CSS 4 | **Safe to publish** (except `tsconfig.tsbuildinfo` cache) |
| **Backend & ML** | `backend/app/` (FastAPI routers, models, schemas, security, services, scripts), `backend/alembic/` (`0001`–`0004`), `backend/ml/` (dataset, training, evaluation, manifests), `backend/tests/` (`97` trackable files total in `backend/`) | FastAPI API, SQLAlchemy ORM, Alembic migrations, PyTorch/OpenCV inference & Grad-CAM, pytest suite | **Safe to publish** (`backend/data/`, `backend/.env`, `*.ckpt`, `storage/*` excluded) |
| **Documentation** | `README.md`, `docs/` (`60` files: `architecture.md`, `api.md`, `ml-pipeline.md`, `research/`, `production-readiness/`, `ui-audit/`) | Architecture, research methodology/results, clinical validation protocol, readiness reports | **Safe to publish** |
| **CI/CD** | `.github/workflows/postgres-ci.yml` (`1` file) | GitHub Actions SQLite + PostgreSQL 16 migration & pytest workflow | **Safe to publish** |

---

## 3. `.gitignore` Audit

- Only one `.gitignore` exists (at the project root).
- **Verified Excluded (`!!` / `git check-ignore` = True):**
  - Environment secrets: `.env`, `.env.local`, `backend/.env`
  - Databases & datasets: `backend/data/` (`off_by_one.db`, `idrid_grading/`), `*.db`, `*.sqlite`, `*.sqlite3`
  - Private storage: `backend/storage/uploads/*`, `backend/storage/gradcam/*`, `backend/storage/reports/*` (preserving `.gitkeep`), `backend/storage/eval_gradcam/`
  - Checkpoints: `backend/ml/checkpoints/*.ckpt` (`.pt`, `.pth`, `.onnx`)
  - Dependencies & caches: `node_modules/`, `.next/`, `backend/.venv/`, `**/__pycache__/`, `*.pyc`, `.pytest_cache/`
- **Preserved (`IGNORED=False`):** `.env.example`, `backend/.env.example`, `.gitkeep` files, source code, tests, docs, Alembic migrations, and `.github/workflows/postgres-ci.yml`.
- **Minor Gap Found:** `tsconfig.tsbuildinfo` (`IGNORED=False`) is currently trackable as a generated TypeScript incremental build file; recommend adding `*.tsbuildinfo` to `.gitignore` in Phase 20.2.

---

## 4. Sensitive Data & Secret Audit

*(No secret values are printed.)*

| Path / Pattern | Category | Ignored by Git | Safe to Publish? | Recommended Action |
|---|---|---|---|---|
| `.env.local`, `backend/.env` | Environment credentials / JWT secret | **Yes** | **Must remain excluded** | Keep ignored; publish only `.env.example` / `backend/.env.example` |
| `backend/data/off_by_one.db` | Local SQLite DB with demo/test cases | **Yes** | **Must remain excluded** | Keep ignored |
| `backend/data/idrid_grading/` | Local IDRiD dataset | **Yes** | **Must remain excluded** | Keep ignored; keep acquisition docs |
| `backend/storage/uploads/*`, `gradcam/*`, `reports/*`, `eval_gradcam/` | Retinal images, Grad-CAMs, PDFs | **Yes** | **Must remain excluded** | Keep ignored; preserve `.gitkeep` |
| `backend/ml/checkpoints/drdetect_best.ckpt` (`48,168,567` B) | Pretrained Research-Only checkpoint | **Yes** | **Must remain excluded** | Keep ignored; verify redistribution rules in Phase 20.2 |
| Trackable source/docs (`SECRET_PATTERN_HITS: []`) | Code, tests, docs, manifests | Trackable | **Safe to publish** | Review `docs/ui-audit/` screenshots/texts if any contain demo metadata (**Requires further investigation** in Phase 20.2) |

---

## 5. Model Checkpoint Handling

- `backend/ml/checkpoints/drdetect_best.ckpt` (`48,168,567` bytes) is excluded by `.gitignore` (`backend/ml/checkpoints/*.ckpt`).
- `backend/app/config.py` and `backend/.env.example` reference `./ml/checkpoints/drdetect_best.ckpt` relative to `BACKEND_ROOT` (no hardcoded machine-specific absolute path).
- `README.md` Section 10 documents downloading `best.ckpt` from `https://huggingface.co/adarshcod30/drdetect-dr-screening` and verifying its SHA-256 (`d68840814a7bfb0673ef965a0aa8d9bb1a3709bc38eb293fc9797ec5ec8a95dc`).
- **Pending for Phase 20.2 (`Requires further investigation`):** Confirm upstream Research Use Only checkpoint licensing terms and ensure no redistribution of weights.

---

## 6. Large-File & Working-Tree Audit

- **Largest Trackable Files (`> 500 KB`):**
  - `backend/ml/manifests/aptos_512.csv` (`794,056` B) — reproducible dataset manifest
  - `backend/ml/manifests/fold0_train_ids.csv` (`635,121` B) — reproducible fold 0 manifest
  - `backend/ml/manifests/effnet_b3_train.csv` (`555,353` B) — reproducible EfficientNetB3 split manifest
  *(All three are lightweight CSV manifests, safe to publish.)*
- **Trackable Count (`git ls-files --others --exclude-standard`):** `276` files across `(root)` (`13`), `.github` (`1`), `app` (`26`), `backend` (`97`), `components` (`62`), `docs` (`60`), `hooks` (`2`), `lib` (`5`), `public` (`9`), `styles` (`1`).
- **Not Verified:** GitHub Actions CI execution (`postgres-ci.yml`), remote push behavior, and whether any `docs/ui-audit/` PNG screenshots contain sensitive demo data (**Requires further investigation** in Phase 20.2).

---

## 7. Recommended Next Steps (Phase 20.2)

1. Add `*.tsbuildinfo` to `.gitignore` so `tsconfig.tsbuildinfo` is excluded.
2. Audit `docs/ui-audit/` screenshots and `README.md` polish/license notices (including `drdetect` Research Use Only attribution).
3. Perform final pre-commit review before staging and committing on `main`.
