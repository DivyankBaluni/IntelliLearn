# IntelliLearn — Bugs Found & Fixed During Main Browser QA

All fixes below were implemented cleanly on `main` (`C:\Users\hp\OneDrive\Desktop\Divyank\Projects\IntelliLearn`), regression-tested with unit/integration/Playwright tests, and re-verified in headless Chromium. *(Pre-existing uncommitted `quizzes/service.py` test-database engine fix was preserved and validated via `pytest`.)*

---

## BUG-01 — Password-Reset Local Outbox Helper Missing on `#/forgot-password` and `dev-outbox` Key Mismatch
- **Severity:** High (Blocked local JWT self-service password reset testing without reading `data/tmp/dev_outbox.txt` manually)
- **Reproduction:**
  1. Start server with `AUTH_MODE=jwt`, `ENVIRONMENT=test` (`email_delivery_mode=local_outbox`).
  2. Open `http://127.0.0.1:8010/#/forgot-password`, enter a registered email, click `"Send reset link"`.
  3. **Observed:** Only generic status banner appeared; no outbox panel rendered, and `renderLocalOutboxHelper` always built `#/verify-email?token=...` links (also originally looked up `it.link` whereas `/api/v1/auth/dev-outbox` returns `it.verification_link`).
- **Root Cause:**
  - `renderForgotPasswordPage` in `frontend/js/pages/auth.js` did not mount `renderLocalOutboxHelper`.
  - `renderLocalOutboxHelper` hardcoded `#/verify-email?token=...` and `"Verify account now"`.
- **Files Changed:** `frontend/js/pages/auth.js`
- **Fix:**
  - Updated `renderLocalOutboxHelper` to accept `{ actionRoute, actionLabel, matchReset }` and inspect `it.verification_link` / `it.subject` (`isResetItem`) to route password-reset items to `#/reset-password?token=...` (`"Reset password now"`).
  - Mounted `renderLocalOutboxHelper` inside `renderForgotPasswordPage` when `emailDeliveryMode === "local_outbox"`.
- **Regression Verification:** Re-ran Chromium QA (`phase3_full_qa.js`): `PHASE1_FORGOT_OUTBOX_LINK_PRESENT=true`, `PHASE1_RESET_PW=PASS`.

---

## BUG-02 — Lingering Persistent Error Toasts Exceed `max 3` and Obstruct Study Partner `"Ask"` Button
- **Severity:** Medium–High (Functional UI obstruction across pages)
- **Reproduction:**
  1. Trigger validation/upload errors on Materials (e.g., `415 Unsupported Media Type` + `409 Conflict`).
  2. Navigate via `.subject-nav` to **Study Partner**.
  3. **Observed:** Persistent bottom-right `.toast--error` alerts remained mounted after navigation (and stacked up to 6+ toasts across actions, violating `docs/DESIGN.md §8` `max 3`), directly overlapping `.sp-composer`'s `"Ask"` button (`BUG_CHECK_TOAST_OVERLAPS_ASK=true`) and blocking submission clicks.
- **Root Cause:**
  - `frontend/js/ui/toast.js` lacked both a stack limit (`max 3`) and a `clearToasts()` helper.
  - `frontend/js/router.js` did not clear stale toasts when transitioning routes.
- **Files Changed:**
  - `frontend/js/ui/toast.js`
  - `frontend/js/router.js`
- **Fix:**
  - Enforced `max 3` visible toasts in `showToast()` (`docs/DESIGN.md §8`).
  - Added `clearToasts()` and invoked it on route change inside `route()`.
- **Regression Test:**
  - `frontend/tests/analytics_summary.test.mjs`: `showToast enforces max 3 stack and clearToasts removes lingering toasts`.
- **Browser Retest:** `BUG_CHECK_TOAST_OVERLAPS_ASK=false TOAST_COUNT=0`, Study Partner submission `201 OK`.

---

## BUG-03 — Unused Default `"General"` Topic Reappears in Analytics After a Failed PDF Upload
- **Severity:** Medium (Topic classification & analytics consistency defect)
- **Reproduction:**
  1. Create a subject (creates default `General` topic) and add real topics (`CPU Scheduling`, `Concurrency Basics`).
  2. Upload an empty/unreadable PDF (`qa_empty.pdf`) without selecting a topic (`topic_id=None`, so the failed record defaults to `General`).
  3. Open **Analytics** (`#/courses/{id}/analytics`).
  4. **Observed:** `"General"` showed up in `Weakest Topics & Revision Focus`, `View all topics`, and the `Average Mastery` topic denominator (`1/4 topic(s)`).
- **Root Cause:**
  - `backend/app/modules/analytics/service.py` built `used_material_tids` from `Material.topic_id` **without** filtering `Material.status == "ready"`, and checked `tm is None` rather than `tm is None or tm.attempts_count == 0`.
- **Files Changed:** `backend/app/modules/analytics/service.py`
- **Fix:** Filtered `used_material_tids` by `Material.status == "ready"` and allowed `tm is None or tm.attempts_count == 0` in the placeholder-`General` exclusion check (preserving `"General"` whenever it has real ready materials, chunks, or quiz attempt history).
- **Regression Test:**
  - `backend/tests/integration/test_quizzes_and_analytics.py`: `test_analytics_overview_excludes_default_general_when_only_failed_material_uses_it` (`129 passed, 1 skipped`).
- **Browser Retest:** `BUG_ANALYTICS_GENERAL_COUNT=0` in `phase3_analytics_fixed.png`.

---

## BUG-04 — Unassessed Topics Render a Misleading 50% Filled Purple Mastery Bar
- **Severity:** Medium (Misleading student progress visual)
- **Reproduction:**
  1. Open **Analytics** on any course with unassessed topics alongside assessed topics.
  2. **Observed:** Unassessed topics displayed `"Unassessed"` text next to a 50%-filled purple bar (`style.width = 50%`, `aria-valuenow="50"`) computed from the Beta prior (`0.5`).
- **Root Cause:** `frontend/js/pages/analytics.js` read `t.mastery_score` directly for `.mastery-bar__fill` width without checking `t.attempts_count > 0`.
- **Files Changed:** `frontend/js/pages/analytics.js`
- **Fix:** Added exported helper `computeTopicBarPct(topic)` returning `0` when `attempts_count === 0`.
- **Regression Test:**
  - `frontend/tests/analytics_summary.test.mjs`: `computeTopicBarPct returns 0 for unassessed topics even when prior mastery_score is 0.5`.
- **Browser Retest:** `UNASSESSED_BAR_WIDTHS=["0%","0%"]` verified in Chromium & visible in `phase3_analytics_fixed.png`.

---

## BUG-05 — WCAG 2 AA Color Contrast Failure (`4.22:1`) on `.badge--danger` Inside `.card--warn`
- **Severity:** Medium (Accessibility gate failure caught by `axe-core`)
- **Reproduction:**
  1. Have at least one overdue session so the Dashboard renders `<div class="card card--warn">` containing `<span class="badge badge--danger">` overdue date pills.
  2. Run `frontend/tests/e2e/06_accessibility_axe.spec.mjs` in Paper Light.
  3. **Observed:** `axe-core` flagged `color-contrast` (`4.22:1 < 4.5:1`, `#b3261e` over blended `#e3cbbf`).
- **Root Cause:** Paper Light `--danger` (`#b3261e`) had insufficient contrast over `--danger-soft` layered on `--warn-soft`.
- **Files Changed:** `frontend/css/tokens.css`
- **Fix:** Deepened Paper Light `--danger` to `#9a1f18` (`--danger-soft: rgba(154, 31, 24, 0.11)`), raising contrast cleanly above `5.2:1`.
- **Regression Verification:** Re-ran full standard Playwright suite `01`–`07` including `06_accessibility_axe.spec.mjs` -> **`7 passed` (`PW_STD_EXIT=0`)**.

---

## BUG-06 — Mid-Word Line Break (`"Scheduli\nng"`) in Expanded Weekly Session Detail Title
- **Severity:** Low (UI polish in narrow Mon–Sun columns)
- **Reproduction:** Click a scheduled session such as `"CPU Scheduling"` in Study Plan / Timetable Week view at `1440×900`.
- **Root Cause:** `.calendar-week-detail__head` placed `"Close"` beside the title in a non-wrapping flex row (`word-break: break-word`), breaking `"Scheduling"` mid-word.
- **Files Changed:** `frontend/css/pages.css`
- **Fix:** Enabled `flex-wrap: wrap`, `margin-left: auto` on `.calendar-week-detail__close`, and `word-break: normal; overflow-wrap: break-word;` on `.calendar-week-detail__title`.
- **Browser Retest:** Verified clean single-line `"CPU Scheduling"` wrap in `phase3_timetable_week_light.png`.
