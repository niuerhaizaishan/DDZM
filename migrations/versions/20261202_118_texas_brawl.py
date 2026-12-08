"""Add elimination Texas Hold'em brawls and per-mode quotas."""
from alembic import op
import sqlalchemy as sa

revision: str = "20261202_118_texas_brawl"
down_revision: str | None = "20261124_117_referral_rounds"
branch_labels = None
depends_on = None

# (name, type, default, nullable, check). Defaults also backfill historical rows.
COLUMNS = {
    "texas_holdem_settings": [
        ("brawl_minimum_buy_in", sa.Integer(), "50", False, "brawl_minimum_buy_in >= 1"),
        ("brawl_maximum_buy_in", sa.Integer(), "200", False, "brawl_maximum_buy_in >= brawl_minimum_buy_in AND brawl_maximum_buy_in <= 99999"),
        ("brawl_daily_start_limit", sa.Integer(), "1", False, "brawl_daily_start_limit BETWEEN 1 AND 100"),
        ("brawl_blind_increase_hands", sa.Integer(), "5", False, "brawl_blind_increase_hands BETWEEN 1 AND 100"),
    ],
    "texas_holdem_games": [
        ("mode", sa.String(16), "cash", False, "mode IN ('cash', 'brawl')"),
        ("hand_number", sa.Integer(), "1", False, "hand_number >= 1"),
        ("forfeit_pool", sa.Integer(), "0", False, "forfeit_pool >= 0"),
        ("brawl_blind_increase_hands_snapshot", sa.Integer(), "5", False, "brawl_blind_increase_hands_snapshot BETWEEN 1 AND 100"),
        ("hand_seats", sa.JSON(), None, True, None),
    ],
    "texas_holdem_players": [
        ("exit_refund_amount", sa.Integer(), "0", False, "exit_refund_amount >= 0"),
        ("exit_penalty_amount", sa.Integer(), "0", False, "exit_penalty_amount >= 0"),
        ("eliminated_hand", sa.Integer(), None, True, "eliminated_hand IS NULL OR eliminated_hand >= 1"),
        ("finish_rank", sa.Integer(), None, True, "finish_rank IS NULL OR finish_rank >= 1"),
    ],
    "texas_holdem_actions": [
        ("hand_number", sa.Integer(), "1", False, "hand_number >= 1"),
    ],
    "texas_holdem_pots": [
        ("hand_number", sa.Integer(), "1", False, "hand_number >= 1"),
    ],
    "texas_holdem_daily_starts": [
        ("mode", sa.String(16), "cash", False, "mode IN ('cash', 'brawl')"),
    ],
}
UNIQUES = {
    "texas_holdem_pots": (("game_id", "pot_number"), ("game_id", "hand_number", "pot_number"), "uq_texas_pots_hand"),
    "texas_holdem_daily_starts": (("user_id", "play_date"), ("user_id", "play_date", "mode"), "uq_texas_daily_mode"),
}


def _alter(table, *, upgrading):
    bind = op.get_bind()
    sqlite = bind.dialect.name == "sqlite"
    unique = UNIQUES.get(table)
    old_columns, new_columns, new_name = unique if unique else ((), (), None)
    source_columns = old_columns if upgrading else new_columns
    target_columns = new_columns if upgrading else old_columns
    # PG may have generated/truncated or externally renamed constraints.
    matched = [item for item in sa.inspect(bind).get_unique_constraints(table)
               if set(item["column_names"]) == set(source_columns)] if unique else []
    naming = {"uq": "uq_%(table_name)s_%(column_0_name)s"}
    with op.batch_alter_table(table, recreate="always" if sqlite else "auto",
                             naming_convention=naming if sqlite else None) as batch:
        for item in matched:
            name = item["name"] or f"uq_{table}_{source_columns[0]}"
            batch.drop_constraint(name, type_="unique")
        if upgrading:
            for name, typ, default, nullable, check in COLUMNS[table]:
                batch.add_column(sa.Column(name, typ, server_default=default, nullable=nullable))
                if check:
                    batch.create_check_constraint(f"ck_{table}_{name}", check)
        else:
            for name, typ, default, nullable, check in reversed(COLUMNS[table]):
                if check:
                    batch.drop_constraint(f"ck_{table}_{name}", type_="check")
                batch.drop_column(name)
        if unique:
            batch.create_unique_constraint(new_name if upgrading else f"uq_{table}_legacy", target_columns)


def upgrade():
    for table in COLUMNS:
        _alter(table, upgrading=True)


def downgrade():
    bind = op.get_bind()
    # A legacy pot number has no hand dimension. Keep every pot, numbered in hand order.
    pots = sa.table("texas_holdem_pots", sa.column("id"), sa.column("game_id"),
                    sa.column("hand_number"), sa.column("pot_number"))
    rows = bind.execute(sa.select(pots).order_by(pots.c.game_id, pots.c.hand_number, pots.c.pot_number)).mappings().all()
    counts = {}
    # Avoid transient collisions with the still-present per-hand unique constraint.
    for row in rows:
        bind.execute(pots.update().where(pots.c.id == row["id"]).values(pot_number=-row["pot_number"]))
    for row in rows:
        counts[row["game_id"]] = counts.get(row["game_id"], 0) + 1
        bind.execute(pots.update().where(pots.c.id == row["id"]).values(pot_number=counts[row["game_id"]]))
    daily = sa.table("texas_holdem_daily_starts", sa.column("id"), sa.column("user_id"),
                    sa.column("play_date"), sa.column("count"))
    groups = {}
    for row in bind.execute(sa.select(daily)).mappings():
        groups.setdefault((row["user_id"], row["play_date"]), []).append(dict(row))
    for rows in groups.values():
        for row in rows[1:]:
            bind.execute(daily.delete().where(daily.c.id == row["id"]))
        bind.execute(daily.update().where(daily.c.id == rows[0]["id"]).values(count=sum(row["count"] for row in rows)))
    for table in reversed(COLUMNS):
        _alter(table, upgrading=False)
