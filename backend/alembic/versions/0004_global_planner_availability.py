"""global_planner_availability

Revision ID: 0004_global_planner_availability
Revises: 0003_topic_intelligence
Create Date: 2026-12-08

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004_global_planner_availability"
down_revision: str | Sequence[str] | None = "0003_topic_intelligence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create hybrid availability and global study session tables."""
    op.create_table(
        "user_planner_preferences",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column(
            "preferred_session_minutes",
            sa.Integer(),
            server_default=sa.text("45"),
            nullable=False,
        ),
        sa.Column(
            "min_session_minutes",
            sa.Integer(),
            server_default=sa.text("20"),
            nullable=False,
        ),
        sa.Column(
            "max_session_minutes",
            sa.Integer(),
            server_default=sa.text("90"),
            nullable=False,
        ),
        sa.Column("break_minutes", sa.Integer(), server_default=sa.text("10"), nullable=False),
        sa.Column(
            "daily_max_minutes",
            sa.Integer(),
            server_default=sa.text("180"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "preferred_session_minutes BETWEEN 15 AND 180", name="ck_pref_session_min"
        ),
        sa.CheckConstraint("min_session_minutes BETWEEN 5 AND 120", name="ck_pref_min_session"),
        sa.CheckConstraint("max_session_minutes BETWEEN 15 AND 240", name="ck_pref_max_session"),
        sa.CheckConstraint("break_minutes BETWEEN 0 AND 60", name="ck_pref_break_min"),
        sa.CheckConstraint("daily_max_minutes BETWEEN 15 AND 720", name="ck_pref_daily_max"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )

    op.create_table(
        "user_availability_rules",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("weekday", sa.SmallInteger(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_avail_rule_weekday"),
        sa.CheckConstraint("end_time > start_time", name="ck_avail_rule_time_order"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_avail_rules_user_day", "user_availability_rules", ["user_id", "weekday"], unique=False
    )

    op.create_table(
        "user_availability_exceptions",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("exception_date", sa.Date(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=True),
        sa.Column("end_time", sa.Time(), nullable=True),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('free_block', 'busy_block', 'unavailable_day')",
            name="ck_avail_exc_kind",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_avail_exc_user_date",
        "user_availability_exceptions",
        ["user_id", "exception_date"],
        unique=False,
    )

    op.create_table(
        "global_study_sessions",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("course_id", sa.UUID(), nullable=False),
        sa.Column("topic_id", sa.UUID(), nullable=False),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("session_type", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=True),
        sa.Column("origin", sa.Text(), server_default=sa.text("'generated'"), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("end_time > start_time", name="ck_global_session_time_order"),
        sa.CheckConstraint("duration_minutes BETWEEN 5 AND 240", name="ck_global_session_dur"),
        sa.CheckConstraint(
            "session_type IN ('learning', 'practice', 'revision', 'assessment')",
            name="ck_global_session_type",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'in_progress', 'completed', 'skipped')",
            name="ck_global_session_status",
        ),
        sa.CheckConstraint("origin IN ('generated', 'manual')", name="ck_global_session_origin"),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["topic_id"], ["topics.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_global_sessions_user_date",
        "global_study_sessions",
        ["user_id", "session_date", "start_time"],
        unique=False,
    )
    op.create_index(
        "ix_global_sessions_course", "global_study_sessions", ["course_id"], unique=False
    )


def downgrade() -> None:
    """Drop global study planner and availability tables."""
    op.drop_index("ix_global_sessions_course", table_name="global_study_sessions")
    op.drop_index("ix_global_sessions_user_date", table_name="global_study_sessions")
    op.drop_table("global_study_sessions")
    op.drop_index("ix_avail_exc_user_date", table_name="user_availability_exceptions")
    op.drop_table("user_availability_exceptions")
    op.drop_index("ix_avail_rules_user_day", table_name="user_availability_rules")
    op.drop_table("user_availability_rules")
    op.drop_table("user_planner_preferences")
