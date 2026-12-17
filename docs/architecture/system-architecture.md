# System Architecture — Off-by-One 2.0

Off-by-One 2.0 is a research and decision-support diabetic retinopathy (DR) screening platform built with a **Next.js 16** frontend/BFF and a **Python FastAPI** backend, separating web session management, clinical/research workflows, private media storage, and PyTorch model inference.

---

## 1. Architecture Diagram

```mermaid
flowchart LR
    Browser["Browser Client\n(Next.js 16 App Router + Tailwind + Recharts)"]
    Proxy["proxy.ts\n(Route Protection)"]
    BFF["Next.js BFF (/api/*)\nhttpOnly Cookie (dr_token)\nlib/server-proxy.ts"]

    subgraph FastAPI["Python FastAPI Backend (backend/app/main.py)"]
        MW["Middleware:\nTrustedHost, CORS,\nTrusted-Proxy HTTPS"]
        Routers["Routers:\n/auth, /screening, /cases,\n/predict, /reports, /health"]
        Security["Security & Guards:\nbcrypt, HS256 JWT + jti,\nRBAC, IDOR, Rate Limiter,\nToken Revocation"]
        ML["DRInferenceService:\n512x512 circle_crop + Ben Graham\nEfficientNet-B0 Ordinal Regression\nbackbone.bn2 Grad-CAM"]
        PDF["ReportLab PDF Generator\n(300 DPI JPEG Fundus +\n300 DPI PNG Grad-CAM)"]
    end

    DB[("SQLAlchemy 2.0 + Alembic\n(SQLite Local Dev /\nPostgreSQL Production)")]
    Storage[("Private Storage (backend/storage/)\nuploads/, gradcam/, reports/\n(Never in Next.js public/)")]

    Browser --> Proxy --> BFF
    BFF -->|"Authorization: Bearer JWT"| MW --> Routers
    Routers --> Security
    Security --> DB
    Routers --> ML --> Storage
    Routers --> PDF --> Storage
```

---

## 2. Frontend & Next.js BFF Flow

- **Next.js 16 App Router:** Public landing (`/home`), login (`/login`), and protected workflow pages (`/dashboard`, `/screening`, `/cases/[id]`, `/reports`, `/resolved`).
- **Route Protection (`proxy.ts`):** Intercepts protected routes and redirects unauthenticated requests to `/login`.
- **BFF Proxy (`app/api/*`, `lib/server-proxy.ts`):**
  - `POST /api/auth/login` authenticates against FastAPI `/auth/login`, stores the `HS256` JWT exclusively in an `httpOnly`, `SameSite=Lax`, path-scoped cookie (`dr_token`) matching `expires_in`, and never exposes the raw JWT to browser JavaScript.
  - `COOKIE_SECURE` is `false` for local HTTP development and enforced `true` when `NODE_ENV=production`.
  - `POST /api/auth/logout` forwards to FastAPI `/auth/logout` to revoke the token server-side and always clears the browser cookie, reporting `5xx`/`502` (`server_revoked: false`) if backend revocation cannot be confirmed.

---

## 3. FastAPI Backend, Security & Rate Limiting

- **Middleware (`backend/app/main.py`):** `create_app()` configures `TrustedHostMiddleware` (`ALLOWED_HOSTS`), explicit `CORSMiddleware` (`CORS_ORIGINS`), and optional `ENFORCE_HTTPS` redirect middleware honoring `X-Forwarded-Proto` only from `TRUSTED_PROXY_IPS`.
- **Authentication & JWT Revocation (`security.py`, `deps.py`, `token_revocation.py`):**
  - `bcrypt` (`rounds=12`) password hashing; `HS256` JWTs with unique `uuid4` `jti`, `iat`, `exp` (`JWT_EXPIRE_MINUTES`, default `10080`), and `sub`.
  - `POST /auth/logout` hashes `jti` (`SHA-256`) into `revoked_tokens` (`expires_at` indexed) and prunes expired revocations; `get_current_user` fails closed (`HTTP 503`) if the revocation store is unreachable.
- **RBAC, IDOR & Audit Logging:** `doctor` (own cases), `researcher` (read-only), and `admin` (full access + user registration); all key actions are recorded in `audit_logs`.
- **Atomic Rate Limiting (`services/rate_limit.py`):** Database-backed `rate_limits` table (`ON CONFLICT (key) DO UPDATE ... RETURNING`) enforcing per-IP/account limits on `/auth/login`, per-IP limits on `/auth/register`, and per-user limits on `/screening/upload`, `/predict`, and `/reports/generate`, with amortized expired-bucket cleanup when `hit_count == 1`.

---

## 4. Database, Migrations & Private Storage

- **SQLite Local Dev & PostgreSQL Compatibility:** `backend/app/database.py` supports `sqlite:///./data/off_by_one.db` locally (enforcing `PRAGMA foreign_keys=ON`) and PostgreSQL (`postgresql+psycopg://...`, `JSONB`, `UUID`) in production/CI (`.github/workflows/postgres-ci.yml`). Production config (`ENVIRONMENT=production`) rejects SQLite, localhost DB URLs, `DEBUG=True`, `<32`-char JWT secrets, wildcard CORS/hosts, and non-`https://` CORS origins.
- **Alembic Migrations (`backend/alembic/versions/`):** `0001_initial_schema` (6 core tables), `0002_prediction_ordinal_fields`, `0003_rate_limits`, `0004_revoked_tokens`.
- **Private Storage (`services/storage.py`):** Validates extensions, MIME types, magic bytes, and size (`<= 10 MB`), stores uploads, Grad-CAM overlays, and PDFs under `backend/storage/` (outside `public/`), and streams them only to authorized users with `Cache-Control: private, no-store`.

---

## 5. ML Inference, Grad-CAM & PDF Reporting

- **Active Research Inference (`drdetect_b0_regression`):** Loads `backend/ml/checkpoints/drdetect_best.ckpt` with pinned SHA-256 verification (failing safely with `HTTP 503` if missing/corrupted), runs `512×512` `circle_crop` + Ben Graham preprocessing, outputs a scalar ordinal regression score decoded via `[0.5, 1.5, 2.5, 3.5]` (`probabilities_json={}`, `is_calibrated=False`), and generates `backbone.bn2` Grad-CAM overlays separately from original images.
- **Preserved Offline EfficientNetB3 Pipeline:** `backend/ml/training/train_efficientnet_b3.py` (`300×300`, 5-class head) is preserved for offline research experiments and is not the active inference model.
- **PDF Reporting (`services/report_pdf.py`):** Generates Research-Use-Only PDFs embedding `300 DPI` in-memory downsampled copies (`JPEG` for fundus, lossless `PNG` for Grad-CAM) without altering original stored files.
