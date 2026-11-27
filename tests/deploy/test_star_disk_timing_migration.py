from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import Boolean, Column, DateTime, Integer, MetaData, String, Table, Text, Uuid, create_engine, inspect, select


def test_timing_migration_backfills_only_idle_signup_and_preserves_history(tmp_path, monkeypatch):
    url = f"sqlite+pysqlite:///{tmp_path / 'star-disk-timing.db'}"
    monkeypatch.setenv("DZMM_DATABASE_URL", url)
    engine = create_engine(url)
    metadata = MetaData()
    games = Table("star_disk_games", metadata,
        Column("id", Uuid, primary_key=True), Column("state", String(32), nullable=False),
        Column("created_at", DateTime(timezone=True), nullable=False),
        Column("deadline", DateTime(timezone=True)))
    rounds = Table("star_disk_rounds", metadata,
        Column("game_id", Uuid, primary_key=True), Column("sequence", Integer, primary_key=True))
    commands = Table("command_definitions", metadata,
        Column("command", String(32), primary_key=True), Column("syntax", Text, nullable=False),
        Column("description", Text, nullable=False), Column("enabled", Boolean, nullable=False),
        Column("is_custom", Boolean, nullable=False), Column("created_at", DateTime, nullable=False))
    metadata.create_all(engine)
    created = datetime(2026, 11, 21, 12)
    ids = [uuid4() for _ in range(4)]
    fixed_deadline = created + timedelta(seconds=900)
    with engine.begin() as connection:
        connection.execute(games.insert(), [
            dict(id=ids[0], state="signup", created_at=created, deadline=None),
            dict(id=ids[1], state="signup", created_at=created, deadline=fixed_deadline),
            dict(id=ids[2], state="awaiting_spin", created_at=created, deadline=fixed_deadline),
            dict(id=ids[3], state="ended", created_at=created, deadline=None),
        ])
        connection.execute(rounds.insert().values(game_id=ids[2], sequence=1))
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    command.stamp(config, "20261121_119_star_disk")
    command.upgrade(config, "20261121_120_star_disk_timing")
    assert "reminded_deadline" in {column["name"] for column in inspect(engine).get_columns("star_disk_rounds")}
    with engine.connect() as connection:
        saved = {row.id: row.deadline for row in connection.execute(select(games))}
        assert saved == {ids[0]: created + timedelta(seconds=300), ids[1]: fixed_deadline,
                         ids[2]: fixed_deadline, ids[3]: None}
        assert connection.scalar(select(commands.c.syntax).where(commands.c.command == "/延时")) == "/延时 秒数"
        assert connection.scalar(select(rounds.c.sequence)) == 1
    command.downgrade(config, "20261121_119_star_disk")
    assert "reminded_deadline" not in {column["name"] for column in inspect(engine).get_columns("star_disk_rounds")}
    with engine.connect() as connection:
        assert connection.scalar(select(rounds.c.sequence)) == 1
        assert connection.scalar(select(games.c.deadline).where(games.c.id == ids[0])) == created + timedelta(seconds=300)
        assert list(connection.scalars(select(commands.c.command))) == []
    engine.dispose()


def test_timing_migration_keeps_existing_custom_delay_command(tmp_path, monkeypatch):
    url = f"sqlite+pysqlite:///{tmp_path / 'star-disk-custom-delay.db'}"
    monkeypatch.setenv("DZMM_DATABASE_URL", url)
    engine = create_engine(url)
    metadata = MetaData()
    Table("star_disk_games", metadata, Column("id", Uuid, primary_key=True),
          Column("state", String(32)), Column("created_at", DateTime), Column("deadline", DateTime))
    Table("star_disk_rounds", metadata, Column("game_id", Uuid, primary_key=True), Column("sequence", Integer, primary_key=True))
    commands = Table("command_definitions", metadata, Column("command", String(32), primary_key=True),
        Column("syntax", Text), Column("description", Text), Column("enabled", Boolean),
        Column("is_custom", Boolean), Column("created_at", DateTime))
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(commands.insert().values(command="/延时", syntax="/延时", description="已有命令",
                                                   enabled=False, is_custom=True, created_at=datetime(2026, 11, 21)))
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    command.stamp(config, "20261121_119_star_disk")
    command.upgrade(config, "20261121_120_star_disk_timing")
    command.downgrade(config, "20261121_119_star_disk")
    with engine.connect() as connection:
        row = connection.execute(select(commands)).one()
        assert row.is_custom is True and row.enabled is False and row.description == "已有命令"
    engine.dispose()
