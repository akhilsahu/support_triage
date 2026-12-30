"""Allow multiple managed profiles per topic and recognize existing owners."""

from alembic import op

revision = "b4287ed214aa"
down_revision = "8a79d451b321"
branch_labels = depends_on = None


def upgrade():
    op.drop_constraint("yullo_bots_owner_id_kind_key", "yullo_bots", type_="unique")
    op.create_index("ix_yullo_bots_owner_kind", "yullo_bots", ["owner_id", "kind"])
    op.execute(
        """
        UPDATE users u SET onboarding_completed = true
        WHERE NOT u.onboarding_completed AND EXISTS (
            SELECT 1 FROM yullo_bots b JOIN spaces s ON s.id = b.id
            WHERE b.owner_id = u.id AND s.owner_user_id = u.id
              AND s.product = 'yullo' AND s.active AND s.status <> 'archived'
        )
    """
    )


def downgrade():
    # Do not undo onboarding or discard duplicate profiles to force a rollback.
    op.create_unique_constraint("yullo_bots_owner_id_kind_key", "yullo_bots", ["owner_id", "kind"])
    op.drop_index("ix_yullo_bots_owner_kind", table_name="yullo_bots")
