"""Configure cross-group random event reminders on the deployed migration chain."""

from alembic import op
import sqlalchemy as sa


revision = "20261126_128_random_event_bcast"
down_revision = "20261124_124_newcomer_tasks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "random_event_settings",
        sa.Column("signup_notice_group_ids", sa.JSON(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_column("random_event_settings", "signup_notice_group_ids")
