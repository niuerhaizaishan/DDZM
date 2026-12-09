"""Isolate destructive PostgreSQL migration checks from one another."""
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


@pytest.fixture
def mistrealm_database_url(request):
    url = getattr(request.module, 'URL', None) or os.environ.get('MISTREALM_TEST_DATABASE_URL')
    if not url:
        pytest.skip('requires isolated PostgreSQL MISTREALM_TEST_DATABASE_URL')
    schema = 'ddzm_test_' + uuid4().hex
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    scoped = make_url(url).update_query_dict({'options': f'-csearch_path={schema}'})
    try:
        yield scoped.render_as_string(hide_password=False)
    finally:
        with engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        engine.dispose()
