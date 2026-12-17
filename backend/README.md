# Off-by-One 2.0 — FastAPI Backend API Documentation

> **Disclaimer:** Research and decision-support software only. Not an autonomous diagnostic device.

Interactive OpenAPI/Swagger documentation is available at `GET /docs` when running the FastAPI server (`uvicorn app.main:app --host 127.0.0.1 --port 8000`).

---

## Endpoints Overview

| Method | Path | Auth / Roles | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Database status & honest `model_status` (`available` / `unavailable`) |
| `POST` | `/auth/login` | Public | Verify email/password (`bcrypt`), issue JWT (`access_token`) |
| `GET` | `/auth/me` | Any authenticated user | Return current user profile |
| `POST` | `/auth/register` | `admin` | Create user account (`doctor`, `researcher`, `admin`) |
| `POST` | `/screening/upload` | `doctor`, `admin` | Upload retinal image (`multipart/form-data`) to private storage & create `Pending` case |
| `GET` | `/cases` | `doctor` (own), `researcher`, `admin` | Paginated case list (`page`, `page_size`, `status`, `eye_side`, `grade`, `q`) |
| `GET` | `/cases/{case_id}` | Owner `doctor`, `researcher`, `admin` | Retrieve case + latest prediction + clinician review |
| `PATCH` | `/cases/{case_id}` | Owner `doctor`, `admin` | Update patient metadata or valid status (`Pending -> In Progress -> Resolved`) |
| `PUT` | `/cases/{case_id}/resolve` | Owner `doctor`, `admin` | Mark case `Resolved` with server timestamp |
| `GET` | `/cases/{case_id}/predictions` | Owner `doctor`, `researcher`, `admin` | List all predictions for a case |
| `PUT` | `/cases/{case_id}/review` | Owner `doctor`, `admin` | Submit/update clinician assessment (`clinician_grade`, `clinical_notes`, `resolve_case`) |
| `GET` | `/cases/{case_id}/image` | Owner `doctor`, `researcher`, `admin` | Stream original private fundus image (`Cache-Control: private, no-store`) |
| `GET` | `/cases/{case_id}/gradcam` | Owner `doctor`, `researcher`, `admin` | Stream latest Grad-CAM overlay PNG |
| `POST` | `/predict` | Owner `doctor`, `admin` | Run `DRInferenceService` (returns `503` if no validated DR checkpoint is loaded) |
| `POST` | `/reports/generate` | Owner `doctor`, `admin` | Generate PDF report in private storage |
| `GET` | `/reports` | `doctor` (own), `researcher`, `admin` | Paginated list of generated reports |
| `GET` | `/reports/{report_id}/download` | Owner `doctor`, `researcher`, `admin` | Stream generated PDF (`application/pdf`) |

---

## Key Request & Response Schemas

- **`POST /screening/upload`** (`multipart/form-data`):
  - Fields: `file` (JPEG/PNG/TIFF/WEBP, max 10 MB), `patient_name`, `age` (`0..120`), `gender` (`M|F|O`), optional `patient_identifier`, optional `eye_side` (`OD|OS|Unknown`).
  - Response (`201`): `CaseOut` (excludes internal `image_storage_key`).
- **`POST /predict`** (`application/json`):
  - Request: `{ "case_id": "<uuid>", "generate_gradcam": true }`
  - Response (`201`): `PredictionOut` (`predicted_grade`, `confidence`, `probabilities_json`, `quality_score`, `is_gradable`, `has_gradcam`, `model_name`, `model_version`, `weights_sha256`, `inference_time_ms`, `created_at`).
  - Error (`503`): Returned when no DR-trained checkpoint is loaded.
- **`PUT /cases/{case_id}/review`** (`application/json`):
  - Request: `{ "clinician_grade": "None|Mild|Moderate|Severe|Proliferative", "clinical_notes": "...", "resolve_case": false }`
  - Response (`200`): `ClinicianReviewOut` (`agrees_with_ai` computed against latest prediction; original prediction preserved).
- **`POST /reports/generate`** (`application/json`):
  - Request: `{ "case_id": "<uuid>" }`
  - Response (`201`): `ReportOut` (`id`, `case_id`, `prediction_id`, `generated_by`, `generated_at`, `download_url`).
