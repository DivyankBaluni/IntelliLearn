# IntelliLearn — Master Product Execution Tracker

**Objective:** Evolve IntelliLearn from its local, single-user MVP into a polished, multi-user AI-powered learning platform with reliable topic intelligence, genuinely useful recommendations, and a unified cross-subject study timetable.

**Branch:** `intellilearn_functional_debugging_ui`
**Last Updated:** 2026-12-08
**Final Status:** **APPROVED FOR HUMAN ACCEPTANCE TESTING**

---

## Stage Progress Overview

| Stage | Name | Status | Acceptance Gate |
|---|---|---|---|
| Stage 0 | Product Discovery and Baseline | DONE | PASS |
| Stage 1 | Multi-User Authentication and Database | DONE | PASS |
| Stage 2 | Intelligent Material Processing and Topic Classification | DONE | PASS |
| Stage 3 | Adaptive Recommendation Engine | DONE | PASS |
| Stage 4 | Global Study Planner and Availability System | DONE | PASS |
| Stage 5 | Integration of the Learning Loop | DONE | PASS |
| Stage 6 | UI/UX Refinement | DONE | PASS |
| Stage 7 | Security, Reliability, and Performance | DONE | PASS |
| Stage 8 | End-to-End Product Verification | DONE | PASS |
| Stage 9 | Final Quality Gate and Release Preparation | DONE | PASS |

---

## Final Quality Gate Summary (2026-12-08)

- **Alembic Migrations:** `0001_initial` → `0002_multi_user_auth` → `0003_topic_intelligence` → `0004_global_planner_availability` verified via `downgrade base` → `upgrade head` → `alembic check` (`No new upgrade operations detected.`).
- **Backend Lint & Format:** `ruff check .` (`All checks passed!`) and `ruff format --check .` (`156 files already formatted`).
- **Backend Type Check:** `mypy app` (`Success: no issues found in 98 source files`).
- **Backend Test Suite:** `pytest -q --tb=short` (`122 passed, 1 skipped` — 1 skipped is opt-in `@pytest.mark.live` Groq smoke test).
- **Frontend Syntax & Unit Tests:** `node --check` on all `.js` files (exit 0) and `node --test` (`11 passed, 0 failed`).
- **Playwright E2E & Accessibility (`axe-core`):** All 7 specs executed against `intellilearn_test` across desktop (`1440×900`, `1366×768`), tablet (`768×1024`), and mobile (`390×844`) in Paper Light & Graphite Dark themes.

## Local vs. Production Deployment Boundary

- **Local Verification:** Complete and verified (`AUTH_MODE=single_user` and `AUTH_MODE=jwt` tested end-to-end).
- **Production Deployment Readiness:** Requires configuring `.env` with `ENVIRONMENT=production`, `AUTH_MODE=jwt`, a 32+ character `JWT_SECRET_KEY`, `COOKIE_SECURE=true` behind HTTPS, SMTP credentials (`SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`), and `LLM_PROVIDER=groq` with a valid `LLM_API_KEY`.

---

## Controlled Product Refinement & Security Remediation (2026-12-16)

| Stage | Name | Status | Acceptance Gate |
|---|---|---|---|
| Stage 0 | Repository & Baseline Verification | DONE | PASS (recorded 6 baseline test failures from stale DB state & hardcoded date) |
| Stage 1 | Critical: Multi-User Data Isolation | DONE | PASS (`124 passed, 1 skipped` pytest; `11/11` frontend unit; `08_two_account_isolation` Playwright E2E passed) |
| Stage 2 | Remove Generic "General" Topic Problem | DONE | PASS (`7 passed` topic unit/integration; `151` ruff clean; `11/11` frontend unit) |
| Stage 3 | Adaptive Recommendations | DONE | PASS (`4 passed` pytest rec/planner/loop integration; `151` ruff clean; `mypy` clean; `11/11` frontend unit) |
| Stage 4 | Unified Study Planner & Calendar | DONE | PASS (`6 passed` pytest incl. global planner/loop/two-account/contract; `151` ruff; `mypy` clean; `17/17` frontend unit; Playwright `04` & `07` passed) |
| Stage 5 | Dashboard & UX Refinement | DONE | PASS (`17/17` frontend unit; `01`, `04`, `05`, `06`, `07` Playwright + `axe-core` passed across both themes) |
| Stage 6 | Final Security & Product Acceptance | DONE | **PASS — APPROVED FOR HUMAN ACCEPTANCE TESTING** (`126 passed, 1 skipped` pytest; `151` ruff; `98` mypy clean; `17/17` frontend unit; Playwright `01`–`07` + JWT `08` passed; multi-viewport Paper Light & Graphite Dark visually verified) |

### Stage 1 Summary (PASS)
- **Root Cause:** `Settings.auth_mode` and `.env.example` defaulted to `single_user`, while `/api/v1/auth/*` endpoints remained active in `single_user` mode and `get_current_user()` ignored `Authorization: Bearer` headers—causing accounts to share `student@intellilearn.local` data (`intellilearn_test` confirmed `"Operating Systems (Alice)"` and `"Computer Networks (Bob)"` both owned by `student@intellilearn.local`). Additional cross-account ID leaks existed in `set_prerequisites` (`422` existence leak), `update_material` (`422` leak), `add_manual_task` (unvalidated `material_id`), `list_global_sessions` / `_run_global_scheduler`, and frontend PDF download links (missing Bearer auth) + incomplete logout/login state clearing.
- **Verified Fixes:** Defaulted `auth_mode` to `jwt`; rejected `/auth/*` (`409`) and Bearer tokens (`401`) in `single_user` mode; enforced `Course.owner_id == user.id` in `get_owned_course` and `list_courses`; returned `404` on all cross-account nested IDs; added `clearSessionState()` + `hasSessionHint()` + authenticated Blob PDF downloads.
- **Verification:** `ruff check/format` (151 files), `mypy app` (98 files), `pytest` (`124 passed, 1 skipped` including `alice.sec@intellilearn.test` & `bob.sec@intellilearn.test`), `node --test` (`11/11`), `08_two_account_isolation.spec.mjs` (`1 passed`, 0 console/network errors).

### Targeted UX & Authentication Fixes — Issues 1–5 (PASS)
| Issue | Scope | Status | Evidence |
| --- | --- | --- | --- |
| Issue 1 (P1) | Compact Weekly Timetable session cards & responsive Mon–Sun scroll strip | DONE | PASS (`planner_calendar.test.mjs` `6/6`; Playwright `04`, `05`, `06`, `07` passed) |
| Issue 2 (P2) | Simplified Analytics with 5 weakest topics, trend badge, and collapsible full list | DONE | PASS (`analytics_summary.test.mjs` `2/2`; Playwright `04` & `06` passed) |
| Issue 3 (P0) | Clear non-prod `local_outbox` verification flow (`GET /api/v1/auth/dev-outbox` disabled with `404` in production) & strict SMTP `503` handling | DONE | PASS (`test_auth_dev_outbox_vs_production_smtp_and_expired_token`; `ruff` `151`; `mypy` `98`; `pytest` `127 passed, 1 skipped`) |
| Issue 4 (P1) | Dedicated Sign out button in account popover + BFCache back-navigation clearance | DONE | PASS (Playwright `08_two_account_isolation` test 1 + `01` + `06` passed) |
| Issue 5 (P1) | Auth-first `index.html` boot shell, root/protected route gating, deep-link restore, `401` refresh redirect | DONE | PASS (`test_frontend_shell.py` `1/1`; Playwright `08_two_account_isolation` test 2 `passed`) |

- **Final Regression Gate Summary:** `alembic check` clean; `ruff check/format` (`151 files`); `mypy app` (`98 files`); `pytest -q --tb=short` (`127 passed, 1 skipped` against `intellilearn_test`); `node --check` all JS files OK; `node --test` (`19 passed`); Playwright standard (`7 passed`); Playwright JWT (`2 passed`).
- **Environment Limitation (Non-defect):** In `ENVIRONMENT=test` / local dev, SMTP is not configured (`smtp_host` unset), so verification messages go to `data/tmp/dev_outbox.txt` and `/api/v1/auth/dev-outbox` rather than real external email delivery. Real email delivery activates in production once `SMTP_HOST`, credentials, and sender settings are configured; no credentials were fabricated.

### Final UX Consistency, Authentication Routing & Release Readiness Pass (PASS)
| Item | Scope | Status | Evidence |
| --- | --- | --- | --- |
| 1. Weekly Timetable | Compact Month-like session items (`calendar-week-item`) + expandable inline day `.calendar-week-detail` + `"Open day"` button + `•••` menu (`Edit`, `Skip`, `Open Material`, `Open Quiz`, `Delete`) | DONE | PASS (`planner_calendar.test.mjs` `6/6`; Playwright `04`, `05`, `06`, `07` passed) |
| 2. Analytics Consistency | Verified single canonical `renderAnalyticsPage` (`analytics.js`); fixed stale browser asset reuse (`Cache-Control: no-cache` in `main.py`) & split-origin `:5500 -> :8000` mismatch | DONE | PASS (`analytics_summary.test.mjs` `3/3`; Playwright `04`, `08` + live header checks) |
| 3. Single Sign-out in Profile Menu | Removed duplicate persistent `.sidebar__signout-btn` & modal Sign out; kept single `.account-menu__signout-btn` inside `#prefs-popover` | DONE | PASS (Playwright `08_two_account_isolation` test 1 verified `toHaveCount(0)` + both menu triggers & Browser Back protection) |
| 4. Selector Underline Removal | Replaced `.subnav` bottom border with `.calendar-view-tabs` inside `.calendar-toolbar` on both Study Plan and Global Timetable | DONE | PASS (Playwright `04` verified computed `borderBottomWidth === "0px"` on both views) |
| 5. Auth-First Entry Points | Guarded `DOMContentLoaded`/`hashchange`/`popstate`, validated `lastSignedInUserId` on `postLoginRedirect`, removed `:5500 -> :8000` `single_user` fallback, blocked `:5500` & `file://` with explicit card (`getUnsupportedOriginReason`) | DONE | PASS (`test_frontend_shell.py` + `analytics_summary.test.mjs` + Playwright `08` test 2) |

- **Supported Local Entry Point:** `http://127.0.0.1:8010/` (`http://127.0.0.1:8010/#/login`) served by FastAPI (`SERVE_FRONTEND=true`, `AUTH_MODE=jwt`, `ENVIRONMENT=test`, `database=intellilearn_test`). Static Live Server (`:5500`) and `file://` are explicitly unsupported and blocked fail-closed.
- **Complete Verification Suite (after final edit):** `alembic check` clean; `ruff check` & `ruff format --check` (`151 files`); `mypy app` (`98 files`); `pytest -q --tb=short` (`127 passed, 1 skipped`); `node --check` all JS files clean; `node --test` (`20 passed`); Playwright standard `01`–`07` (`7 passed`); Playwright JWT `08` (`2 passed`).
- **Unresolved Environment Limitations (Non-defect):** `ENVIRONMENT=test` has no `SMTP_HOST` credentials configured, so outgoing verification emails use `data/tmp/dev_outbox.txt` and `GET /api/v1/auth/dev-outbox` (strictly `404` in production). Pre-existing port `8000` (`single_user`) process left untouched outside this session's server.
