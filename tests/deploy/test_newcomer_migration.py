from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import (
    CheckConstraint, Column, ForeignKey, Integer, MetaData, String, Table, Uuid,
    create_engine, inspect, select, text,
)
from sqlalchemy.exc import IntegrityError


def test_newcomer_migration_roundtrip_preserves_accounts_and_balance(tmp_path, monkeypatch):
    url = f"sqlite+pysqlite:///{tmp_path / 'newcomer.db'}"
    monkeypatch.setenv("DZMM_DATABASE_URL", url)
    engine = create_engine(url)
    metadata = MetaData()
    Table("users", metadata, Column("id", Uuid, primary_key=True), Column("balance", Integer))
    for name in ("balance_transactions", "honor_awards"):
        Table(name, metadata, Column("id", Uuid, primary_key=True))
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO users(id,balance) VALUES ('00000000000000000000000000000001',42)"))
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    command.stamp(config, "20261117_117_heat_values_compat")
    command.upgrade(config, "20261121_118_newcomer")
    names = {name for name in inspect(engine).get_table_names() if name.startswith("newcomer_")}
    assert len(names) == 9
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT balance FROM users")) == 42
        assert connection.scalar(text("SELECT count(*) FROM newcomer_players")) == 0
    command.downgrade(config, "20261117_117_heat_values_compat")
    assert not any(name.startswith("newcomer_") for name in inspect(engine).get_table_names())
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT balance FROM users")) == 42
    engine.dispose()


def test_newcomer_honor_migration_accepts_expiring_awards_and_keeps_permanent_history(tmp_path, monkeypatch):
    url = f"sqlite+pysqlite:///{tmp_path / 'newcomer-honor.db'}"
    monkeypatch.setenv("DZMM_DATABASE_URL", url)
    engine = create_engine(url)
    metadata = MetaData()
    awards = Table(
        "honor_awards", metadata,
        Column("id", Integer, primary_key=True),
        Column("user_id", Integer),
        Column("source", String, nullable=False),
        Column("period_id", Integer),
        Column("season_code", String),
        Column("valid_from", String, nullable=False),
        Column("expires_at", String),
        Column("revoked_at", String),
        CheckConstraint(
            "(source = 'weekly' AND period_id IS NOT NULL AND expires_at IS NOT NULL "
            "AND season_code IS NULL AND revoked_at IS NULL) OR "
            "(source IN ('season', 'manual') AND period_id IS NULL AND expires_at IS NULL "
            "AND user_id IS NOT NULL AND ((source = 'season' AND season_code IS NOT NULL) "
            "OR (source = 'manual' AND season_code IS NULL)))",
            name="ck_honor_award_source",
        ),
    )
    rewards = Table("newcomer_rewards", metadata, Column("award_id", ForeignKey(awards.c.id), primary_key=True))
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(awards.insert().values(id=1, user_id=1, source="manual", valid_from="2026-11-21"))
        connection.execute(rewards.insert().values(award_id=1))

    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    previous = "20261122_122_star_disk_notice"
    revision = "20261123_123_newcomer_honor"
    command.stamp(config, previous)
    command.upgrade(config, revision)
    with engine.begin() as connection:
        assert connection.execute(select(awards.c.source, awards.c.expires_at)).one() == ("manual", None)
        assert connection.scalar(select(rewards.c.award_id)) == 1
        with pytest.raises(IntegrityError):
            connection.execute(awards.insert().values(
                id=2, user_id=2, source="newcomer", valid_from="2026-11-23",
            ))
        connection.execute(awards.insert().values(
            id=2, user_id=2, source="newcomer", valid_from="2026-11-23", expires_at="2026-12-23",
        ))

    with pytest.raises(RuntimeError, match="Expiring newcomer honor history"):
        command.downgrade(config, previous)
    with engine.begin() as connection:
        assert connection.scalar(select(awards.c.expires_at).where(awards.c.id == 2)) == "2026-12-23"
        connection.execute(awards.delete().where(awards.c.id == 2))
    command.downgrade(config, previous)
    with engine.connect() as connection:
        assert connection.scalar(select(rewards.c.award_id)) == 1
    engine.dispose()


def test_twenty_task_migration_restarts_only_active_legacy_challenges(tmp_path, monkeypatch):
    from datetime import datetime, timedelta
    from sqlalchemy.orm import sessionmaker

    from dzmm_bot.core import newcomer, schema
    from dzmm_bot.core.newcomer_config import TASKS
    from dzmm_bot.core.newcomer_models import NewcomerPlayer, NewcomerReward, NewcomerSettings
    from dzmm_bot.core.repository import CoreRepository

    cutoff = datetime(2026, 11, 24, 12, tzinfo=schema.BEIJING)
    monkeypatch.setattr(schema, "beijing_now", lambda: cutoff)
    url = f"sqlite+pysqlite:///{tmp_path / 'newcomer-plan.db'}"
    monkeypatch.setenv("DZMM_DATABASE_URL", url)
    engine = create_engine(url)
    schema.Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory)
    with factory.begin() as session:
        session.add(NewcomerSettings(id=1, config={"task_plan": 1, "enabled": True}, version=1))

    players = {}
    for name, days in (("active", 1), ("expired", 4), ("graduate", 2)):
        joined = cutoff - timedelta(days=days)
        user, _ = repo.create_user(name, name, joined, 0)
        players[name] = user.id
        with factory.begin() as session:
            newcomer.enroll(session, user.id, joined)
            for task in TASKS if name == "graduate" else ("1-2",):
                newcomer.record_task(session, user.id, task, joined, f"legacy:{task}")
            player = session.get(NewcomerPlayer, user.id)
            player.rules = {key: value for key, value in player.rules.items() if key != "task_plan"}
    with factory.begin() as session:
        row = session.get(NewcomerSettings, 1)
        row.config = {key: value for key, value in newcomer.settings(session).items()
                      if key not in {"version", "task_plan"}}

    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    command.stamp(config, "20261123_123_newcomer_honor")
    command.upgrade(config, "20261124_124_newcomer_tasks")

    active = players["active"]
    with factory.begin() as session:
        state = newcomer.view(session, active, cutoff)
        assert state["started_at"] == cutoff and state["deadline"] == cutoff + timedelta(hours=72)
        assert state["completed"] == ["v2:1-1"] and state["earned"] == 5
        assert session.get(schema.UserRecord, active).balance == 15
        assert session.get(NewcomerReward, (active, "task:1-2")).amount == 5
        assert newcomer.view(session, players["expired"], cutoff)["expired"]
        assert newcomer.view(session, players["graduate"], cutoff)["earned"] == 155
        assert len(newcomer.settings(session)["task_labels"]) == 20
        newcomer.switch_active_challenges(session, cutoff + timedelta(hours=1))
        assert newcomer.view(session, active, cutoff)["started_at"] == cutoff
        assert session.get(schema.UserRecord, active).balance == 15
    engine.dispose()
