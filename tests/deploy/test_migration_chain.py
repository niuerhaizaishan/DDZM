"""Exercise the complete schema separately from focused historical fixtures."""
import os
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory


def test_complete_chain_preserves_history_and_repeated_upgrade(monkeypatch):
    root = Path(__file__).resolve().parents[2]
    url = os.environ.get("MISTREALM_TEST_DATABASE_URL")
    if not url:
        pytest.skip("isolated PostgreSQL is required")
    admin = sa.create_engine(url)
    schema = "chain_" + uuid4().hex
    with admin.begin() as connection:
        connection.execute(sa.text(f'CREATE SCHEMA "{schema}"'))
    url = admin.url.update_query_dict(
        {"options": f"-csearch_path={schema}"}
    ).render_as_string(hide_password=False)
    monkeypatch.setenv("DZMM_DATABASE_URL", url)
    engine = sa.create_engine(url)
    try:
        config = Config(str(root / "alembic.ini"))
        scripts = ScriptDirectory.from_config(config)
        head, = scripts.get_heads()
        command.upgrade(config, "20261109_merge_permanent_honors")
        with engine.begin() as connection:
            connection.execute(sa.text(
                "UPDATE company_lottery_settings SET ticket_price=7 WHERE id=1"
            ))
            before = connection.execute(sa.text(
                "SELECT amount, balance_after FROM company_lottery_pool_ledger ORDER BY id"
            )).all()
        command.upgrade(config, "head")
        command.upgrade(config, "head")
        with engine.connect() as connection:
            assert connection.scalar(sa.text("SELECT version_num FROM alembic_version")) == head
            assert connection.scalar(sa.text(
                "SELECT ticket_price FROM company_lottery_settings WHERE id=1"
            )) == 7
            assert connection.execute(sa.text(
                "SELECT amount, balance_after FROM company_lottery_pool_ledger ORDER BY id"
            )).all() == before
        columns = {c["name"] for c in sa.inspect(engine).get_columns("texas_holdem_settings")}
        assert {"deathmatch_maximum_buy_in", "deathmatch_blind_increase_hands"} <= columns
        inspector = sa.inspect(engine)
        birthday_columns = {c["name"] for c in inspector.get_columns("birthday_settings")}
        assert "greet_times" in birthday_columns and "greet_time" not in birthday_columns
        assert any(
            set(constraint["column_names"]) == {"announce_date", "slot"}
            for constraint in inspector.get_unique_constraints("birthday_greet_announcements")
        )
    finally:
        engine.dispose()
        if admin is not None:
            with admin.begin() as connection:
                connection.execute(sa.text(f'DROP SCHEMA "{schema}" CASCADE'))
            admin.dispose()
