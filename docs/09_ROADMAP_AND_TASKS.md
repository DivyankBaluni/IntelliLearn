# 09 - Development Phases, Schedule, Implementation Tasks, Execution Plan and Future Roadmap

| | |
|---|---|
| **Status** | Specification v1.0 (5 Dec 2026) |
| **Authoritative for** | Phase boundaries, dates, capacity assumptions, task breakdown with dependencies, execution rules for the coding agent, post-MVP roadmap |
| **Single source for dates** | Phase dates and schedule are authoritative here; other documents only mention the 21 Dec MVP target for context and refer to phase numbers |
| **Related** | Scope tiers `01` section 2.3; conflicts and risks `11` |

---

## 1. Dates (as given in the brief; not changed)

| Item | Date |
|---|---|
| Project and architecture finalisation | Sat 5 Dec 2026 |
| Personal MVP completion target | Mon 21 Dec 2026 |
| Official academic deadline | Thu 24 Dec 2026 |
| Known examination days | Wed 9 Dec (OS), Fri 11 Dec (Compiler Design), Tue 15 Dec (Computer Networks) |

## 2. Phase and schedule overview

| Phase | Dates | Theme | Exit gate |
|---|---|---|---|
| 0 | Sat 5 Dec | Specification (this package) | Student confirms decisions in `11` section 3 |
| 1 | Sun 6 - Tue 8 Dec | Foundation, database, LMS, upload storage, LLM abstraction, frontend shell | G1 |
| - | Wed 9, Thu 10, Fri 11 Dec | **Examinations / exam preparation - no development planned** (Thu 10 Dec assumed exam preparation; confirm) | - |
| 2 | Sat 12 - Mon 14 Dec | RAG ingestion and Study Partner (exam priority; reduced capacity) | G2 |
| - | Tue 15 Dec | **Computer Networks examination - no development planned** | - |
| 3 | Wed 16 - Thu 17 Dec | Quiz generation, scoring, events, baseline mastery, analytics API | G3 |
| 4 | Fri 18 - Sat 19 Dec | ML engine, recommendations, planner, analytics/plan UI | G4 |
| 5 | Sun 20 Dec | Integration, hardening, test completion; **feature freeze** | G5 |
| 6 | Mon 21 Dec | Personal MVP completion: full demo run, release notes | MVP (`01` section 8.6) |
| 7 | Tue 22 - Thu 24 Dec | Contingency, final improvements, report/demo preparation | Submission |
| 8 | after 24 Dec | Multi-user authentication | `07` section 5.2 |
| 9 | after Phase 8 or in parallel when stable | React migration | section 8 |
| 10 | later | Lecture/meeting intelligence | section 8 |

Principle: **a complete thin vertical workflow beats many unfinished features.** Each phase ends with something demonstrable end to end.

## 3. Capacity assumptions (planning assumptions; dates and available hours must be treated as constraints)

"Hours" are the student's attention hours (reviewing, running, fixing) while Google Antigravity writes most of the code. They are **planning assumptions, not measurements.**

| Date | Cap (h) | Note |
|---|---|---|
| Sun 6 | 6 | |
| Mon 7 | 5 | |
| Tue 8 | 3 | exam on 9 Dec: light day |
| Wed 9 / Thu 10 / Fri 11 | 0 | exams / preparation |
| Sat 12 | 3 | exam priority |
| Sun 13 | 4 | |
| Mon 14 | 3 | exam priority |
| Tue 15 | 0 | Computer Networks examination |
| Wed 16 / Thu 17 | 5 / 5 | |
| Fri 18 / Sat 19 | 5 / 5 | |
| Sun 20 | 6 | |
| Mon 21 | 3 | MVP wrap-up |
| Tue 22 - Thu 24 | up to 4 / day | contingency only |

Capacity by phase: P1 = 14 h, P2 = 10 h, P3 = 10 h, P4 = 10 h, P5 = 6 h -> **50 h before 21 Dec**, plus 3 h on 21 Dec.

## 4. Task breakdown (implementation tasks)

Columns: **Tier** M/S/C = MUST/SHOULD/COULD (`01` section 2.3); **Est** = planning estimate in student-attention hours; **Acceptance** references ACs in `01` section 8 and tests in `08`. Dependencies are by task id.

### Phase 1 - Foundation and LMS (cap 14 h)

| ID | Task | Depends | Deliverable / acceptance | Tier | Est |
|---|---|---|---|---|---|
| T-101 | Repo scaffold: folder structure of `02` section 6, `.gitignore`, `.env.example`, ruff/mypy/pre-commit, CI skeleton, `requirements*.txt` (versions pinned after first install), native PostgreSQL setup documented in `10` | - | Tree matches `02`; `pytest` runs (one smoke test); `gitleaks` hook active | M | 1.0 |
| T-102 | `core/`: settings + startup validation, logging with redaction, error envelope and handlers, DB session, request id middleware, `/health` | T-101 | SYS-1; SEC-6, SEC-9 tests | M | 1.5 |
| T-103 | ORM models + `core/enums.py` for all 21 tables | T-102 | Models match `03` | M | 1.5 |
| T-104 | Alembic initial migration (all tables, partial/expression indexes, composite FKs) + constraint and cascade tests | T-103 | `03` section 10; migration up/down/up in CI | M | 2.5 |
| T-105 | `core/security`: single-user `get_current_user`, user seed, TrustedHost, Origin and client-header checks | T-102 | SYS-2; SEC-5 | M | 1.0 |
| T-106 | `courses`, `topics` modules: CRUD, enrollments, General topic, tree, prerequisites, cycles, progress query, ownership helpers, delete cascade hooks | T-104, T-105 | CRS-1..6, TOP-1..6; AC-LMS-1,2,4; SEC-1 for these routes | M | 2.5 |
| T-107 | `materials` upload endpoint + validation + file storage + list/get/patch/delete (storage only; processing in T-204) | T-106 | MAT-1..5,7; AC-MAT-2,3,4; SEC-2 | M | 1.5 |
| T-108 | `ai/llm`: provider protocol, `FakeLLMProvider`, one real adapter (provider per D-01), prompt loader + templates skeleton, structured parse/validate | T-102 | Adapter swappable by env; fake used in tests | M | 1.5 |
| T-109 | Frontend shell: `tokens.css`, base layout, hash router, `api.js` (error envelope handling), toast/modal, courses/topics/materials-list pages | T-106 | MT-1; no `innerHTML` with untrusted data | M | 2.0 |
| | | | **Phase 1 demand = 15.0 h vs cap 14 h** (see section 5) | | |

**Gate G1 (Tue 8 Dec):** `alembic upgrade head` from empty DB passes; courses/topics/upload endpoints work from the UI; CI green.

### Phase 2 - RAG and Study Partner (cap 10 h, exam priority)

| ID | Task | Depends | Deliverable / acceptance | Tier | Est |
|---|---|---|---|---|---|
| T-201 | `rag/extraction.py` (subprocess + timeout) and `rag/cleaning.py` with fixture PDFs and tests | T-107 | AC-MAT-5; SEC-3; cleaning rules of `05` section 5.1 | M | 2.0 |
| T-202 | `rag/chunking.py` + property tests | T-201 | Chunk bounds and page ranges; `05` section 5.1 | M | 1.5 |
| T-203 | `rag/embedder.py`, `rag/vector_store.py` (FAISS per course), `rag/reindex.py`, `scripts/check_index.py` | T-104 | NFR-8; add/remove/search tests; persistence/atomic replace | M | 2.5 |
| T-204 | `IngestionWorkflow` + background task + startup sweep + reprocess/delete with index sync + material status endpoints | T-202, T-203 | AC-MAT-1,5,6; MAT-6,8 | M | 2.0 |
| T-205 | `rag/retriever.py` (scope filter, threshold, diversity cap) + `scripts/calibrate_retrieval.py` + gold-set template | T-203 | Isolation test (other course never returned); AC-SP-2 path | M | 1.5 |
| T-206 | `StudyPartnerWorkflow`, validators, conversations/messages/sources endpoints, rate limit, injection tests | T-108, T-205 | AC-SP-1..4; SEC-7; SP-1..6 | M | 3.0 |
| T-207 | Summarise and explain modes (map-reduce, call cap) | T-206 | SP-4 | S | 1.0 |
| T-208 | Frontend: upload with status polling, material list, chat UI with source cards and "ungrounded"/"not covered" states | T-206 | MT-2..6 | M | 2.5 |
| | | | **Phase 2 demand = 16.0 h vs cap 10 h** | | |

**Gate G2 (Mon 14 Dec):** upload -> ready -> grounded answer with sources works with the real LLM; MT-2..6 pass; `check_index.py` clean. **Checkpoint rule:** if G2 is not met by the end of 14 Dec, apply the cut line (section 5) before starting Phase 3.

### Phase 3 - Quiz, events and baseline mastery (cap 10 h)

| ID | Task | Depends | Deliverable / acceptance | Tier | Est |
|---|---|---|---|---|---|
| T-301 | `QuizGenerationWorkflow` (sampling, prompt `quiz_generate_v1`, validators, option shuffle, topic mapping, regeneration rounds) | T-206 | AC-QZ-1,2 | M | 3.0 |
| T-302 | Quiz endpoints QZ-1..8: async generation + polling, attempts, deterministic grading, answer hiding | T-301 | AC-QZ-3,4,5 | M | 2.5 |
| T-303 | `core/events` wiring everywhere, `analytics` module: baseline estimator, `MasteryWorkflow` (baseline path), AN-1..5 endpoints | T-302 | AC-AN-1,2; baseline formula tests | M | 2.5 |
| T-304 | Frontend: quiz generation, attempt, results with explanations, mastery update display | T-302 | MT-7 | M | 2.0 |
| | | | **Phase 3 demand = 10.0 h vs cap 10 h** | | |

**Gate G3 (Thu 17 Dec):** full quiz loop produces mastery rows and weak topics; MT-7, MT-8 (API level) pass.

### Phase 4 - ML, recommendations, planner (cap 10 h)

| ID | Task | Depends | Deliverable / acceptance | Tier | Est |
|---|---|---|---|---|---|
| T-401 | `ml/features.py` (leakage-safe, `core_v1`/`extended_v1`), `ml/datasets.py` (app loader, synthetic simulator, public-dataset loader per D-05) | T-303 | AC-ML-1 | S | 2.0 |
| T-402 | `ml/train.py`, `ml/evaluate.py`, `ml/registry.py`, `ml/predictor.py` with baselines, grids, report, promotion rule, hash verification, fallback | T-401 | AC-ML-2..5; `06` sections 6-8 | S | 3.0 |
| T-403 | Integrate predictor into `MasteryWorkflow`; `ml_predictions` logging (outcome tracking); ML-1/ML-2 endpoints | T-402 | `06` section 9; fallback test | S | 1.0 |
| T-404 | `recommendations` service + REC-1..3 | T-303 | AC-REC-1,2 | M | 1.5 |
| T-405 | `planner/scheduler.py` + PLN-1..9 (rule-based; adjust) | T-404 | AC-PLN-1,3 | S | 2.0 |
| T-406 | Frontend: analytics charts (SVG), recommendations list, plan page | T-303, T-404, T-405 | MT-8..10 | M (analytics, recs) / S (plan) | 2.5 |
| | | | **Phase 4 demand = 12.0 h vs cap 10 h** | | |

**Gate G4 (Sat 19 Dec):** recommendations with reasons visible; ML evaluation report exists (with honest provenance); plan generated.

### Phase 5 - Integration and hardening (cap 6 h) and Phase 6 (3 h)

| ID | Task | Depends | Deliverable / acceptance | Tier | Est |
|---|---|---|---|---|---|
| T-501 | End-to-end run of the demo script; fix defects; contract test (55 routes); coverage floor | all | MT-1..12; `04` section 9 | M | 3.0 |
| T-502 | Complete security suite, review checklist, `pip-audit`/`gitleaks` clean | all | `07` section 14 | M | 1.5 |
| T-503 | Retrieval calibration + faithfulness spot-check; README/setup verified on a clean checkout; release notes with limitations | T-501 | `01` section 8.6; `08` section 7 | M | 1.5 |
| T-601 | Phase 6 (21 Dec): final demo rehearsal, tag `v0.1.0-mvp` | T-501..503 | MVP definition of done | M | (3 h cap) |

**Gate G5 (Sun 20 Dec):** feature freeze at end of day. Only defect fixes after that.

### Phase 7 - Contingency (22-24 Dec)
No new features. Use for overflow tasks (section 5), defect fixes, academic report, live-demo preparation, demo recording if useful, and README polish. The required academic submission is **working code + live demo + report**.

## 5. Capacity versus demand and cut line (flagged, not silently changed)

| Phase | Demand (est.) | Capacity | Delta |
|---|---|---|---|
| 1 | 15.0 | 14 | -1.0 |
| 2 | 16.0 | 10 | -6.0 |
| 3 | 10.0 | 10 | 0 |
| 4 | 12.0 | 10 | -2.0 |
| 5 | 6.0 | 6 | 0 |
| **Total before 21 Dec** | **59.0** | **50** | **-9.0** |

On these assumptions the plan is ~18% over capacity (about 9 h shortfall) before the 21 Dec personal target. The 24 Dec academic deadline has headroom (22-24 Dec contingency, up to ~12 h). To protect the 21 Dec MVP the **cut line** below is applied in this order, only when a gate is at risk:

1. T-207 summarise/explain modes (-1.0 h) -> `qa` only.
2. Plan page reduced to a simple list view (-1.0 h); `adjust` kept in API only.
3. T-405 planner deferred to Phase 7 entirely (-2.0 h) (keep T-404 recommendations).
4. T-403 predictor integration deferred if T-402 report exists but no promoted model (-1.0 h) - the app then runs the baseline estimator, which is already the specified fallback.
5. Phase 2 frontend polish deferred (-1.0 h).
Never cut: ingestion index consistency, ownership checks, quiz answer hiding, validators, the ML evaluation report with honest provenance.

**Optional Track B (needs student approval, D-10):** move the offline-only parts of T-401/T-402 (simulator, features, training CLI, evaluation report) to Thu 10 Dec or to spare minutes in Phase 2, since they depend only on specifications, not on the running app. This de-risks Phase 4 but costs exam-preparation time; the student decides.

## 6. Execution plan and handoff protocol for Google Antigravity

1. **Read order:** `README.md` -> `docs/11` (decisions, assumptions) -> `02` -> `03` -> `04` -> `05` -> `06` -> `07` -> `08` -> `10` -> this file.
2. **Single source of truth:** each decision lives in exactly one document (table in `README.md`). If documents appear to conflict, **stop and raise it**; do not pick silently.
3. **Work phase by phase, task by task** using the ids above. One task = one branch `feat/T-xxx-short-name` -> PR/commit series -> tests green -> merge.
4. **Definition of done per task:** code + tests + migration (if schema) + docs touched if behaviour differs + ruff/mypy clean + acceptance criteria referenced in the task pass.
5. **Do not** add dependencies, frameworks, tables, endpoints or modules not in the specification. If one is genuinely required, add an entry to the *Spec change log* in `docs/11` with problem, proposal and impact, and wait for the student's confirmation.
6. **Do not** write `.env` values, keys, or real student data into the repository.
7. **Do not** invent ML results, dataset sizes, or retrieval scores; reports come from running code.
8. **Ask before** choosing the LLM provider, installing paid services, changing dates, or expanding MVP scope.
9. **Commit convention:** `type(scope): summary` (`feat(materials): ...`), referencing task ids; small commits.
10. **End of each phase:** run the gate checklist, update the traceability file (`tests/TRACEABILITY.md`), summarise deviations in the PR description.

## 7. Risk-linked schedule controls
- Daily stand-down on exam days: no development expected on 9, 11, or 15 Dec.
- If G2 slips -> cut line step 1-2 before Phase 3 starts.
- If the LLM provider is not available by Sun 13 Dec -> develop with `FakeLLMProvider`, keep adapter work isolated; Phase 2 acceptance with the real provider moves to 16 Dec (documented).
- If Python/FAISS/torch installation fails on the laptop (known Windows risk) -> resolve in T-101 on 6 Dec, not later; fallback is Python 3.12 + CPU torch wheels (`10` section 3).

## 8. Future roadmap and extension strategy (post-MVP; not built or stubbed now)

| Phase | Work | Entry criteria | Design notes |
|---|---|---|---|
| 8 Multi-user auth | `AUTH_MODE=jwt`: register/login/refresh/logout, `refresh_tokens` table, roles, rate limits, CSRF controls, pooled-ML privacy note | MVP done | Only `core/security.py` + `modules/users` + one migration change; run full suite in both modes (`07` section 5.2) |
| 9 React migration | New `frontend-react/` consuming a client generated from `/openapi.json`; migrate page by page behind feature parity checklist (`01` section 6 flows + MT-1..12); retire Vanilla JS only after parity | API v1 frozen, contract test green, auth done or not required | **Backend unchanged**; CORS origin added; CSP updated; no business rules in UI so parity is mostly presentational |
| 10 Lecture/meeting intelligence | Tables in `03` section 8; recording upload; transcription (local Whisper-class model on GPU/CPU **or** API - decision then); summaries, key concepts, action items via `PlanWording`-style validated workflows; transcript chunks into the same RAG index | Phases 8-9 or explicit decision | New `modules/lectures` created only then |
| Vector scale-out | `PgVectorStore` implementing `VectorStore`; remove single-worker constraint | Multi-worker or multi-user load | Re-embed from `document_chunks.content` |
| OCR | Optional OCR step for scanned PDFs (decision on engine) | Demand | New ingestion stage and error codes |
| Topic classification | Embedding + logistic regression to propose a topic for new materials/chunks | Labelled data exists | Offline-evaluated like `06` |
| Learned recommender / knowledge tracing | Compare BKT/IRT-style or sequence models against the baselines with the same evaluation harness | Many users' real data | Registry and tracking tables already support it |
| Spaced repetition | Scheduler using forgetting estimates, fed into planner | MVP stable | Deterministic scheduler remains the executor |
| Agentic workflows | Tool-calling agent composing existing workflows | Security review per `07` section 12 | Allow-listed tools, confirmation on mutation |
| Deployment | Docker images, managed PostgreSQL, TLS, observability, backups | Multi-user need | `ENVIRONMENT=production` checks already enforced |
| Efficacy evaluation | Controlled study of learning outcomes | Ethics/consent, participants | Required before any "improves learning" claim |
