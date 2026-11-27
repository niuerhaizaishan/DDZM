"""Expire idle signups and remember each round's final warning deadline."""

from datetime import timedelta

from alembic import op
import sqlalchemy as sa


revision = "20261121_120_star_disk_timing"
down_revision = "20261121_119_star_disk"
branch_labels = None
depends_on = None

COMMAND_DESCRIPTION = "为本轮星盘延时1至300秒"


def upgrade():
    op.add_column("star_disk_rounds", sa.Column("reminded_deadline", sa.DateTime(timezone=True)))
    bind = op.get_bind()
    games = sa.Table("star_disk_games", sa.MetaData(), autoload_with=bind)
    signups = bind.execute(sa.select(games.c.id, games.c.created_at).where(
        games.c.state == "signup", games.c.deadline.is_(None)))
    for game_id, created_at in signups:
        bind.execute(games.update().where(games.c.id == game_id).values(
            deadline=created_at + timedelta(seconds=300)))
    commands = sa.Table("command_definitions", sa.MetaData(), autoload_with=bind)
    if bind.scalar(sa.select(commands.c.command).where(commands.c.command == "/延时")) is None:
        bind.execute(commands.insert().values(command="/延时", syntax="/延时 秒数",
            description=COMMAND_DESCRIPTION, enabled=True, is_custom=False, created_at=sa.func.now()))


def downgrade():
    bind = op.get_bind()
    commands = sa.Table("command_definitions", sa.MetaData(), autoload_with=bind)
    bind.execute(commands.delete().where(commands.c.command == "/延时",
        commands.c.description == COMMAND_DESCRIPTION, commands.c.is_custom.is_(False)))
    op.drop_column("star_disk_rounds", "reminded_deadline")
