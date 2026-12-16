# IntelliLearn — Product Architecture (Multi-User Evolution)

**Status:** Authoritative Architecture Map (Stage 0 Baseline → Stage 1–9 Evolution)
**Date:** 2026-12-08

---

## 1. Current Architecture Map (Baseline)

| Layer | Existing Modules | Current Capability | Evolution Needed |
|---|---|---|---|
| **Core** | `app/core/{config,db,enums,errors,events,logging,pagination,security}.py` | Settings, PostgreSQL sync SQLAlchemy 2.0, `AppError`, `structlog`, `single_user` auth + CSRF/Origin guard | Add `argon2id` + PyJWT + refresh/verification/reset token support in `security.py`; add new enums in `enums.py`; add email delivery abstraction (console/log dev + SMTP prod). |
| **Users / Auth** | `app/modules/users/{models,schemas,service,router}.py` | `User` table, `GET /users/me`, `ensure_single_user` | Add `email_verified`, `verified_at`, `RefreshToken`, `AuthToken` (verification/reset); add `/api/v1/auth/*` endpoints. |
| **Courses** | `app/modules/courses/{models,schemas,service,router}.py` | `Course`, `Enrollment`, `get_owned_course`, progress counts | Ensure all queries and new global planner/availability respect user ownership. |
| **Topics** | `app/modules/topics/{models,schemas,service,router}.py` | `Topic` hierarchy, `TopicPrerequisite` DAG, CRUD | Add topic intelligence fields (`complexity`, `importance`, `estimated_minutes`, `confidence`, `classification_status`, `key_concepts`, `exam_evidence`, `source_pages`) + merge/review endpoints. |
| **Materials & RAG** | `app/modules/materials/*`, `app/rag/{extraction,cleaning,chunking,embedder,vector_store,ingestion,retriever}.py` | Subprocess PyMuPDF, chunking, MiniLM embeddings, per-course FAISS, hybrid retrieval | Add structure/heading extraction, automatic topic/subtopic classification, duplicate topic consolidation, material exam-evidence scoring, and optional web-search exam-evidence collector. |
| **Study Partner** | `app/modules/study_partner/*`, `app/ai/{llm,prompts,validators,workflows}/*` | `GroqProvider` + `FakeLLMProvider`, grounded Q&A, `MessageSource` citations | Record topic study evidence (`topic_id` on learning events / conversation context) for adaptive recommendations. |
| **Quizzes & Analytics** | `app/modules/quizzes/*`, `app/modules/analytics/*`, `app/ml/baseline.py` | MCQ generation, server grading, `TopicMastery`, `LearningEvent`, analytics endpoints | Feed quiz mistakes, accuracy, and time-since-revision directly into adaptive recommendations & global planner. |
| **Recommendations** | `app/modules/recommendations/*` | Per-course priority ranking with basic mastery/mistake signals | Evolve to 3-phase adaptive progression (Phase A onboarding, Phase B active evidence, Phase C progressive difficulty) with clear categories and explanations. |
| **Planner** | `app/modules/planner/*` | Per-course `StudyPlan` (`ux_plan_one_active(user_id, course_id)`) and date-only `StudyTask` | Evolve to **User Availability** (weekly + date exceptions) and **Global Study Plan / Sessions** (`start_time`, `end_time`, `session_type`, cross-subject scheduling, previewable "Adjust from today"). |
| **Frontend** | `frontend/{index.html,css/*,js/*}` | Vanilla ES modules SPA, Paper Light & Graphite Dark, 8 pages | Add Auth/Onboarding views, in-memory JWT + silent refresh in `api.js`, Topic Intelligence review/merge UI, redesigned Recommendations, and Global Timetable calendar/timeline UI. |

---

## 2. Architectural Invariants Preserved

1. **Modular monolith** with strict `router.py` → `service.py` → `models.py` separation; `app/ai/`, `app/rag/`, `app/ml/` remain framework-agnostic.
2. **PostgreSQL 15+** with Alembic migrations only (no SQLite, no schema drift).
3. **Vanilla HTML5 / CSS3 / ES Modules** with strict CSP (zero `.innerHTML`, zero inline scripts/styles).
4. **404 on unauthorized/foreign resources** across all endpoints.
5. **No fabricated data**: all mastery, exam evidence, and recommendations trace back to persisted DB records or explicit external search citations.
