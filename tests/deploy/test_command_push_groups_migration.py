import os
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config


@pytest.mark.parametrize("dialect", ["sqlite", "postgresql"])
def test_upgrade_and_downgrade_preserve_command_settings(tmp_path, monkeypatch, dialect):
    root = Path(__file__).resolve().parents[2]
    schema = "push_migration_" + uuid4().hex
    admin_engine = None
    if dialect == "postgresql":
        url = os.environ.get("MISTREALM_TEST_DATABASE_URL")
        if not url:
            pytest.skip("isolated PostgreSQL is required")
        admin_engine = sa.create_engine(url)
        with admin_engine.begin() as connection:
            connection.execute(sa.text(f'CREATE SCHEMA "{schema}"'))
        url = admin_engine.url.update_query_dict({"options": f"-csearch_path={schema}"}).render_as_string(hide_password=False)
    else:
        url = f"sqlite+pysqlite:///{tmp_path / 'commands.db'}"
    monkeypatch.setenv("DZMM_DATABASE_URL", url)
    engine = sa.create_engine(url)
    try:
        with engine.begin() as connection:
            # Earlier merge migration 20261125_126 widens this column to TEXT.
            connection.execute(sa.text("CREATE TABLE alembic_version (version_num TEXT PRIMARY KEY)"))
            connection.execute(sa.text("CREATE TABLE command_definitions (command VARCHAR(32) PRIMARY KEY, enabled BOOLEAN NOT NULL, reply_value TEXT)"))
            connection.execute(sa.text("INSERT INTO command_definitions VALUES ('/部门', false, '自定义回复')"))
        config = Config(str(root / "alembic.ini"))
        command.stamp(config, "20261210_125_blackjack_multi_hand")
        command.upgrade(config, "20261213_126_command_push_groups")
        table = sa.Table("command_definitions", sa.MetaData(), autoload_with=engine)
        with engine.begin() as connection:
            row = connection.execute(sa.select(table)).mappings().one()
            assert row["push_group_ids"] == [] and not row["enabled"] and row["reply_value"] == "自定义回复"
            connection.execute(table.update().values(push_group_ids=[str(uuid4())]))
        command.downgrade(config, "20261210_125_blackjack_multi_hand")
        assert "push_group_ids" not in {col["name"] for col in sa.inspect(engine).get_columns("command_definitions")}
        with engine.connect() as connection:
            assert connection.execute(sa.text("SELECT enabled, reply_value FROM command_definitions")).one() == (False, "自定义回复")
    finally:
        engine.dispose()
        if admin_engine is not None:
            with admin_engine.begin() as connection:
                connection.execute(sa.text(f'DROP SCHEMA "{schema}" CASCADE'))
            admin_engine.dispose()
