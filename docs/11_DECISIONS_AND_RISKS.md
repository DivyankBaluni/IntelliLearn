# 11 - Decisions, Assumptions, Risks, Consistency Review and Spec Change Log

| | |
|---|---|
| **Status** | Specification v1.0 (5 Dec 2026) |
| **Purpose** | One place for: analysis of the brief (ambiguities, conflicts), assumptions, **decisions and their approval state**, risk register, the result of the cross-document consistency review, and the change log |
| **Audience** | The student first; Google Antigravity second (only unresolved decisions in section 3 require escalation) |

---

## 1. Analysis of the brief

### 1.1 Ambiguities and how they were resolved

| # | Ambiguity in the brief | Resolution in this specification |
|---|---|---|
| A-1 | "Collaboration" is in the product title but no collaboration feature is listed | Collaboration is explicitly deferred beyond MVP; MVP is single-user. Do not interpret enrollment/ownership tables as implemented collaboration. |
| A-2 | "Recommend resources" - which resources? | Only the student's own uploaded materials (deterministic selection, `06` section 10); no external resource catalogue |
| A-3 | "Prerequisites where available" - who defines them? | The student, via `PUT /topics/{id}/prerequisites`; no automatic inference |
| A-4 | "Other supported resources" besides PDFs | PDF only in MVP |
| A-5 | Planner is not in the milestone list | Scheduled in Phase 4 (18-19 Dec), SHOULD tier |
| A-6 | 10 Dec is not mentioned (9 and 11 are exam days) | Retain the conservative no-development assumption for 9–11 Dec unless the student updates the calendar. |
| A-7 | "Official academic deadline" deliverables | Student confirmed working code + live demo + report; Phase 7 reserves time for completion and rehearsal. |
| A-8 | Enrollment semantics for a single student | Creator is owner and auto-enrolled; access always via enrollment |
| A-9 | Meaning of "mastery" | Defined once in `06` section 2 |

### 1.2 Technical conflicts and tensions found

| # | Conflict | Handling |
|---|---|---|
| TC-1 | **Genuine, evaluable ML vs. no real student data.** One student cannot produce enough labelled data by 21 Dec | Layered approach: deterministic baseline estimator always on; offline pipeline with baselines, leakage-safe features, honest evaluation; public-dataset training (D-05) or synthetic pipeline validation; provenance recorded and disclosed; no performance claim from synthetic data (`06` section 5) |
| TC-2 | **FAISS (file) vs PostgreSQL (rows)** can diverge | Write order, atomic replace, startup check, `reindex`, `check_index.py` (`05` section 5.1-5.2) |
| TC-3 | **FAISS has no metadata filtering** but topic/material scopes are required | Per-course indexes + over-fetch + SQL post-filter with retry (`05` section 5.3) |
| TC-4 | **Single-user with no auth** still exposes a localhost API to the user's own browser (CSRF, DNS rebinding) | Mandatory compensating controls: loopback bind, Host allow-list, Origin check, custom header (`07` section 5.1) |
| TC-5 | In-process FAISS/model **forbids multiple workers** | Documented single-worker constraint; `PgVectorStore` as later swap (`02` section 10) |
| TC-6 | LLM-generated questions have **unvalidated difficulty and correctness** | Deterministic validators, source grounding heuristic, provenance; limitation stated in `06` section 12 |
| TC-7 | **Capacity vs. scope**: estimated demand exceeds revised assumed capacity by ~9 h before 21 Dec | Flagged in `09` section 5 with an ordered cut line; dates not changed |
| TC-8 | Brief lists Alembic/UUID/JSONB (PostgreSQL features) while tests commonly use SQLite | Tests run on PostgreSQL (`08` section 1) |
| TC-9 | Mastery needs a topic per question but the LLM must not choose topics | Topic derived from the cited chunk's material (`05` section 6) |

### 1.3 Scope-creep watch list (not in MVP; do not start)
React, multi-user UI, meetings/lectures, OCR, streaming chat, topic classifier, learned recommender, spaced repetition, flashcards, notifications, social features, microservices, agent frameworks.

## 2. Assumptions made (non-critical, documented)

| # | Assumption |
|---|---|
| AS-1 | English-language, text-based PDFs |
| AS-2 | One embedding model, one LLM provider active at a time |
| AS-3 | Quizzes are 4-option MCQs, one correct answer |
| AS-4 | One material belongs to exactly one topic (required; defaults to the course's `General` topic) |
| AS-5 | Chat is request/response (no streaming); polling for async jobs |
| AS-6 | Synchronous SQLAlchemy + threadpool endpoints (`02` T-3) |
| AS-7 | Swagger UI served at `/docs-api` to avoid confusion with the repo `docs/` folder |
| AS-8 | Hand-written SVG charts (no chart library) to avoid extra frontend dependencies |
| AS-9 | Student-attention hour capacities in `09` section 3 |
| AS-10 | Hard-delete semantics (no soft delete) |
| AS-11 | Thresholds (retrieval 0.30, weak 0.60, strong 0.80, chunk sizes, recommendation weights) are provisional defaults, not validated values |

## 3. Decision register (approved and unresolved)

### 3.1 Approved decisions (binding across this package)

| ID | Decision | Approved value | Implementation consequence |
|---|---|---|---|
| **D-01** | LLM provider & model | **Groq** (`openai/gpt-oss-120b` primary; `openai/gpt-oss-20b` fallback) | Implemented via `GroqProvider` (`httpx` + `tenacity`) behind `LLMProvider`. Configurable via `LLM_PROVIDER=groq` and `LLM_MODEL`; `FakeLLMProvider` retained for offline dev/tests. Free-tier 8,000 TPM cap respected (`reasoning_effort="low"`, `include_reasoning=false`); no-training policy + optional ZDR in Groq Console. |
| D-02 | Python interpreter | **Python 3.12.x** | Create the project virtual environment with Python 3.12. Validate Windows wheels for `torch`, `faiss-cpu`, and scientific dependencies during T-101. Do not silently downgrade; raise a blocker if a required package is incompatible. |
| D-03 | PostgreSQL deployment | **Native PostgreSQL 15+ on Windows** | Use the local PostgreSQL service and `psql`; `.env.example` contains local connection URLs. Docker Compose is not part of the final MVP package. |
| D-09 | Academic submission | **Working code + live demo + report** | Phase 7 explicitly reserves time for report completion and demo rehearsal; code and reproducible setup remain required. |
| D-12 | Collaboration scope | **Future extension; not MVP** | MVP is a single-user workspace. Do not build sharing, invitations, comments, team roles, or collaborative editing. Explain the deferred scope in the report. |

### 3.2 Unresolved decisions (agent must ask before committing to the choice)

| ID | Decision | Options / constraint | Default safe action | Needed by | If unresolved |
|---|---|---|---|---|---|
| D-05 | ML data strategy | Verified public student-response dataset with compatible licence + synthetic pipeline tests; otherwise deterministic app baseline and clearly disclosed limitation | Time-box dataset/licence verification; synthetic data may validate code only, never support reported model performance | Before T-401 training/evaluation | Do not report fabricated or synthetic-as-real metrics; record the academic ML limitation |
| D-10 | Optional early execution of offline ML work | Move simulator/features/training/evaluation earlier only if the student explicitly approves the exam-time trade-off | No early work; follow the published phase plan | Only if Phase 2 risk warrants it | Keep current schedule and cut line |

D-04, D-06, D-07, D-08, D-11, D-13 and D-14 are accepted design constraints, not pending student decisions. Their authoritative definitions remain in the relevant architecture, product, AI, and security documents.

## 4. Authoritative location of each architectural decision

| Decision area | Single source |
|---|---|
| Scope, tiers, requirements, user flows, acceptance criteria | `01` |
| Topology, tech stack, repo layout, layering, module boundaries | `02` |
| Tables, columns, constraints, enums, ownership | `03` |
| Endpoints, schemas, error codes | `04` |
| LLM abstraction, prompts, validation, RAG, workflows | `05` |
| ML, mastery, recommendations, planner algorithms, evaluation | `06` |
| Authentication, security controls, privacy | `07` |
| Tests, demo script, troubleshooting | `08` |
| Dates, phases, capacity, tasks, execution rules, future roadmap | `09` |
| Setup, environment variables, code standards | `10` |
| Decisions, assumptions, risks, change log | `11` (this file) |

## 5. Risk register

| ID | Risk | L | I | Mitigation / contingency | Owner |
|---|---|---|---|---|---|
| R-1 | Schedule overrun (demand > capacity, exams) | H | H | Cut line (`09` section 5), gates G1-G5, 22-24 Dec contingency | Student |
| R-2 | LLM provider unavailable, costly or rate-limited | M | H | Fake provider for dev/tests; provider abstraction; bounded calls; rate limit; decide D-01 early | Student |
| R-3 | Windows install problems (faiss, torch, VC++) | M | M | Resolve during T-101; Python 3.12; CPU torch first; no silent interpreter downgrade | Agent/Student |
| R-4 | ML has too little real data -> weak or unvalidated model | H | M | Baseline estimator fallback; honest provenance; D-05; limitations text; never fabricate | Agent |
| R-5 | Retrieval threshold/chunking poorly tuned -> wrong "not covered" or irrelevant sources | M | M | Calibration script and gold set; provisional values labelled | Student |
| R-6 | LLM hallucinated or ungrounded quiz questions | M | M | Validators, source linkage, grounding heuristic, spot-check in release notes | Agent |
| R-7 | FAISS/DB divergence after crash | M | M | Write order, sweep, `check_index.py`, `reindex` | Agent |
| R-8 | Malicious or malformed PDFs | L | H | Subprocess + timeout, limits, validation (`07` section 4) | Agent |
| R-9 | Prompt injection via uploaded documents | M | M | Isolation, validators, no tools, transparency (`07` section 8) | Agent |
| R-10 | Secrets leak (key in repo/logs) | L | H | `.env` ignored, gitleaks, redaction, review | Both |
| R-11 | Scanned PDFs yield no text | M | L | Clear error `no_extractable_text`; OCR deferred | - |
| R-12 | Scope creep (agents, React, meetings) | M | H | Guardrails (`09` section 6), priority tiers | Both |
| R-13 | Spec drift between documents during implementation | M | M | Single-source table (section 4); change log; contract test; layering test | Agent |
| R-14 | Single-worker FAISS limits future scaling | L | L | `VectorStore` interface; pgvector plan | - |
| R-15 | Evaluators expect "collaboration" or live multi-user | M | M | D-12; state clearly that collaboration is future scope, not an MVP capability | Student |

L = likelihood, I = impact (H/M/L), qualitative judgements, not measurements.

## 6. Schedule feasibility statement (flagged, dates unchanged)

1. The schedule in the brief is **kept**. Dates were not moved.
2. On the capacity assumptions in `09` section 3, the planned work exceeds capacity by about 9 h (~15%) before 21 Dec. The 21 Dec personal MVP is achievable **only** if the cut line is applied when a gate is at risk; the 24 Dec academic deadline has headroom via Phase 7.
3. Phase 2 (RAG + Study Partner) is the highest schedule risk because it falls in the exam window with reduced capacity; 15 Dec is a Computer Networks exam day and is excluded from development capacity.
4. Phase 4 packs ML, recommendations, planner and three UI pages into 18-19 Dec; the ML offline pipeline is the most parallelisable item (Track B, D-10).
5. No work is planned on 9-11 Dec or 15 Dec.

## 7. Consistency review (re-run for the consolidated package on 5 Dec 2026)

| Check | Method | Result |
|---|---|---|
| API routes unique and complete | Parsed endpoint IDs from the route inventory table in `04` | 55 endpoint IDs, 55 unique; group totals SYS 2, CRS 6, TOP 6, MAT 8, SP 6, QZ 8, AN 5, REC 3, PLN 9, ML 2; matches `04` section 6 |
| Database vs documents | Script listed `###` table headings in `03`; module table in `02` section 9 and routes in `04` reviewed against it | 21 tables (18 from the brief + 3 justified additions: `topic_prerequisites`, `ml_model_versions`, `ml_predictions`); every module in `02` owns tables listed in `03`; no endpoint references an undefined table |
| Environment variables | Compared every key in `.env.example` with named variables in `10` section 4 | 50 variables present in both; no missing documented variables; placeholders only |
| Dates | Reviewed schedule references and the confirmed exam calendar | 21 Dec MVP and 24 Dec submission; 9, 11 and 15 Dec are no-development exam days; phase 2 and G2 end on 14 Dec |
| Technology choices | Manual review across `02`, `05`, `06`, `07`, `10` | No React/Tailwind/Bootstrap/microservice/agent framework; FAISS, PyMuPDF, Sentence Transformers, scikit-learn, FastAPI, PostgreSQL consistently stated |
| Architecture vs folder structure | `02` section 6 vs references in `05`, `06`, `08`, `10` (paths such as `app/rag/*`, `app/ml/*`, `scripts/*`) | Consistent |
| Security vs API | `07` controls vs `04` (Origin/header checks, 404 policy, upload order, download headers) | Consistent |
| ML feasibility | `06` data minimums vs realistic data (`06` section 5.3) | Feasibility limits stated, no fabricated results |
| Acceptance criteria traceability | AC ids in `01` section 8 referenced by tasks in `09` and tests in `08` | Every phase task cites ACs or tests; ACs for planner/ML tied to SHOULD tasks |
| Setup vs README | README sections mirror `10` sections 1-5 | Consistent (README is a summary) |
| Placeholders | Searched for "TODO"/"TBD" in `docs/` | None (open items are explicit decisions D-xx) |

Known residual constraints: D-01 and D-05 remain open; Python 3.12 Windows wheel compatibility must be proven during T-101; schedule demand still exceeds available attention capacity by about 9 h and requires the cut line. Markdown local links were checked with no broken links. If implementation reveals a new inconsistency, record it in section 9 rather than editing silently.

## 8. Documentation consolidation (24 required topics -> 11 documents)

| Required topic | Where |
|---|---|
| 1 PRD | `01` |
| 2 System design | `02` (sections 3-4) |
| 3 Software architecture | `02` (sections 5-9) |
| 4 Technology stack and decisions | `02` section 5, `11` |
| 5 Development phases and milestones | `09` sections 2-4 |
| 6 Database design and ER | `03` (sections 1-3 and diagram) |
| 7 Complete schema | `03` (sections 4-8) - merged with 6 into one document |
| 8 API specification | `04` |
| 9 AI/LLM architecture | `05` sections 1-4 |
| 10 RAG design | `05` section 5 |
| 11 ML architecture and evaluation | `06` |
| 12 Agent architecture | `05` section 7 |
| 13 Authentication and security | `07` (merged) |
| 14 Testing strategy and test plan | `08` (merged) |
| 15 Debugging guide | `08` section 9 |
| 16 User flows and interaction design | `01` sections 6-7 |
| 17 Acceptance criteria | `01` section 8 (plus per-document criteria) |
| 18 Implementation task breakdown | `09` section 4 |
| 19 Development roadmap and execution plan | `09` sections 2, 5-7 (merged with 5; no separate duplicate) |
| 20 Environment configuration | `.env.example` + `10` section 4 |
| 21 Installation and setup | `10` sections 1-5 |
| 22 README | `README.md` (concise) |
| 23 Code review and quality standards | `10` section 6 |
| 24 Future roadmap | `09` section 8 |

Merged: database design + schema; testing strategy + test plan (+ debugging beside it); authentication + security; phases + milestones + execution plan; environment + setup. Not created: separate files for system design vs architecture (kept as two clearly separated sections of one document, as responsibilities differ but share one topology).

## 9. Spec change log

| Date | Change | Reason | Approved by |
|---|---|---|---|
| 2026-12-05 | v1.0 High baseline created | Initial consolidated specification | Source package |
| 2026-12-05 | v1.1 decisions locked and Medium improvements merged | Python 3.12, native PostgreSQL, single-user MVP, code/demo/report submission; agent rules, P0/P1 framing, dataset and PDF licensing safeguards | Student-approved decisions |

Deviations from the brief (all justified above): three extra tables; no HTTP training endpoint; Swagger at `/docs-api`; synchronous SQLAlchemy; per-course FAISS indexes; MCQ-only quizzes; required `topic_id` on materials.

## 10. Handoff instruction for Google Antigravity

> You are implementing IntelliLearn from this specification. The student has approved Python 3.12, native PostgreSQL 15+, a single-user MVP with collaboration deferred, and academic submission as working code + live demo + report. Read `AGENTS.md`, `README.md`, then `docs/11`, `02`, `03`, `04`, `05`, `06`, `07`, `08`, `10`, `09` in that order. Work Phase 1 first (T-101..T-109), one task at a time, P0 before P1, with tests and review at each checkpoint. Only D-01 (real LLM provider), D-05 (verified dataset strategy), and D-10 (optional early ML work) remain open. If a document and implementation reality conflict, stop and report the issue. Do not add dependencies, tables, endpoints, or modules without a documented and approved change. Never commit secrets; never fabricate ML results; validate LLM output before persistence. Report at each gate (G1..G5) using `09`.
