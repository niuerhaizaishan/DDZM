from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from dzmm_bot.core import newcomer
from dzmm_bot.core.newcomer_config import TASKS
from dzmm_bot.core.newcomer_models import NewcomerPlayer, NewcomerReward, NewcomerSettings, NewcomerTask
from dzmm_bot.core.newcomer_player import credit_single, handle, record_lookup
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import Base, BalanceTransactionRecord, HonorAwardRecord, UserRecord
from dzmm_bot.runtime.contracts import InboundMessage


NOW = datetime(2026, 11, 21, 12, tzinfo=ZoneInfo("Asia/Shanghai"))


@pytest.fixture
def context():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory)
    repo.ensure_command_definitions()
    with factory.begin() as session:
        session.add(NewcomerSettings(id=1, config={"task_plan": 1}, version=0))
        session.flush()
        newcomer.save_settings(session, {"enabled": True}, actor="test", at=NOW,
                               expected_version=0)
    user, _ = repo.create_user("newbie", "新人", NOW, 0)
    with factory.begin() as session:
        newcomer.enroll(session, user.id, NOW)
    return repo, factory, user


def complete(factory, uid, at, omitted=()):
    with factory.begin() as session:
        for task in reversed(list(TASKS)):
            if task not in omitted:
                newcomer.record_task(session, uid, task, at, "test:" + task)


def message(text, at=NOW, source="direct"):
    return InboundMessage(str(uuid4()), "newbie", text, at, source_type=source,
                          chatroom_id="direct-room" if source == "direct" else "group-room")


def test_custom_name_filter_blocks_partial_lookups_and_can_be_cleared(context):
    _, factory, user = context
    with factory.begin() as session:
        before = newcomer.view(session, user.id, NOW)
        newcomer.save_settings(session, {"blocked_name_prefixes": ["新"]}, actor="test", at=NOW,
                               expected_version=1)
        record_lookup(session, user.id, NOW, "/帮助 德州扑克", "blocked-lookup")
        assert newcomer.view(session, user.id, NOW)["choices"] == before["choices"]
        newcomer.save_settings(session, {"blocked_name_prefixes": []}, actor="test", at=NOW,
                               expected_version=2)
        record_lookup(session, user.id, NOW, "/帮助 德州扑克", "allowed-lookup")
        assert newcomer.view(session, user.id, NOW)["choices"]["lookups"]["/帮助 德州扑克"]["evidence"] == "allowed-lookup"


def test_full_chain_pays_155_once_and_grants_wearable_title(context):
    repo, factory, user = context
    graduation_at = NOW + timedelta(hours=72)
    expires_at = graduation_at.replace(month=12)
    complete(factory, user.id, graduation_at)
    complete(factory, user.id, NOW + timedelta(hours=73))
    with factory.begin() as session:
        view = newcomer.view(session, user.id, NOW + timedelta(hours=73))
        assert view["earned"] == 155 and view["graduated"]
        assert len(view["completed"]) == 17
        assert session.get(UserRecord, user.id).balance == 155
        assert session.scalar(select(func.count()).select_from(NewcomerReward)) == 22
        assert session.scalar(select(func.sum(BalanceTransactionRecord.amount)).where(
            BalanceTransactionRecord.source == "newcomer_reward")) == 155
        award = session.scalar(select(HonorAwardRecord))
        assert award.title_name == "潜力股新秀" and award.source == "newcomer"
        assert award.valid_from == graduation_at and award.expires_at == expires_at
    assert "潜力股新秀" in str(repo.my_honors("newbie", NOW + timedelta(days=4)))
    repo.wear_honor("newbie", 1, NOW + timedelta(days=4))
    assert repo.get_equipped_honor("newbie", NOW + timedelta(days=4)) == "潜力股新秀"
    assert repo.get_equipped_honor("newbie", expires_at - timedelta(seconds=1)) == "潜力股新秀"
    assert repo.get_equipped_honor("newbie", expires_at) is None
    assert repo.my_honors("newbie", expires_at)["items"] == []
    assert "已于 2026-12-24 12:00 到期" in handle(repo, message("/新手", at=expires_at), None)


@pytest.mark.parametrize(("issued", "expected"), [
    ("2027-01-31T12:00:00+08:00", "2027-02-28T12:00:00+08:00"),
    ("2028-01-31T12:00:00+08:00", "2028-02-29T12:00:00+08:00"),
    ("2026-12-31T12:00:00+08:00", "2027-01-31T12:00:00+08:00"),
    ("2026-12-31T18:00:00+00:00", "2027-02-01T02:00:00+08:00"),
])
def test_graduation_title_expires_at_matching_beijing_time_next_month(context, issued, expected):
    _, factory, user = context
    with factory.begin() as session:
        award = newcomer._award_title(session, user, "潜力股新秀", datetime.fromisoformat(issued))
        assert award.expires_at == datetime.fromisoformat(expected)


def test_future_stage_credit_waits_for_previous_stage_and_snapshot(context):
    repo, factory, user = context
    with factory.begin() as session:
        newcomer.record_task(session, user.id, "4-4", NOW, "direction")
        assert newcomer.view(session, user.id, NOW)["earned"] == 5
        newcomer.save_settings(session, {"task_reward": 90}, actor="test", at=NOW,
                               expected_version=1)
    complete(factory, user.id, NOW)
    with factory.begin() as session:
        assert newcomer.view(session, user.id, NOW)["earned"] == 155


def test_timeout_keeps_125_and_outage_recovers_graduation(context):
    repo, factory, user = context
    complete(factory, user.id, NOW, omitted={"4-4"})
    with factory.begin() as session:
        newcomer.record_task(session, user.id, "4-4", NOW + timedelta(hours=73), "last")
        assert newcomer.view(session, user.id, NOW + timedelta(hours=73))["earned"] == 125
        incident = newcomer.register_outage(session, NOW + timedelta(hours=71),
            NOW + timedelta(hours=73), actor="admin", at=NOW + timedelta(hours=74))
        assert incident["affected_count"] == 1
        assert newcomer.view(session, user.id, NOW + timedelta(hours=74))["earned"] == 155
        repeat = newcomer.register_outage(session, NOW + timedelta(hours=71),
            NOW + timedelta(hours=73), actor="admin", at=NOW + timedelta(hours=74))
        assert repeat["id"] == incident["id"]
        assert session.get(NewcomerPlayer, user.id).deadline == NOW + timedelta(hours=74)


def test_outage_union_and_out_of_order_reporting(context):
    repo, factory, user = context
    with factory.begin() as session:
        newcomer.register_outage(session, NOW + timedelta(hours=73), NOW + timedelta(hours=75),
            actor="admin", at=NOW + timedelta(hours=80))
        assert session.get(NewcomerPlayer, user.id).deadline == NOW + timedelta(hours=72)
        newcomer.register_outage(session, NOW + timedelta(hours=70), NOW + timedelta(hours=74),
            actor="admin", at=NOW + timedelta(hours=80))
        assert session.get(NewcomerPlayer, user.id).deadline == NOW + timedelta(hours=77)


def test_unregistered_historical_users_cannot_open_from_player_commands(context):
    repo, factory, user = context
    old, _ = repo.create_user("old", "老员工", NOW - timedelta(days=1), 0)
    with factory.begin() as session:
        assert newcomer.enroll(session, old.id, NOW) == []
        assert newcomer.enroll(session, old.id, NOW - timedelta(days=1)) == []
        assert newcomer.view(session, old.id, NOW) is None


def test_single_result_exclusive_replay_cannot_fill_another_slot(context):
    repo, factory, user = context
    with factory.begin() as session:
        credit_single(session, user.id, NOW, "solo:hide:one")
        credit_single(session, user.id, NOW, "solo:hide:one")
        view = newcomer.view(session, user.id, NOW)
        assert "2-3" in view["completed"] and "4-1" not in view["completed"]
        credit_single(session, user.id, NOW, "solo:hide:two")
        assert "4-1" in newcomer.view(session, user.id, NOW)["completed"]


def test_acknowledgement_requires_exact_command_in_a_group(context):
    repo, factory, _ = context
    assert "在群里回复" in handle(repo, message("/已知悉"), None)
    group = repo.bootstrap_primary_group("https://www.aikda.com/chat?c=group-room", NOW)
    assert "在群里回复" in handle(repo, message("/已知悉 其他内容", source="group"), group.id)
    assert "已确认收到" in handle(repo, message("/已知悉", source="group"), group.id)
    assert "已完成" in handle(repo, message("/已知悉", source="group"), group.id)
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(NewcomerTask).where(
            NewcomerTask.task_id == "1-5")) == 1


def test_selected_guide_uses_real_lookups_and_immediately_credits_prior_views(context):
    repo, factory, user = context
    with factory.begin() as session:
        record_lookup(session, user.id, NOW, "/工位收益表", "table")
        record_lookup(session, user.id, NOW, "/职位", "ranks")
        assert "4-2" not in newcomer.view(session, user.id, NOW)["completed"]
    assert "已选择" in handle(repo, message("/新手选择 4-1 实操"), None)
    with factory() as session:
        assert "4-2" in newcomer.view(session, user.id, NOW)["completed"]


def test_dark_market_simulation_only_when_closed_and_retains_preview(context):
    repo, factory, user = context
    # A configured but closed market offers an independent lesson workflow.
    group = repo.bootstrap_primary_group("https://www.aikda.com/chat?c=lesson", NOW)
    with factory.begin() as session:
        from dzmm_bot.core.schema import DarkMarketSettingsRecord
        repo.get_dark_market_settings()
        settings = session.get(DarkMarketSettingsRecord, 1)
        settings.enabled = False
    assert "商品名称" in handle(repo, message("/新手模拟 3-3 开始"), group.id)
    for field in ["帮忙想昵称", "取昵称", "三个昵称", "保密", "1"]:
        result = handle(repo, message("/新手模拟 3-3 填写 " + field), group.id)
    assert "模拟预览" in result
    assert "练习已完成" in handle(repo, message("/新手模拟 3-3 结束练习"), group.id)
    with factory() as session:
        assert session.get(NewcomerTask, (user.id, "3-3")).method == "teaching"


def test_lesson_requires_reading_and_checks_availability(context):
    repo, factory, user = context
    # No enabled groups means games cannot currently be started.
    assert "先发送 /新手教学 2-2" in handle(repo, message("/新手教学 旧2-3 /答案"), None)
    assert "用什么指令" in handle(repo, message("/新手教学 2-2"), None)
    assert "再答一次" in handle(repo, message("/新手教学 2-2 错误"), None)
    assert "已完成教学 2-2" in handle(repo, message("/新手教学 2-2 /答案"), None)
    assert "进度" in handle(repo, message("/新手"), None)


def test_live_group_offers_real_games_and_prevents_teaching_shortcut(context):
    from dzmm_bot.core.newcomer_availability import Availability
    repo, factory, user = context
    group = repo.bootstrap_primary_group("https://www.aikda.com/chat?c=live", NOW)
    with repo.transaction(), repo._session() as session:
        available = Availability(repo, session, user, NOW, group.id)
        assert available.solo_games() == ["/开始摸鱼躲藏", "/记忆考核"]
        assert "/国王游戏" in available.social_games()
        assert available.texas()
        assert available.chop()
        assert not available.lesson_available("2-3", ["primary", "teaching"])
        assert not available.lesson_available("4-1", ["primary", "teaching"])
        assert "设备升级价" in available.growth_offers()
    assert "实操路线仍可用" in handle(repo, message("/新手教学 2-2"), group.id)


def test_blackjack_is_offered_when_it_is_the_only_open_social_game(context):
    from dzmm_bot.core.newcomer_availability import Availability
    from dzmm_bot.core.schema import GroupChatRecord

    repo, factory, user = context
    group = repo.bootstrap_primary_group("https://www.aikda.com/chat?c=blackjack-only", NOW)
    with factory.begin() as session:
        row = session.get(GroupChatRecord, group.id)
        row.enabled_game_types = ["blackjack"]
    with repo.transaction(), repo._session() as session:
        available = Availability(repo, session, user, NOW, group.id)
        assert available.social_games() == ["/21点"]
        assert "/21点" in available.social_games(host=True)
