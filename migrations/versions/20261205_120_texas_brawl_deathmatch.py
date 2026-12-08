"""Buy-in percentage-blind brawls, deathmatches, timeouts and original-buy-in penalties."""
from alembic import op
import sqlalchemy as sa
import re

revision = "20261205_120_texas_brawl_deathmatch"
down_revision = "20261202_119_texas_brawl_pace"
branch_labels = None
depends_on = None

# (name, server default, check expression)
COLUMNS = {
    "texas_holdem_settings": [
        ("deathmatch_daily_start_limit", "1", "deathmatch_daily_start_limit BETWEEN 1 AND 100"),
        ("brawl_max_hands", "20", "brawl_max_hands BETWEEN 0 AND 100"),
        ("brawl_small_blind_percent", "5", "brawl_small_blind_percent BETWEEN 1 AND 99"),
        ("brawl_big_blind_percent", "10", "brawl_big_blind_percent > brawl_small_blind_percent AND brawl_big_blind_percent <= 100"),
        ("brawl_action_timeout_seconds", "60", "brawl_action_timeout_seconds BETWEEN 10 AND 3600"),
        ("brawl_timeout_kick_threshold", "3", "brawl_timeout_kick_threshold BETWEEN 0 AND 10"),
        ("brawl_exit_penalty_percent", "50", "brawl_exit_penalty_percent BETWEEN 0 AND 100"),
    ],
    "texas_holdem_games": [
        ("brawl_max_hands_snapshot", "20", "brawl_max_hands_snapshot BETWEEN 0 AND 100"),
        ("brawl_small_blind_percent_snapshot", "5", "brawl_small_blind_percent_snapshot BETWEEN 1 AND 99"),
        ("brawl_big_blind_percent_snapshot", "10", "brawl_big_blind_percent_snapshot > brawl_small_blind_percent_snapshot AND brawl_big_blind_percent_snapshot <= 100"),
        ("brawl_action_timeout_seconds_snapshot", "60", "brawl_action_timeout_seconds_snapshot BETWEEN 10 AND 3600"),
        ("brawl_timeout_kick_threshold_snapshot", "3", "brawl_timeout_kick_threshold_snapshot BETWEEN 0 AND 10"),
        ("brawl_exit_penalty_percent_snapshot", "50", "brawl_exit_penalty_percent_snapshot BETWEEN 0 AND 100"),
    ],
    "texas_holdem_players": [
        ("consecutive_timeouts", "0", "consecutive_timeouts >= 0"),
        ("exit_extra_charge_amount", "0", "exit_extra_charge_amount >= 0"),
    ],
    "texas_holdem_daily_starts": [],
}


def _alter(table, *, upgrading):
    bind = op.get_bind()
    sqlite = bind.dialect.name == "sqlite"
    mode_table = table in {"texas_holdem_games", "texas_holdem_daily_starts"}
    checks = sa.inspect(bind).get_check_constraints(table)
    mode_checks = [item for item in checks if re.search(r"\bmode\b", item["sqltext"], re.I)] if mode_table else []
    with op.batch_alter_table(table, recreate="always" if sqlite else "auto") as batch:
        for item in mode_checks:
            batch.drop_constraint(item["name"], type_="check")
        if upgrading:
            for name, default, check in COLUMNS[table]:
                batch.add_column(sa.Column(name, sa.Integer(), nullable=False, server_default=default))
                batch.create_check_constraint(f"ck_{table}_{name}", check)
        else:
            for name, default, check in reversed(COLUMNS[table]):
                batch.drop_constraint(f"ck_{table}_{name}", type_="check")
                batch.drop_column(name)
        if mode_table:
            modes = "'cash', 'brawl', 'deathmatch'" if upgrading else "'cash', 'brawl'"
            batch.create_check_constraint(f"ck_{table}_mode", f"mode IN ({modes})")


def upgrade():
    bind = op.get_bind()
    if bind.execute(sa.text(
        "SELECT 1 FROM texas_holdem_games WHERE mode = 'brawl' AND active_key IS NOT NULL LIMIT 1"
    )).first():
        raise RuntimeError("Finish active Texas brawls before changing the rules")
    # The required revision exceeds Alembic's default VARCHAR(32) on PostgreSQL.
    if bind.dialect.name == "postgresql":
        version = next(col for col in sa.inspect(bind).get_columns("alembic_version")
                       if col["name"] == "version_num")
        if version["type"].length is not None and version["type"].length < len(revision):
            op.alter_column("alembic_version", "version_num", existing_type=version["type"],
                            type_=sa.String(64), existing_nullable=False)
    for table in COLUMNS:
        _alter(table, upgrading=True)


def downgrade():
    bind = op.get_bind()
    if bind.execute(sa.text(
        "SELECT 1 FROM texas_holdem_games WHERE mode IN ('brawl', 'deathmatch') "
        "AND active_key IS NOT NULL LIMIT 1"
    )).first() or bind.execute(sa.text(
        "SELECT 1 FROM texas_holdem_players WHERE exit_extra_charge_amount > 0 LIMIT 1"
    )).first():
        raise RuntimeError("Cannot downgrade with active multihand games or recorded wallet penalties")
    # The old schema has no deathmatch mode; preserve games and merge its quotas into brawl.
    daily = sa.table("texas_holdem_daily_starts", sa.column("id"), sa.column("user_id"),
                     sa.column("play_date"), sa.column("mode"), sa.column("count"))
    for row in bind.execute(sa.select(daily).where(daily.c.mode == "deathmatch")).mappings().all():
        existing = bind.execute(sa.select(daily).where(
            daily.c.user_id == row["user_id"], daily.c.play_date == row["play_date"],
            daily.c.mode == "brawl")).mappings().first()
        if existing:
            bind.execute(daily.update().where(daily.c.id == existing["id"]).values(count=existing["count"] + row["count"]))
            bind.execute(daily.delete().where(daily.c.id == row["id"]))
        else:
            bind.execute(daily.update().where(daily.c.id == row["id"]).values(mode="brawl"))
    bind.execute(sa.text("UPDATE texas_holdem_games SET mode='brawl' WHERE mode='deathmatch'"))
    for table in reversed(COLUMNS):
        _alter(table, upgrading=False)
