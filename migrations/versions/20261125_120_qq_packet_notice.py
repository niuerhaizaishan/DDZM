"""Keep expiration notices for QQ-only red packets out of DZ."""

from alembic import op
import sqlalchemy as sa

revision = "20261125_120_qq_packet_notice"
down_revision = "20261125_119_qq_batch"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "red_packets",
        sa.Column("announce_expiry_in_dz", sa.Boolean(), nullable=False, server_default=sa.true()),
    )


def downgrade() -> None:
    op.drop_column("red_packets", "announce_expiry_in_dz")
