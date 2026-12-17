# Diabetic Retinopathy Detection

Diabetic Retinopathy Detection is an AI-powered diabetic retinopathy research and decision-support application that combines retinal fundus image analysis, ordinal severity prediction, Grad-CAM visualization, clinician review workflows, and PDF report generation in one integrated web platform.

---

## Introduction

Diabetic retinopathy is an eye condition associated with diabetes that damages the blood vessels of the retina and can lead to preventable vision loss if left undetected. Clinicians examine colour fundus photographs of the retina to identify characteristic lesions and assess disease severity, but manual screening requires specialist expertise and can be time-consuming at scale.

This project uses deep learning to analyze retinal fundus images and estimate diabetic retinopathy severity across five ordered grades. To make model predictions interpretable, the application generates Grad-CAM heatmaps highlighting the retinal regions that most influenced the model's output. The platform brings image screening, prediction visualization, case tracking, clinician review, and PDF reporting together in one integrated workflow.

---

## Project Objectives

1. Develop an AI-based system for analyzing retinal fundus images.
2. Classify diabetic retinopathy into five ordered severity grades.
3. Provide visual explanations of model predictions using Grad-CAM.
4. Make retinal image screening and case tracking accessible through an integrated web application.
5. Support clinician review by keeping model predictions separate from clinician assessments.
6. Generate structured PDF reports containing screening results and visualizations.

---

## Key Features

### A. AI-Powered Retinal Image Analysis
- Upload retinal fundus images (`PNG`, `JPEG`, `TIFF`, `WEBP`, up to `10 MB`) with server-side file validation.
- Analyze images using the active EfficientNet-B0 ordinal regression model.
- Predict one of five International Clinical Diabetic Retinopathy (ICDR) severity grades: `No DR`, `Mild`, `Moderate`, `Severe`, and `Proliferative`.
- Display both the predicted severity grade and the underlying continuous ordinal score.
- Explain each prediction with a Grad-CAM spatial heatmap generated separately from the original image.

### B. Visual Explainability
- View the original uploaded retinal fundus photograph alongside its Grad-CAM visualization.
- Toggle between the original image and the Grad-CAM overlay to compare regions of interest.
- Inspect fine retinal detail with interactive zoom, pan, fit-to-screen, and reset controls, plus an adjustable overlay opacity slider.

### C. Screening and Case Management
- Create and manage retinal screening cases (`Pending`, `In Progress`, `Resolved`).
- View case metadata, screening history, and model outputs on a dedicated case details page.
- Search cases and filter by status across the dashboard, cases list, and resolved cases views.
- Record independent clinician grades, agreement flags, and clinical notes without overwriting the original AI prediction.

### D. Reports
- Generate downloadable PDF screening reports on demand from case records.
- Include case metadata, model prediction details, clinician review notes, retinal image previews, and Grad-CAM visualizations in each report.

---

## Application Screenshots

*(Captured using synthetic demo records and public `IDRiD_005` CC BY 4.0 retinal fundus imagery.)*

| Dashboard | New Screening |
| :---: | :---: |
| ![Dashboard](docs/ui-audit/final/01-dashboard-desktop.png) | ![New Screening](docs/ui-audit/final/02-screening-desktop.png) |

| Case Details & Retinal Viewer | Reports | Resolved Cases |
| :---: | :---: | :---: |
| ![Case Details](docs/ui-audit/final/03-case-details-desktop.png) | ![Reports](docs/ui-audit/final/04-reports-desktop.png) | ![Resolved Cases](docs/ui-audit/final/05-resolved-desktop.png) |

---

## How It Works

1. A user signs in to the web application.
2. The user uploads a retinal fundus image along with basic case details.
3. The FastAPI backend validates the image file, stores it privately, and preprocesses it.
4. The EfficientNet-B0 model analyzes the processed retinal image.
5. The model outputs a continuous ordinal regression score.
6. The score is mapped to one of five diabetic retinopathy severity grades using fixed thresholds.
7. Grad-CAM generates a visual heatmap showing which image regions influenced the prediction.
8. The predicted grade, ordinal score, and Grad-CAM overlay appear in the case details view.
9. A clinician can independently review the case and record a separate assessment.
10. A structured PDF report can be generated and downloaded for the case.

```mermaid
flowchart LR
    Login["1. User Sign-In"] --> Upload["2. Upload Fundus Image"]
    Upload --> Validate["3. Validate & Preprocess"]
    Validate --> Infer["4-6. EfficientNet-B0\nOrdinal Score -> 5 Grades"]
    Infer --> XAI["7. Grad-CAM Overlay"]
    XAI --> CaseView["8. Case Details Viewer"]
    CaseView --> Review["9. Independent Clinician Review"]
    Review --> Report["10. PDF Report Export"]
```

---

## System Architecture

The application separates the user interface, API orchestration, private file storage, and deep learning inference into distinct layers:

- **Next.js Frontend & BFF (`app/`, `components/`, `lib/`):** Renders the web interface and proxies authenticated requests to the backend API using `httpOnly` session cookies.
- **FastAPI Backend (`backend/app/`):** Exposes REST endpoints for authentication, screening uploads, case management, model inference, clinician reviews, and PDF report generation.
- **ML Inference Service (`backend/app/services/`):** Runs PyTorch inference and OpenCV preprocessing, storing Grad-CAM overlays separately from original uploaded images in private storage (`backend/storage/`).
- **Database Layer (`backend/app/models.py`, `backend/alembic/`):** Uses SQLAlchemy 2.0 and Alembic migrations with SQLite for local development and PostgreSQL compatibility for production and CI.

See [docs/architecture/system-architecture.md](docs/architecture/system-architecture.md) for the full system diagram and [docs/api.md](docs/api.md) for API endpoint details.

---

## Technology Stack

**Frontend**
- Next.js 16 (App Router, Turbopack)
- React 19
- TypeScript
- Tailwind CSS

**Backend**
- Python 3.11+
- FastAPI
- SQLAlchemy 2.0
- Alembic

**AI / Machine Learning**
- PyTorch
- EfficientNet-B0 (`drdetect` ordinal regression checkpoint)
- Grad-CAM
- OpenCV

**Database**
- SQLite for local development
- PostgreSQL compatibility

**Reporting**
- ReportLab

---

## Machine Learning Approach

- **Active Model:** EfficientNet-B0 (`drdetect_b0_regression`)
- **Task:** Five-grade diabetic retinopathy severity classification (`No DR`, `Mild`, `Moderate`, `Severe`, `Proliferative`)
- **Approach:** Scalar ordinal regression
- **Training Dataset Context:** APTOS 2019 (pretrained upstream checkpoint)
- **Input Resolution:** `512 × 512` (with circle cropping and Ben Graham illumination normalization)
- **Ordinal Thresholds:** `[0.5, 1.5, 2.5, 3.5]`
- **Grad-CAM Target Layer:** `backbone.bn2`

Rather than outputting calibrated per-class probabilities, the active model estimates a single continuous severity score on an ordinal scale. That score is then mapped to one of the five ordered disease grades using fixed thresholds (`< 0.5` for `No DR`, `0.5–1.5` for `Mild`, `1.5–2.5` for `Moderate`, `2.5–3.5` for `Severe`, and `>= 3.5` for `Proliferative`). If a valid checkpoint is missing or fails checksum verification, inference endpoints return `HTTP 503` instead of generating placeholder predictions.

---

## Research Evaluation

The frozen `drdetect` EfficientNet-B0 checkpoint (`drdetect_best.ckpt`) was evaluated offline on the **IDRiD** Disease Grading training set (`n = 413` original images; `5` exact SHA-256 duplicate pairs including `2` conflicting-label pairs were resolved to form the **`n = 406` deduplicated primary cohort**).

| Metric (`n = 406` Deduplicated IDRiD Cohort) | Result |
| :--- | ---: |
| Accuracy | `0.6108` |
| Quadratic Weighted Kappa (QWK) | `0.8360` |
| Referable DR Sensitivity (`>= 1.5`) | `0.8346` |
| Referable DR Specificity (`< 1.5`) | `0.9671` |
| Referable DR ROC-AUC | `0.9682` |
| Macro F1 | `0.5187` |
| Referable DR False Negatives | `42` of `254` referable cases |

Full `n = 413` cohort metrics, grade-by-grade error analysis, dataset provenance (IDRiD CC BY 4.0 and APTOS 2019), limitations, and a proposed future clinical validation protocol are documented separately:
- [docs/research_results.md](docs/research_results.md)
- [docs/idrid_external_evaluation.md](docs/idrid_external_evaluation.md)
- [docs/idrid_error_analysis.md](docs/idrid_error_analysis.md)
- [docs/research/limitations.md](docs/research/limitations.md)
- [docs/research/clinical-validation-protocol.md](docs/research/clinical-validation-protocol.md)

---

## Installation and Setup

Local development uses **SQLite** by default and does not require PostgreSQL, Docker, or Redis.

### Prerequisites
- **Node.js** 20+ and `npm`
- **Python** 3.11+

### 1. Backend Setup & Database Migrations
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Configure `backend/.env` for local SQLite development:
```env
ENVIRONMENT=development
DATABASE_URL=sqlite:///./data/off_by_one.db
JWT_SECRET_KEY=<generate with: python -c "import secrets; print(secrets.token_urlsafe(48))">
MODEL_BACKEND=drdetect_b0_regression
MODEL_WEIGHTS_PATH=./ml/checkpoints/drdetect_best.ckpt
MODEL_EXPECTED_SHA256=d68840814a7bfb0673ef965a0aa8d9bb1a3709bc38eb293fc9797ec5ec8a95dc
```

Run Alembic migrations (`0001`–`0004`) and optional initial user seeding (`INITIAL_ADMIN_PASSWORD` / `INITIAL_DOCTOR_PASSWORD` in `backend/.env`):
```powershell
New-Item -ItemType Directory -Force -Path data | Out-Null
python -m alembic upgrade head
python -m app.scripts.init_db
```

### 2. Model Checkpoint Acquisition & Verification
Model weights are not included in this repository and remain subject to the upstream Research Use Only terms. Download `best.ckpt` from [huggingface.co/adarshcod30/drdetect-dr-screening](https://huggingface.co/adarshcod30/drdetect-dr-screening), save it as `backend/ml/checkpoints/drdetect_best.ckpt`, and verify its SHA-256 checksum:

```powershell
Get-FileHash backend\ml\checkpoints\drdetect_best.ckpt -Algorithm SHA256
# Expected: D68840814A7BFB0673EF965A0AA8D9BB1A3709BC38EB293FC9797EC5EC8A95DC
```

### 3. Frontend Setup
```powershell
cd ..
Copy-Item .env.example .env.local
npm install
```

Default `.env.local` points to `FASTAPI_URL=http://127.0.0.1:8000` with `COOKIE_SECURE=false` for local HTTP development.

---

## Running the Application

Start the FastAPI backend in Terminal 1:
```powershell
cd backend
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Start the Next.js frontend in Terminal 2:
```powershell
npm run dev
```

Open `http://localhost:3000` in your browser.

---

## Testing

### Backend (`pytest`)
Run the standard backend test suite (excludes tests requiring local dataset manifests or model weights):
```powershell
cd backend
python -m pytest -v -m "not external_assets" -p no:cacheprovider
```

Run all tests including external-asset tests (requires `drdetect_best.ckpt` and local manifests):
```powershell
cd backend
python -m pytest -v -p no:cacheprovider
```

### Frontend (`TypeScript` & Production Build)
```powershell
npx tsc --noEmit
npm run build
```

### CI Workflow
Automated CI validates backend tests using SQLite and PostgreSQL 16, including database migrations and compatibility tests ([.github/workflows/postgres-ci.yml](.github/workflows/postgres-ci.yml)).
