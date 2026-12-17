# Research Results — Off-by-One 2.0 (Phase 10 & Phase 11)

> **Research-Only Notice:** All metrics below are from offline external evaluation of the frozen `drdetect` EfficientNet-B0 checkpoint (`drdetect_best.ckpt`, SHA-256 `d68840814a7bfb0673ef965a0aa8d9bb1a3709bc38eb293fc9797ec5ec8a95dc`) on the IDRiD Disease Grading training set. They do **not** establish clinical validity or diagnostic safety.

---

## 1. Phase 10 External Evaluation Summary (`n = 413` vs. `n = 406`)

Source artifacts: `backend/ml/evaluation/idrid_metrics_full_413.json`, `backend/ml/evaluation/idrid_metrics_dedup_406.json`, `backend/ml/evaluation/idrid_predictions.csv`.

| Metric | Full Cohort (`n = 413`) | Deduplicated Cohort (`n = 406`) |
|---|---:|---:|
| **Accuracy (95% Wilson CI)** | `0.6102` (`[0.5623, 0.6560]`) | `0.6108` (`[0.5626, 0.6570]`) |
| **Quadratic Weighted Kappa (95% Bootstrap CI)** | `0.8356` (`[0.7980, 0.8693]`) | `0.8360` (`[0.7936, 0.8705]`) |
| **Macro Precision** | `0.5483` | `0.5452` |
| **Macro Recall** | `0.5320` | `0.5296` |
| **Macro F1** | `0.5220` | `0.5187` |
| **Weighted F1** | `0.6254` | `0.6269` |
| **Referable DR Sensitivity (`>= 1.5`, 95% CI)** | `0.8340` (`[0.7838, 0.8743]`, `216/259`) | `0.8346` (`[0.7840, 0.8753]`, `212/254`) |
| **Referable DR Specificity (`< 1.5`, 95% CI)** | `0.9610` (`[0.9176, 0.9820]`, `148/154`) | `0.9671` (`[0.9253, 0.9859]`, `147/152`) |
| **Referable DR ROC-AUC (95% Bootstrap CI)** | `0.9664` (`[0.9459, 0.9831]`) | `0.9682` (`[0.9464, 0.9850]`) |
| **CPU Inference Latency (ms)** | Mean `2,402.52`, Median `2,214.0` (`2,011–4,115`) | Mean `2,406.59`, Median `2,215.5` (`2,011–4,115`) |
| **Inference Errors** | `0` | `0` |

### 1.1 Per-Class Performance (`n = 406` Deduplicated Cohort)

| Grade | Label | Support | Precision | Recall | F1 |
| :---: | :--- | ---: | ---: | ---: | ---: |
| `0` | None | 134 | `0.8561` | `0.8433` | `0.8496` |
| `1` | Mild | 18 | `0.1228` | `0.3889` | `0.1867` |
| `2` | Moderate | 133 | `0.6400` | `0.6015` | `0.6202` |
| `3` | Severe | 73 | `0.4407` | `0.3562` | `0.3939` |
| `4` | Proliferative | 48 | `0.6667` | `0.4583` | `0.5432` |

### 1.2 Confusion Matrix (`n = 406`, rows = GT `0..4`, cols = Pred `0..4`)

```text
GT \ Pred |   0    1    2    3    4
-----------------------------------
    0     | 113   17    2    2    0
    1     |  10    7    1    0    0
    2     |   8   32   80   13    0
    3     |   0    1   35   26   11
    4     |   1    0    7   18   22
```

### 1.3 Duplicate Sensitivity (`5` Pairs, `7` Excluded Rows)
- **Same-label pairs (`3`):** `IDRiD_079`/`IDRiD_279` (GT `1`, score `1.2040` → `Mild`), `IDRiD_073`/`IDRiD_375` (GT `2`, score `1.5287` → `Moderate`), `IDRiD_045`/`IDRiD_333` (GT `2`, score `1.3210` → `Mild`).
- **Conflicting-label pairs (`2`, both rows excluded from `n = 406`):** `IDRiD_028` (`4`) / `IDRiD_327` (`3`) (score `3.2696` → `Severe`) and `IDRiD_021` (`1`) / `IDRiD_391` (`2`) (score `1.7198` → `Moderate`).
- **Impact:** Minimal change in QWK (`0.8356` → `0.8360`) and Accuracy (`0.6102` → `0.6108`); Referable DR Specificity rose from `0.9610` to `0.9671`.

---

## 2. Phase 11 Error Analysis Summary (`n = 406`)

Source artifact: `backend/ml/evaluation/idrid_error_analysis_406.json` and [docs/idrid_error_analysis.md](idrid_error_analysis.md).

### 2.1 Adjacent vs. Multi-Grade Errors
- **Total Misclassified:** `158 / 406` (`38.92%`)
- **Adjacent 1-grade errors (`|pred - gt| == 1`):** `137 / 158` (`86.71%`)
- **Multi-grade errors (`|pred - gt| >= 2`):** `21 / 158` (`13.29%`)

| Category | Count | % of 158 Errors |
|---|---:|---:|
| Severe → Moderate | 35 | 22.15% |
| Moderate → Mild | 32 | 20.25% |
| Proliferative → Severe | 18 | 11.39% |
| No DR → Mild | 17 | 10.76% |
| Mild → No DR | 10 | 6.33% |
| Other incorrect | 46 | 29.11% |

### 2.2 Per-Grade Regression Score Distributions

| GT Grade | `n` | Mean | Std | Min | Q25 | Median | Q75 | Max | Mean Bias (`score - gt`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `0_None` | 134 | 0.2228 | 0.5450 | -0.0051 | 0.0051 | 0.0079 | 0.0745 | 3.4315 | +0.2228 |
| `1_Mild` | 18 | 0.4454 | 0.5369 | -0.0002 | 0.0053 | 0.1517 | 0.7304 | 1.6541 | -0.5546 |
| `2_Moderate` | 133 | 1.7443 | 0.6579 | 0.0089 | 1.3905 | 1.7905 | 2.2004 | 3.2485 | -0.2557 |
| `3_Severe` | 73 | 2.6382 | 0.6818 | 1.4508 | 2.1428 | 2.5161 | 3.0614 | 4.3021 | -0.3618 |
| `4_Proliferative` | 48 | 3.2167 | 0.8860 | 0.3487 | 2.7440 | 3.3257 | 3.9114 | 4.5359 | -0.7833 |

### 2.3 Image-Quality Correlations (`512×512` Preprocessed Inputs)
- `blur_score`: Correct mean `47.9512` vs. Incorrect mean `45.6145` (`Spearman r = -0.0438`, `p = 0.3788`; `Mann-Whitney p = 0.3855`)
- `brightness`: Correct mean `65.5925` vs. Incorrect mean `68.1635` (`Spearman r = 0.0811`, `p = 0.1027`; `Mann-Whitney p = 0.0684`)
- `contrast`: Correct mean `46.4683` vs. Incorrect mean `47.3492` (`Spearman r = 0.0412`, `p = 0.4079`; `Mann-Whitney p = 0.3251`)
- `quality_score`: Correct mean `0.5173` vs. Incorrect mean `0.5191` (`Spearman r = 0.0086`, `p = 0.8629`; `Mann-Whitney p = 0.7893`)

### 2.4 Grad-CAM Observations & Unverified Hypotheses
- **Observations:** `IDRiD_005` (`4 -> 4`, `3.6650`), `IDRiD_037` (`2 -> 1`, `0.9837`), `IDRiD_001` (`3 -> 2`, `2.2411`), and `IDRiD_070` (`4 -> 0`, `0.3487`) showed central/macular/arcade `bn2` activations, whereas `IDRiD_146` (`0 -> 3`, `3.4315`) showed intense activation along the inferior fundus border rather than central vasculature.
- **Unverified Hypotheses:** Domain shift between APTOS 2019 and IDRiD may cause negative regression bias on DR-positive grades, and `circle_crop` + Ben Graham edge gradients may occasionally drive border false positives. Neither hypothesis has been tested.
