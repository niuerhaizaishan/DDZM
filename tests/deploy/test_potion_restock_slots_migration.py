import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
import sqlalchemy as sa

from .test_blackjack_migration import database


def test_upgrade_prices_schedules_and_preserves_stock_and_other_settings(database):
    path = Path(__file__).resolve().parents[2] / 'migrations/versions/20261215_127_potion_restock_slots.py'
    spec = importlib.util.spec_from_file_location('potion_slots_migration', path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    metadata = sa.MetaData()
    control = sa.Table('relationship_control', metadata, sa.Column('id', sa.Integer, primary_key=True), sa.Column('settings', sa.JSON))
    items = sa.Table('items', metadata, sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('system_key', sa.String), sa.Column('name', sa.String),
        sa.Column('price', sa.Integer), sa.Column('stock', sa.Integer), sa.Column('enabled', sa.Boolean))
    sa.Table('relationship_intimacy_events', metadata, sa.Column('source', sa.String), sa.Column('source_key', sa.String))
    metadata.create_all(database)
    with database.begin() as conn:
        conn.execute(control.insert(), {'id': 1, 'settings': {'fee': 456, 'restock_time': '08:35', 'spring_daily_restock_quantity': 20}})
        conn.execute(items.insert(), [
            {'id': 1, 'system_key': 'relationship_spring', 'name': '已改名春药', 'price': 25, 'stock': 3, 'enabled': False},
            {'id': 2, 'system_key': None, 'name': '伟哥', 'price': 30, 'stock': 7, 'enabled': True},
            {'id': 3, 'system_key': 'stock_naming', 'name': '冠名卡', 'price': 333, 'stock': 15, 'enabled': True},
        ])
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
        settings = conn.scalar(sa.select(control.c.settings))
        assert settings['restock_times'] == ['09:00', '14:00']
        assert settings['spring_daily_restock_quantity'] == settings['viagra_daily_restock_quantity'] == 10
        assert settings['stock_naming_restock_time'] == '08:35' and settings['fee'] == 456
        assert conn.execute(sa.select(items.c.price, items.c.stock, items.c.enabled).order_by(items.c.id)).all() == [(10, 3, False), (10, 7, True), (333, 15, True)]
        # Operator edits after upgrade must not be reset by ordinary catalog reads.
        conn.execute(items.update().where(items.c.id == 1).values(price=12))
        with Operations.context(MigrationContext.configure(conn)):
            migration.downgrade()
        assert 'restock_times' not in conn.scalar(sa.select(control.c.settings))
        assert conn.scalar(sa.select(items.c.price).where(items.c.id == 1)) == 12
