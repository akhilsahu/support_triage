"""Keep existing reviews anonymous and save only the name chosen for publication."""
import sqlalchemy as sa

from alembic import op

revision = "e7198a93f21c"
down_revision = "d56b4705e138"
branch_labels = depends_on = None


def upgrade():
    op.add_column("yullo_reviews", sa.Column("first_name", sa.String(50), nullable=True))


def downgrade():
    op.drop_column("yullo_reviews", "first_name")
