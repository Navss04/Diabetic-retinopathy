# Phase 19.3 — Production HTTPS & Configuration Hardening

> **Scope:** Hardened FastAPI production configuration validation, `TrustedHostMiddleware`, trusted-proxy `X-Forwarded-Proto` HTTPS enforcement, strict CORS rules, validated JWT lifetime (`expires_in`), environment-driven BFF cookies, and non-silent BFF logout error reporting. No ML weights, preprocessing, thresholds, Grad-CAM, PDF generation, or SQLite data were modified.

---

## 1. Production Configuration (`backend/app/config.py`)

When `ENVIRONMENT=production`, `Settings.validate_production_config()` enforces:
- `ENVIRONMENT` normalized and restricted to `{"development", "test", "staging", "production"}`.
- `DEBUG` must be `False`.
- `JWT_SECRET_KEY` must not equal `DEV_INSECURE_JWT_SECRET` and must be at least `32` characters.
- `DATABASE_URL` must parse via SQLAlchemy `make_url`, use `postgresql*` (SQLite is rejected), specify a database name and username, and must not target `localhost`, `127.0.0.1`, `::1`, or `0.0.0.0`.
- `ALLOWED_HOSTS` must list explicit hostnames and must not contain `*`.
- `CORS_ORIGINS` must list explicit `https://` origins, must not contain `*`, and must not reference `localhost` or loopback addresses.

Local `development` and `test` environments continue to allow `sqlite:///./data/off_by_one.db`, `http://localhost:3000`, and `ENFORCE_HTTPS=False`.

---

## 2. HTTPS & Reverse-Proxy Assumptions (`backend/app/main.py`)

- **Application Factory:** `create_app(custom_settings=None)` configures `FastAPI(..., debug=active_settings.DEBUG)`.
- **Trusted Hosts:** `TrustedHostMiddleware` enforces `ALLOWED_HOSTS` (defaulting to `localhost,127.0.0.1,testserver` in development).
- **HTTPS Enforcement (`ENFORCE_HTTPS=True`):**
  - Assumes TLS is terminated at a reverse proxy whose IP/CIDR is explicitly listed in `TRUSTED_PROXY_IPS`.
  - `X-Forwarded-Proto` is honored **only** when `request.client.host` matches `TRUSTED_PROXY_IPS`; spoofed `X-Forwarded-Proto: https` headers from untrusted clients are ignored and redirected (`307`) to `https://`.
  - Local development keeps `ENFORCE_HTTPS=False` so `http://127.0.0.1:8000` works without redirect loops.

---

## 3. Cookie Configuration & Logout BFF (`lib/server-proxy.ts`, `app/api/auth/*`)

- **Environment-Driven Attributes:**
  - `AUTH_COOKIE_NAME` (default `dr_token`)
  - `AUTH_COOKIE_PATH` (default `/`)
  - `AUTH_COOKIE_SAMESITE` (`lax` | `strict` | `none`, default `lax`)
  - `AUTH_COOKIE_MAX_AGE` (default `604800` seconds; `login/route.ts` uses `expires_in` from FastAPI `/auth/login` when present so cookie `maxAge` matches `JWT_EXPIRE_MINUTES * 60`)
  - `COOKIE_SECURE`: In `NODE_ENV=production`, `isSecureRequest()` enforces `Secure=true` and throws an error if `COOKIE_SECURE=false` is configured. In development, `COOKIE_SECURE=false` is permitted for local HTTP.
- **Attribute Consistency:** `setAuthCookie`, `clearAuthCookie`, `forwardJsonResponse` (`401` cleanup), and `logout/route.ts` share the same `buildCookieAttributes()` helper (`httpOnly: true`, `secure`, `sameSite`, `path`).
- **Logout Error Reporting (`app/api/auth/logout/route.ts`):** Always clears the browser `dr_token` cookie, but returns the backend `5xx`/`502` status with `{ success: false, server_revoked: false, detail: ... }` if FastAPI fails to confirm server-side revocation (`401` returns `200` with `server_revoked: false`).

---

## 4. JWT Expiry Configuration (`backend/app/config.py`, `schemas.py`, `routers/auth.py`)

- `JWT_EXPIRE_MINUTES` is validated with `Field(default=60 * 24 * 7, ge=1, le=60 * 24 * 30)` (`HS256` preserved).
- `TokenResponse` includes `expires_in: int` (`settings.JWT_EXPIRE_MINUTES * 60`) so the Next.js BFF sets cookie `maxAge` to match the token lifetime.

---

## 5. Verification & Test Results

- **Backend Test Suite (`python -m pytest -v -p no:cacheprovider`):** **`69 passed, 1 warning in 52.09s`** (all 62 existing tests + 7 new tests in `backend/tests/test_production_security.py`, with `test_drdetect_integration.py::test_production_jwt_secret_validation` updated for the stricter production `Settings` validators).
- **Frontend TypeScript & Build (`npx.cmd tsc --noEmit` + `npm.cmd run build`):** Exited with code `0` (`Next.js 16.1.6` Turbopack).
- **Live Next.js BFF Logout Failure Check:** With FastAPI stopped and `COOKIE_SECURE=true` in `next start`, `POST /api/auth/logout` returned `502` with `{'success': False, 'server_revoked': False, 'detail': 'Browser session cleared, but server-side token revocation could not be confirmed'}` and `Set-Cookie: dr_token=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=lax`. Ports `3000` and `8000` were verified closed afterward.

---

## 6. Remaining Deployment Requirements

- Live PostgreSQL (`16+`) runtime execution and live TLS reverse-proxy (`HTTPS`) termination remain unverified locally because PostgreSQL, Docker, and a public TLS proxy are not installed on this machine.
