from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from dzmm_bot.core.app import create_app
from dzmm_bot.core.bot_accounts import BOT_PLATFORM_IDS
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import (
    BalanceTransactionRecord,
    Base,
    DailyCheckinRecord,
    DepartmentAllowanceRecord,
    GameParticipationRecord,
    GroupChatRecord,
    HideAndSeekGameRecord,
    InboundRecord,
    IntegrationGameRoundRecord,
    OutboundRecord,
    RandomEventDetailRecord,
    RandomEventParticipantRecord,
    RandomEventRecord,
    RandomEventScheduleRecord,
    ReferralRecord,
    WorkerInstanceRecord,
)


def test_report_deduplicates_people_and_respects_group_and_local_day():
    now = datetime(2026, 11, 24, 2, tzinfo=UTC)
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repository = CoreRepository(factory)
    alice, _ = repository.create_user("alice", "员工甲", now, 0)
    bob, _ = repository.create_user("bob", "员工乙", now - timedelta(days=10), 0)
    test_user, _ = repository.create_user("test-user", "员工丙", now - timedelta(days=10), 0)
    bot_id = next(iter(BOT_PLATFORM_IDS))
    repository.create_user(bot_id, "机器人", now, 0)
    with factory.begin() as session:
        def group(name, room):
            record = GroupChatRecord(
                name=name, chatroom_id=room, listening_enabled=True, games_enabled=True,
                random_events_enabled=True, announcements_enabled=True, created_at=now, updated_at=now,
            )
            session.add(record)
            session.flush()
            return record

        first = group("公司群", "main")
        second = group("茶水间", "second")
        test_group = group("测试群", "test")
        schedule = RandomEventScheduleRecord(group_chat_id=first.id, event_date=now.date(), scheduled_at=now)
        session.add(schedule)
        session.flush()
        event = RandomEventRecord(
            group_chat_id=first.id, schedule_id=schedule.id, state="in_progress",
            scene_name="场景", signup_text="报名", formal_opening_text="开始",
            reward=3, target_rounds=15, signup_deadline=now, started_at=now,
        )
        session.add(event)
        session.flush()
        for index, (target, sender, content, kind, occurred_at) in enumerate([
            (first, "alice", "昨天", "text", datetime(2026, 11, 23, 15, 59, tzinfo=UTC)),
            (first, "alice", "今天", "text", datetime(2026, 11, 23, 16, 0, tzinfo=UTC)),
            (second, "alice", "跨群", "text", now),
            (first, "bob", "　／打卡", "text", now),
            (first, "bob", "加入了群聊", "system", now),
            (first, bot_id, "机器人发言", "text", now),
            (test_group, test_user.platform_id, "测试发言", "text", now),
        ]):
            session.add(InboundRecord(
                platform_message_id=f"m-{index}", sender_platform_id=sender,
                content=content, content_type=kind, chatroom_id=target.chatroom_id,
                group_chat_id=target.id, received_at=occurred_at, created_at=occurred_at,
            ))
        session.add_all([
            DailyCheckinRecord(user_id=alice.id, checkin_date=now.date(), checked_in_at=now),
            GameParticipationRecord(game_type="liar_dice", game_id=uuid4(), user_id=alice.id,
                                    group_chat_id=first.id, completed_at=now),
            HideAndSeekGameRecord(
                user_id=alice.id, group_chat_id=first.id, play_date=now.date(), state="won",
                candidates=["地点"], selected_number=1, entry_fee=2, win_reward=4,
                choice_deadline=now, created_at=now, finished_at=now,
            ),
            IntegrationGameRoundRecord(game_id="partner", round_id="1", user_id=bob.id,
                                       completed_at=now),
            ReferralRecord(chatroom_id="main", platform_message_id="join-1", newcomer_platform_id="new",
                           newcomer_name="新人", inviter_name="员工甲", inviter_user_id=alice.id,
                           amount=3, joined_at=now, created_at=now),
            ReferralRecord(chatroom_id="main", platform_message_id="join-2", newcomer_name="新人乙",
                           inviter_name="未知昵称", joined_at=now, created_at=now),
            RandomEventParticipantRecord(event_id=event.id, user_id=alice.id, role="角色",
                                         rounds=15, joined_at=now, rewarded_at=now),
            RandomEventParticipantRecord(event_id=event.id, user_id=bob.id, role="角色",
                                         rounds=15, joined_at=now),
            RandomEventDetailRecord(event_id=event.id, user_id=alice.id, display_name="员工甲",
                                    content="有效对话", occurred_at=now, position=1),
            DepartmentAllowanceRecord(user_id=alice.id, allow_date=now.date(), kind="dept_referral",
                                      amount=3, created_at=now),
            BalanceTransactionRecord(user_id=alice.id, amount=5, source="checkin", occurred_at=now),
            BalanceTransactionRecord(user_id=alice.id, amount=-2, source="shop", occurred_at=now),
            BalanceTransactionRecord(user_id=bob.id, amount=8, source="random_event_tip_in", occurred_at=now),
            OutboundRecord(group_chat_id=first.id, text="待发", created_at=now - timedelta(seconds=40), updated_at=now),
            WorkerInstanceRecord(worker_id="browser", login_state="ready", recorded_at=now - timedelta(seconds=2)),
        ])
    client = TestClient(create_app(repository, "token", clock=lambda: now))
    headers = {"X-Core-Token": "token"}
    endpoint = "/internal/reports/operations"
    assert client.get(endpoint).status_code == 401
    response = client.get(endpoint, headers=headers)
    assert response.status_code == 200
    report = response.json()
    assert len(report["days"]) == 30
    yesterday, today = report["days"][-2:]
    assert yesterday["date"] == "2026-11-23" and yesterday["active"] == 1
    assert today["date"] == "2026-11-24"
    assert (today["active"], today["chat"], today["checkins"], today["games"]) == (2, 1, 1, 2)
    assert (today["new_employees"], today["linked_joins"], today["attributed"], today["referral_coins"]) == (1, 2, 1, 3)
    assert (today["events"], today["event_signups"], today["event_qualified"], today["event_completions"]) == (1, 2, 2, 1)
    assert (today["issued"], today["recovered"], today["other_in"]) == (5, 2, 8)
    assert report["health"]["oldest_wait_seconds"] == 40
    assert report["health"]["heartbeat_age_seconds"] == 2
    assert {row["unit"] for row in report["games"]} == {"局", "轮"}
    assert sum(row["completed"] for row in report["games"] if row["unit"] == "局") == 2
    assert report["referral_coverage_gap"] is True

    selected = client.get(endpoint, headers=headers, params={"days": 7, "group_chat_id": str(first.id)})
    assert selected.status_code == 200
    result = selected.json()
    assert len(result["days"]) == 7
    today = result["days"][-1]
    assert (today["active"], today["chat"], today["games"], today["linked_joins"]) == (1, 1, 1, 2)
    assert today["checkins"] is None and today["issued"] is None
    assert client.get(endpoint, headers=headers, params={"group_chat_id": str(uuid4())}).status_code == 404
