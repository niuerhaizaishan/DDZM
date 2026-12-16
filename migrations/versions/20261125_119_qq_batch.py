"""Track the destination of each chat relay line and batch."""

from alembic import op
import sqlalchemy as sa

revision = "20261125_119_qq_batch"
down_revision = "20261125_118_qq_bridge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("qq_relay_lines", "qq_relay_batches"):
        op.add_column(table, sa.Column("destination", sa.String(2), nullable=False, server_default="qq"))


def downgrade() -> None:
    for table in ("qq_relay_batches", "qq_relay_lines"):
        op.drop_column(table, "destination")
