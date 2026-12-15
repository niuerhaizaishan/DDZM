"""Exercise newcomer rewards through real inbound dispatch and confirmed business effects."""
from datetime import datetime, timedelta
from itertools import count
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from dzmm_bot.core import newcomer
from dzmm_bot.core.commands import GroupCommandHandler
from dzmm_bot.core.newcomer_config import CURRENT_TASKS
from dzmm_bot.core.newcomer_models import NewcomerPlayer, NewcomerReward, NewcomerSettings, NewcomerTask, NewcomerWelcome
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import (
    Base, BalanceTransactionRecord, CommandDefinitionRecord, DarkMarketDraftRecord,
    DarkMarketListingRecord, HonorAwardRecord, InboundRecord, OutboundRecord,
)
from dzmm_bot.core.service import CoreService
from dzmm_bot.runtime.contracts import InboundMessage, MessageReference

BEIJING = ZoneInfo("Asia/Shanghai")
ACKNOWLEDGEMENT_REMINDER = (
    "请记得私聊「奈宝总监事」发一条消息，如果无法私聊，可以求助同事提醒老板私聊你！"
    "看到这条提醒后在群里回复 /已知悉。"
)


@pytest.fixture
def challenge(request):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory)
    now = datetime(2026, 11, 21, 12, tzinfo=BEIJING)
    group = repo.bootstrap_primary_group("https://www.aikda.com/chat?c=newcomers", now)
    repo.ensure_command_definitions()
    legacy, _ = repo.create_user("legacy", "老员工", now - timedelta(days=1), 0)
    with factory.begin() as session:
        if getattr(request, "param", 1) == 1:
            session.add(NewcomerSettings(id=1, config={"task_plan": 1}, version=0))
            session.flush()
        newcomer.save_settings(session, {"enabled": True}, actor="test", at=now, expected_version=0)
    service = CoreService(repo, GroupCommandHandler(repo))
    ids = count()

    def send(text, user="fresh", direct=False, at=None, message_id=None, content_type="text", metadata=None,
             chatroom="newcomers", reference=None):
        current = at or now + timedelta(seconds=next(ids))
        message_id = message_id or f"m{next(ids)}"
        message = InboundMessage(message_id, user, text, current,
                                 source_type="direct" if direct else "group",
                                 chatroom_id=f"dm-{user}" if direct else chatroom,
                                 content_type=content_type, metadata=metadata, reference=reference)
        service.receive_inbound(message)
        with factory() as session:
            inbound_id = session.scalar(select(InboundRecord.id).where(
                InboundRecord.platform_message_id == message_id,
                InboundRecord.source_type == message.source_type,
                InboundRecord.chatroom_id == message.chatroom_id,
            ))
            if inbound_id is None:
                return ""
            return "\n".join(session.scalars(select(OutboundRecord.text).where(
                OutboundRecord.inbound_message_id == inbound_id,
            ).order_by(OutboundRecord.reply_index)))
    return repo, service, factory, group, now, send


@pytest.mark.parametrize("challenge", [1, 2], indirect=True)
@pytest.mark.parametrize("name, blocked", [
    ("游客", True), ("游客123", True), ("用户小新", True), ("DZMM123", True),
    ("dzmm123", True), ("U26abc", True), (" u26abc ", True),
    ("小新", False), ("好用户", False), ("小DZMM", False), ("u25abc", False),
])
def test_name_prefixes_gate_enrollment_and_welcome(challenge, name, blocked):
    repo, _, factory, _, now, send = challenge
    send(f"{name} 加入了群聊", user="system", content_type="system",
         metadata={"referral": {"newcomer": name, "newcomer_id": "fresh"}})
    send("你好")  # First-speech fallback must not bypass a blocked join name.
    send(f"/入职 {name}")
    user = repo.find_user("fresh")
    assert user is not None  # This filter only affects the newcomer program.
    with factory() as session:
        assert (session.get(NewcomerPlayer, user.id) is None) is blocked
        assert (session.get(NewcomerWelcome, "fresh") is None) is blocked
        rewards = list(session.scalars(select(NewcomerReward).where(NewcomerReward.user_id == user.id)))
        assert len(rewards) == (0 if blocked else 1)
        if blocked:
            assert newcomer.view(session, user.id, now + timedelta(minutes=1)) is None
        else:
            assert rewards[0].amount == 5


@pytest.mark.parametrize("command", ["/入职", "/入職"])
def test_registered_blocked_name_does_not_get_first_speech_welcome(challenge, command):
    repo, _, factory, _, _, send = challenge
    send(f"{command} 用户123")
    with factory() as session:
        assert session.get(NewcomerWelcome, "fresh") is None
        assert session.get(NewcomerPlayer, repo.find_user("fresh").id) is None


@pytest.mark.parametrize("challenge", [1, 2], indirect=True)
def test_name_blocklist_immediately_pauses_existing_challenge_without_erasing_progress(challenge):
    from dzmm_bot.core.newcomer_player import next_hint
    repo, _, factory, _, now, send = challenge
    send("/入职 小新")
    user = repo.find_user("fresh")
    with factory.begin() as session:
        before = newcomer.view(session, user.id, now + timedelta(minutes=1))
        newcomer.save_settings(session, {"blocked_name_prefixes": ["小"]}, actor="test", at=now,
                               expected_version=1)
    send("/打卡")
    assert "屏蔽词" in send("/新手")
    send("/已知悉")
    with factory.begin() as session:
        after = newcomer.view(session, user.id, now + timedelta(minutes=2))
        assert after["completed"] == before["completed"]
        assert after["paid"] == before["paid"]
        assert after["deadline"] == before["deadline"]
        assert newcomer.retry_rewards(session, user.id, actor="test", at=now + timedelta(minutes=2)) == []
        assert next_hint(session, user.id, now, force=True) == ""
        assert next_hint(session, user.id, now) == ""
        newcomer.save_settings(session, {"blocked_name_prefixes": []}, actor="test", at=now,
                               expected_version=2)
    send("/已知悉")
    with factory() as session:
        after = newcomer.view(session, user.id, now + timedelta(minutes=3))
        assert len(after["completed"]) == 2
        assert after["earned"] == before["earned"] + 5


def test_blocked_platform_nickname_prevents_challenge_despite_custom_employee_name(challenge):
    from dzmm_bot.core.schema import UserRecord
    repo, _, factory, _, now, send = challenge
    send("用户123 加入了群聊", user="system", content_type="system",
         metadata={"referral": {"newcomer": "用户123", "newcomer_id": "fresh"}})
    send("/入职 自选名字")
    user = repo.find_user("fresh")
    with factory() as session:
        assert session.get(NewcomerPlayer, user.id) is None
    send("/入职 正常同事", user="another")
    another = repo.find_user("another")
    with factory.begin() as session:
        session.get(UserRecord, another.id).platform_nickname = "DZMM456"
    send("/我", user="another")
    with factory() as session:
        assert newcomer.view(session, another.id, now + timedelta(minutes=1))["earned"] == 5


def test_new_blocked_prefix_discards_deferred_welcome(challenge, monkeypatch):
    from dzmm_bot.core.newcomer_integration import flush_welcomes
    from dzmm_bot.core.newcomer_models import NewcomerPendingWelcome
    repo, _, factory, _, now, send = challenge
    monkeypatch.setattr(repo, "active_random_event_state", lambda _: "signup")
    send("小新 加入了群聊", user="system", content_type="system",
         metadata={"referral": {"newcomer": "小新", "newcomer_id": "fresh"}})
    with factory.begin() as session:
        assert session.get(NewcomerPendingWelcome, "fresh") is not None
        newcomer.save_settings(session, {"blocked_name_prefixes": ["小"]}, actor="test", at=now,
                               expected_version=1)
    monkeypatch.setattr(repo, "active_random_event_state", lambda _: None)
    flush_welcomes(repo, now + timedelta(minutes=1))
    send("你好")
    with factory() as session:
        assert session.get(NewcomerPendingWelcome, "fresh") is None
        assert session.get(NewcomerWelcome, "fresh") is None
        assert not list(session.scalars(select(OutboundRecord.id)))


@pytest.mark.parametrize("challenge", [2], indirect=True)
def test_twenty_task_plan_credits_exact_commands_and_successful_lottery(challenge):
    repo, _, factory, _, now, send = challenge
    send("/入职 小新")
    user = repo.find_user("fresh")

    def completed():
        with factory() as session:
            return set(newcomer.view(session, user.id, now)["completed"])

    send("/商店")
    send("/帮助 基础")
    send("/晋升 误输入")
    send("/升级 显示器")
    assert completed() == {"v2:1-1"}
    for cmd in ("/打卡", "/我", "/我的工位"):
        send(cmd)
    assert "私聊监事」完成，奖励5摸鱼币" in send("/已知悉")
    assert completed() == {f"v2:1-{i}" for i in range(1, 6)}
    assert "第2阶段 · 了解公司" in send("/新手")
    assert "摸鱼躲藏" in send("/新手替换 2-1")
    assert "未配置教学" in send("/新手教学 2-1")
    assert send("/新手选择 2-1 教学") == send("/新手替换 2-1")

    for cmd in ("/帮助", "/晋升", "/升级 电脑", "/职位"):
        send(cmd)
    assert {"v2:2-3", "v2:3-1", "v2:3-2", "v2:3-5"} <= completed()
    assert "v2:3-4" not in completed()
    repo.ensure_company_lottery_round(now)
    with repo.transaction(), repo._session() as session:
        repo._apply_balance_change(repo.find_user("fresh"), 100, "test", now)
    send("/购买彩票 机选")
    assert "v2:3-4" in completed()


@pytest.mark.parametrize("challenge", [2], indirect=True)
def test_v2_chop_accepts_name_or_reference_and_graduation_pays_170_once(challenge):
    from dataclasses import asdict

    repo, _, factory, _, now, send = challenge
    send("/入职 小新")
    settings = asdict(repo.get_estrus_settings())
    settings["chopper_rank_quotas"] = {str(rank.id): 10 for rank in repo.list_ranks()}
    repo.set_estrus_settings(**settings)
    user = repo.find_user("fresh")
    send("/凿 老员工", at=now + timedelta(seconds=20))
    with factory() as session:
        assert session.get(NewcomerTask, (user.id, "v2:2-5")) is not None
    send("/凿", at=now + timedelta(hours=1), reference=MessageReference("old-message", "legacy", "text"))
    with factory() as session:
        assert session.get(NewcomerTask, (user.id, "v2:2-5")) is not None
    with factory.begin() as session:
        for slot in reversed(CURRENT_TASKS):
            newcomer.record_task(session, user.id, slot, now + timedelta(hours=2), f"test:{slot}")
        newcomer.reconcile(session, user.id, now + timedelta(hours=3))
        state = newcomer.view(session, user.id, now + timedelta(hours=3))
        assert state["earned"] == 170 and state["graduated"]
        assert len(state["completed"]) == 20
        assert all(session.get(NewcomerReward, (user.id, f"v2:stage:{n}")).amount == 10 for n in range(1, 5))
        assert session.get(NewcomerReward, (user.id, "v2:graduation")).amount == 30
        assert session.query(NewcomerReward).filter_by(user_id=user.id).count() == 25


def test_enrollment_and_group_acknowledgement_are_once_and_legacy_stays_ineligible(challenge):
    repo, _, factory, group, now, send = challenge
    send("/入职 原名字", user="legacy")
    assert "没有进行中的新手挑战" in send("/已知悉", user="legacy")
    result = send("/入职 小新", message_id="join")
    assert "/打卡" in result
    assert "奖励5" in result
    send("/入职 小新", message_id="join")
    send("新人报到", direct=True)
    assert "在群里回复 /已知悉" in send("/已知悉", direct=True)
    user = repo.find_user("fresh")
    with factory() as session:
        assert session.get(NewcomerPlayer, repo.find_user("legacy").id) is None
        assert session.get(NewcomerTask, (user.id, "1-5")) is None
        assert session.query(NewcomerReward).filter_by(user_id=user.id).count() == 1
    for command in ("/打卡", "/我"):
        send(command)
    reminder = send("/商店")
    assert ACKNOWLEDGEMENT_REMINDER in reminder
    response = send("/已知悉", message_id="group-ack")
    assert "确认新手提醒」完成，奖励5摸鱼币" in response
    assert "新手阶段「入职报到」完成，奖励10摸鱼币" in response
    send("/已知悉", message_id="group-ack")
    assert "已完成" in send("/已知悉")
    with factory() as session:
        state = newcomer.view(session, user.id, now + timedelta(minutes=1))
        assert state["stage"] == 2
        assert state["earned"] == 35
        assert set(state["completed"]) == {"1-1", "1-2", "1-3", "1-4", "1-5"}
        notices = list(session.scalars(select(OutboundRecord).where(
            OutboundRecord.text.startswith("已确认收到新手提醒。"))))
        assert len(notices) == 1
        assert notices[0].delivery_kind == "group"
        assert notices[0].group_chat_id == group.id
        assert notices[0].destination_chatroom_id == "newcomers"
        assert notices[0].inbound_message_id is not None


def test_group_acknowledgement_replies_in_the_group_where_it_was_sent(challenge):
    repo, _, factory, _, now, send = challenge
    send("/入职 小新")
    other = repo.create_group_chat("另一个群", "https://www.aikda.com/chat?c=other",
                                   True, True, True, True, now)
    assert not send("/已知悉", chatroom="unconfigured")
    assert "奖励5摸鱼币" in send("/已知悉", chatroom="other")
    with factory() as session:
        notice = session.scalars(select(OutboundRecord).where(
            OutboundRecord.text.startswith("已确认收到新手提醒。"))).one()
        assert notice.group_chat_id == other.id
        assert notice.destination_chatroom_id == "other"


@pytest.mark.parametrize("already_completed", [False, True])
@pytest.mark.parametrize("old_instruction", [
    "向奈宝总监事私聊发送「新人报到」。",
    "请尊重同事的互动意愿和设置，阅读后在群里回复 /已知悉。",
    "请记得私聊「奈宝总监事」发一条消息，看到这条提醒后在群里回复 /已知悉。",
])
def test_old_player_snapshot_gets_current_reminder_and_keeps_its_reward(
    challenge, already_completed, old_instruction,
):
    repo, _, factory, _, now, send = challenge
    for command in ("/入职 小新", "/打卡", "/我", "/商店"):
        send(command)
    user = repo.find_user("fresh")
    with factory.begin() as session:
        player = session.get(NewcomerPlayer, user.id)
        player.rules = {
            **player.rules,
            "task_reward": 8,
            "task_labels": {**player.rules["task_labels"], "1-5": "私聊奈宝总监事"},
            "instructions": {**player.rules["instructions"], "1-5": old_instruction},
        }
        if already_completed:
            newcomer.record_task(session, user.id, "1-5", now + timedelta(seconds=1), "old-private-report")
    status = send("/新手 全部")
    assert "1-5 确认新手提醒" in status
    assert "新人报到" not in status
    if already_completed:
        assert "已完成" in send("/已知悉")
    else:
        assert ACKNOWLEDGEMENT_REMINDER in status
        assert "奖励8摸鱼币" in send("/已知悉")
    with factory() as session:
        task = session.get(NewcomerTask, (user.id, "1-5"))
        assert (task.evidence == "old-private-report") is already_completed
        assert session.get(NewcomerReward, (user.id, "task:1-5")).amount == 8


def test_group_acknowledgement_honors_a_zero_task_reward(challenge):
    _, _, factory, _, now, send = challenge
    with factory.begin() as session:
        newcomer.save_settings(session, {"task_reward": 0}, actor="test", at=now, expected_version=1)
    for command in ("/入职 小新", "/打卡", "/我", "/商店"):
        send(command)
    reply = send("/已知悉")
    assert "确认新手提醒」完成，奖励0摸鱼币" in reply
    assert "新手阶段「入职报到」完成，奖励10摸鱼币" in reply


def test_group_acknowledgement_queue_failure_rolls_back_and_can_retry(challenge, monkeypatch):
    repo, _, factory, _, _, send = challenge
    send("/入职 小新")
    user = repo.find_user("fresh")
    enqueue = repo.enqueue_outbound

    def fail(*args, **kwargs):
        raise RuntimeError("queue unavailable")

    monkeypatch.setattr(repo, "enqueue_outbound", fail)
    with pytest.raises(RuntimeError, match="queue unavailable"):
        send("/已知悉", message_id="retry-ack")
    with factory() as session:
        assert session.get(NewcomerTask, (user.id, "1-5")) is None
        assert session.get(NewcomerReward, (user.id, "task:1-5")) is None
    monkeypatch.setattr(repo, "enqueue_outbound", enqueue)
    assert "已确认收到新手提醒" in send("/已知悉", message_id="retry-ack")
    with factory() as session:
        assert len(list(session.scalars(select(OutboundRecord).where(
            OutboundRecord.text.startswith("已确认收到新手提醒。"))))) == 1


def test_list_and_next_hint_follow_reward_stages_with_independent_tasks_first(challenge):
    repo, _, factory, _, now, send = challenge
    for command in ("/入职 小新", "/打卡", "/我", "/商店", "/已知悉"):
        send(command)
    result = send("/我的凿")
    assert "下一步（2-2）" in result
    status = send("/新手 全部")
    slots = [line.split(maxsplit=2)[1:] for line in status.splitlines() if line.startswith(("✓ ", "□ "))]
    assert [number for number, _ in slots] == [
        f"{stage}-{number}"
        for stage, count in enumerate((5, 5, 3, 4), 1)
        for number in range(1, count + 1)
    ]
    assert [label.split(" · ")[0] for _, label in slots[5:10]] == [
        "了解互动玩法", "单人游戏初体验", "第一次社交互动", "和同事玩一局", "一起来读博",
    ]
    assert [label.split(" · ")[0] for _, label in slots[-4:]] == [
        "做一次成长选择", "找到自己的部门", "选择后续方向", "当一次组织者",
    ]
    assert send("/新手替换 2-2") == send("/新手替换 旧2-3")
    assert send("/新手替换 2-3") == send("/新手替换 旧2-2")
    assert send("/新手替换 4-4") == send("/新手替换 旧4-1")
    user = repo.find_user("fresh")
    with factory.begin() as session:
        for slot in ("2-3", "3-1", "3-2", "3-3", "4-2", "4-3", "4-4"):
            newcomer.record_task(session, user.id, slot, now + timedelta(seconds=1), f"test:{slot}")
        assert session.get(NewcomerReward, (user.id, "task:3-1")) is None
    status = send("/新手")
    assert "第2阶段 · 互动与游戏（完成奖励 10 币）" in status
    assert "第3阶段" not in status
    assert "下一步：引用允许被凿的员工" in status
    assert "已完成的任务奖励会在对应阶段解锁后到账" in status
    with factory.begin() as session:
        for slot in ("2-2", "2-4", "2-5"):
            newcomer.record_task(session, user.id, slot, now + timedelta(minutes=1), f"test:{slot}")
        for stage in (2, 3):
            assert session.get(NewcomerReward, (user.id, f"stage:{stage}")).amount == 10
        assert session.get(NewcomerReward, (user.id, "task:3-1")).amount == 5
        assert session.get(NewcomerReward, (user.id, "stage:4")) is None
    assert "第4阶段 · 成长与方向（完成奖励 10 币）" in send("/新手", at=now + timedelta(minutes=2))


def test_all_17_slots_via_real_dispatch_and_fallbacks_pay_155_and_monthly_title(challenge):
    repo, service, factory, group, now, send = challenge
    send("/入职 小新")
    for command in ("/打卡", "/我", "/我的工位"):
        send(command)
    send("/已知悉")
    # No games are open in this group, which opens the specified teaching routes.
    repo.update_group_chat(group.id, games_enabled=False, now=now)
    with repo._session() as session:
        for cmd in ("/凿", "/事件投票"):
            session.get(CommandDefinitionRecord, cmd).enabled = False
    send("/我的凿")
    for slot, answer in (("2-2", "/答案"), ("2-3", "否"), ("2-4", "否"), ("2-5", "是")):
        send(f"/新手教学 {slot}")
        send(f"/新手教学 {slot} {answer}")
    send("/新手教学 3-1", direct=True)
    send("/新手教学 3-1 确认", direct=True)
    assert "/新手教学 3-2 确认" in send("/新手教学 3-2 详情", direct=True)
    send("/新手教学 3-2 确认", direct=True)
    assert "/新手模拟 3-3 填写" in send("/新手模拟 3-3 开始", direct=True)
    for field in ("三个昵称", "提供建议", "根据你的爱好想三个昵称", "保密", "1"):
        send(f"/新手模拟 3-3 填写 {field}", direct=True)
    send("/新手模拟 3-3 结束练习", direct=True)
    send("/新手教学 4-4")
    send("/新手教学 4-4 否")
    send("/新手选择 4-1 实操")
    send("/工位收益表")
    send("/职位")
    send("/新手选择 4-2 实操")
    send("/部门")
    send("/部门人数")
    result = send("/新手方向 暗网", direct=True)
    assert "限时毕业成功" not in result
    with factory() as session:
        graduation = session.scalars(select(OutboundRecord).where(
            OutboundRecord.text.contains("限时毕业成功"))).one()
        assert graduation.delivery_kind == "group" and graduation.group_chat_id == group.id
        assert "潜力股新秀" in graduation.text and "有效期一个月" in graduation.text
        assert "新手任务已全部完成" in graduation.text
    state = send("/新手 全部", direct=True)
    assert "17/17" in state
    assert "155" in state
    assert "已毕业" in state and "有效至 2026-12-21" in state
    assert "潜力股新秀｜有效至 2026-12-21" in send("/荣誉历史")
    user = repo.find_user("fresh")
    with factory() as session:
        assert session.query(NewcomerReward).filter_by(user_id=user.id).count() == 22
        assert sum(session.scalars(select(BalanceTransactionRecord.amount).where(
            BalanceTransactionRecord.user_id == user.id,
            BalanceTransactionRecord.source == "newcomer_reward",
        ))) == 155
        awards = list(session.scalars(select(HonorAwardRecord).where(HonorAwardRecord.user_id == user.id)))
        assert len(awards) == 1 and awards[0].expires_at == awards[0].valid_from.replace(month=12)
        assert session.query(DarkMarketListingRecord).count() == 0
    send("/新手方向 工位", direct=True)
    with factory() as session:
        assert session.query(NewcomerReward).filter_by(user_id=user.id).count() == 22


def test_real_dark_market_empty_query_and_preview_cancel_are_credited(challenge):
    repo, service, factory, group, now, send = challenge
    send("/入职 小新")
    send("/已知悉")
    market = repo.get_dark_market_settings()
    repo.set_dark_market_settings(enabled=True, announcement_group_id=group.id,
                                 duration_hours=3, fee_percent=5,
                                 disclosure_duration_value=market.disclosure_duration_value,
                                 disclosure_duration_unit=market.disclosure_duration_unit,
                                 rank_limits={item.rank_id: item.daily_limit for item in market.rank_limits},
                                 expected_version=market.version, now=now)
    send("/暗网")
    send("/帮助 暗网交易所")
    send("/上架暗网", direct=True)
    send("昵称建议", direct=True)
    send("/取消上架", direct=True)
    user = repo.find_user("fresh")
    with factory() as session:
        assert session.get(NewcomerTask, (user.id, "3-3")) is None
    send("/上架暗网", direct=True)
    for field in ("昵称建议", "提供昵称", "根据兴趣提供三个昵称", "保密", "1"):
        send(field, direct=True)
    with factory() as session:
        draft = session.scalar(select(DarkMarketDraftRecord).where(DarkMarketDraftRecord.user_id == user.id))
        assert draft.step == "preview"
    send("/取消上架", direct=True)
    with factory() as session:
        assert session.get(NewcomerTask, (user.id, "3-2")) is not None
        assert session.get(NewcomerTask, (user.id, "3-3")).evidence.startswith("draft-cancel:")
        assert session.query(DarkMarketDraftRecord).count() == 0
        assert session.query(DarkMarketListingRecord).count() == 0


@pytest.mark.parametrize("challenge", [2], indirect=True)
@pytest.mark.parametrize("stage_unlocked", [False, True])
def test_v2_dark_market_credits_browse_and_real_trade_only(challenge, stage_unlocked):
    repo, _, factory, group, now, send = challenge
    send("/入职 小新")
    send("/入职 小买", user="buyer")
    with repo.transaction(), repo._session():
        repo._apply_balance_change(repo.find_user("buyer"), 100, "test", now)
    market = repo.get_dark_market_settings()
    repo.set_dark_market_settings(enabled=True, announcement_group_id=group.id,
                                 duration_hours=3, fee_percent=5,
                                 disclosure_duration_value=market.disclosure_duration_value,
                                 disclosure_duration_unit=market.disclosure_duration_unit,
                                 rank_limits={item.rank_id: item.daily_limit for item in market.rank_limits},
                                 expected_version=market.version, now=now)
    send("/暗网")
    user, buyer = repo.find_user("fresh"), repo.find_user("buyer")
    if stage_unlocked:
        with factory.begin() as session:
            for participant in (user, buyer):
                for task in CURRENT_TASKS:
                    if task.startswith(("v2:1-", "v2:2-", "v2:3-")) or task in {"v2:4-1", "v2:4-2"}:
                        newcomer.record_task(session, participant.id, task, now + timedelta(seconds=5), f"setup:{task}")

    def preview():
        send("/上架暗网", direct=True)
        for field in ("昵称建议", "提供昵称", "根据兴趣提供三个昵称", "保密", "1"):
            send(field, direct=True)

    preview()
    send("/取消上架", direct=True)
    with factory() as session:
        assert session.get(NewcomerTask, (user.id, "v2:2-4")) is not None
        assert session.get(NewcomerTask, (user.id, "v2:4-3")) is None
        assert not session.scalars(select(OutboundRecord).where(
            OutboundRecord.text.contains("暗网交易」"))).all()
    preview()
    listing_reply = send("/确认", direct=True, message_id="confirmed-listing")
    assert "暗网交易」" not in listing_reply
    assert listing_reply
    with factory() as session:
        listing = session.scalars(select(DarkMarketListingRecord)).one()
        assert session.get(NewcomerTask, (user.id, "v2:4-3")).evidence.startswith("listing:")
    bid_command = f"/报价 {listing.public_number} 2"
    bid_reply = send(bid_command, user="buyer", direct=True, message_id="accepted-bid")
    assert "暗网交易」" not in bid_reply
    assert bid_reply
    send("/确认", direct=True, message_id="confirmed-listing")
    send(bid_command, user="buyer", direct=True, message_id="accepted-bid")
    send(f"/报价 {listing.public_number} 3", user="buyer", direct=True)
    with factory() as session:
        assert session.get(NewcomerTask, (buyer.id, "v2:4-3")).evidence.startswith("bid:")
        notices = session.scalars(select(OutboundRecord).where(
            OutboundRecord.text.contains("暗网交易」"))).all()
        assert len(notices) == 2
        assert all(row.delivery_kind == "group" and row.group_chat_id == group.id
                   and row.destination_chatroom_id == "newcomers" for row in notices)
        assert all(row.inbound_message_id is None and "下一步（" in row.text for row in notices)
        assert any(row.text.startswith("小新\n") for row in notices)
        assert any(row.text.startswith("小买\n") for row in notices)
        expected = "完成，奖励5摸鱼币" if stage_unlocked else "对应阶段解锁后到账"
        assert all(expected in row.text for row in notices)
        if stage_unlocked:
            assert all("下一步（4-4）" in row.text for row in notices)


@pytest.mark.parametrize("challenge", [2], indirect=True)
def test_v2_random_event_tip_requires_real_success(challenge):
    from tests.core.test_group_commands import _prepare_group_tip_event

    repo, _, factory, group, now, send = challenge
    _prepare_group_tip_event(repo, now)
    donor = repo.find_user("group-tip-donor")
    with factory.begin() as session:
        newcomer.enroll(session, donor.id, now, group_id=group.id)
    send("/打赏 收款 员工 500", user=donor.platform_id, at=now)
    with factory() as session:
        assert session.get(NewcomerTask, (donor.id, "v2:4-4")) is None
    assert "打赏了 5" in send("/打赏 收款 员工 5", user=donor.platform_id, at=now)
    with factory() as session:
        assert session.get(NewcomerTask, (donor.id, "v2:4-4")) is not None


@pytest.mark.parametrize("challenge", [2], indirect=True)
@pytest.mark.parametrize("already_completed", [False, True])
def test_stock_introduction_replaces_saved_memory_task_without_resetting_progress(
    challenge, monkeypatch, already_completed,
):
    from dzmm_bot.core.newcomer_models import NewcomerSettings
    from dzmm_bot.core.stocks import StockSettings

    repo, service, factory, group, now, send = challenge
    send("/入职 小新")
    user = repo.find_user("fresh")
    with factory.begin() as session:
        for row in (session.get(NewcomerPlayer, user.id), session.get(NewcomerSettings, 1)):
            attr = "rules" if isinstance(row, NewcomerPlayer) else "config"
            config = getattr(row, attr)
            setattr(row, attr, {**config,
                "task_labels": {**config.get("task_labels", {}), "v2:2-2": "记忆考核"},
                "instructions": {**config.get("instructions", {}), "v2:2-2": "发送 /记忆考核 并操作至一局结束。"}})
        if already_completed:
            newcomer.record_task(session, user.id, "v2:2-2", now + timedelta(seconds=2), "old-memory")
        before = newcomer.view(session, user.id, now)
    status = send("/新手 全部")
    assert "认识股市" in status and "记忆考核" not in status
    assert "/股市" in send("/新手替换 2-2") or already_completed
    monkeypatch.setattr(service._command_handler._stock_feed, "quotes", lambda *_: {})
    # Error replies, detail views and holdings do not count as seeing the list.
    send("/股市 行情 999")
    repo.set_stock_settings(StockSettings(enabled=True, group_ids=[group.id]).model_dump(mode="json"))
    for content in ("/股市 行情 999", "/股市 999", "/股市 不存在", "/我的持仓"):
        send(content)
    with factory() as session:
        assert (session.get(NewcomerTask, (user.id, "v2:2-2")) is not None) == already_completed
    reply = send("/股市", message_id="stock-introduction")
    assert "摸鱼交易所" in reply
    send("/股市", message_id="stock-introduction")
    send("/股市 2")
    with factory() as session:
        task = session.get(NewcomerTask, (user.id, "v2:2-2"))
        assert task.evidence == ("old-memory" if already_completed else "stock-view:stock-introduction")
        after = newcomer.view(session, user.id, now)
        assert after["started_at"] == before["started_at"]
        assert after["deadline"] == before["deadline"]
        assert len(after["completed"]) == len(before["completed"]) + (not already_completed)
        notices = session.scalars(select(OutboundRecord).where(
            OutboundRecord.text.contains("新手任务「认识股市」"))).all()
        assert len(notices) == (not already_completed)
        assert all(row.delivery_kind == "group" and "下一步（" in row.text for row in notices)


@pytest.mark.parametrize("challenge", [2], indirect=True)
@pytest.mark.parametrize("task", list(CURRENT_TASKS)[1:])
@pytest.mark.parametrize("source", ["group", "direct", "background"])
def test_every_task_receipt_is_group_delivered_with_guidance(challenge, monkeypatch, task, source):
    """Exercise the shared receipt pipeline for all task IDs and entry types."""
    repo, service, factory, group, now, send = challenge
    send("/入职 小新")
    user = repo.find_user("fresh")
    at = now + timedelta(seconds=10)
    with factory.begin() as session:
        newcomer.update_preferences(session, user.id, reminders=False)
        row = session.get(NewcomerSettings, 1)
        row.config = {**row.config, "guide_enabled": False}
        for previous in CURRENT_TASKS:
            if previous == task:
                break
            newcomer.record_task(session, user.id, previous, at, f"setup:{previous}")

    def complete(_message):
        with repo._session() as session:
            newcomer.record_task(session, user.id, task, at, "verified-business-result")
        return "操作成功。"

    monkeypatch.setattr(service._command_handler, "handle", complete)
    if source == "background":
        complete(None)
    else:
        send("/余额", direct=source == "direct", at=at, message_id="task-receipt")
    label = CURRENT_TASKS[task][0]
    with factory() as session:
        rows = session.scalars(select(OutboundRecord).where(
            OutboundRecord.text.contains(f"新手任务「{label}」"))).all()
        assert len(rows) == 1
        receipt = rows[0]
        assert receipt.delivery_kind == "group"
        assert receipt.group_chat_id == group.id and receipt.destination_chatroom_id == group.chatroom_id
        assert "奖励5摸鱼币" in receipt.text
        if task == "v2:4-5":
            assert "新手任务已全部完成" in receipt.text and "/帮助" in receipt.text
            assert "限时毕业成功" in receipt.text
        else:
            index = list(CURRENT_TASKS).index(task) + 1
            next_task = list(CURRENT_TASKS)[index]
            assert f"下一步（{next_task.removeprefix('v2:')}）" in receipt.text
            assert CURRENT_TASKS[next_task][1] in receipt.text
    complete(None)
    with factory() as session:
        assert len(session.scalars(select(OutboundRecord).where(
            OutboundRecord.text.contains(f"新手任务「{label}」"))).all()) == 1


@pytest.mark.parametrize("challenge", [2], indirect=True)
@pytest.mark.parametrize(("command", "task"), [
    ("/打卡", "v2:1-2"), ("/我", "v2:1-3"),
    ("/帮助", "v2:2-3"),
])
def test_real_private_lookup_completions_return_to_enrollment_group(challenge, command, task):
    repo, _, factory, group, _, send = challenge
    send("/入职 小新")
    reply = send(command, direct=True)
    label = CURRENT_TASKS[task][0]
    assert f"新手任务「{label}」" not in reply
    with factory() as session:
        receipt = session.scalars(select(OutboundRecord).where(
            OutboundRecord.text.contains(f"新手任务「{label}」"))).one()
        assert receipt.delivery_kind == "group" and receipt.group_chat_id == group.id
        assert "下一步（" in receipt.text


@pytest.mark.parametrize("challenge", [2], indirect=True)
def test_enrollment_always_includes_next_task_in_group(challenge):
    _, _, factory, group, _, send = challenge
    with factory.begin() as session:
        row = session.get(NewcomerSettings, 1)
        row.config = {**row.config, "guide_enabled": False}
    response = send("/入职 小新")
    assert "新手任务「正式入职」完成" in response
    assert "下一步（1-2）" in response and "/打卡" in response
    with factory() as session:
        receipt = session.scalars(select(OutboundRecord).where(
            OutboundRecord.text.contains("新手任务「正式入职」完成"))).one()
        assert receipt.delivery_kind == "group" and receipt.group_chat_id == group.id


@pytest.mark.parametrize("challenge", [2], indirect=True)
def test_private_newcomer_query_reconciliation_sends_receipt_to_group(challenge):
    repo, _, factory, group, now, send = challenge
    send("/入职 小新")
    user = repo.find_user("fresh")
    with factory.begin() as session:
        session.add(NewcomerTask(user_id=user.id, task_id="v2:1-2", occurred_at=now,
                                evidence="pending-reward", method="primary"))
    reply = send("/新手", direct=True)
    assert "新手任务「首次打卡」完成" not in reply
    with factory() as session:
        receipt = session.scalars(select(OutboundRecord).where(
            OutboundRecord.text.contains("新手任务「首次打卡」完成"))).one()
        assert receipt.delivery_kind == "group" and receipt.group_chat_id == group.id
        assert "下一步（1-3）" in receipt.text and "/我" in receipt.text


@pytest.mark.parametrize("challenge", [2], indirect=True)
def test_private_receipts_recover_group_for_existing_players(challenge):
    repo, _, factory, _, now, send = challenge
    other = repo.create_group_chat("入职群", "https://www.aikda.com/chat?c=other",
                                   True, True, True, True, now)
    send("/入职 小新", chatroom="other")
    user = repo.find_user("fresh")
    with factory.begin() as session:
        session.get(NewcomerPlayer, user.id).choices = {}
    send("/帮助", direct=True)
    with factory() as session:
        receipt = session.scalars(select(OutboundRecord).where(
            OutboundRecord.text.contains("新手任务「寻求帮助」"))).one()
        assert receipt.delivery_kind == "group" and receipt.group_chat_id == other.id
        assert "下一步（" in receipt.text


def test_welcome_system_and_first_speech_share_dedup(challenge):
    repo, service, factory, group, now, send = challenge
    send("某新人 加入了群聊", user="system", content_type="system",
         metadata={"referral": {"newcomer": "小新", "newcomer_id": "fresh"}})
    send("你好", user="fresh")
    send("又来了", user="fresh")
    with factory() as session:
        assert session.query(NewcomerWelcome).filter_by(platform_id="fresh").count() == 1
        notices = list(session.scalars(select(OutboundRecord.text).where(OutboundRecord.inbound_message_id.is_(None))))
        assert len([text for text in notices if "155" in text]) == 1


def test_old_history_does_not_trigger_a_first_speech_welcome_after_launch(challenge):
    repo, service, factory, group, now, send = challenge
    send("上线前的旧发言", user="old-speaker", at=now - timedelta(minutes=1))
    send("上线后的发言", user="old-speaker")
    with factory() as session:
        assert session.get(NewcomerWelcome, "old-speaker") is None


@pytest.mark.parametrize("busy_kind", ["event", "performance"])
def test_welcome_deferred_to_next_speech_after_activity_finishes(challenge, monkeypatch, busy_kind):
    repo, service, factory, group, now, send = challenge
    method = "active_random_event_state" if busy_kind == "event" else "active_performance_state"
    busy = "signup" if busy_kind == "event" else "performing"
    monkeypatch.setattr(repo, method, lambda _group: busy)
    send("活动中的第一句", user="waiting-newbie")
    with factory() as session:
        assert session.get(NewcomerWelcome, "waiting-newbie") is None
    monkeypatch.setattr(repo, method, lambda _group: None)
    send("活动后的第二句", user="waiting-newbie")
    send("再说一句", user="waiting-newbie")
    with factory() as session:
        assert session.get(NewcomerWelcome, "waiting-newbie") is not None
        notices = list(session.scalars(select(OutboundRecord.text).where(
            OutboundRecord.inbound_message_id.is_(None))))
        assert len([text for text in notices if "155" in text]) == 1


def test_welcome_respects_configured_group_scope(challenge):
    repo, service, factory, group, now, send = challenge
    with factory.begin() as session:
        newcomer.save_settings(session, {"group_ids": [str(uuid4())]}, actor="test", at=now,
                               expected_version=1)
    send("你好", user="outside-scope")
    with factory() as session:
        assert session.get(NewcomerWelcome, "outside-scope") is None


def test_deferred_system_welcome_is_delivered_without_another_user_message(challenge, monkeypatch):
    from dzmm_bot.core.newcomer_integration import flush_welcomes
    from dzmm_bot.core.newcomer_models import NewcomerPendingWelcome
    repo, service, factory, group, now, send = challenge
    monkeypatch.setattr(repo, 'active_random_event_state', lambda _: 'signup')
    send('静默新人 加入了群聊', user='system', content_type='system',
         metadata={'referral': {'newcomer': '静默新人', 'newcomer_id': 'quiet'}})
    with factory() as session:
        assert session.get(NewcomerPendingWelcome, 'quiet') is not None
    monkeypatch.setattr(repo, 'active_random_event_state', lambda _: None)
    flush_welcomes(repo, now + timedelta(minutes=10))
    flush_welcomes(repo, now + timedelta(minutes=11))
    with factory() as session:
        assert session.get(NewcomerPendingWelcome, 'quiet') is None
        assert session.get(NewcomerWelcome, 'quiet') is not None
        assert len(list(session.scalars(select(OutboundRecord.id).where(
            OutboundRecord.inbound_message_id.is_(None), OutboundRecord.text.contains('155'))))) == 1
