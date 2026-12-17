# System Architecture — Off-by-One 2.0

## High-Level Architecture

```mermaid
flowchart LR
    Browser["Browser (Next.js 16 / React 19 UI)"]
    Proxy["Next.js proxy.ts (Route Guard)"]
    BFF["Next.js BFF (/api/* Route Handlers)"]
    API["Python FastAPI Backend"]
    PG[("PostgreSQL (SQLAlchemy 2.0)")]
    Storage[("Private Storage (uploads, gradcam, reports)")]
    ML["DRInferenceService (PyTorch EfficientNetB3 + OpenCV + Grad-CAM)"]
    Offline["Offline ML Modules (backend/ml/training & evaluation)"]

    Browser --> Proxy
    Proxy -->|Protected pages| Browser
    Browser -->|Same-origin JSON / multipart / binary| BFF
    BFF -->|Server-to-server + Bearer JWT from httpOnly cookie| API
    API --> PG
    API --> Storage
    API --> ML
    ML --> Storage
    Offline -.->|Produces validated checkpoint .pt| ML
```

---

## 1. Frontend & Next.js BFF Layer

- **UI (`app/`)**: Preserves the Next.js 16 App Router structure (`/home`, `/login`, `/dashboard`, `/screening`, `/cases/[id]`, `/reports`, `/resolved`) using Tailwind CSS 4, Radix UI, and Recharts.
- **Route Protection (`proxy.ts`)**: Inspects the `dr_token` cookie on protected prefixes (`/dashboard`, `/screening`, `/reports`, `/resolved`, `/cases`) and redirects unauthenticated requests to `/login?next=<path>`.
- **BFF Route Handlers (`app/api/*`)**:
  - `lib/server-proxy.ts` reads `FASTAPI_URL` (server-only env var, never exposed to browser JS) and forwards requests with `Authorization: Bearer <token>` extracted from the `httpOnly` cookie.
  - Binary responses (`/api/cases/[id]/image`, `/api/cases/[id]/gradcam`, `/api/report/[id]/download`) are streamed directly with `Cache-Control: private, no-store`.

---

## 2. FastAPI Backend & Database

- **Application (`backend/app/main.py`)**: Configures structured logging, CORS for `CORS_ORIGINS`, global exception handling (never leaking stack traces), and mounts `health`, `auth`, `screening`, `cases`, `predict`, and `reports` routers.
- **PostgreSQL (`backend/app/models.py`)**:
  - `users` (`1:N` with `cases`, `clinician_reviews`, `reports`, `audit_logs`)
  - `cases` (`N:1` `users`, `1:N` `predictions` & `reports`, `1:1` `clinician_reviews`)
  - `predictions` (5-class `probabilities_json` in `JSONB`, quality metrics, model provenance, `gradcam_storage_key`)
  - `clinician_reviews` (independent clinician grade, `agrees_with_ai`, notes)
  - `reports` (PDF storage key, `prediction_id`, `generated_by`)
  - `audit_logs` (immutable action log without secrets/passwords)

---

## 3. Authentication Flow

1. User submits credentials on `/login` → `POST /api/auth/login`.
2. Next.js forwards credentials to FastAPI `POST /auth/login`.
3. FastAPI verifies the `bcrypt` hash, logs `LOGIN` in `audit_logs`, and returns `{ access_token, user }`.
4. Next.js sets an `httpOnly`, `SameSite=Lax` cookie (`dr_token`, `Secure` when HTTPS) and returns **only** `{ user }` to the browser.
5. On mount, `AuthProvider` (`lib/auth-context.tsx`) calls `GET /api/auth/me` → FastAPI `/auth/me` to validate the session.
6. `POST /api/auth/logout` clears `dr_token` (`maxAge: 0`).

---

## 4. Private Storage, Prediction Lifecycle & Clinician Review

1. **Upload**: `POST /screening/upload` validates extension, MIME type, magic bytes (`JPEG`, `PNG`, `TIFF`, `WEBP`), and max size (`10 MB`), computes SHA-256, writes to `backend/storage/uploads/{uuid}.{ext}`, and creates a `Pending` case.
2. **Prediction**: `POST /predict` verifies ownership (`doctor` owner or `admin`) and checks `DRInferenceService.is_available`:
   - If no validated DR checkpoint is loaded → logs `PREDICTION_FAILED` and returns `503 Service Unavailable`.
   - If loaded → runs OpenCV quality check & preprocessing, EfficientNetB3 inference, and Grad-CAM (saved separately to `backend/storage/gradcam/{uuid}.png`), persists `Prediction`, and transitions `Pending` → `In Progress`.
3. **Clinician Review**: `PUT /cases/{id}/review` records or updates `ClinicianReview` and `agrees_with_ai` without altering original `Prediction` rows.
4. **PDF Reporting**: `POST /reports/generate` builds a ReportLab PDF (case metadata, 5-class probabilities, model provenance, clinician notes, fundus + Grad-CAM images, and research disclaimer) into `backend/storage/reports/{uuid}.pdf`.
5. **Audit Logging**: Every login, upload, prediction attempt/failure, image/Grad-CAM view, review, report generation/download, and case resolution is recorded in `audit_logs`.
