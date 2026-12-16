"""Topics service: ownership, tree, cycle detection, prerequisites, and cascade delete."""

import uuid
from collections import defaultdict

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import MaterialStatus
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.modules.courses.models import Course
from app.modules.courses.service import get_owned_course
from app.modules.materials.models import DocumentChunk, Material
from app.modules.topics.models import Topic, TopicPrerequisite
from app.modules.topics.schemas import (
    ExamEvidenceRefreshOut,
    TopicCreate,
    TopicListOut,
    TopicMergeIn,
    TopicOut,
    TopicPrerequisitesIn,
    TopicUpdate,
)
from app.modules.users.models import User
from app.rag.exam_evidence import fetch_external_exam_evidence

_MAX_TOPICS_PER_COURSE = 500


def get_owned_topic(db: Session, user: User, topic_id: uuid.UUID) -> Topic:
    """Return topic if its course is owned by the user; raise NotFoundError (404) otherwise."""
    topic = db.get(Topic, topic_id)
    if topic is None:
        raise NotFoundError("Topic not found.")
    get_owned_course(db, user, topic.course_id)
    return topic


def _prereq_map(db: Session, topic_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[uuid.UUID]]:
    if not topic_ids:
        return {}
    rows = db.execute(
        select(TopicPrerequisite.topic_id, TopicPrerequisite.prerequisite_topic_id).where(
            TopicPrerequisite.topic_id.in_(topic_ids)
        )
    ).all()
    mapping: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for tid, pid in rows:
        mapping[tid].append(pid)
    return mapping


def _ready_content_topic_ids(db: Session, course_id: uuid.UUID) -> set[uuid.UUID]:
    ready_mats = db.execute(
        select(Material.topic_id, Material.classification_summary).where(
            Material.course_id == course_id,
            Material.status == MaterialStatus.READY.value,
        )
    ).all()
    out: set[uuid.UUID] = set()
    for tid, summary in ready_mats:
        if tid is not None:
            out.add(tid)
        if isinstance(summary, dict):
            raw_tids = summary.get("topic_ids")
            if isinstance(raw_tids, list):
                for raw_tid in raw_tids:
                    try:
                        out.add(uuid.UUID(str(raw_tid)))
                    except ValueError:
                        continue
    chunk_tids = (
        db.execute(
            select(DocumentChunk.topic_id)
            .join(Material, Material.id == DocumentChunk.material_id)
            .where(
                Material.course_id == course_id,
                Material.status == MaterialStatus.READY.value,
                DocumentChunk.topic_id.is_not(None),
            )
        )
        .scalars()
        .all()
    )
    out.update(tid for tid in chunk_tids if tid is not None)
    return out


def _to_topic_out(
    topic: Topic,
    prereq_ids: list[uuid.UUID],
    *,
    has_ready_content: bool = False,
    children: list[TopicOut] | None = None,
) -> TopicOut:
    return TopicOut(
        id=topic.id,
        course_id=topic.course_id,
        parent_topic_id=topic.parent_topic_id,
        title=topic.title,
        description=topic.description,
        position=topic.position,
        is_default=topic.is_default,
        complexity=topic.complexity,
        importance_score=float(topic.importance_score),
        estimated_minutes=int(topic.estimated_minutes),
        classification_confidence=float(topic.classification_confidence),
        classification_status=topic.classification_status,
        key_concepts=list(topic.key_concepts or []),
        source_pages=list(topic.source_pages or []),
        material_exam_evidence=dict(topic.material_exam_evidence or {}),
        external_exam_evidence=dict(topic.external_exam_evidence or {}),
        prerequisite_topic_ids=prereq_ids,
        has_ready_content=has_ready_content,
        children=children,
    )


def create_topic(
    db: Session,
    user: User,
    course_id: uuid.UUID,
    payload: TopicCreate,
) -> TopicOut:
    """Create a topic inside an owned course (TOP-1)."""
    get_owned_course(db, user, course_id)

    count = int(
        db.execute(
            select(func.count()).select_from(Topic).where(Topic.course_id == course_id)
        ).scalar_one()
        or 0
    )
    if count >= _MAX_TOPICS_PER_COURSE:
        raise ConflictError("Maximum topics per course reached.", code="topic_limit_reached")

    if payload.parent_topic_id is not None:
        parent = db.get(Topic, payload.parent_topic_id)
        if parent is None or parent.course_id != course_id:
            raise NotFoundError("Parent topic not found.")

    topic = Topic(
        course_id=course_id,
        parent_topic_id=payload.parent_topic_id,
        title=payload.title,
        description=payload.description,
        position=payload.position,
        is_default=False,
        complexity=payload.complexity.value,
        estimated_minutes=payload.estimated_minutes,
        key_concepts=payload.key_concepts,
    )
    db.add(topic)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "A sibling topic with this title already exists.",
            code="duplicate_topic",
        ) from exc

    db.refresh(topic)
    return _to_topic_out(topic, [])


def list_topics(
    db: Session,
    user: User,
    course_id: uuid.UUID,
    *,
    tree: bool = False,
    include_default: bool = True,
) -> TopicListOut:
    """List topics for an owned course flat or as a nested tree (TOP-2)."""
    get_owned_course(db, user, course_id)
    rows = list(
        db.execute(
            select(Topic)
            .where(Topic.course_id == course_id)
            .order_by(Topic.position.asc(), Topic.title.asc())
        )
        .scalars()
        .all()
    )
    ready_tids = _ready_content_topic_ids(db, course_id)
    if not include_default:
        non_default_exist = any(not t.is_default for t in rows)
        if non_default_exist:
            rows = [
                t
                for t in rows
                if not (
                    t.is_default and t.title.strip().lower() == "general" and t.id not in ready_tids
                )
            ]
    prereqs = _prereq_map(db, [t.id for t in rows])

    if not tree:
        return TopicListOut(
            items=[
                _to_topic_out(
                    t,
                    prereqs.get(t.id, []),
                    has_ready_content=t.id in ready_tids,
                )
                for t in rows
            ]
        )

    nodes: dict[uuid.UUID, TopicOut] = {
        t.id: _to_topic_out(
            t,
            prereqs.get(t.id, []),
            has_ready_content=t.id in ready_tids,
            children=[],
        )
        for t in rows
    }
    roots: list[TopicOut] = []
    for t in rows:
        node = nodes[t.id]
        if t.parent_topic_id is not None and t.parent_topic_id in nodes:
            parent_node = nodes[t.parent_topic_id]
            if parent_node.children is not None:
                parent_node.children.append(node)
        else:
            roots.append(node)
    return TopicListOut(items=roots)


def get_topic(db: Session, user: User, topic_id: uuid.UUID) -> TopicOut:
    """Get a single owned topic with its prerequisites (TOP-3)."""
    topic = get_owned_topic(db, user, topic_id)
    prereqs = _prereq_map(db, [topic.id])
    return _to_topic_out(topic, prereqs.get(topic.id, []))


def _assert_no_parent_cycle(
    db: Session,
    topic_id: uuid.UUID,
    new_parent_id: uuid.UUID,
    course_id: uuid.UUID,
) -> None:
    if new_parent_id == topic_id:
        raise ConflictError("A topic cannot be its own parent.", code="topic_cycle")

    course_topics = db.execute(
        select(Topic.id, Topic.parent_topic_id).where(Topic.course_id == course_id)
    ).all()
    parent_by_id = {row.id: row.parent_topic_id for row in course_topics}
    if new_parent_id not in parent_by_id:
        raise NotFoundError("Parent topic not found.")

    cursor: uuid.UUID | None = new_parent_id
    visited: set[uuid.UUID] = set()
    while cursor is not None:
        if cursor == topic_id:
            raise ConflictError(
                "Moving topic under its own descendant creates a cycle.",
                code="topic_cycle",
            )
        if cursor in visited:
            break
        visited.add(cursor)
        cursor = parent_by_id.get(cursor)


def update_topic(
    db: Session,
    user: User,
    topic_id: uuid.UUID,
    payload: TopicUpdate,
) -> TopicOut:
    """Update a topic, checking parent-cycle and sibling uniqueness (TOP-4)."""
    topic = get_owned_topic(db, user, topic_id)

    if "parent_topic_id" in payload.model_fields_set:
        if payload.parent_topic_id is not None:
            _assert_no_parent_cycle(db, topic.id, payload.parent_topic_id, topic.course_id)
        topic.parent_topic_id = payload.parent_topic_id
    if "title" in payload.model_fields_set and payload.title is not None:
        topic.title = payload.title
    if "description" in payload.model_fields_set:
        topic.description = payload.description
    if "position" in payload.model_fields_set and payload.position is not None:
        topic.position = payload.position
    if "complexity" in payload.model_fields_set and payload.complexity is not None:
        topic.complexity = payload.complexity.value
    if "estimated_minutes" in payload.model_fields_set and payload.estimated_minutes is not None:
        topic.estimated_minutes = payload.estimated_minutes
    if (
        "classification_status" in payload.model_fields_set
        and payload.classification_status is not None
    ):
        topic.classification_status = payload.classification_status.value
    if "key_concepts" in payload.model_fields_set and payload.key_concepts is not None:
        topic.key_concepts = [k.strip() for k in payload.key_concepts if k.strip()][:20]

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "A sibling topic with this title already exists.",
            code="duplicate_topic",
        ) from exc

    db.refresh(topic)
    prereqs = _prereq_map(db, [topic.id])
    return _to_topic_out(topic, prereqs.get(topic.id, []))


def _collect_subtree_ids(db: Session, root_id: uuid.UUID, course_id: uuid.UUID) -> list[uuid.UUID]:
    rows = db.execute(
        select(Topic.id, Topic.parent_topic_id).where(Topic.course_id == course_id)
    ).all()
    children_map: dict[uuid.UUID | None, list[uuid.UUID]] = defaultdict(list)
    for tid, pid in rows:
        children_map[pid].append(tid)

    order: list[uuid.UUID] = []

    def dfs(node: uuid.UUID) -> None:
        for child in children_map.get(node, []):
            dfs(child)
        order.append(node)

    dfs(root_id)
    return order


def delete_topic(
    db: Session,
    user: User,
    topic_id: uuid.UUID,
    *,
    cascade: bool = False,
    settings: Settings,
) -> None:
    """Delete a topic; blocks default topic and non-empty topics unless cascade=True (TOP-5)."""
    topic = get_owned_topic(db, user, topic_id)
    if topic.is_default:
        raise ConflictError(
            "Default General topic cannot be deleted.",
            code="default_topic_protected",
        )

    has_children = (
        db.execute(
            select(func.count()).select_from(Topic).where(Topic.parent_topic_id == topic.id)
        ).scalar_one()
        or 0
    ) > 0
    has_materials = (
        db.execute(
            select(func.count()).select_from(Material).where(Material.topic_id == topic.id)
        ).scalar_one()
        or 0
    ) > 0

    if not cascade and (has_children or has_materials):
        raise ConflictError(
            "Topic has child topics or materials; pass cascade=true to delete.",
            code="topic_not_empty",
        )

    subtree_ids = _collect_subtree_ids(db, topic.id, topic.course_id)
    materials = (
        db.execute(select(Material).where(Material.topic_id.in_(subtree_ids))).scalars().all()
    )
    data_dir = settings.resolved_data_dir
    for mat in materials:
        file_path = (data_dir / mat.storage_path).resolve()
        if file_path.exists() and data_dir.resolve() in file_path.parents:
            file_path.unlink(missing_ok=True)
        db.delete(mat)
    db.flush()

    for tid in subtree_ids:
        db.execute(delete(Topic).where(Topic.id == tid))
    db.commit()


def set_prerequisites(
    db: Session,
    user: User,
    topic_id: uuid.UUID,
    payload: TopicPrerequisitesIn,
) -> TopicOut:
    """Replace prerequisite set for a topic, enforcing same-course and DAG acyclicity (TOP-6)."""
    topic = get_owned_topic(db, user, topic_id)
    unique_prereqs = list(dict.fromkeys(payload.prerequisite_topic_ids))

    if topic.id in unique_prereqs:
        raise ConflictError("A topic cannot require itself.", code="prerequisite_cycle")

    if unique_prereqs:
        found = db.execute(
            select(Topic.id, Topic.course_id, Course.owner_id)
            .join(Course, Course.id == Topic.course_id)
            .where(Topic.id.in_(unique_prereqs))
        ).all()
        found_map = {row.id: (row.course_id, row.owner_id) for row in found}
        for pid in unique_prereqs:
            if pid not in found_map or found_map[pid][1] != user.id:
                raise NotFoundError("Prerequisite topic not found.")
            if found_map[pid][0] != topic.course_id:
                raise ValidationFailedError(
                    "Prerequisites must belong to the same course.",
                    code="cross_course_prerequisite",
                )

        # Build course prerequisite graph with proposed edges for `topic.id`
        course_topic_ids = (
            db.execute(select(Topic.id).where(Topic.course_id == topic.course_id)).scalars().all()
        )
        existing_edges = db.execute(
            select(TopicPrerequisite.topic_id, TopicPrerequisite.prerequisite_topic_id).where(
                TopicPrerequisite.topic_id.in_(course_topic_ids)
            )
        ).all()
        graph: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
        for tid, pid in existing_edges:
            if tid != topic.id:
                graph[tid].append(pid)
        graph[topic.id] = list(unique_prereqs)

        # Cycle check: if `topic.id` is reachable from any of its prerequisites, cycle exists
        stack = list(unique_prereqs)
        visited: set[uuid.UUID] = set()
        while stack:
            curr = stack.pop()
            if curr == topic.id:
                raise ConflictError(
                    "Prerequisite relationship would create a cycle.",
                    code="prerequisite_cycle",
                )
            if curr in visited:
                continue
            visited.add(curr)
            stack.extend(graph.get(curr, []))

    db.execute(delete(TopicPrerequisite).where(TopicPrerequisite.topic_id == topic.id))
    for pid in unique_prereqs:
        db.add(TopicPrerequisite(topic_id=topic.id, prerequisite_topic_id=pid))
    db.commit()
    return _to_topic_out(topic, unique_prereqs)


def get_prerequisites(
    db: Session,
    user: User,
    topic_id: uuid.UUID,
) -> TopicListOut:
    """List prerequisite topics for an owned topic (TOP-6)."""
    topic = get_owned_topic(db, user, topic_id)
    prereqs = list(
        db.execute(
            select(Topic)
            .join(TopicPrerequisite, TopicPrerequisite.prerequisite_topic_id == Topic.id)
            .where(TopicPrerequisite.topic_id == topic.id)
            .order_by(Topic.position.asc(), Topic.created_at.asc())
        )
        .scalars()
        .all()
    )
    pmap = _prereq_map(db, [p.id for p in prereqs])
    return TopicListOut(items=[_to_topic_out(p, pmap.get(p.id, [])) for p in prereqs])


def merge_topics(
    db: Session,
    user: User,
    target_topic_id: uuid.UUID,
    payload: TopicMergeIn,
) -> TopicOut:
    """Merge `source_topic_id` into `target_topic_id` within the same owned course."""
    target = get_owned_topic(db, user, target_topic_id)
    source = get_owned_topic(db, user, payload.source_topic_id)
    if target.id == source.id:
        raise ValidationFailedError("Cannot merge a topic into itself.", code="topic_merge_self")
    if target.course_id != source.course_id:
        raise ValidationFailedError(
            "Topics must belong to the same course.",
            code="cross_course_topic_merge",
        )
    if source.is_default:
        raise ConflictError(
            "Default General topic cannot be merged away.",
            code="default_topic_protected",
        )

    from app.modules.analytics.models import LearningEvent, TopicMastery
    from app.modules.planner.models import StudyTask
    from app.modules.quizzes.models import Question
    from app.modules.recommendations.models import Recommendation
    from app.modules.study_partner.models import Conversation

    # Re-home child topics, materials, chunks, conversations, questions, events, tasks
    db.execute(
        update(Topic)
        .where(Topic.parent_topic_id == source.id, Topic.id != target.id)
        .values(parent_topic_id=target.id)
    )
    db.execute(update(Material).where(Material.topic_id == source.id).values(topic_id=target.id))
    db.execute(
        update(DocumentChunk).where(DocumentChunk.topic_id == source.id).values(topic_id=target.id)
    )
    db.execute(
        update(Conversation).where(Conversation.topic_id == source.id).values(topic_id=target.id)
    )
    db.execute(update(Question).where(Question.topic_id == source.id).values(topic_id=target.id))
    db.execute(
        update(LearningEvent).where(LearningEvent.topic_id == source.id).values(topic_id=target.id)
    )
    db.execute(update(StudyTask).where(StudyTask.topic_id == source.id).values(topic_id=target.id))

    # Remove source mastery/recommendations/prereqs to avoid unique conflicts, then delete source
    db.execute(delete(TopicMastery).where(TopicMastery.topic_id == source.id))
    db.execute(delete(Recommendation).where(Recommendation.topic_id == source.id))
    db.execute(
        delete(TopicPrerequisite).where(
            (TopicPrerequisite.topic_id == source.id)
            | (TopicPrerequisite.prerequisite_topic_id == source.id)
        )
    )

    # Merge intelligence metadata onto target
    target.key_concepts = list(
        dict.fromkeys([*(target.key_concepts or []), *(source.key_concepts or [])])
    )[:15]
    seen_mats = {p.get("material_id") for p in (target.source_pages or [])}
    merged_pages = list(target.source_pages or [])
    for entry in source.source_pages or []:
        if entry.get("material_id") not in seen_mats:
            merged_pages.append(entry)
    target.source_pages = merged_pages
    if source.importance_score > target.importance_score:
        target.importance_score = source.importance_score
        target.material_exam_evidence = source.material_exam_evidence
    target.classification_status = "user_confirmed"

    db.delete(source)
    db.commit()
    db.refresh(target)
    prereqs = _prereq_map(db, [target.id])
    return _to_topic_out(target, prereqs.get(target.id, []))


def refresh_external_exam_evidence(
    db: Session,
    user: User,
    course_id: uuid.UUID,
) -> ExamEvidenceRefreshOut:
    """Fetch Channel B external web-search exam evidence for non-default course topics."""
    course = get_owned_course(db, user, course_id)
    topics = list(
        db.execute(
            select(Topic)
            .where(Topic.course_id == course.id, Topic.is_default.is_(False))
            .order_by(Topic.position.asc())
        )
        .scalars()
        .all()
    )
    available = 0
    unavailable = 0
    for topic in topics[:12]:
        ev = fetch_external_exam_evidence(course_title=course.title, topic_title=topic.title)
        topic.external_exam_evidence = ev
        if ev.get("status") == "available":
            available += 1
        else:
            unavailable += 1
    db.commit()
    return ExamEvidenceRefreshOut(
        updated_topics=available + unavailable,
        available_count=available,
        unavailable_count=unavailable,
    )
