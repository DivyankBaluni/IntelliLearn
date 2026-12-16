# IntelliLearn — Manual Security Testing Guide

**Target Environment:** Local test instance (`ENVIRONMENT=test`, `AUTH_MODE=jwt`, `intellilearn_test` database)
**Scope:** Authorized local manual security testing of IntelliLearn's multi-user authentication, authorization, input validation, file upload, session handling, learning data integrity, and frontend security.

---

## Testing Boundaries

- Keep all testing strictly local against the dedicated test database (`intellilearn_test`).
- Do **not** run denial-of-service floods, destructive database commands, or attacks against external/third-party services.
- Do **not** upload real malware or execute untrusted binaries.
- Capture evidence (HTTP status codes, response JSON, browser DevTools console/network logs, screenshots) for any unexpected behaviour.

---

## A. Authentication

| ID | Scenario | Steps to Reproduce | Expected Secure Behaviour | Vulnerability Criteria | Severity | Evidence to Capture |
|---|---|---|---|---|---|---|
| **A-1** | Registration validation | Submit `POST /api/v1/auth/register` or use `#/register` with a short password (`< 12` chars), common password (`password1234`), invalid email, or already-registered email. | Weak passwords return `422 weak_password`; duplicate email returns `409 email_exists`; invalid email returns `422`. | Weak password accepted, or `500` error / stack trace returned. | Medium | Request/response payload & status code |
| **A-2** | Email verification enforcement | Register a new account and attempt to sign in via `#/login` or `POST /api/v1/auth/login` before verifying email. | Returns `403 email_not_verified` and refuses to issue access/refresh tokens. | Unverified account receives JWT or refresh cookie. | High | Login response JSON & cookies |
| **A-3** | Login & invalid credentials | Attempt login with wrong password vs. non-existent email. | Both return `401 invalid_credentials` with identical generic message `"Invalid email or password."` | Different error messages/codes revealing whether email exists (user enumeration). | Medium | Both responses & timing |
| **A-4** | Password reset & session revocation | Request password reset, consume token on `#/reset-password`, then try using old password or previously issued refresh cookie. | Old password fails (`401`); all prior refresh tokens for the user are revoked (`401` on `/auth/refresh`); reset token cannot be reused (`422`). | Old session remains valid after password reset, or reset token works twice. | High | `/auth/refresh` response after reset |
| **A-5** | Logout & access after logout | Click **Sign out** (calls `POST /api/v1/auth/logout`), then replay the captured refresh cookie against `POST /api/v1/auth/refresh` (with `X-IntelliLearn-Client: web`). | Refresh cookie is cleared and its token family is revoked in DB; `/auth/refresh` returns `401`. | Replay of old refresh cookie succeeds after logout. | High | Network tab / curl replay output |
| **A-6** | Refresh-token rotation & theft detection | Capture `intellilearn_refresh` cookie `R1`, call `/auth/refresh` to get `R2`, then replay `R1` again, then try `R2`. | Replaying `R1` returns `401` AND revokes the entire token family so `R2` also fails (`401`). | Replaying `R1` succeeds or `R2` remains valid after `R1` reuse. | Critical | Sequential `/auth/refresh` responses |
| **A-7** | Expired / tampered access token | Modify a character in the `Authorization: Bearer ...` JWT header/payload/signature and call `GET /api/v1/users/me`. | Returns `401 Unauthorized` without exposing JWT internals. | Tampered or `alg=none` JWT accepted. | Critical | Request header & response |

---

## B. Authorization and Multi-User Isolation

| ID | Scenario | Steps to Reproduce | Expected Secure Behaviour | Vulnerability Criteria | Severity | Evidence to Capture |
|---|---|---|---|---|---|---|
| **B-1** | Cross-user course/topic/material read & nested IDs | Sign in as Account A, copy a course ID, topic ID, and material ID. Sign in as Account B and request `GET /api/v1/courses/{id}`, `/topics/{id}`, `/materials/{id}`, `/materials/{id}/file`, `/analytics/history?topic_id={a_topic_id}`, or send Account A IDs inside `PUT /topics/{b_topic}/prerequisites`, `PATCH /materials/{b_mat}`, `POST /study-plans/{b_plan}/tasks`, `POST /global-planner/generate` (`course_ids`). | Every request returns `404` (never `403`/`422` revealing foreign ID existence), file downloads require Bearer auth (via `fetch` Blob in UI), and lists return only Account B's items. | Account B sees Account A's data (`200`), downloads files without auth, or gets `403`/`422` confirming foreign ID existence. | Critical | HTTP status & response body |
| **B-2** | Cross-user modification & deletion | As Account B, send `PATCH` or `DELETE` to Account A's course, topic, material, conversation, quiz, study plan, availability exception, or global session IDs. | Every mutation returns `404` and Account A's data remains untouched. | Account B modifies or deletes any Account A record. | Critical | Before/after state in Account A |
| **B-3** | Cross-user topic merge | As Account B, call `POST /api/v1/topics/{b_topic_id}/merge` with `{"source_topic_id": "<a_topic_id>"}`. | Returns `404` (`topic_not_found`); Account A's topic is untouched. | Account A's topic is merged or deleted. | Critical | Response status & Account A topics |
| **B-4** | Cross-user quiz & study partner | As Account B, attempt `POST /quizzes/{a_quiz_id}/attempts` or `POST /conversations/{a_conv_id}/messages`. | Returns `404`. | Account B can start Account A's quiz or read/append to Account A's chat. | Critical | Response status & body |

---

## C. Input Validation

| ID | Scenario | Steps to Reproduce | Expected Secure Behaviour | Vulnerability Criteria | Severity | Evidence to Capture |
|---|---|---|---|---|---|---|
| **C-1** | Empty & oversized text | Submit blank course/topic titles or >5000-char strings in title/description/chat query. | Pydantic validation rejects with `422` and field error details (without echoing raw secrets). | `500` internal error or unbounded DB write. | Low–Medium | Response JSON |
| **C-2** | Invalid UUIDs & types | Request `/api/v1/courses/not-a-uuid` or send string where integer is expected (`estimated_minutes: "abc"`). | Returns `422 validation_failed`. | `500` traceback or unhandled `ValueError`. | Low | Response status & JSON |
| **C-3** | Invalid dates, times & negative numbers | Submit `end_time <= start_time` in availability/session forms, `duration_minutes: -10`, or `end_date < start_date`. | Rejected with `422` validation error. | Negative duration or inverted time range persisted. | Medium | Request payload & response |
| **C-4** | Malformed JSON | Send broken JSON `{bad` with `Content-Type: application/json` to any `POST` endpoint. | Returns `422` clean error envelope. | `500` error or stack trace. | Low | Response JSON |
| **C-5** | HTML/script & SQLi-style strings | Create a course or topic named `<img src=x onerror=alert(1)>` or `' OR 1=1; --`. | Stored literally as plain text, rendered inert via `textContent` (no script execution, no SQL error). | Alert fires in browser or SQL syntax error (`500`) returned. | High (XSS) / Critical (SQLi) | DOM inspection & network response |

---

## D. File Upload and Document Processing

| ID | Scenario | Steps to Reproduce | Expected Secure Behaviour | Vulnerability Criteria | Severity | Evidence to Capture |
|---|---|---|---|---|---|---|
| **D-1** | Unsupported extension & spoofed MIME | Upload `.txt`, `.html`, or `.exe` renamed to `.pdf` (without `%PDF-` magic bytes) or with `text/plain` MIME. | Rejected with `415 invalid_file_type` before storage/processing. | Non-PDF file accepted or stored. | High | Upload response JSON |
| **D-2** | Empty or corrupt PDF | Upload a `0`-byte `.pdf` or truncated `%PDF-1.4` garbage file. | Rejected (`415`/`422`) or fails safely with `pdf_corrupt` without crashing uvicorn. | Server crash or unhandled exception. | Medium | Material status & server logs |
| **D-3** | Misleading filename (path traversal) | Upload a valid PDF named `../../evil.pdf` or `<script>alert(1)</script>.pdf`. | Stored safely as `<material_id>.pdf` inside `data/uploads/<user_id>/<course_id>/`; display name sanitized and rendered inert. | File written outside uploads dir or XSS on Materials page. | Critical | Stored path / DOM check |
| **D-4** | Deletion & post-delete access | Delete a material, then request `GET /materials/{id}`, `/materials/{id}/file`, and `/materials/{id}/chunks`. | All return `404`; file and vectors are removed. | File remains downloadable after deletion. | High | Response status codes |

---

## E. API and Session Security

| ID | Scenario | Steps to Reproduce | Expected Secure Behaviour | Vulnerability Criteria | Severity | Evidence to Capture |
|---|---|---|---|---|---|---|
| **E-1** | Missing auth & CSRF guard | Call `POST /api/v1/auth/refresh` without `X-IntelliLearn-Client: web` header or with disallowed `Origin: https://evil.example`. | Rejected with `403 origin_not_allowed`. | Cookie-based refresh succeeds cross-origin without custom header. | High | Request headers & response |
| **E-2** | Security headers & CSP | Inspect response headers on `/` and `/api/v1/users/me`. | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, strict `Content-Security-Policy` on HTML, `Cache-Control: no-store` on `/api/*`. | Missing CSP/frame-ancestors or `Cache-Control` caching authenticated JSON. | Medium | DevTools Network headers |
| **E-3** | Sensitive info in responses | Inspect `/api/v1/health`, `/api/v1/users/me`, `/api/v1/materials/{id}`, and error responses. | No `password_hash`, `storage_path`, `jwt_secret_key`, `llm_api_key`, or stack traces appear. | Any secret, hash, or server filesystem path exposed. | High | JSON response bodies |
| **E-4** | Rate limiting | Send >5 failed logins in rapid succession (note: in `ENVIRONMENT=test`, `auth_rate_limit` is `200/minute` for test suites; production/dev uses `5/15minute`). | Exceeding limit returns `429 rate_limited` with `Retry-After` header. | Unbounded brute-force allowed in non-test mode. | Medium | `429` response & headers |

---

## F. Learning Data Integrity

| ID | Scenario | Steps to Reproduce | Expected Secure Behaviour | Vulnerability Criteria | Severity | Evidence to Capture |
|---|---|---|---|---|---|---|
| **F-1** | Answer key hiding before submit | Generate a quiz and inspect `GET /api/v1/quizzes/{id}` and `POST /quizzes/{id}/attempts` responses before submission. | `correct_index` and `explanation` are omitted (`null`/absent) until `POST /attempts/{id}/submit`. | Correct answers exposed in API response prior to submission. | High | Network response JSON |
| **F-2** | Duplicate quiz submission | Submit the same `attempt_id` twice via `POST /api/v1/attempts/{id}/submit`. | Second submission is rejected (`409`); mastery is not double-counted. | Attempt scored twice or mastery inflated. | Medium | Second submit response |
| **F-3** | Planner overlap & invalid topic | Create a manual session on `#/timetable` overlapping an existing session, or reference a topic from another course. | Overlap returns `409 session_overlap`; cross-course topic returns `404`. | Overlapping sessions created or cross-course topic linked. | Medium | Response JSON |

---

## G. Frontend Security

| ID | Scenario | Steps to Reproduce | Expected Secure Behaviour | Vulnerability Criteria | Severity | Evidence to Capture |
|---|---|---|---|---|---|---|
| **G-1** | Sensitive data in browser storage | Sign in, inspect `localStorage` and `sessionStorage` in DevTools Application tab, then click **Sign out** and re-check. | Access token is kept in JS memory only (`localStorage` holds only theme/sidebar preferences; `sessionStorage` holds only boolean `intellilearn.auth_active` hint and is wiped on Sign out); refresh token is `HttpOnly` cookie (inaccessible to `document.cookie`). | JWT `access_token`, user profile, or password persisted in `localStorage`/`sessionStorage` after Sign out. | High | DevTools Application & Console (`document.cookie`) |
| **G-2** | Auth state after page refresh | Sign in, press `F5` (reload), and observe network + UI. When signed out on `#/login`, reload and verify network log. | When signed in, app calls `POST /api/v1/auth/refresh` (with `HttpOnly` cookie), restores in-memory token, and stays signed in. When signed out (`auth_active` absent), `#/login` renders without issuing a failing `/auth/refresh` call. | Session breaks on refresh while logged in, or previous account data leaks after account switch + refresh. | Low | Network tab `/auth/refresh` |
| **G-3** | Unauthenticated navigation | Sign out, then navigate directly to `#/timetable` or `#/courses/<uuid>`. | Router redirects immediately to `#/login` without rendering protected data. | Protected views or cached data flash/render while signed out. | Medium | Browser URL & DOM |
| **G-4** | Console errors & failed requests | Browse Dashboard, Overview, Materials, Study Partner, Quizzes, Recommendations, Timetable, Analytics. | 0 uncaught JS errors, 0 CSP violations, 0 `5xx` responses. | Unhandled exceptions or CSP violations in Console. | Low–Medium | DevTools Console screenshot |
