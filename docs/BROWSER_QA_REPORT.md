# IntelliLearn — Browser QA Report

**Date:** 2026-12-16
**Scope:** End-to-end live browser QA, UX inspection, security checks, and post-fix verification on the `main` checkout.

---

## 1. Environment Summary

| Attribute | Verified State |
| :--- | :--- |
| **Checkout Path** | `C:\Users\hp\OneDrive\Desktop\Divyank\Projects\IntelliLearn` |
| **Git Branch / Head** | `main` (`d5af913920d794fe45aec7d5feee6f142d1ce467`, MVP tag `v0.1.0-mvp` intact at `cf45fac`) |
| **Server URL & Port** | `http://127.0.0.1:8010/` (`SERVE_FRONTEND=true`, local FastAPI + Uvicorn) |
| **Database** | `intellilearn_test` (`PostgreSQL 19` service `postgresql-x64-19` on `localhost:5432`; Alembic `0004_global_planner_availability (head)`) |
| **Original Database** | `intellilearn` untouched |
| **Auth Mode** | `jwt` (with ephemeral server runtime `JWT_SECRET_KEY` during QA; no secrets printed) |
| **Email Delivery Mode** | `local_outbox` (`SMTP` not configured in local test mode; captures to `/api/v1/auth/dev-outbox` and `data/tmp/dev_outbox.txt`) |
| **LLM Provider** | Real `groq` API (`openai/gpt-oss-120b` observed during live browser ingestion/Q&A/quiz runs); `fake` deterministic provider used in backend pytest & standard Playwright (`01`–`07`) |
| **Browser Automation Method** | `/browser` subagent failed to start due to host TLS error (`x509: certificate signed by unknown authority` on `daily-cloudcode-pa.googleapis.com`). Executed interactive & E2E verification in real headless Chromium via `frontend/node_modules/playwright`. |

---

## 2. Browser Evidence & Executed Flows

### 2.1 Authentication & Entry Points (`phase1_browser_qa.js`, `phase3_full_qa.js`, `phase4_security_edge_qa.js`)
- `http://127.0.0.1:8010/` unauthenticated -> fails closed and routes to `#/login` (`Sign in to IntelliLearn`), sidebar hidden.
- `http://127.0.0.1:5500/frontend/index.html` (Static Live Server) -> blocked with `Unsupported Preview Origin` card + working `"Open IntelliLearn App"` CTA to `http://127.0.0.1:8010/#/login`.
- Account Registration (`#/register`):
  - Weak password -> HTTP `422` + inline form error.
  - Valid synthetic signup (`qa.alpha.<ts>@intellilearn.test`) -> HTTP `201`, Local Outbox helper displays captured token & `"Verify account now"` link (`#/verify-email?token=...`).
  - Duplicate email -> HTTP `409`.
  - Unverified login -> HTTP `403`.
  - Email verification (`#/verify-email`) -> HTTP `200`; token reuse rejected (`422`).
- Password Reset (`#/forgot-password` -> `#/reset-password`):
  - Verified post-fix (`PHASE1_FORGOT_OUTBOX_LINK_PRESENT=true`): clicking `"Send reset link"` displays the Local Development Outbox with `"Reset password now"` CTA linking cleanly to `#/reset-password?token=...`, which prefills `#auth-reset-token` and completes password update (`PHASE1_RESET_PW=PASS`).
- Login, Refresh, Sign Out, Back Navigation:
  - Invalid password -> HTTP `401`.
  - Valid login -> `#/courses`, account identity displayed in `.sidebar__prefs-btn` (single Sign out strictly inside account menu popover).
  - Page reload persists session silently (`POST /api/v1/auth/refresh` -> `200`).
  - Sign out revokes refresh session (`204`), clears memory & redirects to `#/login`; browser Back does not reveal protected DOM.

### 2.2 Student Journey Workflows (`phase3_full_qa.js`, real Groq LLM + `intellilearn_test`)
- **Dashboard:** Empty state renders cleanly (`No subjects yet.`); active dashboard displays `"What should I do today?"`, weekly/daily progress, overdue indicator, upcoming sessions, and XSS-safe escaped course titles.
- **Subjects & Topics:** Subject creation (`Operating Systems QA`, `OS301`), manual topic addition (`Concurrency Basics`) work end-to-end.
- **Materials & Topic Intelligence:**
  - Non-PDF (`qa_not_a_pdf.txt`) rejected HTTP `415`.
  - Empty/unreadable PDF (`qa_empty.pdf`) transitions honestly to `failed` (`No readable text found (scanned PDF?).`).
  - Valid multi-topic PDF (`qa_os_notes.pdf`) processed via Groq to `ready` (`2 pages`, `1 chunks`), automatically classified into **`CPU Scheduling`** and **`Memory Management and Paging`** (no silent `General` fallback).
  - Duplicate file upload rejected HTTP `409`.
- **Study Partner:**
  - Grounded query (*"Explain FCFS and the convoy effect from my notes."*) -> HTTP `201`, renders cited `[S1]` answer (`Grounded` badge, page `pp. 1–2`).
  - Out-of-scope query (*"What is the capital city of Mars?"*) -> HTTP `201`, refuses honestly with `Not covered / Ungrounded` (`I couldn't find this in the selected materials...`).
- **Quizzes:** Generation (`202`) -> `GET /quizzes/{id}` hides `correct_index` (`PHASE3_QUIZ_NO_ANSWER_KEY_BEFORE_SUBMIT=true`) -> submission shows score breakdown, explanations, `[S1]` source excerpts, `"Explain in Study Partner"` handoff, and Beta mastery update.
- **Recommendations:** Renders `"What to Study Next"` (`#1 · CPU Scheduling`, `Exam preparation`, `High priority`, uploaded-material evidence + confidence, actionable buttons).
- **Study Planner & Global Timetable:**
  - Configured Mon–Sat availability -> banner explicitly confirms `Monday–Saturday study week active`.
  - Generated 4 non-overlapping sessions across the week; expanded inline `.calendar-week-detail` panel; marked 1 session completed; ran `"Adjust from today"` (`Confirm & apply changes`) and verified completed session remained intact.
  - Verified Week (Mon–Sun), Day, and Month views across Subject Study Plan and Global Timetable.
- **Analytics:** Post-fix verification confirms unused default `General` topic is excluded (`BUG_ANALYTICS_GENERAL_COUNT=0`), `Average Mastery` reflects real topic denominator (`1/3 topic(s) assessed`), and unassessed topics display empty `0%` bars (`["0%","0%"]`).

### 2.3 Viewports, Themes, Console & Network Logs
- Tested desktop (`1440×900`), laptop (`1366×768`), tablet (`768×1024`), and mobile (`390×844`) across Paper Light and Graphite Dark themes: **0 horizontal overflow (`scrollWidth <= innerWidth`)**.
- Observed `SERVER_5XX = []`, `FAILED_REQS = []` across the full student workflow and post-fix retests.
- Expected negative-test `415` console entry from uploading `qa_not_a_pdf.txt` occurred only during intentional invalid-file upload verification; zero unexpected runtime errors.
- Screenshots saved locally (gitignored) under `data/tmp/qa_screenshots/`:
  - `phase3_materials.png`
  - `phase3_study_partner.png`
  - `phase3_quiz_results.png`
  - `phase3_recommendations.png`
  - `phase3_timetable_week_light.png`
  - `phase3_analytics_fixed.png`
  - `phase3_mobile_dark.png`
  - `phase3_active_dashboard.png`
