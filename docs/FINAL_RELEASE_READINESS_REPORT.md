# IntelliLearn — Final Entry-Point & Release Readiness Audit Report

**Date:** 2026-12-16  
**Worktree / Branch:** `intellilearn_functional_debugging_ui` (`C:\Users\hp\.gemini\antigravity\worktrees\IntelliLearn\intellilearn_functional_debugging_ui`, base `922aa5a`)  
**Target Database:** `intellilearn_test` (PostgreSQL 19.0, schema `0004_global_planner_availability`)  
**Supported Local UAT Entry Point:** `http://127.0.0.1:8010/#/login` (`AUTH_MODE=jwt`, `ENVIRONMENT=test`, `SERVE_FRONTEND=true`)

---

## 1. Verified and Passed Items

### 1.1 Frontend Entry-Point Behavior
Verified via direct code inspection (`frontend/index.html`, `backend/app/main.py`, `frontend/js/{config,router,state,api}.js`, `frontend/js/pages/auth.js`), automated Playwright tests, and live headless Chromium checks against `127.0.0.1:8010` and `127.0.0.1:5500`:
- **`http://127.0.0.1:8010/` static serving & headers:** FastAPI `StaticFiles` mounts `frontend/` at `/` with `Content-Security-Policy` (`script-src 'self'`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-cache` (`tests/api/test_frontend_shell.py`, live header check `analytics_cache=no-cache`).
- **Unauthenticated root routing:** Visiting `http://127.0.0.1:8010/` or `/index.html` without an active session redirects cleanly to `#/login` with `#app-sidebar` and `#app-topbar` hidden (`8010_root=login_ok`, `8010_unauth_root=ok`, Playwright `08_two_account_isolation` test 2).
- **Authenticated routing & reload persistence:** Signing in renders the workspace dashboard (`My subjects`); visiting `/` while authenticated lands on the dashboard; reloading a protected route (`#/timetable`) retains the active session via `HttpOnly` refresh cookie rotation; protected deep links visited while logged out redirect to `#/login` and restore after login (`postLoginRedirect` gated by `lastSignedInUserId` and post-logout `popstate` guard).
- **Logout transition:** Signing out via the account menu revokes the refresh session (`POST /api/v1/auth/logout`), clears in-memory state/DOM, returns to `#/login`, and resists exposure on browser Back (`pageshow` BFCache handler + `08_two_account_isolation` test 1).
- **Port `5500` & `file://` fail-closed handling:** Static Live Server preview (`http://127.0.0.1:5500/frontend/index.html`) and `file://` remain explicitly unsupported via `getUnsupportedOriginReason()` (`frontend/js/config.js`), never fall back to legacy single-user port `8000`, and render `"Unsupported Preview Origin"` with **1** `.auth-error` explanation banner and **1** working button (`Open IntelliLearn (http://127.0.0.1:8010/#/login)`) verified end-to-end in Chromium (`5500_to_8010_button=ok`).
- **API unavailable guard:** Added 8-second `AbortSignal.timeout` on `/api/v1/auth/mode` (`frontend/js/api.js`); when `/api/v1/auth/mode` aborts or fails, `loadInitialSession()` fails closed to `#/login` with an error banner and zero infinite `"Checking session…"` state (Playwright `08` step 6).

### 1.2 Full Release Readiness Audit Checks (All Run After Final Code Edit)
- **Alembic Migrations:** `alembic check` -> `No new upgrade operations detected.`; `alembic current` -> `0004_global_planner_availability (head)`.
- **Static Analysis & Typing:**
  - `ruff check app tests` -> `All checks passed!`
  - `ruff format --check app tests` -> `151 files already formatted`
  - `mypy app` -> `Success: no issues found in 98 source files`
- **Backend Automated Test Suite:** `pytest -v --tb=short -rs` -> **`127 passed, 1 skipped in 72.26s`**, covering:
  - Multi-account data isolation (`tests/security/test_sec1_isolation.py`, `tests/integration/test_two_account_e2e.py`)
  - Authentication, registration, dev-outbox vs production SMTP `404`/`503`, verification, refresh rotation, logout, password reset (`tests/api/test_auth.py`)
  - Upload validation & PDF security (`tests/security/test_sec2_upload.py`, `tests/security/test_sec3_pdf.py`)
  - Security headers, CORS, secret exposure hygiene, SQL injection & rate limiting (`tests/security/test_sec5_security.py`, `tests/security/test_sec6_secrets.py`, `tests/security/test_sec7_injection_and_ratelimit.py`)
  - PostgreSQL constraint integrity & cascade behavior (`tests/integration/test_db_constraints.py`)
  - Topic intelligence, adaptive recommendations, unified `GlobalStudySession` planner, and analytics (`tests/integration/*`, `tests/unit/*`, `tests/api/*`)
- **Frontend Static & Unit Gates:**
  - `node --check` across all files under `frontend/js/` -> exit code `0` (`node_syntax_ok`)
  - Zero `.innerHTML` usage across all `frontend/js/**/*.js` (`test_frontend_shell.py`)
  - `node --test`: **`20 passed, 0 failed`** (`composer_keyboard`, `sanitize`, `planner_calendar`, `analytics_summary` including `getUnsupportedOriginReason`)
- **Browser E2E, Responsive & Accessibility Gates:**
  - Standard Playwright suite (`01`–`07`): **`7 passed (1.1m)`**, covering shell/drawer, Study Partner/materials, quizzes/explanations, unified Study Plan/Global Timetable compact Week view + inline day detail panel + selector underline removal + canonical Analytics (`04`), responsive viewports `1440×900`, `1366×768`, `1280×800`, `768×1024`, `390×844` in Paper Light and Graphite Dark (`05`, `07`), and automated `axe-core` WCAG accessibility + focus traps (`06`).
  - JWT Two-Account Playwright suite (`08_two_account_isolation.spec.mjs`): **`2 passed (18.7s)`**, covering Alice/Bob UI & analytics isolation, single account-menu Sign out, Browser Back clearing, root `/` & `/index.html` auth-first routing, deep-link restore, public auth routes, invalid refresh handling, and API-unavailable fail-closed behavior.
- **Secrets & Dependency Hygiene:**
  - `.\.venv\Scripts\python.exe -m pip check` -> `No broken requirements found.`
  - `frontend/npm list --depth=0` -> `@axe-core/playwright@4.14.1`, `@playwright/test@1.65.2` clean.
  - `git ls-files .env data backend/data` -> empty (no environment secrets or user data tracked in Git).
  - Regex scan across `backend/app` and `frontend/js` (`gsk_|BEGIN PRIVATE KEY|AIza...`) -> `0` matches.

---

## 2. Failed Items & Reproduction Steps
- **Remaining automated failures:** **None** (`0` failing tests across backend, Node unit tests, Playwright E2E, and live Chromium entry-point checks after the final edit).
- **Defects identified and fixed during this audit:**
  1. **Duplicate banner on unsupported port `5500` page:** Previously `router.js` populated `state.backendError` AND `renderUnsupportedOriginPage()` appended a second `.auth-error` box. Fixed in `frontend/js/pages/auth.js` so strictly one `.auth-error` explanation renders.
  2. **Missing request timeout on bootstrap `/auth/mode` fetch:** Previously `api.getAuthMode()` had no `AbortSignal.timeout`. Fixed in `frontend/js/api.js` (8-second timeout when `AbortSignal.timeout` is supported) to prevent indefinite `"Checking session…"` on hung sockets.

---

## 3. Unverified Items Requiring Human Testing
1. **Opt-in live Groq API smoke test (`1` skipped test):** `tests/unit/test_groq_provider.py:301` was `SKIPPED [1]` (`Opt-in live LLM smoke test (set RUN_LIVE_LLM_TESTS=1)`). While `health` reports `llm_configured: true`, end-to-end live Groq latency and response quality on arbitrary user PDFs should be spot-checked manually.
2. **Real SMTP external email delivery:** Running in `ENVIRONMENT=test` without `SMTP_HOST` credentials routes verification messages to `data/tmp/dev_outbox.txt` and `GET /api/v1/auth/dev-outbox`. Actual external SMTP delivery (e.g., to Gmail) has not been exercised in this local test environment.
3. **Screen-reader audio navigation & visual human review:** `axe-core` verified DOM accessibility semantics and zero contrast/ARIA violations, but live NVDA/VoiceOver audio walkthrough and subjective human visual sign-off across real study workflows require manual acceptance.
4. **PostgreSQL host/environment isolation note:** Worktree `.env` specifies `ENVIRONMENT=development` and `AUTH_MODE=single_user` by default; local JWT acceptance requires launching Uvicorn with `ENVIRONMENT=test`, `AUTH_MODE=jwt`, `SERVE_FRONTEND=true`, and `TEST_DATABASE_URL` (`intellilearn_test`) without overriding credentials with placeholders.

---

## 4. Security Risks
- **Non-production default in `.env`:** Worktree `.env` carries `AUTH_MODE=single_user` and `ENVIRONMENT=development` by default (runtime safety guard `Settings.validate_runtime()` explicitly refuses startup if `single_user`, `llm_provider=fake`, placeholder `JWT_SECRET_KEY`, `COOKIE_SECURE=false`, or wildcard CORS is used with `ENVIRONMENT=production`).
- **Pre-existing local port `8000` process:** A pre-existing `single_user` server on `127.0.0.1:8000` may exist on this host outside port `8010`; static preview port `5500` is now blocked fail-closed from connecting to `:8000`, so users should strictly use the JWT origin (`127.0.0.1:8010`).
- **In-memory per-process rate limiting & single-host architecture:** `slowapi` limits are in-memory (`app.core.security.limiter`) and `TrustedHostMiddleware` enforces loopback hosts by default; multi-worker deployments or horizontal scaling would trigger per-worker rate-limit divergence.
- **Shared third-party LLM quota/cost:** Multiple registered users share a single configured Groq API key when asking Study Partner questions or generating quizzes.
- **Dev outbox endpoint exposure surface:** `GET /api/v1/auth/dev-outbox` exposes recent verification links in non-production environments when `SMTP_HOST` is unset; it strictly raises `404` whenever `environment == "production"`, `smtp_host` is set, or `auth_mode != "jwt"`.

---

## 5. Remaining Implementation Work
- **Deferred MVP contract items (unchanged by design):** `POST /api/v1/questions/{id}/report` remains deferred; multi-user collaboration features remain out of scope per specification.
- **Operational hardening (pre-production):** Configure external Redis or gateway rate limiting if moving beyond single-worker Uvicorn, configure transactional SMTP provider credentials, and configure automated PostgreSQL backups/rotation.

---

## 6. Production Deployment Requirements
Before any external/public deployment, all of the following are mandatory (`Settings.validate_runtime()` enforces several at startup):
1. `ENVIRONMENT=production`, `AUTH_MODE=jwt`, `EMAIL_VERIFICATION_REQUIRED=true`.
2. TLS termination via reverse proxy (Nginx/Caddy/ALB) with `COOKIE_SECURE=true` and `FRONTEND_BASE_URL` set to the HTTPS public domain.
3. Strong non-placeholder `JWT_SECRET_KEY` (`>= 32` characters), rotating secrets stored outside Git.
4. Non-placeholder `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, and `SMTP_FROM_EMAIL` (automatically disabling `/api/v1/auth/dev-outbox` with `404`).
5. Explicit production `CORS_ORIGINS` (no `*`) and reverse-proxy host validation (`TrustedHostMiddleware` updates for external hostnames).
6. Dedicated production PostgreSQL 15+ database migrated cleanly via `alembic upgrade head` (separate from `intellilearn_test`).
7. Valid `LLM_PROVIDER` and `LLM_API_KEY` with per-account usage quotas/monitoring.

---

## 7. Final Release Verdicts
- **Ready for Merge (after human review of diff):** **YES** — all static checks, migrations (`0004`), security tests, `127` backend tests (`1` opt-in live test skipped), `20` Node unit tests, `7` standard Playwright specs, and `2` JWT Playwright tests passed after the final edit; main checkout and original DB untouched.
- **Ready for Local / Partner Acceptance Testing:** **YES** — supported local JWT server verified at `http://127.0.0.1:8010/#/login` against `intellilearn_test`.
- **Ready for Public Deployment:** **NO — NOT READY** — lacks production TLS/reverse proxy (`COOKIE_SECURE=true`), configured SMTP server, distributed rate limiting, and per-user LLM cost controls.
