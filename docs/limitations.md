# Known Limitations — Off-by-One 2.0

This document summarizes the scientific, technical, and regulatory limitations identified across Phases 1–11.

---

## 1. Model License & Regulatory Status
- **Research Use Only:** The integrated `drdetect` EfficientNet-B0 checkpoint (`adarshcod30/drdetect-dr-screening`) is released under a **Research Use Only** license and may not be used for commercial or clinical deployment.
- **No Clinical Validation or Regulatory Clearance:** Off-by-One 2.0 has **not** undergone prospective clinical trials, multi-site clinical validation, or regulatory clearance (e.g., FDA/CE). It is strictly a research and decision-support prototype.

---

## 2. Dataset & Statistical Limitations
- **Small Mild-Grade Sample (`n = 18`):** In the 406-image deduplicated IDRiD cohort, only `18` images have ground-truth Grade `1` (`Mild`), yielding low precision (`0.1228`, F1 `0.1867`) and wide statistical uncertainty.
- **Systematic Undergrading on DR-Positive Grades:** Mean regression bias (`score - gt`) is negative across all DR-positive classes (`-0.5546` for Mild, `-0.2557` for Moderate, `-0.3618` for Severe, `-0.7833` for Proliferative), driving down-staging (`Severe -> Moderate`: `35/73`, `Proliferative -> Severe`: `18/48`) and reducing Referable DR sensitivity to `0.8346` (`42` false negatives out of `254` referable cases).
- **Single External Evaluation Cohort:** Phase 10/11 metrics reflect IDRiD Disease Grading (`n = 406` / `n = 413`) only and cannot be generalized to other populations, camera hardware, or screening workflows.
- **APTOS Fold 0 Reconstruction Uncertainty:** `reconstruction_report.json` notes `matches_checkpoint_14640_steps: false` (`14,660` reconstructed steps vs. `14,640` recorded in `drdetect_best.ckpt`), so exact bit-for-bit upstream training split equivalence is unverified.
- **Duplicate & Conflicting Labels in Raw IDRiD:** The raw 413-image IDRiD training set contains `5` SHA-256 duplicate pairs, including `2` pairs with conflicting clinician labels (`IDRiD_028`/`IDRiD_327` and `IDRiD_021`/`IDRiD_391`).

---

## 3. Explainability & Image Quality Limitations
- **Grad-CAM Is Not Clinical Reasoning:** `backbone.bn2` Grad-CAM overlays visualize spatial regions with high gradient sensitivity for the scalar regression output. They do **not** prove lesion-level clinical reasoning, and isolated border artifacts were observed (`IDRiD_146`, `IDRiD_001`, `IDRiD_005`).
- **Heuristic Image Quality Checks:** `assess_image_quality` (`blur_score`, `brightness`, `contrast`, `quality_score`) uses OpenCV heuristics, not clinically validated gradability criteria, and showed no statistically significant correlation with IDRiD errors (`all p > 0.05`).
- **Unverified Error Hypotheses:** Hypotheses regarding APTOS-to-IDRiD domain shift and `circle_crop` + Ben Graham edge gradients remain untested.

---

## 4. Architecture & Operational Limitations
- **Untrained EfficientNetB3 Pipeline:** The repository's native 5-class `EfficientNetB3` training/evaluation pipeline (`backend/ml/training/train_efficientnet_b3.py`) has **not** been trained yet; `effnet_b3_test.csv` (`550` images) remains locked.
- **CPU Inference Latency:** Mean latency on CPU for `4288×2848` IDRiD images was `2,406.59 ms` (`n = 406`), reflecting full-resolution OpenCV decoding/preprocessing plus CPU forward pass.
- **Ordinal Regression Output:** `drdetect_best.ckpt` produces a single scalar score rather than calibrated five-class probabilities; the UI and PDF report display `N/A` for five-class probabilities and calibration.
