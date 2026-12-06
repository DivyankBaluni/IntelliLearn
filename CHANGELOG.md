# Changelog

All notable changes to IntelliLearn are documented in this file.

## [v0.1.0-mvp] - 2026-12-06

First verified IntelliLearn MVP release (single-user modular monolith, FastAPI + PostgreSQL 15+ + vanilla HTML/CSS/ES modules).

### Implemented
- **Workspace & Subject Management (`SYS-1..2`, `CRS-1..6`, `TOP-1..6`):**
  - Single-user bootstrap (`/api/v1/users/me`), system health (`/api/v1/health`), subject CRUD + progress summary, hierarchical topic tree, and DAG-validated topic prerequisites (`GET/PUT /topics/{topic_id}/prerequisites`).
- **PDF Ingestion & Hybrid RAG (`MAT-1..8`):**
  - Subprocess PDF extraction (`PyMuPDF`), cleaning, word-window chunking, `all-MiniLM-L6-v2` embeddings, and per-course `FAISS` vector indexes with SHA-256 deduplication, magic-byte/page-count/timeout guards, and `scripts/check_index.py`.
  - Hybrid dense + IDF-weighted lexical retrieval (`CourseRetriever`) for acronym and multi-concept queries.
- **Grounded AI Study Partner (`SP-1..6`):**
  - Groq provider (`openai/gpt-oss-120b` primary, `openai/gpt-oss-20b` fallback) + deterministic `FakeLLMProvider` for offline/CI tests.
  - Strict JSON Schema validation, bounded repair, prompt-injection XML escaping, comparison-table detection/repair, `[S#]` source citations, and `Not covered` / `allow_general_knowledge` fallback.
- **Quizzes, Baseline Mastery & Analytics (`QZ-1..8`, `AN-1..5`):**
  - Async grounded MCQ generation (`QuizGenerationWorkflow`), seeded option shuffling, answer-key hiding before submission, deterministic server-side grading, and append-only `learning_events`.
  - Recency-weighted decayed Beta posterior mastery estimator (`baseline_beta_decay_v1`), course overview, per-topic mastery classification, attempt history, and 14/30-day activity endpoints.
- **Recommendations, Study Planner & ML Registry (`REC-1..3`, `PLN-1..9`, `ML-1..2`):**
  - Deterministic mastery- and prerequisite-ranked recommendations with template explanations and dismiss/complete actions.
  - Rule-based prerequisite-aware study plan scheduler (`create`, `adjust` from today preserving completed tasks, manual task CRUD).
  - Read-only ML model registry endpoints (`GET /ml/models`, `GET /ml/models/active`) reporting the active model or `baseline_beta_decay_v1` fallback.
- **Frontend UI (`DESIGN_v2.0.md`):**
  - Paper (`#F7F5F1`) and Graphite (`#161618`) themes with pre-paint `theme-init.js`, left subject switcher, sticky topbar/breadcrumb, responsive `1280px` / `768px` / `390px` layouts, zero `.innerHTML` DOM rendering, and inline SVG analytics charts.
- **Verification & Hardening:**
  - 55-route OpenAPI contract test, AST module-layering test, security/isolation tests, and 21-table Alembic schema (`0001_initial`).

### Known Limitations
- Mastery scores are statistical estimates from a single user's quiz attempts and do not represent certified skill levels or prove learning improvement.
- `README.md` still retains an earlier pre-implementation status banner even though the MVP codebase and quick-start commands are complete.
- Automated `pytest` skips the `@pytest.mark.live` Groq smoke test by default unless `RUN_LIVE_LLM_TESTS=1` is set; live Groq end-to-end behavior was verified separately during MVP acceptance testing.

### Deferred (Not Implemented in `v0.1.0-mvp`)
- **T-207:** Study Partner `summarize` mode (hierarchical map-reduce document summarisation).
- **T-401–T-403:** Actual ML model training, evaluation report generation, and model promotion (gated on Decision D-05; `baseline_beta_decay_v1` remains active).
- **Multi-user authentication:** JWT auth, login/registration, and multi-user collaboration (`AUTH_MODE=jwt`, Phase 8+).
- **React migration:** Frontend remains vanilla HTML5, CSS3, and ES modules.
- **Lecture / meeting intelligence:** Audio/video transcription and lecture capture pipelines.
