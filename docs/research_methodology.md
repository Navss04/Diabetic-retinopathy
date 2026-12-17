# Research Methodology — Off-by-One 2.0

> **Research-Only Notice:** This document describes the research methodology for evaluating the pretrained `drdetect` EfficientNet-B0 ordinal-regression model in **Off-by-One 2.0**. No model weights were trained or fine-tuned on IDRiD, and the system is **not** clinically validated or approved for autonomous diagnosis.

---

## 1. Pretrained Model Provenance & Architecture

### 1.1 Source & Integrity
- **Upstream Repository:** `adarshcod30/Diabetic-Retinopathy-Detection`
- **Hugging Face Checkpoint:** `adarshcod30/drdetect-dr-screening` (`best.ckpt`)
- **Local Checkpoint Path:** `backend/ml/checkpoints/drdetect_best.ckpt`
- **Pinned SHA-256:** `d68840814a7bfb0673ef965a0aa8d9bb1a3709bc38eb293fc9797ec5ec8a95dc`
- **Integrity Enforcement:** `load_drdetect_checkpoint` (`backend/app/services/drdetect_adapter.py`) verifies the SHA-256 hash on load and raises `DrDetectCheckpointError` if the file is missing, corrupted, or mismatched—never silently falling back to random weights.
- **License Restrictions:** The upstream `drdetect` checkpoint is released under a **Research Use Only** license.

### 1.2 Architecture & Ordinal Decoding
- **Backbone:** `timm.create_model("efficientnet_b0", pretrained=False, num_classes=1, drop_rate=0.2)` wrapped in `FundusGrader` with all BatchNorm layers frozen in `eval()` mode (`freeze_batchnorm`).
- **Output Type:** Single continuous ordinal regression scalar (`output_type="ordinal_regression"`), **not** a five-class softmax probability vector.
- **Threshold Decoding (`decode_ordinal_regression`):** Maps the continuous regression score to the five ICDR severity grades using fixed thresholds `(0.5, 1.5, 2.5, 3.5)`:
  - `score < 0.5` → `0` (`None` / No DR)
  - `0.5 <= score < 1.5` → `1` (`Mild`)
  - `1.5 <= score < 2.5` → `2` (`Moderate`)
  - `2.5 <= score < 3.5` → `3` (`Severe`)
  - `score >= 3.5` → `4` (`Proliferative`)
- **Grad-CAM Target Layer:** `backbone.bn2` (`get_drdetect_target_layer`), generating post-hoc spatial saliency overlays saved separately from original fundus images.

### 1.3 Preprocessing (`preprocess_drdetect_bgr`)
Implemented in `backend/app/services/preprocessing.py` to match the upstream pipeline:
1. **Circle Crop (`drdetect_circle_crop`):** Converts RGB to grayscale, crops to pixels `> 7`, applies an inscribed circular mask, and re-crops dark borders.
2. **Scale-Invariant Ben Graham Illumination Normalization (`drdetect_ben_graham`):** Computes `sigma = max((min(H, W) / 2.0) / 30.0, 1.0)` and applies `cv2.addWeighted(rgb, 4.0, blurred, -4.0, 128)`.
3. **Resize:** Resizes to `512×512` using `cv2.INTER_AREA`.
4. **Normalization:** Scales to `[0, 1]` and normalizes with ImageNet mean `(0.485, 0.456, 0.406)` and std `(0.229, 0.224, 0.225)`.

---

## 2. Dataset Provenance & Leakage Audit

### 2.1 APTOS 2019 Blindness Detection (Upstream Training Domain)
- **Manifest:** `backend/ml/manifests/aptos_512.csv` (`3,662` labeled images; `3,523` unique perceptual-hash `group_id` values; SHA-256 `d6ab66d6e599264308b7d463bab847b73ce550cbf31528635b8f1f4b7205b152`).
- **Class Distribution (`3,662` total):** `None` `1,805` (`49.29%`), `Mild` `370` (`10.10%`), `Moderate` `999` (`27.28%`), `Severe` `193` (`5.27%`), `Proliferative` `295` (`8.06%`).
- **Fold 0 Reconstruction Attempt (`backend/ml/reconstruct_fold0.py`):**
  - Reconstructed deterministically using `StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)` on `group_id`: `2,929` train (`fold0_train_ids.csv`) and `733` validation (`fold0_validation_ids.csv`).
  - **Known Limitation & Discrepancy:** At `batch_size=4` over `20` epochs, `2,929` images yield `733` steps/epoch (`14,660` total steps), whereas `drdetect_best.ckpt` metadata records `global_step = 14,640` (`732` steps/epoch, `matches_checkpoint_14640_steps: false` in `reconstruction_report.json`). Exact bit-for-bit fold equivalence across `scikit-learn` versions cannot be guaranteed without the original split CSV, and fold 0 validation was used for early stopping/model selection. Therefore, APTOS 2019 was **excluded** as an independent test benchmark for `drdetect_best.ckpt`.
- **Independent EfficientNetB3 Experimental Split (`backend/ml/design_effnet_b3_split.py`):**
  - Prepared a separate `group_id`-disjoint `70/15/15` split (`seed=42`) in `effnet_b3_train.csv` (`2,561`), `effnet_b3_val.csv` (`551`), and locked `effnet_b3_test.csv` (`550`), with zero image or group overlap (`effnet_b3_split_report.json`). EfficientNetB3 training has **not** been executed yet.

### 2.2 IDRiD Disease Grading Training Set (Independent External Cohort)
- **Source & License:** Indian Diabetic Retinopathy Image Dataset (IDRiD) Disease Grading Training Set (Porwal et al., *Medical Image Analysis*, 2020), licensed under **CC BY 4.0**.
- **Prior-Exposure Audit (`backend/ml/manifests/idrid_audit_report.json`):**
  - `413` original `.jpg` fundus images (`4288×2848`), `0` missing images, `0` corrupted images, and `0%` confirmed prior exposure to `drdetect_best.ckpt`.
  - SHA-256 deduplication audit identified **5 exact-duplicate image pairs**:
    - **3 same-label pairs:** `IDRiD_079`/`IDRiD_279` (Grade `1`), `IDRiD_073`/`IDRiD_375` (Grade `2`), `IDRiD_045`/`IDRiD_333` (Grade `2`).
    - **2 conflicting-label pairs:** `IDRiD_028` (`4`) / `IDRiD_327` (`3`), and `IDRiD_021` (`1`) / `IDRiD_391` (`2`).
- **Two Evaluation Cohorts:**
  1. **Full Cohort (`n = 413`):** All official IDRiD Disease Grading training images (`134` None, `20` Mild, `136` Moderate, `74` Severe, `49` Proliferative).
  2. **Primary Deduplicated Cohort (`n = 406`):** Retains the lowest `image_id` from each of the 3 same-label pairs (`IDRiD_079`, `IDRiD_073`, `IDRiD_045`) and excludes both images from the 2 conflicting-label pairs (`7` rows excluded total), yielding `406` unique-SHA-256 observations (`134` None, `18` Mild, `133` Moderate, `73` Severe, `48` Proliferative).

---

## 3. Phase 10 Evaluation & Phase 11 Error Analysis Protocol

1. **Zero Tuning:** `evaluate_idrid.py` ran `DRInferenceService` with `drdetect_best.ckpt`, `512×512` `preprocess_drdetect_bgr`, and fixed thresholds `[0.5, 1.5, 2.5, 3.5]`.
2. **Metrics Computed:**
   - 5-class Accuracy (with 95% Wilson score CI), Macro Precision/Recall/F1, Weighted F1, Quadratic Weighted Kappa (with 95% bootstrap CI, `n_boot=2000`, `seed=42`), per-class Precision/Recall/F1, and 5×5 confusion matrix.
   - Binary **Referable DR** (`Grades >= 2` positive, `Grades 0–1` negative, fixed regression cutoff `1.5`): Sensitivity & Specificity (95% Wilson CI) and ROC-AUC using the continuous regression score (95% bootstrap CI).
3. **Phase 11 Error Analysis (`error_analysis_idrid.py`):**
   - Categorized all `158` misclassifications in `n = 406` into `No DR -> Mild`, `Mild -> No DR`, `Moderate -> Mild`, `Severe -> Moderate`, `Proliferative -> Severe`, and `Other incorrect`.
   - Computed per-ground-truth regression score summaries (`mean`, `std`, `min`, `Q25`, `median`, `Q75`, `max`, `mean_bias = score - gt`).
   - Tested correlations between correctness and `assess_image_quality` heuristics (`blur_score`, `brightness`, `contrast`, `quality_score`) on `512×512` inputs using Spearman rank correlation and Mann-Whitney U tests.
   - Inspected `backbone.bn2` Grad-CAM overlays across correct, adjacent-error, and multi-grade error examples, explicitly separating **observations** from **unverified hypotheses**.
