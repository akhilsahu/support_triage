"""Visitor reviews and reports for Yullo Spaces."""

from alembic import op

revision = "c7421ef09d36"
down_revision = "b4287ed214aa"
branch_labels = depends_on = None


def upgrade():
    op.execute(
        """
        CREATE TABLE yullo_reviews (
            id uuid PRIMARY KEY,
            space_id uuid NOT NULL REFERENCES yullo_spaces(space_id) ON DELETE CASCADE,
            author_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            rating smallint NOT NULL CHECK (rating BETWEEN 1 AND 5),
            comment varchar(1500) NOT NULL,
            reply varchar(1500) NOT NULL DEFAULT '',
            hidden boolean NOT NULL DEFAULT false,
            revision integer NOT NULL DEFAULT 1,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE(space_id, author_id)
        )
    """
    )
    op.execute(
        "CREATE INDEX ix_yullo_reviews_feed ON yullo_reviews(space_id, created_at DESC, id DESC)"
    )
    op.execute(
        """
        CREATE TABLE yullo_review_reports (
            review_id uuid REFERENCES yullo_reviews(id) ON DELETE CASCADE,
            reporter_id uuid REFERENCES users(id) ON DELETE CASCADE,
            reason varchar(40) NOT NULL,
            PRIMARY KEY(review_id, reporter_id)
        )
    """
    )


def downgrade():
    op.drop_table("yullo_review_reports")
    op.drop_table("yullo_reviews")
