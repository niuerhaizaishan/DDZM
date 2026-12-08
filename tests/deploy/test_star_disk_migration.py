from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import Boolean, Column, DateTime, Integer, JSON, MetaData, String, Table, Text, Uuid, create_engine, inspect, select


def test_star_disk_upgrade_downgrade_preserves_players_and_other_games(tmp_path, monkeypatch):
    url = f"sqlite+pysqlite:///{tmp_path / 'star-disk.db'}"
    monkeypatch.setenv("DZMM_DATABASE_URL", url)
    engine = create_engine(url)
    metadata = MetaData()
    users = Table("users", metadata, Column("id", Uuid, primary_key=True), Column("balance", Integer))
    groups = Table("group_chats", metadata, Column("id", Uuid, primary_key=True), Column("enabled_game_types", JSON))
    commands = Table("command_definitions", metadata,
        Column("command", String(32), primary_key=True), Column("syntax", Text, nullable=False),
        Column("description", Text, nullable=False), Column("enabled", Boolean, nullable=False),
        Column("is_custom", Boolean, nullable=False), Column("created_at", DateTime, nullable=False))
    metadata.create_all(engine)
    group_id, user_id = uuid4(), uuid4()
    with engine.begin() as connection:
        connection.execute(users.insert().values(id=user_id, balance=42))
        connection.execute(groups.insert().values(id=group_id, enabled_game_types=["king_game", "liar_dice"]))
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    command.stamp(config, "20261121_118_newcomer")
    command.upgrade(config, "20261121_119_star_disk")
    assert {n for n in inspect(engine).get_table_names() if n.startswith("star_disk_")} == {
        "star_disk_versions", "star_disk_settings", "star_disk_previews", "star_disk_games", "star_disk_players", "star_disk_rounds"}
    with engine.connect() as connection:
        assert connection.scalar(select(users.c.balance)) == 42
        assert connection.scalar(select(groups.c.enabled_game_types)) == ["king_game", "liar_dice", "star_disk"]
        assert set(connection.scalars(select(commands.c.command))) == {"/色色星盘", "/转"}
    command.downgrade(config, "20261121_118_newcomer")
    assert not any(n.startswith("star_disk_") for n in inspect(engine).get_table_names())
    with engine.connect() as connection:
        assert connection.scalar(select(users.c.balance)) == 42
        assert connection.scalar(select(groups.c.enabled_game_types)) == ["king_game", "liar_dice"]
        assert list(connection.scalars(select(commands.c.command))) == []
    engine.dispose()
