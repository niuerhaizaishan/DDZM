"""Store QQ group relay configuration, bindings and delivery batches."""

from alembic import op
import sqlalchemy as sa

revision = "20261125_118_qq_bridge"
down_revision = "20261124_117_referral_rounds"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "qq_bridge_config",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("relay_enabled", sa.Boolean(), nullable=False),
        sa.Column("group_chat_id", sa.Uuid(), sa.ForeignKey("group_chats.id"), nullable=False),
        sa.Column("qq_group", sa.String(128), nullable=False),
        sa.Column("relay_scope", sa.Uuid(), nullable=False),
        *(sa.Column(key, sa.Integer(), nullable=False) for key in (
            "batch_seconds", "batch_size", "minute_limit", "daily_limit",
            "minute_reserve", "daily_reserve",
        )),
    )
    op.create_table(
        "qq_bindings",
        sa.Column("app_id", sa.String(64), primary_key=True),
        sa.Column("openid", sa.String(128), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), unique=True, nullable=False),
    )
    op.create_table(
        "qq_binding_requests",
        sa.Column("app_id", sa.String(64), primary_key=True),
        sa.Column("message_id", sa.String(255), primary_key=True),
        sa.Column("openid", sa.String(128), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("digest", sa.String(64), unique=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_qq_binding_requests_openid_created", "qq_binding_requests", ["app_id", "openid", "created_at"])
    op.create_table(
        "qq_relay_batches",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("qq_group", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
    )
    op.create_index("ix_qq_relay_batches_group_created", "qq_relay_batches", ["qq_group", "created_at"])
    op.create_table(
        "qq_relay_lines",
        sa.Column("ordering", sa.Integer(), primary_key=True),
        sa.Column("source_id", sa.Uuid(), unique=True, nullable=False),
        sa.Column("relay_scope", sa.Uuid(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("priority", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(), sa.ForeignKey("qq_relay_batches.id")),
    )
    op.create_index("ix_qq_relay_lines_scope_batch", "qq_relay_lines", ["relay_scope", "batch_id", "created_at"])


def downgrade() -> None:
    op.drop_table("qq_relay_lines")
    op.drop_table("qq_relay_batches")
    op.drop_table("qq_binding_requests")
    op.drop_table("qq_bindings")
    op.drop_table("qq_bridge_config")
