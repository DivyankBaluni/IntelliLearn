# 04 - API Specification (`/api/v1`)

| | |
|---|---|
| **Status** | Specification v1.0 (5 Dec 2026) |
| **Authoritative for** | Endpoint names, methods, request/response shapes, validation, error codes, authorisation |
| **Generated contract** | FastAPI serves OpenAPI at `/openapi.json` and Swagger UI at `/docs-api` (`docs_url="/docs-api"` to avoid clashing with the repo `docs/` folder name). The implemented OpenAPI **must match this document**; mismatches are defects (checked by `tests/api/test_contract.py` which compares route set to the table in section 5) |
| **Data model** | `03_DATABASE.md` |

---

## 1. Conventions

| Topic | Rule |
|---|---|
| Base path | `/api/v1` |
| Format | JSON (`application/json; charset=utf-8`), except material upload (`multipart/form-data`) and file download |
| Naming | Plural nouns, `snake_case` JSON fields, kebab-case multiword path segments (`study-plans`) |
| IDs | UUID strings in paths and bodies |
| Timestamps | ISO-8601 UTC (`2026-12-06T09:30:00Z`); `DATE` as `YYYY-MM-DD` |
| Pagination | `?limit=20&offset=0` (limit 1-100). Envelope `{ "items": [...], "total": 0, "limit": 20, "offset": 0 }` |
| Partial update | `PATCH` with any subset of mutable fields; unknown fields -> 422 (`extra="forbid"`) |
| Auth | MVP `AUTH_MODE=single_user`: every request is implicitly the seeded user. `AUTH_MODE=jwt` (Phase 8): `Authorization: Bearer <access_token>` on everything except `/health` and `/auth/*`. Endpoint tables below show the **target** requirement as "Auth: yes" - in single-user mode the dependency resolves to the seeded user |
| Ownership | Resolved in services (see `03` section 3). Not-owned and not-found are both **404** |
| Async work | Operations that call slow components return **202** with a resource whose `status` is polled via its `GET` |
| Idempotency | `PATCH`/`DELETE` idempotent; `POST` create is not |
| Request id | Response header `X-Request-ID` (generated if absent); echoed in error body |
| LLM endpoints | Rate-limited (`RATE_LIMIT_LLM_PER_MINUTE`) -> 429 `rate_limited` with `Retry-After` |

## 2. Error envelope (all errors, including validation)

```json
{
  "error": {
    "code": "duplicate_material",
    "message": "This file has already been uploaded to the course.",
    "details": { "material_id": "7b0c..." },
    "request_id": "c1f0..."
  }
}
```

| HTTP | Meaning |
|---|---|
| 400 | Malformed request not covered by schema validation (e.g. bad multipart) |
| 401 | Missing/invalid credentials (jwt mode) |
| 403 | Authenticated but role not permitted (admin-only routes in jwt mode) |
| 404 | Not found **or not owned** |
| 409 | State conflict (duplicate, cycle, wrong status, open attempt exists) |
| 413 | Upload too large |
| 415 | Unsupported media type / file signature mismatch |
| 422 | Validation failed (`details.fields` = list of `{loc, msg}`) |
| 429 | Rate limited |
| 500 | Unexpected; message generic, details never leak internals |
| 502 | Upstream LLM failed or returned unusable output (`llm_unavailable`, `llm_invalid_output`) |
| 503 | Dependency unavailable (`database_unavailable`, `index_unavailable`, `llm_not_configured`) |

## 3. Shared schemas (Pydantic names in parentheses)

```jsonc
// Course (CourseOut)
{ "id": "uuid", "title": "Operating Systems", "code": "CSC301", "description": null,
  "target_date": "2026-12-20", "status": "active",
  "counts": { "topics": 6, "materials": 4, "ready_materials": 4 },
  "created_at": "...", "updated_at": "..." }

// Topic (TopicOut)
{ "id": "uuid", "course_id": "uuid", "parent_topic_id": null, "title": "Deadlocks",
  "description": null, "position": 0, "is_default": false,
  "prerequisite_topic_ids": ["uuid"], "children": [ /* only when tree=true */ ] }

// Material (MaterialOut)
{ "id": "uuid", "course_id": "uuid", "topic_id": "uuid", "title": "Unit 3 notes",
  "original_filename": "unit3.pdf", "file_size_bytes": 1048576, "page_count": 24,
  "word_count": 8200, "status": "ready", "processing_stage": null,
  "error_code": null, "error_message": null, "chunk_count": 61,
  "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
  "created_at": "...", "processed_at": "..." }

// Source (SourceOut)
{ "label": "S1", "chunk_id": "uuid|null", "material_id": "uuid|null",
  "material_title": "Unit 3 notes", "page_start": 4, "page_end": 5,
  "snippet": "Deadlock occurs when ...", "score": 0.71, "cited": true }
```

## 4. Authorisation summary

| Resource | Rule |
|---|---|
| Course and children (topics, materials, chunks, quizzes, plans) | Active enrollment in the course |
| Conversations, messages, attempts, events, mastery, recommendations, plans, tasks | Enrollment **and** `user_id == current_user.id` |
| `/ml/models*` | jwt mode: role `admin` -> else 403. single-user mode: allowed |
| `/auth/*` (Phase 8) | Public (rate-limited) except `logout`/`me` |

## 5. Endpoint catalogue

Legend: **Auth** = authenticated user required. **Own** = ownership check performed. Codes after `->` are success codes. Request bodies are JSON unless noted.

### 5.1 System and user (SYS)

| ID | Method | Path | Purpose | Auth | Success | Notable errors |
|---|---|---|---|---|---|---|
| SYS-1 | GET | `/health` | Liveness + dependency status. Body: `{status:"ok|degraded", version, db, vector_store, embedder, llm_configured}` | no | 200 (503 if DB down) | |
| SYS-2 | GET | `/users/me` | Current user `{id,email,display_name,role}` | yes | 200 | 401 |

Phase 8 (documented, **not built in MVP**): `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`. See `07` section 5.

### 5.2 Courses (CRS)

| ID | Method | Path | Purpose | Success | Errors |
|---|---|---|---|---|---|
| CRS-1 | POST | `/courses` | Create course (+ owner enrollment + `General` topic). Body: `{title (1-200, req), code?, description?, target_date?}` | 201 CourseOut | 409 `duplicate_course`, 422 |
| CRS-2 | GET | `/courses` | List own courses. Query: `status`, `limit`, `offset` | 200 page | |
| CRS-3 | GET | `/courses/{course_id}` | Read | 200 | 404 |
| CRS-4 | PATCH | `/courses/{course_id}` | Update `title, code, description, target_date, status` | 200 | 404, 409, 422 |
| CRS-5 | DELETE | `/courses/{course_id}` | Delete course and everything beneath, files and index | 204 | 404 |
| CRS-6 | GET | `/courses/{course_id}/progress` | `{ topics_total, topics_mastered, topics_unassessed, materials_ready, materials_total, tasks_completed, tasks_total, overall_percent }` (formula in `06` section 9) | 200 | 404 |

### 5.3 Topics (TOP)

| ID | Method | Path | Purpose | Success | Errors |
|---|---|---|---|---|---|
| TOP-1 | POST | `/courses/{course_id}/topics` | Create. Body `{title (1-200), description?, parent_topic_id?, position?}` | 201 | 404 (course/parent), 409 `duplicate_topic`, 422 |
| TOP-2 | GET | `/courses/{course_id}/topics` | List flat, or nested with `?tree=true` | 200 `{items:[...]}` (not paginated, max 500 topics per course) | 404 |
| TOP-3 | GET | `/topics/{topic_id}` | Read (+ prerequisites) | 200 | 404 |
| TOP-4 | PATCH | `/topics/{topic_id}` | Update `title, description, parent_topic_id, position` | 200 | 404, 409 `topic_cycle` / `duplicate_topic`, 422 |
| TOP-5 | DELETE | `/topics/{topic_id}?cascade=false` | Delete. Without `cascade=true` fails if topic has children or materials | 204 | 404, 409 `topic_not_empty`, 409 `default_topic_protected` |
| TOP-6 | PUT | `/topics/{topic_id}/prerequisites` | Replace prerequisite set. Body `{prerequisite_topic_ids:[uuid]}` (max 10) | 200 TopicOut | 404, 409 `prerequisite_cycle`, 422 `cross_course_prerequisite` |

### 5.4 Materials (MAT)

| ID | Method | Path | Purpose | Success | Errors |
|---|---|---|---|---|---|
| MAT-1 | POST | `/courses/{course_id}/materials` | Upload. `multipart/form-data`: `file` (required, PDF), `topic_id` (optional; default = course `General` topic), `title` (optional, 1-255) | 202 MaterialOut (`status=uploaded`) | 404, 409 `duplicate_material`, 413 `file_too_large`, 415 `invalid_file_type`, 422 `pdf_encrypted` / `pdf_corrupt` / `pdf_too_many_pages` |
| MAT-2 | GET | `/courses/{course_id}/materials` | List. Query `topic_id`, `status`, `limit`, `offset` | 200 page | 404 |
| MAT-3 | GET | `/materials/{material_id}` | Read (poll for status). Emits `material_viewed` event only when `?track=true` | 200 | 404 |
| MAT-4 | PATCH | `/materials/{material_id}` | Update `title`, `topic_id` (same course) | 200 | 404, 409 `material_busy` (if `processing`), 422 |
| MAT-5 | DELETE | `/materials/{material_id}` | Delete file, chunks, vectors | 204 | 404 |
| MAT-6 | POST | `/materials/{material_id}/reprocess` | Re-run ingestion for `failed` (or `ready` to re-embed) | 202 | 404, 409 `material_busy` |
| MAT-7 | GET | `/materials/{material_id}/file` | Download original PDF (`Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`) | 200 | 404 |
| MAT-8 | GET | `/materials/{material_id}/chunks` | Inspect chunks `{items:[{id,chunk_index,page_start,page_end,word_count,content}]}` (paginated) | 200 | 404 |

Upload validation order (first failure wins): authorisation -> filename sanitisation -> declared size/`Content-Length` -> streamed size cap -> extension `.pdf` (case-insensitive) -> magic bytes `%PDF-` -> SHA-256 duplicate check -> PyMuPDF open test in subprocess (encrypted, corrupt, page count).

Material error code -> user message map (frontend uses `error_code`): `no_extractable_text` "No readable text found (scanned PDF?)", `pdf_encrypted`, `pdf_corrupt`, `pdf_too_many_pages`, `extraction_timeout`, `embedding_unavailable`, `index_write_failed`, `internal_error`.

### 5.5 Study Partner (SP)

| ID | Method | Path | Purpose | Success | Errors |
|---|---|---|---|---|---|
| SP-1 | POST | `/courses/{course_id}/conversations` | Create. Body `{title?, topic_id?}` | 201 | 404, 422 |
| SP-2 | GET | `/courses/{course_id}/conversations` | List own conversations (latest first) | 200 page | 404 |
| SP-3 | GET | `/conversations/{conversation_id}` | Conversation with messages (paginated, oldest first) and their sources | 200 | 404 |
| SP-4 | PATCH | `/conversations/{conversation_id}` | Rename `{title}` | 200 | 404, 422 |
| SP-5 | DELETE | `/conversations/{conversation_id}` | Delete | 204 | 404 |
| SP-6 | POST | `/conversations/{conversation_id}/messages` | Ask / summarise / explain (synchronous, up to `LLM_TIMEOUT_SECONDS`) | 201 | 404, 409 `no_ready_material`, 422, 429, 502 `llm_unavailable` / `llm_invalid_output`, 503 `llm_not_configured` / `index_unavailable` |

SP-6 request:
```json
{
  "content": "What are the four conditions for deadlock?",
  "mode": "qa",                       // qa | summarize | explain   (default qa)
  "topic_id": null,                   // optional narrower scope than the conversation
  "material_ids": [],                 // optional; each must be ready and in the course
  "allow_general_knowledge": false    // default false
}
```
Validation: `content` 1-4000 chars (trimmed, control characters stripped); `summarize` requires `topic_id` or exactly one `material_ids`; `material_ids` max 10.

SP-6 response (201):
```json
{
  "user_message": { "id": "uuid", "role": "user", "content": "...", "mode": "qa", "created_at": "..." },
  "assistant_message": {
    "id": "uuid", "role": "assistant", "content": "Deadlock requires ... [S1][S3]",
    "grounded": true, "status": "completed", "created_at": "...",
    "sources": [ { "label": "S1", "material_title": "Unit 3 notes", "page_start": 4, "page_end": 5,
                   "snippet": "...", "score": 0.71, "cited": true, "chunk_id": "uuid", "material_id": "uuid" } ]
  }
}
```
Not-covered response: `assistant_message.grounded=false`, `sources=[]`, content states the materials do not cover the question; **HTTP 201** (it is a valid outcome, not an error).
LLM failure: user message persisted with `status=failed`; error 502 returned; **no** assistant message stored.

### 5.6 Quizzes (QZ)

| ID | Method | Path | Purpose | Success | Errors |
|---|---|---|---|---|---|
| QZ-1 | POST | `/courses/{course_id}/quizzes` | Start generation. Body `{topic_id?, material_ids?, num_questions (1-20, default 5), difficulty ("easy|medium|hard|mixed", default "mixed"), title?}` | 202 QuizOut (`status=generating`) | 404, 409 `no_ready_material`, 422, 429, 503 `llm_not_configured` |
| QZ-2 | GET | `/courses/{course_id}/quizzes` | List own quizzes. Query `topic_id`, `status` | 200 page | 404 |
| QZ-3 | GET | `/quizzes/{quiz_id}` | Quiz with questions **without** `correct_index`/`explanation`; while `generating` returns no questions | 200 | 404 |
| QZ-4 | DELETE | `/quizzes/{quiz_id}` | Delete quiz, questions, attempts | 204 | 404 |
| QZ-5 | POST | `/quizzes/{quiz_id}/attempts` | Start attempt (no body) | 201 `{id, quiz_id, status:"in_progress", started_at, max_score}` | 404, 409 `quiz_not_ready`, 409 `attempt_in_progress` (details `{attempt_id}`) |
| QZ-6 | GET | `/quizzes/{quiz_id}/attempts` | List own attempts for quiz | 200 page | 404 |
| QZ-7 | GET | `/attempts/{attempt_id}` | In progress: no answers revealed. Submitted: full graded result (same as QZ-8 response) | 200 | 404 |
| QZ-8 | POST | `/attempts/{attempt_id}/submit` | Submit and grade | 200 | 404, 409 `attempt_already_submitted`, 422 `invalid_answers` |

QZ-3 question item: `{ "id","position","question_text","options":["...","...","...","..."],"difficulty","topic_id" }`.

QZ-8 request:
```json
{ "answers": [ { "question_id": "uuid", "selected_index": 2, "time_taken_seconds": 18 },
               { "question_id": "uuid", "selected_index": null } ] }
```
Validation: every `question_id` belongs to the attempt's quiz; no duplicates; `selected_index` null or 0-3; `time_taken_seconds` 0-3600 optional; unanswered questions are treated as skipped (incorrect); at most `max_score` answers.

QZ-8 response:
```json
{
  "attempt_id": "uuid", "status": "submitted", "score": 4, "max_score": 5, "percentage": 80.0,
  "duration_seconds": 212,
  "results": [ { "question_id": "uuid", "question_text": "...", "options": ["..."],
                 "selected_index": 2, "correct_index": 1, "is_correct": false,
                 "explanation": "...", "topic_id": "uuid", "source_chunk_ids": ["uuid"] } ],
  "topic_breakdown": [ { "topic_id": "uuid", "topic_title": "Deadlocks", "correct": 1, "total": 2 } ],
  "mastery_update": [ { "topic_id": "uuid", "before": 0.50, "after": 0.58, "confidence": 0.31,
                        "estimator": "baseline_beta_decay_v1" } ]
}
```

### 5.7 Analytics (AN)

| ID | Method | Path | Purpose | Success |
|---|---|---|---|---|
| AN-1 | GET | `/courses/{course_id}/analytics/overview` | `{ attempts_total, questions_answered, overall_accuracy, last_activity_at, weak_topics:[{topic_id,title,mastery}], streak_days }` | 200 |
| AN-2 | GET | `/courses/{course_id}/analytics/topics` | Per-topic `{topic_id, title, mastery_score, confidence, attempts_count, correct_count, last_attempt_at, status:"weak|developing|strong|unassessed", estimator, model_version?}` | 200 |
| AN-3 | GET | `/courses/{course_id}/analytics/history` | Accuracy and baseline-mastery over time. Query `topic_id?`, `from?`, `to?`; returns `{points:[{attempt_id, submitted_at, topic_id, accuracy, mastery_after}]}` (max 500 points) | 200 |
| AN-4 | GET | `/courses/{course_id}/analytics/activity` | Daily counts of events by type for `from`..`to` (default last 30 days, max 180) | 200 |
| AN-5 | POST | `/courses/{course_id}/analytics/recompute` | Recompute mastery for all topics from stored attempts (maintenance; idempotent) | 200 `{recomputed: n}` |

Status classification: `unassessed` if `attempts_count=0`; `weak` if `mastery < MASTERY_WEAK_THRESHOLD`; `strong` if `mastery >= 0.80`; else `developing`. Thresholds come from settings (`MASTERY_WEAK_THRESHOLD`, `MASTERY_STRONG_THRESHOLD`).

### 5.8 Recommendations (REC)

| ID | Method | Path | Purpose | Success | Errors |
|---|---|---|---|---|---|
| REC-1 | GET | `/courses/{course_id}/recommendations?status=active` | List latest batch ordered by `rank` | 200 `{items:[RecommendationOut]}` | 404 |
| REC-2 | POST | `/courses/{course_id}/recommendations/refresh` | Recompute from current mastery; supersedes previous active batch | 201 `{batch_id, items:[...]}` | 404 |
| REC-3 | PATCH | `/recommendations/{recommendation_id}` | Body `{status: "dismissed|completed"}` | 200 | 404, 409 `recommendation_not_active`, 422 |

RecommendationOut: `{ id, topic_id, topic_title, material_id?, material_title?, rec_type, rank, priority_score, reason_codes:[...], explanation, status, generated_at, score_components:{...} }`.

### 5.9 Study plans and tasks (PLN)

| ID | Method | Path | Purpose | Success | Errors |
|---|---|---|---|---|---|
| PLN-1 | POST | `/courses/{course_id}/study-plans` | Generate plan. Body `{title?, start_date, end_date, daily_minutes (15-480), study_weekdays [0-6] (0=Mon), topic_ids?, topic_priorities? ({topic_id: 1..3}), topic_difficulties? ({topic_id: easy|medium|hard}), exam_date? (YYYY-MM-DD), use_llm_wording (default false), today (YYYY-MM-DD, client local date)}` | 201 PlanOut with tasks | 404, 409 `active_plan_exists` (details `{plan_id}`), 422 `invalid_window` / `invalid_exam_date` / `no_study_days`, 409 `nothing_to_plan` |
| PLN-2 | GET | `/courses/{course_id}/study-plans` | List own plans | 200 page | 404 |
| PLN-3 | GET | `/study-plans/{plan_id}` | Plan + tasks (ordered by date, position) + `progress{completed,total}` | 200 | 404 |
| PLN-4 | PATCH | `/study-plans/{plan_id}` | Update `title`, `status` (`archived|completed`) | 200 | 404, 422 |
| PLN-5 | DELETE | `/study-plans/{plan_id}` | Delete plan and tasks | 204 | 404 |
| PLN-6 | POST | `/study-plans/{plan_id}/adjust` | Re-plan **pending** tasks from `today` (body `{today}`) using fresh mastery/recommendations; completed tasks untouched | 200 PlanOut | 404, 409 `plan_not_active` |
| PLN-7 | POST | `/study-plans/{plan_id}/tasks` | Add manual task `{topic_id, title, task_type, due_date, estimated_minutes, description?, material_id?}` (`due_date` inside window) | 201 | 404, 422 |
| PLN-8 | PATCH | `/study-tasks/{task_id}` | Update `status`, `due_date`, `title`, `description`, `estimated_minutes`. Completing writes `study_task_completed` event | 200 | 404, 422 |
| PLN-9 | DELETE | `/study-tasks/{task_id}` | Delete task | 204 | 404 |

### 5.10 ML registry (read-only) (ML)

| ID | Method | Path | Purpose | Success |
|---|---|---|---|---|
| ML-1 | GET | `/ml/models` | List registered versions with algorithm, dataset_source, metrics, baseline_metrics, `is_active` | 200 page |
| ML-2 | GET | `/ml/models/active` | Active version or `{ "active": null, "fallback_estimator": "baseline_beta_decay_v1" }` | 200 |

Training and promotion are **CLI-only** (`python -m app.ml.train`); intentionally not exposed over HTTP.

## 6. Route inventory (for the contract test)

Total MVP routes: SYS 2, CRS 6, TOP 6, MAT 8, SP 6, QZ 8, AN 5, REC 3, PLN 9, ML 2 = **55**.

## 7. Cross-endpoint validation and behaviour rules

1. Request bodies use Pydantic models with `extra="forbid"`; strings are stripped; max lengths as stated.
2. Path UUIDs that are not valid UUIDs -> 422 (not 404).
3. All list endpoints accept `limit`/`offset` unless stated otherwise.
4. Responses never include: `storage_path`, `password_hash`, `correct_index`/`explanation` (before submit), prompts, API keys, stack traces.
5. State machines: material (`uploaded -> processing -> ready|failed`, `* -> deleting`), quiz (`generating -> ready|failed`), attempt (`in_progress -> submitted`), plan (`active -> completed|archived`), recommendation (`active -> dismissed|completed|superseded`). Illegal transitions -> 409.
6. Side effects write `learning_events` in the same transaction as the primary change.
7. CORS: only `CORS_ORIGINS`; methods `GET, POST, PATCH, PUT, DELETE, OPTIONS`; headers `Authorization, Content-Type`; `allow_credentials` true only in jwt mode with cookie refresh.
8. Versioning: breaking changes require `/api/v2`; additive changes (new optional fields/endpoints) are allowed in `v1`.

## 8. React-readiness checklist
- Every response is a plain JSON object with stable field names; no HTML fragments.
- Enumerations are strings listed in `03` section 4 and exposed in OpenAPI.
- Error codes are stable machine strings; messages are for display only.
- No endpoint depends on server-side session state in MVP; jwt mode uses bearer access tokens held in memory plus an httpOnly refresh cookie.

## 9. Acceptance criteria for this document
- `tests/api/test_contract.py` asserts the app's route set equals the 55 routes above.
- Every endpoint has at least one happy-path and one authorisation (cross-user 404) test.
- Swagger UI renders examples for all request bodies.

## 10. Multi-User BYOK Groq Key Endpoints (`/api/v1/users/me/llm-key`)

| Method | Path | Purpose | Success | Errors |
|---|---|---|---|---|
| GET | `/users/me/llm-key` | Safe BYOK metadata `{configured, provider, key_hint, updated_at}` | 200 | 401 |
| PUT | `/users/me/llm-key` | Encrypt (Fernet) and store/replace user's Groq API key `{api_key}` | 200 | 401, 422, 503 |
| POST | `/users/me/llm-key/test` | Test candidate `{api_key?}` or stored key against Groq `/models` | 200 `{valid, provider, message}` | 401, 422 |
| DELETE | `/users/me/llm-key` | Delete the authenticated user's stored Groq API key | 204 | 401 |
