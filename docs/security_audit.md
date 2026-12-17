# Security Audit — Off-by-One 2.0 (Phase 13)

> **Scope:** Code-level and test-verified security inspection of FastAPI (`backend/app/`) and Next.js 16 BFF (`proxy.ts`, `app/api/`). Passing unit/integration tests do **not** replace penetration testing or production infrastructure hardening.

---

## 1. Security Controls Assessment

| Control | Classification | Findings & Evidence |
|---|---|---|
| **Authentication Enforcement** | **Verified** | `get_current_user` (`backend/app/deps.py`) requires `Bearer` JWT, validates signature/expiry via `decode_access_token`, and checks `user.is_active`. Verified in `tests/test_auth.py`. |
| **JWT Cookie Handling (BFF)** | **Verified** | `app/api/auth/login/route.ts` stores the JWT in an `httpOnly` cookie (`dr_token`) via `setAuthCookie(..., isSecureRequest(request))` and never returns `access_token` to browser JS. |
| **Middleware / Proxy Route Protection** | **Partially verified** | `proxy.ts` redirects unauthenticated requests on `/dashboard`, `/screening`, `/reports`, `/resolved`, and `/cases/*` to `/login` when `dr_token` is absent, but checks cookie **presence** only (cryptographic verification occurs in FastAPI on API calls). |
| **Role-Based Authorization (RBAC)** | **Verified** | `require_roles(...)` enforces role checks (`admin` for `/auth/register`, `doctor`/`admin` vs. read-only `researcher`). Verified in `tests/test_auth.py` and `tests/test_phase3_api.py`. |
| **Case Ownership & IDOR Protection** | **Verified** | `get_authorized_case` (`backend/app/deps.py`) restricts access to `admin`, owning `doctor_id`, or `researcher` (when `allow_researcher_read=True`), returning `403` and logging warnings otherwise. |
| **Image Upload Validation** | **Verified** | `PrivateStorageService.save_fundus_image` enforces non-empty bytes, `<= MAX_UPLOAD_SIZE_BYTES` (`10 MB`), extension allowlist, MIME allowlist, and magic-byte detection (`JPEG`, `PNG`, `TIFF`, `WEBP`). Verified in `tests/test_storage.py`. |
| **Private Storage & Path Traversal** | **Verified** | Files are stored under `backend/storage/` (outside `public/`). `resolve_key` resolves paths and checks `candidate.relative_to(self.base_dir)`, raising `StorageValidationError` on traversal (`tests/test_storage.py`). |
| **Sensitive Info in Logs & Errors** | **Verified** | `main.py` catches unhandled exceptions with generic `"Internal server error"` (`500`). Auth/storage logs record user IDs, roles, storage keys, and truncated SHA-256 prefixes—no passwords or JWTs logged. |
| **Production Secret Validation** | **Verified** | `Settings.validate_production_secrets` (`backend/app/config.py`) rejects `DEV_INSECURE_JWT_SECRET` and secrets `< 32` chars when `ENVIRONMENT=production` (`tests/test_drdetect_integration.py`). |
| **Login Rate Limiting / Lockout** | **Requires remediation** | `POST /auth/login` (`backend/app/routers/auth.py`) has no per-IP or per-account rate limiting or brute-force lockout. |
| **JWT Revocation / Blocklist** | **Requires remediation** | Logout clears the browser `dr_token` cookie, but issued `HS256` JWTs remain valid until `JWT_EXPIRE_MINUTES` (`7` days default) unless a server-side revocation list is added. |
| **HTTPS Cookie Enforcement (`COOKIE_SECURE`)** | **Requires remediation** | `.env.example` sets `COOKIE_SECURE=false` for local HTTP development; production deployments must terminate TLS and set `COOKIE_SECURE=true`. |
