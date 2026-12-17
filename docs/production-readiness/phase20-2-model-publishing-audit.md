# Phase 20.2 — Model Licence, Checkpoint & Publishing Safety Audit

> **Preparation Only:** No model weights, datasets, or reports were uploaded, no files were staged or committed, and no GitHub remote was configured.

---

## 1. Original Model Source & Licence Findings

Inspected directly via HTTP (`200 OK`) from:
- GitHub: `https://github.com/adarshcod30/Diabetic-Retinopathy-Detection` (`LICENSE`, `MODEL_CARD.md`)
- Hugging Face: `https://huggingface.co/adarshcod30/drdetect-dr-screening` (`README.md` YAML metadata + API metadata)

**Confirmed Upstream Terms:**
- **Upstream Code Licence:** MIT License (`Copyright (c) 2026 Adarsh Dwivedi`).
- **Model Weights (`best.ckpt` / `drdetect_best.ckpt`):** Released under a **Research Use Only** restriction (`license: other`, `license_name: research-use-only` in Hugging Face YAML metadata, linked to `MODEL_CARD.md`):
  - **Commercial, Clinical & Diagnostic Use:** Explicitly **prohibited** ("may not be used in any product offered for clinical, diagnostic, or commercial use").
  - **Research & Educational Use / Modification:** Permitted for research and educational purposes.
  - **Derived Dataset Restrictions:** Upstream `MODEL_CARD.md` notes the weights derive from mixed-license datasets (`APTOS/Kaggle` competition rules, `Messidor-2` ADCIS terms) and states downstream redistribution must carry the same restriction and model card.

---

## 2. Checkpoint SHA-256 Verification

- **Path:** `backend/ml/checkpoints/drdetect_best.ckpt` (`48,168,567` bytes)
- **Computed SHA-256:** `d68840814a7bfb0673ef965a0aa8d9bb1a3709bc38eb293fc9797ec5ec8a95dc`
- **Matches Documented Value:** **Yes** (`True`)
- **Git Exclusion (`git check-ignore -v`):** Ignored by `.gitignore:44:backend/ml/checkpoints/*.ckpt`.
- **Runtime & Acquisition:** `backend/app/config.py` uses relative `./ml/checkpoints/drdetect_best.ckpt`; `README.md` documents downloading `best.ckpt` from Hugging Face and verifying SHA-256. The repository does **not** require committing the checkpoint to Git.

---

## 3. Redistribution Decision

- **Decision:** **Do NOT redistribute `drdetect_best.ckpt` in GitHub.** Keep `backend/ml/checkpoints/*.ckpt` excluded via `.gitignore` and have users download `best.ckpt` directly from the official Hugging Face repository (`adarshcod30/drdetect-dr-screening`) with SHA-256 verification.

---

## 4. Model Attribution Review

- `README.md`, `backend/app/services/inference.py`, `docs/research_methodology.md`, and `docs/ml-pipeline.md` accurately credit `adarshcod30/drdetect-dr-screening` (`Adarsh Dwivedi`), state that we did **not** train `drdetect_best.ckpt`, and clearly distinguish the active `drdetect` EfficientNet-B0 ordinal regression pipeline from the preserved, untrained offline `EfficientNetB3` pipeline.

---

## 5. Dataset Manifest Audit (`backend/ml/manifests/*.csv`)

Inspected all 8 CSV manifests in `backend/ml/manifests/`:
- `aptos_512.csv` (`3,662` rows), `effnet_b3_train.csv` (`2,561`), `effnet_b3_val.csv` (`551`), `effnet_b3_test.csv` (`550`), `fold0_train_ids.csv` (`2,929`), `fold0_validation_ids.csv` (`733`): columns `image_id,path,sha256,dataset,label,group_id,phash,width,height` using relative `aptos_512/<id>.jpg` paths.
- `idrid_manifest.csv` (`413` rows): relative `data\idrid_grading\...` paths, `ground_truth_grade`, `sha256`, `evaluation_eligibility`.
- `idrid_test_512.csv` (`103` rows): relative `idrid_test_512/<id>.jpg` paths, `sha256`, `label`.
- **Privacy & Safety:** Zero patient names, zero PII, zero local machine absolute paths (`C:\Users\...`), and zero raw image binaries. Derived from public APTOS 2019 (Kaggle) and IDRiD (CC BY 4.0) metadata; safe to publish as reproducible evaluation manifests (raw dataset images remain excluded in `backend/data/`).

---

## 6. Screenshot Audit (`docs/ui-audit/`)

Inspected `docs/ui-audit/final/01-dashboard-desktop.png`, `03-case-details-desktop.png`, `04-reports-desktop.png`, and `05-resolved-desktop.png` (and verified inventory of all `22` PNGs across `docs/ui-audit/`):
- **Findings:** Screenshots show only synthetic/research demo labels (`Local Admin`, `Phase 17.6 Audit Sample`, `IDRiD Research Sample 005` / `003`), no real patient names, no email addresses, no JWTs/API keys, and no local filesystem paths. `03-case-details-desktop.png` (and corresponding `case-details` screenshots) displays public `IDRiD_005` (CC BY 4.0) fundus imagery inside the viewer.
- **Classification:** **Safe to publish** under IDRiD CC BY 4.0 attribution for `IDRiD_005` viewer screenshots (note: `docs/ui-audit/01-landing.png`, `02-login.png`, `authenticated/*`, and `redesigned/*` were not individually opened in Phase 20.2 beyond confirming they were captured from the same synthetic local demo DB).

---

## 7. `.gitignore` Changes & Git Publishing Safety

- **`.gitignore` Updated:** Added `*.tsbuildinfo` under `# Common ignores`, preserving `.env.example`, `backend/.env.example`, `.gitkeep`, source code, tests, migrations, and docs.
- **`git status --short`:** Lists `21` trackable root entries (no `tsconfig.tsbuildinfo`, no `.env*`, no `backend/data/`, no `*.ckpt`, no `backend/storage/*` media).
- **`git check-ignore -v` Confirmed Excluded:** `tsconfig.tsbuildinfo`, `.env.local`, `backend/.env`, `backend/data/off_by_one.db`, `backend/ml/checkpoints/drdetect_best.ckpt`, `backend/storage/eval_gradcam`.

---

## 8. Outstanding Licensing or Privacy Questions

- **APTOS / Kaggle Manifest Terms:** APTOS 2019 image redistribution is restricted by Kaggle competition rules (raw images are excluded); publishing derived CSV manifests (`image_id`, `sha256`, `label`, `phash`) is standard for academic reproducibility, though users must accept Kaggle/IDRiD terms separately to download raw images.
- **Unverified Remote:** GitHub remote creation, push, and live GitHub Actions execution remain pending for **Phase 20.3+**.
