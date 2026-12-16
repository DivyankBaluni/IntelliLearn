# IntelliLearn — Phase 0 Regression Report

**Date:** 2026-12-07  
**Worktree:** `intellilearn_functional_debugging_ui`  
**Server Target:** `http://127.0.0.1:8001/` (`SERVE_FRONTEND=true`, isolated `.env` & `./data`)

---

## 1. Automated Test Results

| Check | Scope | Result | Notes |
|---|---|---|---|
| `node --test tests/composer_keyboard.test.mjs tests/sanitize.test.mjs` | Frontend keyboard/touch & XSS/markdown sanitization | **11 passed, 0 failed** | Executed after final edit |
| `ruff check .` | Backend lint (137 files) | **Passed (0 errors)** | Executed after final edit |
| `ruff format --check .` | Backend formatting (137 files) | **Passed (137 formatted)** | Executed after final edit |
| `mypy app` | Backend static typing (91 source files) | **Passed (0 issues)** | Executed after final edit |
| `pytest -q --tb=short` (with dev server stopped) | Full backend unit, API, integration, security, OpenAPI contract | **108 passed, 1 skipped, 0 failed** (45.70s) | `test_ingestion_failure_modes_clean_up_chunks_and_vectors` fixed & passing; `@pytest.mark.live` skipped by default |
| `npx playwright test` (`LLM_PROVIDER=fake`) | Full 15-step E2E user journey, persistence, themes, responsive viewports | **1 passed, 0 failed** (44.8s) | 0 console errors, 0 unexpected failed network requests |

---

## 2. Live Browser & E2E Verification Summary

### Live Interactive Browser Verification (with Groq `openai/gpt-oss-120b`)
- **Batch 1 (`1280×800` & `390×844`):** Confirmed `#global-status-banner` hidden (`0px` height), `#topbar-menu-btn` hidden on desktop, collapsed sidebar (`64px`) retains `productMark` + `title="IntelliLearn"`, mobile drawer opens/closes via button, backdrop, `Escape` (focus restored to `#topbar-menu-btn`), and viewport resize to desktop.
- **Batch 2 (`1280×800` & `390×844`):** Created `"Operating Systems"` (`CSC301`), uploaded `sample_os.pdf` (`ready`, 2 chunks), verified `#sp-question` `resize: none`, `44px` initial height, `180px` cap + `overflow-y: auto` at 15 lines, `Shift+Enter` newline, `Enter` submit with grounded `[S1]` answer, and `New` / `Rename` / `Delete` conversation CRUD.
- **Batch 3 (`1280×800`):** Verified `Empty Topic (no ready materials)` disabled in `#qz-topic`, generated 3-question `Deadlocks Quiz`, confirmed `GET /quizzes/{id}` omits `correct_index` before submission, submitted mixed answers (`2/3`), verified `Source evidence (1)` real excerpt, and verified `"Explain in Study Partner"` pre-filled `#sp-question` + `Explain simply` + `Deadlocks` and returned a grounded `[S1]` explanation.
- **Batch 4 (`1280×800`, `768×1024`, `390×844`):** Verified topic editing, prerequisite persistence (`1 prereq(s)`), weekday-configured Study Plan (`Today`/`This Week`/`All Tasks`, task edit/complete + reload persistence), Recommendations (`reason_codes`, `Evidence`, `Add to Study Plan`), Analytics hover/focus/click `.chart-tooltip`, Paper Light & Graphite Dark themes, and `0` horizontal overflow. Caught and fixed CSP inline-style errors (`style-src 'self'`) by moving spacing to CSS classes.

### Playwright E2E Verification (`phase0_regression.spec.mjs`)
- Verified all 10+ end-to-end journey sections + responsive matrix (`1280×800`, `768×1024`, `390×844` × `light` & `dark` themes) + reload persistence + cleanup + intentional 404 error state with **0 console errors** and **0 failed network requests**.

---

## 3. Captured Screenshots (`audit-artifacts/after/`)
Located at `C:\Users\hp\.gemini\antigravity\brain\d091a5ac-e0e7-4ada-b03a-5ac3f46543ff\audit-artifacts\after\`:
- `01-dashboard-empty.png`, `02-sidebar-collapsed.png`, `03-subject-overview.png`
- `04-study-partner.png`, `05-quiz-results.png`, `06-study-plan.png`
- `07-recommendations.png`, `08-analytics.png`, `09-dashboard-populated.png`
- `10-responsive-light-{desktop,tablet,mobile}.png`, `10-responsive-dark-{desktop,tablet,mobile}.png`

---

## 4. Unresolved Issues & Limitations
- **Sparse 1–2 sentence PDFs:** `cleaning.py` / `extraction.py` rejects PDFs with fewer than the minimum extractable character/word threshold (`no_extractable_text` / `"No readable text found (scanned PDF?)."`), which is intentional scanned-PDF protection.
- **Single-user `intellilearn_test` sharing:** Because PostgreSQL role `intellilearn` has `rolcreatedb = False`, dev server (`127.0.0.1:8001`) and `pytest` share `intellilearn_test` (mitigated by stopping the dev server during `pytest` runs).
