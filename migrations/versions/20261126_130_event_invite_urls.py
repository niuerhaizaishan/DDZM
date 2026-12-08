"""Store per-group invite links for random event reminders."""

from alembic import op
import sqlalchemy as sa


revision = "20261126_130_event_invite_urls"
down_revision = "20261126_128_random_event_bcast"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "random_event_settings",
        sa.Column("signup_invite_urls", sa.JSON(), nullable=False, server_default="{}"),
    )


def downgrade() -> None:
    op.drop_column("random_event_settings", "signup_invite_urls")
