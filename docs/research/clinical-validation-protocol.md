# Proposed Clinical Validation Protocol — Off-by-One 2.0

> **Status: PROPOSED FUTURE WORK ONLY.**  
> **Clinical validation has NOT been performed.** No Institutional Ethics Committee / IRB approval, clinical trial registration, clinician grading panel, or prospective patient enrollment currently exists. The integrated `drdetect` EfficientNet-B0 checkpoint (`drdetect_best.ckpt`) is licensed strictly for **Research Use Only**.

---

## A. Research Objective

- **Purpose:** Evaluate the diagnostic performance, generalizability, and safety of the frozen Off-by-One 2.0 diabetic retinopathy (DR) screening pipeline (or a future re-trained, commercially/clinically licensed successor) in a prospective, multicentre clinical research setting prior to any clinical decision-support deployment.
- **Intended Decision-Support Role:** Assist qualified eye-care clinicians in prioritizing and reviewing retinal fundus images across five International Clinical Diabetic Retinopathy (ICDR) severity grades (`0: No DR`, `1: Mild`, `2: Moderate`, `3: Severe`, `4: Proliferative`) and identifying Referable DR (`Grade >= 2`).
- **Primary Research Questions & Hypotheses:**
  1. Does the frozen model achieve pre-specified sensitivity and specificity targets for Referable DR (`Grade >= 2`) against a masked multi-grader ophthalmologist reference standard across independent clinical sites and fundus cameras?
  2. Does the model's scalar ordinal regression output (`0.5 / 1.5 / 2.5 / 3.5` thresholds) exhibit systematic undergrading or calibration drift across clinical sites, cameras, or disease grades (motivated by the `42/254` referable false negatives observed in offline IDRiD `n = 406` evaluation)?

---

## B. Intended Use and Target Population

- **Intended Users:** Qualified ophthalmologists, retina specialists, and supervised clinical researchers.
- **Target Population:** Adult patients with diagnosed diabetes mellitus undergoing routine retinal fundus screening.
- **Intended Image Acquisition Context:** Standard colour retinal fundus photographs acquired at clinical screening sites (both mydriatic and non-mydriatic protocols, documented per site and camera model).
- **Explicit Exclusions:**
  - **No autonomous diagnosis:** The software must never be used as an autonomous diagnostic device.
  - **No treatment decisions:** No laser, anti-VEGF, surgical, or medication decisions may be made solely from model scores or Grad-CAM overlays.
  - **Not a substitute for ophthalmic examination:** All outputs require independent interpretation by a qualified clinician.

---

## C. Proposed Study Design

- **Prospective Evaluation:** Consecutive eligible patients enrolled prospectively under a locked study protocol, with model weights, preprocessing (`512×512` `circle_crop` + Ben Graham normalization), and ordinal thresholds (`[0.5, 1.5, 2.5, 3.5]`) frozen prior to data collection.
- **Multicentre Design:** Multiple geographically and demographically distinct clinical screening centres using diverse fundus camera models to test real-world domain generalization.
- **Independent External Evaluation:** Participating clinical sites must be completely independent of APTOS 2019 and IDRiD.
- **Strict Patient-Level Separation:** Zero patient, eye, or image overlap between any historical development/training data and prospective validation cohorts; all analyses must account for patient-level clustering (e.g., paired left/right eyes).

---

## D. Ethics and Governance

*(No ethics approval or study registration currently exists; the following are mandatory prerequisites before any patient data collection.)*

- **Institutional Ethics Committee / IRB Approval:** Formal protocol review and approval at every participating clinical site, plus prospective public study registration prior to first patient enrollment.
- **Informed Consent:** Written or IRB-approved electronic informed consent obtained from all participants where required by local regulation.
- **Data Anonymization & Privacy:** De-identification of DICOM/fundus metadata and patient identifiers prior to research export, with separation of clinical PHI from model-evaluation records.
- **Secure Storage & Access Control:** Private encrypted storage (outside any public web root), role-based access control, server-side audit logging, and TLS-encrypted transport.
- **Data Retention & Governance:** Site-approved data retention schedules, Data Use Agreements (DUAs), and explicit prohibition of unauthorized model redistribution.

---

## E. Reference Standard

*(No clinician grading panel has been convened for this project yet.)*

- **Independent Expert Grading:** Ground-truth ICDR severity grades (`0–4`) established independently of the AI model output.
- **Masked Grading:** Graders must be masked to all model scores, predicted grades, Grad-CAM overlays, and each other's initial grades.
- **Multiple Qualified Graders & Adjudication:** At least two board-certified ophthalmologists or retina specialists independently grade every image against a predefined ICDR grading protocol, with a third senior retina specialist adjudicating any disagreement.
- **Image Gradability Standard:** Predefined clinical gradability criteria (distinct from the application's unvalidated OpenCV heuristics) applied by graders to classify ungradable images.

---

## F. Evaluation Endpoints

- **Primary Endpoints (Referable DR, `Grade >= 2`):**
  - Referable DR **Sensitivity** and **Specificity** (evaluated at the locked `>= 1.5` threshold).
  - **ROC-AUC** using the continuous scalar regression score.
- **Secondary Endpoints (5-Grade ICDR Classification):**
  - **Quadratic Weighted Kappa (QWK)**, **Macro F1**, **Overall Accuracy**, and **5×5 Confusion Matrix**.
  - **Per-grade Precision, Recall, and F1** (especially `Grade 1: Mild` and sight-threatening `Grade 3–4`).
  - **Calibration Assessment:** Relationship between continuous regression scores, grade boundaries, and observed clinical prevalence.
- **Importance of Sensitivity & False-Negative Analysis:** Missing Referable DR (`Grade >= 2` predicted as `< 1.5`) risks delayed specialist referral and preventable vision loss. In offline IDRiD `n = 406` evaluation, `42` of `254` referable cases (`16.54%`) were false negatives; prospective safety evaluation must quantify false-negative rates across all referable grades (`Moderate`, `Severe`, `Proliferative`).

---

## G. Statistical Analysis

- **Confidence Intervals:** Report two-sided `95%` confidence intervals (Wilson score intervals for proportions; cluster-bootstrap intervals accounting for patient-level correlation).
- **Predefined Endpoints & Comparisons:** Lock primary and secondary endpoints and statistical hypothesis tests in a Statistical Analysis Plan (SAP) prior to unblinding.
- **Missing & Ungradable Images:** Pre-specify an intent-to-screen analysis reporting ungradable rates separately and performing sensitivity analyses rather than silently dropping poor-quality images.
- **Sample-Size Planning:** No sample size is invented here; required sample size must be determined through formal statistical power planning based on expected disease prevalence, target sensitivity/specificity margins, and intra-patient eye correlation.
- **Patient-Level Analysis:** Account for within-patient correlation when both eyes (`OD` and `OS`) are imaged, and report both eye-level and patient-level metrics.

---

## H. Subgroup and Generalization Analysis

Pre-specify exploratory subgroup analyses (without fabricating expected subgroup results) across:
- **Age groups** and **sex** (where ethically collected).
- **Disease severity** (`Grades 0–4`, plus sight-threatening DR `Grades 3–4`).
- **Camera / acquisition device** and **pupil dilation status** (mydriatic vs. non-mydriatic).
- **Image quality** (clinical gradability strata).
- **Clinical site** and **demographic/population distribution**.

---

## I. Safety Monitoring

- **False-Negative Review:** Mandatory root-cause review of all Referable DR false negatives and multi-grade errors.
- **Ungradable Image Handling:** Clear workflow requiring manual re-acquisition or specialist referral when images are ungradable.
- **Human Oversight:** All screening outputs reviewed by qualified clinicians; clinician assessments stored separately from AI predictions.
- **Model Failure Documentation & Escalation:** Formal logging of inference errors, out-of-distribution failures, and unexpected site-level performance degradation, with predefined study-pause criteria.

---

## J. Reporting Requirements

Any future study report must follow transparent clinical-AI reporting standards (e.g., STARD-AI / DECIDE-AI principles):
- Full methodology, preprocessing, and locked threshold documentation.
- Complete dataset provenance, site counts, and inclusion/exclusion flowcharts.
- Exact model version and checkpoint SHA-256 identification.
- Statistical uncertainty (`95%` CIs), confusion matrices, and subgroup limitations.
- Full reproducibility artifacts and explicit disclosure of the Research Use Only status of any upstream weights.
