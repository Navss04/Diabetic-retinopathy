# Off-by-One 2.0 — Offline ML Training & Evaluation

Training and evaluation are intentionally isolated from the FastAPI web runtime.

## Dataset Format (APTOS 2019)

Provide a local CSV (`id_code`, `diagnosis` in `0..4`, optional `patient_id` for group-safe splitting) and an images directory. Datasets are never downloaded automatically.

## Hardware & GPU Memory Estimates (EfficientNetB3 @ 300×300)

- **Minimum for inference**: CPU (12+ threads ~100–300 ms/image) or any CUDA GPU (≥ 2 GB VRAM).
- **Recommended for full APTOS 2019 training (3,662 images)**:
  - CUDA GPU with **≥ 8 GB VRAM** for `batch_size=16` FP32 (~5–6 GB peak VRAM) or `batch_size=32` with AMP.
  - **6 GB VRAM**: use `batch_size=8`.
  - **CPU-only**: feasible for small smoke tests only; full epoch training is slow on CPU.

## Commands (run from `backend/`)

### 1. Train & Fine-Tune EfficientNetB3
```powershell
python -m ml.training.train_efficientnet_b3 `
  --csv path\to\train.csv `
  --images-dir path\to\train_images `
  --output-dir ml\checkpoints\effnet_b3_clahe `
  --epochs 15 `
  --freeze-epochs 3 `
  --batch-size 16 `
  --enhancement clahe `
  --imbalance-mode class_weights
```

### 2. Evaluate Saved Checkpoint
```powershell
python -m ml.evaluation.evaluate `
  --checkpoint ml\checkpoints\effnet_b3_clahe\best_model.pt `
  --csv path\to\train.csv `
  --images-dir path\to\train_images `
  --split test
```

### 3. Enable Checkpoint in FastAPI
Set `MODEL_WEIGHTS_PATH=ml/checkpoints/effnet_b3_clahe/best_model.pt` in `backend/.env`.
Until a validated DR-trained checkpoint is configured, `/health` reports `model_status: "unavailable"` and `DRInferenceService` refuses inference.
