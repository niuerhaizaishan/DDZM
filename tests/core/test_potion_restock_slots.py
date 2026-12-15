from datetime import timedelta

import pytest
from sqlalchemy import select

from .test_market_push_intimacy_api import context as sqlite_context, NOW
from .test_blackjack_v3 import postgres_database
from sqlalchemy.orm import sessionmaker
from dzmm_bot.core.schema import Base
from dzmm_bot.core.relationships import RelationshipSettings
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import ItemRecord, RelationshipIntimacyEventRecord


@pytest.fixture(params=['sqlite', 'postgres'])
def context(request):
    if request.param == 'sqlite':
        return request.getfixturevalue('sqlite_context')
    engine = request.getfixturevalue('postgres_database')
    with engine.begin() as conn:
        names = ','.join(engine.dialect.identifier_preparer.quote(t.name) for t in Base.metadata.tables.values())
        conn.exec_driver_sql(f'TRUNCATE {names} RESTART IDENTITY CASCADE')
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory)
    group = repo.bootstrap_primary_group('https://www.dzmm.ai/chat?c=potions-pg', NOW)
    return repo, factory, group, []


def test_naming_card_time_change_does_not_refill_twice_same_day(context):
    repo, factory, _, _ = context
    repo.set_relationship_settings({'stock_naming_restock_time': '08:00'})
    repo.run_relationship_daily_jobs(NOW.replace(hour=8))
    with factory.begin() as session:
        item = session.scalar(select(ItemRecord).where(ItemRecord.system_key == 'stock_naming'))
        item.stock = 2
    repo.set_relationship_settings({'stock_naming_restock_time': '12:00'})
    repo.run_relationship_daily_jobs(NOW.replace(hour=13))
    with factory() as session:
        assert session.scalar(select(ItemRecord.stock).where(ItemRecord.system_key == 'stock_naming')) == 2


def test_twice_daily_restoration_restart_deduplication_and_no_accumulation(context):
    repo, factory, _, _ = context
    repo.set_relationship_settings({'restock_times': ['14:00', '09:00'],
        'spring_daily_restock_quantity': 10, 'viagra_daily_restock_quantity': 10})
    repo.list_active_items()
    def stock():
        with factory() as session:
            return list(session.scalars(select(ItemRecord.stock).where(
                ItemRecord.system_key.in_(['relationship_spring', 'relationship_viagra']))))
    def set_stock(value):
        with factory.begin() as session:
            for item in session.scalars(select(ItemRecord).where(
                ItemRecord.system_key.in_(['relationship_spring', 'relationship_viagra']))):
                item.stock = value
    set_stock(3)
    repo.run_relationship_daily_jobs(NOW.replace(hour=8, minute=59))
    assert stock() == [3, 3]
    repo.run_relationship_daily_jobs(NOW.replace(hour=9, minute=0))
    assert stock() == [10, 10]
    set_stock(4)
    CoreRepository(factory).run_relationship_daily_jobs(NOW.replace(hour=13, minute=59))
    assert stock() == [4, 4]
    CoreRepository(factory).run_relationship_daily_jobs(NOW.replace(hour=14, minute=0))
    assert stock() == [10, 10]
    set_stock(6)
    repo.run_relationship_daily_jobs(NOW.replace(hour=23, minute=59))
    assert stock() == [6, 6]
    repo.run_relationship_daily_jobs((NOW + timedelta(days=1)).replace(hour=14))
    assert stock() == [10, 10]


def test_legacy_morning_receipt_allows_new_afternoon_slot(context):
    repo, factory, _, _ = context
    repo.set_relationship_settings({'restock_times': ['09:00', '14:00'],
        'spring_daily_restock_quantity': 10, 'viagra_daily_restock_quantity': 10})
    repo.list_active_items()
    with factory.begin() as session:
        session.add(RelationshipIntimacyEventRecord(source='shop_restock',
            source_key=NOW.date().isoformat(), pair='relationship_potions', gain=0,
            created_at=NOW.replace(hour=9)))
        for item in session.scalars(select(ItemRecord).where(ItemRecord.system_key == 'relationship_spring')):
            item.stock = 2
    repo.run_relationship_daily_jobs(NOW.replace(hour=13))
    with factory() as session:
        assert session.scalar(select(ItemRecord.stock).where(ItemRecord.system_key == 'relationship_spring')) == 2
    repo.run_relationship_daily_jobs(NOW.replace(hour=14))
    with factory() as session:
        assert session.scalar(select(ItemRecord.stock).where(ItemRecord.system_key == 'relationship_spring')) == 10


@pytest.mark.parametrize('times', [[], ['9:00'], ['24:00'], ['09:00', '09:00'], ['12:60'], [True]])
def test_schedule_validation(times):
    with pytest.raises(ValueError):
        RelationshipSettings(restock_times=times)
