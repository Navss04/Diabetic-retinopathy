# Phase 19.2 — JWT Revocation & Token Lifecycle

> **Scope:** Implemented server-side JWT `jti` revocation and synchronized Next.js BFF + FastAPI logout. No ML weights, preprocessing, thresholds, Grad-CAM, PDF generation, rate-limiting logic, or UI design were modified, and both servers were stopped cleanly.

---

## 1. Files Modified & Created

- **Modified:** `backend/app/security.py` — Added `jti: str(uuid.uuid4())` to `create_access_token` and `hash_jti(jti)` (`SHA-256` hex digest).
- **Modified:** `backend/app/models.py` — Added `RevokedToken` (`revoked_tokens` table: `jti_hash` PK, `expires_at` indexed, `revoked_at`).
- **Created:** `backend/alembic/versions/0004_revoked_tokens.py` — Alembic migration creating `revoked_tokens` and `ix_revoked_tokens_expires_at`.
- **Created:** `backend/app/services/token_revocation.py` — Idempotent `revoke_token` (`ON CONFLICT (jti_hash) DO NOTHING` + expired-entry pruning) and fail-closed `is_token_revoked` (`HTTP 503` on `SQLAlchemyError`).
- **Modified:** `backend/app/deps.py` — Updated `get_current_user` via `validate_token_and_load_user` to require `sub`, `jti`, `exp`, check `is_token_revoked`, and reject revoked/missing-`jti` tokens with `HTTP 401`.
- **Modified:** `backend/app/routers/auth.py` — Added idempotent `POST /auth/logout` revoking the current token's `jti` and recording `AuditLog(action="LOGOUT")`.
- **Modified:** `app/api/auth/logout/route.ts` — Forwards `POST /auth/logout` through `proxyToFastApi` and clears `dr_token` with `clearAuthCookie(response, isSecureRequest(request))` regardless of backend outcome.
- **Created:** `backend/tests/test_jwt_revocation.py` — 6 test suites covering `jti` uniqueness, idempotent logout, multi-session isolation, restart persistence, missing-`jti` rejection, fail-closed `503`, and `0004` upgrade/downgrade.
- **Created:** `docs/production-readiness/phase19-2-jwt-revocation.md`.

---

## 2. Token Lifecycle & Security Considerations

- **Issuance:** Each login issues an `HS256` JWT (`7`-day default expiry preserved) with a unique CSPRNG `uuid4` `jti`.
- **Storage:** Only `SHA-256(jti)` (`64` hex chars) is stored in `revoked_tokens`—raw JWTs and raw `jti` values are never persisted or logged.
- **Per-Session Isolation:** Revoking one token's `jti` does not invalidate other active sessions for the same user.
- **Fail-Closed Validation:** If `revoked_tokens` cannot be queried (`SQLAlchemyError`), `is_token_revoked` raises `HTTP 503` rather than bypassing revocation checks.
- **Cookie Security:** Note that `.env.local` sets `COOKIE_SECURE=false` for local HTTP development; in production TLS deployments, `COOKIE_SECURE=true` (or omitting `COOKIE_SECURE` behind `X-Forwarded-Proto: https`) ensures `Secure` is set on both `setAuthCookie` and `clearAuthCookie`.

---

## 3. Validation Results

- **Alembic Upgrade (`python -m alembic upgrade head`):** Applied `0003_rate_limits -> 0004_revoked_tokens` on `backend/data/off_by_one.db`.
- **Backend Test Suite (`python -m pytest -v -p no:cacheprovider`):** **`62 passed, 1 warning in 108.37s (0:01:48)`** (all 56 existing + 6 new JWT revocation tests).
- **Frontend TypeScript & Build (`npx.cmd tsc --noEmit` + `npm.cmd run build`):** Exited with code `0` (`Next.js 16.1.6` Turbopack).
- **Live BFF + FastAPI Logout Test:**
  - `POST /api/auth/login` (`200`), pre-logout FastAPI `GET /auth/me` with extracted `dr_token` (`200`)
  - `POST /api/auth/logout` (`200`, `Max-Age=0; HttpOnly` cookie cleared)
  - Post-logout `GET /api/auth/me` (`401`) and direct FastAPI `GET /auth/me` with the extracted JWT (`401`) confirmed server-side revocation.

---

## 4. Remaining Limitations

- Live PostgreSQL runtime execution of `revoked_tokens` and `COOKIE_SECURE=true` behind a TLS reverse proxy remain unverified locally.
