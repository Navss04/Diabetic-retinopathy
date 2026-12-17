# Phase 20.4.1 — Clean Checkout & CI Readiness Audit

> **Staging Updated (No Commit / No Push):** Separated external-asset research tests from the standard CI suite using `@pytest.mark.external_assets` and verified a clean staged checkout (`git checkout-index`) passes all `73` standard tests with zero silent skips.

---

## 1. Test Dependency Inventory (`77` Total Tests Across `21` Modules)

- **Unit & Synthetic Integration Tests (`73` tests, `0` external-asset dependencies):**
  - `test_alembic_migrations.py`, `test_aptos_audit.py`, `test_auth.py`, `test_database.py`, `test_dataset.py`, `test_evaluation.py`, `test_jwt_revocation.py`, `test_ml_pipeline.py`, `test_phase3_api.py`, `test_phase7_errors.py`, `test_phase10_idrid_eval.py` (uses staged `idrid_predictions.csv`), `test_phase11_error_analysis.py`, `test_postgres_compatibility.py`, `test_preprocessing.py`, `test_production_security.py`, `test_rate_limiting.py`, `test_report_pdf.py`, `test_storage.py`.
  - Plus `4` synthetic tests in `test_drdetect_integration.py`, `1` in `test_idrid_audit.py`, `1` new synthetic split test in `test_effnet_b3_experiment_split.py`, and `1` new synthetic fold-0 test in `test_fold0_reconstruction.py`.
- **External-Asset Research Tests (`4` tests, marked `@pytest.mark.external_assets`):**
  1. `test_drdetect_integration.py::test_real_drdetect_checkpoint_cpu_inference_and_bn2_gradcam` — requires `backend/ml/checkpoints/drdetect_best.ckpt`.
  2. `test_effnet_b3_experiment_split.py::test_effnet_b3_split_reproducibility_and_zero_leakage` — requires `backend/ml/manifests/aptos_512.csv`.
  3. `test_fold0_reconstruction.py::test_fold0_reconstruction_matches_upstream_counts` — requires `backend/ml/manifests/aptos_512.csv`.
  4. `test_idrid_audit.py::test_idrid_real_dataset_manifest_and_preprocessing_compatibility` — requires `backend/ml/manifests/idrid_manifest.csv` and raw `backend/data/idrid_grading/` images.

---

## 2. Changes Made to Tests & CI

- **Created `backend/pytest.ini`:** Registered `external_assets` marker.
- **Marked External-Asset Tests:** Added `@pytest.mark.external_assets` to the `4` tests listed above.
- **Added Synthetic Unit Coverage:** Added `test_effnet_b3_split_synthetic_reproducibility_and_zero_leakage` (`test_effnet_b3_experiment_split.py`) and `test_fold0_reconstruction_on_synthetic_manifest` (`test_fold0_reconstruction.py`) so split/reconstruction logic is always tested in clean checkouts without `aptos_512.csv`.
- **Updated `.github/workflows/postgres-ci.yml`:** Both `backend-sqlite` and `backend-postgresql` jobs run `python -m pytest -v -m "not external_assets" -p no:cacheprovider` (providing `ENVIRONMENT=test`, `JWT_SECRET_KEY`, and `DATABASE_URL` / `TEST_DATABASE_URL` without requiring private files).

---

## 3. Running External-Asset Tests Locally

Prerequisites: download `drdetect_best.ckpt` (`SHA-256: d68840814a7bfb0673ef965a0aa8d9bb1a3709bc38eb293fc9797ec5ec8a95dc`) and ensure local manifests/IDRiD dataset are present.
```powershell
cd backend
python -m pytest -v -m external_assets -p no:cacheprovider
```

---

## 4. Clean Checkout & Local Test Results

- **Clean Staged Checkout (`git checkout-index` into isolated temp dir, `ENVIRONMENT=test`):**
  `python -m pytest -v -m "not external_assets" -p no:cacheprovider` -> **`73 passed, 4 deselected, 1 warning in 48.19s`** (`0` failures, `0` silent skips).
- **Full Local Workspace (`77` tests):** `python -m pytest -v -p no:cacheprovider` -> **`77 passed, 1 warning in 52.67s`** (includes all `73` standard tests + `4` `@pytest.mark.external_assets` tests).

---

## 5. GitHub Actions Review & Staged Files

- Reviewed `.github/workflows/postgres-ci.yml`: `backend-sqlite` and `backend-postgresql` require zero private files, run Alembic `0001`–`0004` from an empty PostgreSQL 16 database, and execute `-m "not external_assets"`.
- **Final Staged File Count:** **`258`** files (`256` from Phase 20.4 + `backend/pytest.ini` + `docs/production-readiness/phase20-4-1-clean-checkout-audit.md`).
- **Remaining Limitations:** Live GitHub Actions execution (`postgres-ci.yml`) has not yet run on GitHub.
