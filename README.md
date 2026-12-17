# Off-by-One 2.0 — Diabetic Retinopathy Research & Decision-Support Platform

> **Research & Decision-Support Disclaimer:** Off-by-One 2.0 is an AI-powered diabetic retinopathy research and decision-support application combining retinal image analysis, ordinal severity prediction, Grad-CAM visualization, clinician review workflows, and PDF report generation. **It is NOT a clinically validated diagnostic system**, has not undergone clinical trials or regulatory clearance, and must not be used for autonomous diagnosis or treatment decisions. All model outputs require independent interpretation by a qualified clinician.

---

## 1. Introduction & Problem Statement

Prototype medical AI web applications frequently suffer from simulated predictions, client-side `localStorage` storage of sensitive records, public exposure of uploaded patient images, and coupled training/inference code. **Off-by-One 2.0** upgrades an earlier prototype into a modular full-stack research platform with strict separation between the Next.js 16 frontend/BFF, Python FastAPI backend, private media storage, SQLAlchemy/Alembic persistence, and PyTorch inference.

## 2. Project Objectives

- **Zero Fabricated Predictions:** Explicitly return `HTTP 503` if a verified DR checkpoint is missing, unreadable, or fails SHA-256 verification.
- **Separation of AI Output & Clinician Assessment:** Record AI-predicted grades and ordinal scores separately from independent clinician reviews and concordance flags.
- **Private Storage & Security:** Keep retinal images, Grad-CAM overlays, and PDF reports outside `public/`, guarded by `httpOnly` JWT cookies, server-side `jti` revocation, RBAC, IDOR checks, and database-backed rate limiting.
- **Reproducible Evaluation:** Document dataset provenance, deduplication, error analysis, and limitations transparently.

## 3. Key Features

- **Authenticated Screening Workflow:** Upload fundus images (`PNG`, `JPEG`, `TIFF`, `WEBP`, up to `10 MB`) with extension, MIME, magic-byte, and SHA-256 validation.
- **Active Research Inference (`drdetect` EfficientNet-B0):** Pretrained scalar ordinal regression (`[0.5, 1.5, 2.5, 3.5]` thresholds) across five ICDR grades (`No DR`, `Mild`, `Moderate`, `Severe`, `Proliferative`) with `backbone.bn2` Grad-CAM overlays.
- **Interactive Retinal Viewer:** Zoom, pan, fit-to-screen, original/Grad-CAM toggle, and opacity slider.
- **Clinician Review & Case Management:** Searchable, filterable dashboard (`Pending`, `In Progress`, `Resolved`), independent clinician grading, and audit logging.
- **Optimized PDF Reporting:** ReportLab PDF generation embedding `300 DPI` downsampled previews without modifying original stored images.

## 4. Screenshots

*(Captured using synthetic/research demo accounts and public `IDRiD_005` CC BY 4.0 fundus imagery.)*

| Dashboard | New Screening |
| :---: | :---: |
| ![Dashboard](docs/ui-audit/final/01-dashboard-desktop.png) | ![New Screening](docs/ui-audit/final/02-screening-desktop.png) |

| Case Details & Viewer | Reports | Resolved Cases |
| :---: | :---: | :---: |
| ![Case Details](docs/ui-audit/final/03-case-details-desktop.png) | ![Reports](docs/ui-audit/final/04-reports-desktop.png) | ![Resolved Cases](docs/ui-audit/final/05-resolved-desktop.png) |

## 5. System Architecture & Technology Stack

See [docs/architecture/system-architecture.md](docs/architecture/system-architecture.md) for the full Mermaid architecture diagram, BFF cookie flow, security controls, and [docs/api.md](docs/api.md) for endpoint schemas.

| Layer | Technology |
| :--- | :--- |
| **Frontend & BFF** | Next.js 16 (App Router, Turbopack), React 19, TypeScript, Tailwind CSS 4, Radix UI, Recharts |
| **Backend API** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2 |
| **Database & Migrations** | SQLite (local dev default) / PostgreSQL 16+ (production/CI), SQLAlchemy 2.0, Alembic |
| **Auth & Security** | `bcrypt`, `PyJWT` (`HS256` + `jti` revocation), `httpOnly` `SameSite=Lax` cookies, DB-backed rate limiting |
| **ML & Imaging** | PyTorch, `timm` (`EfficientNet-B0`), `torchvision` (`EfficientNetB3` offline), OpenCV, NumPy, Pillow |
| **PDF Reporting** | ReportLab |

## 6. Machine Learning Methodology

- **Active Inference Model (`drdetect_b0_regression`):** Upstream `drdetect` **EfficientNet-B0** checkpoint (`drdetect_best.ckpt`), trained by its original author on APTOS 2019 using a **scalar ordinal regression head**.
- **Preprocessing & Decoding:** `512×512` `circle_crop` + Ben Graham illumination normalization; continuous score decoded with thresholds `[0.5, 1.5, 2.5, 3.5]` into `No DR`, `Mild`, `Moderate`, `Severe`, and `Proliferative`. Five-class probabilities are not fabricated (`probabilities_json={}`, `is_calibrated=False`).
- **Explainability:** Grad-CAM targeting `backbone.bn2`, saved separately from original uploaded images.
- **Preserved Offline Pipeline:** A separate native `EfficientNetB3` 5-class pipeline (`300×300` preprocessing, `70/15/15` perceptual-hash-grouped APTOS splits in `backend/ml/`) is preserved for offline research experiments and is **not** the active inference model.

## 7. Dataset & Evaluation Results (Not Clinical Validation)

External evaluation was performed offline on the **IDRiD** Disease Grading training set (`413` original images; `5` duplicate SHA-256 pairs including `2` conflicting-label pairs removed to form the **`n = 406` deduplicated primary cohort**).

| Metric (`n = 406` Deduplicated IDRiD Cohort) | Result |
| :--- | ---: |
| Accuracy | `0.6108` |
| Quadratic Weighted Kappa (QWK) | `0.8360` |
| Referable DR Sensitivity (`>= 1.5`) | `0.8346` |
| Referable DR Specificity (`< 1.5`) | `0.9671` |
| Referable DR ROC-AUC | `0.9682` |
| Macro F1 | `0.5187` |
| Referable DR False Negatives | `42` of `254` referable cases |

Full `n = 413` vs. `n = 406` metrics, error analysis, limitations, and proposed future clinical validation are documented separately:
- [docs/research_results.md](docs/research_results.md) & [docs/idrid_external_evaluation.md](docs/idrid_external_evaluation.md)
- [docs/idrid_error_analysis.md](docs/idrid_error_analysis.md)
- [docs/research/limitations.md](docs/research/limitations.md) & [docs/limitations.md](docs/limitations.md)
- [docs/research/clinical-validation-protocol.md](docs/research/clinical-validation-protocol.md) (proposed future work only)

## 8. Model Acquisition (Checkpoint Not Redistributed)

`drdetect_best.ckpt` is **not** included in this repository. Download `best.ckpt` from [huggingface.co/adarshcod30/drdetect-dr-screening](https://huggingface.co/adarshcod30/drdetect-dr-screening), place it at `backend/ml/checkpoints/drdetect_best.ckpt`, and verify its pinned SHA-256 checksum:

```powershell
Get-FileHash backend\ml\checkpoints\drdetect_best.ckpt -Algorithm SHA256
# Expected: D68840814A7BFB0673EF965A0AA8D9BB1A3709BC38EB293FC9797EC5EC8A95DC
```

Users must comply with the upstream **Research Use Only** weight restrictions (clinical, diagnostic, and commercial use are prohibited).

## 9. Installation, Configuration & Local Setup (Windows PowerShell)

Local development uses **SQLite**—no PostgreSQL, Docker, or Redis installation is required.

### Prerequisites
- **Node.js** 20+ and `npm`
- **Python** 3.11+

### 1. Backend Setup, Environment & Database Migrations
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```
Edit `backend/.env` for local SQLite development:
```env
ENVIRONMENT=development
DATABASE_URL=sqlite:///./data/off_by_one.db
JWT_SECRET_KEY=<generate with: python -c "import secrets; print(secrets.token_urlsafe(48))">
MODEL_BACKEND=drdetect_b0_regression
MODEL_WEIGHTS_PATH=./ml/checkpoints/drdetect_best.ckpt
MODEL_EXPECTED_SHA256=d68840814a7bfb0673ef965a0aa8d9bb1a3709bc38eb293fc9797ec5ec8a95dc
```
Run Alembic migrations (`0001`–`0004`) and optional initial user seeding (`INITIAL_*_PASSWORD` in `backend/.env`):
```powershell
New-Item -ItemType Directory -Force -Path data | Out-Null
python -m alembic upgrade head
python -m app.scripts.init_db
```

### 2. Frontend Setup & Environment
```powershell
cd ..
Copy-Item .env.example .env.local
npm install
```
Default `.env.local` connects to `FASTAPI_URL=http://127.0.0.1:8000` with `COOKIE_SECURE=false` for local HTTP.

### 3. Run Locally
Terminal 1 (FastAPI backend):
```powershell
cd backend
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
Terminal 2 (Next.js frontend):
```powershell
npm run dev
```
Open `http://localhost:3000`.

## 10. Testing Instructions

- **Backend (`pytest`):**
  ```powershell
  cd backend
  python -m pytest -v -p no:cacheprovider
  ```
- **Frontend (TypeScript & Production Build):**
  ```powershell
  npx tsc --noEmit
  npm run build
  ```
- **PostgreSQL 16 CI:** Configured in [.github/workflows/postgres-ci.yml](.github/workflows/postgres-ci.yml) (not yet executed in GitHub Actions).

## 11. Project Structure

```text
off_by_one-main/
├── app/                          # Next.js 16 App Router pages & /api/* BFF routes
├── components/                   # UI components (RetinalViewer, PredictionChart, Sidebar, TopNav, ui/)
├── lib/                          # api-client.ts, auth-context.tsx, server-proxy.ts, types.ts
├── proxy.ts                      # Next.js 16 route protection
├── docs/                         # architecture/, research/, production-readiness/, ui-audit/
├── .github/workflows/            # postgres-ci.yml (SQLite & PostgreSQL 16 CI)
├── .env.example                  # Frontend/BFF environment template
└── backend/
    ├── app/                      # FastAPI routers, models, schemas, security, deps, services, scripts
    ├── alembic/                  # Alembic migrations (0001–0004)
    ├── ml/                       # Dataset loaders, offline training/eval, manifests, checkpoints/
    ├── storage/                  # Private storage (uploads/, gradcam/, reports/) — git-ignored
    ├── tests/                    # Pytest suite
    ├── requirements.txt
    └── .env.example
```

## 12. Research Limitations & Disclaimer

- **Not Clinically Validated:** No prospective clinical trial, IRB approval, or regulatory clearance exists.
- **False-Negative & Undergrading Bias:** `42/254` referable DR cases were false negatives on IDRiD (`n = 406`), and `Mild` (`n = 18`) F1 was `0.1867`.
- **Explainability & Quality Heuristics:** Grad-CAM does not prove lesion-level clinical reasoning, and OpenCV quality checks are unvalidated heuristics. See [docs/research/limitations.md](docs/research/limitations.md).

## 13. Licensing & Attribution

- **Project Source Code Licence:** Original Off-by-One 2.0 source code is licensed under the **MIT License** (see [LICENSE](LICENSE), `Copyright (c) 2026 Off-by-One 2.0 Contributors`). This licence applies **only** to original project source code and does **not** apply to third-party model weights, external datasets, third-party libraries, or third-party images/assets, each of which remains governed by its own licence and usage restrictions.
- **Upstream `drdetect` Code & Weights:** Upstream code in `adarshcod30/Diabetic-Retinopathy-Detection` is MIT-licensed (`Copyright (c) 2026 Adarsh Dwivedi`). The `drdetect_best.ckpt` weights (`adarshcod30/drdetect-dr-screening`) are **Research Use Only** (clinical, diagnostic, and commercial use prohibited) and are not redistributed here.
- **Datasets & Screenshots:** IDRiD is used under **CC BY 4.0** (screenshots showing `IDRiD_005` retain IDRiD attribution); APTOS 2019 is governed by Kaggle competition rules (raw images and derived manifests excluded from public staging).
