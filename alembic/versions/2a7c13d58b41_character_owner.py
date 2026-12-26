"""Support filtering by owner and ordering by character id."""

from alembic import op

revision = "2a7c13d58b41"
down_revision = "0107a43d7e43"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_characters_owner_id_id", "characters", ["owner_id", "id"])


def downgrade() -> None:
    op.drop_index("ix_characters_owner_id_id", table_name="characters")
