import importlib.util
import json
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text


def test_market_push_migration_preserves_existing_rules_and_defaults_on():
    path = Path(__file__).resolve().parents[2] / 'migrations/versions/20261127_132_dark_market_push.py'
    spec = importlib.util.spec_from_file_location('market_push_migration', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine('sqlite+pysqlite:///:memory:')
    with engine.begin() as connection:
        connection.execute(text('CREATE TABLE dark_market_settings (id INTEGER PRIMARY KEY, fee_percent INTEGER NOT NULL)'))
        connection.execute(text('INSERT INTO dark_market_settings VALUES (1, 9)'))
        with Operations.context(MigrationContext.configure(connection)):
            module.upgrade()
            row = connection.execute(text('SELECT fee_percent, push_enabled, push_times, last_push_at FROM dark_market_settings')).one()
            assert (row.fee_percent, row.push_enabled, row.last_push_at) == (9, 1, None)
            assert json.loads(row.push_times) == ['00:00', '08:00', '12:00', '16:00', '20:00']
            module.downgrade()
        assert connection.execute(text('SELECT fee_percent FROM dark_market_settings')).scalar_one() == 9
