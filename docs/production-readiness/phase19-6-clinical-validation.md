# Phase 19.6 — Clinical Validation Protocol & Research Limitations Report

> **Explicit Declaration: Clinical validation has NOT been performed.**  
> Off-by-One 2.0 is a **Research Use Only** diabetic retinopathy screening and decision-support prototype. No clinical trial, prospective patient study, IRB/ethics approval, or regulatory clearance exists.

---

## 1. Existing Research Documents Reviewed

- `README.md`
- `docs/research_methodology.md`
- `docs/research_results.md`
- `docs/idrid_external_evaluation.md`
- `docs/idrid_error_analysis.md`
- `docs/limitations.md`
- `docs/ml-pipeline.md`
- `docs/reproducibility.md`
- `docs/experiment_registry.md`
- `docs/final_project_status.md`
- Frontend disclaimers (`app/home/page.tsx`, `app/(authenticated)/screening/page.tsx`, `cases/[id]/page.tsx`, `reports/page.tsx`, `resolved/page.tsx`) and PDF disclaimer (`backend/app/services/report_pdf.py`).

---

## 2. Research Claims Audited & Misleading Statements Corrected

- **Application & PDF Disclaimers:** Repository-wide scan confirmed zero remaining occurrences of `98%`, `HIPAA`, `FDA`, or autonomous diagnostic claims in UI/PDF code. All authenticated pages, the landing page, and ReportLab PDFs consistently state Research Use Only, not clinically validated, and requires qualified clinician interpretation.
- **`README.md` Section 3 Correction:** Updated Section 3 ("Key Features") to reflect the active `drdetect` EfficientNet-B0 scalar ordinal regression pipeline (`[0.5, 1.5, 2.5, 3.5]`) and `backbone.bn2` Grad-CAM, clearly separating it from the preserved, untrained offline EfficientNetB3 pipeline, and linked the new `docs/research/` documents in Section 8.

---

## 3. Preserved Model & IDRiD Evaluation Evidence

No model weights, preprocessing, ordinal thresholds, inference logic, or Grad-CAM code were modified.

- **IDRiD Dataset Audit:** `413` original training images containing `5` exact SHA-256 duplicate pairs (`2` conflicting-label pairs), yielding the **`406`-image deduplicated primary evaluation cohort**.
- **Preserved Deduplicated IDRiD (`n = 406`) Results:**
  - Accuracy: `0.6108`
  - Quadratic Weighted Kappa: `0.8360`
  - Referable DR Sensitivity: `0.8346` (`42` of `254` referable cases were false negatives)
  - Referable DR Specificity: `0.9671`
  - ROC-AUC: `0.9682`
  - Macro F1: `0.5187`
- Full `413`-image cohort metrics remain documented separately in `docs/research_results.md` and `docs/idrid_external_evaluation.md`.

---

## 4. New Research Documentation Created

1. **`docs/research/clinical-validation-protocol.md`** — Proposed future prospective multicentre clinical validation protocol (Sections A–J: Research Objective, Intended Use/Population, Study Design, Ethics & Governance, Masked Multi-Grader Reference Standard, Evaluation Endpoints, Statistical Analysis, Subgroup Analysis, Safety Monitoring, and Reporting Requirements). Explicitly marked as proposed future work.
2. **`docs/research/limitations.md`** — Comprehensive 16-point research limitations document covering dataset limitations, class imbalance (`n = 18` Mild), label/inter-grader variability, duplicate/conflicting labels, split/APTOS reconstruction uncertainty, IDRiD external evaluation limits, unseen population/device generalization, false-negative risk (`42/254`), calibration, ordinal regression boundaries, Grad-CAM limitations, heuristic quality checks, lack of prospective/multicentre validation, and prototype limitations.

---

## 5. Distinction Between Evaluation, Software Testing, and Future Clinical Validation

| Activity | Scope | Status |
|---|---|---|
| **Offline Model Evaluation** | Frozen `drdetect_best.ckpt` benchmarked on retrospective IDRiD (`n = 406` / `n = 413`) | **Completed** (Phases 10–11; not clinical validation) |
| **Application Functional Testing** | Backend APIs, auth/JWT revocation, rate limiting, SQLite migrations, PDF optimization (`75 passed` in Phase 19.5.2) | **Completed** (software engineering verification only) |
| **Prospective Clinical Validation** | IRB-approved, multicentre, masked multi-grader prospective clinical study | **Not performed** (proposed in `docs/research/clinical-validation-protocol.md`) |

---

## 6. Test Results & Remaining Limitations

- **Tests Executed:** No backend or frontend source code was modified in Phase 19.6 (documentation-only phase); backend suite last passed `75 passed, 1 warning in 52.61s` in Phase 19.5.2, and frontend `tsc --noEmit` + `next build` last passed with exit code `0` in Phase 19.3.
- **Remaining Limitations:** Clinical validation has **not** been performed; `drdetect_best.ckpt` remains Research Use Only; live PostgreSQL 16 CI, production TLS reverse-proxy termination, and interactive desktop PDF visual rendering remain unverified locally.
