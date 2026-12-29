"""Isolated managed Spaces and durable draft queue."""
from alembic import op

revision = "8a79d451b321"
down_revision = "7f6d8e9a1b02"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE yullo_bots (
            id uuid PRIMARY KEY REFERENCES yullo_spaces(space_id) ON DELETE CASCADE,
            owner_id uuid NOT NULL REFERENCES users(id),
            kind text NOT NULL, config jsonb NOT NULL,
            revision integer NOT NULL DEFAULT 1,
            active boolean NOT NULL DEFAULT false,
            next_run timestamptz NOT NULL DEFAULT now(),
            UNIQUE(owner_id, kind)
        )
    """)
    op.execute("""
        CREATE TABLE yullo_bot_runs (
            id uuid PRIMARY KEY,
            bot_id uuid NOT NULL REFERENCES yullo_bots(id) ON DELETE CASCADE,
            created timestamptz NOT NULL DEFAULT now(),
            started timestamptz, finished timestamptz,
            state text NOT NULL CHECK (state IN
              ('queued','running','failed','skipped','review','rejected','published')),
            message text, evidence jsonb, fingerprint text, draft jsonb,
            model text, tokens integer, revision integer NOT NULL DEFAULT 1,
            post_id uuid REFERENCES yullo_spaces(space_id) ON DELETE SET NULL,
            UNIQUE(bot_id, fingerprint)
        )
    """)
    op.execute("CREATE INDEX yullo_bot_history ON yullo_bot_runs(bot_id, created DESC)")
    op.execute("CREATE UNIQUE INDEX yullo_bot_busy ON yullo_bot_runs(bot_id) WHERE state IN ('queued','running')")


def downgrade():
    op.drop_table("yullo_bot_runs")
    op.drop_table("yullo_bots")
