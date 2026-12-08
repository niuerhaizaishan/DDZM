from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Boolean, Column, DateTime, Integer, JSON, MetaData, String, Table, Text, Uuid, create_engine, inspect, select


@pytest.mark.parametrize("custom_commands", [False, True])
def test_vote_migration_preserves_content_signup_history_and_command_ownership(tmp_path, monkeypatch, custom_commands):
    url = f"sqlite+pysqlite:///{tmp_path / 'vote.db'}"
    monkeypatch.setenv("DZMM_DATABASE_URL", url)
    engine = create_engine(url)
    metadata = MetaData()
    games = Table("star_disk_games", metadata,
        Column("id", Uuid, primary_key=True), Column("state", String(32)),
        Column("deadline", DateTime), Column("turn_seconds", Integer), Column("round_number", Integer))
    rounds = Table("star_disk_rounds", metadata,
        Column("game_id", Uuid, primary_key=True), Column("sequence", Integer, primary_key=True),
        Column("started_at", DateTime), Column("selected", JSON), Column("timeout_stage", String(32)))
    settings = Table("star_disk_settings", metadata, Column("id", Integer, primary_key=True),
        Column("content_version", Integer), Column("turn_timeout_seconds", Integer))
    commands = Table("command_definitions", metadata,
        Column("command", String(32), primary_key=True), Column("syntax", Text),
        Column("description", Text), Column("enabled", Boolean), Column("is_custom", Boolean),
        Column("created_at", DateTime))
    metadata.create_all(engine)
    started = datetime(2026, 11, 22, 12)
    deadline = started + timedelta(seconds=300)
    states = ["signup", "awaiting_spin", "awaiting_pick", "awaiting_continue", "timed_out", "ended"]
    ids = [uuid4() for _ in states]
    with engine.begin() as connection:
        connection.execute(games.insert(), [dict(id=uid, state=state, deadline=deadline,
            turn_seconds=300, round_number=1) for uid, state in zip(ids, states)])
        connection.execute(rounds.insert(), [dict(game_id=uid, sequence=1, started_at=started,
            selected=[2, 4], timeout_stage="awaiting_pick" if state == "timed_out" else None)
            for uid, state in zip(ids, states)])
        connection.execute(settings.insert().values(id=1, content_version=2, turn_timeout_seconds=300))
        connection.execute(commands.insert().values(command="/延时", syntax="/延时 秒数",
            description="自定义命令" if custom_commands else "为本轮星盘延时1至300秒",
            enabled=False if custom_commands else True, is_custom=custom_commands, created_at=started))
        if custom_commands:
            connection.execute(commands.insert().values(command="/选", syntax="自定义",
                description="已有自定义", enabled=False, is_custom=True, created_at=started))
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    command.stamp(config, "20261121_120_star_disk_timing")
    command.upgrade(config, "20261121_121_star_disk_vote")
    upgraded_rounds = Table("star_disk_rounds", MetaData(), autoload_with=engine)
    upgraded_settings = Table("star_disk_settings", MetaData(), autoload_with=engine)
    with engine.connect() as connection:
        saved = {row.id: row.deadline for row in connection.execute(select(games))}
        assert saved == {uid: None if state in states[1:4] else deadline for uid, state in zip(ids, states)}
        assert all(row.selected == [2, 4] and row.penalty_vote is None for row in connection.execute(select(upgraded_rounds)))
        row = connection.execute(select(upgraded_settings)).one()
        assert (row.content_version, row.turn_timeout_seconds, row.penalty_notice) == (2, 300, "recorded")
        saved_commands = {row.command: row for row in connection.execute(select(commands))}
        assert {"/选", "/发起惩罚", "/确认惩罚"} <= saved_commands.keys()
        assert ("/延时" in saved_commands) == custom_commands
        if custom_commands:
            assert saved_commands["/选"].description == "已有自定义"
    command.downgrade(config, "20261121_120_star_disk_timing")
    assert "penalty_vote" not in {c["name"] for c in inspect(engine).get_columns("star_disk_rounds")}
    assert "penalty_notice" not in {c["name"] for c in inspect(engine).get_columns("star_disk_settings")}
    with engine.connect() as connection:
        assert all(row.deadline == deadline for row in connection.execute(select(games)))
        assert connection.scalar(select(settings.c.content_version)) == 2
        remaining = {row.command: row for row in connection.execute(select(commands))}
        assert set(remaining) == ({"/选", "/延时"} if custom_commands else {"/延时"})
        if custom_commands:
            assert remaining["/延时"].description == "自定义命令" and not remaining["/延时"].enabled
    engine.dispose()
