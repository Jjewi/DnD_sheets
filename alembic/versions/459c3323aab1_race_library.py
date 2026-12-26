"""Private race catalogue and immutable article snapshots."""

import sqlalchemy as sa

from alembic import op

revision = "459c3323aab1"
down_revision = "34a92cbd12ab"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_table(
        "races",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "owner_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("search_name", sa.String, nullable=False),
        sa.Column("source", sa.String, nullable=False),
        sa.Column("edition", sa.String, nullable=False),
    )
    op.create_index("ix_races_owner_id", "races", ["owner_id"])
    op.create_index(
        "ix_races_search",
        "races",
        ["search_name"],
        postgresql_using="gin",
        postgresql_ops={"search_name": "gin_trgm_ops"},
    )
    op.create_table(
        "race_revisions",
        sa.Column(
            "race_id", sa.Integer, sa.ForeignKey("races.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("version", sa.Integer, primary_key=True),
        sa.Column("article", sa.JSON, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("race_revisions")
    op.drop_table("races")
    # pg_trgm may also be used by other tables.
