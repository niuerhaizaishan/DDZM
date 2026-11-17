import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa


ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    'legacy_adoption', ROOT / 'scripts/adopt_legacy_database.py'
)
adoption = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adoption)


@pytest.mark.parametrize(
    ('revision', 'message'),
    [
        ('unknown_revision', 'Unsupported legacy revisions'),
        (adoption.LEGACY_REVISION, 'Historical deployment tables are incomplete'),
    ],
)
def test_adoption_refuses_unrecognized_database_without_changes(revision, message):
    engine = sa.create_engine('sqlite://')
    with engine.begin() as connection:
        connection.execute(sa.text('CREATE TABLE alembic_version (version_num VARCHAR(32))'))
        connection.execute(sa.text('INSERT INTO alembic_version VALUES (:revision)'), {'revision': revision})
        connection.execute(sa.text('CREATE TABLE users (id INTEGER PRIMARY KEY, balance INTEGER)'))
        connection.execute(sa.text('INSERT INTO users VALUES (1, 735)'))
        before = adoption.fingerprint(connection, 'users')
        with pytest.raises(RuntimeError, match=message):
            adoption.adopt(connection, ROOT)
        assert adoption.fingerprint(connection, 'users') == before
        assert connection.scalar(sa.text('SELECT version_num FROM alembic_version')) == revision
        assert set(sa.inspect(connection).get_table_names()) == {'users', 'alembic_version'}
    engine.dispose()
