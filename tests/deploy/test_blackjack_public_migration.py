"""Retiring the bill entry must not mutate live or historical blackjack money."""
import importlib.util
from pathlib import Path
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
import sqlalchemy as sa

from .test_blackjack_migration import database


@pytest.mark.parametrize("custom", [False, True])
def test_public_upgrade_preserves_history_and_custom_commands(database, custom):
    path = Path(__file__).resolve().parents[2] / "migrations/versions/20261214_126_blackjack_public.py"
    spec = importlib.util.spec_from_file_location("blackjack_public_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    metadata = sa.MetaData()
    games = sa.Table("blackjack_games", metadata, sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("rules_version", sa.Integer), sa.Column("state", sa.String), sa.Column("guarantee", sa.Integer))
    commands = sa.Table("command_definitions", metadata, sa.Column("command", sa.String, primary_key=True),
        sa.Column("is_custom", sa.Boolean))
    metadata.create_all(database)
    ids = [uuid4(), uuid4()]
    with database.begin() as conn:
        conn.execute(games.insert(), [dict(id=ids[0], rules_version=1, state="signup", guarantee=100),
                                     dict(id=ids[1], rules_version=2, state="playing", guarantee=200)])
        conn.execute(commands.insert(), dict(command="/21点账单", is_custom=custom))
        with Operations.context(MigrationContext.configure(conn)):
            module.upgrade()
        assert conn.scalar(sa.select(sa.func.count()).select_from(commands)) == int(custom)
        assert conn.execute(sa.select(games.c.rules_version, games.c.state, games.c.guarantee).order_by(games.c.rules_version)).all() == [(1,"signup",100),(2,"playing",200)]
        conn.execute(games.insert(), dict(id=uuid4(), rules_version=3, state="finished", guarantee=300))
    with pytest.raises(RuntimeError, match="Retain blackjack v3 history"):
        with database.begin() as conn, Operations.context(MigrationContext.configure(conn)):
            module.downgrade()
