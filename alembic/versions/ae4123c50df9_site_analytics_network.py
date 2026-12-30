"""Optional masked network for Yullo page views."""
from alembic import op

revision = "ae4123c50df9"
down_revision = "b83c4f719a62"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE yullo_site_views ADD COLUMN network cidr
        CHECK ((family(network) = 4 AND masklen(network) = 24)
            OR (family(network) = 6 AND masklen(network) = 48))
    """)


def downgrade():
    op.drop_column("yullo_site_views", "network")
