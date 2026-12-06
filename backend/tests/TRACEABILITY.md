# Requirements & Acceptance Criteria Traceability

| AC / Requirement | Task | Test | Status |
|---|---|---|---|
| Tree matches `02` §6; `pytest` smoke test; `gitleaks` hook active | T-101 | `tests/unit/test_smoke.py` | Passed |
| SYS-1 `/health`; `.env.example` vs `Settings` | T-102 | `tests/api/test_health.py`, `tests/unit/test_config.py` | Passed |
| SEC-6 no secrets in logs/responses | T-102 | `tests/security/test_sec6_secrets.py` | Passed |
| SEC-9 production startup refusals | T-102 | `tests/unit/test_config.py` | Passed |
| 21 ORM models & `core/enums.py` match `03` | T-103 | `tests/unit/test_models.py` | Passed |
| Alembic `0001_initial` up/down/up & `alembic check` | T-104 | `alembic/versions/0001_initial_initial_schema.py` | Passed |
| DB-level constraints & cascades (`03` §10) | T-104 (DB Validation) | `tests/integration/test_db_constraints.py` | Passed |
| SYS-2 `/users/me` & single-user seed | T-105 | `tests/api/test_users.py` | Passed |
| SEC-5 TrustedHost, Origin & client-header checks | T-105 | `tests/security/test_sec5_security.py` | Passed |
| CRS-1..6, TOP-1..6, AC-LMS-1..3 | T-106 | `tests/api/test_courses_topics.py` | Passed |
| SEC-1 / AC-LMS-4 cross-user 404 isolation | T-106, T-107 | `tests/security/test_sec1_isolation.py` | Passed |
| MAT-1..5, MAT-7, AC-MAT-4 materials CRUD & storage | T-107 | `tests/api/test_materials.py` | Passed |
| SEC-2, AC-MAT-2, AC-MAT-3 upload validation & path safety | T-107 | `tests/security/test_sec2_upload.py` | Passed |
| LLM provider protocol, `FakeLLMProvider`, prompt loader, structured parse | T-108 | `tests/unit/test_llm_abstraction.py` | Passed |
| D-01 `GroqProvider` (`httpx` + `tenacity`, `strict` JSON schema, retries, `/health` `llm_configured`, opt-in `@pytest.mark.live`) | T-108 / D-01 | `tests/unit/test_groq_provider.py` | Passed (mocked HTTP; live smoke opt-in via `RUN_LIVE_LLM_TESTS=1`) |
| Frontend shell, CSP, no `innerHTML`, `sanitize.js` XSS (`SEC-8`) | T-109 | `tests/api/test_frontend_shell.py`, `frontend/tests/sanitize.test.mjs` | Passed |
| PDF subprocess extraction, deterministic cleaning, `SEC-3`, `AC-MAT-5` | T-201 | `tests/unit/test_extraction_cleaning.py`, `tests/security/test_sec3_pdf.py` | Passed |
| Page-aware chunking bounds, overlap, monotonic pages (`05` §5.1) | T-202 | `tests/unit/test_chunking.py` | Passed |
| `FakeEmbedder`, `FaissVectorStore` (`NFR-8`), `reindex`, `scripts/check_index.py` | T-203 | `tests/unit/test_embedder_vector_store.py`, `tests/integration/test_reindex_check_index.py` | Passed |
| `IngestionWorkflow`, startup sweep, `MAT-5`/`MAT-6`/`MAT-8`, `AC-MAT-1,5,6` | T-204 | `tests/integration/test_ingestion_workflow.py`, `tests/api/test_materials.py` | Passed |
| `CourseRetriever` isolation, diversity cap, threshold, `calibrate_retrieval.py`, `AC-SP-2` | T-205 | `tests/integration/test_retriever.py` | Passed |
| `StudyPartnerWorkflow`, `answer_validator`, `SP-1..6`, `AC-SP-1..4`, `SEC-1`, `SEC-7`, `SEC-11` | T-206 | `tests/unit/test_answer_validator.py`, `tests/api/test_study_partner.py`, `tests/security/test_sec7_injection_and_ratelimit.py` | Passed (`FakeLLMProvider`; real LLM pending D-01) |
| Study Partner & Materials polling frontend (`MT-2..6`, zero `.innerHTML`, JS syntax, `renderMarkdownLite` regression) | T-208 | `tests/api/test_frontend_shell.py`, `frontend/tests/sanitize.test.mjs`, `node --check` | Passed (`FakeLLMProvider`; real LLM pending D-01) |
| Study Partner quality/grounding/UI refinement (`qa_v2`/`explain_v2`/`qa_general_v2`, single-material `top_k`, compact sources, Markdown tables/headings/lists, light/dark themes) | T-205, T-206, T-208 | `tests/api/test_study_partner.py`, `tests/integration/test_retriever.py`, `frontend/tests/sanitize.test.mjs`, `RUN_LIVE_LLM_TESTS=1` | Passed |
| Study Partner comparison-table detection/repair & device-aware Enter-to-send (`pointer: coarse`, IME, Shift+Enter, Ask) | T-206, T-208 | `tests/unit/test_answer_validator.py`, `tests/api/test_study_partner.py`, `frontend/tests/composer_keyboard.test.mjs`, live browser E2E | Passed |
| Hybrid dense + lexical RAG retrieval (`CourseRetriever` noisy-OR IDF-weighted lexical boost) | T-205 | `tests/integration/test_retriever.py`, `OS_notes.pdf` before/after measurement | Passed |
| Quiz generation, validation, option shuffle, deterministic grading, answer hiding (QZ-1..8) | T-301, T-302 | `tests/unit/test_quiz_generation.py`, `tests/integration/test_quizzes_and_analytics.py` | Passed |
| Baseline decayed Beta posterior mastery, events, and analytics (AN-1..5) | T-303 | `tests/unit/test_baseline_mastery.py`, `tests/integration/test_quizzes_and_analytics.py` | Passed |
| Deterministic recommendations & rule-based study planner + ML registry read-only (REC-1..3, PLN-1..9, ML-1..2) | T-404, T-405 | `tests/integration/test_recommendations_and_planner.py` | Passed |
| 55-route API contract, AST layering boundaries, and `TOP-6` prerequisites | T-501, T-502 | `tests/api/test_api_contract.py`, `tests/unit/test_layering.py`, `tests/api/test_courses_topics.py` | Passed |
| `DESIGN_v2.0.md` shell, Paper/Graphite themes, and Phase 3/4 UI (`quizzes`, `analytics`, `recommendations`, `plan`) | T-304, T-406 | `frontend/tests/*.mjs`, `tests/api/test_frontend_shell.py`, live browser E2E | Passed |
