"""Isolated, short-lived Yullo site analytics. No account or Space references."""
from alembic import op

revision = "f1328b7c4de0"
down_revision = "e7198a93f21c"
branch_labels = depends_on = None


def upgrade():
    op.execute(
        """
        CREATE TABLE yullo_site_views (
            id uuid PRIMARY KEY,
            visitor uuid NOT NULL,
            page varchar(200) NOT NULL,
            source varchar(160) NOT NULL,
            country varchar(2),
            region varchar(8),
            city varchar(80),
            device varchar(20) NOT NULL,
            browser varchar(20) NOT NULL,
            platform varchar(20) NOT NULL,
            seconds integer NOT NULL DEFAULT 0 CHECK (seconds BETWEEN 0 AND 86400),
            opened timestamptz NOT NULL DEFAULT now(),
            seen timestamptz NOT NULL DEFAULT now()
        )
    """
    )
    op.create_index("ix_yullo_site_opened", "yullo_site_views", ["opened"])
    op.create_index("ix_yullo_site_seen", "yullo_site_views", ["seen"])


def downgrade():
    op.drop_table("yullo_site_views")
