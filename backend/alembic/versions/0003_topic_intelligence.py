"""topic_intelligence

Revision ID: 0003_topic_intelligence
Revises: 0002_multi_user_auth
Create Date: 2026-12-08

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_topic_intelligence"
down_revision: str | Sequence[str] | None = "0002_multi_user_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add topic intelligence columns, chunk topic_id, and classifying stage."""
    op.add_column(
        "topics",
        sa.Column("complexity", sa.Text(), server_default=sa.text("'medium'"), nullable=False),
    )
    op.add_column(
        "topics",
        sa.Column("importance_score", sa.Float(), server_default=sa.text("0.5"), nullable=False),
    )
    op.add_column(
        "topics",
        sa.Column("estimated_minutes", sa.Integer(), server_default=sa.text("45"), nullable=False),
    )
    op.add_column(
        "topics",
        sa.Column(
            "classification_confidence",
            sa.Float(),
            server_default=sa.text("1.0"),
            nullable=False,
        ),
    )
    op.add_column(
        "topics",
        sa.Column(
            "classification_status",
            sa.Text(),
            server_default=sa.text("'manual'"),
            nullable=False,
        ),
    )
    op.add_column(
        "topics",
        sa.Column(
            "key_concepts",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "topics",
        sa.Column(
            "source_pages",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "topics",
        sa.Column(
            "material_exam_evidence",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "topics",
        sa.Column(
            "external_exam_evidence",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_topics_complexity",
        "topics",
        "complexity IN ('low', 'medium', 'high')",
    )
    op.create_check_constraint(
        "ck_topics_classification_status",
        "topics",
        "classification_status IN ('auto_confirmed', 'needs_review', 'user_confirmed', 'manual')",
    )
    op.create_check_constraint(
        "ck_topics_importance_range",
        "topics",
        "importance_score >= 0.0 AND importance_score <= 1.0",
    )
    op.create_check_constraint(
        "ck_topics_confidence_range",
        "topics",
        "classification_confidence >= 0.0 AND classification_confidence <= 1.0",
    )
    op.create_check_constraint(
        "ck_topics_est_minutes",
        "topics",
        "estimated_minutes BETWEEN 5 AND 600",
    )

    op.add_column(
        "materials",
        sa.Column(
            "classification_summary",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.drop_constraint("ck_materials_processing_stage", "materials", type_="check")
    op.create_check_constraint(
        "ck_materials_processing_stage",
        "materials",
        (
            "processing_stage IS NULL OR processing_stage IN "
            "('extracting', 'chunking', 'classifying', 'embedding', 'indexing')"
        ),
    )

    op.add_column("document_chunks", sa.Column("topic_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        "fk_chunks_topic_id",
        "document_chunks",
        "topics",
        ["topic_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_chunks_topic", "document_chunks", ["topic_id"], unique=False)


def downgrade() -> None:
    """Revert topic intelligence schema additions."""
    op.drop_index("ix_chunks_topic", table_name="document_chunks")
    op.drop_constraint("fk_chunks_topic_id", "document_chunks", type_="foreignkey")
    op.drop_column("document_chunks", "topic_id")

    op.drop_constraint("ck_materials_processing_stage", "materials", type_="check")
    op.create_check_constraint(
        "ck_materials_processing_stage",
        "materials",
        (
            "processing_stage IS NULL OR processing_stage IN "
            "('extracting', 'chunking', 'embedding', 'indexing')"
        ),
    )
    op.drop_column("materials", "classification_summary")

    for cname in (
        "ck_topics_est_minutes",
        "ck_topics_confidence_range",
        "ck_topics_importance_range",
        "ck_topics_classification_status",
        "ck_topics_complexity",
    ):
        op.drop_constraint(cname, "topics", type_="check")
    for col in (
        "external_exam_evidence",
        "material_exam_evidence",
        "source_pages",
        "key_concepts",
        "classification_status",
        "classification_confidence",
        "estimated_minutes",
        "importance_score",
        "complexity",
    ):
        op.drop_column("topics", col)
