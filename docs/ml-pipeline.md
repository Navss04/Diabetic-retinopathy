# ML Pipeline Documentation — Off-by-One 2.0

> **Status Notice:** No diabetic retinopathy (DR) model has been trained or deployed in this repository. All inference requests currently return `503 Service Unavailable` until a validated DR-trained checkpoint is configured.

---

## 1. Model Architecture (`backend/app/services/model_arch.py`)

- **Backbone**: `torchvision.models.efficientnet_b3`
- **Classification Head**: `Dropout(p=dropout)` + `Linear(in_features, 5)`
- **Five ICDR Severity Classes**:
  - `0`: `None` (No DR)
  - `1`: `Mild`
  - `2`: `Moderate`
  - `3`: `Severe`
  - `4`: `Proliferative` (Proliferative DR)
- **Target Layer for Grad-CAM**: `model.features[-1]` (final convolutional block).

---

## 2. OpenCV Image Preprocessing & Quality Checks (`backend/app/services/preprocessing.py`)

Shared identically between offline training/evaluation (`APTOSDataset`) and online inference (`DRInferenceService`):
1. **Black Border Removal (`crop_black_borders`)**: Thresholds grayscale intensity (`> 7`) and crops to the retinal bounding box.
2. **Resizing**: Resizes to `300×300` (`cv2.INTER_AREA`).
3. **Configurable Enhancement Experiments**:
   - `none`: No contrast/illumination filter.
   - `ben_graham`: Local Gaussian-subtracted illumination normalization (`4 * img - 4 * blur + 128`).
   - `clahe`: Contrast Limited Adaptive Histogram Equalization on the LAB L-channel (`clipLimit=2.0`, `tileGridSize=(8,8)`).
4. **Circular Masking (`apply_circular_mask`)**: Masks outer corner pixels outside the inscribed fundus circle.
5. **Tensor Normalization**: BGR → RGB, scaled to `[0, 1]`, normalized with ImageNet mean `(0.485, 0.456, 0.406)` and std `(0.229, 0.224, 0.225)`.
6. **Heuristic Image Quality (`assess_image_quality`)**: Computes Laplacian variance (blur), mean luminance (brightness), and RMS contrast. These are **heuristic** OpenCV checks, not clinically validated gradability criteria.

---

## 3. Dataset Loading & Splitting (`backend/ml/dataset.py`)

- **Format**: APTOS 2019 CSV (`id_code`, `diagnosis` in `0..4`, optional `patient_id` / `patient_identifier`).
- **Duplicate Guard**: Rejects CSVs containing duplicate `id_code` values.
- **Splitting (`split_dataset`)**:
  - If `patient_id` or `patient_identifier` is present: uses `StratifiedGroupKFold` so no patient spans `train`, `val`, or `test`.
  - If patient identifiers are unavailable (typical in public APTOS 2019 `train.csv`): falls back to `StratifiedShuffleSplit` (`used_patient_grouping=False`), which is documented as a limitation.
- **Class Imbalance**: Provides `compute_class_distribution` and inverse-frequency `compute_class_weights`.

---

## 4. Offline Training & Evaluation (`backend/ml/`)

- **Training (`backend/ml/training/train_efficientnet_b3.py`)**:
  - Initializes `EfficientNetB3` with `IMAGENET1K_V1` backbone weights for offline transfer learning only.
  - Supports initial backbone freezing (`freeze_epochs`) followed by full fine-tuning with differential learning rates (`backbone_lr`, `head_lr`) and `CosineAnnealingLR`.
  - Supports `class_weights`, `weighted_sampler`, or `none` imbalance handling.
  - Writes intermediate best candidates atomically to `.best_candidate.pt` (`training_completed=False`) and promotes `best_model.pt` (`training_completed=True`) only after all epochs complete cleanly.
- **Evaluation (`backend/ml/evaluation/evaluate.py`)**:
  - Computes accuracy, per-class precision/recall/F1, macro F1, Quadratic Weighted Kappa (QWK), confusion matrix, one-vs-rest ROC-AUC, per-class & referable-DR (`>= Moderate`) sensitivity/specificity.
  - Computes Expected Calibration Error (ECE), multi-class Brier score, and reliability bins.
  - Fits post-hoc **Temperature Scaling** (`fit_temperature_scaling`) strictly on **validation** logits before evaluating test calibration.

---

## 5. Grad-CAM Explainability (`backend/app/services/gradcam.py`)

- Registers forward and full backward hooks on `model.features[-1]`.
- Computes ReLU-weighted spatial activation maps for the target class, normalizes `[0, 1]`, resizes to the **original uploaded image dimensions**, blends with `COLORMAP_JET`, and saves separately under `PRIVATE_STORAGE_DIR/gradcam/{uuid}.png`.

---

## 6. Checkpoint Validation & Model-Unavailable Behavior (`backend/app/services/inference.py`)

- `DRInferenceService` refuses to load any checkpoint missing `trained_on_dr=True`, `training_completed=True`, `num_classes=5`, or valid `state_dict` (`strict=True`).
- ImageNet-only weights are explicitly rejected.
- When unavailable, `GET /health` reports `model_status: "unavailable"` and `POST /predict` returns `HTTP 503`.
- Raw softmax probabilities are flagged `is_calibrated=False` unless a validated calibration temperature is present in the checkpoint.

---

## 7. Possible Future Pretrained Candidate (Not Integrated)

An external pretrained model candidate has been identified for future evaluation:
- **Repository**: `https://huggingface.co/adarshcod30/drdetect-dr-screening`
- **Architecture Difference**: That candidate uses **EfficientNetB0 with ordinal regression**, whereas Off-by-One 2.0 currently implements **EfficientNetB3 with 5-class categorical classification**.
- **Integration Status**: **Not integrated.** Integrating it in a future phase would require adding an `EfficientNetB0` ordinal-regression adapter, matching its exact preprocessing/normalization, and validating it against a held-out dataset before enabling inference.
