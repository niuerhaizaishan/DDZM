from datetime import timedelta

from sqlalchemy import select

from tests.core.test_estrus_chop import _service, _join, _receive, _balance, NOW
from dzmm_bot.core.relationships import pair_key
from dzmm_bot.core.schema import UserRecord, IntimacyRecord, RelationshipRecord, RelationshipApplicationRecord, OutboundRecord


def test_completed_game_respects_growth_switch_and_preserves_participation():
    from dzmm_bot.core.game_statistics import sync_game_participations
    from dzmm_bot.core.schema import (
        GameParticipationRecord, KingGameRecord, KingGameRoundRecord,
        RelationshipIntimacyEventRecord,
    )

    service, repo, factory = setup_people()
    with factory.begin() as session:
        users = list(session.scalars(select(UserRecord).order_by(UserRecord.platform_id)))
        pair = repo._relationship_intimacy(session, users[0].id, users[1].id)
        pair.value = 12
        pair.last_growth_at = NOW - timedelta(days=1)
        pair_key = pair.pair

    def complete_game(prefix):
        _receive(service, prefix + '-create', '0', '/国王游戏', NOW)
        _receive(service, prefix + '-join1', '1', '/加入', NOW)
        _receive(service, prefix + '-join2', '2', '/加入', NOW)
        _receive(service, prefix + '-begin', '0', '/开始', NOW)
        with factory() as session:
            game = session.scalar(select(KingGameRecord).where(KingGameRecord.active_key.is_not(None)))
            turn = session.scalar(
                select(KingGameRoundRecord).where(KingGameRoundRecord.game_id == game.id))
            king = session.get(UserRecord, game.current_king_user_id)
            choices = [number for uid, number in turn.number_map.items() if uid != str(king.id)]
            platform_id = king.platform_id
            game_id = game.id
        _receive(service, prefix + '-reveal', platform_id, '/公开 ' + ' '.join(map(str, choices)), NOW)
        _receive(service, prefix + '-end', '0', '/结束游戏', NOW)
        _receive(service, prefix + '-end', '0', '/结束游戏', NOW)
        return game_id

    repo.set_relationship_settings({'growth_enabled': False, 'game_intimacy_gain': 4})
    disabled_game = complete_game('disabled-growth')
    with factory() as session:
        pair = session.get(IntimacyRecord, pair_key)
        assert pair.value == 12 and pair.last_growth_at == NOW - timedelta(days=1)
        assert len(session.scalars(select(GameParticipationRecord).where(
            GameParticipationRecord.game_id == disabled_game)).all()) == 3
        assert not session.scalars(select(RelationshipIntimacyEventRecord).where(
            RelationshipIntimacyEventRecord.source == 'game', RelationshipIntimacyEventRecord.gain > 0)).all()
        assert len(session.scalars(select(IntimacyRecord)).all()) == 2

    repo.set_relationship_settings({'growth_enabled': True})
    with factory.begin() as session:
        group_id = session.get(KingGameRecord, disabled_game).group_chat_id
        sync_game_participations(session, NOW, NOW + timedelta(minutes=1), [group_id])
        assert session.get(IntimacyRecord, pair_key).value == 12
        assert not session.scalars(select(RelationshipIntimacyEventRecord).where(
            RelationshipIntimacyEventRecord.source == 'game', RelationshipIntimacyEventRecord.gain > 0)).all()

    enabled_game = complete_game('enabled-growth')
    with factory() as session:
        assert session.get(IntimacyRecord, pair_key).value == 16
        assert len(session.scalars(select(GameParticipationRecord).where(
            GameParticipationRecord.game_id == enabled_game)).all()) == 3
        assert len(session.scalars(select(RelationshipIntimacyEventRecord).where(
            RelationshipIntimacyEventRecord.source == 'game')).all()) == 6


def setup_people():
    service, repo, factory = _service()
    # Existing stair-step tests use their original configured bound decay.
    repo.set_relationship_settings({'bound_daily_decay': 10})
    for i, name in enumerate(('甲', '乙', '丙')):
        _join(service, f'join-{i}', str(i), name, NOW)
    with repo.transaction(), repo._session() as session:
        users = list(session.scalars(select(UserRecord).order_by(UserRecord.platform_id)))
        for u in users:
            repo._apply_balance_change(u, 2000, 'test', NOW)
        repo._relationship_intimacy(session, users[0].id, users[1].id).value = 100
        repo._relationship_intimacy(session, users[0].id, users[2].id).value = 100
    return service, repo, factory


def command(repo, who, text, now=NOW):
    return repo.relationship_command(str(who), text, now)


def test_quoted_relationship_target_must_be_an_employee():
    _, repo, _ = setup_people()
    for text in ("/亲密度", "/绑定关系 伙伴 伙伴"):
        assert repo.relationship_command("0", text, NOW, reference="not-employed") == "引用的用户尚未入职。"


def test_my_intimacy_shows_highest_five_and_total_people():
    service, repo, factory = setup_people()
    for i, name in enumerate(('丁', '戊', '己', '庚'), 3):
        _join(service, f'join-{i}', str(i), name, NOW)
    with repo.transaction(), repo._session() as session:
        users = list(session.scalars(select(UserRecord).order_by(UserRecord.platform_id)))
        for other, value in zip(users[1:], (30, 100, 60, 80, 10, 90)):
            repo._relationship_intimacy(session, users[0].id, other.id).value = value
    result = command(repo, 0, '/我的亲密度')
    assert result.splitlines() == [
        '【我的亲密度】', 'No.1 丙：100/100', 'No.2 庚：90/100',
        'No.3 戊：80/100', 'No.4 丁：60/100', 'No.5 乙：30/100',
        '共6人，只展示前5名',
    ]
    # Old page arguments must not expose lower-ranked entries.
    assert command(repo, 0, '/我的亲密度 2') == result


def test_my_intimacy_empty_and_short_lists():
    service, repo, factory = setup_people()
    short = command(repo, 0, '/我的亲密度')
    assert short.count('No.') == 2
    assert short.endswith('共2人，只展示前5名')
    _join(service, 'join-alone', 'alone', '独行', NOW)
    assert command(repo, 'alone', '/我的亲密度') == '【我的亲密度】\n暂无记录。\n共0人，只展示前5名'


def test_binding_escrow_multi_relationships_titles_and_replay():
    service, repo, factory = setup_people()
    _receive(service, 'bind-1', '0', '/绑定关系 乙 主人 小母狗', NOW)
    assert _balance(factory, '0') == 1500
    _receive(service, 'bind-1', '0', '/绑定关系 乙 主人 小母狗', NOW)
    assert _balance(factory, '0') == 1500
    assert '无权' in command(repo, 2, '/同意绑定 1')
    assert '成功' in command(repo, 1, '/同意绑定 1')
    assert '已处理' in command(repo, 1, '/同意绑定 1')
    assert '你是乙的主人' in command(repo, 0, '/我的关系')
    assert '你是甲的小母狗' in command(repo, 1, '/我的关系')
    assert '已经绑定' in command(repo, 0, '/绑定关系 乙 爱人 爱人')
    assert '申请 #2' in command(repo, 0, '/绑定关系 丙 爱人 爱人')
    assert '成功' in command(repo, 2, '/同意绑定 2')
    assert _balance(factory, '0') == 1000
    listing = command(repo, 0, '/我的关系')
    assert '2. 你是丙的爱人' in listing
    assert 'R2' not in listing
    assert '1. 你是甲的爱人' in command(repo, 2, '/我的关系')
    assert '（R2）' in command(repo, 2, '/关系详情 1')


def test_refund_expiry_and_no_duplicate_refund():
    _, repo, factory = setup_people()
    command(repo, 0, '/绑定关系 乙 主人 小母狗')
    assert '关闭' in command(repo, 1, '/拒绝绑定 1')
    assert _balance(factory, '0') == 2000
    command(repo, 1, '/拒绝绑定 1')
    assert _balance(factory, '0') == 2000
    command(repo, 0, '/绑定关系 乙 主人 小母狗')
    repo.expire_relationship_applications(NOW + timedelta(hours=25))
    assert _balance(factory, '0') == 2000
    assert 'expired' in command(repo, 1, '/同意绑定 2', NOW + timedelta(hours=25))


def test_reverse_title_change_and_confirmed_end():
    _, repo, factory = setup_people()
    command(repo, 0, '/绑定关系 乙 主人 小母狗')
    command(repo, 1, '/同意绑定 1')
    assert '100 币，已冻结' in command(repo, 1, '/修改关系 R1 饲养员 小猫')
    assert _balance(factory, '1') == 1900
    assert '主人' in command(repo, 0, '/我的关系')
    assert '关系变更成功' in command(repo, 0, '/同意绑定 2')
    assert '已处理' in command(repo, 0, '/同意绑定 2')
    assert _balance(factory, '1') == 1900
    assert '你是乙的小猫' in command(repo, 0, '/我的关系')
    assert '你是甲的饲养员' in command(repo, 1, '/我的关系')
    assert '请先' in command(repo, 1, '/确认解除关系 R1')
    assert '确认解除需支付 100 摸鱼币' in command(repo, 1, '/解除关系 R1')
    assert _balance(factory, '1') == 1900
    assert '已扣除 100 摸鱼币' in command(repo, 1, '/确认解除关系 R1')
    assert '不存在' in command(repo, 1, '/确认解除关系 R1')
    assert _balance(factory, '1') == 1800
    assert '冷却' in command(repo, 0, '/绑定关系 乙 爱人 爱人')
    assert _balance(factory, '0') == 1500


def test_relationship_fees_reject_insufficient_balance_and_refund_declined_change():
    _, repo, factory = setup_people()
    command(repo, 0, '/绑定关系 乙 爱人 爱人')
    command(repo, 1, '/同意绑定 1')
    with factory() as session:
        user_id = session.scalar(select(UserRecord.id).where(UserRecord.platform_id == '1'))
    repo.record_balance_change(user_id, -1950, 'test', NOW)
    assert '不足' in command(repo, 1, '/修改关系 1 饲养员 小猫')
    command(repo, 1, '/解除关系 1')
    assert '不足' in command(repo, 1, '/确认解除关系 1')
    assert '爱人' in command(repo, 1, '/我的关系')
    assert _balance(factory, '1') == 50
    command(repo, 0, '/修改关系 1 小猫 饲养员')
    assert _balance(factory, '0') == 1400
    assert '已退回' in command(repo, 1, '/拒绝绑定 2')
    assert '已处理' in command(repo, 1, '/拒绝绑定 2')
    assert _balance(factory, '0') == 1500


def test_reset_card_command_ends_binding_refunds_change_and_consumes_once():
    from dzmm_bot.core.schema import PRIMARY_GROUP_CHAT_ID, RelationshipIntimacyEventRecord, ShopItemUseRecord
    from dzmm_bot.core.shop_cards import INTIMACY_RESET_KEY
    from dzmm_bot.runtime.contracts import MessageReference

    service, repo, factory = setup_people()
    command(repo, 0, '/绑定关系 乙 爱人 爱人')
    command(repo, 1, '/同意绑定 1')
    command(repo, 1, '/修改关系 1 饲养员 小猫')
    card = next(item for item in repo.list_shop_items() if item.system_key == INTIMACY_RESET_KEY)
    assert card.price == 100
    for serial in (1, 2):
        _receive(service, f'buy-reset-{serial}', '0', f'/购买 {card.public_number}', NOW)
    assert _balance(factory, '0') == 1300
    use = f'/使用 {card.public_number}'
    guide = _receive(service, 'reset-no-target', '0', use, NOW)
    with factory() as session:
        text = session.scalar(select(OutboundRecord.text).where(OutboundRecord.inbound_message_id == guide.message_id))
        assert '【亲密度清零卡】' in text
        assert f'{use} #123' in text and '已有关系立即解除' in text
        assert '查看指引不会消耗卡片' in text
        assert session.scalar(select(ShopItemUseRecord.id)) is None
    _receive(service, 'reset-self', '0', use, NOW, reference=MessageReference('join-0', '0', 'text'))
    reference = MessageReference('join-1', '1', 'text')
    received = _receive(service, 'reset-bound', '0', use, NOW, reference=reference)
    _receive(service, 'reset-bound', '0', use, NOW, reference=reference)
    replay = repo.use_ordinary_shop_item('reset-bound', '0', card.public_number, PRIMARY_GROUP_CHAT_ID,
                                         NOW, target_platform_id='1')
    assert '亲密度已清零。双方关系已解除。' in replay.public_message
    _receive(service, 'reset-again', '0', use, NOW, reference=reference)
    assert '乙的亲密度：0/100' in command(repo, 0, '/亲密度 乙')
    assert '丙的亲密度：100/100' in command(repo, 0, '/亲密度 丙')
    assert '暂无关系' in command(repo, 0, '/我的关系')
    assert 'relationship_ended' in command(repo, 0, '/同意绑定 2')
    assert _balance(factory, '0') == 1300
    assert _balance(factory, '1') == 2000
    with factory() as session:
        user_id = session.scalar(select(UserRecord.id).where(UserRecord.platform_id == '0'))
        assert ('亲密度清零卡', 1) in repo.list_user_items(user_id)
        assert session.scalars(select(ShopItemUseRecord)).one().result['public_message'] == replay.public_message
        assert session.scalars(select(RelationshipIntimacyEventRecord).where(
            RelationshipIntimacyEventRecord.source == 'intimacy_reset')).one().gain == -100
        replies = list(session.scalars(select(OutboundRecord.text).where(OutboundRecord.inbound_message_id == received.message_id)))
        assert replies == [replay.public_message]
        notices = list(session.scalars(select(OutboundRecord.text).where(OutboundRecord.text.like('【关系解除】%'))))
        assert len(notices) == 1 and '清零卡' in notices[0]


def test_reset_card_selects_target_by_nickname_or_employee_number():
    from dzmm_bot.core.shop_cards import INTIMACY_RESET_KEY

    service, repo, factory = setup_people()
    card = next(item for item in repo.list_shop_items() if item.system_key == INTIMACY_RESET_KEY)
    with factory() as session:
        buyer, _, target = list(session.scalars(select(UserRecord).order_by(UserRecord.platform_id)))
    for index in range(2):
        _receive(service, f'reset-card-buy-{index}', '0', f'/购买 {card.public_number}', NOW)

    use = f'/使用 {card.public_number}'
    unknown = _receive(service, 'reset-unknown-target', '0', f'{use} 不存在的昵称', NOW)
    with factory() as session:
        text = session.scalar(select(OutboundRecord.text).where(OutboundRecord.inbound_message_id == unknown.message_id))
        assert '找不到唯一员工' in text and '清零卡已保留' in text
    assert ('亲密度清零卡', 2) in repo.list_user_items(buyer.id)

    _receive(service, 'reset-named-target', '0', f'{use} 乙', NOW)
    assert '乙的亲密度：0/100' in command(repo, 0, '/亲密度 乙')
    assert '丙的亲密度：100/100' in command(repo, 0, '/亲密度 丙')
    _receive(service, 'reset-numbered-target', '0', f'{use} #{target.employee_number}', NOW)
    assert '丙的亲密度：0/100' in command(repo, 0, '/亲密度 丙')
    assert not repo.list_user_items(buyer.id)


def test_daily_decay_continues_after_automatic_end_and_stops_at_zero():
    from dzmm_bot.core.schema import RelationshipIntimacyEventRecord

    _, repo, factory = setup_people()
    command(repo, 0, '/绑定关系 乙 爱人 爱人')
    assert '成功' in command(repo, 1, '/同意绑定 1')

    for day, expected in enumerate((90, 75, 55, 30, 0), start=1):
        now = NOW + timedelta(days=day)
        repo.run_relationship_daily_jobs(now)
        repo.run_relationship_daily_jobs(now + timedelta(minutes=1))
        assert f'{expected}/100' in command(repo, 0, '/亲密度 乙', now)
        assert f'{expected}/100' in command(repo, 0, '/亲密度 丙', now)
    repo.run_relationship_daily_jobs(NOW + timedelta(days=6))

    with factory() as session:
        relationship = session.get(RelationshipRecord, 1)
        assert relationship.ended_at == NOW + timedelta(days=3)
        assert list(session.scalars(select(RelationshipIntimacyEventRecord.gain).where(
            RelationshipIntimacyEventRecord.source == 'daily_decay',
            RelationshipIntimacyEventRecord.pair == pair_key(relationship.user_a, relationship.user_b),
        ).order_by(RelationshipIntimacyEventRecord.created_at))) == [-10, -15, -20, -25, -30]


def test_daily_decay_counts_a_rebound_pair_once_and_only_ends_current_binding():
    _, repo, factory = setup_people()
    repo.set_relationship_settings({'rebind_cooldown_hours': 0, 'auto_end_threshold': 95})
    command(repo, 0, '/绑定关系 乙 爱人 爱人')
    command(repo, 1, '/同意绑定 1')
    command(repo, 0, '/解除关系 1')
    assert '剩余亲密度仍按日衰减' in command(repo, 0, '/确认解除关系 1')
    assert '申请 #2' in command(repo, 1, '/绑定关系 甲 爱人 爱人')
    assert '成功' in command(repo, 0, '/同意绑定 2')

    now = NOW + timedelta(days=1)
    repo.run_relationship_daily_jobs(now)
    assert '90/100' in command(repo, 0, '/亲密度 乙', now)
    repo.run_relationship_daily_jobs(now + timedelta(days=1))
    assert '75/100' in command(repo, 0, '/亲密度 乙', now)
    with factory() as session:
        original = session.get(RelationshipRecord, 1)
        current = session.get(RelationshipRecord, 2)
        assert original.reason == '用户主动解除' and original.ended_at == NOW
        assert current.reason == '亲密度衰减低于自动解除阈值' and current.ended_at == now


def test_limit_rechecked_and_snapshot_fee_threshold():
    _, repo, factory = setup_people()
    command(repo, 0, '/绑定关系 乙 爱人 爱人')
    command(repo, 0, '/绑定关系 丙 爱人 爱人')
    repo.set_relationship_settings({'relationship_limit': 1, 'fee': 900})
    assert '成功' in command(repo, 1, '/同意绑定 1')
    assert '费用已退回' in command(repo, 2, '/同意绑定 2')
    assert _balance(factory, '0') == 1500


def test_growth_config_clamps_and_shared_pair():
    _, repo, factory = setup_people()
    repo.set_relationship_settings({'growth_percent': 100, 'growth_amount': 7})
    with repo.transaction(), repo._session() as session:
        users = list(session.scalars(select(UserRecord).order_by(UserRecord.platform_id)))
        row = repo._relationship_intimacy(session, users[0].id, users[1].id)
        row.value = 98
        assert repo._relationship_growth(session, users[1].id, users[0].id) == (2, 100)
        assert repo._relationship_growth(session, users[0].id, users[1].id) == (0, 100)
    repo.set_relationship_settings({'growth_percent': 0})
    with repo.transaction(), repo._session() as session:
        assert repo._relationship_growth(session, users[0].id, users[1].id)[0] == 0


def test_admin_close_refund_and_adjustment():
    _, repo, factory = setup_people()
    command(repo, 0, '/绑定关系 乙 爱人 爱人')
    repo.relationship_admin_action({'action': 'close', 'id': 1, 'reason': '测试关闭'}, 'operator')
    assert _balance(factory, '0') == 2000
    with factory() as session:
        users = list(session.scalars(select(UserRecord).order_by(UserRecord.platform_id)))
    repo.relationship_admin_action({'action': 'intimacy', 'user_a': str(users[0].id), 'user_b': str(users[1].id), 'value': 25, 'reason': '纠正'}, 'operator')
    assert '25/100' in command(repo, 0, '/亲密度 乙')




def test_pending_title_change_invalidated_by_end_and_admin_reason_required():
    import pytest
    _, repo, factory = setup_people()
    command(repo, 0, '/绑定关系 乙 爱人 爱人')
    command(repo, 1, '/同意绑定 1')
    command(repo, 0, '/修改关系 R1 主人 小猫')
    repo.relationship_admin_action({'action': 'end', 'id': 1, 'reason': '纠正'}, 'operator')
    assert 'relationship_ended' in command(repo, 1, '/同意绑定 2')
    with pytest.raises(ValueError):
        repo.relationship_admin_action({'action': 'end', 'id': 1, 'reason': ''}, 'operator')


def test_relationship_migration_upgrade_and_downgrade():
    import importlib.util
    from pathlib import Path
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import create_engine, MetaData, Table, Column, Integer, Uuid, inspect
    path = Path('migrations/versions/20261114_108_relationships.py')
    spec = importlib.util.spec_from_file_location('relationship_migration', path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine('sqlite:///:memory:')
    metadata = MetaData()
    Table('users', metadata, Column('id', Uuid, primary_key=True))
    Table('estrus_chops', metadata, Column('id', Integer, primary_key=True))
    metadata.create_all(engine)
    with engine.begin() as connection:
        migration.op = Operations(MigrationContext.configure(connection))
        migration.upgrade()
        assert 'relationship_applications' in inspect(connection).get_table_names()
        assert 'potion_used' in [c['name'] for c in inspect(connection).get_columns('estrus_chops')]
        migration.downgrade()
        assert 'relationships' not in inspect(connection).get_table_names()


def test_relationship_private_commands_and_notifications():
    from dzmm_bot.core.schema import DirectChatRecord
    service, repo, factory = setup_people()
    with factory.begin() as session:
        session.add(DirectChatRecord(platform_user_id='1', chatroom_id='direct-1', discovered_at=NOW))
    _receive(service, 'private-bind', '0', '/绑定关系 乙 爱人 爱人', NOW,
        source_type='direct', chatroom_id='direct-0')
    assert _balance(factory, '0') == 1500
    with factory() as session:
        assert any(r.destination_chatroom_id == 'direct-1' and '申请 #1' in r.text
            for r in session.scalars(select(OutboundRecord)))


def test_personal_number_migration_backfills_both_roles_and_ended_rows():
    import importlib.util
    from pathlib import Path
    from uuid import uuid4
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import create_engine, MetaData, Table, Column, Integer, Uuid, inspect, text

    def load(filename):
        spec = importlib.util.spec_from_file_location(filename, Path('migrations/versions') / filename)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    base = load('20261114_108_relationships.py')
    numbers = load('20261115_109_relationship_personal_numbers.py')
    engine = create_engine('sqlite:///:memory:')
    metadata = MetaData()
    Table('users', metadata, Column('id', Uuid, primary_key=True))
    Table('estrus_chops', metadata, Column('id', Integer, primary_key=True))
    metadata.create_all(engine)
    a, b, c = (uuid4().hex for _ in range(3))
    with engine.begin() as connection:
        operations = Operations(MigrationContext.configure(connection))
        base.op = numbers.op = operations
        base.upgrade()
        for i, (sender, target) in enumerate(((a, b), (c, a), (b, c)), start=1):
            connection.execute(text(
                "INSERT INTO relationships (id,user_a,user_b,title_a,title_b,created_at,ended_at) "
                "VALUES (:id,:a,:b,'爱人','爱人',:now,:ended)"
            ), {'id': i, 'a': sender, 'b': target, 'now': NOW,
                'ended': NOW if i == 1 else None})
        numbers.upgrade()
        assert connection.execute(text(
            'SELECT personal_number_a,personal_number_b FROM relationships ORDER BY id'
        )).all() == [(1, 1), (1, 2), (2, 2)]
        columns = {col['name']: col for col in inspect(connection).get_columns('relationships')}
        assert not columns['personal_number_a']['nullable']
        assert not columns['personal_number_b']['nullable']
        numbers.downgrade()
        assert 'personal_number_a' not in {col['name'] for col in inspect(connection).get_columns('relationships')}
        assert connection.scalar(text('SELECT count(*) FROM relationships')) == 3
        base.downgrade()


def test_private_acceptance_announces_binding_in_group():
    service, repo, factory = setup_people()
    from dzmm_bot.core.schema import DirectChatRecord, PRIMARY_GROUP_CHAT_ID
    with factory.begin() as session:
        session.add(DirectChatRecord(platform_user_id='1', chatroom_id='direct-1', discovered_at=NOW))
    command(repo, 0, '/绑定关系 乙 主人 小母狗')
    result = repo.relationship_command('1', '/同意绑定 1', NOW, group_chat_id=PRIMARY_GROUP_CHAT_ID)
    assert '关系确认成功' in result
    with factory() as session:
        rows = list(session.scalars(select(OutboundRecord)))
        assert any(
            r.group_chat_id == PRIMARY_GROUP_CHAT_ID
            and r.destination_chatroom_id == 'group-main'
            and '关系绑定成功' in r.text
            for r in rows
        )



def test_chop_reply_shows_named_intimacy_when_unchanged_growing_and_full():
    for percent, value, expected in (
        (0, 35, '糯糯与紫苑的亲密度未增加（当前 35/100）。'),
        (100, 35, '糯糯与紫苑的亲密度 +1（当前 36/100）。'),
        (100, 99, '糯糯与紫苑的亲密度 +1（当前 100/100）。'),
        (100, 100, '糯糯与紫苑的亲密度未增加（当前 100/100）。'),
    ):
        service, repo, factory = _service()
        _join(service, 'copy-a', 'a', '糯糯', NOW)
        _join(service, 'copy-b', 'b', '紫苑', NOW)
        repo.set_relationship_settings({'growth_percent': percent, 'growth_amount': 1, 'fee': 700})
        with repo.transaction(), repo._session() as session:
            users = list(session.scalars(select(UserRecord).order_by(UserRecord.platform_id)))
            repo._relationship_intimacy(session, users[0].id, users[1].id).value = value
        _receive(service, 'copy-chop', 'a', '/凿 紫苑', NOW)
        with factory() as session:
            replies = [r.text for r in session.scalars(select(OutboundRecord)) if expected in r.text]
        assert len(replies) == 1
        reply = replies[0]
        if value == 99:
            assert '亲密度已满！可花费 700 摸鱼币' in reply
            assert reply.endswith('/绑定关系 紫苑 我的称谓 对方称谓')
        else:
            assert reply.endswith(expected)


def test_manual_potion_activation_daily_attempts_and_replay():
    from dataclasses import asdict
    from dzmm_bot.core.schema import UserItemRecord, PRIMARY_GROUP_CHAT_ID
    service, repo, factory = setup_people()
    settings = asdict(repo.get_estrus_settings())
    settings['chopper_rank_quotas'] = {str(r.id): 1 for r in repo.list_ranks()}
    settings['chop_cooldown_seconds'] = 60
    repo.set_estrus_settings(**settings)
    potion = repo.add_item('伟哥', '每日/凿的次数+1。', 10, 20)
    with factory.begin() as session:
        user = session.scalar(select(UserRecord).where(UserRecord.platform_id == '0'))
        inventory = UserItemRecord(user_id=user.id, item_id=potion.id, quantity=5)
        session.add(inventory)
        session.flush()
        inventory_id = inventory.id
    def chop(at=NOW):
        return repo.execute_estrus_chop('0', target_platform_id='1', now=at, group_chat_id=PRIMARY_GROUP_CHAT_ID)
    assert chop().status == 'ok'
    assert chop(at=NOW+timedelta(minutes=2)).status == 'chopper_limit'
    with factory() as session:
        assert session.get(UserItemRecord, inventory_id).quantity == 5
    for i, text in enumerate(('/凿 不存在的人', '/凿 乙', '/凿')):
        use_id = f'activate-{i}'
        _receive(service, use_id, '0', f'/使用 {potion.public_number}', NOW)
        _receive(service, use_id, '0', f'/使用 {potion.public_number}', NOW)
        _receive(service, f'paid-attempt-{i}', '0', text, NOW)
        _receive(service, f'paid-attempt-{i}', '0', text, NOW)
        with factory() as session:
            assert session.get(UserItemRecord, inventory_id).quantity == 4-i
            user = session.scalar(select(UserRecord).where(UserRecord.platform_id == '0'))
            assert repo._chop_bonus_remaining(session, user, NOW) == 0
    _receive(service, 'activate-unused', '0', f'/使用 {potion.public_number}', NOW)
    with factory() as session:
        user = session.scalar(select(UserRecord).where(UserRecord.platform_id == '0'))
        assert repo._chop_bonus_remaining(session, user, NOW) == 1
        assert repo._chop_bonus_remaining(session, user, NOW+timedelta(days=1)) == 0


def test_manual_potion_free_first_combo_and_growth():
    from dataclasses import asdict
    from dzmm_bot.core.schema import UserItemRecord, PRIMARY_GROUP_CHAT_ID
    service, repo, factory = setup_people()
    settings = asdict(repo.get_estrus_settings())
    settings.update(chopper_rank_quotas={str(r.id): 1 for r in repo.list_ranks()}, combo_chop_enabled=True, chop_cooldown_seconds=0)
    repo.set_estrus_settings(**settings)
    potion = repo.add_item('伟哥', '每日/凿的次数+1。', 10, 20)
    with factory.begin() as session:
        user = session.scalar(select(UserRecord).where(UserRecord.platform_id == '0'))
        session.add(UserItemRecord(user_id=user.id, item_id=potion.id, quantity=3))
    for i in range(3):
        _receive(service, f'combo-use-{i}', '0', f'/使用 {potion.public_number}', NOW)
    result = repo.execute_estrus_chop('0', target_platform_id='1', times=3, now=NOW, group_chat_id=PRIMARY_GROUP_CHAT_ID)
    assert result.times_executed == 3
    assert result.potion_consumed == 2
    assert result.potion_remaining == 1
    result = repo.execute_estrus_chop('0', target_platform_id='1', now=NOW, group_chat_id=PRIMARY_GROUP_CHAT_ID)
    assert result.potion_consumed == 1
    assert result.potion_remaining == 0


def test_manual_potion_free_priority_and_cooldown_attempt():
    from dataclasses import asdict
    from dzmm_bot.core.schema import UserItemRecord, PRIMARY_GROUP_CHAT_ID
    service, repo, factory = setup_people()
    settings = asdict(repo.get_estrus_settings())
    settings.update(chopper_rank_quotas={str(r.id): 1 for r in repo.list_ranks()}, chop_cooldown_seconds=60)
    repo.set_estrus_settings(**settings)
    potion = repo.add_item('伟哥', '每日/凿的次数+1。', 10, 20)
    with factory.begin() as session:
        user = session.scalar(select(UserRecord).where(UserRecord.platform_id == '0'))
        session.add(UserItemRecord(user_id=user.id, item_id=potion.id, quantity=2))
    _receive(service, 'activate-before-free', '0', f'/使用 {potion.public_number}', NOW)
    with factory() as session:
        user = session.scalar(select(UserRecord).where(UserRecord.platform_id == '0'))
        assert repo._chop_bonus_remaining(session, user, NOW) == 1
    _receive(service, 'use-free-first', '0', '/凿 乙', NOW)
    with factory() as session:
        user = session.scalar(select(UserRecord).where(UserRecord.platform_id == '0'))
        assert repo._chop_bonus_remaining(session, user, NOW) == 1
    for _ in range(2):
        _receive(service, 'cooldown-paid-attempt', '0', '/凿 乙', NOW)
    with factory() as session:
        reply = session.scalar(select(OutboundRecord).where(OutboundRecord.text.contains('凿冷却中')))
        assert reply is not None
        assert '已消耗额外凿次数 1 次' in reply.text
        user = session.scalar(select(UserRecord).where(UserRecord.platform_id == '0'))
        assert repo._chop_bonus_remaining(session, user, NOW) == 0
        inventory = session.scalar(select(UserItemRecord).where(UserItemRecord.user_id == user.id, UserItemRecord.item_id == potion.id))
        assert inventory.quantity == 1
    result = repo.execute_estrus_chop('0', target_platform_id='1', now=NOW+timedelta(minutes=2), group_chat_id=PRIMARY_GROUP_CHAT_ID)
    assert result.status == 'chopper_limit'
    with factory() as session:
        assert session.get(UserItemRecord, inventory.id).quantity == 1


def test_me_shows_only_latest_active_relationship_with_correct_title():
    from dzmm_bot.core.commands import GroupCommandHandler
    _, repo, factory = setup_people()
    handler = GroupCommandHandler(repo)
    assert '关系：暂无' in handler._me('0', NOW)
    command(repo, 0, '/绑定关系 乙 主人 小母狗')
    command(repo, 1, '/同意绑定 1')
    assert '关系：甲的小母狗' in handler._me('1', NOW)
    command(repo, 0, '/绑定关系 丙 爱人 爱人', NOW+timedelta(minutes=1))
    command(repo, 2, '/同意绑定 2', NOW+timedelta(minutes=1))
    reply = handler._me('0', NOW+timedelta(minutes=2))
    assert '关系：丙的爱人' in reply
    assert '关系：乙的主人' not in reply
    assert reply.count('关系：') == 1
    repo.relationship_admin_action({'action':'end','id':2,'reason':'测试解除'},'test')
    assert '关系：乙的主人' in handler._me('0', NOW+timedelta(minutes=3))

def test_never_bound_intimacy_decays_daily_and_stops_at_zero():
    from datetime import UTC
    from dzmm_bot.core.schema import RelationshipIntimacyEventRecord
    _, repo, factory = setup_people()
    starting_balance = _balance(factory, '0')
    for day, expected in enumerate((90, 75, 55, 30, 0, 0)):
        at = NOW + timedelta(days=day)
        repo.run_relationship_daily_jobs(at.astimezone(UTC))
        repo.run_relationship_daily_jobs(at + timedelta(minutes=1))
        assert f'{expected}/100' in command(repo, 0, '/亲密度 乙', at)
        assert f'{expected}/100' in command(repo, 0, '/亲密度 丙', at)
    with factory() as session:
        assert session.scalar(select(RelationshipRecord)) is None
        events = list(session.scalars(select(RelationshipIntimacyEventRecord).where(
            RelationshipIntimacyEventRecord.source == 'daily_decay')))
        assert len(events) == 10 and all(row.gain < 0 for row in events)
    assert _balance(factory, '0') == starting_balance


def test_unbound_decay_respects_settings_and_zero_values():
    from dzmm_bot.core.schema import RelationshipIntimacyEventRecord
    _, repo, factory = setup_people()
    repo.set_relationship_settings({'growth_enabled': False, 'daily_decay': 7, 'break_decay_step': 3})
    with factory.begin() as session:
        first = session.scalar(select(UserRecord).where(UserRecord.platform_id == '0'))
        second = session.scalar(select(UserRecord).where(UserRecord.platform_id == '1'))
        for row in session.scalars(select(IntimacyRecord)):
            row.value = 12 if row.pair == pair_key(first.id, second.id) else 0
    repo.run_relationship_daily_jobs(NOW)
    assert '5/100' in command(repo, 0, '/亲密度 乙')
    repo.run_relationship_daily_jobs(NOW + timedelta(days=1))
    assert '0/100' in command(repo, 0, '/亲密度 乙')
    repo.run_relationship_daily_jobs(NOW + timedelta(days=2))
    with factory() as session:
        assert sorted(session.scalars(select(RelationshipIntimacyEventRecord.gain).where(
            RelationshipIntimacyEventRecord.source == 'daily_decay'))) == [-7, -5]


def test_effective_chop_resets_only_that_unbound_pairs_decay_step():
    from dzmm_bot.core.schema import EstrusChopRecord
    service, repo, factory = setup_people()
    repo.set_relationship_settings({'growth_enabled': False})
    repo.run_relationship_daily_jobs(NOW)
    repo.run_relationship_daily_jobs(NOW + timedelta(days=1))
    _receive(service, 'unbound-valid-chop', '0', '/凿 乙', NOW + timedelta(days=1, minutes=1))
    with factory() as session:
        assert session.scalar(select(EstrusChopRecord)) is not None
    at = NOW + timedelta(days=2)
    repo.run_relationship_daily_jobs(at)
    assert '65/100' in command(repo, 0, '/亲密度 乙', at)
    assert '55/100' in command(repo, 0, '/亲密度 丙', at)


def test_binding_and_ending_on_same_day_still_preserves_binding_day_exemption():
    _, repo, _ = setup_people()
    command(repo, 0, '/绑定关系 乙 爱人 爱人')
    command(repo, 1, '/同意绑定 1')
    command(repo, 0, '/解除关系 1')
    command(repo, 0, '/确认解除关系 1')
    repo.run_relationship_daily_jobs(NOW)
    assert '100/100' in command(repo, 0, '/亲密度 乙')
    repo.run_relationship_daily_jobs(NOW + timedelta(days=1))
    assert '90/100' in command(repo, 0, '/亲密度 乙', NOW + timedelta(days=1))


def test_never_bound_decay_is_concurrent_safe_on_postgres(mistrealm_database_url):
    from concurrent.futures import ThreadPoolExecutor
    from datetime import UTC
    from threading import Barrier
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from dzmm_bot.core.repository import CoreRepository
    from dzmm_bot.core.schema import Base, RelationshipIntimacyEventRecord
    engine = create_engine(mistrealm_database_url)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory)
    first, _ = repo.create_user('unbound-first', '甲', NOW, 100)
    second, _ = repo.create_user('unbound-second', '乙', NOW, 100)
    repo.set_relationship_settings({'growth_enabled': False})
    with repo.transaction(), repo._session() as session:
        repo._relationship_intimacy(session, first.id, second.id).value = 100
    start = NOW.replace(hour=23, minute=59)
    for day, expected in enumerate((90, 75, 55, 30, 0, 0)):
        at = (start + timedelta(days=day)).astimezone(UTC)
        barrier = Barrier(2)
        def run(_):
            barrier.wait()
            repo.run_relationship_daily_jobs(at)
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(run, range(2)))
        assert f'{expected}/100' in repo.relationship_command('unbound-first', '/亲密度 乙', at)
    with factory() as session:
        assert session.scalar(select(RelationshipRecord)) is None
        assert list(session.scalars(select(RelationshipIntimacyEventRecord.gain).where(
            RelationshipIntimacyEventRecord.source == 'daily_decay').order_by(
                RelationshipIntimacyEventRecord.created_at))) == [-10, -15, -20, -25, -30]
    engine.dispose()


def test_binding_day_is_exempt_and_decay_starts_at_beijing_midnight():
    from datetime import UTC
    from dzmm_bot.core.schema import RelationshipIntimacyEventRecord
    _, repo, factory = setup_people()
    command(repo, 0, '/绑定关系 乙 爱人 爱人')
    assert '成功' in command(repo, 1, '/同意绑定 1')
    midnight = (NOW + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    for moment in [NOW, midnight - timedelta(microseconds=1)]:
        repo.run_relationship_daily_jobs(moment.astimezone(UTC))
    assert '100/100' in command(repo, 0, '/亲密度 乙', NOW)
    with factory() as session:
        relationship = session.get(RelationshipRecord, 1)
        assert not list(session.scalars(select(RelationshipIntimacyEventRecord).where(
            RelationshipIntimacyEventRecord.source == 'daily_decay',
            RelationshipIntimacyEventRecord.pair == pair_key(relationship.user_a, relationship.user_b))))
    repo.run_relationship_daily_jobs(midnight.astimezone(UTC))
    repo.run_relationship_daily_jobs(midnight + timedelta(minutes=1))
    assert '90/100' in command(repo, 0, '/亲密度 乙', midnight)
    repo.run_relationship_daily_jobs(midnight + timedelta(days=1))
    assert '75/100' in command(repo, 0, '/亲密度 乙', midnight + timedelta(days=1))


def test_new_binding_after_prior_relationship_is_exempt_on_rebind_day():
    _, repo, _ = setup_people()
    repo.set_relationship_settings({'rebind_cooldown_hours': 0})
    command(repo, 0, '/绑定关系 乙 爱人 爱人')
    command(repo, 1, '/同意绑定 1')
    command(repo, 0, '/解除关系 1')
    command(repo, 0, '/确认解除关系 1')
    tomorrow = NOW + timedelta(days=1)
    command(repo, 0, '/绑定关系 乙 爱人 爱人', tomorrow)
    assert '成功' in command(repo, 1, '/同意绑定 2', tomorrow)
    repo.run_relationship_daily_jobs(tomorrow)
    assert '100/100' in command(repo, 0, '/亲密度 乙', tomorrow)
    repo.run_relationship_daily_jobs(tomorrow + timedelta(days=1))
    assert '90/100' in command(repo, 0, '/亲密度 乙', tomorrow + timedelta(days=1))

def test_binding_day_exemption_and_daily_deduplication_postgres(mistrealm_database_url):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from dzmm_bot.core.repository import CoreRepository
    from dzmm_bot.core.schema import Base, RelationshipIntimacyEventRecord
    engine = create_engine(mistrealm_database_url)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory)
    first, _ = repo.create_user("first", "甲", NOW, 2000)
    second, _ = repo.create_user("second", "乙", NOW, 2000)
    with repo.transaction(), repo._session() as session:
        repo._relationship_intimacy(session, first.id, second.id).value = 100
    repo.relationship_command("first", "/绑定关系 乙 爱人 爱人", NOW)
    assert "成功" in repo.relationship_command("second", "/同意绑定 1", NOW)
    repo.run_relationship_daily_jobs(NOW)
    assert "100/100" in repo.relationship_command("first", "/亲密度 乙", NOW)
    next_day = NOW + timedelta(days=1)
    barrier = Barrier(2)
    def run(_):
        barrier.wait()
        repo.run_relationship_daily_jobs(next_day)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(run, range(2)))
    assert "95/100" in repo.relationship_command("first", "/亲密度 乙", next_day)
    with factory() as session:
        assert list(session.scalars(select(RelationshipIntimacyEventRecord.gain).where(
            RelationshipIntimacyEventRecord.source == "daily_decay"))) == [-5]
    engine.dispose()
