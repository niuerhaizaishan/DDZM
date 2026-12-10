import importlib.util
import os
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
import pytest
import sqlalchemy as sa


@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("dialect", ["sqlite", "postgresql"])
def test_polish_upgrade_preserves_old_rules_seats_money_and_custom_copy(tmp_path, monkeypatch, dialect, legacy):
    root = Path(__file__).resolve().parents[2]
    schema = "polish_migration_" + uuid4().hex
    admin_engine = None
    if dialect == "postgresql":
        url = os.environ.get("MISTREALM_TEST_DATABASE_URL")
        if not url:
            pytest.skip("isolated PostgreSQL is required")
        admin_engine = sa.create_engine(url)
        with admin_engine.begin() as connection:
            connection.execute(sa.text(f'CREATE SCHEMA "{schema}"'))
        url = admin_engine.url.update_query_dict({"options": f"-csearch_path={schema}"})
        url = url.render_as_string(hide_password=False)
    else:
        url = f"sqlite+pysqlite:///{tmp_path / 'polish.db'}"
    monkeypatch.setenv("DZMM_DATABASE_URL", url)
    engine = sa.create_engine(url)
    try:
        metadata = sa.MetaData()
        users = sa.Table("users", metadata, sa.Column("id", sa.Integer, primary_key=True), sa.Column("balance", sa.Integer))
        games = sa.Table("texas_holdem_games", metadata, sa.Column("id", sa.Integer, primary_key=True), sa.Column("buy_in", sa.Integer))
        players = sa.Table("star_disk_players", metadata, sa.Column("seat", sa.Integer, primary_key=True))
        rounds = sa.Table("star_disk_rounds", metadata, sa.Column("sequence", sa.Integer, primary_key=True), sa.Column("actor_seat", sa.Integer))
        templates = sa.Table("command_reply_templates", metadata, sa.Column("command", sa.String(32)), sa.Column("scenario", sa.String(64)), sa.Column("template", sa.Text))
        metadata.create_all(engine)
        spec = importlib.util.spec_from_file_location("polish_migration", root / "migrations/versions/20261210_124_game_stock_polish.py")
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        usage = next(row for row in migration.TEMPLATE_UPDATES if row[:2] == ("/德州扑克", "usage"))
        with engine.begin() as connection:
            connection.execute(users.insert().values(id=1, balance=87))
            connection.execute(games.insert().values(id=1, buy_in=100))
            connection.execute(players.insert().values(seat=3))
            connection.execute(rounds.insert().values(sequence=2, actor_seat=3))
            connection.execute(templates.insert(), [{"command": usage[0], "scenario": usage[1], "template": migration.LEGACY_USAGE if legacy else usage[2]},
                {"command": "/德州扑克", "scenario": "created_brawl", "template": "管理员自定义：{带入}"}])
        config = Config(str(root / "alembic.ini"))
        command.stamp(config, migration.down_revision)
        command.upgrade(config, migration.revision)
        with engine.connect() as connection:
            assert connection.execute(sa.text("SELECT brawl_rules_version, buy_in FROM texas_holdem_games")).one() == (0, 100)
            assert connection.execute(sa.text("SELECT seat, left_at FROM star_disk_players")).one() == (3, None)
            assert connection.execute(sa.text("SELECT actor_seat, circle, cancelled_reason FROM star_disk_rounds")).one() == (3, None, None)
            assert connection.scalar(sa.select(users.c.balance)) == 87
            stored = dict(connection.execute(sa.select(templates.c.scenario, templates.c.template)).all())
            assert stored["usage"] == usage[3] and "小盲5、大盲10" in stored["usage"]
            assert stored["created_brawl"] == "管理员自定义：{带入}"
        command.downgrade(config, migration.down_revision)
        with engine.connect() as connection:
            stored = dict(connection.execute(sa.select(templates.c.scenario, templates.c.template)).all())
            assert stored["usage"] == usage[2]
            assert stored["created_brawl"] == "管理员自定义：{带入}"
        assert "brawl_rules_version" not in {c["name"] for c in sa.inspect(engine).get_columns("texas_holdem_games")}
        with engine.connect() as connection:
            assert connection.scalar(sa.select(users.c.balance)) == 87
    finally:
        engine.dispose()
        if admin_engine is not None:
            with admin_engine.begin() as connection:
                connection.execute(sa.text(f'DROP SCHEMA "{schema}" CASCADE'))
            admin_engine.dispose()
