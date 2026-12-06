# 03 - Database Specification (Design, ER Diagram and Complete Schema)

| | |
|---|---|
| **Status** | Specification v1.0 (5 Dec 2026) |
| **Authoritative for** | Every table, column, constraint, index, relationship, cascade and ownership rule |
| **Engine** | PostgreSQL 15+ (uses built-in `gen_random_uuid()`; no extensions required) |
| **Migrations** | Alembic only. Initial migration `0001_initial` creates all tables in section 5 and 6. Future tables (section 8) arrive in later migrations |

---

## 1. Design principles

1. **UUID primary keys** (`UUID DEFAULT gen_random_uuid()`) on every table except pure join tables (composite PK).
2. **Ownership first:** every user-owned row is reachable to a `user_id` by one join at most; frequently queried child tables carry a denormalised `user_id` and/or `course_id` (marked *denorm*) to make isolation checks cheap and indexable. Denormalised columns are set once at insert and never updated.
3. **Status columns are `TEXT` + `CHECK`** (not native ENUMs) so migrations stay simple. Allowed values are listed in section 4 and mirrored in `core/enums.py`.
4. **Timestamps** are `TIMESTAMPTZ NOT NULL DEFAULT now()`; `updated_at` is maintained by SQLAlchemy `onupdate`.
5. **JSONB** only for genuinely schemaless payloads (event payloads, validation results, prompts metadata, ML features/metrics).
6. **Cascades:** deleting a user or course deletes everything beneath it (`ON DELETE CASCADE`). Structural references that would silently destroy study history use `RESTRICT` and are handled by explicit service operations (documented per table).
7. **Same-course integrity** is enforced by composite foreign keys where cheap (`topics.parent`, `materials.topic`).
8. Only tables with a function in the MVP exist. Three tables beyond the brief's list are justified in section 7.

## 2. ER diagram

```mermaid
erDiagram
  users ||--o{ courses : owns
  users ||--o{ enrollments : has
  courses ||--o{ enrollments : has
  courses ||--o{ topics : contains
  topics ||--o{ topics : parent_of
  topics ||--o{ topic_prerequisites : requires
  courses ||--o{ materials : contains
  topics ||--o{ materials : classifies
  materials ||--o{ document_chunks : split_into
  users ||--o{ conversations : starts
  courses ||--o{ conversations : scopes
  conversations ||--o{ messages : has
  messages ||--o{ message_sources : cites
  document_chunks ||--o{ message_sources : referenced_by
  users ||--o{ quizzes : creates
  courses ||--o{ quizzes : for
  quizzes ||--o{ questions : has
  topics ||--o{ questions : about
  quizzes ||--o{ quiz_attempts : attempted_as
  users ||--o{ quiz_attempts : makes
  quiz_attempts ||--o{ attempt_answers : records
  questions ||--o{ attempt_answers : answered_in
  users ||--o{ learning_events : generates
  users ||--o{ topic_mastery : has
  topics ||--o{ topic_mastery : measured_for
  ml_model_versions ||--o{ topic_mastery : estimated_by
  ml_model_versions ||--o{ ml_predictions : produced
  attempt_answers ||--o| ml_predictions : realised_outcome
  users ||--o{ recommendations : receives
  topics ||--o{ recommendations : about
  users ||--o{ study_plans : owns
  courses ||--o{ study_plans : for
  study_plans ||--o{ study_tasks : contains
  topics ||--o{ study_tasks : covers
  recommendations ||--o{ study_tasks : origin_of
```

## 3. Ownership and isolation rules

| Rule | Implementation |
|---|---|
| A user may access a course iff an `enrollments` row with `status='active'` links them to it (the creator also has `owner_id`) | `courses.service.get_owned_course(user, course_id)` raises `NotFound` otherwise |
| Child resources (topics, materials, chunks, quizzes...) are authorised **through their course** | Services resolve child -> course -> enrollment; routers never skip this |
| User-private resources (conversations, attempts, events, mastery, recommendations, plans, tasks) additionally require `user_id == current_user.id` | Checked in service queries (`WHERE user_id = :uid`) |
| Failure to authorise returns **404**, never 403, to avoid existence leaks | `NotFound` |
| Every list query filters by the authorised `course_id`/`user_id` in SQL, never post-filters in Python | Review checklist in `10` |
| FAISS retrieval is scoped by per-course index file, then re-verified by joining `document_chunks.course_id` to the authorised course | `rag/retriever.py` |

## 4. Allowed values (mirrored in `core/enums.py`)

| Name | Values |
|---|---|
| `user_role` | `student`, `instructor`, `admin` |
| `enrollment_role` | `owner`, `student` |
| `enrollment_status` | `active`, `dropped` |
| `course_status` | `active`, `archived` |
| `material_status` | `uploaded`, `processing`, `ready`, `failed`, `deleting` |
| `processing_stage` | `extracting`, `chunking`, `embedding`, `indexing` |
| `material_error_code` | `no_extractable_text`, `pdf_encrypted`, `pdf_corrupt`, `pdf_too_many_pages`, `extraction_timeout`, `embedding_unavailable`, `index_write_failed`, `internal_error` |
| `message_role` | `user`, `assistant` |
| `message_mode` | `qa`, `summarize`, `explain` |
| `message_status` | `completed`, `failed` |
| `quiz_difficulty` | `easy`, `medium`, `hard`, `mixed` (questions themselves are `easy|medium|hard`) |
| `quiz_status` | `generating`, `ready`, `failed` |
| `quiz_error_code` | `no_ready_material`, `llm_invalid_output`, `llm_unavailable`, `insufficient_valid_questions`, `internal_error` |
| `attempt_status` | `in_progress`, `submitted` |
| `event_type` (app-level enum, not a DB CHECK) | `material_uploaded`, `material_viewed`, `question_asked`, `quiz_generated`, `quiz_started`, `quiz_submitted`, `recommendation_refreshed`, `recommendation_status_changed`, `study_plan_created`, `study_plan_adjusted`, `study_task_completed`, `study_task_skipped` |
| `rec_type` | `assess_topic`, `review_topic`, `study_material`, `practice_quiz` |
| `rec_status` | `active`, `dismissed`, `completed`, `superseded` |
| `plan_status` | `active`, `completed`, `archived` |
| `plan_method` | `rule_based`, `llm_assisted` |
| `task_type` | `read`, `review`, `quiz` |
| `task_status` | `pending`, `in_progress`, `completed`, `skipped` |
| `task_origin` | `generated`, `manual` |
| `estimator` | `baseline_beta_decay_v1`, `ml_model` |
| `dataset_source` | `real_app_data`, `public_dataset`, `synthetic`, `mixed` |
| `prediction_purpose` | `mastery_probe`, `question_outcome` |

## 5. Core tables

Legend: **PK** primary key, **FK** foreign key, **U** unique, **NN** NOT NULL, *denorm* denormalised ownership column.

### 5.1 `users`
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| email | TEXT | NN | | U on `lower(email)` (unique index `ux_users_email_lower`) |
| display_name | TEXT | NN | | length 1-100 |
| password_hash | TEXT | NULL | NULL | NULL in `single_user` mode; argon2id hash in `jwt` mode |
| role | TEXT | NN | 'student' | CHECK in `user_role` |
| is_active | BOOLEAN | NN | true | |
| created_at / updated_at | TIMESTAMPTZ | NN | now() | |

Single-user seeding: on startup, if `AUTH_MODE=single_user` and no user with `SINGLE_USER_EMAIL` exists, create it (values from env, not hardcoded).

### 5.2 `courses`
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| owner_id | UUID | NN | | FK users(id) ON DELETE CASCADE |
| title | VARCHAR(200) | NN | | U (owner_id, title) |
| code | VARCHAR(50) | NULL | | e.g. course code |
| description | TEXT | NULL | | |
| target_date | DATE | NULL | | exam/deadline; default end date for plans |
| status | TEXT | NN | 'active' | CHECK in `course_status` |
| created_at / updated_at | TIMESTAMPTZ | NN | now() | |

Indexes: `ix_courses_owner (owner_id)`.

### 5.3 `enrollments`
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| user_id | UUID | NN | | FK users ON DELETE CASCADE |
| course_id | UUID | NN | | FK courses ON DELETE CASCADE |
| role | TEXT | NN | 'student' | CHECK in `enrollment_role` |
| status | TEXT | NN | 'active' | CHECK in `enrollment_status` |
| enrolled_at | TIMESTAMPTZ | NN | now() | |

Constraints: U (user_id, course_id). Index `ix_enrollments_course (course_id)`. Rule: creating a course inserts the owner enrollment (`role='owner'`) in the same transaction.

### 5.4 `topics`
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| course_id | UUID | NN | | FK courses ON DELETE CASCADE |
| parent_topic_id | UUID | NULL | | composite FK (parent_topic_id, course_id) -> topics(id, course_id) ON DELETE RESTRICT; CHECK parent_topic_id <> id |
| title | VARCHAR(200) | NN | | |
| description | TEXT | NULL | | |
| position | INTEGER | NN | 0 | sibling ordering |
| is_default | BOOLEAN | NN | false | true for the auto-created `General` topic |
| created_at / updated_at | TIMESTAMPTZ | NN | now() | |

Constraints: U (id, course_id) (target of composite FKs); unique index `ux_topics_sibling_title (course_id, COALESCE(parent_topic_id, '00000000-0000-0000-0000-000000000000'), lower(title))`.
Indexes: `ix_topics_course (course_id)`, `ix_topics_parent (parent_topic_id)`.
Cycle prevention for moves: service-level (walk ancestors) -> `409 topic_cycle`.

### 5.4a `topic_prerequisites` (join table; justified in section 7)
| Column | Type | Null | Constraints |
|---|---|---|---|
| topic_id | UUID | NN | FK topics ON DELETE CASCADE |
| prerequisite_topic_id | UUID | NN | FK topics ON DELETE CASCADE |

PK (topic_id, prerequisite_topic_id); CHECK topic_id <> prerequisite_topic_id. Same-course and acyclicity enforced in `topics/service.set_prerequisites` (DFS) -> `409 prerequisite_cycle`.

### 5.5 `materials`
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| course_id | UUID | NN | | FK courses ON DELETE CASCADE |
| topic_id | UUID | NN | | composite FK (topic_id, course_id) -> topics(id, course_id) ON DELETE RESTRICT |
| uploaded_by | UUID | NN | | FK users ON DELETE CASCADE |
| title | VARCHAR(255) | NN | | defaults to filename stem |
| original_filename | VARCHAR(255) | NN | | sanitised display value only; never used as a path |
| storage_path | TEXT | NN | | relative to `DATA_DIR`, e.g. `uploads/<user_id>/<course_id>/<material_id>.pdf` |
| mime_type | VARCHAR(100) | NN | 'application/pdf' | |
| file_size_bytes | BIGINT | NN | | CHECK > 0 |
| sha256 | CHAR(64) | NN | | U (course_id, sha256) -> duplicate detection |
| page_count | INTEGER | NULL | | set after extraction |
| word_count | INTEGER | NULL | | |
| status | TEXT | NN | 'uploaded' | CHECK in `material_status` |
| processing_stage | TEXT | NULL | | CHECK in `processing_stage`; NULL unless `processing` |
| error_code | VARCHAR(50) | NULL | | CHECK in `material_error_code`; set when `failed` |
| error_message | TEXT | NULL | | sanitised, user-safe |
| chunk_count | INTEGER | NN | 0 | |
| embedding_model | VARCHAR(200) | NULL | | model used to index this material |
| processing_started_at | TIMESTAMPTZ | NULL | | used by stuck-job sweep |
| processed_at | TIMESTAMPTZ | NULL | | |
| created_at / updated_at | TIMESTAMPTZ | NN | now() | |

Indexes: `ix_materials_course_topic (course_id, topic_id)`, `ix_materials_status (status)`.
Cascade note: topic deletion is `RESTRICT`; the service offers `?cascade=true` which first deletes the topic's materials through `delete_material` (so files and vectors are removed), then the topic.

### 5.6 `document_chunks`
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| vector_id | BIGINT | NN | `GENERATED ALWAYS AS IDENTITY` | U; the integer id stored in FAISS (`IndexIDMap2`) |
| material_id | UUID | NN | | FK materials ON DELETE CASCADE |
| course_id | UUID | NN | | *denorm*, FK courses ON DELETE CASCADE |
| chunk_index | INTEGER | NN | | 0-based order within material |
| content | TEXT | NN | | cleaned chunk text |
| word_count | INTEGER | NN | | |
| page_start | INTEGER | NN | | 1-based |
| page_end | INTEGER | NN | | >= page_start |
| embedding_model | VARCHAR(200) | NN | | |
| created_at | TIMESTAMPTZ | NN | now() | |

Constraints: U (material_id, chunk_index). Indexes: `ix_chunks_course (course_id)`, `ix_chunks_material (material_id)`.
Embeddings are **not** stored in PostgreSQL; indexes are rebuilt by re-embedding `content` (`python -m app.rag.reindex`). The topic of a chunk is obtained via `materials.topic_id` (no duplication, so moving a material needs no vector update).

### 5.7 `conversations`
| Column | Type | Null | Default | Constraints |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| user_id | UUID | NN | | FK users ON DELETE CASCADE |
| course_id | UUID | NN | | FK courses ON DELETE CASCADE |
| topic_id | UUID | NULL | | FK topics ON DELETE SET NULL; default scope for the conversation |
| title | VARCHAR(200) | NULL | | auto-set from first question (first 60 chars) |
| created_at / updated_at | TIMESTAMPTZ | NN | now() | `updated_at` bumped per message |

Index: `ix_conversations_user_course (user_id, course_id, updated_at DESC)`.

### 5.8 `messages`
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| conversation_id | UUID | NN | | FK conversations ON DELETE CASCADE |
| role | TEXT | NN | | CHECK in `message_role` |
| content | TEXT | NN | | user text (<= 4000 chars) or assistant answer |
| mode | TEXT | NN | 'qa' | CHECK in `message_mode` (meaningful for user messages) |
| grounded | BOOLEAN | NULL | | assistant only; false when answer is not backed by sources |
| status | TEXT | NN | 'completed' | CHECK in `message_status`; `failed` when the LLM call failed (user message kept) |
| llm_provider | VARCHAR(50) | NULL | | assistant only |
| llm_model | VARCHAR(100) | NULL | | |
| prompt_version | VARCHAR(50) | NULL | | e.g. `qa_v1` |
| latency_ms | INTEGER | NULL | | |
| input_tokens / output_tokens | INTEGER | NULL | | when provider reports them |
| metadata | JSONB | NN | '{}' | retrieval params, rewritten query, scope, scores |
| created_at | TIMESTAMPTZ | NN | now() | |

Index: `ix_messages_conv_created (conversation_id, created_at)`.

### 5.9 `message_sources`
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| message_id | UUID | NN | | FK messages ON DELETE CASCADE |
| chunk_id | UUID | NULL | | FK document_chunks ON DELETE SET NULL |
| material_id | UUID | NULL | | FK materials ON DELETE SET NULL |
| rank | SMALLINT | NN | | 1-based retrieval rank; U (message_id, rank) |
| label | VARCHAR(10) | NN | | `S1`, `S2`... as shown to the LLM |
| score | REAL | NN | | cosine similarity |
| cited | BOOLEAN | NN | false | true if the validated LLM output listed this label |
| material_title | VARCHAR(255) | NN | | snapshot so history survives deletions |
| page_start / page_end | INTEGER | NN | | snapshot |
| snippet | TEXT | NN | | first <= 500 chars of chunk (snapshot) |

### 5.10 `quizzes`
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| user_id | UUID | NN | | FK users ON DELETE CASCADE |
| course_id | UUID | NN | | FK courses ON DELETE CASCADE |
| topic_id | UUID | NULL | | FK topics ON DELETE SET NULL; NULL = whole course |
| title | VARCHAR(200) | NN | | |
| difficulty | TEXT | NN | 'mixed' | CHECK in `quiz_difficulty` |
| requested_count | SMALLINT | NN | | CHECK 1..20 |
| status | TEXT | NN | 'generating' | CHECK in `quiz_status` |
| error_code | VARCHAR(50) | NULL | | CHECK in `quiz_error_code` |
| error_message | TEXT | NULL | | |
| llm_provider / llm_model | VARCHAR | NULL | | |
| prompt_version | VARCHAR(50) | NULL | | |
| generation_params | JSONB | NN | '{}' | requested material ids, seeds, retries used |
| created_at / updated_at | TIMESTAMPTZ | NN | now() | |

Index: `ix_quizzes_user_course (user_id, course_id, created_at DESC)`.

### 5.11 `questions`
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| quiz_id | UUID | NN | | FK quizzes ON DELETE CASCADE |
| topic_id | UUID | NN | | FK topics ON DELETE CASCADE (deleting a topic deletes its questions and dependent answers - documented consequence) |
| position | SMALLINT | NN | | U (quiz_id, position) |
| question_text | TEXT | NN | | |
| options | JSONB | NN | | array of exactly 4 distinct strings; CHECK `jsonb_array_length(options)=4` |
| correct_index | SMALLINT | NN | | CHECK 0..3; **server-only until submission** |
| explanation | TEXT | NN | | server-only until submission |
| difficulty | TEXT | NN | | CHECK in (`easy`,`medium`,`hard`) |
| source_chunk_ids | UUID[] | NN | '{}' | chunk provenance; may dangle after material deletion (tolerated, filtered at read) |
| validation | JSONB | NN | '{}' | validator results (flags, grounding check outcome) |
| created_at | TIMESTAMPTZ | NN | now() | |

Index: `ix_questions_topic (topic_id)`.

### 5.12 `quiz_attempts`
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| quiz_id | UUID | NN | | FK quizzes ON DELETE CASCADE |
| user_id | UUID | NN | | FK users ON DELETE CASCADE |
| status | TEXT | NN | 'in_progress' | CHECK in `attempt_status` |
| started_at | TIMESTAMPTZ | NN | now() | |
| submitted_at | TIMESTAMPTZ | NULL | | |
| score | SMALLINT | NULL | | set on submit |
| max_score | SMALLINT | NN | | = number of questions |
| duration_seconds | INTEGER | NULL | | server computed from timestamps |

Constraints: partial unique index `ux_attempt_one_open (quiz_id, user_id) WHERE status='in_progress'`.
Indexes: `ix_attempts_user_submitted (user_id, submitted_at DESC)`.

### 5.13 `attempt_answers`
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| attempt_id | UUID | NN | | FK quiz_attempts ON DELETE CASCADE |
| question_id | UUID | NN | | FK questions ON DELETE CASCADE |
| selected_index | SMALLINT | NULL | | CHECK 0..3; NULL = skipped |
| is_correct | BOOLEAN | NN | | computed by backend only |
| time_taken_seconds | INTEGER | NULL | | client-reported, clamped to 0..3600; informational feature |
| answered_at | TIMESTAMPTZ | NN | now() | server time at submission |

Constraints: U (attempt_id, question_id). Index: `ix_answers_question (question_id)`.

### 5.14 `learning_events` (append-only)
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| user_id | UUID | NN | | FK users ON DELETE CASCADE |
| course_id | UUID | NN | | FK courses ON DELETE CASCADE |
| topic_id | UUID | NULL | | FK topics ON DELETE SET NULL |
| event_type | VARCHAR(50) | NN | | validated by app enum |
| entity_type | VARCHAR(50) | NULL | | e.g. `material`, `quiz_attempt` |
| entity_id | UUID | NULL | | |
| payload | JSONB | NN | '{}' | small facts only (counts, scores); never document text |
| occurred_at | TIMESTAMPTZ | NN | now() | |

Indexes: `ix_events_user_course_time (user_id, course_id, occurred_at)`, `ix_events_user_topic_time (user_id, topic_id, occurred_at)`, `ix_events_type (event_type)`. Rows are never updated; deleted only via parent cascade.

### 5.15 `topic_mastery`
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| user_id | UUID | NN | | FK users ON DELETE CASCADE |
| topic_id | UUID | NN | | FK topics ON DELETE CASCADE |
| course_id | UUID | NN | | *denorm*, FK courses ON DELETE CASCADE |
| mastery_score | NUMERIC(5,4) | NN | | CHECK 0..1 |
| confidence | NUMERIC(5,4) | NN | 0 | CHECK 0..1; `n/(n+k)` evidence measure |
| attempts_count | INTEGER | NN | 0 | answered questions |
| correct_count | INTEGER | NN | 0 | |
| last_attempt_at | TIMESTAMPTZ | NULL | | |
| estimator | TEXT | NN | | CHECK in `estimator` |
| model_version_id | UUID | NULL | | FK ml_model_versions ON DELETE SET NULL |
| computed_at | TIMESTAMPTZ | NN | now() | |

Constraints: U (user_id, topic_id). Index `ix_mastery_user_course (user_id, course_id)`. Upsert on recompute. Mastery history for charts is **derived** from `attempt_answers` (no snapshot table).

### 5.16 `recommendations`
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| user_id | UUID | NN | | FK users ON DELETE CASCADE |
| course_id | UUID | NN | | FK courses ON DELETE CASCADE |
| topic_id | UUID | NN | | FK topics ON DELETE CASCADE |
| material_id | UUID | NULL | | FK materials ON DELETE SET NULL |
| rec_type | TEXT | NN | | CHECK in `rec_type` |
| rank | SMALLINT | NN | | 1 = highest priority within batch |
| priority_score | NUMERIC(6,4) | NN | | |
| score_components | JSONB | NN | '{}' | each weighted term, for audit |
| reason_codes | JSONB | NN | '[]' | array of strings (`LOW_MASTERY`, ...) |
| explanation | TEXT | NN | | deterministic template text |
| status | TEXT | NN | 'active' | CHECK in `rec_status` |
| batch_id | UUID | NN | | groups one refresh run |
| model_version_id | UUID | NULL | | FK ml_model_versions ON DELETE SET NULL |
| generated_at | TIMESTAMPTZ | NN | now() | |
| acted_at | TIMESTAMPTZ | NULL | | |

Index: `ix_recs_user_course_status (user_id, course_id, status, rank)`. Refresh marks previous `active` rows `superseded`.

### 5.17 `study_plans`
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| user_id | UUID | NN | | FK users ON DELETE CASCADE |
| course_id | UUID | NN | | FK courses ON DELETE CASCADE |
| title | VARCHAR(200) | NN | | |
| start_date / end_date | DATE | NN | | CHECK end_date >= start_date; window <= 120 days |
| status | TEXT | NN | 'active' | CHECK in `plan_status` |
| generation_method | TEXT | NN | 'rule_based' | CHECK in `plan_method` |
| params | JSONB | NN | '{}' | `daily_minutes`, `study_weekdays` (0=Mon), `topic_ids`, `today` supplied by client |
| last_adjusted_at | TIMESTAMPTZ | NULL | | |
| created_at / updated_at | TIMESTAMPTZ | NN | now() | |

Constraint: partial unique index `ux_plan_one_active (user_id, course_id) WHERE status='active'`.

### 5.18 `study_tasks`
| Column | Type | Null | Default | Constraints / notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| plan_id | UUID | NN | | FK study_plans ON DELETE CASCADE |
| user_id | UUID | NN | | *denorm*, FK users ON DELETE CASCADE |
| topic_id | UUID | NN | | FK topics ON DELETE CASCADE |
| material_id | UUID | NULL | | FK materials ON DELETE SET NULL |
| recommendation_id | UUID | NULL | | FK recommendations ON DELETE SET NULL |
| title | VARCHAR(255) | NN | | |
| description | TEXT | NULL | | |
| task_type | TEXT | NN | | CHECK in `task_type` |
| due_date | DATE | NN | | within plan window |
| estimated_minutes | SMALLINT | NN | | CHECK 5..240 |
| status | TEXT | NN | 'pending' | CHECK in `task_status` |
| completed_at | TIMESTAMPTZ | NULL | | set when `completed` |
| position | INTEGER | NN | 0 | order within day |
| origin | TEXT | NN | 'generated' | CHECK in `task_origin` |
| created_at / updated_at | TIMESTAMPTZ | NN | now() | |

Indexes: `ix_tasks_plan_due (plan_id, due_date)`, `ix_tasks_user_status_due (user_id, status, due_date)`.

## 6. AI/ML tracking tables (part of the initial migration, used from Phase 4)

### 6.1 `ml_model_versions`
| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| model_name | VARCHAR(100) | NN | | `performance_predictor` |
| algorithm | VARCHAR(50) | NN | | `logistic_regression`, `decision_tree`, `random_forest` |
| version | VARCHAR(50) | NN | | `<model_name>-<UTC timestamp>-<short hash>`; U (model_name, version) |
| feature_schema_version | VARCHAR(20) | NN | | must match `ml/features.py::FEATURE_SCHEMA_VERSION` at load time |
| artifact_path | TEXT | NN | | relative to `DATA_DIR`, e.g. `models/<version>.joblib` |
| artifact_sha256 | CHAR(64) | NN | | verified on load |
| dataset_source | TEXT | NN | | CHECK in `dataset_source` (**provenance is mandatory**) |
| dataset_description | TEXT | NN | | what data, how many users/rows, time range |
| training_rows / validation_rows / test_rows | INTEGER | NN | | |
| hyperparameters | JSONB | NN | '{}' | |
| metrics | JSONB | NN | '{}' | test-set metrics produced by `ml/evaluate.py` |
| baseline_metrics | JSONB | NN | '{}' | same metrics for each baseline |
| code_version | VARCHAR(40) | NULL | | git commit |
| is_active | BOOLEAN | NN | false | partial unique index `ux_ml_one_active (model_name) WHERE is_active` |
| trained_at | TIMESTAMPTZ | NN | now() | |
| promoted_at | TIMESTAMPTZ | NULL | | |

### 6.2 `ml_predictions`
| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| id | UUID | NN | gen_random_uuid() | PK |
| user_id | UUID | NN | | FK users ON DELETE CASCADE |
| topic_id | UUID | NN | | FK topics ON DELETE CASCADE |
| model_version_id | UUID | NN | | FK ml_model_versions ON DELETE RESTRICT |
| purpose | TEXT | NN | | CHECK in `prediction_purpose` |
| features | JSONB | NN | | exact feature vector used (reproducibility) |
| predicted_probability | NUMERIC(5,4) | NN | | P(correct) |
| attempt_answer_id | UUID | NULL | | FK attempt_answers ON DELETE SET NULL; filled when a `question_outcome` prediction meets reality |
| created_at | TIMESTAMPTZ | NN | now() | |

Index: `ix_pred_user_topic_time (user_id, topic_id, created_at)`. Realised-outcome linkage lets real calibration/accuracy be evaluated later without fabricating anything.

## 7. Tables added beyond the brief's list (justification)

| Table | Why it is not optional |
|---|---|
| `topic_prerequisites` | Brief requires "consider topic prerequisites where available" (recommendations) and hierarchical topics alone cannot express prerequisites |
| `ml_model_versions` | Brief requires "versioned model artefacts" and "model persistence" |
| `ml_predictions` | Brief requires "prediction tracking" |

No `llm_calls` table: per-message and per-quiz provenance columns are sufficient for MVP (avoids an unnecessary table).

## 8. Future tables (NOT in the initial migration)

| Phase | Tables | Purpose |
|---|---|---|
| 8 Auth | `refresh_tokens (id, user_id, token_hash, expires_at, revoked_at, created_at, user_agent)` | Rotating refresh tokens (hash only) |
| 10 Meetings | `lecture_recordings (id, user_id, course_id, title, storage_path, duration_seconds, status)`, `lecture_transcripts (id, recording_id, language, full_text, segments JSONB)`, `lecture_summaries (id, recording_id, summary, key_concepts JSONB, prompt_version)`, `lecture_action_items (id, recording_id, text, due_date, status)` | Lecture/meeting intelligence extension; transcript chunks may reuse `document_chunks` via a nullable `transcript_id` added then |

## 9. Initial migration and seed checklist
1. Create tables in dependency order: users, courses, enrollments, topics (+ composite unique), topic_prerequisites, materials, document_chunks, conversations, messages, message_sources, quizzes, questions, quiz_attempts, attempt_answers, learning_events, ml_model_versions, topic_mastery, ml_predictions, recommendations, study_plans, study_tasks.
2. Create partial/expression indexes with `op.execute` where SQLAlchemy cannot express them.
3. No seed data in migrations. Single-user seed happens in app startup. Demo data comes from `scripts/seed_demo.py`.
4. Migration test: `alembic upgrade head` then `alembic downgrade base` then `upgrade head` on an empty DB (CI).

## 10. Acceptance criteria
- All tables, columns and constraints above exist after `alembic upgrade head`; ORM models match migrations (`alembic check` clean).
- Constraint tests: duplicate sibling topic, cross-course parent, cross-course material topic, two in-progress attempts, two active plans, options length != 4 each fail at DB level.
- Cascade tests: delete course removes all dependants; delete material removes chunks and leaves `message_sources` snapshots with NULL FKs.
