"""Distinguish legacy traffic, anonymous visits and verified Yullo accounts."""
from alembic import op

revision = "b83c4f719a62"
down_revision = "f1328b7c4de0"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE yullo_site_views
        ADD COLUMN signed_in boolean,
        ADD COLUMN account_id uuid REFERENCES users(id) ON DELETE SET NULL
    """)
    op.create_index("ix_yullo_site_account", "yullo_site_views", ["account_id"])


def downgrade():
    op.drop_column("yullo_site_views", "account_id")
    op.drop_column("yullo_site_views", "signed_in")
