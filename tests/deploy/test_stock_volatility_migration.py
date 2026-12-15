"""Real SQLite and isolated PostgreSQL data-migration checks."""
import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
import sqlalchemy as sa

from .test_blackjack_migration import database


@pytest.mark.parametrize("previous", [None, 1, 0, 2.5])
def test_upgrade_sets_three_once_without_rewriting_history(database, previous):
    path = Path(__file__).resolve().parents[2] / "migrations/versions/20261215_128_stock_volatility.py"
    spec = importlib.util.spec_from_file_location("stock_volatility_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    stocks = sa.Table("stock_exchange", sa.MetaData(), sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("settings", sa.JSON), sa.Column("state", sa.JSON))
    stocks.metadata.create_all(database)
    settings = {"enabled": True, "sell_fee_percent": 5, "quote_push_times": ["09:30"]}
    if previous is not None:
        settings["volatility_multiplier"] = previous
    state = {"pool": 2000, "positions": {"p1": {"amount": 50}},
             "orders": {"o1": {"paid": 60, "volatility_multiplier": 1}},
             "reports": {"2026-12-14": {"volatility_multiplier": 1}}}
    with database.begin() as conn:
        conn.execute(stocks.insert(), {"id": 1, "settings": settings, "state": state})
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
        row = conn.execute(sa.select(stocks)).mappings().one()
        assert row["settings"] == {**settings, "volatility_multiplier": 3}
        assert row["state"] == state
        # Later edits belong to the operator and survive app/database rollback.
        conn.execute(stocks.update().values(settings={**row["settings"], "volatility_multiplier": 1.5}))
        with Operations.context(MigrationContext.configure(conn)):
            migration.downgrade()
        assert conn.scalar(sa.select(stocks.c.settings))["volatility_multiplier"] == 1.5
        assert conn.scalar(sa.select(stocks.c.state)) == state


def test_upgrade_empty_exchange_is_safe(database):
    path = Path(__file__).resolve().parents[2] / "migrations/versions/20261215_128_stock_volatility.py"
    spec = importlib.util.spec_from_file_location("empty_stock_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    stocks = sa.Table("stock_exchange", sa.MetaData(), sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("settings", sa.JSON), sa.Column("state", sa.JSON))
    stocks.metadata.create_all(database)
    with database.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
        assert conn.scalar(sa.select(sa.func.count()).select_from(stocks)) == 0
