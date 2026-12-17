# Phase 17.2.1 — Screening Submission Verification

> **Final Server State:** Both FastAPI (`uvicorn`) and Next.js (`next start`) were **stopped** cleanly after verification. No source files, endpoints, models, preprocessing, or thresholds were modified.

---

## 1. Frontend Submission Flow Inspection (`app/(authenticated)/screening/page.tsx`)

Inspected `handleSubmit` (`lines 144–192`):
1. **Duplicate-Submission Guard:** Immediately checks `if (submitting || isReadOnlyRole) return;` and sets `setSubmitting(true)` before any `await`, disabling `Run Screening`, `Replace`, `Remove`, `Cancel`, and all form inputs.
2. **Exact Execution Sequence:**
   - Validates `patient_name`, integer `age` (`0..120`), and `file`.
   - `await apiClient.uploadScreening(payload)` (`POST /api/screening/upload`) → receives `createdCase.id`.
   - `await apiClient.runPrediction(createdCase.id)` (`POST /api/predict`).
   - `router.push(\`/cases/\${createdCase.id}\`)` (keeping `submitting=true` until route unmount so duplicate clicks during transition are blocked).
3. **Error Handling:** If `uploadScreening` fails, `catch` clears `statusMessage`, sets `error`, and resets `setSubmitting(false)`. If `runPrediction` fails after upload succeeds, it navigates to `/cases/<id>` so the persisted case is preserved without duplicating uploads.

---

## 2. Next.js BFF Forwarding Inspection (`app/api/screening/upload/route.ts` & `lib/server-proxy.ts`)

- `POST /api/screening/upload` parses `await request.formData()` and calls `proxyToFastApi('/screening/upload', { method: 'POST', body: formData })`.
- `proxyToFastApi` reads `dr_token` from `httpOnly` cookies, attaches `Authorization: Bearer <token>`, omits an explicit `Content-Type` header so `fetch` generates the `multipart/form-data; boundary=...` header from `FormData`, and forwards to `http://127.0.0.1:8000/screening/upload`.

---

## 3. Root Cause of `ERR_ALPN_NEGOTIATION_FAILED`

- **Observed Contrast:**
  - On `http://127.0.0.1:3000/screening`, `webview_browser` aborted `POST /api/screening/upload` with `net::ERR_ALPN_NEGOTIATION_FAILED` (`status: 0`) before any request reached Next.js or FastAPI.
  - On `http://localhost:3000/screening`, the **exact same** `Run Screening` click with `IDRiD_005.jpg` (`384.0 KB`) **succeeded in the browser** (`201 Created`).
- **Root Cause:** `ERR_ALPN_NEGOTIATION_FAILED` is a TLS/ALPN-layer transport quirk in the `webview_browser` proxy for `127.0.0.1` multipart uploads, **not** an application, Next.js BFF, or FastAPI configuration defect.

---

## 4. Browser & HTTPX Verification Results

### 4.1 Real Browser E2E Submission (`http://localhost:3000/screening`, `1440 × 1000`)
- Signed in as `admin@offbyone.local` → navigated to `/screening`.
- Filled `Test Localhost Upload`, Age `50`, attached `IDRiD_005.jpg` (`384.0 KB`, `image/jpeg`), clicked `Run Screening`:
  - `POST http://localhost:3000/api/screening/upload` → **`201 Created`** (Case `f3362b06-65a0-4aa2-8a47-9b2a6caab6d4`, `PAT-3C2D115F`).
  - `POST http://localhost:3000/api/predict` → **`201 Created`**.
  - Redirected to `http://localhost:3000/cases/f3362b06-65a0-4aa2-8a47-9b2a6caab6d4`: displayed `Proliferative DR` (`3.665 / 4.0`, `Gradable Score: 0.48`, Latency `3967 ms`), with `/image` (`200`) and `/gradcam` (`200`) rendered cleanly.
- Verified SQLite persistence (`backend/data/off_by_one.db`): `f3362b06-65a0-4aa2-8a47-9b2a6caab6d4` (`In Progress`, `Proliferative`, `3.665`, Grad-CAM key present).

### 4.2 HTTPX BFF Verification (`http://127.0.0.1:3000`)
- Verified `POST /api/screening/upload` (`201 Created`, case `a4a88796-e04a-4c8e-bdd8-1a4807bd158f`) and `POST /api/predict` (`201 Created`, `Proliferative`, `3.665`, `has_gradcam: True`), and confirmed case `a4a88796-...` loads cleanly on `http://localhost:3000/cases/a4a88796-e04a-4c8e-bdd8-1a4807bd158f`.

### 4.3 Duplicate-Submission Guard
- Verified by code inspection (`if (submitting || isReadOnlyRole) return;` + `disabled={!file || submitting || isReadOnlyRole}` set before the first `await`) and successful single-case creation on `localhost:3000`.

---

## 5. Remaining Limitations

- In the embedded `webview_browser` tool, `http://127.0.0.1:3000` multipart uploads hit `net::ERR_ALPN_NEGOTIATION_FAILED`; using `http://localhost:3000` avoids this webview transport issue.
- No source files were modified in Phase 17.2.1.
