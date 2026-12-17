# Independent External Evaluation Report — `drdetect` EfficientNet-B0 on IDRiD

> **Research-Only & Non-Clinical Disclaimer:** `drdetect_best.ckpt` (`adarshcod30/drdetect-dr-screening`) is released under a **Research Use Only** license, and IDRiD is licensed under **CC BY 4.0** (Porwal et al., *Medical Image Analysis*, 2020). This evaluation is strictly for research benchmarking and does **not** establish clinical validation or diagnostic fitness.

---

## 1. Evaluation Setup & Integrity

- **Checkpoint**: `backend/ml/checkpoints/drdetect_best.ckpt`
- **Verified SHA-256**: `d68840814a7bfb0673ef965a0aa8d9bb1a3709bc38eb293fc9797ec5ec8a95dc`
- **Architecture & Preprocessing**: `timm` `efficientnet_b0` (`num_classes=1`, frozen BatchNorm) with `circle_crop -> scale-invariant Ben Graham -> 512x512` preprocessing and original ordinal thresholds `[0.5, 1.5, 2.5, 3.5]` (`1.5` for Referable DR). No weights, preprocessing, or thresholds were tuned on IDRiD.
- **Dataset**: IDRiD Disease Grading Training Set (`413` images, `4288×2848` `.jpg`, 0% prior exposure to `drdetect_best.ckpt`).
- **Inference Errors**: `0` failures across all `413` images.
- **CPU Inference Latency**: Mean **`2,402.52 ms`** (Median `2,214.0 ms`, Min `2,011 ms`, Max `4,115 ms`) per `4288×2848` image on CPU.

---

## 2. Summary Metrics: Full (`n = 413`) vs. Deduplicated (`n = 406`) Cohorts

| Metric | Full Cohort (`n = 413`) | Deduplicated Cohort (`n = 406`) |
| :--- | :--- | :--- |
| **Accuracy (95% Wilson CI)** | `0.6102` (`[0.5623, 0.6560]`) | `0.6108` (`[0.5626, 0.6570]`) |
| **Quadratic Weighted Kappa (95% Bootstrap CI)** | `0.8356` (`[0.7980, 0.8693]`) | `0.8360` (`[0.7936, 0.8705]`) |
| **Macro Precision / Recall / F1** | `0.5483` / `0.5320` / `0.5220` | `0.5452` / `0.5296` / `0.5187` |
| **Weighted F1** | `0.6254` | `0.6269` |
| **Referable DR Sensitivity (`>= 1.5`, 95% CI)** | `0.8340` (`[0.7838, 0.8743]`, `216/259`) | `0.8346` (`[0.7840, 0.8753]`, `212/254`) |
| **Referable DR Specificity (`< 1.5`, 95% CI)** | `0.9610` (`[0.9176, 0.9820]`, `148/154`) | `0.9671` (`[0.9253, 0.9859]`, `147/152`) |
| **Referable DR ROC-AUC (95% Bootstrap CI)** | `0.9664` (`[0.9459, 0.9831]`) | `0.9682` (`[0.9464, 0.9850]`) |

---

## 3. Per-Class Performance (Deduplicated Cohort, `n = 406`)

| Grade | Label | Support | Precision | Recall | F1 |
| :---: | :--- | ---: | ---: | ---: | ---: |
| `0` | No DR (`None`) | 134 | `0.8561` | `0.8433` | `0.8496` |
| `1` | Mild | **18** | **`0.1228`** | `0.3889` | **`0.1867`** |
| `2` | Moderate | 133 | `0.6400` | `0.6015` | `0.6202` |
| `3` | Severe | 73 | `0.4407` | **`0.3562`** | **`0.3939`** |
| `4` | Proliferative | 48 | `0.6667` | `0.4583` | `0.5432` |

### Confusion Matrix (`n = 406`, rows = ground truth `0..4`, cols = predicted `0..4`)
```text
GT \ Pred |   0    1    2    3    4
-----------------------------------
    0     | 113   17    2    2    0
    1     |  10    7    1    0    0
    2     |   8   32   80   13    0
    3     |   0    1   35   26   11
    4     |   1    0    7   18   22
```

---

## 4. Error Analysis & Small-Cohort Uncertainty

1. **Grade 1 (`Mild`) Collapse & Low Precision (`0.1228`, `n = 18`)**:
   - Only `18` Mild cases exist in the deduplicated cohort (wide uncertainty). Furthermore, `32` Grade 2 (`Moderate`) and `17` Grade 0 (`None`) images were predicted as Grade 1 (`Mild`), inflating false positives for Mild and pulling Referable DR sensitivity down to `0.8346` (`42` false negatives out of `254` referable cases, mostly Grade 2 predicted as `1` or `0`).
2. **Severe (`3`) & Proliferative (`4`) Down-Staging**:
   - `35/73` (`47.9%`) Severe cases were under-predicted as Moderate (`2`), and `18/48` (`37.5%`) Proliferative cases were under-predicted as Severe (`3`).
3. **Extreme Outliers (4-Grade / 3-Grade Misses)**:
   - `IDRiD_070`: Ground truth Grade `4` (`Proliferative`), predicted `None` (score `0.3487`).
   - `IDRiD_146`: Ground truth Grade `0` (`None`), predicted `Severe` (score `3.4315`).
   - `IDRiD_145`: Ground truth Grade `0` (`None`), predicted `Severe` (score `2.8771`).

---

## 5. Duplicate Sensitivity Analysis (`5` Pairs, `7` Excluded)

1. **3 Same-Label Pairs** (kept lowest `image_id`):
   - `IDRiD_079` / `IDRiD_279` (both GT `1`, score `1.2040` → `Mild`)
   - `IDRiD_073` / `IDRiD_375` (both GT `2`, score `1.5287` → `Moderate`)
   - `IDRiD_045` / `IDRiD_333` (both GT `2`, score `1.3210` → `Mild`)
2. **2 Conflicting-Label Pairs** (both excluded from `n = 406`):
   - `IDRiD_028` (GT `4`) / `IDRiD_327` (GT `3`): identical SHA-256, score `3.2696` → `Severe` (impossible for any deterministic model to be right on both).
   - `IDRiD_021` (GT `1`) / `IDRiD_391` (GT `2`): identical SHA-256, score `1.7198` → `Moderate`.
3. **Impact**: Excluding the `7` duplicate/conflicting rows had minimal effect on aggregate QWK (`0.8356` → `0.8360`), while removing label noise on Referable DR specificity (`0.9610` → `0.9671`).

---

## 6. Grad-CAM Samples (Private Storage: `backend/storage/eval_gradcam/`)

Generated `6` `backbone.bn2` Grad-CAM overlays (`backend/ml/evaluation/idrid_gradcam_samples.json`):
- **Correct**: `IDRiD_118` (GT `0`, score `0.0336`), `IDRiD_003` (GT `2`, score `1.7622`), `IDRiD_005` (GT `4`, score `3.6650`).
- **Incorrect**: `IDRiD_070` (GT `4` → `0`, score `0.3487`), `IDRiD_146` (GT `0` → `3`, score `3.4315`), `IDRiD_145` (GT `0` → `3`, score `2.8771`).
- *Caveat*: Grad-CAM highlights image regions driving the scalar regression score and does **not** constitute clinical lesion localization or diagnostic reasoning.
