# IntelliLearn — Product Requirements Specification (Evolution)

**Status:** Authoritative for Multi-User Evolution (Stages 1–9)
**Date:** 2026-12-08

---

## 1. Fixed Product Decisions

| Area | Decision |
|---|---|
| Authentication | Email-based authentication (registration, verification, login/logout, persistent sessions, password reset) |
| Database | PostgreSQL 15+ with reversible Alembic migrations |
| Planner architecture | One global timetable across all subjects |
| Planner presentation | Global timetable with subject-wise views and filters |
| Availability | Hybrid: recurring weekly availability + date-specific exceptions |
| Exam relevance | Uploaded study materials and relevant web-search evidence (kept separate, cited) |
| Recommendations | Adaptive, topic-level, evidence-based recommendations |
| Learning progression | Begin with accessible topics; progressively introduce harder topics |
| Frontend | Existing vanilla HTML/CSS/JavaScript (no React, Next.js, Bootstrap, Tailwind) |
| Backend | Existing FastAPI modular monolith |
| AI | Retain `LLMProvider` abstraction (`GroqProvider` + `FakeLLMProvider`) |
| Design | Retain and refine IntelliLearn Paper Light & Graphite Dark visual identity |

---

## 2. Functional Requirements by Stage

### Stage 1 — Multi-User Authentication & Data Isolation
- **FR-1.1:** Email registration (`POST /api/v1/auth/register`) with case-insensitive unique email, argon2id password hashing (min 12 chars), and email verification token issuance.
- **FR-1.2:** Email verification (`POST /api/v1/auth/verify-email` and resend endpoint).
- **FR-1.3:** Login (`POST /api/v1/auth/login`) returning short-lived JWT access token + HttpOnly refresh cookie (with rotation & theft-detection family revocation) and Logout (`POST /api/v1/auth/logout`).
- **FR-1.4:** Forgot-password (`POST /api/v1/auth/forgot-password`) and Reset-password (`POST /api/v1/auth/reset-password`) with single-use hashed tokens and session revocation.
- **FR-1.5:** Strict backend user isolation across all resources (courses, topics, materials, conversations, quizzes, attempts, mastery, recommendations, availability, global study plans/sessions). Foreign resources return `404`.
- **FR-1.6:** Preserve `AUTH_MODE=single_user` compatibility for existing single-user tests while making `AUTH_MODE=jwt` full-featured for multi-user.

### Stage 2 — Intelligent Material Processing & Topic Classification
- **FR-2.1:** Extract document structure (headings, sections, page ranges) during ingestion.
- **FR-2.2:** Automatically classify meaningful topics & subtopics from uploaded content (no silent "General" fallback for meaningful content).
- **FR-2.3:** Store topic intelligence: description, parent/subtopics, source material & page references, key concepts, complexity (`low`/`medium`/`hard` or `easy`/`medium`/`hard`), prerequisite suggestions, estimated study duration, classification confidence, processing status.
- **FR-2.4:** Detect and consolidate/merge duplicate topics; allow user review, renaming, merging, and correction of uncertain classifications.
- **FR-2.5:** Separate exam relevance into Channel A (uploaded-material evidence: repetition, headings, definitions/formulas/examples) and Channel B (external web-search evidence with source URL, retrieval date, topic mapping, confidence, or explicit "unavailable" notice).

### Stage 3 — Adaptive Recommendation Engine
- **FR-3.1:** Phase A (Immediate post-ingestion): Recommend accessible foundational topics (low-to-moderate complexity, satisfied prerequisites, exam relevance/coverage) without requiring quiz history.
- **FR-3.2:** Phase B (Active learning): Incorporate quiz attempts, incorrect answers, repeated mistakes, Study Partner conversations, viewed materials, task completion, and time since last revision.
- **FR-3.3:** Phase C (Progressive difficulty): Unlock harder topics as prerequisites are covered; recommend revision for weak/decaying mastery; avoid spamming mastered topics.
- **FR-3.4:** Support clear categories (`Start here`, `Strengthen fundamentals`, `Practice`, `Learn next`, `Revise`, `Challenge`, `Exam prep`) with human-readable explanations, traceable evidence, time estimates, and direct actions.

### Stage 4 — Global Study Planner & Availability System
- **FR-4.1:** Hybrid availability configuration: recurring weekly availability (weekdays, time ranges, preferred/min/max session duration, break minutes) + date-specific exceptions (one-time free blocks, busy periods, holidays, unavailable dates).
- **FR-4.2:** One global timetable per user across all subjects (replacing isolated per-course schedules).
- **FR-4.3:** Realistic time-slotted sessions (`date`, `start_time`, `end_time`, `subject`, `topic`, `session_type`: `learning`/`practice`/`revision`/`assessment`, `status`).
- **FR-4.4:** No overlapping sessions; never schedule into unavailable time; respect prerequisites and exam dates; report unscheduled work clearly when constraints are impossible.
- **FR-4.5:** "Adjust from today" preserves completed sessions and historical activity, recalculates only future sessions across all subjects, and previews significant changes.
- **FR-4.6:** Global views (Today, Day, Week, Subject-wise filter, All-subject overview) and full session actions (start, complete, skip, reschedule, edit duration/topic, manual session, delete, reopen).

### Stage 5–9 — Integration, UI/UX, Security, E2E & Quality Gate
- **FR-5.1:** Unified topic identity and event flow across Material → Topic → Recommendation → Study Partner → Quiz → Mastery → Global Planner → Analytics.
- **FR-6.1:** Polished, responsive, accessible UI in Paper Light & Graphite Dark across all 10 priority surfaces.
- **FR-7.1:** Security, reliability, rate limiting, safe retries, and query efficiency.
- **FR-8.1:** Two-account E2E verification + edge cases + Playwright multi-viewport verification (`1440×900`, `1366×768`, `768×1024`, `390×844`).
