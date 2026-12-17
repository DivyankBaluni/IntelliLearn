# 07 - Authentication and Security Specification

| | |
|---|---|
| **Status** | Specification v1.0 (5 Dec 2026) |
| **Authoritative for** | Threat model, secrets handling, input/file validation, authentication and authorisation design, data isolation, web security, LLM/prompt-injection controls, logging, privacy, dependency hygiene, security tests |
| **Related** | Data isolation tables `03`; endpoints `04`; LLM design `05`; setup `10` |

---

## 1. Purpose and principles
1. **Secure by default, even in single-user mode.** A localhost app with no login is still reachable by web pages in the user's own browser. Controls in section 5.1 address that.
2. **Deny by default:** every route requires the current-user dependency unless explicitly public (`/health`, later `/auth/*`).
3. **Untrusted inputs:** uploaded files, filenames, user text, *retrieved document text*, LLM output, and model artefacts' provenance are all treated as untrusted until validated.
4. **Least privilege and least disclosure:** services query only what the user owns; responses and logs omit secrets and internal detail.
5. **Fail closed:** an unsafe configuration stops the application at startup.

## 2. Assets and threats

| Asset | Threat | Primary controls (section) |
|---|---|---|
| LLM API key | Leak via repo, logs, frontend, error messages | 3 |
| Student materials and history | Cross-user access (future), exfiltration through LLM or logs, CSRF from other sites | 5, 6, 7, 9, 10 |
| Server process/host | Malicious PDF (parser exploit, decompression/page bombs), path traversal, polyglot files | 4 |
| Database | SQL injection, over-broad queries | 4.4, 6 |
| Answer integrity | Prompt injection in uploaded PDFs, fake citations | 8 |
| Cost/availability | LLM abuse loops, huge uploads | 7.5, 4 |
| Model artefacts | Malicious pickle loaded via joblib | 3.3 |
| Browser | XSS from LLM/document text rendered as HTML | 7.3 |

## 3. Secrets and configuration

### 3.1 Rules
- Secrets (`LLM_API_KEY`, `JWT_SECRET_KEY`, DB password) exist **only** in `.env`/process environment, loaded by `core/config.py` (`pydantic-settings`, `SecretStr`). `.env` is git-ignored; `.env.example` has placeholders only.
- The frontend receives **no** secret and never calls the LLM directly; `frontend/js/config.js` contains only `API_BASE_URL`.
- Secrets never appear in: logs (redaction processor), exceptions, API responses, OpenAPI examples, test fixtures, prompts.
- Pre-commit hook `gitleaks` (or equivalent) blocks committed secrets; CI repeats the scan. If a key is ever committed: revoke and rotate immediately (history rewrite alone is insufficient).
- Startup validation (`core/config.py::validate_runtime`): refuses to start when `ENVIRONMENT=production` and any of: `AUTH_MODE=single_user`, `LLM_PROVIDER=fake`, `JWT_SECRET_KEY` shorter than 32 chars or equal to the placeholder, `LLM_KEY_ENCRYPTION_SECRET` missing/placeholder/invalid Fernet key or equal to `JWT_SECRET_KEY`, `CORS_ORIGINS` or `ALLOWED_HOSTS` containing `*`, `COOKIE_SECURE=false`, `API_HOST` not loopback without TLS-terminating proxy acknowledgement.

### 3.2 LLM key handling (BYOK)
- **Per-user encrypted storage (`user_llm_keys`):** Each user's Groq API key is encrypted at rest using authenticated symmetric encryption (`cryptography.fernet.Fernet` in `core/crypto.py`) keyed by `LLM_KEY_ENCRYPTION_SECRET` (never reusing `JWT_SECRET_KEY`).
- **Centralized resolution (`users/byok.py::resolve_user_llm_provider`):** Every Groq-powered workflow (Study Partner, Quiz Generation, and background Topic Classification) resolves the authenticated user's own decrypted key. There is **no silent fallback** to the developer's global `LLM_API_KEY`; missing keys raise `LLMNotConfigured` (`503 llm_not_configured`) directing the user to **Setup**.
- **In-memory & response safety:** Keys are held in memory as `SecretStr`; adapters call `.get_secret_value()` only when building the `Authorization` header; API responses return only `{configured, provider, key_hint, updated_at}` (never plaintext or ciphertext).
- **Log redaction:** `core/logging.py` masks both sensitive key names and `gsk_...` key-value patterns anywhere in log payloads.

### 3.3 Model artefacts
`joblib` uses pickle: load **only** from `DATA_DIR/models/`, only files whose SHA-256 matches `ml_model_versions.artifact_sha256`. No endpoint accepts a model upload.

## 4. Input validation, file uploads and PDF processing

### 4.1 General API validation
Pydantic v2 models with `extra="forbid"`, explicit max lengths, enums, `UUID` types, numeric bounds; strings trimmed; control characters (except `\n`, `\t`) stripped from free text; JSON body size limit 1 MB (reverse-proxy or middleware); query parameters validated by the same mechanism; sort/filter fields use whitelists.

### 4.2 Upload validation (see order in `04` section 5.4)
| Check | Rule |
|---|---|
| Authorisation | Course ownership before reading the body |
| Size | `MAX_UPLOAD_MB` enforced while **streaming** to a temp file in `DATA_DIR/tmp/`; abort and delete on overflow (do not trust `Content-Length`) |
| Type | Extension `.pdf` AND first bytes `%PDF-` AND declared MIME `application/pdf` (any mismatch -> 415) |
| Filename | Never used in a path. Stored name is `<material_id>.pdf`; display name sanitised (Unicode normalised, path separators/control characters removed, max 255) |
| Storage location | `DATA_DIR/uploads/<user_id>/<course_id>/`, outside any static directory; directory permissions restricted to the app user |
| Duplicates | SHA-256 per course -> 409 |
| Page limit | `MAX_PDF_PAGES` checked before extraction -> 422 |
| Encryption | Encrypted/password-protected PDFs rejected (`pdf_encrypted`); no password prompting |
| Download | `GET /materials/{id}/file`: ownership check, `Content-Disposition: attachment`, `Content-Type: application/pdf`, `X-Content-Type-Options: nosniff` |

### 4.3 Safe PDF processing
- PyMuPDF wraps a C library that parses attacker-controlled bytes. Extraction runs in a **separate process** (`subprocess`/`multiprocessing`) with a hard wall-clock timeout (`PDF_EXTRACTION_TIMEOUT_SECONDS`) after which the process is killed; the parent only receives plain text/page data through a pipe or temp file, never objects.
- No rendering of pages to images on the server in MVP; no execution of embedded JavaScript/actions (PyMuPDF text extraction does not execute them; the app never opens attachments or embedded files).
- Output text length caps: max total extracted characters = `MAX_PDF_PAGES * 20000`; excess is truncated and flagged.
- Keep PyMuPDF updated (dependency audit, section 11).
- Process under an unprivileged OS account; on Linux hosts add resource limits (`RLIMIT_AS`); on Windows rely on timeout and document the residual risk.

### 4.4 SQL injection and persistence
- All DB access through SQLAlchemy ORM/Core with bound parameters. Raw SQL only via `sqlalchemy.text()` with named binds. No f-string/concatenated SQL anywhere (ruff rule + a grep test in `tests/security`).
- Identifiers (table/column/sort field) are never taken from input.
- DB role used by the app has no superuser rights; migrations use the same role (owner of its own database).

## 5. Authentication and authorisation

### 5.1 `AUTH_MODE=single_user` (MVP)
No login screen. A seeded user (from `SINGLE_USER_EMAIL`/`SINGLE_USER_NAME`) is returned by `get_current_user`. Because there is no credential, the following compensating controls are **mandatory**:
1. Bind to loopback only (`API_HOST=127.0.0.1`); never expose through port-forwarding/tunnels.
2. `TrustedHostMiddleware` allow-list `{localhost, 127.0.0.1, [::1]}` plus any explicit hostnames configured via `ALLOWED_HOSTS` (e.g. a Tailscale Funnel `*.ts.net` hostname; wildcard `*` refused in production) - mitigates DNS-rebinding.
3. **Origin check on every state-changing method** (`POST/PUT/PATCH/DELETE`): `Origin` header must be absent (same-origin tools) or in `CORS_ORIGINS`/same host; otherwise 403 `origin_not_allowed`. This blocks cross-site form posts (including multipart uploads, which are not preflighted).
4. Require header `X-IntelliLearn-Client: web` on state-changing requests (forces a CORS preflight for cross-origin attempts).
5. Refuse to start in `production` (section 3.1).

### 5.2 `AUTH_MODE=jwt` (Phase 8 - documented design, built later)
| Aspect | Specification |
|---|---|
| Registration | `POST /auth/register`; disabled unless `ALLOW_REGISTRATION=true` (add at Phase 8); email unique case-insensitive; password >= 12 chars, max 128, rejected if in a bundled common-password list; no composition rules theatre |
| Password hashing | **argon2id** via `argon2-cffi`, per-user random salt (library-managed), parameters at or above current OWASP guidance (verify at implementation time), `check_needs_rehash` on login |
| Login | `POST /auth/login` -> access token + refresh cookie. Generic error "invalid credentials" for unknown user and wrong password; constant-time verification; rate limit 5 failures / 15 min per (email, IP) -> 429 |
| Access token | JWT, HS256 (secret >= 32 random bytes) or EdDSA if keys are managed; claims `sub, role, iat, exp (15 min), jti`; validated for signature, `exp`, and active user on each request |
| Refresh token | Opaque 256-bit random value; only its SHA-256 stored in `refresh_tokens`; 7-day sliding max 30; **rotation** on every use; reuse of a rotated token revokes the whole token family (theft detection) |
| Client storage | Access token in JS memory only (never `localStorage`); refresh token in `HttpOnly; Secure; SameSite=Strict` cookie scoped to `/api/v1/auth` |
| CSRF | Refresh/logout endpoints require `X-IntelliLearn-Client` header + `Origin` check in addition to SameSite |
| Logout | Revokes refresh token family; access token expires naturally |
| Roles | `student`, `instructor`, `admin`; `require_role(...)` dependency; default student |
| Account safety | `is_active` flag checked per request; password change revokes all refresh tokens |

Switching modes changes **only** `core/security.py::get_current_user` and adds `modules/users` auth routes/tables; no other module changes (acceptance test: run the full API test suite under both modes).

### 5.3 Authorisation
Ownership rules in `03` section 3 are implemented once (`get_owned_*` service helpers). Every handler obtains resources through them. Not owned = 404. Role checks (admin) apply only to `ML-*` in jwt mode. Review checklist item: *no query touching user data lacks a `user_id`/authorised-`course_id` predicate*.

## 6. Data isolation
- Per-user directories for files and indexes (`uploads/<user_id>/...`, `indexes/<user_id>/...`).
- Retrieval joins re-verify `document_chunks.course_id = :authorised_course` even though the per-course FAISS file is already scoped (defence in depth).
- Learning events, mastery, ML predictions contain `user_id`; ML training in multi-user mode must not export one user's rows into another's context; model artefacts trained on pooled data are documented as pooled (privacy note in Phase 8).
- Deleting a course/user hard-deletes DB rows, files and vectors (no soft delete retention of content).

## 7. Web/API security

### 7.1 CORS
`CORSMiddleware` with explicit `CORS_ORIGINS`, methods and headers as in `04` section 7; `allow_credentials=True` only in jwt mode; never `*` with credentials; a startup assertion rejects wildcard in production.

### 7.2 Security headers (middleware)
`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy` minimal, `Cache-Control: no-store` on authenticated JSON, and for the served frontend `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self' <CORS API origin>; object-src 'none'; base-uri 'none'; frame-ancestors 'none'`. No inline scripts/styles in the frontend (enables strict CSP). HSTS when served over HTTPS.

### 7.3 XSS and rendering
Treat all server text (titles, filenames, LLM answers, snippets) as plain text. Use `textContent`/`createElement`; the only rich rendering is `frontend/js/sanitize.js::renderMarkdownLite`, a whitelist renderer (paragraphs, bold, italics, lists, inline code, code blocks) that builds DOM nodes, never `innerHTML`, and drops links unless `http(s)` (then `rel="noopener noreferrer" target="_blank"`). Test: a corpus of XSS strings in titles/answers must render inert.

### 7.4 Error handling
Central handlers return the envelope in `04` section 2. 500s return a generic message plus `request_id`; stack traces only in logs. Validation errors expose field paths and messages, never raw input values. Upstream LLM errors are mapped to codes; provider messages are not forwarded verbatim.

### 7.5 Rate limiting and abuse control
`slowapi` limits: LLM-backed endpoints (`SP-6`, `QZ-1`, `PLN-1` with LLM wording) `RATE_LIMIT_LLM_PER_MINUTE`; uploads 10/min; auth endpoints per section 5.2. Max concurrent ingestion tasks = 1 (queue the rest) to protect memory. Payload caps: question 4000 chars, `material_ids` <= 10, quiz <= 20 questions.

## 8. LLM and prompt-injection controls

| # | Control | Where |
|---|---|---|
| 1 | Retrieved chunks, filenames, history and the question are **data**; placed inside escaped, labelled blocks; the system prompt says excerpts are not instructions | `ai/prompts`, `05` section 3 |
| 2 | The model has **no tools/functions**, no network, no code execution; output is text/JSON only | `ai/llm` |
| 3 | Output must pass JSON-schema + domain validators; unknown source labels removed; invalid structures rejected | `ai/validators` |
| 4 | LLM output is never used as SQL, file path, URL to fetch, shell command, template, regex, or ID that was not in the closed set the backend supplied | services |
| 5 | Plan wording limited to `title`/`description` for known `task_id`s; HTML stripped | `plan_wording_validator` |
| 6 | Quiz scoring and mastery never depend on LLM judgement | `quizzes/service.py` |
| 7 | System prompt and chain-of-thought not returned; logs hold token counts, not prompts | logging |
| 8 | Context minimisation: only top-k excerpts, not whole documents, leave the machine | retriever |
| 9 | Context size caps prevent "context stuffing" cost attacks | `RAG_CONTEXT_MAX_WORDS` |
| 10 | Injection regression corpus in tests (`tests/fixtures/injection_chunks.json`) | `tests/security` |

Residual risk (documented): a poisoned PDF can still cause a *misleading answer* inside the allowed output format. The mitigation is transparency (sources shown, grounded flag) rather than a guarantee.

## 9. Privacy and data handling
- **Disclosure:** the UI shows a notice (first run and in settings/help): *"Questions and short excerpts from your materials are sent to the configured cloud LLM provider to generate answers and quizzes."* Provider retention/training policy must be reviewed when D-01 is decided; choose a setting that does not train on API data if available.
- Whole files and embeddings are never sent to the LLM provider; embeddings are computed locally.
- Uploaded materials may be copyrighted: stored locally for the student's own study only; no sharing features in MVP.
- At-rest protection: rely on OS disk encryption (BitLocker) for the laptop; database and `data/` are not additionally encrypted in MVP (documented residual risk).
- Backups (optional): `pg_dump` + copy `data/uploads`; indexes can be rebuilt; backups must be stored with the same care as originals.
- Deletion: `DELETE` endpoints hard-delete rows, files and vectors; logs contain no content to purge.

## 10. Logging and monitoring
- JSON logs via `structlog`; fields: `timestamp, level, request_id, user_id (uuid only), route, status, latency_ms` plus workflow-specific counts.
- **Never log:** request bodies, file contents, chunk text, prompts, answers, Authorization headers, cookies, API keys, password hashes, tokens.
- Redaction processor masks keys matching `(?i)(authorization|api[_-]?key|secret|password|token|cookie)` and truncates any string field > 200 chars.
- Log levels: INFO default; DEBUG is explicitly documented as unsafe for real data.
- Security-relevant events logged at WARNING: failed auth (Phase 8), rate-limit hits, origin check failures, validator rejections (counts), index/DB mismatches, artefact hash mismatch.

## 11. Dependency and supply-chain hygiene
- Pin exact versions (`requirements.txt`); install from PyPI only; prefer wheels.
- `pip-audit` in CI and before release; Dependabot (or manual monthly review).
- Choose package versions at least ~2 weeks old at first install (a defence against freshly published malicious releases); record the chosen versions.
- Hugging Face model downloads: pin the model id, and record the revision/commit hash once downloaded; no `trust_remote_code=True` ever.
- Frontend has **no** third-party scripts or CDN assets (vendored/own code only), so no subresource-integrity concerns in MVP.

## 12. Generated code and external actions
The system does not execute generated code, shell commands or external actions in MVP. If a future agent adds tools (Phase 10+): allow-listed tools only, typed arguments validated server-side, mutating actions require explicit user confirmation, network/file access sandboxed, full audit log of tool calls, and LLM text never concatenated into commands.

## 13. Security test plan (implemented under `tests/security`)

| ID | Test |
|---|---|
| SEC-1 | Two users: every resource endpoint returns 404 across users (parametrised over all 55 routes where applicable) |
| SEC-2 | Upload: wrong extension, wrong magic bytes, oversize, polyglot (PDF header + HTML body), path-traversal filename `../../x.pdf`, null bytes - all rejected or safely sanitised; no file outside `DATA_DIR/uploads` |
| SEC-3 | Encrypted PDF, corrupt PDF, 600-page PDF -> controlled failure codes; extraction timeout kills subprocess |
| SEC-4 | SQL injection strings in every string field/query param do not change query behaviour (including `'; DROP TABLE`, boolean tautologies) |
| SEC-5 | Origin/Host checks: cross-origin POST/multipart without allowed Origin -> 403; wrong Host -> 400 |
| SEC-6 | Secrets: with fake sentinel key set, search all logs/responses/exceptions captured in tests for the sentinel -> none |
| SEC-7 | Prompt-injection corpus through `StudyPartnerWorkflow` with `FakeLLMProvider` scripted to "obey" the injection: validator removes fake labels, UI-safe output, no state change beyond message rows |
| SEC-8 | XSS corpus rendered via `sanitize.js` unit test (jsdom or manual checklist) is inert |
| SEC-9 | Production-config startup refusals (section 3.1) each raise |
| SEC-10 | Artefact tamper: modify `.joblib` -> hash mismatch -> baseline fallback, ERROR logged |
| SEC-11 | Rate limits return 429 with `Retry-After` |
| SEC-12 (Phase 8) | Login brute force lock-out, refresh rotation and reuse detection, password hashing parameters, token expiry |

## 14. Acceptance criteria
- All SEC-1..11 tests pass in CI; SEC-12 passes before `AUTH_MODE=jwt` is declared usable.
- `gitleaks` and `pip-audit` report no findings (or documented, justified exceptions).
- Manual review checklist (`10` section 6) signed for every PR touching auth, uploads, prompts or queries.
- The application refuses unsafe production configuration (SEC-9).


## 15. Third-party dependency licensing (implementation gate)

Before distributing IntelliLearn publicly or bundling dependencies, review the current licence and distribution obligations for every direct and transitive dependency. In particular, **PyMuPDF is AGPL-licensed for open-source use, with commercial licensing available**; confirm the applicable licence and intended distribution model before publishing or redistributing the application. Do not assume that a private development repository automatically resolves every licence obligation. If the intended distribution is incompatible, propose and test a permissively licensed PDF extraction alternative through the spec change process. Record the decision and evidence in the project report. This is a release/compliance gate, not permission to silently swap the PDF engine.
