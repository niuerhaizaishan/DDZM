"""Bind referral nicknames and keep third-party game round receipts."""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20261124_117_referral_rounds"
down_revision: str | None = "20261123_116_random_event_15"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("referral_nickname", sa.String(64)))
    op.create_index("ix_users_referral_nickname", "users", ["referral_nickname"], unique=True)
    op.create_table(
        "integration_game_rounds",
        sa.Column("game_id", sa.String(64), nullable=False),
        sa.Column("round_id", sa.String(128), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("allowance_amount", sa.Integer(), server_default="0", nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("game_id", "round_id", "user_id"),
    )


def downgrade() -> None:
    op.drop_table("integration_game_rounds")
    op.drop_index("ix_users_referral_nickname", table_name="users")
    op.drop_column("users", "referral_nickname")
