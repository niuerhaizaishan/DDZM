"""Newcomer challenge rules, participation, rewards and shared outage records."""
from alembic import op
import sqlalchemy as sa

revision = "20261121_118_newcomer"
down_revision = "20261117_117_heat_values_compat"
branch_labels = None
depends_on = None


def upgrade():
    ts = sa.DateTime(timezone=True)
    uid = sa.Uuid()
    op.create_table("newcomer_settings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("config", sa.JSON, nullable=False))
    op.create_table("newcomer_players",
        sa.Column("user_id", uid, sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("started_at", ts, nullable=False),
        sa.Column("deadline", ts, nullable=False),
        sa.Column("base_deadline", ts, nullable=False),
        sa.Column("rules", sa.JSON, nullable=False),
        sa.Column("reminders", sa.Boolean, nullable=False),
        sa.Column("direction", sa.String(16)),
        sa.Column("choices", sa.JSON, nullable=False))
    op.create_index("ix_newcomer_players_started_at", "newcomer_players", ["started_at"])
    op.create_table("newcomer_tasks",
        sa.Column("user_id", uid, sa.ForeignKey("newcomer_players.user_id"), primary_key=True),
        sa.Column("task_id", sa.String(8), primary_key=True),
        sa.Column("occurred_at", ts, nullable=False),
        sa.Column("method", sa.String(32), nullable=False),
        sa.Column("evidence", sa.String(255), nullable=False),
        sa.Column("exclusive_key", sa.String(255)),
        sa.UniqueConstraint("user_id", "exclusive_key", name="uq_newcomer_single_game"))
    op.create_table("newcomer_rewards",
        sa.Column("user_id", uid, sa.ForeignKey("newcomer_players.user_id"), primary_key=True),
        sa.Column("reward_key", sa.String(32), primary_key=True),
        sa.Column("amount", sa.Integer, nullable=False),
        sa.Column("paid_at", ts, nullable=False),
        sa.Column("transaction_id", uid, sa.ForeignKey("balance_transactions.id"), unique=True),
        sa.Column("award_id", uid, sa.ForeignKey("honor_awards.id")))
    op.create_table("newcomer_outages",
        sa.Column("id", uid, primary_key=True),
        sa.Column("start", ts, nullable=False),
        sa.Column("end", ts, nullable=False),
        sa.Column("actor", sa.String(255), nullable=False),
        sa.Column("reason", sa.String(255), nullable=False),
        sa.Column("created_at", ts, nullable=False),
        sa.UniqueConstraint("start", "end", name="uq_newcomer_outage_period"))
    op.create_table("newcomer_extensions",
        sa.Column("outage_id", uid, sa.ForeignKey("newcomer_outages.id"), primary_key=True),
        sa.Column("user_id", uid, sa.ForeignKey("newcomer_players.user_id"), primary_key=True),
        sa.Column("before", ts, nullable=False),
        sa.Column("after", ts, nullable=False))
    op.create_table("newcomer_welcomes",
        sa.Column("platform_id", sa.String(255), primary_key=True),
        sa.Column("welcomed_at", ts, nullable=False))
    op.create_table("newcomer_pending_welcomes",
        sa.Column("platform_id", sa.String(255), primary_key=True),
        sa.Column("group_id", uid, sa.ForeignKey("group_chats.id"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("seen_at", ts, nullable=False))
    op.create_table("newcomer_game_actors",
        sa.Column("game_type", sa.String(48), primary_key=True),
        sa.Column("game_id", uid, primary_key=True),
        sa.Column("user_id", uid, sa.ForeignKey("newcomer_players.user_id"), primary_key=True),
        sa.Column("creator", sa.Boolean, nullable=False),
        sa.Column("played", sa.Boolean, nullable=False))


def downgrade():
    for name in ("game_actors", "pending_welcomes", "welcomes", "extensions", "outages", "rewards", "tasks", "players", "settings"):
        op.drop_table("newcomer_" + name)
