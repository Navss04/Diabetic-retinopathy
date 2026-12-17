# Phase 20.4 — Final Pre-Commit Audit & Git Staging Report

> **Initial Commit Created (No Push):** Approved files were committed on branch `main` as `b9003983cb03a7882a3dff45301668e973eef653` (`Initial commit: Off-by-One 2.0`). **No push (`git push`) was executed, and no GitHub remote was configured.**

---

## 1. Summary & Readiness Verdict

- **Staged Files:** **`256`** files (255 initial approved files + this report `docs/production-readiness/phase20-4-precommit-audit.md`).
- **Excluded Trackable Files:** **`25`** files (8 dataset CSV manifests + 17 unreviewed/non-selected UI screenshots), plus all `.gitignore`-excluded secrets, databases, checkpoints, media storage, `node_modules/`, `.next/`, `*.tsbuildinfo`, and `__pycache__/`.
- **Sensitive Files in Staging Area:** **None (`0`)** detected.
- **Ready for First Commit:** **Yes** (pending owner review and explicit approval to commit).

---

## 2. MIT `LICENSE` & `README.md` Licensing Changes

- **Created `LICENSE`:** Standard MIT License with `Copyright (c) 2026 Off-by-One 2.0 Contributors`.
- **Updated `README.md` Section 13:** Explicitly scopes the MIT License to **original Off-by-One 2.0 source code only**, excluding third-party model weights (`drdetect_best.ckpt` — Research Use Only), external datasets (IDRiD CC BY 4.0; APTOS 2019 Kaggle competition rules), third-party libraries, and third-party imagery.

---

## 3. Final Security & `.gitignore` Audit

Confirmed excluded via `.gitignore` and absent from staging:
- `.env.local`, `backend/.env`
- `backend/data/off_by_one.db`, `backend/data/idrid_grading/`
- `backend/ml/checkpoints/drdetect_best.ckpt` (`48,168,567` B, SHA-256 `d68840814a7bfb0673ef965a0aa8d9bb1a3709bc38eb293fc9797ec5ec8a95dc`)
- `backend/storage/uploads/*`, `backend/storage/gradcam/*`, `backend/storage/reports/*` (preserving `.gitkeep`), `backend/storage/eval_gradcam/`
- `node_modules/`, `.next/`, `tsconfig.tsbuildinfo`, `__pycache__/`

---

## 4. Dataset Manifest Inclusion / Exclusion Decisions

All `8` CSV manifests in `backend/ml/manifests/` were **excluded from staging** and preserved locally:
- `aptos_512.csv` (`794,056` B), `effnet_b3_train.csv` (`555,353` B), `effnet_b3_val.csv` (`119,525` B), `effnet_b3_test.csv` (`119,306` B), `fold0_train_ids.csv` (`635,121` B), `fold0_validation_ids.csv` (`158,999` B): Derived from APTOS 2019 (Kaggle competition rules restrict redistribution).
- `idrid_manifest.csv` (`94,687` B), `idrid_test_512.csv` (`22,003` B): Excluded conservatively because `idrid_manifest.csv` references local `data\idrid_grading\...` paths and `idrid_test_512.csv` originates from upstream `drdetect`.
- **Note:** Reproducible dataset audit/split scripts (`backend/ml/aptos_audit.py`, `backend/ml/idrid_audit.py`, `backend/ml/design_effnet_b3_split.py`, `backend/ml/reconstruct_fold0.py`) and JSON summary reports remain staged.

---

## 5. Screenshot Audit

- **Staged (`5` approved desktop screenshots):** `docs/ui-audit/final/01-dashboard-desktop.png`, `02-screening-desktop.png`, `03-case-details-desktop.png`, `04-reports-desktop.png`, `05-resolved-desktop.png` (visually verified free of PII/secrets; `IDRiD_005` CC BY 4.0 attribution retained).
- **Excluded (`17` unreviewed/mobile screenshots):** `docs/ui-audit/01-landing.png`, `02-login.png`, `authenticated/*.png` (`5`), `redesigned/*.png` (`5`), and `final/*-mobile.png` (`5`).

---

## 6. Staged File Inventory by Category (`256` Total)

1. **Application / Root Config & Lockfiles:** `.env.example`, `.gitignore`, `next.config.mjs`, `package.json`, `package-lock.json`, `pnpm-lock.yaml`, `postcss.config.mjs`, `tsconfig.json`, `next-env.d.ts`, `components.json` (`10` files).
2. **Frontend Source Code (`app/`, `components/`, `hooks/`, `lib/`, `styles/`, `proxy.ts`):** `97` files.
3. **Backend Source Code (`backend/app/`, `backend/ml/` scripts/configs/eval JSONs):** `55` files (plus `backend/README.md`, `backend/requirements.txt`, `backend/alembic.ini`, `backend/.env.example`).
4. **Tests (`backend/tests/`):** `21` test modules/conftest.
5. **Database Migrations (`backend/alembic/`):** `7` files (`env.py`, `script.py.mako`, `0001`–`0004`, `__init__.py`).
6. **Documentation (`README.md`, `docs/`):** `39` markdown documents.
7. **GitHub Actions Workflows:** `.github/workflows/postgres-ci.yml` (`1` file).
8. **Public Assets & Approved Screenshots (`public/`, `docs/ui-audit/final/*-desktop.png`):** `14` files.
9. **Placeholder `.gitkeep` Files (`backend/ml/checkpoints/.gitkeep`, `backend/storage/{uploads,gradcam,reports}/.gitkeep`):** `4` files.
10. **Licence File:** `LICENSE` (`1` file).

---

## 7. Large-File Review & Git Diff Checks

- Largest staged file: `package-lock.json` / `pnpm-lock.yaml` / `docs/ui-audit/final/03-case-details-desktop.png` (`259,449` B); all `> 500 KB` CSV manifests and `48.17 MB` `drdetect_best.ckpt` are excluded.
- `git diff --cached --check`: Verified clean (`0` whitespace/conflict errors).

---

## 8. Remaining Publishing Risks

- **CI Tests Requiring Local Data:** Clean GitHub Actions checkouts will not contain the excluded `backend/ml/manifests/*.csv` or `drdetect_best.ckpt`, so tests that read those local files (`test_effnet_b3_experiment_split.py`, `test_fold0_reconstruction.py`, `test_idrid_audit.py`, `test_phase10_idrid_eval.py`, `test_drdetect_integration.py`) will need CI-safe skip guards or synthetic fixtures if run in GitHub Actions.
- **PostgreSQL 16 CI:** `.github/workflows/postgres-ci.yml` has not yet run on GitHub Actions.
