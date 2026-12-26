"""Track revisions of existing and new sheets."""

import sqlalchemy as sa

from alembic import op

revision = "34a92cbd12ab"
down_revision = "2a7c13d58b41"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "characters", sa.Column("version", sa.Integer(), nullable=False, server_default="1")
    )


def downgrade() -> None:
    op.drop_column("characters", "version")
