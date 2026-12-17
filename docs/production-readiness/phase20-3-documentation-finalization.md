# Phase 20.3 — GitHub README & Documentation Finalization Report

> **Documentation Only:** No model inference, weights, authentication, database schemas, or application code were modified. No files were staged, committed, or pushed, and no GitHub remote was created.

---

## 1. Files Created or Modified

- **Created:** `docs/architecture/system-architecture.md` — System architecture overview with Mermaid diagram covering Next.js 16, BFF `httpOnly` JWT cookie flow, `proxy.ts`, FastAPI middleware, RBAC, IDOR, rate limiting, JWT revocation, SQLite/PostgreSQL/Alembic, `drdetect` EfficientNet-B0 inference, `backbone.bn2` Grad-CAM, private storage, ReportLab PDFs, and `audit_logs`.
- **Modified:** `README.md` — Finalized for GitHub portfolio presentation covering introduction, problem statement, objectives, key features, verified screenshots, architecture, tech stack, ML methodology, IDRiD evaluation results (`n = 406` separate from `n = 413`), model acquisition + SHA-256 verification, SQLite local setup, Alembic migrations, testing, project structure, limitations/disclaimer, and licensing/attribution.
- **Created:** `docs/production-readiness/phase20-3-documentation-finalization.md` — This Phase 20.3 summary report.

---

## 2. Screenshot Selection (`docs/ui-audit/final/`)

All 5 desktop screenshots used in `README.md` were visually inspected across Phases 20.2–20.3 and verified free of PII, emails, secrets, and local machine paths:
- `docs/ui-audit/final/01-dashboard-desktop.png`
- `docs/ui-audit/final/02-screening-desktop.png`
- `docs/ui-audit/final/03-case-details-desktop.png`
- `docs/ui-audit/final/04-reports-desktop.png`
- `docs/ui-audit/final/05-resolved-desktop.png`

Screenshots showing `IDRiD_005` retain **IDRiD CC BY 4.0** attribution.

---

## 3. Model Attribution, Acquisition & Dataset Consistency

- Credits `adarshcod30/drdetect-dr-screening` (`Adarsh Dwivedi`) without claiming we trained the `drdetect_best.ckpt` checkpoint, and distinguishes the active `drdetect` EfficientNet-B0 ordinal regression pipeline (`512×512`, `[0.5, 1.5, 2.5, 3.5]`, `backbone.bn2` Grad-CAM) from the preserved, untrained offline `EfficientNetB3` pipeline.
- Provides Hugging Face download instructions, local target path (`backend/ml/checkpoints/drdetect_best.ckpt`), and SHA-256 verification (`d68840814a7bfb0673ef965a0aa8d9bb1a3709bc38eb293fc9797ec5ec8a95dc`) without redistributing weights.
- Preserves exact deduplicated IDRiD (`n = 406`) metrics (`0.6108` Accuracy, `0.8360` QWK, `0.8346` sensitivity, `0.9671` specificity, `0.9682` ROC-AUC, `0.5187` Macro F1, `42/254` referable false negatives) separately from `n = 413`, with no clinical validation claims.

---

## 4. Licensing Status

- **Project Source Code:** No root `LICENSE` file was created because the repository owner's own source-code licence has not yet been explicitly chosen; this is documented transparently in `README.md` Section 13.
- **Upstream `drdetect` Code & Weights:** Upstream code is MIT-licensed (`Copyright (c) 2026 Adarsh Dwivedi`); `drdetect_best.ckpt` weights are **Research Use Only** (clinical, diagnostic, and commercial use prohibited) and excluded from Git.
- **Datasets:** IDRiD (`CC BY 4.0`); APTOS 2019 (Kaggle competition rules; raw images excluded).

---

## 5. Verification & Remaining Publishing Risks

- **Link & Metric Check:** Automated check verified all `16` links in `README.md` resolve (`BROKEN: []`) and all preserved IDRiD `n = 406` metrics are present.
- **Remaining Risks:** Root project `LICENSE` decision pending owner selection; `.github/workflows/postgres-ci.yml` has not yet run on GitHub Actions; interactive desktop PDF visual rendering remains unverified locally.
