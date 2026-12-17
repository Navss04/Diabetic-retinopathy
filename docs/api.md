# API Reference — Off-by-One 2.0

All browser requests go through Next.js BFF routes (`/api/*`), which forward authenticated requests (`Authorization: Bearer <token>` from `httpOnly` cookie `dr_token`) to FastAPI.

---

## 1. Health

### `GET /health` (FastAPI)
- **Auth**: Public
- **Response (`200`)**:
  ```json
  {
    "status": "ok",
    "database": "connected",
    "model_status": "unavailable",
    "message": "DR inference unavailable: No DR-trained checkpoint path configured"
  }
  ```

---

## 2. Authentication & Users

### `POST /auth/login` (BFF: `POST /api/auth/login`)
- **Auth**: Public
- **Request**: `{ "email": "string", "password": "string" }`
- **Response (`200`)**:
  - FastAPI returns `{ "access_token": "jwt", "token_type": "bearer", "user": UserOut }`
  - Next.js BFF sets `httpOnly` cookie `dr_token` and returns `{ "user": UserOut }`
- **Errors**: `401` (invalid credentials), `403` (inactive account), `422` (validation error)

### `POST /api/auth/logout` (BFF only)
- **Auth**: Public
- **Response (`200`)**: `{ "success": true }` (clears `dr_token` cookie)

### `GET /auth/me` (BFF: `GET /api/auth/me`)
- **Auth**: Any active authenticated user
- **Response (`200`)**: `UserOut` (`id`, `email`, `name`, `role`, `is_active`, `created_at`)
- **Errors**: `401`

### `POST /auth/register` (BFF: `POST /api/auth/register`)
- **Auth**: `admin` role required
- **Request**: `{ "email": "string", "password": "min 8 chars", "name": "string", "role": "doctor|researcher|admin" }`
- **Response (`201`)**: `UserOut`
- **Errors**: `401`, `403`, `409` (duplicate email), `422`

---

## 3. Screening Image Upload

### `POST /screening/upload` (BFF: `POST /api/screening/upload`)
- **Auth**: `doctor`, `admin`
- **Content-Type**: `multipart/form-data`
- **Form Fields**:
  - `file`: Retinal image (`JPEG`, `PNG`, `TIFF`, `WEBP`; max 10 MB; magic-byte validated)
  - `patient_name`: string (`1..255`)
  - `age`: integer (`0..120`)
  - `gender`: `M | F | O`
  - `patient_identifier` (optional): string (`<= 128`)
  - `eye_side` (optional, default `Unknown`): `OD | OS | Unknown`
- **Response (`201`)**: `CaseOut` (excludes internal storage paths)
- **Errors**: `400` (invalid file/magic bytes/size), `401`, `403`, `422`

---

## 4. Case Management & Private Media

### `GET /cases` (BFF: `GET /api/cases`)
- **Auth**: `doctor` (own cases only), `researcher` (all), `admin` (all)
- **Query Params**: `page` (default `1`), `page_size` (`1..100`, default `20`), `status` (`Pending|In Progress|Resolved`), `eye_side` (`OD|OS|Unknown`), `grade` (`None|Mild|Moderate|Severe|Proliferative`), `q` (search `patient_name` or `patient_identifier`)
- **Response (`200`)**: `{ "items": [CaseOut], "total": int, "page": int, "page_size": int, "total_pages": int }`

### `GET /cases/{case_id}` (BFF: `GET /api/cases/{id}`)
- **Auth**: Owner `doctor`, `researcher`, `admin`
- **Response (`200`)**: `CaseOut` (includes `latest_prediction` and `clinician_review`)
- **Errors**: `401`, `403` (IDOR blocked), `404`

### `PATCH /cases/{case_id}` (BFF: `PATCH /api/cases/{id}`)
- **Auth**: Owner `doctor`, `admin`
- **Request**: Partial `{ patient_identifier, patient_name, age, gender, eye_side, status }`
- **Status Transitions**: `Pending -> In Progress | Resolved`, `In Progress -> Resolved` (`Resolved` cannot regress)
- **Response (`200`)**: `CaseOut`
- **Errors**: `400` (invalid transition), `401`, `403`, `404`

### `PUT /cases/{case_id}/resolve` (BFF: `PUT /api/cases/{id}/resolve`)
- **Auth**: Owner `doctor`, `admin`
- **Response (`200`)**: `CaseOut` (`status = "Resolved"`, `resolved_at` set)

### `GET /cases/{case_id}/predictions`
- **Auth**: Owner `doctor`, `researcher`, `admin`
- **Response (`200`)**: `PredictionOut[]` (newest first)

### `PUT /cases/{case_id}/review` (BFF: `PUT /api/cases/{id}/review`)
- **Auth**: Owner `doctor`, `admin`
- **Request**: `{ "clinician_grade": "None|Mild|Moderate|Severe|Proliferative", "clinical_notes": "string?", "resolve_case": false }`
- **Response (`200`)**: `ClinicianReviewOut` (preserves original `Prediction` untouched)

### `GET /cases/{case_id}/image` (BFF: `GET /api/cases/{id}/image`)
- **Auth**: Owner `doctor`, `researcher`, `admin`
- **Response (`200`)**: Binary image stream (`Cache-Control: private, no-store`)
- **Errors**: `401`, `403`, `404`

### `GET /cases/{case_id}/gradcam` (BFF: `GET /api/cases/{id}/gradcam`)
- **Auth**: Owner `doctor`, `researcher`, `admin`
- **Response (`200`)**: Binary `image/png` Grad-CAM overlay (`Cache-Control: private, no-store`)
- **Errors**: `401`, `403`, `404`

---

## 5. Prediction

### `POST /predict` (BFF: `POST /api/predict`)
- **Auth**: Owner `doctor`, `admin`
- **Request**: `{ "case_id": "uuid", "generate_gradcam": true }`
- **Response (`201`)**: `PredictionOut` (`predicted_grade`, `confidence`, `probabilities_json`, `quality_score`, `is_gradable`, `has_gradcam`, `model_name`, `model_version`, `weights_sha256`, `inference_time_ms`, `created_at`)
- **Errors**:
  - `503`: DR model checkpoint is unavailable (records `PREDICTION_FAILED` audit log; never returns mock predictions)
  - `422`: Image cannot be decoded
  - `401`, `403`, `404`

---

## 6. PDF Reporting

### `POST /reports/generate` (BFF: `POST /api/report/generate`)
- **Auth**: Owner `doctor`, `admin`
- **Request**: `{ "case_id": "uuid" }`
- **Response (`201`)**: `ReportOut` (`id`, `case_id`, `prediction_id`, `generated_by`, `generated_at`, `download_url`)

### `GET /reports` (BFF: `GET /api/report`)
- **Auth**: `doctor` (own cases), `researcher` (all), `admin` (all)
- **Query Params**: `page`, `page_size`, `case_id`
- **Response (`200`)**: `{ "items": [ReportOut], "total": int, "page": int, "page_size": int, "total_pages": int }`

### `GET /reports/{report_id}/download` (BFF: `GET /api/report/{id}/download`)
- **Auth**: Owner `doctor`, `researcher`, `admin`
- **Response (`200`)**: Binary `application/pdf` stream (`Cache-Control: private, no-store`)
- **Errors**: `401`, `403`, `404`
