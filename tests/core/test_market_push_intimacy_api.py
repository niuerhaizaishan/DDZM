from dataclasses import asdict
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import httpx
import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from dzmm_bot.admin.app import create_app as admin_app
from dzmm_bot.admin.core_client import CoreClient
from dzmm_bot.admin.repository import AdminRepository
from dzmm_bot.core.app import create_app
from dzmm_bot.core.intimacy_integration import IntimacyAward, award_intimacy
from dzmm_bot.core.relationships import pair_key
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import (
    Base, DarkMarketListingRecord, IntimacyRecord, IntegrationIdempotencyRecord,
    ItemRecord, OutboundRecord, RelationshipControlRecord, RelationshipIntimacyEventRecord,
    RelationshipRecord, UserItemRecord,
)

NOW = datetime(2026, 11, 27, 7, 0, tzinfo=ZoneInfo('Asia/Shanghai'))


@pytest.fixture
def context():
    engine = create_engine('sqlite+pysqlite:///:memory:',
        connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory)
    group = repo.bootstrap_primary_group('https://www.dzmm.ai/chat?c=market', NOW)
    repo.ensure_command_definitions()
    users = [repo.create_user(uid, name, NOW, 200)[0] for uid, name in (('left', '甲'), ('right', '乙'))]
    return repo, factory, group, users


def configure(repo, group, **changes):
    old = asdict(repo.get_dark_market_settings())
    old['rank_limits'] = {item['rank_id']: item['daily_limit'] for item in old['rank_limits']}
    old['expected_version'] = old.pop('version')
    old['push_times'] = list(old['push_times'])
    old.update(announcement_group_id=group.id, now=NOW, **changes)
    return repo.set_dark_market_settings(**old)


def add_listing(repo, group, user):
    with repo._session() as session:
        session.add(DarkMarketListingRecord(public_number=1, seller_user_id=user.id,
            announcement_group_id=group.id, name='定时商品', purpose='测试用途', details='秘密详情',
            gender='private', starting_price=10, duration_hours_snapshot=24, fee_percent_snapshot=5,
            state='active', ends_at=NOW + timedelta(hours=24), created_at=NOW))


def notices(factory):
    with factory() as session:
        return session.scalars(select(OutboundRecord)).all()


def test_scheduled_market_list_is_once_per_slot_and_survives_restart(context):
    repo, factory, group, users = context
    configure(repo, group, push_enabled=True, push_times=['12:00', '08:00', '08:00'])
    assert repo.get_dark_market_settings().push_times == ('08:00', '12:00')
    add_listing(repo, group, users[0])
    repo.run_dark_market_jobs(NOW + timedelta(minutes=59))
    assert notices(factory) == []
    repo.run_dark_market_jobs(NOW + timedelta(hours=1))
    repo.run_dark_market_jobs(NOW + timedelta(hours=1, seconds=10))
    CoreRepository(factory).run_dark_market_jobs(NOW + timedelta(hours=1, minutes=1))
    rows = notices(factory)
    assert len(rows) == 1 and rows[0].delivery_kind == 'group'
    assert rows[0].group_chat_id == group.id and '#1 定时商品' in rows[0].text
    assert '秘密详情' not in rows[0].text and '截止' not in rows[0].text
    repo.run_dark_market_jobs(NOW + timedelta(hours=5))
    assert len(notices(factory)) == 2


def test_market_push_waits_for_activity_and_coalesces_missed_slots(context, monkeypatch):
    repo, factory, group, users = context
    configure(repo, group, push_enabled=True, push_times=['08:00', '09:00', '10:00'])
    add_listing(repo, group, users[0])
    monkeypatch.setattr(repo, 'active_performance_state', lambda _: 'performing')
    repo.run_dark_market_jobs(NOW + timedelta(hours=3))
    assert notices(factory) == []
    monkeypatch.setattr(repo, 'active_performance_state', lambda _: None)
    repo.run_dark_market_jobs(NOW + timedelta(hours=3, minutes=1))
    assert len(notices(factory)) == 1
    repo.run_dark_market_jobs(NOW + timedelta(hours=3, minutes=2))
    assert len(notices(factory)) == 1


def test_market_push_empty_sends_but_disabled_and_deleted_group_do_not_send(context):
    repo, factory, group, users = context
    configure(repo, group, push_enabled=True, push_times=['08:00'])
    repo.run_dark_market_jobs(NOW + timedelta(hours=1))
    rows = notices(factory)
    assert len(rows) == 1 and rows[0].delivery_kind == 'group'
    assert rows[0].group_chat_id == group.id
    assert '当前没有竞价中的商品' in rows[0].text
    add_listing(repo, group, users[0])
    repo.run_dark_market_jobs(NOW + timedelta(hours=1, minutes=1))
    assert len(notices(factory)) == 1
    configure(repo, group, push_enabled=False, push_times=['09:00'])
    assert CoreRepository(factory).get_dark_market_settings().push_enabled is False
    repo.run_dark_market_jobs(NOW + timedelta(hours=2))
    assert len(notices(factory)) == 1
    configure(repo, group, push_enabled=True, push_times=['10:00'])
    repo.update_group_chat(group.id, announcements_enabled=False, now=NOW)
    repo.run_dark_market_jobs(NOW + timedelta(hours=3))
    assert len(notices(factory)) == 1


def test_empty_market_push_once_per_slot_across_restart(context):
    repo, factory, group, _ = context
    configure(repo, group, push_enabled=True, push_times=['08:00', '12:00', '16:00'])
    repo.run_dark_market_jobs(NOW + timedelta(hours=1))
    CoreRepository(factory).run_dark_market_jobs(NOW + timedelta(hours=1, minutes=1))
    assert len(notices(factory)) == 1
    CoreRepository(factory).run_dark_market_jobs(NOW + timedelta(hours=9))
    rows = notices(factory)
    assert len(rows) == 2
    assert all('当前没有竞价中的商品' in row.text for row in rows)


@pytest.mark.parametrize('times', [['25:00'], ['9:000'], ['08:61'], [1], ['08:00'] * 25, '08:00'])
def test_market_push_rejects_invalid_times(context, times):
    repo, _, group, _ = context
    with pytest.raises(ValueError):
        configure(repo, group, push_enabled=True, push_times=times)


def test_market_push_default_times_and_friendly_input_round_trip(context):
    from dzmm_bot.core.dark_market import DEFAULT_PUSH_TIMES, normalized_push_times
    repo, factory, group, _ = context
    assert repo.get_dark_market_settings().push_enabled is True
    assert repo.get_dark_market_settings().push_times == DEFAULT_PUSH_TIMES
    assert normalized_push_times(['0点', '8:00', '12', '16时', '２０：００', '8点']) == list(DEFAULT_PUSH_TIMES)
    configured = configure(repo, group, push_enabled=True, push_times=['0点', '8:00', '12', '16时', '２０：００'])
    assert configured.push_times == DEFAULT_PUSH_TIMES
    assert CoreRepository(factory).get_dark_market_settings().push_times == DEFAULT_PUSH_TIMES


def test_three_products_reset_to_separate_daily_limits_once(context):
    repo, factory, _, _ = context
    repo.set_relationship_settings({'spring_daily_restock_quantity': 3,
        'viagra_daily_restock_quantity': 7, 'stock_naming_daily_restock_quantity': 2,
        'restock_time': '08:00'})
    with repo._session() as session:
        repo._ensure_shop_catalog(session)
        for item in session.scalars(select(ItemRecord).where(ItemRecord.public_number.in_((1, 2, 3)))):
            item.stock = 99
            if item.public_number == 3:
                item.price = 321
    repo.run_relationship_daily_jobs(NOW + timedelta(minutes=59))
    with factory() as session:
        assert session.scalar(select(ItemRecord.stock).where(ItemRecord.public_number == 1)) == 99
    repo.run_relationship_daily_jobs(NOW + timedelta(hours=1))
    with factory.begin() as session:
        items = {item.public_number: item for item in session.scalars(select(ItemRecord).where(ItemRecord.public_number.in_((1, 2, 3))))}
        assert [items[n].stock for n in (1, 2, 3)] == [3, 7, 2]
        assert items[3].price == 321
        items[1].stock -= 1
    CoreRepository(factory).run_relationship_daily_jobs(NOW + timedelta(hours=2))
    with factory() as session:
        assert session.scalar(select(ItemRecord.stock).where(ItemRecord.public_number == 1)) == 2
    repo.set_relationship_settings({'spring_daily_restock_quantity': 0})
    repo.run_relationship_daily_jobs(NOW + timedelta(days=1, hours=1))
    with factory() as session:
        assert session.scalar(select(ItemRecord.stock).where(ItemRecord.public_number == 1)) == 0


def test_legacy_restock_setting_is_preserved_and_new_limits_are_independent(context):
    repo, factory, _, _ = context
    with factory.begin() as session:
        session.add(RelationshipControlRecord(id=1, settings={'daily_restock_quantity': 6}))
    settings = repo.get_relationship_settings()
    assert settings['spring_daily_restock_quantity'] == settings['viagra_daily_restock_quantity'] == 6
    assert settings['stock_naming_daily_restock_quantity'] == 20
    repo.set_relationship_settings({'daily_restock_quantity': 9})
    repo.set_relationship_settings({'spring_daily_restock_quantity': 4})
    settings = repo.get_relationship_settings()
    assert settings['spring_daily_restock_quantity'] == 4 and settings['viagra_daily_restock_quantity'] == 9


@pytest.mark.parametrize('card_time', ['07:30', '10:00'])
def test_stock_card_restock_time_is_independent_and_once_per_day(context, card_time):
    repo, factory, _, _ = context
    repo.set_relationship_settings({'spring_daily_restock_quantity': 3, 'viagra_daily_restock_quantity': 7,
        'stock_naming_daily_restock_quantity': 5, 'restock_time': '08:00', 'stock_naming_restock_time': card_time})
    with repo.transaction(), repo._session() as session:
        repo._ensure_shop_catalog(session)
        for item in session.scalars(select(ItemRecord).where(ItemRecord.system_key.in_(
            ('relationship_spring', 'relationship_viagra', 'stock_naming')))):
            item.stock = 99
            item.price = 37
    times = sorted(['08:00', card_time])
    for time_value in times:
        hour, minute = map(int, time_value.split(':'))
        tick = NOW.replace(hour=hour, minute=minute)
        CoreRepository(factory).run_relationship_daily_jobs(tick)
        with factory.begin() as session:
            items = {item.system_key: item for item in session.scalars(select(ItemRecord)) if item.system_key}
            assert items['relationship_spring'].stock == (3 if time_value >= '08:00' else 99)
            assert items['relationship_viagra'].stock == (7 if time_value >= '08:00' else 99)
            assert items['stock_naming'].stock == (5 if time_value >= card_time else 99)
            assert all(items[key].price == 37 for key in ('relationship_spring','relationship_viagra','stock_naming'))
    with factory.begin() as session:
        card = session.scalar(select(ItemRecord).where(ItemRecord.system_key == 'stock_naming'))
        card.stock -= 1
    CoreRepository(factory).run_relationship_daily_jobs(NOW.replace(hour=12))
    with factory() as session:
        assert session.scalar(select(ItemRecord.stock).where(ItemRecord.system_key == 'stock_naming')) == 4


def test_legacy_same_day_restock_receipt_prevents_extra_refill(context):
    repo, factory, _, _ = context
    repo.list_active_items()
    with factory.begin() as session:
        row = session.get(RelationshipControlRecord, 1)
        saved = {key: value for key, value in row.settings.items() if key != 'stock_naming_restock_time'}
        row.settings = {**saved, 'restock_time': '09:15'}
        session.add(RelationshipIntimacyEventRecord(source='shop_restock',
            source_key=NOW.date().isoformat(), pair='shop', gain=0, created_at=NOW))
        for item in session.scalars(select(ItemRecord)):
            item.stock = 2
    assert repo.get_relationship_settings()['stock_naming_restock_time'] == '09:15'
    repo.run_relationship_daily_jobs(NOW.replace(hour=12))
    with factory() as session:
        assert all(item.stock == 2 for item in session.scalars(select(ItemRecord)))
    repo.set_relationship_settings({'restock_time':'08:00'})
    assert repo.get_relationship_settings()['stock_naming_restock_time'] == '09:15'


def test_number_conflicts_preserve_old_goods_and_all_prices_come_from_shop(context):
    repo, factory, _, users = context
    with factory.begin() as session:
        old = [ItemRecord(public_number=n, name=f'原商品{n}', description='原说明',
                          price=n * 7, stock=9, enabled=True) for n in (1, 2, 3)]
        session.add_all(old)
        reset = ItemRecord(public_number=26, name='亲密度清零卡', description='旧清零卡说明',
            price=100, stock=9, enabled=True, system_key='intimacy_reset', effect_type='intimacy_reset')
        session.add(reset)
        session.flush()
        old_ids = {item.public_number: item.id for item in old}
        session.add(UserItemRecord(user_id=users[0].id, item_id=old[2].id, quantity=2, created_at=NOW))
    repo.list_active_items()
    with factory() as session:
        special = list(session.scalars(select(ItemRecord).where(ItemRecord.system_key.in_(
            ('relationship_spring', 'relationship_viagra', 'stock_naming', 'intimacy_reset')))))
        assert len(special) == 4
        assert all(item.public_number > 3 for item in special)
        assert next(item for item in special if item.system_key == 'intimacy_reset').public_number == 26
    prices = {}
    for index, item in enumerate(special):
        price = 120 + index
        repo.update_shop_item(item.public_number, description=item.description, enabled=True,
            minimum_rank_order=None, unlimited_stock=False, stock=9, price=price)
        prices[item.id] = price
    # Retired relationship price fields cannot override shop prices.
    with pytest.raises(ValidationError):
        repo.set_relationship_settings({'spring_price': 999, 'viagra_price': 999})
    repo.list_active_items()
    repo.run_relationship_daily_jobs(NOW + timedelta(hours=3))
    with factory() as session:
        for number, item_id in old_ids.items():
            item = session.get(ItemRecord, item_id)
            assert (item.public_number, item.price, item.stock) == (number, number * 7, 9)
        for item_id, price in prices.items():
            item = session.get(ItemRecord, item_id)
            assert item.price == price
            assert item.stock == (9 if item.system_key == 'intimacy_reset' else 20 if item.system_key == 'stock_naming' else 10)
    bag = repo.list_user_shop_items(users[0].id)
    assert [(item.public_number, item.quantity) for item in bag] == [(3, 2)]


def test_retired_relationship_prices_are_removed_from_saved_settings(context):
    repo, factory, _, _ = context
    repo.list_active_items()
    with factory.begin() as session:
        row = session.get(RelationshipControlRecord, 1)
        row.settings = {**row.settings, 'spring_price': 999, 'viagra_price': 888}
        prices = {item.id: item.price for item in session.scalars(select(ItemRecord))}
    settings = repo.get_relationship_settings()
    assert not {'spring_price', 'viagra_price'} & settings.keys()
    settings['spring_daily_restock_quantity'] = 7
    assert repo.set_relationship_settings(settings)['spring_daily_restock_quantity'] == 7
    repo.list_active_items()
    with factory() as session:
        assert not {'spring_price', 'viagra_price'} & session.get(RelationshipControlRecord, 1).settings.keys()
        assert {item.id: item.price for item in session.scalars(select(ItemRecord))} == prices


def test_existing_legacy_potion_keeps_its_number_price_and_inventory(context):
    repo, factory, _, users = context
    with factory.begin() as session:
        item = ItemRecord(public_number=61, name='春药', description='旧说明', price=27, stock=4)
        session.add(item); session.flush()
        item_id = item.id
        session.add(UserItemRecord(user_id=users[0].id, item_id=item_id, quantity=3, created_at=NOW))
    repo.list_active_items()
    CoreRepository(factory).list_active_items()
    with factory() as session:
        item = session.get(ItemRecord, item_id)
        assert (item.public_number, item.price, item.stock, item.system_key) == (61, 27, 4, 'relationship_spring')
        assert session.scalar(select(UserItemRecord.quantity).where(UserItemRecord.item_id == item_id)) == 3


def gateway(repo, factory):
    core = TestClient(create_app(repo, 'core-token', clock=lambda: NOW))
    def transport(request):
        response = core.request(request.method, request.url.path, params=request.url.params,
            content=request.content, headers={'X-Core-Token': 'core-token', 'Content-Type': 'application/json'})
        return httpx.Response(response.status_code, json=response.json())
    proxy = CoreClient('http://core', 'core-token', client=httpx.Client(base_url='http://core', transport=httpx.MockTransport(transport)))
    app = TestClient(admin_app('admin-token', proxy, repository=AdminRepository(factory), integration_api_key='integration-key'))
    return app, core


def test_relationship_module_cache_headers_track_current_script(context):
    import hashlib
    repo, factory, _, _ = context
    public, _ = gateway(repo, factory)
    page = public.get('/legacy/relationships')
    script = public.get('/static/relationships.js')
    assert page.headers['cache-control'] == script.headers['cache-control'] == 'no-store'
    assert page.headers['x-relationships-version'] == hashlib.sha256(script.content).hexdigest()[:16]
    assert '/static/relationships.js?v=' in page.text
    stocks = public.get('/legacy/stocks')
    stocks_script = public.get('/static/stocks.js')
    assert stocks.headers['x-stocks-version'] == hashlib.sha256(stocks_script.content).hexdigest()[:16]
    assert stocks_script.headers['cache-control'] == 'no-store'
    assert 'naming-restock-form' in stocks.text
    assert 'id="nav-stocks"' in public.get('/legacy').text


def test_product_caps_can_be_saved_through_admin_and_reloaded(context):
    repo, factory, _, _ = context
    public, _ = gateway(repo, factory)
    headers = {'X-Admin-Token': 'admin-token'}
    info = public.get('/api/relationships/dashboard', headers=headers).json()
    changes = {'spring_daily_restock_quantity': 2, 'viagra_daily_restock_quantity': 5,
               'stock_naming_daily_restock_quantity': 0, 'restock_time': '09:15'}
    result = public.patch('/api/relationships/settings', json=changes, headers={**headers,
        'Idempotency-Key': 'separate-product-caps', 'If-Match': str(info['version'])})
    assert result.status_code == 200, result.text
    reloaded = public.get('/api/relationships/dashboard', headers=headers).json()['settings']
    assert all(reloaded[name] == value for name, value in changes.items())


def test_stock_card_restock_admin_route_is_scoped_and_persists(context):
    repo, factory, _, _ = context
    public, _ = gateway(repo, factory)
    path = '/api/stocks/naming/restock'
    assert public.get(path).status_code == 401
    assert public.patch(path, json={'daily_quantity':3}).status_code == 401
    headers = {'X-Admin-Token':'admin-token'}
    before = repo.get_relationship_settings()
    settings = public.get(path, headers=headers).json()
    save_headers = {**headers, 'Idempotency-Key':'stock-card-only', 'If-Match':str(settings['version'])}
    changes = {'daily_quantity':13,'restock_time':'10:30'}
    first = public.patch(path, json=changes, headers=save_headers)
    assert first.status_code == 200, first.text
    assert public.patch(path, json=changes, headers=save_headers).json() == first.json()
    reloaded = public.get(path, headers=headers).json()
    assert all(reloaded[key] == value for key, value in changes.items())
    after = repo.get_relationship_settings()
    assert all(after[key] == value for key,value in before.items()
        if key not in ('stock_naming_daily_restock_quantity','stock_naming_restock_time'))
    assert public.patch(path, json={'daily_quantity':14}, headers={**save_headers,'Idempotency-Key':'stale-card'}).status_code == 409
    for index, invalid in enumerate([{'daily_quantity':True}, {'daily_quantity':-1}, {'restock_time':'25:00'}, {'price':1}]):
        result = public.patch(path, json=invalid, headers={**headers,'If-Match':str(reloaded['version']),
            'Idempotency-Key':f'invalid-card-{index}'})
        assert result.status_code == 422, result.text


def award(**changes):
    return IntimacyAward(**{'platform_id_a': 'left', 'platform_id_b': 'right',
        'amount': 10, 'reason': 'game-1 round-1', 'idempotency_key': 'game-1-round-1', **changes})


def test_public_intimacy_api_auth_query_caps_conflicts_and_persistent_replay(context):
    repo, factory, _, _ = context
    public, core = gateway(repo, factory)
    query = {'platform_id_a': 'left', 'platform_id_b': 'right'}
    path = '/api/integration/intimacy'
    key = {'X-Api-Key': 'integration-key'}
    assert public.get(path, params=query).status_code == 401
    assert public.post(path + '/add', json=award().model_dump()).status_code == 401
    assert core.get('/internal/integration/intimacy', params=query).status_code == 401
    assert public.get(path, params=query, headers=key).json()['intimacy'] == 0
    with factory() as session:
        assert session.scalars(select(IntimacyRecord)).all() == []
    response = public.post(path + '/add', headers=key, json=award().model_dump())
    assert response.status_code == 200 and response.json()['applied_amount'] == 10
    assert public.post(path + '/add', headers=key, json=award().model_dump()).json() == response.json()
    assert public.post(path + '/add', headers=key, json=award(amount=11).model_dump()).status_code == 409
    capped = public.post(path + '/add', headers=key, json=award(amount=100, idempotency_key='game-2-round-2').model_dump())
    assert capped.json()['applied_amount'] == 90 and capped.json()['intimacy_after'] == 100
    repo.integration_coin_adjust(platform_id='left', amount=1, action='grant', reason='TTL cleanup',
        idempotency_key='coin-cleanup', now=NOW + timedelta(days=2))
    status, replay = award_intimacy(CoreRepository(factory), award(), NOW + timedelta(days=2))
    assert status == 200 and replay == response.json()
    with factory() as session:
        assert session.scalars(select(RelationshipRecord)).all() == []
        assert len(session.scalars(select(RelationshipIntimacyEventRecord).where(RelationshipIntimacyEventRecord.source == 'integration')).all()) == 2
    assert public.get(path, params=query, headers=key).json()['intimacy'] == 100


def test_intimacy_pause_validation_and_transactional_retry(context, monkeypatch):
    repo, factory, _, users = context
    public, _ = gateway(repo, factory)
    key = {'X-Api-Key': 'integration-key'}
    path = '/api/integration/intimacy/add'
    for amount in (0, 101, True, 1.5):
        payload = award().model_dump(); payload['amount'] = amount
        assert public.post(path, headers=key, json=payload).status_code == 422
    assert public.post(path, headers=key, json=award(platform_id_b='left').model_dump()).status_code == 422
    assert public.post(path, headers=key, json=award(platform_id_b='absent').model_dump()).status_code == 404
    repo.set_relationship_settings({'growth_enabled': False})
    paused = award(idempotency_key='paused-request')
    assert award_intimacy(repo, paused, NOW)[1]['applied_amount'] == 0
    repo.set_relationship_settings({'growth_enabled': True})
    assert award_intimacy(repo, paused, NOW)[1]['applied_amount'] == 0
    original = repo._relationship_audit
    def fail(*args, **kwargs): raise RuntimeError('audit failure')
    monkeypatch.setattr(repo, '_relationship_audit', fail)
    with pytest.raises(RuntimeError, match='audit failure'):
        award_intimacy(repo, award(idempotency_key='retry-after-failure'), NOW)
    monkeypatch.setattr(repo, '_relationship_audit', original)
    assert award_intimacy(repo, award(idempotency_key='retry-after-failure'), NOW)[1]['applied_amount'] == 10
    with factory() as session:
        assert session.get(IntimacyRecord, pair_key(users[0].id, users[1].id)).value == 10


@pytest.mark.parametrize('same_request', [True, False])
def test_concurrent_intimacy_requests_preserve_awards_and_deduplicate(tmp_path, same_request):
    engine = create_engine(f'sqlite+pysqlite:///{tmp_path / "concurrent.db"}', connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory)
    for uid in ('left', 'right'):
        repo.create_user(uid, uid, NOW, 0)
    with repo._session() as session:
        repo._lock_gameplay_gate(session)
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda index: award_intimacy(CoreRepository(factory),
            award(idempotency_key='parallel-same' if same_request else f'parallel-{index}'), NOW), range(2)))
    assert all(status == 200 for status, _ in results)
    if same_request:
        assert results[0] == results[1]
    with factory() as session:
        assert session.scalar(select(IntimacyRecord.value)) == (10 if same_request else 20)
        assert len(session.scalars(select(IntegrationIdempotencyRecord)).all()) == (1 if same_request else 2)
