"""user_llm_keys

Revision ID: 0005_user_llm_keys
Revises: 0004_global_planner_availability
Create Date: 2026-12-17

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005_user_llm_keys"
down_revision: str | Sequence[str] | None = "0004_global_planner_availability"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create user_llm_keys table for encrypted per-user BYOK LLM API keys."""
    op.create_table(
        "user_llm_keys",
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column(
            "provider",
            sa.Text(),
            server_default=sa.text("'groq'"),
            nullable=False,
        ),
        sa.Column("encrypted_api_key", sa.Text(), nullable=False),
        sa.Column("key_hint", sa.String(length=32), nullable=False),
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
        sa.CheckConstraint("provider IN ('groq')", name="ck_user_llm_keys_provider"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "provider", name="ux_user_llm_keys_user_provider"),
    )
    op.create_index("ix_user_llm_keys_user", "user_llm_keys", ["user_id"], unique=False)


def downgrade() -> None:
    """Drop user_llm_keys table."""
    op.drop_index("ix_user_llm_keys_user", table_name="user_llm_keys")
    op.drop_table("user_llm_keys")
