# Current UI Screenshot Audit — Off-by-One 2.0 (Phase 15.0)

> **Observation-Only Audit:** No application source files, CSS, Tailwind classes, components, layouts, or model files were modified. No mock data, fake cookies, or security bypasses were used.

---

## 1. Environment & Startup Details

- **Frontend Server:** Started Next.js `16.1.6` production build via `npm.cmd run start -- -H 127.0.0.1 -p 3000` (ready in `~1.0 s`).
- **Viewport Dimensions:** `1440 × 1000` desktop viewport.
- **Backend / Database Prerequisites:**
  - `backend/.env` and `.env.local` are not present in the workspace.
  - Local PostgreSQL (`127.0.0.1:5432`) is unreachable (`TcpTestSucceeded: False`), so the FastAPI backend + database session layer was not available for authenticated login.
  - Background `GET /api/auth/me` calls from the frontend returned `502 Bad Gateway` (`{"detail":"Backend service is unavailable"}`), and `GET /_vercel/insights/script.js` returned `404` (`net::ERR_ABORTED`).

---

## 2. Screenshot Capture Inventory

### Captured
| # | Page | Route | File Location | Notes |
|---|---|---|---|---|
| 1 | Landing Page | `/home` | `docs/ui-audit/01-landing.png` | Captured at `1440 × 1000` (`fullPage: true`; note that `/home` scrolls inside an inner scroll container, so `01-landing.png` captures the top `1440 × 1000` frame showing header, hero, and top of the feature cards). |
| 2 | Login Page | `/login` | `docs/ui-audit/02-login.png` | Captured full-page at `1440 × 1000`; fits completely within viewport with no credentials entered. |

### Unavailable (Not Fabricated)
| # | Page | Route | Expected File | Reason Unavailable |
|---|---|---|---|---|
| 3 | Dashboard | `/dashboard` | `03-dashboard.png` | Protected by `proxy.ts`; without PostgreSQL/FastAPI running, no legitimate `dr_token` session can be created. Navigating to `/dashboard` redirected to `/login`. |
| 4 | Screening | `/screening` | `04-screening.png` | Protected authenticated route; requires valid `dr_token` session from FastAPI + PostgreSQL. |
| 5 | Case Details | `/cases/[id]` | `05-case-details.png` | Protected authenticated route and requires existing PostgreSQL case records. |
| 6 | Reports | `/reports` | `06-reports.png` | Protected authenticated route; requires valid session and PostgreSQL records. |
| 7 | Resolved Cases | `/resolved` | `07-resolved-cases.png` | Protected authenticated route; requires valid session and PostgreSQL records. |

---

## 3. Initial Visual Observations (No Changes Implemented)

### 3.1 Landing Page (`/home` — `01-landing.png`)
- **Layout & Spacing:** Clean single-column layout on an off-white surface with generous vertical spacing. Because `/home` uses an inner scroll container, a `1440 × 1000` `fullPage` capture shows the sticky header, hero section, and the top edge of the four `Research Workflow Capabilities` cards (`~2108px` total scrollable content height).
- **Navigation:** Sticky translucent header with the `Off-by-One 2.0` gradient eye badge on the left and a solid dark navy `Sign In →` button on the right.
- **Typography & Colors:** High-contrast dark headings (`Diabetic Retinopathy` + navy-to-teal gradient `Screening & Explainable AI`), muted slate-gray body text, soft mint-teal `Research & Decision-Support Platform` pill badge, primary navy `Get Started →`, and bordered white `Learn More` CTA.

### 3.2 Login Page (`/login` — `02-login.png`)
- **Layout & Spacing:** Centered vertical stack fitting comfortably within `1440 × 1000` on a subtle off-white-to-mint gradient background, with a top-left `← Back` link to `/home`.
- **Card & Form Controls:** Elevated white card with `Welcome Back` header, `Email Address` (`doctor@example.com` placeholder) and `Password` (masked + eye visibility toggle) inputs, full-width dark navy `Sign In` button, and a soft teal `Authorized Access Only` info box.
- **Minor Copy Observation:** The `/login` card subtitle still reads `"Sign in to your doctor account to continue"`, even though the `Authorized Access Only` box below it correctly notes clinician, researcher, or administrator credentials.

### 3.3 Route Protection Observation
- Navigating directly to `/dashboard` without a `dr_token` cookie redirected to `http://127.0.0.1:3000/login` (without preserving `?next=%2Fdashboard` in the final URL observed after client-side auth check).
