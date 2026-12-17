# Reproducibility Guide — Off-by-One 2.0

This document provides exact dependencies, manifests, commands, and expected output artifacts to reproduce the Phase 8–11 research pipeline and verify the application.

---

## 1. Required Dependencies

### 1.1 Backend (`backend/requirements.txt`)
- **Python:** `3.11+` (verified on Python `3.11.9`)
- **API & DB:** `fastapi==0.115.6`, `uvicorn[standard]==0.34.0`, `SQLAlchemy==2.0.36`, `psycopg[binary]==3.2.3`, `pydantic==2.10.4`, `pydantic-settings==2.7.1`, `PyJWT==2.10.1`, `bcrypt==4.2.1`, `reportlab==4.2.5`
- **ML & Evaluation:** `torch==2.15.0`, `torchvision==0.29.2`, `timm>=1.0.0`, `opencv-python-headless>=4.10.0`, `scikit-learn>=1.6.0`, `pandas>=2.2.0`, `numpy>=2.0.0`
- **Testing:** `pytest==8.3.4`, `httpx==0.28.1`

### 1.2 Frontend (`package.json`)
- **Node.js & Framework:** `next@16.1.6`, `react@19.2.4`, `react-dom@19.2.4`, `recharts@2.15.0`, `zod@^3.24.1`

---

## 2. Checkpoint & Dataset Manifest Locations

- **Pretrained Model Checkpoint:** `backend/ml/checkpoints/drdetect_best.ckpt`
  - **Expected SHA-256:** `d68840814a7bfb0673ef965a0aa8d9bb1a3709bc38eb293fc9797ec5ec8a95dc`
- **APTOS 2019 Manifests (`backend/ml/manifests/`):**
  - `aptos_512.csv` (`3,662` rows; SHA-256 `d6ab66d6e599264308b7d463bab847b73ce550cbf31528635b8f1f4b7205b152`)
  - `fold0_train_ids.csv` (`2,929` rows) & `fold0_validation_ids.csv` (`733` rows)
  - `reconstruction_report.json`
  - `effnet_b3_train.csv` (`2,561`), `effnet_b3_val.csv` (`551`), `effnet_b3_test.csv` (`550`), `effnet_b3_split_report.json`
  - `backend/ml/configs/effnet_b3_aptos_experiment.json`
- **IDRiD Dataset & Manifests:**
  - Raw images & CSV (git-ignored): `backend/data/idrid_grading/` (`413` `.jpg` images)
  - `backend/ml/manifests/idrid_manifest.csv`
  - `backend/ml/manifests/idrid_test_512.csv`
  - `backend/ml/manifests/idrid_audit_report.json`

---

## 3. Reproducible Commands (Windows PowerShell)

All backend commands assume the working directory is `backend/`:

```powershell
cd backend
```

### 3.1 Dataset Audits & Experimental Splits
- **Phase 8.2 (APTOS Fold 0 Reconstruction):**
  ```powershell
  python -m ml.reconstruct_fold0
  ```
- **Phase 9.1 (Independent EfficientNetB3 70/15/15 Split):**
  ```powershell
  python -m ml.design_effnet_b3_split
  ```
- **Phase 9.2 / 9.3 (IDRiD Audit):**
  ```powershell
  python -m ml.idrid_audit
  ```

### 3.2 Phase 10 External Evaluation on IDRiD
```powershell
python -m ml.evaluation.evaluate_idrid
```
**Expected Output Artifacts:**
- `backend/ml/evaluation/idrid_predictions.csv` (`413` rows)
- `backend/ml/evaluation/idrid_metrics_full_413.json`
- `backend/ml/evaluation/idrid_metrics_dedup_406.json`
- `backend/ml/evaluation/idrid_gradcam_samples.json`
- `6` Grad-CAM overlays in `backend/storage/eval_gradcam/gradcam/`

### 3.3 Phase 11 Error Analysis on IDRiD (`n = 406`)
```powershell
python -m ml.evaluation.error_analysis_idrid
```
**Expected Output Artifacts:**
- `backend/ml/evaluation/idrid_error_analysis_406.json`
- `3` adjacent-error Grad-CAM overlays in `backend/storage/eval_gradcam/gradcam/` (`IDRiD_037`, `IDRiD_001`, `IDRiD_148`)

---

## 4. Verification & Test Commands

### 4.1 Full Backend Test Suite
```powershell
cd backend
python -m pytest -v -p no:cacheprovider
```

### 4.2 Frontend TypeScript Check & Production Build
From the project root (`off_by_one-main/`):
```powershell
npx tsc --noEmit
npm run build
```
