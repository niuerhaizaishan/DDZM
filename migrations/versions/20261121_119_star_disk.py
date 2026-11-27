"""Versioned star disk content, fixed seats and round records for group games."""
from alembic import op
import sqlalchemy as sa

revision = "20261121_119_star_disk"
down_revision = "20261121_118_newcomer"
branch_labels = None
depends_on = None


def _update_group_types(bind, add):
    # Reflection preserves the deployed JSON/JSONB and UUID types on both dialects.
    group = sa.Table("group_chats", sa.MetaData(), autoload_with=bind)
    for gid, types in bind.execute(sa.select(group.c.id, group.c.enabled_game_types)):
        if "star_disk" in (types or []) and not add:
            updated = [item for item in types if item != "star_disk"]
        elif "star_disk" not in (types or []) and add:
            updated = [*(types or []), "star_disk"]
        else:
            continue
        bind.execute(group.update().where(group.c.id == gid).values(enabled_game_types=updated))


def upgrade():
    uid, ts = sa.Uuid(), sa.DateTime(timezone=True)
    op.create_table("star_disk_versions",
        sa.Column("version", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("rows", sa.JSON, nullable=False), sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("created_at", ts, nullable=False))
    op.create_table("star_disk_settings",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("enabled", sa.Boolean, nullable=False),
        sa.Column("turn_timeout_seconds", sa.Integer, nullable=False),
        sa.Column("settings_version", sa.Integer, nullable=False),
        sa.Column("content_version", sa.Integer, sa.ForeignKey("star_disk_versions.version"), nullable=False))
    op.create_table("star_disk_previews",
        sa.Column("id", uid, primary_key=True), sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("base_version", sa.Integer, sa.ForeignKey("star_disk_versions.version"), nullable=False),
        sa.Column("rows", sa.JSON, nullable=False), sa.Column("expires_at", ts, nullable=False),
        sa.Column("result_version", sa.Integer, sa.ForeignKey("star_disk_versions.version")))
    op.create_table("star_disk_games",
        sa.Column("id", uid, primary_key=True),
        sa.Column("group_chat_id", uid, sa.ForeignKey("group_chats.id"), nullable=False),
        sa.Column("active_key", sa.String(16)), sa.Column("state", sa.String(32), nullable=False),
        sa.Column("content_version", sa.Integer, sa.ForeignKey("star_disk_versions.version"), nullable=False),
        sa.Column("turn_seconds", sa.Integer, nullable=False), sa.Column("round_number", sa.Integer, nullable=False),
        sa.Column("created_at", ts, nullable=False), sa.Column("started_at", ts), sa.Column("finished_at", ts),
        sa.Column("deadline", ts), sa.Column("finish_reason", sa.String(32)), sa.Column("statistics", sa.JSON),
        sa.UniqueConstraint("group_chat_id", "active_key", name="uq_star_disk_active"))
    op.create_index("ix_star_disk_deadlines", "star_disk_games", ["state", "deadline"])
    op.create_table("star_disk_players",
        sa.Column("game_id", uid, sa.ForeignKey("star_disk_games.id"), primary_key=True),
        sa.Column("user_id", uid, sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("seat", sa.Integer, nullable=False), sa.Column("display_name", sa.String(64), nullable=False),
        sa.UniqueConstraint("game_id", "seat", name="uq_star_disk_seat"))
    op.create_table("star_disk_rounds",
        sa.Column("game_id", uid, sa.ForeignKey("star_disk_games.id"), primary_key=True),
        sa.Column("sequence", sa.Integer, primary_key=True), sa.Column("actor_seat", sa.Integer, nullable=False),
        sa.Column("started_at", ts, nullable=False), sa.Column("aspect", sa.String(16)),
        sa.Column("star", sa.String(8)), sa.Column("light", sa.String(16)), sa.Column("selected", sa.JSON),
        sa.Column("timeout_stage", sa.String(32)))
    bind = op.get_bind()
    _update_group_types(bind, True)
    defs = sa.Table("command_definitions", sa.MetaData(), autoload_with=bind)
    for name, description in (("/色色星盘", "创建色色星盘报名局"), ("/转", "转动本轮星盘")):
        if bind.scalar(sa.select(defs.c.command).where(defs.c.command == name)) is None:
            bind.execute(defs.insert().values(command=name, syntax=name, description=description,
                         enabled=True, is_custom=False, created_at=sa.func.now()))


def downgrade():
    bind = op.get_bind()
    _update_group_types(bind, False)
    defs = sa.Table("command_definitions", sa.MetaData(), autoload_with=bind)
    for name, description in (("/色色星盘", "创建色色星盘报名局"), ("/转", "转动本轮星盘")):
        bind.execute(defs.delete().where(defs.c.command == name, defs.c.description == description,
                                        defs.c.is_custom.is_(False)))
    for table in ("rounds", "players", "games", "previews", "settings", "versions"):
        op.drop_table("star_disk_" + table)
