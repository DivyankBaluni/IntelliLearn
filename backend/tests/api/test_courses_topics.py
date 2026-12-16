"""T-106 CRS-1..6, TOP-1..6, and AC-LMS-1..3 API tests."""

import uuid
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.main import create_app
from app.modules.analytics.models import TopicMastery
from app.modules.materials.models import Material
from app.modules.users.models import User
from app.modules.users.service import ensure_single_user

_WEB_HEADERS = {"X-IntelliLearn-Client": "web"}


def _make_client(test_settings: Settings, db_tx: Session) -> TestClient:
    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db] = lambda: db_tx
    return TestClient(app, base_url="http://127.0.0.1")


def test_course_crud_general_topic_and_storage_cleanup(
    test_settings: Settings, db_tx: Session, tmp_path: Path
) -> None:
    """CRS-1..5, AC-LMS-1, AC-LMS-3: create, list, update, delete course + files/index."""
    cfg = test_settings.model_copy(update={"data_dir": tmp_path})
    with _make_client(cfg, db_tx) as client:
        # CRS-1: Create course
        os_title = f"Operating Systems {uuid.uuid4().hex[:6]}"
        r = client.post(
            "/api/v1/courses",
            json={"title": os_title, "code": "CSC301"},
            headers=_WEB_HEADERS,
        )
        assert r.status_code == 201
        course = r.json()
        cid = course["id"]
        assert course["counts"]["topics"] == 1

        # AC-LMS-1: Duplicate title -> 409 duplicate_course
        dup = client.post(
            "/api/v1/courses",
            json={"title": os_title},
            headers=_WEB_HEADERS,
        )
        assert dup.status_code == 409
        assert dup.json()["error"]["code"] == "duplicate_course"

        # CRS-2: List
        listed = client.get("/api/v1/courses").json()
        assert listed["total"] >= 1
        assert any(item["id"] == cid for item in listed["items"])

        # CRS-3 & CRS-4: Get & Patch
        assert client.get(f"/api/v1/courses/{cid}").status_code == 200
        patched = client.patch(
            f"/api/v1/courses/{cid}",
            json={"description": "Core OS concepts"},
            headers=_WEB_HEADERS,
        )
        assert patched.status_code == 200
        assert patched.json()["description"] == "Core OS concepts"

        # Verify General topic exists
        topics = client.get(f"/api/v1/courses/{cid}/topics").json()["items"]
        assert len(topics) == 1
        assert topics[0]["title"] == "General"
        assert topics[0]["is_default"] is True

        # AC-LMS-3: Place upload dir and index file, then delete course
        user = ensure_single_user(db_tx, cfg)
        up_dir = tmp_path / "uploads" / str(user.id) / cid
        up_dir.mkdir(parents=True, exist_ok=True)
        (up_dir / "sample.pdf").write_bytes(b"%PDF-1.4")
        idx_dir = tmp_path / "indexes" / str(user.id)
        idx_dir.mkdir(parents=True, exist_ok=True)
        idx_file = idx_dir / f"{cid}.faiss"
        idx_file.write_bytes(b"faiss")

        del_res = client.delete(f"/api/v1/courses/{cid}", headers=_WEB_HEADERS)
        assert del_res.status_code == 204
        assert not up_dir.exists()
        assert not idx_file.exists()
        assert client.get(f"/api/v1/courses/{cid}").status_code == 404


def test_topics_tree_cycles_prerequisites_and_cascade_delete(
    test_settings: Settings, db_tx: Session
) -> None:
    """TOP-1..6, AC-LMS-2: tree, topic cycle, prerequisites DAG/cycle, delete rules."""
    with _make_client(test_settings, db_tx) as client:
        c1 = client.post("/api/v1/courses", json={"title": "C1"}, headers=_WEB_HEADERS).json()
        c2 = client.post("/api/v1/courses", json={"title": "C2"}, headers=_WEB_HEADERS).json()
        cid1, cid2 = c1["id"], c2["id"]

        # Create root topic A and child B -> C
        t_a = client.post(
            f"/api/v1/courses/{cid1}/topics", json={"title": "Processes"}, headers=_WEB_HEADERS
        ).json()
        t_b = client.post(
            f"/api/v1/courses/{cid1}/topics",
            json={"title": "Threads", "parent_topic_id": t_a["id"]},
            headers=_WEB_HEADERS,
        ).json()
        t_c = client.post(
            f"/api/v1/courses/{cid1}/topics",
            json={"title": "Mutex", "parent_topic_id": t_b["id"]},
            headers=_WEB_HEADERS,
        ).json()

        # TOP-2: tree=true nests B under A and C under B
        tree = client.get(f"/api/v1/courses/{cid1}/topics?tree=true").json()["items"]
        a_node = next(n for n in tree if n["id"] == t_a["id"])
        assert a_node["children"][0]["id"] == t_b["id"]
        assert a_node["children"][0]["children"][0]["id"] == t_c["id"]

        # AC-LMS-2: moving A under C -> 409 topic_cycle
        cyc = client.patch(
            f"/api/v1/topics/{t_a['id']}",
            json={"parent_topic_id": t_c["id"]},
            headers=_WEB_HEADERS,
        )
        assert cyc.status_code == 409
        assert cyc.json()["error"]["code"] == "topic_cycle"

        # TOP-6: valid prereq A <- B
        ok_pr = client.put(
            f"/api/v1/topics/{t_b['id']}/prerequisites",
            json={"prerequisite_topic_ids": [t_a["id"]]},
            headers=_WEB_HEADERS,
        )
        assert ok_pr.status_code == 200
        assert ok_pr.json()["prerequisite_topic_ids"] == [t_a["id"]]

        # Cycle prereq B <- A -> 409 prerequisite_cycle
        bad_pr = client.put(
            f"/api/v1/topics/{t_a['id']}/prerequisites",
            json={"prerequisite_topic_ids": [t_b["id"]]},
            headers=_WEB_HEADERS,
        )
        assert bad_pr.status_code == 409
        assert bad_pr.json()["error"]["code"] == "prerequisite_cycle"

        # Cross-course prereq -> 422 cross_course_prerequisite
        t_other = client.post(
            f"/api/v1/courses/{cid2}/topics", json={"title": "Other"}, headers=_WEB_HEADERS
        ).json()
        x_pr = client.put(
            f"/api/v1/topics/{t_a['id']}/prerequisites",
            json={"prerequisite_topic_ids": [t_other["id"]]},
            headers=_WEB_HEADERS,
        )
        assert x_pr.status_code == 422
        assert x_pr.json()["error"]["code"] == "cross_course_prerequisite"

        # TOP-5: default General topic protected
        gen = next(
            t
            for t in client.get(f"/api/v1/courses/{cid1}/topics").json()["items"]
            if t["is_default"]
        )
        assert (
            client.delete(f"/api/v1/topics/{gen['id']}", headers=_WEB_HEADERS).json()["error"][
                "code"
            ]
            == "default_topic_protected"
        )

        # TOP-5: non-empty without cascade -> 409 topic_not_empty; with cascade=true -> 204
        assert client.delete(f"/api/v1/topics/{t_a['id']}", headers=_WEB_HEADERS).status_code == 409
        assert (
            client.delete(
                f"/api/v1/topics/{t_a['id']}?cascade=true", headers=_WEB_HEADERS
            ).status_code
            == 204
        )
        assert client.get(f"/api/v1/topics/{t_c['id']}").status_code == 404


def test_course_progress_arithmetic(test_settings: Settings, db_tx: Session) -> None:
    """CRS-6: progress reports eligible/mastered/unassessed topics accurately."""
    with _make_client(test_settings, db_tx) as client:
        course = client.post("/api/v1/courses", json={"title": "ML"}, headers=_WEB_HEADERS).json()
        cid = course["id"]
        t1 = client.post(
            f"/api/v1/courses/{cid}/topics", json={"title": "T1"}, headers=_WEB_HEADERS
        ).json()
        t2 = client.post(
            f"/api/v1/courses/{cid}/topics", json={"title": "T2"}, headers=_WEB_HEADERS
        ).json()

        user: User = ensure_single_user(db_tx, test_settings)
        for idx, tid in enumerate((t1["id"], t2["id"])):
            db_tx.add(
                Material(
                    course_id=cid,
                    topic_id=tid,
                    uploaded_by=user.id,
                    title=f"M{idx}",
                    original_filename=f"m{idx}.pdf",
                    storage_path=f"uploads/m{idx}.pdf",
                    file_size_bytes=100,
                    sha256=str(idx) * 64,
                    status="ready",
                )
            )
        db_tx.add(
            TopicMastery(
                user_id=user.id,
                course_id=cid,
                topic_id=t1["id"],
                mastery_score=Decimal("0.8500"),
                confidence=Decimal("0.5000"),
                attempts_count=5,
                correct_count=4,
                estimator="baseline_beta_decay_v1",
            )
        )
        db_tx.flush()

        prog = client.get(f"/api/v1/courses/{cid}/progress").json()
        assert prog["topics_total"] == 3  # General + T1 + T2
        assert prog["topics_mastered"] == 1
        assert prog["topics_unassessed"] == 1
        assert prog["materials_ready"] == 2
        assert prog["overall_percent"] == 50.0
