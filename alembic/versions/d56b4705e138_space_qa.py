"""Optional Space questions, answers, replies and votes."""
from alembic import op

revision = "d56b4705e138"
down_revision = "c7421ef09d36"
branch_labels = depends_on = None


def upgrade():
    op.execute(
        """
        CREATE TABLE yullo_qa_settings (
            space_id uuid PRIMARY KEY REFERENCES yullo_spaces(space_id) ON DELETE CASCADE,
            enabled boolean NOT NULL DEFAULT false,
            ranking text NOT NULL DEFAULT 'likes' CHECK (ranking IN ('likes','owner')),
            revision integer NOT NULL DEFAULT 1
        )
    """
    )
    op.execute(
        """
        CREATE TABLE yullo_qa_posts (
            id uuid PRIMARY KEY,
            space_id uuid NOT NULL REFERENCES yullo_qa_settings(space_id) ON DELETE CASCADE,
            author_id uuid REFERENCES users(id) ON DELETE SET NULL,
            parent_id uuid,
            kind text NOT NULL CHECK (kind IN ('question','answer','reply')),
            body varchar(1500) NOT NULL CHECK (length(trim(body))>0),
            status text NOT NULL CHECK (status IN ('pending','public','hidden')),
            revision integer NOT NULL DEFAULT 1,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (space_id,id),
            FOREIGN KEY (space_id,parent_id) REFERENCES yullo_qa_posts(space_id,id) ON DELETE CASCADE,
            CHECK ((kind='question') = (parent_id IS NULL))
        )
    """
    )
    op.execute(
        "CREATE INDEX yullo_qa_threads ON yullo_qa_posts(space_id,parent_id,created_at DESC,id)"
    )
    op.execute(
        """
        CREATE TABLE yullo_qa_votes (
            post_id uuid REFERENCES yullo_qa_posts(id) ON DELETE CASCADE,
            voter_id uuid REFERENCES users(id) ON DELETE CASCADE,
            value smallint NOT NULL CHECK (value IN (-1,1)),
            PRIMARY KEY(post_id,voter_id)
        )
    """
    )


def downgrade():
    op.drop_table("yullo_qa_votes")
    op.drop_table("yullo_qa_posts")
    op.drop_table("yullo_qa_settings")
