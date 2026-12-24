"""Persist Aura chat access history."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "7f6d8e9a1b02"
down_revision = "f6d7e8f9a0b1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "yullo_chat_access",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("session_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("logged_in", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_yullo_chat_access_latest", "yullo_chat_access", ["session_id", "observed_at", "id"])


def downgrade():
    op.drop_table("yullo_chat_access")
