# Live FastAPI & Next.js Integration on SQLite — Off-by-One 2.0 (Phase 16.3)

> **Final Server State:** Both FastAPI (`uvicorn`) and Next.js (`next start`) were **stopped** cleanly after verification. The persistent SQLite database (`backend/data/off_by_one.db`) and `.env` / `.env.local` configurations remain intact.

---

## 1. Startup Commands Used

- **FastAPI Backend (`backend/`):**
  ```powershell
  python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
  ```
- **Next.js Frontend (project root):**
  ```powershell
  npm.cmd run start -- -H 127.0.0.1 -p 3000
  ```
- **Frontend Configuration (`.env.local`):** Copied from `.env.example` (`FASTAPI_URL=http://127.0.0.1:8000`, `AUTH_COOKIE_NAME=dr_token`, `COOKIE_SECURE=false`, `NODE_ENV=development`).

---

## 2. Backend Health & Model Availability

- **Alembic Revision:** `0002_prediction_ordinal_fields (head)`
- **`GET http://127.0.0.1:8000/health`:**
  - **Status:** `200 OK`
  - **Payload:**
    ```json
    {
      "status": "ok",
      "database": "connected",
      "model_status": "available",
      "message": "DR model loaded (drdetect-dr-screening-best-ckpt)."
    }
    ```
- **ML Inference Note:** `drdetect_best.ckpt` (`EfficientNet-B0` ordinal regression, SHA-256 verified) is loaded and available. No fabricated predictions were submitted, and end-to-end retinal image inference was **not** browser-tested in this phase.

---

## 3. Frontend & Next.js BFF Proxy Results

Verified in a live `1440 × 1000` browser session against `http://127.0.0.1:3000`:
- **`/home`:** `200 OK`; landing page and static assets loaded cleanly; `GET /api/auth/me` returned `401 Unauthorized` (live FastAPI proxy working).
- **`/login`:** `200 OK`; login form rendered cleanly; `GET /api/auth/me` returned `401 Unauthorized`.
- **`/dashboard` (unauthenticated):** Redirected to `http://127.0.0.1:3000/login?next=%2Fdashboard` (`307` -> `200 OK`).
- **HTTP `502` Responses:** `0`
- **Uncaught Frontend Runtime / Console Errors:** `0`
- **Minor Expected Asset Note:** `GET /_vercel/insights/script.js` returned `404` (`net::ERR_ABORTED`) when running outside Vercel hosting.

---

## 4. Authentication & SQLite Persistence Results

Verified end-to-end through the Next.js BFF (`http://127.0.0.1:3000/api/auth/*`) → FastAPI → `backend/data/off_by_one.db`:
- **Initial Admin Seeding:** `seed_initial_users` created `admin@offbyone.local` using an ephemeral in-memory password (never printed or logged).
- **Invalid Login (`POST /api/auth/login`):** `401 Unauthorized`
- **Valid Admin Login (`POST /api/auth/login`):** `200 OK`, `httpOnly` `dr_token` cookie set, raw `access_token` omitted from JSON body (`has_token_in_body=False`, `has_cookie=True`).
- **Authenticated `/me` (`GET /api/auth/me`):** `200 OK` (`role: "admin"`).
- **Admin User Registration (`POST /api/auth/register`):** `201 Created` (`role: "doctor"`).
- **Logout (`POST /api/auth/logout`):** `200 OK`; subsequent `GET /api/auth/me` returned `401 Unauthorized`.
- **SQLite Persistence Verified:** `users` count = `2`, `audit_logs` count = `2` (`['LOGIN', 'CREATE_USER']`).

---

## 5. Remaining Blockers / Untested Scope

- **Protected UI Pages & Inference in Browser:** Authenticated `/dashboard`, `/screening`, `/cases/[id]`, `/reports`, `/resolved`, and live retinal image inference + PDF download were **not** browser-tested in Phase 16.3.
- **PostgreSQL:** Still not installed locally; configuration remains preserved in `backend/app/database.py` and `backend/alembic/` for future deployment.
