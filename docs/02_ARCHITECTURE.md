# 02 - System Design, Software Architecture and Technology Decisions

| | |
|---|---|
| **Status** | Specification v1.0 (5 Dec 2026) |
| **Covers** | System design, software architecture, technology stack and decisions, repository structure, module boundaries |
| **Responsibility split** | *System design* (sections 3-4) = runtime topology, data flow, deployment. *Software architecture* (sections 5-9) = code structure, layering, dependency rules. |
| **Related** | Data: `03`. Contract: `04`. AI/RAG/agents: `05`. ML: `06`. Security: `07`. |

---

## 1. Purpose and scope

Define how IntelliLearn is structured so that an autonomous coding agent can implement it without making architectural assumptions. The system is a **modular monolith**: one deployable Python process plus PostgreSQL, with strict internal module boundaries so any module can later be extracted or replaced.

## 2. Architectural drivers

| Driver | Consequence |
|---|---|
| Deadline 21 Dec 2026 with exams | Fewest moving parts: one process, no queue broker, no microservices |
| Genuine, evaluable ML | ML is an isolated package with offline training and a registry; app only consumes predictions |
| Future React migration | Backend exposes only a versioned REST/OpenAPI contract; no server-rendered HTML |
| Multi-user later | `user_id` ownership everywhere from day one; one auth dependency to swap |
| Untrusted PDFs and LLM output | Validation boundaries at every ingress; LLM output never mutates state unvalidated |
| 16 GB RAM / CPU-first laptop | MiniLM-class embeddings, FAISS in-process, no local LLM requirement |

## 3. System design

### 3.1 Runtime topology

```mermaid
flowchart LR
  subgraph Browser
    FE[Vanilla JS SPA<br/>HTML + CSS + ES modules]
  end
  subgraph "Single FastAPI process (1 worker)"
    API[REST API /api/v1]
    SVC[Domain services]
    BG[Background tasks<br/>ingestion, quiz generation]
    EMB[Embedding model<br/>sentence-transformers, CPU]
    VS[FAISS indexes<br/>one per course, in memory]
    MLP[ML predictor<br/>joblib artefact]
  end
  PG[(PostgreSQL)]
  FS[(data/ uploads, indexes, models, reports)]
  LLM[[Cloud LLM API]]
  FE -- HTTPS/JSON --> API
  API --> SVC
  SVC --> PG
  SVC --> VS
  SVC --> MLP
  BG --> EMB
  BG --> VS
  BG --> FS
  SVC -- provider abstraction --> LLM
  CLI[Offline CLI: ml train / reindex / eval] --> PG
  CLI --> FS
```

Key facts:
- **One uvicorn worker.** FAISS indexes and the embedding model live in process memory. Multi-worker deployment requires moving vectors to pgvector or a vector service (see section 10, "Scaling notes").
- **Background work** uses FastAPI `BackgroundTasks` plus a DB-persisted status. A startup sweep re-queues rows stuck in `processing`. No Celery/Redis in MVP.
- **Training is offline** (CLI), never an HTTP endpoint.
- **Frontend** is static files; in dev `SERVE_FRONTEND=true` mounts `./frontend` at `/`. CORS is still configured so a separate static server (or React dev server) works.

### 3.2 Main data flows

**Ingestion**
```mermaid
sequenceDiagram
  participant FE
  participant API
  participant DB as PostgreSQL
  participant FS as data/uploads
  participant BG as Ingestion task
  participant VS as FAISS
  FE->>API: POST multipart PDF
  API->>API: validate (ext, MIME, magic bytes, size, sha256)
  API->>FS: store as <uuid>.pdf
  API->>DB: material(status=uploaded)
  API-->>FE: 202 + material
  API->>BG: schedule(material_id)
  BG->>DB: status=processing(stage=extracting)
  BG->>BG: PyMuPDF extract (subprocess, timeout) + clean
  BG->>BG: chunk (page-aware)
  BG->>DB: insert chunks (vector_id identity)
  BG->>BG: embed (batch)
  BG->>VS: add_with_ids + persist (atomic replace)
  BG->>DB: status=ready, counts
```
Failure at any stage: roll back chunk rows for that material, remove its vectors if added, set `status=failed` with `error_code`.

**Quiz submission** (deterministic path, no LLM)
```mermaid
sequenceDiagram
  FE->>API: POST /attempts/{id}/submit
  API->>DB: load attempt, questions (ownership check)
  API->>API: score (selected == correct)
  API->>DB: attempt_answers, attempt.score, learning_events
  API->>API: mastery.recompute(user, topics)
  API->>DB: topic_mastery upsert (+ ml_predictions if ML active)
  API-->>FE: graded result + updated mastery
```

## 4. Deployment view (MVP)

Local development only: Windows 10/11 laptop, Python 3.12, PostgreSQL 15+ installed natively (Docker is not the development database path), `uvicorn app.main:app --host 127.0.0.1 --port 8000`. Public deployment is out of scope; if later undertaken, put TLS and a reverse proxy in front, switch to `AUTH_MODE=jwt`, set `ENVIRONMENT=production` (the app **refuses to start** in `single_user` mode with `production`).

## 5. Technology stack and decisions

| # | Area | Decision | Rationale / alternatives rejected |
|---|---|---|---|
| T-1 | Language | Python 3.12 | Student-selected interpreter. Verify compatible Windows wheels for `torch`, `faiss-cpu`, and the pinned scientific stack before implementation; do not silently switch interpreter. |
| T-2 | Web framework | FastAPI + Uvicorn | Mandated; OpenAPI for React later |
| T-3 | Concurrency model | **Synchronous** SQLAlchemy 2.0 + psycopg 3, endpoints declared with `def` (run in threadpool) | CPU-bound embedding/FAISS and sync SDKs make `async def` add complexity without benefit at single-user scale. Revisit only if profiling demands it |
| T-4 | ORM / migrations | SQLAlchemy 2.0 (typed `Mapped[]`), Alembic | Mandated; migrations are the only way schema changes |
| T-5 | Validation | Pydantic v2 schemas separate from ORM models | Prevents mass-assignment; stable API contract |
| T-6 | DB | PostgreSQL 15+, UUID PKs (`gen_random_uuid()`), JSONB, `TEXT[]/UUID[]` | Mandated; tests also run on PostgreSQL (not SQLite) because of JSONB/ARRAY/partial indexes |
| T-7 | PDF | PyMuPDF (`pymupdf`), run in a **subprocess with timeout** | Mandated; C library parsing untrusted input is isolated |
| T-8 | Embeddings | `sentence-transformers/all-MiniLM-L6-v2` (384-d, CPU-friendly, 256-token window) behind an `Embedder` interface | Small and fast on i5-12450H; model name stored on every chunk so a model change is detectable and triggers reindex. Alternative `BAAI/bge-small-en-v1.5` evaluated later via retrieval gold set |
| T-9 | Vector index | FAISS `IndexIDMap2(IndexFlatIP)` over L2-normalised vectors (cosine), **one index file per course** | Exact search is instant at this scale (<100k chunks); `IDMap2` allows `remove_ids`; per-course files make course-scoped retrieval and course deletion trivial. Behind a `VectorStore` interface so pgvector can replace it |
| T-10 | LLM | `LLMProvider` protocol with `generate_text`, `generate_structured`; adapters for providers; `FakeLLMProvider` for tests | Provider and cost **not decided** (D-01) |
| T-11 | ML | scikit-learn `Pipeline`s, joblib artefacts, pandas for feature tables | Mandated |
| T-12 | Task execution | FastAPI `BackgroundTasks` + persisted status + startup sweep | No broker needed for single-process MVP |
| T-13 | HTTP client | `httpx` with timeouts, `tenacity` retry for LLM calls | Explicit timeouts and bounded retries |
| T-14 | Config | `pydantic-settings` reading `.env` | Typed, validated at startup |
| T-15 | Logging | `structlog` JSON logs with redaction processor and `request_id` | No secrets / document text in logs |
| T-16 | Rate limiting | `slowapi` on LLM-backed endpoints | Cost and abuse control |
| T-17 | Tests | pytest, pytest-cov, `httpx` TestClient, factory fixtures | Mandated |
| T-18 | Quality | ruff (lint+format), mypy on `core`, `rag`, `ml`, `ai`; pre-commit; `pip-audit`; `gitleaks` | See `10` |
| T-19 | Frontend | HTML5, CSS3, ES modules, no build step, no frameworks, hand-written SVG charts | Mandated: no React/Next/Bootstrap/Tailwind initially |
| T-20 | Auth | `get_current_user` dependency with two modes: `single_user` (MVP) and `jwt` (Phase 8, argon2id + PyJWT) | Single swap point |

### 5.1 Python dependencies (authoritative list; pin exact versions at first install and commit `requirements.txt`)

```
# backend/requirements.txt  (runtime)
fastapi, uvicorn[standard], pydantic>=2, pydantic-settings, python-multipart
sqlalchemy>=2.0, alembic, psycopg[binary]>=3
pymupdf
numpy, faiss-cpu, sentence-transformers   # install CPU torch first (see 10)
scikit-learn, pandas, joblib
httpx, tenacity, slowapi, structlog
# provider SDK: install only the one chosen in D-01 (google-genai | openai | anthropic)
# Phase 8: argon2-cffi, pyjwt
# backend/requirements-dev.txt
pytest, pytest-cov, ruff, mypy, pre-commit, pip-audit, pytest-timeout
```
Pinning rule: versions are chosen at first successful install on the reference machine (not guessed here), then frozen. Verify `faiss-cpu` and `torch` wheels exist for the chosen Python version before starting Phase 2.

## 6. Repository structure (authoritative)

```
intellilearn/
  README.md
  .env.example
  .gitignore
  docs/                         # this package
  backend/
    alembic.ini
    alembic/
      env.py
      versions/
    requirements.txt
    requirements-dev.txt
    app/
      main.py                   # app factory, router mounting, lifespan (startup sweep, index load)
      core/
        config.py               # Settings (pydantic-settings)
        db.py                   # engine, SessionLocal, get_db dependency, Base
        errors.py               # AppError hierarchy + exception handlers (error envelope)
        logging.py              # structlog setup + redaction
        security.py             # get_current_user, password hashing (Phase 8), rate-limit setup
        pagination.py
        events.py               # record_event(...) helper -> learning_events
        enums.py                # all string enums used in schemas/models (single source)
      modules/                  # DOMAIN modules; each: models.py schemas.py service.py router.py
        users/
        courses/                # courses + enrollments
        topics/                 # topics + prerequisites
        materials/              # materials + ingestion workflow trigger
        study_partner/          # conversations, messages, message_sources
        quizzes/                # quizzes, questions, attempts, answers, grading
        analytics/              # learning_events reads, topic_mastery, baseline estimator
        recommendations/
        planner/                # study_plans, study_tasks, scheduler
        ml_registry/            # ml_model_versions, ml_predictions (read API + write helpers)
      ai/                       # PLATFORM: LLM + prompts + workflows
        llm/
          base.py               # LLMProvider protocol, LLMResult, errors
          providers/            # one file per real provider + fake.py
          structured.py         # JSON-schema output parsing + repair policy
        prompts/                # versioned prompt templates (*.md/*.j2 + loader)
        workflows/              # StudyPartnerWorkflow, QuizGenerationWorkflow, PlanWordingWorkflow
        validators/             # quiz_validator.py, answer_validator.py, plan_wording_validator.py
      rag/                      # PLATFORM: retrieval stack
        extraction.py           # PyMuPDF wrapper + subprocess runner
        cleaning.py
        chunking.py
        embedder.py             # Embedder protocol + SentenceTransformerEmbedder
        vector_store.py         # VectorStore protocol + FaissVectorStore
        retriever.py
        ingestion.py            # IngestionWorkflow (orchestrates the above)
        reindex.py              # CLI: python -m app.rag.reindex
      ml/                       # PLATFORM: ML engine (no FastAPI imports)
        features.py             # leakage-safe feature builder
        datasets.py             # loaders: app data, public dataset, synthetic simulator
        train.py                # CLI: python -m app.ml.train
        evaluate.py             # metrics, calibration, comparison report
        registry.py             # save/load artefacts, promotion rule
        predictor.py            # runtime inference + fallback to baseline
        baseline.py             # beta-decay estimator (pure functions)
    tests/
      unit/  integration/  api/  security/  ml/  fixtures/
  frontend/
    index.html
    css/ (tokens.css base.css components.css pages.css)
    js/
      config.js api.js state.js router.js charts.js sanitize.js
      pages/ (courses.js course-overview.js materials.js study-partner.js quizzes.js analytics.js plan.js)
      ui/ (toast.js modal.js form.js)
  scripts/
    check_index.py  calibrate_retrieval.py  seed_demo.py  demo_script.md
  data/                         # git-ignored: uploads/ indexes/ models/ reports/
```

No empty placeholder modules: a directory is created only in the phase that fills it. The `meetings` module does **not** exist until Phase 10.

## 7. Layering and dependency rules

```mermaid
flowchart TD
  R[router.py<br/>HTTP only] --> S[service.py<br/>business rules, transactions]
  S --> M[models.py<br/>SQLAlchemy]
  S --> P[Platform packages<br/>ai / rag / ml]
  S --> E[core.events / core.errors]
  P -.never imports.-> R
  P -.never imports.-> S
```

Rules (enforced by `tests/unit/test_layering.py` scanning imports):
1. **Routers** parse/validate input (Pydantic), call exactly one service method, map result to a response schema. No SQL, no business rules.
2. **Services** own transactions and authorisation checks (`get_owned_course(user, course_id)` etc. live in the owning module's service and are reused by others).
3. A module may call another module **only through its service functions**, never its models directly, with one exception: `analytics` and `ml.features` perform read-only queries across tables.
4. **Platform packages** (`ai`, `rag`, `ml`) are framework-agnostic: they take plain data and interfaces; they never import routers, services or FastAPI. Services inject them.
5. **Single source of truth for business logic:** scoring lives only in `quizzes/service.py::grade_attempt`; mastery only in `analytics/service.py` + `ml/baseline.py`/`ml/predictor.py`; ranking only in `recommendations/service.py`; scheduling only in `planner/scheduler.py`.
6. **LLM outputs** pass through `ai/validators/*` before any service persists them (see `05`).
7. **Events:** every state-changing user action calls `core.events.record_event` inside the same transaction.
8. **Errors:** services raise `AppError` subclasses (`NotFound`, `Conflict`, `ValidationFailed`, `UpstreamError`...); only `core/errors.py` maps them to HTTP.

## 8. Cross-cutting design

| Concern | Design |
|---|---|
| Transactions | One `Session` per request (dependency). Services commit once at the end of a use case. Background tasks create their own session via `SessionLocal()` context manager |
| Idempotency | Ingestion and quiz generation are re-runnable by `material_id`/`quiz_id`; state machine prevents double processing (`UPDATE ... WHERE status='uploaded'` claim) |
| Error envelope | `{"error": {"code": str, "message": str, "details": object|null, "request_id": str}}` for **all** errors including Pydantic validation (422) |
| Pagination | `limit` (1-100, default 20) and `offset`; response `{items, total, limit, offset}` |
| Time | All timestamps `TIMESTAMPTZ` in UTC, ISO-8601 in JSON; dates (`DATE`) for plan deadlines are interpreted in the user's local date supplied by the client in requests (no server timezone assumptions) |
| IDs | UUIDv4 strings; never sequential in URLs |
| Config | Only via `Settings`; no `os.environ` reads elsewhere |
| Observability | `request_id` middleware, structured logs, `/api/v1/health` (db, vector store, embedder, llm configured flag) |
| Startup (lifespan) | Validate settings -> refuse unsafe auth/env combination -> check DB -> load/verify FAISS indexes against DB counts (log mismatches) -> sweep stuck materials/quizzes -> warm embedder lazily |

## 9. Module boundaries and interfaces (summary)

| Module | Owns tables | Public service interface (examples) | Depends on |
|---|---|---|---|
| users | users | `get_current_user`, `ensure_single_user` | core |
| courses | courses, enrollments | `create_course`, `get_owned_course`, `delete_course` (calls materials+rag cleanup) | users, materials(cleanup), rag |
| topics | topics, topic_prerequisites | `create_topic`, `move_topic`, `set_prerequisites`, `get_owned_topic` | courses |
| materials | materials, document_chunks | `register_upload`, `get_owned_material`, `delete_material`, `reprocess` | courses, topics, rag |
| study_partner | conversations, messages, message_sources | `ask(conversation, request)` | materials, rag, ai, events |
| quizzes | quizzes, questions, quiz_attempts, attempt_answers | `generate_quiz`, `start_attempt`, `grade_attempt` | materials, topics, rag, ai, analytics, events |
| analytics | learning_events (read), topic_mastery | `recompute_mastery`, `get_topic_summary`, `get_history` | ml (predictor/baseline) |
| recommendations | recommendations | `refresh`, `update_status` | analytics, topics, materials |
| planner | study_plans, study_tasks | `create_plan`, `adjust_plan`, `complete_task` | recommendations, analytics, ai(optional wording) |
| ml_registry | ml_model_versions, ml_predictions | `list_models`, `get_active`, `log_prediction` | ml |

## 10. Scaling and evolution notes (design-for, do not build)

- **Multi-user:** already isolated by `user_id`; add `AUTH_MODE=jwt` (Phase 8). Per-user index directories already used.
- **Vectors:** swap `FaissVectorStore` for `PgVectorStore` by implementing `VectorStore`; chunk table already has all needed fields. Required before multi-worker or multi-instance deployment.
- **Background jobs:** replace `BackgroundTasks` with a queue only if ingestion latency or restarts become a demonstrated problem.
- **React:** consume the same OpenAPI; generate a typed client from `/openapi.json`. No backend change expected (criteria in `09` section 8).
- **Agents:** workflows in `ai/workflows` already have explicit step interfaces so a tool-calling agent can reuse them (see `05` section 9).

## 11. Failure modes of the architecture itself

| Risk | Mitigation |
|---|---|
| FAISS file and DB diverge after crash | Write order (DB first as `processing`, vectors, then `ready`), atomic file replace, `check_index.py`, `reindex` rebuilds from DB text |
| In-process model load blocks startup | Lazy singleton with lock; health reports `embedder: loading` |
| Single worker bottleneck during ingestion | Ingestion runs in a worker thread; embeddings batched; API remains responsive; accepted limitation |
| Long LLM calls tie up threads | Hard timeouts (`LLM_TIMEOUT_SECONDS`), bounded retries, rate limiting |
| Scope creep into agents/React/meetings | Priority tiers in `01` section 2.3; execution guardrails in `09` section 6 |

## 12. Acceptance criteria for this document
- Folder structure in section 6 is the structure created in Phase 1 (checked by task T-101).
- Every module in section 9 has a router prefix in `04` and tables in `03` (consistency review in `11`).
- `tests/unit/test_layering.py` passes.


---

## 13. Multi-User Evolution Architecture Map (Consolidated from `PRODUCT_ARCHITECTURE.md`)

The following summarizes the implemented multi-user evolution (Stages 1–9) built on top of the modular monolith baseline:

| Layer | Modules | Implemented Evolution Capability |
|---|---|---|
| **Core** | `app/core/{config,crypto,db,email,enums,errors,events,logging,pagination,security}.py` | `argon2id` + PyJWT + refresh/verification/reset token support; `Fernet` BYOK encryption (`crypto.py`); `ALLOWED_HOSTS` / `TrustedHostMiddleware`; SMTP + non-production local outbox (`email.py`). |
| **Users / Auth** | `app/modules/users/{models,schemas,service,byok,router}.py` | `email_verified`, `verified_at`, `RefreshToken` (rotation + family revocation), `AuthToken` (verification/reset), `UserLLMKey` (`user_llm_keys`), centralized `resolve_user_llm_provider`, and `/api/v1/auth/*` + `/api/v1/users/me/llm-key*` endpoints. |
| **Courses** | `app/modules/courses/{models,schemas,service,router}.py` | All queries and global planner/availability strictly scoped to authenticated owner (`404` on foreign resources). |
| **Topics** | `app/modules/topics/{models,schemas,service,router}.py` | Topic intelligence fields (`complexity`, `importance`, `estimated_minutes`, `confidence`, `classification_status`, `key_concepts`, `exam_evidence`, `source_pages`) + merge/review endpoints. |
| **Materials & RAG** | `app/modules/materials/*`, `app/rag/*` | Structure/heading extraction, automatic topic/subtopic classification, duplicate topic consolidation, material exam-evidence scoring, and optional web-search exam-evidence collector. |
| **Study Partner** | `app/modules/study_partner/*`, `app/ai/*` | `GroqProvider` + `FakeLLMProvider`, grounded Q&A, `MessageSource` citations, and topic study evidence tracking. |
| **Quizzes & Analytics** | `app/modules/quizzes/*`, `app/modules/analytics/*`, `app/ml/baseline.py` | MCQ generation, deterministic server grading, `TopicMastery`, `LearningEvent`, feeding mistakes and accuracy into recommendations & global planner. |
| **Recommendations** | `app/modules/recommendations/*` | 3-phase adaptive progression (Phase A onboarding, Phase B active evidence, Phase C progressive difficulty) with clear categories and explanations. |
| **Planner** | `app/modules/planner/*` | **User Availability** (recurring weekly rules + date-specific exceptions) and **Global Study Timetable / Sessions** (`start_time`, `end_time`, `session_type`, cross-subject scheduling, previewable "Adjust from today"). |
| **Frontend** | `frontend/{index.html,css/*,js/*}` | Auth-first vanilla ES modules SPA, Paper Light & Graphite Dark, in-memory JWT + silent refresh, Topic Intelligence UI, Recommendations, and responsive Global Timetable. |

### Architectural Invariants Preserved
1. **Modular monolith** with strict `router.py` → `service.py` → `models.py` separation; `app/ai/`, `app/rag/`, `app/ml/` remain framework-agnostic.
2. **PostgreSQL 15+** with Alembic migrations only (no SQLite, no schema drift).
3. **Vanilla HTML5 / CSS3 / ES Modules** with strict CSP (zero `.innerHTML`, zero inline scripts/styles).
4. **404 on unauthorized/foreign resources** across all endpoints.
5. **No fabricated data:** all mastery, exam evidence, and recommendations trace back to persisted DB records or explicit external search citations.
