"""Store star disk votes and retire round deadlines."""

from datetime import timedelta

import sqlalchemy as sa
from alembic import op


revision = "20261121_121_star_disk_vote"
down_revision = "20261121_120_star_disk_timing"
branch_labels = None
depends_on = None

COMMANDS = (
    ("/选", "/选 玩家号 [玩家号]", "选择星盘本轮参与者"),
    ("/发起惩罚", "/发起惩罚 玩家号", "发起星盘本轮违规投票"),
    ("/确认惩罚", "/确认惩罚", "确认星盘本轮违规投票"),
)
OLD_DESCRIPTION = "为本轮星盘延时1至300秒"
ROUND_STATES = ("awaiting_spin", "awaiting_pick", "awaiting_continue")


def _add_command(bind, table, name, syntax, description):
    if bind.scalar(sa.select(table.c.command).where(table.c.command == name)) is None:
        bind.execute(table.insert().values(command=name, syntax=syntax, description=description,
            enabled=True, is_custom=False, created_at=sa.func.now()))


def upgrade():
    op.add_column("star_disk_rounds", sa.Column("penalty_vote", sa.JSON()))
    op.add_column("star_disk_settings", sa.Column("penalty_notice", sa.String(24),
        nullable=False, server_default="recorded"))
    bind = op.get_bind()
    games = sa.Table("star_disk_games", sa.MetaData(), autoload_with=bind)
    bind.execute(games.update().where(games.c.state.in_(ROUND_STATES)).values(deadline=None))
    commands = sa.Table("command_definitions", sa.MetaData(), autoload_with=bind)
    bind.execute(commands.delete().where(commands.c.command == "/延时",
        commands.c.description == OLD_DESCRIPTION, commands.c.is_custom.is_(False)))
    for name, syntax, description in COMMANDS:
        _add_command(bind, commands, name, syntax, description)


def downgrade():
    bind = op.get_bind()
    commands = sa.Table("command_definitions", sa.MetaData(), autoload_with=bind)
    for name, _, description in COMMANDS:
        bind.execute(commands.delete().where(commands.c.command == name,
            commands.c.description == description, commands.c.is_custom.is_(False)))
    _add_command(bind, commands, "/延时", "/延时 秒数", OLD_DESCRIPTION)
    games = sa.Table("star_disk_games", sa.MetaData(), autoload_with=bind)
    rounds = sa.Table("star_disk_rounds", sa.MetaData(), autoload_with=bind)
    active = bind.execute(sa.select(games.c.id, games.c.turn_seconds, rounds.c.started_at).join(
        rounds, (rounds.c.game_id == games.c.id) & (rounds.c.sequence == games.c.round_number)
    ).where(games.c.state.in_(ROUND_STATES), games.c.deadline.is_(None))).all()
    for game_id, seconds, started_at in active:
        bind.execute(games.update().where(games.c.id == game_id).values(
            deadline=started_at + timedelta(seconds=seconds)))
    op.drop_column("star_disk_settings", "penalty_notice")
    op.drop_column("star_disk_rounds", "penalty_vote")
