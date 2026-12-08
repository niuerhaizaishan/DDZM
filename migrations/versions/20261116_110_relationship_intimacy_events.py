"""Add idempotent intimacy event ledger."""
from alembic import op
import sqlalchemy as sa

revision = "20261116_110"
down_revision = ("20261115_109", "20261111_112_company_seasons")
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("relationship_intimacy", sa.Column("last_growth_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "relationship_intimacy_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("pair", sa.String(length=73), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("source_key", sa.String(length=128), nullable=False),
        sa.Column("gain", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source", "source_key", "pair"),
    )
    op.create_index("ix_relationship_intimacy_events_pair_created", "relationship_intimacy_events", ["pair", "created_at"])


def downgrade():
    op.drop_index("ix_relationship_intimacy_events_pair_created", table_name="relationship_intimacy_events")
    op.drop_table("relationship_intimacy_events")
    op.drop_column("relationship_intimacy", "last_growth_at")
