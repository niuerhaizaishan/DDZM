"""Add group blackjack with a human dealer and side bets."""

import sqlalchemy as sa
from alembic import op


revision = "20261205_118_blackjack"
down_revision = "20261124_117_referral_rounds"
branch_labels = None
depends_on = None

_ACTIVE = "state IN ('signup', 'betting', 'playing')"


def upgrade():
    op.create_table(
        "blackjack_games",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("group_chat_id", sa.Uuid(), sa.ForeignKey("group_chats.id"), nullable=False),
        sa.Column("dealer_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("stake", sa.Integer(), nullable=False),
        sa.Column("guarantee", sa.Integer(), nullable=False),
        sa.Column("current_seat", sa.Integer()),
        sa.Column("deck", sa.JSON(), nullable=False),
        sa.Column("dealer_cards", sa.JSON(), nullable=False),
        sa.Column("dealer_payout", sa.Integer()),
        sa.Column("deadline", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("stake > 0 AND guarantee >= stake", name="ck_blackjack_guarantee"),
        sa.CheckConstraint(
            "state IN ('signup', 'betting', 'playing', 'finished', 'cancelled')",
            name="ck_blackjack_state",
        ),
    )
    op.create_index(
        "ux_blackjack_active_group", "blackjack_games", ["group_chat_id"], unique=True,
        postgresql_where=sa.text(_ACTIVE), sqlite_where=sa.text(_ACTIVE),
    )
    op.create_table(
        "blackjack_wagers",
        sa.Column("game_id", sa.Uuid(), sa.ForeignKey("blackjack_games.id"), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("seat", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("is_side", sa.Boolean(), nullable=False),
        sa.Column("cards", sa.JSON(), nullable=False),
        sa.Column("outcome", sa.String(8)),
        sa.Column("payout", sa.Integer()),
        sa.CheckConstraint("seat BETWEEN 1 AND 5 AND amount > 0", name="ck_blackjack_wager"),
    )
    if op.get_bind().dialect.name == "sqlite":
        groups = sa.table(
            "group_chats", sa.column("id"), sa.column("enabled_game_types", sa.JSON())
        )
        for group_id, game_types in op.get_bind().execute(sa.select(groups.c.id, groups.c.enabled_game_types)):
            if game_types and "texas_holdem" in game_types and "blackjack" not in game_types:
                op.get_bind().execute(
                    groups.update().where(groups.c.id == group_id).values(
                        enabled_game_types=[*game_types, "blackjack"]
                    )
                )
    else:
        op.execute("""
            UPDATE group_chats
            SET enabled_game_types = (enabled_game_types::jsonb || '["blackjack"]'::jsonb)::json
            WHERE enabled_game_types::jsonb ? 'texas_holdem'
              AND NOT (enabled_game_types::jsonb ? 'blackjack')
        """)


def downgrade():
    if op.get_bind().dialect.name == "sqlite":
        active = op.get_bind().execute(sa.text(
            "SELECT 1 FROM blackjack_games WHERE state IN ('signup', 'betting', 'playing') LIMIT 1"
        )).first()
        if active:
            raise RuntimeError("Settle or cancel active blackjack games before downgrade")
        groups = sa.table(
            "group_chats", sa.column("id"), sa.column("enabled_game_types", sa.JSON())
        )
        for group_id, game_types in op.get_bind().execute(sa.select(groups.c.id, groups.c.enabled_game_types)):
            if game_types and "blackjack" in game_types:
                op.get_bind().execute(
                    groups.update().where(groups.c.id == group_id).values(
                        enabled_game_types=[game for game in game_types if game != "blackjack"]
                    )
                )
    else:
        op.execute("""
            DO $guard$
            BEGIN
                IF EXISTS (SELECT 1 FROM blackjack_games
                           WHERE state IN ('signup', 'betting', 'playing')) THEN
                    RAISE EXCEPTION 'Settle or cancel active blackjack games before downgrade';
                END IF;
            END
            $guard$
        """)
        op.execute("""
            UPDATE group_chats
            SET enabled_game_types = (enabled_game_types::jsonb - 'blackjack')::json
            WHERE enabled_game_types::jsonb ? 'blackjack'
        """)
    op.drop_table("blackjack_wagers")
    op.drop_table("blackjack_games")
