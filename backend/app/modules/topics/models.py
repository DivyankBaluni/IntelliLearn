"""Topics and topic_prerequisites ORM models (docs/03_DATABASE.md §5.4–5.4a)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.enums import TopicClassificationStatus, TopicComplexity, enum_values

if TYPE_CHECKING:
    from app.modules.courses.models import Course
    from app.modules.materials.models import Material


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=False,
    )
    parent_topic_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    complexity: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'medium'"))
    importance_score: Mapped[float] = mapped_column(
        Float, nullable=False, server_default=text("0.5")
    )
    estimated_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("45")
    )
    classification_confidence: Mapped[float] = mapped_column(
        Float, nullable=False, server_default=text("1.0")
    )
    classification_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'manual'")
    )
    key_concepts: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    source_pages: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    material_exam_evidence: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    external_exam_evidence: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    __table_args__ = (
        UniqueConstraint("id", "course_id", name="uq_topics_id_course"),
        ForeignKeyConstraint(
            ["parent_topic_id", "course_id"],
            ["topics.id", "topics.course_id"],
            ondelete="RESTRICT",
            name="fk_topics_parent_same_course",
        ),
        CheckConstraint("parent_topic_id <> id", name="ck_topics_not_self_parent"),
        CheckConstraint(
            f"complexity IN {enum_values(TopicComplexity)}",
            name="ck_topics_complexity",
        ),
        CheckConstraint(
            f"classification_status IN {enum_values(TopicClassificationStatus)}",
            name="ck_topics_classification_status",
        ),
        CheckConstraint(
            "importance_score >= 0.0 AND importance_score <= 1.0",
            name="ck_topics_importance_range",
        ),
        CheckConstraint(
            "classification_confidence >= 0.0 AND classification_confidence <= 1.0",
            name="ck_topics_confidence_range",
        ),
        CheckConstraint(
            "estimated_minutes BETWEEN 5 AND 600",
            name="ck_topics_est_minutes",
        ),
        Index(
            "ux_topics_sibling_title",
            course_id,
            func.coalesce(parent_topic_id, text("'00000000-0000-0000-0000-000000000000'::uuid")),
            func.lower(title),
            unique=True,
        ),
        Index("ix_topics_course", "course_id"),
        Index("ix_topics_parent", "parent_topic_id"),
    )

    course: Mapped[Course] = relationship("Course", back_populates="topics")
    parent: Mapped[Topic | None] = relationship(
        "Topic",
        remote_side=[id],
        primaryjoin="Topic.parent_topic_id == Topic.id",
        foreign_keys=[parent_topic_id],
        back_populates="children",
        overlaps="course,topics",
    )
    children: Mapped[list[Topic]] = relationship(
        "Topic",
        primaryjoin="Topic.parent_topic_id == Topic.id",
        foreign_keys=[parent_topic_id],
        back_populates="parent",
        overlaps="course,topics",
    )
    materials: Mapped[list[Material]] = relationship(
        "Material",
        back_populates="topic",
        overlaps="course,materials",
    )


class TopicPrerequisite(Base):
    __tablename__ = "topic_prerequisites"
    __table_args__ = (
        CheckConstraint("topic_id <> prerequisite_topic_id", name="ck_topic_prereq_not_self"),
    )

    topic_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("topics.id", ondelete="CASCADE"),
        primary_key=True,
    )
    prerequisite_topic_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("topics.id", ondelete="CASCADE"),
        primary_key=True,
    )
