# Research Limitations — Off-by-One 2.0

> **Notice:** **Off-by-One 2.0 is NOT clinically validated.** The integrated `drdetect` EfficientNet-B0 checkpoint (`drdetect_best.ckpt`, SHA-256 `d68840814a7bfb0673ef965a0aa8d9bb1a3709bc38eb293fc9797ec5ec8a95dc`) is licensed strictly for **Research Use Only**. All metrics cited below come from offline retrospective evaluation on IDRiD (`n = 406` deduplicated primary cohort, `n = 413` full cohort) and do not establish clinical safety or diagnostic accuracy.

---

## 1. Dataset Limitations
- **What it is:** Model development (`APTOS 2019`) and external evaluation (`IDRiD`) rely on retrospective public benchmark datasets rather than prospective clinical screening cohorts.
- **Why it matters:** Public datasets reflect curated acquisition protocols and specific geographic/device distributions that differ from routine clinical workflows.
- **Future work:** Collect prospective, multicentre clinical cohorts with documented inclusion/exclusion criteria (see `docs/research/clinical-validation-protocol.md`).

## 2. Class Imbalance
- **What it is:** Both APTOS 2019 and IDRiD are heavily imbalanced across ICDR grades; in the `n = 406` deduplicated IDRiD cohort, `Mild` (`Grade 1`) has only `18` images compared to `134` (`No DR`) and `133` (`Moderate`).
- **Why it matters:** On IDRiD (`n = 406`), `Grade 1` precision was `0.1228` and F1 was `0.1867`, with wide statistical uncertainty.
- **Future work:** Evaluate on larger, balanced multi-site cohorts and investigate class-balanced loss/sampling during future model training.

## 3. Label Quality and Inter-Grader Variability
- **What it is:** Public dataset ground-truth labels are single-consensus labels without per-image inter-grader disagreement scores, and clinical DR grading inherently has inter-grader variability.
- **Why it matters:** Borderline cases (e.g., `Mild` vs. `Moderate`) carry label noise that limits achievable accuracy and complicates error attribution.
- **Future work:** Use masked multi-grader adjudication by qualified retina specialists as the reference standard in future studies.

## 4. Duplicate and Conflicting-Label Handling
- **What it is:** Our Phase 9.3/10 audit of the 413-image IDRiD training set discovered `5` exact SHA-256 duplicate pairs (`10` rows), including `2` pairs with conflicting ground-truth labels (`IDRiD_028` Grade `4` vs. `IDRiD_327` Grade `3`, and `IDRiD_021` Grade `1` vs. `IDRiD_391` Grade `2`).
- **Why it matters:** Evaluating on raw `n = 413` double-counts identical images and penalizes any deterministic model on conflicting pairs; excluding the `2` conflicting pairs and keeping `1` deterministic representative of each of the `3` same-label pairs yielded the `n = 406` primary deduplicated cohort.
- **Future work:** Enforce cryptographic and perceptual-hash deduplication before dataset release and adjudication.

## 5. Training, Validation, and Test Split Limitations
- **What it is:** Upstream APTOS 2019 `fold 0` split metadata for `drdetect_best.ckpt` could not be bit-for-bit verified (`matches_checkpoint_14640_steps: false` in `reconstruction_report.json`: `14,660` reconstructed steps vs. `14,640` recorded).
- **Why it matters:** Any APTOS-based evaluation of `drdetect_best.ckpt` risks data leakage if training IDs cannot be proven disjoint.
- **Future work:** Train our own models from scratch using our deterministic, perceptual-hash-grouped `70/15/15` APTOS split (`effnet_b3_train.csv` / `val` / `test`, with `effnet_b3_test.csv` locked until final evaluation).

## 6. APTOS Evaluation Limitations
- **What it is:** Because exact upstream `drdetect_best.ckpt` training IDs cannot be guaranteed, APTOS 2019 cannot serve as an independent benchmark for `drdetect_best.ckpt`.
- **Why it matters:** Reporting APTOS accuracy on `drdetect_best.ckpt` would risk inflated, leaked metrics.
- **Future work:** Keep APTOS excluded for `drdetect_best.ckpt` evaluation and use IDRiD (and future independent cohorts) for external benchmarking.

## 7. IDRiD External Evaluation Limitations
- **What it is:** Offline external evaluation on IDRiD (`n = 406` deduplicated) showed Accuracy `0.6108`, QWK `0.8360`, Referable DR Sensitivity `0.8346`, Referable DR Specificity `0.9671`, ROC-AUC `0.9682`, and Macro F1 `0.5187` (full `n = 413` cohort reported separately in `docs/research_results.md`).
- **Why it matters:** A single 406-image external dataset cannot establish clinical generalizability across devices, ethnicities, or healthcare settings.
- **Future work:** Conduct multi-site external evaluation across independent geographic and clinical populations.

## 8. Generalization to Unseen Populations and Acquisition Devices
- **What it is:** Performance across unseen fundus camera manufacturers, pupil dilation states, media opacities (e.g., cataract), and diverse patient demographics has not been tested.
- **Why it matters:** Domain shift in illumination, field of view, and resolution can degrade sensitivity or trigger false positives.
- **Future work:** Perform stratified subgroup evaluation across cameras, clinical sites, age groups, and image quality tiers.

## 9. False-Negative Risk
- **What it is:** On the `n = 406` deduplicated IDRiD cohort, `42` of `254` Referable DR cases (`16.54%`) were false negatives (`predicted < 1.5`), and mean regression bias (`score - gt`) was negative across all DR-positive grades (`-0.5546` Mild, `-0.2557` Moderate, `-0.3618` Severe, `-0.7833` Proliferative).
- **Why it matters:** Undergrading and false negatives in screening could delay referral for sight-threatening diabetic retinopathy (`Severe -> Moderate`: `35/73`; `Proliferative -> Severe`: `18/48`).
- **Future work:** Investigate domain-shift calibration and threshold sensitivity in a locked prospective validation protocol (never tuning thresholds on IDRiD).

## 10. Model Calibration Limitations
- **What it is:** `drdetect_best.ckpt` outputs an uncalibrated scalar regression score (`probabilities_json={}`, `is_calibrated=False`).
- **Why it matters:** The score cannot be interpreted as a calibrated disease probability or five-class confidence percentage.
- **Future work:** Evaluate calibration curves and post-hoc calibration on dedicated held-out validation splits in future re-trained models.

## 11. Limitations of Ordinal Regression Outputs
- **What it is:** Converting a continuous scalar score to five discrete grades via fixed cutoffs `[0.5, 1.5, 2.5, 3.5]` provides no per-class probability distribution and is sensitive to systematic bias near thresholds.
- **Why it matters:** `137 / 158` (`86.71%`) of IDRiD `n = 406` errors were adjacent 1-grade boundary shifts.
- **Future work:** Compare ordinal regression against calibrated multi-class or ordinal-link architectures on independent validation cohorts.

## 12. Grad-CAM Explainability Limitations
- **What it is:** `backbone.bn2` Grad-CAM overlays highlight spatial gradient sensitivity for the scalar output, not verified retinal lesions; border artifacts were observed (e.g., `IDRiD_146`, where Grade `0` was predicted as `3` with border activation).
- **Why it matters:** Grad-CAM cannot prove clinical reasoning and must not be used to localize pathology for treatment.
- **Future work:** Evaluate quantitative saliency-to-lesion alignment (e.g., against IDRiD lesion segmentation masks) in future research.

## 13. Image Quality and Acquisition Variability
- **What it is:** `assess_image_quality` computes OpenCV heuristics (`blur_score`, `brightness`, `contrast`, `quality_score`), which showed no statistically significant correlation with IDRiD errors (`all p > 0.05`).
- **Why it matters:** Heuristic quality checks are **not** clinically validated gradability criteria and may neither catch all ungradable images nor predict model failure.
- **Future work:** Validate clinical gradability criteria against ophthalmologist gradability labels.

## 14. Lack of Prospective Clinical Evaluation
- **What it is:** No prospective patient enrollment or real-time clinical workflow evaluation has been performed.
- **Why it matters:** Retrospective benchmark performance does not capture real-world operational errors, workflow delays, or spectrum bias.
- **Future work:** Execute a prospective study under IRB approval (`docs/research/clinical-validation-protocol.md`).

## 15. Lack of Multicentre Clinical Validation
- **What it is:** The system has not been evaluated across multiple independent clinical centres.
- **Why it matters:** Single-dataset metrics cannot verify cross-site robustness.
- **Future work:** Conduct a multicentre validation study spanning diverse clinical sites and camera systems.

## 16. Limitations of the Application as a Research Prototype
- **What it is:** Software functional tests (authentication, SQLite/BFF workflows, PDF generation, CPU inference `~2.4 s` mean latency on `4288×2848` IDRiD images) verify engineering behavior only, not clinical safety; additionally, live PostgreSQL 16 CI and production TLS reverse-proxy termination remain unverified locally.
- **Why it matters:** Passing software tests must never be confused with clinical validation or regulatory readiness.
- **Future work:** Complete live PostgreSQL CI verification, production TLS deployment verification, and formal clinical validation before any non-research use.
