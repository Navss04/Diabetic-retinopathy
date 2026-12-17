# External Repository Comparison — `gmatteuc/Diabetic_retinopathy_detection` vs. Off-by-One 2.0

> **Inspection-Only Audit:** `https://github.com/gmatteuc/Diabetic_retinopathy_detection` (MIT license, `main` branch) was inspected remotely without cloning over, modifying, or replacing any files, checkpoints, or dependencies in Off-by-One 2.0.

---

## 1. Pretrained Weights Investigation

- **Finding:** The external repository contains **training, evaluation, and API code only—no pretrained model weights are included**.
  - `/models/` is excluded in `.gitignore`, and the repository tree has no `.pth`, `.pt`, `.ckpt`, or `.safetensors` files (only `reports/history_efficientnet_b3.joblib` and `reports/predictions_*_filtered.csv`).
  - Critically, `src/app/predictor.py` logs a warning and **continues inference with random weights** when `MODELS_DIR / f"{model_name}_best.pth"` is missing—an unsafe behavior that Off-by-One 2.0 explicitly forbids (`503 Service Unavailable` + `DrDetectCheckpointError`).

---

## 2. Component-by-Component Comparison (9 Areas)

### 2.1 Image Preprocessing & Ben Graham's Method
- **External Repo (`src/data/preprocessing.py`):**
  1. `crop_black_borders_fast` (largest-contour bounding box, `tolerance=7`)
  2. `resize_with_padding` to `512×512` (preserves aspect ratio with black padding)
  3. Optional `cv2.flip(..., 1)` for `left` eyes
  4. `adjust_illumination_graham` (`4*img - 4*blur + 128`) with **fixed `sigmaX=30` after resizing**
  5. `apply_circular_mask(radius_ratio=0.98)`
- **Off-by-One 2.0 (`backend/app/services/preprocessing.py`):**
  - **Active `drdetect` pipeline (`preprocess_drdetect_bgr`):** `drdetect_circle_crop` (crops dark borders, applies inscribed circle mask, re-crops **before** resize) → scale-invariant `drdetect_ben_graham` (`sigma = max(radius / 30.0, 1.0)` on original cropped dimensions) → direct `cv2.resize` to `512×512` (no aspect-ratio black padding, no left-eye flip).
  - **Native `EfficientNetB3` pipeline:** `crop_black_borders` → `300×300` resize → configurable `none` / `ben_graham` / `clahe` → circular mask.
- **Comparison:** **Less suitable / Incompatible** for `drdetect_best.ckpt`. Aspect-ratio black padding, left-eye flipping, and post-resize fixed `sigmaX=30` alter fundus geometry and spatial frequency relative to `drdetect` training. **Never substitute without retraining and independent validation.**
- **Extra Packages / Hardware:** None (`cv2`, `numpy`).
- **Compatible with `drdetect_best.ckpt`?** **No.**

### 2.2 EfficientNet-B3 and ResNet50 Architecture
- **External Repo (`src/models/model.py`):** `DRModel` wraps `torchvision.models` (`resnet50`, `efficientnet_b0`, `efficientnet_b3`, `densenet121`) with a 5-class head (`num_classes=5`), initialized from ImageNet weights for training.
- **Off-by-One 2.0 (`model_arch.py` & `drdetect_adapter.py`):** Supports both `timm` `efficientnet_b0` (`num_classes=1`, frozen BatchNorm, ordinal regression) for `drdetect_best.ckpt` and `torchvision` `efficientnet_b3` (`5` classes) for future training.
- **Comparison:** **Equivalent** (ResNet50/DenseNet121 are just extra `torchvision` backbones; Off-by-One 2.0 already has `EfficientNetB3` + `drdetect` `EfficientNet-B0`).
- **Extra Packages / Hardware:** Training `EfficientNetB3` / `ResNet50` at `512×512` (`batch_size=32` in `configs/default.yaml`) requires a CUDA GPU (≥ 12–16 GB VRAM).
- **Compatible with `drdetect_best.ckpt`?** **No** (`drdetect_best.ckpt` uses `timm` `efficientnet_b0` with `num_classes=1` and `FundusGrader` frozen BatchNorm).

### 2.3 Grad-CAM Implementation
- **External Repo (`src/models/explainability.py`):** Forward/backward hooks (`GradCAM`) targeting `layer4[-1]` (ResNet) or `features[-1]` (EfficientNet); `__call__` returns `(heatmap, class_idx, softmax_probs)` and encodes base64 PNG overlays in `predictor.py`.
- **Off-by-One 2.0 (`gradcam.py` & `drdetect_adapter.py`):** Custom `GradCAMGenerator` supporting both `backbone.bn2` (`drdetect` `EfficientNet-B0`) and `model.features[-1]` (`EfficientNetB3`), resized to original image dimensions and saved privately as separate PNGs.
- **Comparison:** **Less suitable** for our codebase—assumes `softmax` multi-class logits (`output[0, class_idx]`) and `torchvision` layer names, whereas `drdetect` uses `timm` `backbone.bn2` and a 1D regression scalar.
- **Extra Packages / Hardware:** None.
- **Compatible with `drdetect_best.ckpt`?** **No** (target layer & scalar head mismatch).

### 2.4 Image Quality Assessment & Rejection
- **External Repo (`src/data/preprocessing.py`, `src/scripts/assess_quality.py`):** Computes green-channel adaptive-threshold **vessel density** (`vessel_area / valid_area`) and filters datasets below `quality.threshold: 0.0583` (5th percentile) using `ProcessPoolExecutor`.
- **Off-by-One 2.0 (`preprocessing.py`):** Computes heuristic `blur_score`, `brightness`, `contrast`, and `quality_score` without hard rejection.
- **Comparison:** **Potentially useful idea (for offline dataset curation only)**, but unvalidated on IDRiD/APTOS and not a clinical gradability standard.
- **Extra Packages / Hardware:** None (`cv2`, `concurrent.futures`).
- **Compatible with `drdetect_best.ckpt`?** **Offline audit only**—must not be added to production rejection without validation.

### 2.5 Patient-Aware Dataset Splitting
- **External Repo (`src/models/train_model.py`):** Uses `GroupShuffleSplit` on `patient_id` parsed from EyePACS filenames (`<patient_id>_<left|right>.jpeg`) for `train`/`val`/`test` (`70/15/15`).
- **Off-by-One 2.0 (`dataset.py`, `design_effnet_b3_split.py`):** Uses `StratifiedGroupKFold` / group-disjoint splitting on `patient_id` (when present) or perceptual-hash `group_id` (`aptos_512.csv`), preserving class stratification.
- **Comparison:** **Equivalent / Slightly less suitable** (`StratifiedGroupKFold` in Off-by-One 2.0 better preserves 5-class proportions than unstratified `GroupShuffleSplit`).
- **Extra Packages / Hardware:** None.
- **Compatible with `drdetect_best.ckpt`?** N/A (evaluation-only).

### 2.6 Training and Evaluation Methodology
- **External Repo (`src/models/train_model.py`):** Mixed-precision (`torch.amp`) CrossEntropyLoss with inverse-frequency class weights, `albumentations` augmentations, early stopping on QWK, TensorBoard logging, and notebook-based evaluation.
- **Off-by-One 2.0 (`train_efficientnet_b3.py`, `evaluate.py`, `evaluate_idrid.py`):** Two-stage freeze/unfreeze `EfficientNetB3` training, atomic checkpoint promotion (`training_completed=True`), validation-only temperature scaling, ECE/Brier calibration, Wilson/bootstrap CIs, and Referable DR ROC-AUC.
- **Comparison:** **Less complete** on calibration and statistical CIs, though `albumentations` + `torch.amp` are nice training conveniences if we ever train `EfficientNetB3` on GPU.
- **Extra Packages / Hardware:** Requires `albumentations`, `matplotlib`, `seaborn`, `pyyaml`, and a CUDA GPU.
- **Compatible with `drdetect_best.ckpt`?** **No** (no retraining allowed).

### 2.7 FastAPI Implementation
- **External Repo (`src/app/main.py`, `src/app/predictor.py`):** Minimal 2-endpoint API (`GET /` health, `POST /predict` returning base64 Grad-CAM + JSON). **No** authentication, **no** PostgreSQL, **no** RBAC/IDOR, **no** magic-byte validation, **no** PDF reports, and **falls back to random weights** if checkpoint is missing.
- **Off-by-One 2.0 (`backend/app/`):** Full 6-table PostgreSQL schema, JWT + `bcrypt` auth, RBAC (`doctor`/`researcher`/`admin`), IDOR guards, magic-byte private storage, audit logging, clinician reviews, ReportLab PDFs, and strict `503` on missing/invalid checkpoints.
- **Comparison:** **Far less suitable** than Off-by-One 2.0.
- **Extra Packages / Hardware:** None.
- **Compatible with `drdetect_best.ckpt`?** **No** (expects `.pth` 5-class `torchvision` state dict).

### 2.8 Docker and Deployment Configuration
- **External Repo (`Dockerfile`):** Single-container `python:3.10-slim` CPU PyTorch image running Uvicorn on port `8000`.
- **Off-by-One 2.0:** Multi-tier Next.js 16 BFF + FastAPI + PostgreSQL (`alembic`) + private storage (`backend/storage/`).
- **Comparison:** **Useful reference** only as a starting template if containerizing the FastAPI backend later (would require `docker-compose` with PostgreSQL + Next.js + volume mounts).
- **Extra Packages / Hardware:** Docker / Docker Compose (not installed).
- **Compatible with `drdetect_best.ckpt`?** **Neutral** (deployment packaging only).

### 2.9 Automated Testing and CI/CD
- **External Repo (`.github/workflows/ci.yml`, `.pre-commit-config.yaml`, `tests/`):** GitHub Actions CI running `pytest tests/` and `ruff check src/` on Python `3.10` CPU PyTorch.
- **Off-by-One 2.0 (`backend/tests/`):** `45` comprehensive backend unit/integration tests + Next.js `tsc --noEmit` + `next build`, but **no** `.github/workflows/ci.yml` or `ruff` config yet.
- **Comparison:** **Better CI automation** in the external repo (while Off-by-One 2.0 has much deeper test coverage).
- **Extra Packages / Hardware:** `ruff` (optional dev dependency) + GitHub Actions.
- **Compatible with `drdetect_best.ckpt`?** **Yes** (CI workflow does not alter model weights or inference).

---

## 3. Final Adoption Recommendations

1. **Do NOT adopt** its preprocessing, `DRModel`, `GradCAM`, or FastAPI `DRPredictor`: they are incompatible with `drdetect_best.ckpt`, lack authentication/persistence/audit logging, and dangerously fall back to random weights when checkpoints are missing.
2. **Worth adopting (optional, low-risk, no model changes):**
   - **GitHub Actions CI + `ruff` (`ci.yml`):** Automate our existing `45` backend `pytest` tests + `tsc --noEmit` + `next build` on push/PR.
   - **Offline `Dockerfile` (future deployment):** Adapt as a starting point for a multi-service Docker Compose setup (FastAPI + Next.js + PostgreSQL).
   - **Vessel-density metric (`assess_quality.py`) (research-only experiment):** Optionally log alongside existing `assess_image_quality` heuristics in offline dataset audits, without using it for clinical rejection or model tuning.
