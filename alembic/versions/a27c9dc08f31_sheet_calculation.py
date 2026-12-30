"""Keep canonical inputs and a receipt alongside legacy sheet totals."""

import sqlalchemy as sa

from alembic import op

revision = "a27c9dc08f31"
down_revision = "459c3323aab1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("characters", sa.Column("calculation", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("characters", "calculation")
