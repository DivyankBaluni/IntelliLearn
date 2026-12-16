"""Stage 3 adaptive recommendation progression tests (Phases A, B, C)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.enums import EventType
from app.main import create_app
from app.modules.analytics.models import LearningEvent, TopicMastery
from app.modules.topics.models import Topic, TopicPrerequisite
from app.modules.users.service import ensure_single_user

_WEB_HEADERS = {"X-IntelliLearn-Client": "web"}


def test_adaptive_recommendations_progress_from_phase_a_to_c(
    test_settings: Settings, db_tx: Session
) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db] = lambda: db_tx
    user = ensure_single_user(db_tx, test_settings)

    with TestClient(app, base_url="http://127.0.0.1") as client:
        cid = client.post(
            "/api/v1/courses",
            json={"title": f"Adaptive-OS-{uuid.uuid4()}"},
            headers=_WEB_HEADERS,
        ).json()["id"]
        course_uuid = uuid.UUID(cid)

        t_intro = Topic(
            course_id=course_uuid,
            title="Process Basics",
            complexity="low",
            importance_score=0.7,
            estimated_minutes=30,
        )
        t_sched = Topic(
            course_id=course_uuid,
            title="CPU Scheduling",
            complexity="medium",
            importance_score=0.8,
            estimated_minutes=45,
        )
        t_deadlock = Topic(
            course_id=course_uuid,
            title="Deadlock Avoidance",
            complexity="high",
            importance_score=0.9,
            estimated_minutes=75,
        )
        db_tx.add_all([t_intro, t_sched, t_deadlock])
        db_tx.flush()
        db_tx.add(TopicPrerequisite(topic_id=t_deadlock.id, prerequisite_topic_id=t_intro.id))
        db_tx.flush()

        # Phase A: No quiz history -> accessible low-complexity topic ranked first
        r1 = client.post(
            f"/api/v1/courses/{cid}/recommendations/refresh",
            headers=_WEB_HEADERS,
        )
        assert r1.status_code == 201
        items1 = r1.json()["items"]
        titles1 = [it["topic_title"] for it in items1]
        assert "General" not in titles1
        assert "Deadlock Avoidance" not in titles1
        assert items1[0]["topic_title"] == "Process Basics"
        assert items1[0]["category_label"] == "Start here"
        assert "Deadlock Avoidance" in items1[0]["unlocks_titles"]
        assert "baseline_beta_decay" not in items1[0]["explanation"].lower()
        assert "material_exam_evidence" in items1[0]
        assert "external_exam_evidence" in items1[0]

        # Phase B/C: Master Process Basics -> suppressed; Deadlock Avoidance unlocks
        db_tx.add(
            TopicMastery(
                user_id=user.id,
                course_id=course_uuid,
                topic_id=t_intro.id,
                mastery_score=Decimal("0.9000"),
                confidence=Decimal("0.8500"),
                attempts_count=6,
                correct_count=5,
                estimator="baseline_beta_decay_v1",
                last_attempt_at=datetime.now(UTC),
            )
        )
        # Weak mastery on CPU Scheduling (0.40) -> high priority practice/revision
        db_tx.add(
            TopicMastery(
                user_id=user.id,
                course_id=course_uuid,
                topic_id=t_sched.id,
                mastery_score=Decimal("0.4000"),
                confidence=Decimal("0.6000"),
                attempts_count=4,
                correct_count=1,
                estimator="baseline_beta_decay_v1",
                last_attempt_at=datetime.now(UTC),
            )
        )
        db_tx.flush()

        r2 = client.post(
            f"/api/v1/courses/{cid}/recommendations/refresh",
            headers=_WEB_HEADERS,
        )
        assert r2.status_code == 201
        items2 = r2.json()["items"]
        titles2 = [it["topic_title"] for it in items2]
        # Mastered Process Basics is suppressed
        assert "Process Basics" not in titles2
        # CPU Scheduling (weak) and Deadlock Avoidance (unlocked challenge) are present
        assert "CPU Scheduling" in titles2
        assert "Deadlock Avoidance" in titles2
        dl_item = next(it for it in items2 if it["topic_title"] == "Deadlock Avoidance")
        assert dl_item["category_label"] == "Challenge yourself"
        assert "Process Basics" in dl_item["prerequisite_titles"]

        # Study Partner question on an unassessed topic does NOT mark it weak_mastery
        t_mem = Topic(
            course_id=course_uuid,
            title="Memory Allocation",
            complexity="low",
            importance_score=0.5,
            estimated_minutes=30,
        )
        db_tx.add(t_mem)
        db_tx.flush()
        db_tx.add(
            LearningEvent(
                user_id=user.id,
                course_id=course_uuid,
                topic_id=t_mem.id,
                event_type=EventType.QUESTION_ASKED.value,
                entity_type="message",
                entity_id=uuid.uuid4(),
                payload={"mode": "qa"},
            )
        )
        db_tx.flush()
        r3 = client.post(
            f"/api/v1/courses/{cid}/recommendations/refresh",
            headers=_WEB_HEADERS,
        )
        assert r3.status_code == 201
        mem_item = next(it for it in r3.json()["items"] if it["topic_title"] == "Memory Allocation")
        assert "weak_mastery" not in mem_item["reason_codes"]
        assert mem_item["score_components"]["study_partner_questions"] == 1.0
