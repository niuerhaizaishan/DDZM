from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from dzmm_bot.runtime.contracts import InboundMessage
from dzmm_bot.core.company_lottery import BEIJING, Ticket
from dzmm_bot.core.schema import (
    AIActivityEventRecord,
    DirectChatRecord,
    GroupChatRecord,
    MemoryAssessmentGameRecord,
    MemoryAssessmentParticipantRecord,
    NumberBombGameRecord,
    NumberBombMemberRecord,
    NumberBombRoundPlayerRecord,
    NumberBombRoundRecord,
    OutboundRecord,
    PRIMARY_GROUP_CHAT_ID,
    RandomEventRecord,
    RandomEventScheduleRecord,
    RandomEventSubmissionRecord,
    TexasHoldemGameRecord,
    TexasHoldemPlayerRecord,
    UserRecord,
    WorkerCommandRecord,
)


NOW = datetime(2026, 8, 4, 12, 0, tzinfo=UTC)


@dataclass
class AppContext:
    client: TestClient
    repository: object
    engine: object
    session_factory: object


@pytest.fixture
def app_context():
    from dzmm_bot.core.app import create_app
    from dzmm_bot.core.repository import CoreRepository
    from dzmm_bot.core.schema import Base

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(engine, expire_on_commit=False)
    repository = CoreRepository(session_factory)
    from dzmm_bot.core.schema import RankRecord

    repository.list_ranks()
    with session_factory.begin() as session:
        session.scalar(
            select(RankRecord).where(RankRecord.sort_order == 1)
        ).multiplayer_game_limit = 999
    app = create_app(repository, "test-core-token", clock=lambda: NOW)
    return AppContext(TestClient(app), repository, engine, session_factory)


@pytest.fixture
def client(app_context):
    return app_context.client


@pytest.fixture
def headers():
    return {"X-Core-Token": "test-core-token"}


@pytest.fixture
def payload():
    return {
        "platform_message_id": "platform-1",
        "sender_platform_id": "sender-1",
        "content": "hello",
        "received_at": NOW.isoformat(),
    }


def test_internal_inbound_rejects_missing_core_token(client, payload):
    assert client.post("/internal/inbound", json=payload).status_code == 401


def test_integration_game_round_uses_department_step_and_deduplicates(app_context, headers):
    repository = app_context.repository
    repository.create_user("player", "小游戏玩家", NOW, 0)
    department = repository.create_department("第三方小游戏部", "", allowance_kind="game")
    with app_context.session_factory.begin() as session:
        session.scalar(select(UserRecord).where(UserRecord.platform_id == "player")).department_id = department.id
    client = app_context.client
    endpoint = "/internal/integration/games/rounds"
    body = {"platform_id": "player", "game_id": "external-game", "round_id": "round-1"}
    assert client.post(endpoint, json=body).status_code == 401
    assert client.post(endpoint, headers=headers, json={**body, "round_id": " "}).status_code == 422
    assert client.post(endpoint, headers=headers, json={**body, "platform_id": "missing"}).status_code == 404

    for round_number in range(1, 6):
        payload = {**body, "round_id": f"round-{round_number}"}
        response = client.post(endpoint, headers=headers, json=payload)
        assert response.status_code == 200
        assert response.json()["allowance_amount"] == int(round_number == 5)
        assert client.post(endpoint, headers=headers, json=payload).json() == response.json()
    assert repository.find_user("player").balance == 1
    assert repository.integration_record_game_round(
        "player", "external-game", "round-5", NOW + timedelta(days=2)
    ) == response.json()
    assert repository.find_user("player").balance == 1


def test_custom_command_core_api_lifecycle(client, headers):
    body = {
        "command": "/公告", "description": "群内公告", "enabled": True,
        "reply_type": "text", "content": "今天开会", "upload_task_id": None,
    }
    assert client.post("/internal/game/custom-commands", json=body).status_code == 401
    created = client.post("/internal/game/custom-commands", headers=headers, json=body)
    assert created.status_code == 201
    assert (created.json()["is_custom"], created.json()["reply_value"]) == (
        True, "今天开会"
    )
    listed = client.get("/internal/game/commands", headers=headers).json()
    assert next(row for row in listed if row["command"] == "/公告")["templates"] == []
    assert next(row for row in listed if row["command"] == "/打卡")["is_custom"] is False
    updated = client.put(
        "/internal/game/custom-commands", headers=headers,
        json={**body, "old_command": "/公告", "command": "/通知", "content": "明天开会"},
    )
    assert updated.status_code == 200
    assert updated.json()["command"] == "/通知"
    assert updated.json()["reply_value"] == "明天开会"
    assert client.request(
        "DELETE", "/internal/game/custom-commands", headers=headers,
        json={"old_command": "/通知"},
    ).status_code == 200
    assert all(
        row["command"] != "/通知"
        for row in client.get("/internal/game/commands", headers=headers).json()
    )


@pytest.mark.parametrize(
    "command",
    [
        "/暗网", "/me", "/第3场", "/选择", "/确认优选投稿",
        "/确认广告位", "/赛季称号", "/修改赛季称号",
    ],
)
def test_custom_command_core_api_rejects_reserved_aliases(client, headers, command):
    response = client.post(
        "/internal/game/custom-commands", headers=headers,
        json={
            "command": command, "description": "冲突", "enabled": True,
            "reply_type": "text", "content": "正文",
        },
    )
    assert response.status_code == 422


def test_custom_command_core_api_rejects_rename_to_workflow_command(client, headers):
    original = {
        "command": "/公告", "description": "公告", "enabled": True,
        "reply_type": "text", "content": "今天开会",
    }
    assert client.post(
        "/internal/game/custom-commands", headers=headers, json=original,
    ).status_code == 201
    renamed = client.put(
        "/internal/game/custom-commands", headers=headers,
        json={**original, "old_command": "/公告", "command": "/选择"},
    )
    assert renamed.status_code == 422
    assert any(
        row["command"] == "/公告"
        for row in client.get("/internal/game/commands", headers=headers).json()
    )


def test_custom_command_core_api_rejects_bad_share_and_builtin_delete(client, headers):
    bad_share = client.post(
        "/internal/game/custom-commands", headers=headers,
        json={
            "command": "/进群", "description": "入口", "enabled": True,
            "reply_type": "group_invite",
            "content": "https://www.ivorune.xyz/chat?c=group-main",
        },
    )
    assert bad_share.status_code == 422
    bad_game = client.post(
        "/internal/game/custom-commands", headers=headers,
        json={
            "command": "/游戏", "description": "游戏入口", "enabled": True,
            "reply_type": "character",
            "content": "https://example.com/chat?card=3799452",
        },
    )
    assert bad_game.status_code == 422
    assert client.request(
        "DELETE", "/internal/game/custom-commands", headers=headers,
        json={"old_command": "/打卡"},
    ).status_code == 404


@pytest.mark.parametrize(
    "game_url",
    [
        "https://www.aikda.com/chat?card=3799452",
        "https://www.aikda.com/character/3799452",
    ],
)
def test_custom_command_core_api_normalizes_aikda_game_card_url(
    client, headers, game_url
):
    created = client.post(
        "/internal/game/custom-commands", headers=headers,
        json={
            "command": "/游戏", "description": "游戏入口", "enabled": True,
            "reply_type": "character",
            "content": game_url,
        },
    )

    assert created.status_code == 201
    assert created.json()["reply_type"] == "character"
    assert created.json()["reply_value"] == "3799452"


def test_custom_command_image_internal_upload_lifecycle(client, headers, app_context):
    created = client.post(
        "/internal/game/custom-command-images", headers=headers,
        json={"temp_path": "/tmp/custom.png", "original_filename": "custom.png",
              "mime_type": "image/png", "now": NOW.isoformat()},
    )
    assert created.status_code == 201
    task_id = created.json()["id"]
    claim = client.post(
        "/internal/custom-command-images/claim", headers=headers,
        json={"worker_id": "worker-a", "now": NOW.isoformat(), "lease_seconds": 30},
    ).json()
    assert (claim["id"], claim["temp_path"]) == (task_id, "/tmp/custom.png")
    invalid = client.post(
        f"/internal/custom-command-images/{task_id}/completed", headers=headers,
        json={"worker_id": "worker-a", "lease_token": str(UUID(int=99)),
              "result_url": "https://cdn.example.com/custom.png", "now": NOW.isoformat()},
    )
    assert invalid.json() == {"accepted": False}
    completed = client.post(
        f"/internal/custom-command-images/{task_id}/completed", headers=headers,
        json={"worker_id": "worker-a", "lease_token": claim["lease_token"],
              "result_url": "https://cdn.example.com/custom.png", "now": NOW.isoformat()},
    )
    assert completed.json() == {"accepted": True}
    assert client.get(
        f"/internal/custom-command-images/{task_id}", headers=headers
    ).json()["result_url"] == "https://cdn.example.com/custom.png"
    cleanup = client.post(
        "/internal/custom-command-image-cleanups/claim", headers=headers,
        json={"worker_id": "worker-a", "now": (NOW + timedelta(seconds=1)).isoformat(),
              "lease_seconds": 30},
    ).json()
    assert cleanup["temp_path"] == "/tmp/custom.png"
    assert client.post(
        f"/internal/custom-command-image-cleanups/{task_id}/completed", headers=headers,
        json={"worker_id": "worker-a", "lease_token": cleanup["lease_token"],
              "now": (NOW + timedelta(seconds=2)).isoformat()},
    ).json() == {"accepted": True}
    assert app_context.repository.get_custom_command_image_upload(task_id).temp_path == ""


def test_internal_inbound_is_idempotent(client, headers, payload):
    first = client.post("/internal/inbound", headers=headers, json=payload)
    second = client.post("/internal/inbound", headers=headers, json=payload)

    assert first.status_code == 200
    assert first.json()["accepted"] is True
    assert second.status_code == 200
    assert second.json()["accepted"] is False
    assert second.json()["message_id"] == first.json()["message_id"]


def test_internal_inbound_preserves_system_referral_metadata(
    app_context, client, headers
):
    """Fails if the /internal/inbound endpoint drops system referral metadata."""
    response = client.post(
        "/internal/inbound",
        headers=headers,
        json={
            "platform_message_id": "system-join-1",
            "sender_platform_id": "platform-system",
            "content": "小小糯 通过 甲 的链接加入了群聊",
            "received_at": NOW.isoformat(),
            "source_type": "group",
            "chatroom_id": "chatroom-main",
            "content_type": "system",
            "metadata": {
                "referral": {
                    "newcomer": "小小糯",
                    "inviter": "甲",
                    "newcomer_id": "platform-newcomer",
                    "inviter_id": "platform-inviter",
                }
            },
        },
    )

    assert response.status_code == 200
    assert response.json()["accepted"] is True

    from dzmm_bot.core.schema import ReferralRecord

    with app_context.session_factory() as session:
        row = session.scalar(
            select(ReferralRecord).where(
                ReferralRecord.platform_message_id == "system-join-1"
            )
        )
    assert row is not None
    assert row.newcomer_name == "小小糯"
    assert row.newcomer_platform_id == "platform-newcomer"
    assert row.inviter_platform_id == "platform-inviter"
    assert row.amount == 0  # 邀请人平台 uid 未注册员工：留痕不发币


def test_game_users_expose_platform_nickname(app_context, headers):
    app_context.repository.create_user("nickname-api", "公司名称", NOW, 0)
    app_context.repository.complete_platform_nickname_refresh(
        "nickname-api", "平台昵称", NOW
    )

    response = app_context.client.get("/internal/game/users", headers=headers)

    assert response.status_code == 200
    assert response.json()["items"][0]["platform_nickname"] == "平台昵称"


def test_platform_nickname_refresh_internal_endpoints(app_context, headers):
    app_context.repository.create_user("nickname-worker", "公司名称", NOW, 0)
    app_context.repository.accept_inbound(
        InboundMessage(
            "nickname-worker-message", "nickname-worker", "你好", NOW,
            source_type="group", chatroom_id="nickname-worker-room",
        )
    )

    claimed = app_context.client.post(
        "/internal/platform-nickname-refreshes/claim",
        headers=headers, json={"now": NOW.isoformat()},
    )

    assert claimed.status_code == 200
    assert claimed.json() == {
        "platform_id": "nickname-worker", "chatroom_id": "nickname-worker-room",
    }
    completed = app_context.client.post(
        "/internal/platform-nickname-refreshes/nickname-worker/completed",
        headers=headers,
        json={"nickname": "平台昵称", "now": NOW.isoformat()},
    )
    assert completed.json() == {"accepted": True}


def test_group_performance_switch_round_trip(app_context, headers) -> None:
    app_context.repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=primary-room", NOW
    )
    created = app_context.client.post(
        "/internal/group-chats",
        headers=headers,
        json={
            "name": "公演群",
            "chat_url": "https://www.aikda.com/chat?c=performance-room",
            "listening_enabled": True,
            "games_enabled": True,
            "random_events_enabled": True,
            "announcements_enabled": True,
            "performances_enabled": True,
            "now": NOW.isoformat(),
        },
    )
    assert created.status_code == 201
    assert created.json()["performances_enabled"] is True

    updated = app_context.client.patch(
        f"/internal/group-chats/{created.json()['id']}",
        headers=headers,
        json={"performances_enabled": False, "now": NOW.isoformat()},
    )

    assert updated.status_code == 200
    assert updated.json()["performances_enabled"] is False


def test_performance_core_api_lists_approves_and_configures(app_context, headers) -> None:
    repository = app_context.repository
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=performance-api", NOW
    )
    with app_context.session_factory.begin() as session:
        session.get(GroupChatRecord, group.id).performances_enabled = True
    repository.create_user("performance-owner", "公演发起人", NOW, 100)
    repository.create_user("performance-actor", "公演演员", NOW, 100)
    repository.upsert_direct_chats(
        [("performance-owner", "direct-performance-owner")], NOW
    )
    repository.begin_performance_draft("performance-owner", group.id, NOW)
    for value in (
        "夜航",
        "公演介绍",
        (NOW + timedelta(days=1)).strftime("%Y/%m/%d-%H:%M:%S"),
        "公演演员",
        "/跳过",
        "/确认",
    ):
        submitted = repository.consume_performance_draft_input(
            "performance-owner", UUID(int=len(value)), NOW, text=value
        )
    reservation_id = submitted.reservation.id

    listed = app_context.client.get(
        "/internal/game/performances?state=pending_review", headers=headers
    )
    approved = app_context.client.post(
        f"/internal/game/performances/{reservation_id}/approve",
        headers=headers,
        json={"actor": "admin:test", "now": NOW.isoformat()},
    )
    settings = app_context.client.patch(
        "/internal/game/performances/settings",
        headers=headers,
        json={"maximum_duration_minutes": 480},
    )
    stage_time = NOW + timedelta(days=1)
    repository.run_performance_jobs(stage_time)
    received = app_context.client.post(
        "/internal/inbound",
        headers=headers,
        json={
            "platform_message_id": "performance-history-image",
            "sender_platform_id": "performance-actor",
            "content": "谢幕舞台",
            "received_at": stage_time.isoformat(),
            "chatroom_id": group.chatroom_id,
            "content_type": "image",
            "image_url": "https://cdn.example/curtain.png",
            "image_alt": "谢幕",
            "image_width": 800,
            "image_height": 600,
        },
    )
    history = app_context.client.get(
        f"/internal/game/performances/{reservation_id}/messages?page=1&page_size=20",
        headers=headers,
    )

    assert listed.status_code == 200
    assert listed.json()[0]["title"] == "夜航"
    assert approved.status_code == 200
    assert approved.json()["state"] == "approved"
    assert settings.status_code == 200
    assert settings.json()["maximum_duration_minutes"] == 480
    assert received.status_code == 200
    assert history.status_code == 200
    assert history.json()["title"] == "夜航"
    assert history.json()["total"] == 1
    assert history.json()["items"][0]["display_name"] == "公演演员"
    assert history.json()["items"][0]["content_type"] == "image"
    assert history.json()["items"][0]["image_url"].endswith("/curtain.png")


def test_direct_chat_sync_persists_discovered_room(app_context, headers):
    response = app_context.client.post(
        "/internal/direct-chats/sync",
        headers=headers,
        json={
            "rooms": [{"platform_user_id": "employee-1", "chatroom_id": "direct-1"}],
            "now": NOW.isoformat(),
        },
    )

    assert response.status_code == 200
    with app_context.session_factory() as session:
        record = session.scalar(select(DirectChatRecord))
    assert record is not None
    assert (record.platform_user_id, record.chatroom_id) == ("employee-1", "direct-1")


def test_disabled_group_cannot_overwrite_or_receive_private_messages(app_context, headers):
    repository = app_context.repository
    repository.bootstrap_primary_group("https://www.aikda.com/chat?c=main-group", NOW)
    group = repository.create_group_chat(
        "暂停监听的群", "https://www.aikda.com/chat?c=disabled-group",
        False, False, False, False, NOW,
    )
    repository.upsert_direct_chats([("employee-1", "direct-1")], NOW)
    response = app_context.client.post(
        "/internal/direct-chats/sync", headers=headers,
        json={"rooms": [{"platform_user_id": "employee-1", "chatroom_id": "disabled-group"}],
              "now": NOW.isoformat()},
    )
    assert response.status_code == 200
    assert repository.direct_chat_destination("employee-1") == "direct-1"

    response = app_context.client.post(
        "/internal/inbound", headers=headers,
        json={"platform_message_id": "misclassified", "sender_platform_id": "employee-1",
              "content": "/余额", "source_type": "direct",
              "chatroom_id": "disabled-group", "received_at": NOW.isoformat()},
    )
    assert response.status_code == 200
    assert response.json()["accepted"] is False

    with app_context.session_factory.begin() as session:
        session.scalar(select(DirectChatRecord)).chatroom_id = "disabled-group"
    assert repository.direct_chat_destination("employee-1") is None
    repository.enqueue_system_outbound(
        "private", destination_chatroom_id="disabled-group", delivery_kind="direct",
    )
    public = repository.enqueue_system_outbound(
        "public", group_chat_id=group.id, destination_chatroom_id="disabled-group",
    )
    assert repository.claim_outbound("worker", NOW, 30).id == public.id
    assert repository.claim_outbound("worker", NOW, 30) is None


def test_direct_inbound_rooms_exclude_inactive_discovered_direct_chats(
    app_context, headers
):
    app_context.repository.upsert_direct_chats(
        [("employee-1", "direct-1"), ("employee-2", "direct-2")], NOW
    )

    response = app_context.client.get(
        "/internal/direct-inbound/rooms", headers=headers
    )

    assert response.status_code == 200
    assert response.json() == {"chatroom_ids": []}


def test_random_event_submission_review_api_lists_and_approves(app_context, headers):
    repository = app_context.repository
    repository.create_user("submitter", "投稿人", NOW, 0)
    repository.upsert_direct_chats([("submitter", "direct-submitter")], NOW)
    draft = repository.start_random_event_submission("submitter", NOW).submission
    repository.replace_random_event_submission_content(
        draft.id,
        {
            "scene_name": "夜班文件失踪案",
            "signup_text": "夜班文件不见了，快来报名。",
            "participant_count": 2,
            "roles": [
                {"role": "调查员", "capacity": 1},
                {"role": "嫌疑人", "capacity": 1},
            ],
            "events": [{"name": "现场", "opening_text": "{调查员}开始排查。"}],
        },
        "preview",
        NOW,
    )
    pending = repository.confirm_random_event_submission("submitter", NOW)

    listed = app_context.client.get(
        "/internal/random-event-submissions?status=pending&page=1&page_size=20",
        headers=headers,
    )
    assert listed.status_code == 200
    assert listed.json()["items"][0]["employee_number"] == "#0001"
    assert listed.json()["items"][0]["content"]["scene_name"] == "夜班文件失踪案"

    approved = app_context.client.post(
        f"/internal/random-event-submissions/{pending.id}/approve",
        headers=headers,
        json={"reviewer": "管理员甲", "now": NOW.isoformat()},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["scene_id"] is not None


def test_direct_inbound_rooms_only_include_number_bomb_players_awaiting_a_number(
    app_context, headers
):
    with app_context.session_factory.begin() as session:
        user = UserRecord(
            platform_id="employee-1",
            display_name="员工一",
            employee_number=99,
            balance=0,
            joined_at=NOW,
        )
        game = NumberBombGameRecord(
            active_key="global",
            state="collecting",
            target_player_count=3,
            round_number=1,
            attempt_number=1,
            last_activity_at=NOW,
            created_at=NOW,
            started_at=NOW,
        )
        session.add_all([user, game])
        session.flush()
        round_record = NumberBombRoundRecord(
            game_id=game.id,
            round_number=1,
            attempt_number=1,
            punishment_type="truth",
            state="collecting",
            player_count=1,
            created_at=NOW,
        )
        session.add_all([
            DirectChatRecord(
                platform_user_id="employee-1",
                chatroom_id="direct-1",
                discovered_at=NOW,
            ),
            NumberBombMemberRecord(
                game_id=game.id,
                user_id=user.id,
                roster_order=1,
                state="current",
                queued_at=NOW,
            ),
            round_record,
        ])
        session.flush()
        session.add(NumberBombRoundPlayerRecord(
            round_id=round_record.id,
            user_id=user.id,
            display_order=1,
        ))

    response = app_context.client.get(
        "/internal/direct-inbound/rooms", headers=headers
    )
    assert response.json() == {"chatroom_ids": ["direct-1"]}

    with app_context.session_factory.begin() as session:
        session.query(NumberBombRoundPlayerRecord).update({"submitted_number": 42})
    assert app_context.client.get(
        "/internal/direct-inbound/rooms", headers=headers
    ).json() == {"chatroom_ids": []}


def test_direct_inbound_rooms_include_active_submission_and_texas_player(
    app_context, headers
):
    with app_context.session_factory.begin() as session:
        submitter = UserRecord(
            platform_id="submitter",
            display_name="投稿人",
            employee_number=98,
            balance=0,
            joined_at=NOW,
        )
        player = UserRecord(
            platform_id="texas-player",
            display_name="牌手",
            employee_number=99,
            balance=100,
            joined_at=NOW,
        )
        session.add_all([submitter, player])
        session.flush()
        game = TexasHoldemGameRecord(
            creator_user_id=player.id,
            state="preflop",
            active_key="global",
            buy_in=20,
            signup_deadline=NOW,
            created_at=NOW,
        )
        session.add(game)
        session.flush()
        session.add_all([
            DirectChatRecord(
                platform_user_id="submitter",
                chatroom_id="direct-submitter",
                discovered_at=NOW,
            ),
            DirectChatRecord(
                platform_user_id="texas-player",
                chatroom_id="direct-player",
                discovered_at=NOW,
            ),
            RandomEventSubmissionRecord(
                number=1,
                user_id=submitter.id,
                status="draft",
                current_step="scene_name",
                content={},
                created_at=NOW,
                updated_at=NOW,
                last_activity_at=NOW,
            ),
            TexasHoldemPlayerRecord(
                game_id=game.id,
                user_id=player.id,
                seat_number=1,
                original_buy_in=20,
                stack=20,
                state="active",
                joined_at=NOW,
            ),
        ])

    assert app_context.client.get(
        "/internal/direct-inbound/rooms", headers=headers
    ).json() == {"chatroom_ids": ["direct-player", "direct-submitter"]}

    with app_context.session_factory.begin() as session:
        session.query(RandomEventSubmissionRecord).update({"status": "pending"})
        session.query(TexasHoldemGameRecord).update(
            {"state": "settled", "active_key": None}
        )
    assert app_context.client.get(
        "/internal/direct-inbound/rooms", headers=headers
    ).json() == {"chatroom_ids": []}


def test_number_bomb_settings_core_api_validates_bounds(client, headers):
    assert client.get(
        "/internal/game/number-bomb/settings"
    ).status_code == 401
    initial = client.get(
        "/internal/game/number-bomb/settings", headers=headers
    )
    assert initial.json() == {
        "enabled": True,
        "signup_timeout_minutes": 2,
        "reminder_interval_seconds": 15,
    }
    response = client.patch(
        "/internal/game/number-bomb/settings",
        headers=headers,
        json={
            "enabled": False,
            "signup_timeout_minutes": 60,
            "reminder_interval_seconds": 300,
        },
    )
    assert response.json() == {
        "enabled": False,
        "signup_timeout_minutes": 60,
        "reminder_interval_seconds": 300,
    }
    for payload in (
        {"enabled": True, "signup_timeout_minutes": 0, "reminder_interval_seconds": 15},
        {"enabled": True, "signup_timeout_minutes": 61, "reminder_interval_seconds": 15},
        {"enabled": True, "signup_timeout_minutes": 2, "reminder_interval_seconds": 4},
        {"enabled": True, "signup_timeout_minutes": 2, "reminder_interval_seconds": 301},
    ):
        assert client.patch(
            "/internal/game/number-bomb/settings",
            headers=headers,
            json=payload,
        ).status_code == 422


def test_texas_holdem_settings_core_api_round_trip_and_validates_ranges(client, headers):
    assert client.get("/internal/game/texas-holdem/settings").status_code == 401
    initial = client.get(
        "/internal/game/texas-holdem/settings", headers=headers
    )
    assert initial.json() == {
        "enabled": True,
        "minimum_players": 2,
        "maximum_players": 9,
        "minimum_buy_in": 20,
        "maximum_buy_in": 200,
        "daily_start_limit": 1,
        "signup_timeout_seconds": 120,
        "action_timeout_seconds": 120,
        "small_blind_percent": 5,
        "big_blind_percent": 10,
        "rake_percent": 13,
        "brawl_minimum_buy_in": 1,
        "brawl_maximum_buy_in": 100,
        "brawl_daily_start_limit": 1,
        "brawl_blind_increase_hands": 3,
        "deathmatch_maximum_buy_in": 100,
        "deathmatch_blind_increase_hands": 3,
        "deathmatch_daily_start_limit": 1,
        "brawl_max_hands": 20,
        "brawl_small_blind_percent": 5,
        "brawl_big_blind_percent": 10,
        "brawl_action_timeout_seconds": 60,
        "brawl_timeout_kick_threshold": 3,
        "brawl_exit_penalty_percent": 50,

    }
    payload = {
        "enabled": False,
        "minimum_players": 3,
        "maximum_players": 8,
        "minimum_buy_in": 30,
        "maximum_buy_in": 300,
        "daily_start_limit": 2,
        "signup_timeout_seconds": 180,
        "action_timeout_seconds": 90,
        "small_blind_percent": 4,
        "big_blind_percent": 8,
        "rake_percent": 35,
    }
    assert client.patch(
        "/internal/game/texas-holdem/settings", headers=headers, json=payload
    ).json() == {**initial.json(), **payload}
    invalid = {**payload, "minimum_players": 9, "maximum_players": 2}
    assert client.patch(
        "/internal/game/texas-holdem/settings", headers=headers, json=invalid
    ).status_code == 422


@pytest.mark.parametrize("rake_percent", [False, True])
def test_texas_holdem_settings_core_api_rejects_boolean_rake_percent(
    client, headers, rake_percent
):
    payload = client.get(
        "/internal/game/texas-holdem/settings", headers=headers
    ).json()
    payload["rake_percent"] = rake_percent

    assert client.patch(
        "/internal/game/texas-holdem/settings", headers=headers, json=payload
    ).status_code == 422





@pytest.mark.parametrize("field,value", [("brawl_minimum_buy_in", True),
    ("brawl_minimum_buy_in", 201), ("brawl_maximum_buy_in", 0),
    ("brawl_daily_start_limit", 101), ("brawl_blind_increase_hands", 0)])
def test_core_brawl_settings_validate_and_preserve_legacy_fields(client, headers, field, value):
    initial = client.get("/internal/game/texas-holdem/settings", headers=headers).json()
    invalid = client.patch("/internal/game/texas-holdem/settings", headers=headers, json={**initial, field: value})
    assert invalid.status_code == 422
    updated = {**initial, "brawl_minimum_buy_in": 80, "brawl_daily_start_limit": 7}
    assert client.patch("/internal/game/texas-holdem/settings", headers=headers, json=updated).json() == updated
    legacy = {key: val for key, val in initial.items() if not key.startswith("brawl_")}
    result = client.patch("/internal/game/texas-holdem/settings", headers=headers, json=legacy)
    assert result.status_code == 200
    assert result.json()["brawl_minimum_buy_in"] == 80 and result.json()["brawl_daily_start_limit"] == 7


@pytest.mark.parametrize("mode", ["brawl","deathmatch"])
def test_core_brawl_public_summary_exposes_progress_without_cards(app_context, headers, mode):
    repo = app_context.repository
    repo.bootstrap_primary_group("https://example.com/chat?c=brawl-api", NOW)
    for platform in ("brawl-api-1", "brawl-api-2", "brawl-api-3"):
        repo.create_user(platform, platform, NOW, 500)
    repo.upsert_direct_chats([(f"brawl-api-{i}", f"direct-brawl-api-{i}") for i in range(1, 4)], NOW)
    repo.start_texas_holdem_signup("brawl-api-1", 100, NOW, mode=mode)
    for i in (2, 3):
        repo.join_texas_holdem(f"brawl-api-{i}", NOW)
    repo.start_texas_holdem_hand("brawl-api-1", NOW)
    repo.leave_texas_holdem("brawl-api-3", NOW)
    response = app_context.client.get("/internal/gameplay/current", headers=headers)
    assert response.status_code == 200
    item = next(item for item in response.json()["items"] if item["game_type"] == "texas_holdem")
    assert item["mode"] == mode and item["hand_number"] == 1 and item["forfeit_pool"] > 0
    assert (item["small_blind"],item["big_blind"],item["brawl_max_hands"]) == (5,10,20)
    assert all("consecutive_timeouts" in p for p in item["participants"])
    assert {p["state"] for p in item["participants"]} == {"active", "withdrawn"}
    assert "hole_cards" not in response.text and '"deck"' not in response.text


def test_club_game_economy_settings_core_api_round_trip(client, headers):
    assert client.get(
        "/internal/game/club/economy-settings"
    ).status_code == 401
    initial = client.get(
        "/internal/game/club/economy-settings", headers=headers
    )
    assert initial.status_code == 200
    assert initial.json() == {
        "items": [
            {"game": game, "coin_stakes": [5, 10, 20], "rake_percent": 13 if game in {"texas", "blackjack"} else 20}
            for game in (
                "mahjong",
                "chess",
                "doudizhu",
                "drawguess",
                "texas",
                "zhajinhua",
                "blackjack",
                "niuniu",
            )
        ]
    }

    changed = client.patch(
        "/internal/game/club/economy-settings",
        headers=headers,
        json={
            "game": "texas",
            "coin_stakes": [10, 50, 100],
            "rake_percent": 35,
        },
    )
    assert changed.json() == {
        "game": "texas",
        "coin_stakes": [10, 50, 100],
        "rake_percent": 35,
    }
    assert client.get(
        "/internal/game/texas-holdem/settings", headers=headers
    ).json()["rake_percent"] == 35

    for coin_stakes in (
        [], [5, 5], [20, 10], [0, 10], [5, 100000], [1, 2, 3, 4, 5, 6, 7],
    ):
        assert client.patch(
            "/internal/game/club/economy-settings",
            headers=headers,
            json={
                "game": "mahjong",
                "coin_stakes": coin_stakes,
                "rake_percent": 20,
            },
        ).status_code == 422

def test_legacy_texas_settings_updates_shared_club_rake(client, headers):
    payload = client.get(
        "/internal/game/texas-holdem/settings", headers=headers
    ).json()
    payload["rake_percent"] = 15
    assert client.patch(
        "/internal/game/texas-holdem/settings", headers=headers, json=payload
    ).status_code == 200
    settings = client.get(
        "/internal/game/club/economy-settings", headers=headers
    ).json()["items"]
    texas = next(item for item in settings if item["game"] == "texas")
    assert texas == {
        "game": "texas",
        "coin_stakes": [5, 10, 20],
        "rake_percent": 15,
    }


def test_dark_market_core_api_configures_lists_details_and_force_delists(
    app_context, headers
):
    repository = app_context.repository
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=dark-api", NOW
    )
    repository.create_user("dark-api-seller", "接口卖家", NOW, 100)
    repository.create_user("dark-api-buyer", "接口买家", NOW, 100)
    repository.upsert_direct_chats(
        [
            ("dark-api-seller", "direct-dark-api-seller"),
            ("dark-api-buyer", "direct-dark-api-buyer"),
        ],
        NOW,
    )
    initial = app_context.client.get(
        "/internal/game/dark-market/settings", headers=headers
    )
    assert initial.status_code == 200
    limits = initial.json()["rank_limits"]
    payload = {
        "enabled": True,
        "announcement_group_id": str(group.id),
        "duration_hours": 4,
        "fee_percent": 7,
        "disclosure_duration_value": 6,
        "disclosure_duration_unit": "hour",
        "push_enabled": True,
        "push_times": ["20:00", "10:00"],
        "rank_limits": [
            {"rank_id": item["rank_id"], "daily_limit": item["daily_limit"]}
            for item in limits
        ],
        "expected_version": initial.json()["version"],
    }
    updated = app_context.client.patch(
        "/internal/game/dark-market/settings", headers=headers, json=payload
    )
    assert updated.status_code == 200
    assert updated.json()["push_enabled"] is True
    assert updated.json()["push_times"] == ["10:00", "20:00"]
    assert (
        updated.json()["duration_hours"],
        updated.json()["fee_percent"],
        updated.json()["disclosure_duration_value"],
        updated.json()["disclosure_duration_unit"],
    ) == (4, 7, 6, "hour")

    assert repository.start_dark_market_draft("dark-api-seller", NOW).status == "started"
    for value in ("旧怀表", "查看时间", "停在午夜", "保密", "10"):
        repository.advance_dark_market_draft("dark-api-seller", value, NOW)
    listed = repository.confirm_dark_market_listing("dark-api-seller", UUID(int=99), NOW)
    assert listed.listing is not None
    inbound, _ = repository.accept_inbound(
        InboundMessage(
            "dark-api-bid",
            "dark-api-buyer",
            "/报价 1 20",
            NOW,
            source_type="direct",
            chatroom_id="direct-dark-api-buyer",
        )
    )
    repository.place_dark_market_bid(
        "dark-api-buyer", 1, 20, inbound.id, NOW
    )

    listings = app_context.client.get(
        "/internal/game/dark-market/listings", headers=headers
    )
    assert listings.status_code == 200
    assert listings.json()["total"] == 1
    summary = listings.json()["items"][0]
    assert summary["seller_display_name"] == "接口卖家"
    assert summary["current_bidder_display_name"] == "接口买家"
    detail = app_context.client.get(
        f"/internal/game/dark-market/listings/{listed.listing.id}", headers=headers
    )
    assert detail.status_code == 200
    assert detail.json()["bids"][0]["amount"] == 20
    assert detail.json()["balance_transactions"][0]["source"] == "dark_market_bid_hold"
    assert detail.json()["balance_transactions"][0]["amount"] == -20
    assert detail.json()["ends_at"] is not None

    removed = app_context.client.post(
        f"/internal/game/dark-market/listings/{listed.listing.id}/force-delist",
        headers=headers,
    )
    repeated = app_context.client.post(
        f"/internal/game/dark-market/listings/{listed.listing.id}/force-delist",
        headers=headers,
    )
    assert removed.json()["status"] == "force_delisted"
    assert repeated.json()["status"] == "already_ended"


def test_dark_market_core_api_validates_settings_bounds(app_context, headers):
    initial = app_context.client.get(
        "/internal/game/dark-market/settings", headers=headers
    ).json()
    base = {
        "enabled": False,
        "announcement_group_id": None,
        "duration_hours": 3,
        "fee_percent": 5,
        "disclosure_duration_value": 10,
        "disclosure_duration_unit": "minute",
        "rank_limits": [
            {"rank_id": item["rank_id"], "daily_limit": item["daily_limit"]}
            for item in initial["rank_limits"]
        ],
        "expected_version": initial["version"],
    }
    for invalid in (
        {**base, "duration_hours": 0},
        {**base, "duration_hours": 25},
        {**base, "fee_percent": 0},
        {**base, "fee_percent": 101},
        {**base, "disclosure_duration_value": 0},
        {**base, "disclosure_duration_value": 31, "disclosure_duration_unit": "day"},
        {**base, "disclosure_duration_unit": "week"},
        {**base, "rank_limits": base["rank_limits"][:-1]},
    ):
        assert app_context.client.patch(
            "/internal/game/dark-market/settings", headers=headers, json=invalid
        ).status_code == 422


def test_company_lottery_settings_core_api_round_trip(app_context, headers):
    initial = app_context.client.get(
        "/internal/game/company-lottery/settings", headers=headers
    )
    assert initial.status_code == 200
    body = initial.json()
    assert body["enabled"] is True
    assert (body["red_pool"], body["red_count"], body["blue_pool"]) == (10, 4, 6)
    assert body["combinations"] == 1260
    assert body["pool_seed"] == 100

    payload = {key: value for key, value in body.items() if key != "combinations"}
    payload.update(
        {
            "pool_seed": 40,
            "per_person_cap": 50,
            "fifth_prize": 2,
            "welfare_per_person": 3,
            "draw_hour": 21,
            "draw_minute": 30,
            "close_offset_minutes": 15,
            "notify_offset_minutes": 5,
        }
    )
    updated = app_context.client.patch(
        "/internal/game/company-lottery/settings", headers=headers, json=payload
    )

    assert updated.status_code == 200
    assert updated.json()["pool_seed"] == 40
    assert updated.json()["fifth_prize"] == 2
    assert updated.json()["welfare_per_person"] == 3
    assert app_context.repository.get_company_lottery_settings().pool_seed == 40


def test_company_lottery_settings_core_api_validates_bounds(client, headers):
    assert client.get("/internal/game/company-lottery/settings").status_code == 401
    assert (
        client.get("/internal/game/company-lottery/settings", headers=headers).status_code
        == 200
    )
    initial = client.get(
        "/internal/game/company-lottery/settings", headers=headers
    ).json()
    base = {key: value for key, value in initial.items() if key != "combinations"}

    for invalid in (
        {**base, "red_count": 11},
        {**base, "draw_hour": 24},
        {**base, "draw_minute": 60},
        {**base, "max_tickets_per_day": 0},
        {**base, "close_offset_minutes": 0},
        {**base, "blue_pool": 0},
        # 停售提醒必须早于停售
        {**base, "close_offset_minutes": 5, "notify_offset_minutes": 5},
        # 红球选球数不能超过红球池
        {**base, "red_pool": 5, "red_count": 6},
    ):
        assert (
            client.patch(
                "/internal/game/company-lottery/settings", headers=headers, json=invalid
            ).status_code
            == 422
        )


def _lottery_answer(repository):
    """直接读期次记录取出已承诺但未公布的号码，用于构造必中注单。"""
    from dzmm_bot.core.schema import CompanyLotteryRoundRecord

    view = repository.current_company_lottery_round()
    with repository._session() as session:
        record = session.get(CompanyLotteryRoundRecord, view.id)
    return Ticket(
        reds=(record.red_1, record.red_2, record.red_3, record.red_4),
        blue=record.blue,
    )


def test_company_lottery_overview_manual_draw_and_pool_deposit(app_context, headers):
    repository = app_context.repository
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=lottery-api", NOW
    )
    repository.create_user("lottery-api-1", "接口甲", NOW, 100)
    repository.create_user("lottery-api-2", "接口乙", NOW, 100)
    repository.ensure_company_lottery_round(NOW)

    overview = app_context.client.get(
        "/internal/game/company-lottery/overview",
        headers=headers,
    )
    assert overview.status_code == 200
    assert overview.json()["enabled"] is True
    assert overview.json()["pool_balance"] == 100
    assert overview.json()["employee_count"] == 2
    assert overview.json()["current_round_number"] == 1
    assert overview.json()["rounds"][0]["state"] == "open"
    # 未开奖不泄露号码
    assert overview.json()["rounds"][0]["answer"] is None

    draw_before_close = app_context.client.post(
        "/internal/game/company-lottery/draw",
        headers=headers,
        json={"actor": "超级管理员", "now": NOW.isoformat()},
    )
    assert draw_before_close.status_code == 409

    repository.buy_company_lottery_tickets(
        UUID(int=401),
        "lottery-api-1",
        [_lottery_answer(repository)],
        NOW,
    )

    closed_at = NOW.replace(hour=21, minute=55, tzinfo=BEIJING)
    drawn = app_context.client.post(
        f"/internal/game/company-lottery/draw",
        headers=headers,
        json={"actor": "超级管理员", "now": closed_at.isoformat()},
    )
    assert drawn.status_code == 200
    assert drawn.json()["round_number"] == 1
    assert drawn.json()["winner_count"] == 1
    assert drawn.json()["paid_total"] == 102
    assert drawn.json()["next_round_number"] == 2

    after = app_context.client.get(
        f"/internal/game/company-lottery/overview",
        headers=headers,
    ).json()
    assert [item["round_number"] for item in after["rounds"]] == [2, 1]
    assert after["current_round_number"] == 2
    first_round = after["rounds"][1]
    assert first_round["state"] == "drawn"
    assert first_round["answer"] is not None
    assert first_round["paid_total"] == 102
    assert after["prizes"][0]["display_name"] == "接口甲"
    assert after["prizes"][0]["tier"] == "head"
    assert after["employees"][0] == {
        "display_name": "接口甲",
        "tickets": 1,
        "cost": 2,
        "prize": 102,
        "net": 100,
    }
    assert any(entry["kind"] == "deposit" for entry in after["ledger"])

    deposited = app_context.client.post(
        f"/internal/game/company-lottery/pool",
        headers=headers,
        json={
            "actor": "超级管理员",
            "now": closed_at.isoformat(),
            "account": "adjustment",
            "amount": 7,
        },
    )
    assert deposited.status_code == 200
    assert deposited.json()["adjustment_balance"] == 7


def test_company_lottery_end_to_end_from_sale_to_next_round(app_context, headers):
    """开卖 → 手选/机选/引导购票 → 停售 → 开奖 → 派奖 → 全员福利 → 开下一期。"""
    from dzmm_bot.core.company_lottery import commit_hash

    repository = app_context.repository
    client = app_context.client
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=lottery-e2e", NOW
    )

    # 先跑一次定时任务把首期开出来（此时还没有员工，不会有任何结算）
    first_tick = client.post(
        "/internal/daily-jobs/run", headers=headers, json={"now": NOW.isoformat()}
    )
    assert first_tick.status_code == 200
    assert repository.current_company_lottery_round().round_number == 1

    players = (("e2e-1", "端到端甲"), ("e2e-2", "端到端乙"), ("e2e-3", "端到端丙"))
    for platform_id, name in players:
        repository.create_user(platform_id, name, NOW, 200)

    def purge_outbound():
        with app_context.session_factory.begin() as session:
            session.query(OutboundRecord).delete()

    def outbound_texts():
        with app_context.session_factory() as session:
            return list(
                session.scalars(
                    select(OutboundRecord.text).order_by(
                        OutboundRecord.reply_index, OutboundRecord.created_at
                    )
                )
            )

    def send(message_id, sender, content, when=NOW):
        purge_outbound()
        response = client.post(
            "/internal/inbound",
            headers=headers,
            json={
                "platform_message_id": message_id,
                "sender_platform_id": sender,
                "content": content,
                "received_at": when.isoformat(),
                "chatroom_id": group.chatroom_id,
            },
        )
        assert response.status_code == 200
        return "\n".join(outbound_texts())

    answer = _lottery_answer(repository)
    used: set[str] = set()

    def losing_ticket():
        for a in range(1, 11):
            for b in range(a + 1, 11):
                for c in range(b + 1, 11):
                    for d in range(c + 1, 11):
                        if set((a, b, c, d)) & set(answer.reds):
                            continue
                        for blue in range(1, 7):
                            if blue == answer.blue:
                                continue
                            candidate = Ticket(reds=(a, b, c, d), blue=blue)
                            if candidate.as_key() in used:
                                continue
                            used.add(candidate.as_key())
                            return candidate
        raise AssertionError("找不到必定不中奖的号码")

    # 机选 2 注
    assert "✅ 已购 2 注（4 摸鱼币）" in send("e2e-q", "e2e-1", "/购买彩票 机选 2")

    # 引导逐注填写 2 注
    assert "本次要买 2 注" in send("e2e-g0", "e2e-2", "/购买彩票 2 注")
    for index in (1, 2):
        ticket = losing_ticket()
        reply = send(
            f"e2e-g{index}",
            "e2e-2",
            f"{' '.join(f'{value:02d}' for value in ticket.reds)} + {ticket.blue:02d}",
        )
        assert "已记录" in reply
    assert "✅ 已购 2 注（4 摸鱼币）" in send("e2e-g3", "e2e-2", "/确认彩票")

    # 手选一张必中头奖的号码
    assert (
        "✅ 已购 1 注（2 摸鱼币）"
        in send(
            "e2e-h",
            "e2e-3",
            f"/购买彩票 {' '.join(f'{value:02d}' for value in answer.reds)}"
            f" + {answer.blue:02d}",
        )
    )
    assert repository.find_user("e2e-1").balance == 196
    assert repository.find_user("e2e-2").balance == 196
    assert repository.find_user("e2e-3").balance == 198
    assert repository.company_lottery_balances() == (100 + 10, 0)

    # 停售前提醒：群里已经安静很久
    client.post(
        "/internal/daily-jobs/run",
        headers=headers,
        json={"now": NOW.replace(hour=21, minute=26, tzinfo=BEIJING).isoformat()},
    )
    assert any("停售" in text for text in outbound_texts())

    # 停售：买不了了
    closed_tick = NOW.replace(hour=21, minute=55, tzinfo=BEIJING)
    client.post(
        "/internal/daily-jobs/run", headers=headers, json={"now": closed_tick.isoformat()}
    )
    assert repository.current_company_lottery_round().state == "closed"
    assert "停售" in send("e2e-late", "e2e-1", "/购买彩票 机选", closed_tick)

    # 开奖：公告、派奖与下一期
    draw_tick = NOW.replace(hour=22, minute=0, tzinfo=BEIJING)
    client.post(
        "/internal/daily-jobs/run", headers=headers, json={"now": draw_tick.isoformat()}
    )
    announcement = "\n".join(outbound_texts())
    assert "【公司双色球开奖】" in announcement
    assert "端到端丙" in announcement
    assert "第 2 期已开启，明日 00:00 开卖" in announcement
    # 机选票也是真随机、也可能中奖，奖池不够时头奖会按比例折算，所以按实际派奖额断言
    head_prize = next(
        item
        for item in repository.company_lottery_overview().prizes
        if item.display_name == "端到端丙"
    )
    assert head_prize.tier == "head"
    assert (
        repository.find_user("e2e-3").balance
        == 198 + head_prize.prize_amount
    )
    assert repository.find_user("e2e-2").balance == 196

    settled = repository.company_lottery_round_by_number(1)
    assert settled.state == "drawn"
    assert settled.answer == answer
    assert commit_hash(settled.answer, settled.salt) == settled.commit_hash
    assert repository.company_lottery_balances()[1] == 0

    # 手动给调节金注资后，下一轮任务把全员福利发出去
    injected = client.post(
        f"/internal/game/company-lottery/pool",
        headers=headers,
        json={"actor": "超级管理员", "now": draw_tick.isoformat(), "account": "adjustment", "amount": 5},
    )
    assert injected.json()["adjustment_balance"] == 5
    client.post(
        "/internal/daily-jobs/run", headers=headers, json={"now": draw_tick.isoformat()}
    )
    assert any("公司福利发放" in text for text in outbound_texts())
    assert repository.company_lottery_balances()[1] == 5 - 3
    assert repository.find_user("e2e-3").balance == 198 + head_prize.prize_amount + 1
    assert repository.find_user("e2e-2").balance == 196 + 1

    # 下一期已生成、尚未泄露号码；它会在次日零点开卖。
    next_round = repository.current_company_lottery_round()
    assert next_round.round_number == 2
    assert next_round.state == "open"
    assert next_round.tickets_sold == 0
    assert next_round.answer is None
    assert "第 2 期" in send("e2e-menu", "e2e-1", "/彩票", draw_tick)


def test_red_packet_settings_core_api_validates_bounds(client, headers):
    assert client.get("/internal/game/red-packet/settings").status_code == 401
    initial = client.get(
        "/internal/game/red-packet/settings", headers=headers
    )
    assert initial.json() == {
        "expiry_minutes": 10,
        "empty_probability_percent": 5,
    }
    updated = client.patch(
        "/internal/game/red-packet/settings",
        headers=headers,
        json={"expiry_minutes": 20, "empty_probability_percent": 8},
    )
    assert updated.json() == {
        "expiry_minutes": 20,
        "empty_probability_percent": 8,
    }
    for payload in (
        {"expiry_minutes": 0, "empty_probability_percent": 5},
        {"expiry_minutes": 61, "empty_probability_percent": 5},
        {"expiry_minutes": 10, "empty_probability_percent": -1},
        {"expiry_minutes": 10, "empty_probability_percent": 31},
    ):
        assert client.patch(
            "/internal/game/red-packet/settings",
            headers=headers,
            json=payload,
        ).status_code == 422


def test_gameplay_current_hides_numbers_and_force_end_requires_exact_identity(
    app_context, headers
):
    repository = app_context.repository
    for index in range(1, 4):
        repository.create_user(f"admin-game-p{index}", f"管理玩家{index}", NOW, 0)
    repository.upsert_direct_chats(
        [
            (f"admin-game-p{index}", f"direct-admin-game-p{index}")
            for index in range(1, 4)
        ],
        NOW,
    )
    created = repository.start_number_bomb_game("admin-game-p1", NOW)
    repository.join_number_bomb_game("admin-game-p2", NOW)
    repository.join_number_bomb_game("admin-game-p3", NOW)
    repository.start_number_bomb_round("admin-game-p1", NOW)
    repository.submit_number_bomb("admin-game-p1", 73, NOW)

    current = app_context.client.get("/internal/gameplay/current", headers=headers)

    assert current.status_code == 200
    assert current.json() == {"items": [{
        "group_chat_id": "00000000-0000-0000-0000-000000000001",
        "group_name": "主群聊",
        "game_type": "number_bomb",
        "game_id": str(created.game_id),
        "state": "collecting",
        "participants": [
            {"number": 1, "display_name": "管理玩家1", "reported": True, "state": "current", "total_points": 0, "retired_at_round": None},
            {"number": 2, "display_name": "管理玩家2", "reported": False, "state": "current", "total_points": 0, "retired_at_round": None},
            {"number": 3, "display_name": "管理玩家3", "reported": False, "state": "current", "total_points": 0, "retired_at_round": None},
        ],
        "signup_deadline": None,
        "next_reminder_at": (
            NOW.astimezone(ZoneInfo("Asia/Shanghai")) + timedelta(seconds=15)
        ).isoformat(),
        "tipping_deadline": None,
        "tip_total": 0,
        "skip_enabled": False,
        "mode": "standard",
        "round_number": 1,
        "maximum_rounds": 0,
    }]}
    assert all(
        "submitted_number" not in participant
        for participant in current.json()["items"][0]["participants"]
    )

    stale = app_context.client.post(
        f"/internal/gameplay/00000000-0000-0000-0000-000000000001/blame_bomb/{created.game_id}/force-end",
        headers=headers,
    )
    ended = app_context.client.post(
        f"/internal/gameplay/00000000-0000-0000-0000-000000000001/number_bomb/{created.game_id}/force-end",
        headers=headers,
    )
    repeated = app_context.client.post(
        f"/internal/gameplay/00000000-0000-0000-0000-000000000001/number_bomb/{created.game_id}/force-end",
        headers=headers,
    )

    assert stale.status_code == 409
    assert ended.json() == {"accepted": True}
    assert repeated.status_code == 409
    assert repository.number_bomb_game_summary().state is None
    with app_context.session_factory() as session:
        game = session.get(NumberBombGameRecord, created.game_id)
        outbounds = list(session.scalars(select(OutboundRecord.text)))
        activity_events = list(session.scalars(select(AIActivityEventRecord)))
    assert game.finish_reason == "admin_forced"
    assert outbounds == ["【蹦蹦数字炸弹】管理员已强制结束当前游戏。"]
    assert activity_events == []


def test_memory_guild_current_and_paginated_history_api(app_context, headers):
    repository = app_context.repository
    repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=memory-guild-api", NOW
    )
    for platform_id, name in (
        ("guild-api-host", "主持人"),
        ("guild-api-red", "G"),
        ("guild-api-blue", "玩家A"),
    ):
        repository.create_user(platform_id, name, NOW, 0)
    created = repository.start_memory_guild_match(
        "guild-api-host", 1, NOW
    )
    repository.set_memory_guild_team_name("guild-api-host", 1, "红队", NOW)
    repository.set_memory_guild_team_name("guild-api-host", 2, "蓝队", NOW)
    repository.set_memory_guild_roster("guild-api-host", 1, ("G",), NOW)
    repository.set_memory_guild_roster("guild-api-host", 2, ("玩家A",), NOW)

    current = app_context.client.get(
        "/internal/game/memory-assessment/guild/current", headers=headers
    )
    assert current.status_code == 200
    assert current.json()["item"]["id"] == str(created.match_id)
    assert current.json()["item"]["teams"][0]["name"] == "红队"

    ended = app_context.client.post(
        f"/internal/gameplay/{PRIMARY_GROUP_CHAT_ID}/memory_guild/{created.match_id}/force-end",
        headers=headers,
    )
    assert ended.status_code == 200
    page = app_context.client.get(
        "/internal/game/memory-assessment/guild/history?page=1&page_size=20",
        headers=headers,
    )
    assert page.status_code == 200
    assert page.json()["total"] == 1
    detail = app_context.client.get(
        f"/internal/game/memory-assessment/guild/history/{created.match_id}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert [team["name"] for team in detail.json()["teams"]] == ["红队", "蓝队"]


def test_gameplay_current_exposes_number_bomb_tournament_progress_and_points(
    app_context, headers
):
    repository = app_context.repository
    for index in range(1, 9):
        repository.create_user(
            f"admin-points-p{index}", f"积分管理玩家{index}", NOW, 0
        )
    repository.upsert_direct_chats(
        [
            (f"admin-points-p{index}", f"direct-admin-points-p{index}")
            for index in range(1, 9)
        ],
        NOW,
    )
    repository.start_number_bomb_game(
        "admin-points-p1", NOW, mode="points_tournament"
    )
    for index in range(2, 9):
        repository.join_number_bomb_game(f"admin-points-p{index}", NOW)
    repository.leave_number_bomb_game(
        "admin-points-p8", NOW + timedelta(seconds=1)
    )
    repository.submit_number_bomb("admin-points-p1", 73, NOW)

    current = app_context.client.get("/internal/gameplay/current", headers=headers)

    assert current.status_code == 200
    item = current.json()["items"][0]
    assert (
        item["mode"], item["round_number"], item["maximum_rounds"]
    ) == ("points_tournament", 1, 12)
    assert item["participants"][0] == {
        "number": 1,
        "display_name": "积分管理玩家1",
        "reported": True,
        "state": "current",
        "total_points": 0,
        "retired_at_round": None,
    }
    assert item["participants"][7] == {
        "number": 8,
        "display_name": "积分管理玩家8",
        "reported": None,
        "state": "retired",
        "total_points": 0,
        "retired_at_round": 2,
    }


def test_gameplay_current_exposes_only_public_texas_holdem_state(
    app_context, headers
):
    repository = app_context.repository
    repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=texas-admin", NOW
    )
    for index in range(1, 3):
        repository.create_user(
            f"texas-admin-p{index}", f"德州管理玩家{index}", NOW, 100
        )
    repository.upsert_direct_chats(
        [
            (f"texas-admin-p{index}", f"direct-texas-admin-p{index}")
            for index in range(1, 3)
        ],
        NOW,
    )
    created = repository.start_texas_holdem_signup(
        "texas-admin-p1",
        20,
        NOW,
        UUID("00000000-0000-0000-0000-000000000001"),
    )
    repository.join_texas_holdem(
        "texas-admin-p2",
        NOW,
        UUID("00000000-0000-0000-0000-000000000001"),
    )
    repository.start_texas_holdem_hand(
        "texas-admin-p1",
        NOW,
        UUID("00000000-0000-0000-0000-000000000001"),
    )

    response = app_context.client.get("/internal/gameplay/current", headers=headers)
    payload = response.json()
    game = next(item for item in payload["items"] if item["game_type"] == "texas_holdem")

    assert response.status_code == 200
    assert game["game_id"] == str(created.game_id)
    assert game["state"] == "dealing"
    assert game["board"] == []
    assert sorted(player["stack"] for player in game["participants"]) == [18, 19]
    assert sorted(
        player["total_contribution"] for player in game["participants"]
    ) == [1, 2]
    assert "hole_cards" not in repr(payload)


def test_admin_can_force_end_single_memory_assessment(app_context, headers):
    repository = app_context.repository
    repository.create_user("memory-single-player", "记忆玩家", NOW, 0)
    created = repository.start_memory_assessment_single("memory-single-player", NOW)

    response = app_context.client.post(
        f"/internal/gameplay/00000000-0000-0000-0000-000000000001/memory_single/{created.game_id}/force-end",
        headers=headers,
    )

    assert response.json() == {"accepted": True}
    assert (
        repository.active_gameplay_summary("memory-single-player", NOW).game_type
        is None
    )
    with app_context.session_factory() as session:
        game = session.get(MemoryAssessmentGameRecord, created.game_id)
        participant = session.scalar(
            select(MemoryAssessmentParticipantRecord).where(
                MemoryAssessmentParticipantRecord.game_id == created.game_id
            )
        )
        outbounds = list(session.scalars(select(OutboundRecord.text)))
        activity_events = list(session.scalars(select(AIActivityEventRecord)))
    assert game.state == "cancelled"
    assert participant.state == "cancelled"
    assert outbounds == ["【记忆考核】管理员已强制结束当前游戏。"]
    assert activity_events == []


def test_gameplay_current_exposes_single_memory_answer_deadline(app_context, headers):
    repository = app_context.repository
    repository.create_user("memory-deadline-player", "倒计时玩家", NOW, 0)
    created = repository.start_memory_assessment_single(
        "memory-deadline-player", NOW
    )
    repository.mark_memory_assessment_round_recalled(created.round_id, NOW)

    response = app_context.client.get("/internal/gameplay/current", headers=headers)
    item = next(
        entry
        for entry in response.json()["items"]
        if entry["game_type"] == "memory_single"
    )

    assert item["state"] == "awaiting_answer"
    assert item["action_deadline"] == (
        NOW + timedelta(seconds=15)
    ).astimezone(ZoneInfo("Asia/Shanghai")).isoformat()


def test_internal_inbound_executes_enabled_group_commands(app_context, headers, payload):
    payload["content"] = "/入职 小明"

    response = app_context.client.post(
        "/internal/inbound", headers=headers, json=payload
    )

    assert response.status_code == 200
    with app_context.session_factory() as session:
        reply = session.scalar(select(OutboundRecord.text))
    assert reply == (
        "小明，欢迎入职摸鱼公司。你的工号：#0001。当前余额：0 摸鱼币。"
    )


def test_undercover_settings_api_validates_roles_and_returns_public_session(client, headers):
    initial = client.get("/internal/game/undercover/settings", headers=headers)
    invalid = client.patch(
        "/internal/game/undercover/settings",
        headers=headers,
        json={
            "enabled": True,
            "vote_seconds": 120,
            "whiteboard_win_remaining": 3,
            "signup_timeout_minutes": 2,
            "roles": [
                {"player_count": 4, "civilian_count": 3, "undercover_count": 2, "whiteboard_count": 0},
                {"player_count": 5, "civilian_count": 3, "undercover_count": 1, "whiteboard_count": 1},
                {"player_count": 6, "civilian_count": 4, "undercover_count": 1, "whiteboard_count": 1},
                {"player_count": 7, "civilian_count": 4, "undercover_count": 2, "whiteboard_count": 1},
                {"player_count": 8, "civilian_count": 5, "undercover_count": 2, "whiteboard_count": 1},
            ],
        },
    )
    updated = client.patch(
        "/internal/game/undercover/settings",
        headers=headers,
        json={
            "enabled": False,
            "vote_seconds": 90,
            "whiteboard_win_remaining": 2,
            "signup_timeout_minutes": 3,
            "roles": [
                {"player_count": 4, "civilian_count": 3, "undercover_count": 1, "whiteboard_count": 0},
                {"player_count": 5, "civilian_count": 3, "undercover_count": 1, "whiteboard_count": 1},
                {"player_count": 6, "civilian_count": 4, "undercover_count": 1, "whiteboard_count": 1},
                {"player_count": 7, "civilian_count": 4, "undercover_count": 2, "whiteboard_count": 1},
                {"player_count": 8, "civilian_count": 5, "undercover_count": 2, "whiteboard_count": 1},
            ],
        },
    )
    session = client.get("/internal/game/undercover/session", headers=headers)

    assert initial.status_code == 200
    assert len(initial.json()["roles"]) == 5
    assert invalid.status_code == 422
    assert updated.status_code == 200
    assert updated.json()["enabled"] is False
    assert updated.json()["vote_seconds"] == 90
    assert updated.json()["signup_timeout_minutes"] == 3
    assert session.json() == {
        "state": None,
        "target_player_count": 0,
        "player_count": 0,
        "queued_count": 0,
        "current_vote_round": 0,
        "vote_deadline": None,
    }


def test_blame_bomb_settings_and_incidents_are_managed_over_core_api(client, headers):
    initial = client.get("/internal/game/blame-bomb/settings", headers=headers)
    durations = [
        {
            "player_count": player_count,
            "minimum_seconds": player_count * 10,
            "maximum_seconds": player_count * 20,
        }
        for player_count in range(2, 11)
    ]
    invalid = client.patch(
        "/internal/game/blame-bomb/settings",
        headers=headers,
        json={
            "enabled": True,
            "signup_timeout_seconds": 60,
            "turn_timeout_seconds": 20,
            "durations": durations[:-1] + [durations[-2]],
        },
    )
    updated = client.patch(
        "/internal/game/blame-bomb/settings",
        headers=headers,
        json={
            "enabled": False,
            "signup_timeout_seconds": 90,
            "turn_timeout_seconds": 15,
            "durations": durations,
        },
    )
    created = client.post(
        "/internal/game/blame-bomb/incidents",
        headers=headers,
        json={
            "name": "咖啡事故",
            "description": "咖啡泼到了报表",
            "keywords": ["咖啡", "报表"],
        },
    )
    card_id = created.json()["id"]
    changed = client.put(
        f"/internal/game/blame-bomb/incidents/{card_id}",
        headers=headers,
        json={
            "name": "会议事故",
            "description": "会议材料发错了",
            "keywords": ["会议", "材料"],
            "enabled": False,
        },
    )
    cards = client.get(
        "/internal/game/blame-bomb/incidents?page=1&page_size=5", headers=headers
    )
    deleted = client.delete(
        f"/internal/game/blame-bomb/incidents/{card_id}", headers=headers
    )

    assert initial.status_code == 200
    assert len(initial.json()["durations"]) == 9
    assert invalid.status_code == 422
    assert updated.status_code == 200
    assert updated.json()["signup_timeout_seconds"] == 90
    assert updated.json()["durations"][0] == durations[0]
    assert created.status_code == 201
    assert changed.status_code == 200
    assert changed.json()["enabled"] is False
    assert cards.json()["items"][0]["keywords"] == ["会议", "材料"]
    assert deleted.json() == {"accepted": True}


def test_blame_bomb_session_is_public_and_admin_end_refunds(app_context, headers):
    from dzmm_bot.core.schema import RankRecord

    repository = app_context.repository
    repository.create_user("blame-api-1", "甲", NOW, 100)
    repository.create_user("blame-api-2", "乙", NOW, 100)
    repository.create_blame_incident_card(
        "咖啡事故", "咖啡泼到了报表", ["咖啡", "报表"]
    )
    with app_context.session_factory.begin() as session:
        rank = session.scalar(select(RankRecord).where(RankRecord.sort_order == 1))
        rank.multiplayer_game_limit = 3
    assert repository.start_blame_game("blame-api-1", 2, NOW).status == "signup_started"
    assert repository.join_blame_game("blame-api-2", NOW).status == "started"

    response = app_context.client.get(
        "/internal/game/blame-bomb/session", headers=headers
    )
    ended = app_context.client.post("/internal/game/blame-bomb/end", headers=headers)

    assert response.status_code == 200
    assert set(response.json()) == {
        "state",
        "target_player_count",
        "players",
        "incident",
        "current_holder",
        "temperature",
    }
    assert response.json()["state"] == "active"
    assert response.json()["incident"]["name"] == "咖啡事故"
    serialized = response.text
    assert "total_duration_seconds" not in serialized
    assert "explosion_deadline" not in serialized
    assert "turn_deadline" not in serialized
    assert ended.json() == {"accepted": True}
    assert repository.find_user("blame-api-1").balance == 100
    assert repository.find_user("blame-api-2").balance == 100


def test_ai_mention_uses_only_the_configured_trigger_prefixes(app_context, headers):
    initial = app_context.client.get(
        "/internal/game/ai-assistant/settings", headers=headers
    ).json()
    app_context.client.patch(
        "/internal/game/ai-assistant/settings",
        headers=headers,
        json={
            **initial,
            "enabled": True,
            "trigger_prefixes": ["@总监事", "/饭饭"],
            "quotas": [
                {"rank_id": quota["rank_id"], "daily_limit": 1}
                for quota in initial["quotas"]
            ],
        },
    )
    app_context.client.post(
        "/internal/inbound",
        headers=headers,
        json={
            "platform_message_id": "renamed-ai-join",
            "sender_platform_id": "renamed-ai-user",
            "content": "/入职 小明",
            "received_at": NOW.isoformat(),
        },
    )
    heartbeat = app_context.client.post(
        "/internal/heartbeat",
        headers=headers,
        json={
            "worker_id": "browser-worker",
            "login_state": "ready",
            "account_display_name": "饭饭（小狗青巫）.",
            "recorded_at": NOW.isoformat(),
        },
    )

    app_context.client.post(
        "/internal/inbound",
        headers=headers,
        json={
            "platform_message_id": "renamed-ai-account-name",
            "sender_platform_id": "renamed-ai-user",
            "content": "@饭饭（小狗青巫）. 你好，摸你屁股",
            "received_at": NOW.isoformat(),
            "chatroom_id": "room-ai",
        },
    )
    app_context.client.post(
        "/internal/inbound",
        headers=headers,
        json={
            "platform_message_id": "configured-ai-trigger",
            "sender_platform_id": "renamed-ai-user",
            "content": "/饭饭 你好，摸你屁股",
            "received_at": NOW.isoformat(),
            "chatroom_id": "room-ai",
        },
    )
    claim = app_context.client.post(
        "/internal/ai/claim",
        headers=headers,
        json={"worker_id": "ai-1", "now": NOW.isoformat(), "lease_seconds": 90},
    )

    assert heartbeat.status_code == 200
    assert claim.status_code == 200
    assert claim.json()["user_content"] == "你好，摸你屁股"


def test_ai_assistant_settings_and_lease_api_are_secret_free_and_fenced(
    app_context, headers
):
    initial = app_context.client.get(
        "/internal/game/ai-assistant/settings", headers=headers
    )

    assert initial.status_code == 200
    assert initial.json()["trigger_prefixes"] == ["@总监事"]
    assert "key" not in initial.text.lower()
    assert len(initial.json()["quotas"]) == 11
    assert initial.json()["max_response_chars"] == 10000

    invalid_trigger = app_context.client.patch(
        "/internal/game/ai-assistant/settings",
        headers=headers,
        json={**initial.json(), "trigger_prefixes": ["总监事"]},
    )
    assert invalid_trigger.status_code == 422

    configured = app_context.client.patch(
        "/internal/game/ai-assistant/settings",
        headers=headers,
        json={
            **initial.json(),
            "enabled": True,
            "persona": "群内美女总监事",
            "system_prompt": "保持简短。",
            "max_response_chars": 10000,
            "batch_message_threshold": 1,
            "quotas": [
                {"rank_id": quota["rank_id"], "daily_limit": 1}
                for quota in initial.json()["quotas"]
            ],
        },
    )
    joined = app_context.client.post(
        "/internal/inbound",
        headers=headers,
        json={
            "platform_message_id": "ai-join",
            "sender_platform_id": "ai-user",
            "content": "/入职 小明",
            "received_at": NOW.isoformat(),
        },
    )
    queued = app_context.client.post(
        "/internal/inbound",
        headers=headers,
        json={
            "platform_message_id": "ai-mention",
            "sender_platform_id": "ai-user",
            "content": "@总监事 今天适合摸鱼吗？",
            "received_at": NOW.isoformat(),
            "chatroom_id": "room-ai",
        },
    )
    claim = app_context.client.post(
        "/internal/ai/claim",
        headers=headers,
        json={"worker_id": "ai-1", "now": NOW.isoformat(), "lease_seconds": 90},
    )

    assert configured.status_code == 200
    assert configured.json()["enabled"] is True
    assert joined.status_code == 200
    assert queued.status_code == 200
    assert claim.status_code == 200
    assert claim.json()["user_content"] == "今天适合摸鱼吗？"
    assert claim.json()["history_messages"] == []
    assert claim.json()["max_response_chars"] == 10000
    assert "key" not in claim.text.lower()

    memory_claim = app_context.client.post(
        "/internal/ai/memory/claim",
        headers=headers,
        json={"worker_id": "memory-1", "now": NOW.isoformat(), "lease_seconds": 90},
    )
    assert memory_claim.status_code == 200
    assert memory_claim.json()["source_messages"] == ["@总监事 今天适合摸鱼吗？"]
    assert memory_claim.json()["source_message_count"] == 1
    assert memory_claim.json()["stable_entries"] == []
    assert memory_claim.json()["candidates"] == []
    assert "current_memory" not in memory_claim.json()
    memory_completed = app_context.client.post(
        f"/internal/ai/memory/{memory_claim.json()['user_id']}/completed",
        headers=headers,
        json={
            "worker_id": "memory-1",
            "lease_token": memory_claim.json()["lease_token"],
            "target_message_id": memory_claim.json()["target_message_id"],
            "source_message_count": memory_claim.json()["source_message_count"],
            "operations": [
                {
                    "action": "new_candidate",
                    "category": "interests",
                    "content": "持续关注摸鱼玩法",
                }
            ],
            "now": NOW.isoformat(),
        },
    )
    assert memory_completed.json() == {"accepted": True}
    memory = app_context.client.get(
        "/internal/game/users/ai-user/ai-memory", headers=headers
    )
    assert memory.json()["legacy_memory_text"] == ""

    completed = app_context.client.post(
        f"/internal/ai/{claim.json()['id']}/completed",
        headers=headers,
        json={
            "worker_id": "ai-1",
            "lease_token": claim.json()["lease_token"],
            "text": "字" * 10000,
            "now": NOW.isoformat(),
        },
    )
    stale = app_context.client.post(
        f"/internal/ai/{claim.json()['id']}/completed",
        headers=headers,
        json={
            "worker_id": "ai-1",
            "lease_token": claim.json()["lease_token"],
            "text": "不应重复发送。",
            "now": NOW.isoformat(),
        },
    )

    assert completed.json() == {"accepted": True}
    assert stale.json() == {"accepted": False}


def test_ai_impression_crud_is_categorized_pinned_and_player_scoped(
    app_context, headers
):
    app_context.repository.create_user("memory-player", "记忆玩家", NOW, 0)
    app_context.repository.create_user("other-player", "其他玩家", NOW, 0)
    app_context.repository.set_ai_player_memory(
        "memory-player", "旧的自由文本备份", NOW
    )

    created = app_context.client.post(
        "/internal/game/users/memory-player/ai-impressions",
        headers=headers,
        json={"category": "expression_style", "content": "偏好先给结论"},
    )

    assert created.status_code == 201
    assert created.json()["source"] == "admin"
    assert created.json()["pinned"] is True
    entry_id = created.json()["id"]
    memory = app_context.client.get(
        "/internal/game/users/memory-player/ai-memory", headers=headers
    ).json()
    assert memory["impressions"][0]["content"] == "偏好先给结论"
    assert memory["legacy_memory_text"] == "旧的自由文本备份"
    assert memory["activity_facts"] == []

    invalid = app_context.client.post(
        "/internal/game/users/memory-player/ai-impressions",
        headers=headers,
        json={"category": "diagnosis", "content": "焦虑"},
    )
    assert invalid.status_code == 422

    wrong_player = app_context.client.put(
        f"/internal/game/users/other-player/ai-impressions/{entry_id}",
        headers=headers,
        json={
            "category": "expression_style",
            "content": "偏好分步骤",
            "pinned": False,
        },
    )
    assert wrong_player.status_code == 404

    updated = app_context.client.put(
        f"/internal/game/users/memory-player/ai-impressions/{entry_id}",
        headers=headers,
        json={
            "category": "expression_style",
            "content": "偏好分步骤",
            "pinned": False,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["pinned"] is False

    cleared = app_context.client.delete(
        "/internal/game/users/memory-player/ai-memory", headers=headers
    )
    assert cleared.json() == {"accepted": True}
    after_clear = app_context.client.get(
        "/internal/game/users/memory-player/ai-memory", headers=headers
    ).json()
    assert after_clear["impressions"] == []
    assert after_clear["legacy_memory_text"] == "旧的自由文本备份"


def test_ai_knowledge_card_crud_is_typed_and_validated(app_context, headers):
    payload = {
        "topic": "economy",
        "title": "额外金币说明",
        "keywords": ["金币", "收入"],
        "content": "金额和开放状态以实时数据为准。",
        "enabled": True,
        "priority": 50,
    }
    created = app_context.client.post(
        "/internal/game/ai-knowledge-cards", headers=headers, json=payload
    )

    assert created.status_code == 200
    card_id = created.json()["id"]
    assert app_context.client.get(
        "/internal/game/ai-knowledge-cards", headers=headers
    ).json()[0]["title"] == "额外金币说明"
    updated = app_context.client.put(
        f"/internal/game/ai-knowledge-cards/{card_id}",
        headers=headers,
        json={**payload, "title": "金币说明", "keywords": ["赚钱"]},
    )
    assert updated.json()["title"] == "金币说明"
    assert app_context.client.post(
        "/internal/game/ai-knowledge-cards",
        headers=headers,
        json={**payload, "keywords": ["金币", "金币"]},
    ).status_code == 422
    assert app_context.client.delete(
        f"/internal/game/ai-knowledge-cards/{card_id}", headers=headers
    ).json() == {"accepted": True}
    assert app_context.client.delete(
        f"/internal/game/ai-knowledge-cards/{card_id}", headers=headers
    ).status_code == 404


def test_ai_assistant_settings_reject_response_limit_over_ten_thousand(client, headers):
    initial = client.get("/internal/game/ai-assistant/settings", headers=headers).json()
    payload = {
        **initial,
        "max_response_chars": 10001,
        "quotas": [
            {"rank_id": quota["rank_id"], "daily_limit": quota["daily_limit"]}
            for quota in initial["quotas"]
        ],
    }

    response = client.patch(
        "/internal/game/ai-assistant/settings", headers=headers, json=payload
    )

    assert response.status_code == 422


def test_ai_assistant_settings_accept_long_prompt_configuration(client, headers):
    initial = client.get("/internal/game/ai-assistant/settings", headers=headers)
    payload = initial.json()
    payload.update(
        persona="人设" * 3000,
        system_prompt="系统提示词" * 3000,
        extraction_prompt="提炼规则" * 3000,
        quotas=[
            {"rank_id": quota["rank_id"], "daily_limit": quota["daily_limit"]}
            for quota in payload["quotas"]
        ],
    )

    response = client.patch(
        "/internal/game/ai-assistant/settings", headers=headers, json=payload
    )

    assert response.status_code == 200
    assert response.json()["system_prompt"] == payload["system_prompt"]


def test_heartbeat_response_uses_beijing_time(client, headers):
    response = client.post(
        "/internal/heartbeat",
        headers=headers,
        json={
            "worker_id": "worker-a",
            "login_state": "ready",
            "recorded_at": NOW.isoformat(),
        },
    )

    assert response.status_code == 200
    assert response.json()["recorded_at"] == "2026-08-04T20:00:00+08:00"


def test_manual_login_api_allows_one_operator_and_any_cancellation(client, headers):
    started = client.post(
        "/internal/admin/login/start",
        headers=headers,
        json={"operator_id": "alice-id", "operator_name": "alice"},
    )
    blocked = client.post(
        "/internal/admin/login/start",
        headers=headers,
        json={"operator_id": "bob-id", "operator_name": "bob"},
    )
    cancelled = client.post("/internal/admin/login/cancel", headers=headers)

    assert started.status_code == 200
    assert started.json()["operator_name"] == "alice"
    assert blocked.status_code == 409
    assert cancelled.status_code == 200
    assert client.get("/internal/admin/login/lease", headers=headers).json() is None


def test_game_management_updates_scratch_card_reward_range(client, headers):
    items = client.get("/internal/game/items", headers=headers).json()["items"]
    scratch = next(item for item in items if item["system_key"] == "scratch_a")

    response = client.patch(
        f"/internal/game/items/{scratch['public_number']}",
        headers=headers,
        json={
            "description": "随机获得 7–7 摸鱼币",
            "enabled": True,
            "minimum_rank_order": None,
            "unlimited_stock": True,
            "stock": 0,
            "scratch_reward_min": 7,
            "scratch_reward_max": 7,
        },
    )

    assert response.status_code == 200
    assert response.json()["scratch_reward_min"] == 7
    assert response.json()["scratch_reward_max"] == 7


def test_game_management_lists_commands_employees_and_shop_items(client, headers):
    commands = client.get("/internal/game/commands", headers=headers)
    disabled = client.patch(
        "/internal/game/commands",
        headers=headers,
        json={"command": "/打卡", "enabled": False},
    )
    employees = client.get("/internal/game/users", headers=headers)
    created_item = client.post(
        "/internal/game/items",
        headers=headers,
        json={"name": "工位午睡券", "description": "眯十分钟。", "price": 5, "stock": 3},
    )
    updated_item = client.patch(
        f"/internal/game/items/{created_item.json()['public_number']}",
        headers=headers,
        json={
            "description": "使用后可以安心休息十分钟。",
            "enabled": True,
            "minimum_rank_order": None,
            "unlimited_stock": False,
            "stock": 3,
            "price": 5,
            "category": "收藏",
            "daily_purchase_limit": 2,
        },
    )
    items = client.get("/internal/game/items", headers=headers)

    assert commands.status_code == 200
    actual_commands = {record["command"] for record in commands.json()}
    assert actual_commands == {"/外围", "/分牌", "/保险", "/加倍", "/补充保证金",
            "/色色星盘", "/转", "/选", "/发起惩罚", "/确认惩罚",
            "/新手",
            "/股市", "/股票冠名", "/定义股东收藏品", "/亲密度", "/我的亲密度", "/绑定关系", "/同意绑定", "/拒绝绑定", "/撤回绑定",
            "/我的关系", "/关系详情", "/关系申请", "/修改关系", "/解除关系", "/确认解除关系",
            "/推荐昵称",
            "/工位背包", "/工位收益表", "/升级工位", "/精修工位", "/切换工位", "/购买装备", "/升级装备", "/装备", "/卸下", "/我的工位", "/工位游戏",
            "/事件投票", "/事件投票情况", "/随机事件时间表", "/象棋", "/斗地主", "/你画我猜", "/club", "/麻将", "/q", "/ban", "/是", "/黑历史", "/删除黑历史", "/下一页",
            "/我的称号", "/佩戴称号", "/荣誉榜", "/荣誉历史", "/定义赛季称号", "/跳开",
            "/入职", "/我的物品", "/购买", "/使用", "/邀请参与", "/取消使用", "/同意使用", "/拒绝使用", "/打卡", "/余额", "/修改名称", "/编辑档案", "/编辑档案形象", "/我的档案", "/公司的故事集", "/发奖金", "/发红包", "/抢红包", "/打赏", "/我", "/商店", "/帮助", "/当前游戏", "/加入", "/退出", "/开始", "/跳过", "/摸鱼躲猫猫", "/记忆考核", "/答案", "/继续", "/收手", "/投降", "/队伍1", "/队伍2", "/队伍1人员", "/队伍2人员", "/公会赛场次", "/开始对战", "/上场", "/谁是卧底", "/开始投票", "/投票", "/退出谁是卧底", "/结束游戏", "/甩锅游戏", "/甩锅", "/退出甩锅", "/我有你没有", "/发言", "/扣", "/不扣", "/国王游戏", "/国王游戏数据", "/蹦蹦数字炸弹", "/报数", "/德州扑克", "/21点", "/边注", "/要牌", "/停牌", "/看牌", "/过牌", "/跟注", "/加注", "/全下", "/弃牌", "/上架暗网", "/取消上架", "/确认", "/报价", "/公开", "/不公开", "/查看暗网", "/确认收货", "/投诉", "/预约公演", "/我的公演预约", "/取消公演预约", "/公演日程", "/延期", "/end", "/购买彩票", "/彩票", "/我的彩票", "/确认彩票", "/取消彩票", "/彩票验证", "/部门", "/部门人数", "/我的部门人数", "/加入部门", "/切换部门", "/部门申请列表", "/同意部门", "/全部同意部门", "/拒绝部门", "/全部拒绝部门", "/职位", "/晋升", "/晋升申请列表", "/同意", "/全部同意", "/拒绝", "/全部拒绝", "/投稿", "/我的投稿", "/撤回投稿", "/上一步", "/取消投稿", "/确认取消投稿", "/确认投稿", "/继续添加", "/事件完成", "/修改身份", "/删除身份", "/修改事件", "/删除事件", "/设置生日", "/我的生日", "/本月生日", "/随礼", "/大话骰子", "/开骰", "/看骰", "/牌局", "/大话骰子数据", "/真心换真心", "/真心换真心数据", "/问题", "/真心", "/罚款", "/我的罚款", "/我的津贴", "/凿", "/允许被凿", "/拒绝被凿", "/我的凿", "/人气榜", "/设置性别"
            }
    assert "/定义赛季称号" in actual_commands
    assert {"/赛季称号", "/修改赛季称号"}.isdisjoint(actual_commands)
    command_records = {record["command"]: record for record in commands.json()}
    for command in ("/部门人数", "/我的部门人数"):
        assert {template["scenario"] for template in command_records[command]["templates"]} == {
            "shown",
            "not_joined",
        }
    assert {template["scenario"] for template in command_records["/编辑档案"]["templates"]} == {
        "usage", "not_joined", "too_long", "unchanged",
        "insufficient_balance", "insufficient_labor", "updated",
    }
    assert {template["scenario"] for template in command_records["/我的档案"]["templates"]} == {
        "not_joined", "empty", "shown",
    }
    assert disabled.json()["enabled"] is False
    assert employees.json() == {
        "items": [],
        "page": 1,
        "page_size": 20,
        "total": 0,
        "pages": 0,
    }
    assert created_item.status_code == 201
    assert updated_item.status_code == 200
    assert updated_item.json()["description"] == "使用后可以安心休息十分钟。"
    assert updated_item.json()["category"] == "收藏"
    assert updated_item.json()["daily_purchase_limit"] == 2
    item_page = items.json()
    assert item_page["total"] == 28
    assert item_page["pages"] == 2
    assert item_page["items"][0] == {
        "public_number": created_item.json()["public_number"],
        "name": "工位午睡券",
        "description": "使用后可以安心休息十分钟。",
        "price": 5,
        "stock": 3,
        "unlimited_stock": False,
        "system_key": None,
        "effect_type": None,
        "scratch_reward_min": None,
        "scratch_reward_max": None,
        "minimum_rank_order": None,
        "enabled": True,
        "category": "收藏",
        "daily_purchase_limit": 2,
    }


def test_rank_department_and_promotion_management_endpoints(app_context, client, headers):
    ranks = client.get("/internal/game/ranks", headers=headers)
    rank = ranks.json()[0]
    updated_rank = client.patch(
        f"/internal/game/ranks/{rank['id']}",
        headers=headers,
        json={
            "name": rank["name"],
            "promotion_price": rank["promotion_price"],
            "checkin_reward": 8,
            "vote_weight": rank["vote_weight"],
            "multiplayer_game_limit": rank["multiplayer_game_limit"],
            "has_group_management": rank["has_group_management"],
            "enabled": rank["enabled"],
        },
    )
    departments = client.get(
        "/internal/game/departments?page=1&page_size=20", headers=headers
    )
    created_department = client.post(
        "/internal/game/departments",
        headers=headers,
        json={"name": "运营部", "description": "负责运营。"},
    )
    app_context.repository.create_user("u1", "小明", NOW, 80)
    requested = app_context.repository.request_promotion("u1", NOW)
    requested_department = app_context.repository.request_department_change(
        "u1", "核心技术部", NOW
    )
    promotions = client.get(
        "/internal/game/promotions?state=pending&page=1&page_size=20",
        headers=headers,
    )
    department_requests = client.get(
        "/internal/game/department-requests?state=pending&page=1&page_size=20",
        headers=headers,
    )
    board = client.post(
        "/internal/game/users/u1/board-membership",
        headers=headers,
        json={"member": True},
    )

    assert ranks.status_code == 200
    assert ranks.json()[0]["name"] == "实习生"
    assert updated_rank.status_code == 200
    assert updated_rank.json()["checkin_reward"] == 8
    assert departments.status_code == 200
    assert departments.json()["items"][0]["name"] == "未分配部门"
    assert created_department.status_code == 201
    assert created_department.json()["name"] == "运营部"
    assert requested.status == "requested"
    assert promotions.status_code == 200
    assert promotions.json()["items"][0]["number"] == requested.number
    assert department_requests.status_code == 200
    assert department_requests.json()["items"][0]["number"] == requested_department.number
    assert department_requests.json()["items"][0]["target_department_name"] == "核心技术部"
    assert board.status_code == 200
    assert board.json()["rank"]["name"] == "核心董事会"


def test_game_management_returns_paginated_employees_and_items(
    app_context, client, headers
):
    for index in range(21):
        app_context.repository.create_user(
            f"u-{index}", f"员工{index}", NOW + timedelta(minutes=index), 0
        )
        app_context.repository.add_item(f"物品{index}", "说明", index, 1)

    employees = client.get("/internal/game/users?page=2&page_size=20", headers=headers)
    items = client.get("/internal/game/items?page=3&page_size=20", headers=headers)

    assert employees.status_code == 200
    assert employees.json()["page"] == 2
    assert employees.json()["page_size"] == 20
    assert employees.json()["total"] == 21
    assert employees.json()["pages"] == 2
    assert len(employees.json()["items"]) == 1
    assert employees.json()["items"][0]["employee_number"] == 1
    assert items.status_code == 200
    assert items.json()["total"] == 48
    assert items.json()["pages"] == 3
    assert len(items.json()["items"]) == 8


def test_shop_admin_activity_and_control_endpoints(app_context, headers):
    activity = app_context.client.get(
        "/internal/game/shop/activity?limit=20", headers=headers
    )
    retried = app_context.client.post(
        "/internal/game/shop/scene-jobs/00000000-0000-0000-0000-000000000099/retry",
        headers=headers,
    )
    ended = app_context.client.post(
        "/internal/game/shop/common-states/00000000-0000-0000-0000-000000000099/end",
        headers=headers,
    )

    assert activity.status_code == 200
    assert activity.json() == {
        "purchases": [],
        "uses": [],
        "consents": [],
        "scene_jobs": [],
        "common_states": [],
    }
    assert retried.json() == {"accepted": False}
    assert ended.json() == {"accepted": False}


def test_employee_balance_ledger_endpoint_is_paginated_and_protected(
    app_context, client, headers
):
    user, _ = app_context.repository.create_user("ledger-api", "流水员工", NOW, 10)
    app_context.repository.record_balance_change(
        user.id, -2, "shop", NOW + timedelta(minutes=1)
    )
    app_context.repository.record_balance_change(
        user.id, 5, "checkin", NOW + timedelta(minutes=2)
    )

    response = client.get(
        "/internal/game/users/ledger-api/balance-transactions?page=1&page_size=1",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "platform_id": "ledger-api",
        "display_name": "流水员工",
        "current_balance": 13,
        "items": [
            {
                "id": response.json()["items"][0]["id"],
                "amount": 5,
                "source": "checkin",
                "source_label": "每日打卡",
                "occurred_at": "2026-08-04T20:02:00+08:00",
                "balance_after": 13,
            }
        ],
        "page": 1,
        "page_size": 1,
        "total": 3,
        "pages": 3,
    }
    assert client.get(
        "/internal/game/users/ledger-api/balance-transactions"
    ).status_code == 401
    assert client.get(
        "/internal/game/users/missing/balance-transactions", headers=headers
    ).status_code == 404
    assert client.get(
        "/internal/game/users/ledger-api/balance-transactions?page=0", headers=headers
    ).status_code == 422


def test_employee_group_messages_can_be_filtered_by_group(
    app_context, client, headers
):
    first = app_context.repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=history-a", NOW
    )
    second = app_context.repository.create_group_chat(
        "乙群",
        "https://www.aikda.com/chat?c=history-b",
        True,
        True,
        True,
        True,
        NOW,
    )
    app_context.repository.create_user("history-user", "历史员工", NOW, 0)
    for group, message_id, content in (
        (first, "history-message-a", "甲群消息"),
        (second, "history-message-b", "乙群消息"),
    ):
        app_context.repository.accept_inbound(
            InboundMessage(
                message_id,
                "history-user",
                content,
                NOW,
                chatroom_id=group.chatroom_id,
            ),
            group_chat_id=group.id,
        )

    all_messages = client.get(
        "/internal/game/users/history-user/group-messages", headers=headers
    )
    filtered = client.get(
        "/internal/game/users/history-user/group-messages",
        params={"group_chat_id": second.id},
        headers=headers,
    )

    assert all_messages.status_code == 200
    assert {item["group_name"] for item in all_messages.json()["items"]} == {
        "主群聊",
        "乙群",
    }
    assert [item["content"] for item in filtered.json()["items"]] == ["乙群消息"]


def test_group_bot_add_request_queues_the_group_chatroom_for_worker(
    app_context, client, headers
):
    group = app_context.repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=group-for-bot", NOW
    )

    response = client.post(
        f"/internal/group-chats/{group.id}/add-bot", headers=headers
    )

    assert response.status_code == 200
    assert response.json()["command"] == "add_bot:group-for-bot"


def test_game_settings_can_be_read_and_updated(client, headers):
    initial = client.get("/internal/game/settings", headers=headers)
    updated = client.patch(
        "/internal/game/settings",
        headers=headers,
        json={
            "currency_name": "工分",
            "onboarding_bonus": 3,
            "checkin_reward": 7,
            "weekly_attendance_reward": 9,
        },
    )

    assert initial.json() == {
        "currency_name": "摸鱼币",
        "onboarding_bonus": 0,
        "checkin_reward": 5,
        "weekly_attendance_reward": 5,
        "season_title_minimum_rank_order": 8,
        "season_title_daily_reward": 5,
        "company_story_novel_url": None,
        "reset_time_label": "北京时间 00:00",
    }
    assert updated.json() == {
        "currency_name": "工分",
        "onboarding_bonus": 3,
        "checkin_reward": 7,
        "weekly_attendance_reward": 9,
        "season_title_minimum_rank_order": 8,
        "season_title_daily_reward": 5,
        "company_story_novel_url": None,
        "reset_time_label": "北京时间 00:00",
    }


def test_game_settings_store_company_story_novel_url(client, headers):
    novel_url = "https://www.ivorune.xyz/novel/66408bb3-60a0-40e1-a434-ee40efee4d27"

    response = client.patch(
        "/internal/game/settings",
        headers=headers,
        json={
            "currency_name": "摸鱼币",
            "onboarding_bonus": 0,
            "checkin_reward": 5,
            "weekly_attendance_reward": 5,
            "company_story_novel_url": novel_url,
        },
    )

    assert response.status_code == 200
    assert response.json()["company_story_novel_url"] == novel_url


def test_activity_settings_can_be_read_and_updated(client, headers):
    initial = client.get("/internal/game/activity-settings", headers=headers)
    updated = client.patch(
        "/internal/game/activity-settings",
        headers=headers,
        json={
            "rules": [
                {
                    "level": level,
                    "character_threshold": level * 10,
                    "reward": level,
                }
                for level in range(1, 11)
            ],
            "report_times": ["09:30", "18:00"],
        },
    )

    assert initial.status_code == 200
    assert initial.json()["report_times"] == ["12:00", "16:00", "20:00", "23:59"]
    assert updated.status_code == 200
    assert updated.json()["report_times"] == ["09:30", "18:00"]


def test_hide_and_seek_settings_and_scenes_are_managed_over_core_api(client, headers):
    settings = client.get("/internal/game/hide-and-seek/settings", headers=headers)
    updated = client.patch(
        "/internal/game/hide-and-seek/settings",
        headers=headers,
        json={
            "enabled": True,
            "entry_fee": 2,
            "win_reward": 5,
            "daily_limit": 3,
            "selection_timeout_minutes": 2,
        },
    )
    created = client.post(
        "/internal/game/hide-and-seek/scenes",
        headers=headers,
        json={"name": "打印区"},
    )
    scenes = client.get(
        "/internal/game/hide-and-seek/scenes?page=1&page_size=5", headers=headers
    )

    assert settings.status_code == 200
    assert settings.json()["daily_limit"] == 2
    assert updated.status_code == 200
    assert updated.json()["entry_fee"] == 2
    assert created.status_code == 201
    assert scenes.json()["total"] == 11


def test_memory_assessment_settings_are_managed_over_core_api(client, headers):
    initial = client.get("/internal/game/memory-assessment/settings", headers=headers)
    updated = client.patch(
        "/internal/game/memory-assessment/settings",
        headers=headers,
        json={
            "enabled": True,
            "single_daily_limit": 1,
            "single_recall_seconds": 4,
            "single_answer_timeout_seconds": 12,
            "single_decision_timeout_seconds": 13,
            "duel_recall_seconds": 5,
            "duel_difficulty_level": 5,
            "duel_base_pool": 6,
            "duel_wrong_freeze": 2,
            "duel_wrong_limit": 8,
            "duel_answer_timeout_minutes": 9,
            "duel_signup_timeout_minutes": 4,
            "character_set": "ABC123",
            "levels": [
                {"level": level, "answer_length": level * 2 + 3, "reward": level}
                for level in range(1, 6)
            ],
        },
    )

    assert initial.status_code == 200
    assert initial.json()["single_recall_seconds"] == 3
    assert updated.status_code == 200
    assert updated.json()["single_answer_timeout_seconds"] == 12
    assert updated.json()["single_decision_timeout_seconds"] == 13
    assert updated.json()["duel_base_pool"] == 6
    assert updated.json()["duel_signup_timeout_minutes"] == 4
    assert updated.json()["levels"][4] == {
        "level": 5,
        "answer_length": 13,
        "reward": 5,
    }


@pytest.mark.parametrize("game_type", ["liar_dice", "truth_trade"])
def test_dice_truth_admin_summary_is_public_and_force_end_is_scoped(app_context, headers, game_type):
    from dzmm_bot.core.schema import LiarDiceGameRecord, LiarDicePlayerRecord

    repository = app_context.repository
    repository.bootstrap_primary_group("https://www.aikda.com/chat?c=group-main", NOW)
    for index in range(3):
        repository.create_user(f"player-{index}", f"玩家{index}", NOW, 0)
    created = getattr(repository, f"start_{game_type}")("player-0", NOW)
    for index in (1, 2):
        getattr(repository, f"join_{game_type}")(f"player-{index}", NOW)
    if game_type == "liar_dice":
        with app_context.session_factory.begin() as session:
            game = session.get(LiarDiceGameRecord, created.game_id)
            game.state = "calling"
            game.round_number = 1
            game.current_seat = 2
            game.current_call = {"count": 3, "face": 5}
            game.turn_deadline = NOW + timedelta(seconds=120)
            players = session.scalars(select(LiarDicePlayerRecord).where(LiarDicePlayerRecord.game_id == game.id).order_by(LiarDicePlayerRecord.joined_at, LiarDicePlayerRecord.id)).all()
            for index, player in enumerate(players, 1):
                player.state = "active"
                player.seat_number = index
                player.dice = [6, 6, 6, 6, 6]
    else:
        repository.begin_truth_trade("player-0", NOW)
        repository.ask_truth_trade("player-0", "不要在后台展示的问题", NOW)
        repository.answer_truth_trade("player-1", "不要在后台展示的回答", NOW)
    response = app_context.client.get("/internal/gameplay/current", headers=headers)
    assert response.status_code == 200
    summary = response.json()["items"][0]
    assert summary["game_type"] == game_type
    assert summary["round_number"] == 1
    assert len(summary["participants"]) == 3
    assert all(player["number"] is not None and player["state"] == "active" for player in summary["participants"])
    assert summary["action_deadline"] is not None
    assert '"dice":' not in response.text
    assert '"dice_snapshot":' not in response.text
    assert "不要在后台展示" not in response.text
    if game_type == "liar_dice":
        assert summary["current_seat"] == 2
        assert summary["current_call"] == {"count": 3, "face": 5}
    else:
        assert summary["current_speaker_name"] == "玩家0"
        assert summary["responded_count"] == 1
        assert summary["expected_response_count"] == 2
    wrong_group = "00000000-0000-0000-0000-000000000002"
    wrong = app_context.client.post(f"/internal/gameplay/{wrong_group}/{game_type}/{created.game_id}/force-end", headers=headers)
    assert wrong.status_code == 409
    ended = app_context.client.post(f"/internal/gameplay/{PRIMARY_GROUP_CHAT_ID}/{game_type}/{created.game_id}/force-end", headers=headers)
    assert ended.json() == {"accepted": True}
    assert app_context.client.get("/internal/gameplay/current", headers=headers).json()["items"] == []
    repeated = app_context.client.post(f"/internal/gameplay/{PRIMARY_GROUP_CHAT_ID}/{game_type}/{created.game_id}/force-end", headers=headers)
    assert repeated.status_code == 409


@pytest.mark.parametrize("game", ["liar-dice", "truth-trade"])
@pytest.mark.parametrize("minimum", [1, 11])
def test_dice_truth_settings_reject_invalid_minimum(client, headers, game, minimum):
    settings = {"turn_seconds": 120, "enabled": True, "min_players": minimum} if game == "liar-dice" else {"question_timeout_seconds": 300, "answer_timeout_seconds": 600, "enabled": True, "min_players": minimum}
    assert client.patch(f"/internal/game/{game}/settings", headers=headers, json=settings).status_code == 422


def test_liar_dice_settings_are_managed_over_core_api(client, headers):
    initial = client.get("/internal/game/liar-dice/settings", headers=headers)
    assert initial.status_code == 200
    assert initial.json()["turn_seconds"] == 120
    assert initial.json()["enabled"] is True
    assert initial.json()["min_players"] == 2

    updated = client.patch(
        "/internal/game/liar-dice/settings",
        headers=headers,
        json={"turn_seconds": 90, "enabled": False, "min_players": 3},
    )
    assert updated.status_code == 200
    assert updated.json()["turn_seconds"] == 90
    assert updated.json()["enabled"] is False
    assert updated.json()["min_players"] == 3
    legacy = client.patch("/internal/game/liar-dice/settings", headers=headers, json={"turn_seconds": 100})
    assert legacy.json() == {"turn_seconds": 100, "enabled": False, "min_players": 3}
    assert (
        client.get("/internal/game/liar-dice/settings", headers=headers).json()[
            "turn_seconds"
        ]
        == 100
    )

    invalid = client.patch(
        "/internal/game/liar-dice/settings",
        headers=headers,
        json={"turn_seconds": 10},
    )
    assert invalid.status_code == 422


def test_truth_trade_settings_are_managed_over_core_api(client, headers):
    initial = client.get("/internal/game/truth-trade/settings", headers=headers)
    assert initial.status_code == 200
    assert initial.json() == {
        "question_timeout_seconds": 300,
        "answer_timeout_seconds": 600,
        "min_players": 2,
        "enabled": True,
    }

    updated = client.patch(
        "/internal/game/truth-trade/settings",
        headers=headers,
        json={
            "question_timeout_seconds": 120,
            "answer_timeout_seconds": 240,
            "min_players": 3,
            "enabled": False,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["question_timeout_seconds"] == 120
    assert updated.json()["answer_timeout_seconds"] == 240
    assert updated.json()["min_players"] == 3
    assert updated.json()["enabled"] is False

    invalid = client.patch(
        "/internal/game/truth-trade/settings",
        headers=headers,
        json={
            "question_timeout_seconds": 10,
            "answer_timeout_seconds": 240,
            "min_players": 3,
        },
    )
    assert invalid.status_code == 422


@pytest.mark.parametrize("tier", [0, 1, 2])
def test_custom_estrus_heat_values_round_trip_and_apply(client, headers, app_context, tier):
    from dzmm_bot.core.schema import EstrusSettingsRecord

    path = "/internal/game/estrus/settings"
    payload = client.get(path, headers=headers).json()
    payload.update(heat_value_0=3, heat_value_1=7, heat_value_2=13)
    for index in range(3):
        payload[f"heat_p{index}"] = 100 if index == tier else 0
    response = client.patch(path, headers=headers, json=payload)
    assert response.status_code == 200, response.text
    assert client.get(path, headers=headers).json()[f"heat_value_{tier}"] == (3, 7, 13)[tier]
    with app_context.session_factory() as session:
        gain, _ = app_context.repository._roll_estrus_pair(session.get(EstrusSettingsRecord, 1))
    assert gain == (3, 7, 13)[tier]


def test_estrus_settings_are_managed_over_core_api(client, headers):
    initial = client.get("/internal/game/estrus/settings", headers=headers)
    assert initial.status_code == 200
    assert initial.json()["enabled"] is True
    assert initial.json()["climax_threshold"] == 100
    assert initial.json()["heat_p0"] == 50
    assert initial.json()["coin_p0"] == 50
    assert initial.json()["chopper_coin_p0"] == 50
    assert initial.json()["chopper_coin_p1"] == 30
    assert initial.json()["chopper_coin_p2"] == 20
    assert initial.json()["coins_linked"] is True
    assert initial.json()["target_daily_limit"] == 0
    assert initial.json()["chopper_fixed_coins"] is None
    assert initial.json()["target_fixed_coins"] is None

    updated = client.patch(
        "/internal/game/estrus/settings",
        headers=headers,
        json={
            "enabled": True,
            "climax_threshold": 200,
            "heat_p0": 40,
            "heat_p1": 40,
            "heat_p2": 20,
            "coin_p0": 50,
            "coin_p1": 30,
            "coin_p2": 20,
            "chop_cooldown_seconds": 120,
            "chopper_rank_quotas": {"rank-1": 5},
            "combo_chop_enabled": True,
            "g_spot_percent": 20,
            "g_spot_heat_bonus": 15,
            "chopper_coin_p0": 10,
            "chopper_coin_p1": 20,
            "chopper_coin_p2": 70,
            "coins_linked": False,
            "target_daily_limit": 7,
            "chopper_fixed_coins": 5,
            "target_fixed_coins": 7,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["climax_threshold"] == 200
    assert updated.json()["chop_cooldown_seconds"] == 120
    assert updated.json()["chopper_rank_quotas"] == {"rank-1": 5}
    assert updated.json()["combo_chop_enabled"] is True
    assert updated.json()["g_spot_percent"] == 20
    assert updated.json()["g_spot_heat_bonus"] == 15
    assert updated.json()["chopper_coin_p0"] == 10
    assert updated.json()["chopper_coin_p1"] == 20
    assert updated.json()["chopper_coin_p2"] == 70
    assert updated.json()["coins_linked"] is False
    assert updated.json()["target_daily_limit"] == 7
    assert updated.json()["chopper_fixed_coins"] == 5
    assert updated.json()["target_fixed_coins"] == 7
    assert client.get("/internal/game/estrus/settings", headers=headers).json() == updated.json()

    bad_sum = client.patch(
        "/internal/game/estrus/settings",
        headers=headers,
        json={
            "enabled": True,
            "climax_threshold": 100,
            "heat_p0": 10,
            "heat_p1": 10,
            "heat_p2": 10,
            "coin_p0": 50,
            "coin_p1": 30,
            "coin_p2": 20,
            "chop_cooldown_seconds": 0,
        },
    )
    assert bad_sum.status_code == 422


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("chopper_coin_p0", -1),
        ("chopper_coin_p1", 101),
        ("chopper_coin_p2", 21),
        ("g_spot_percent", -1),
        ("g_spot_percent", 101),
        ("g_spot_heat_bonus", 1001),
        ("target_daily_limit", -1),
        ("target_daily_limit", 1000),
        ("coins_linked", "invalid"),
        ("chopper_fixed_coins", -1),
        ("chopper_fixed_coins", 100000),
        ("target_fixed_coins", -1),
        ("target_fixed_coins", 100000),
        ("chopper_fixed_coins", 1.5),
        ("target_fixed_coins", 1.5),
    ],
)
def test_estrus_settings_reject_invalid_deductions_and_target_limits(client, headers, field, value):
    initial = client.get("/internal/game/estrus/settings", headers=headers).json()

    response = client.patch(
        "/internal/game/estrus/settings",
        headers=headers,
        json={**initial, field: value},
    )

    assert response.status_code == 422
    assert client.get("/internal/game/estrus/settings", headers=headers).json() == initial


@pytest.mark.parametrize("amount", [None, 0, 7])
def test_estrus_fixed_coin_settings_round_trip_without_changing_linkage(client, headers, amount):
    initial = client.get("/internal/game/estrus/settings", headers=headers).json()
    payload = {**initial, "chopper_fixed_coins": amount, "target_fixed_coins": amount}

    response = client.patch("/internal/game/estrus/settings", headers=headers, json=payload)

    assert response.status_code == 200
    assert response.json() == payload
    assert response.json()["coins_linked"] is True
    assert client.get("/internal/game/estrus/settings", headers=headers).json() == payload


def test_estrus_settings_without_fixed_fields_keep_random_linked_defaults(client, headers):
    initial = client.get("/internal/game/estrus/settings", headers=headers).json()
    payload = {
        key: value for key, value in initial.items()
        if key not in {"chopper_fixed_coins", "target_fixed_coins"}
    }

    response = client.patch("/internal/game/estrus/settings", headers=headers, json=payload)

    assert response.status_code == 200
    assert response.json() == initial


def test_daily_jobs_require_the_core_token(client, headers):
    assert client.post("/internal/daily-jobs/run", json={"now": NOW.isoformat()}).status_code == 401

    response = client.post(
        "/internal/daily-jobs/run", headers=headers, json={"now": NOW.isoformat()}
    )

    assert response.status_code == 200
    assert response.json() == {"accepted": True}


def test_game_commands_list_templates_and_update_a_valid_template(client, headers):
    commands = client.get("/internal/game/commands", headers=headers).json()
    balance = next(command for command in commands if command["command"] == "/余额")

    response = client.patch(
        "/internal/game/command-templates",
        headers=headers,
        json={
            "command": "/余额",
            "scenario": "shown",
            "template": "{昵称}：{余额}",
        },
    )

    assert balance["templates"] == [
        {
            "scenario": "shown",
            "label": "查询成功",
            "template": "{昵称}，当前余额：{余额} {货币}。",
            "variables": ["{昵称}", "{余额}", "{货币}", "{日期}"],
        },
        {
            "scenario": "not_joined",
            "label": "未入职",
            "template": "请先用 /入职 名字 加入摸鱼公司。",
            "variables": ["{日期}"],
        },
    ]
    assert response.status_code == 200
    assert response.json()["template"] == "{昵称}：{余额}"


def test_game_command_template_rejects_an_unsupported_variable(client, headers):
    response = client.patch(
        "/internal/game/command-templates",
        headers=headers,
        json={
            "command": "/余额",
            "scenario": "shown",
            "template": "{商店列表}",
        },
    )

    assert response.status_code == 422


def test_personal_profile_settings_and_admin_profile_endpoints(app_context, headers):
    app_context.repository.create_user("profile-api", "档案员工", NOW, 30)

    initial = app_context.client.get(
        "/internal/game/profile-settings", headers=headers
    )
    updated = app_context.client.patch(
        "/internal/game/profile-settings",
        headers=headers,
        json={"edit_cost": 12, "shared_labor": 8, "version": 0},
    )
    shown = app_context.client.get(
        "/internal/game/users/profile-api/profile", headers=headers
    )
    saved = app_context.client.put(
        "/internal/game/users/profile-api/profile",
        headers=headers,
        json={"profile_text": "管理员填写"},
    )
    cleared = app_context.client.put(
        "/internal/game/users/profile-api/profile",
        headers=headers,
        json={"profile_text": ""},
    )

    assert initial.json() == {"edit_cost": 10, "shared_labor": 5, "version": 0}
    assert updated.json() == {"edit_cost": 12, "shared_labor": 8, "version": 1}
    assert shown.json()["profile_text"] == ""
    assert saved.json()["profile_text"] == "管理员填写"
    assert cleared.json()["profile_text"] == ""
    assert app_context.repository.find_user("profile-api").balance == 30
    assert app_context.repository.get_profile_settings().shared_labor == 8


def test_personal_profile_admin_endpoints_validate_conflicts_and_limits(app_context, headers):
    app_context.repository.create_user("profile-api", "档案员工", NOW, 30)
    first = app_context.client.patch(
        "/internal/game/profile-settings",
        headers=headers,
        json={"edit_cost": 0, "shared_labor": 99999, "version": 0},
    )
    stale = app_context.client.patch(
        "/internal/game/profile-settings",
        headers=headers,
        json={"edit_cost": 1, "shared_labor": 1, "version": 0},
    )
    too_long = app_context.client.put(
        "/internal/game/users/profile-api/profile",
        headers=headers,
        json={"profile_text": "字" * 801},
    )
    missing = app_context.client.get(
        "/internal/game/users/missing/profile", headers=headers
    )

    assert first.status_code == 200
    assert stale.status_code == 409
    assert too_long.status_code == 422
    assert missing.status_code == 404


def test_core_server_factory_enforces_local_settings_port(app_context):
    from dzmm_bot.core.app import create_server
    from dzmm_bot.runtime.settings import Settings

    settings = Settings(
        database_url="postgresql+psycopg://dzmm@localhost/dzmm",
        core_token="test-core-token",
        admin_token=None,
        browser_profile=Path("/var/lib/dzmm/browser"),
        login_url=None,
        core_api_port=18120,
        browser_cdp_port=19222,
        admin_web_port=18090,
        novnc_port=16080,
        chat_url="https://www.aikda.com/chat?c=primary-room&utm_source=env",
    )

    server = create_server(app_context.repository, settings)

    assert server.config.host == "127.0.0.1"
    assert server.config.port == settings.core_api_port
    assert app_context.repository.group_chat_bootstrap_ready() is True


def test_core_server_health_is_degraded_without_primary_group(app_context):
    from dzmm_bot.core.app import create_server
    from dzmm_bot.runtime.settings import Settings

    settings = Settings(
        database_url="postgresql+psycopg://dzmm@localhost/dzmm",
        core_token="test-core-token",
        admin_token=None,
        browser_profile=Path("/var/lib/dzmm/browser"),
        login_url=None,
        core_api_port=18120,
        browser_cdp_port=19222,
        admin_web_port=18090,
        novnc_port=16080,
        chat_url=None,
    )

    server = create_server(app_context.repository, settings)
    response = TestClient(server.config.app).get("/healthz")

    assert response.status_code == 503
    assert response.json()["database_available"] is True


def test_group_chat_crud_targets_and_runtime_api(app_context, headers):
    primary = app_context.repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=group-main", NOW
    )
    created = app_context.client.post(
        "/internal/group-chats",
        headers=headers,
        json={
            "name": "第二群",
            "chat_url": "https://www.aikda.com/chat?c=group-2&utm_source=admin",
            "listening_enabled": True,
            "games_enabled": False,
            "enabled_game_types": ["number_bomb"],
            "random_events_enabled": True,
            "announcements_enabled": False,
            "now": NOW.isoformat(),
        },
    )

    assert created.status_code == 201
    second = created.json()
    assert second["chat_url"] == "https://www.aikda.com/chat?c=group-2"
    assert second.get("enabled_game_types") == ["number_bomb"]
    assert second["runtime"]["connection_state"] == "pending"

    targets = app_context.client.get(
        "/internal/group-chats/targets", headers=headers
    )
    assert {target["chatroom_id"] for target in targets.json()} == {
        "group-main",
        "group-2",
    }
    runtime = app_context.client.post(
        "/internal/group-chats/runtime",
        headers=headers,
        json={
            "worker_id": "worker-a",
            "statuses": [
                {
                    "group_chat_id": second["id"],
                    "connection_state": "connected",
                    "last_connected_at": NOW.isoformat(),
                }
            ],
            "now": NOW.isoformat(),
        },
    )
    listed = app_context.client.get("/internal/group-chats", headers=headers)

    assert runtime.json() == {"accepted": True}
    listed_by_id = {item["id"]: item for item in listed.json()}
    assert listed_by_id[second["id"]]["runtime"]["connection_state"] == "connected"
    assert listed_by_id[str(primary.id)]["name"] == "主群聊"


def test_group_ban_operator_validation_api(app_context, headers):
    app_context.repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=group-main", NOW
    )
    response = app_context.client.post(
        "/internal/group-chats", headers=headers,
        json={
            "name": "第二群", "chat_url": "https://www.aikda.com/chat?c=group-2",
            "ban_operator_platform_ids": ["missing"], "now": NOW.isoformat(),
        },
    )
    assert response.status_code == 409


def test_group_ban_execution_api(app_context, headers):
    from dzmm_bot.core.schema import GroupBanRequestRecord
    from dzmm_bot.runtime.contracts import MessageReference

    repository = app_context.repository
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=group-main", NOW
    )
    repository.create_user("operator", "操作员", NOW, 0)
    repository.update_group_chat(group.id, ban_operator_platform_ids=["operator"], now=NOW)
    message = InboundMessage(
        "ban-api", "operator", "/ban 理由", NOW, chatroom_id="group-main",
        reference=MessageReference("target-message", "outsider", "text", text="正文"),
    )
    repository.accept_inbound(message, group.id)
    assert repository.request_group_ban(message, group.id).status == "pending"
    confirmation = InboundMessage("yes-api", "operator", "/是", NOW, chatroom_id="group-main")
    repository.accept_inbound(confirmation, group.id)
    assert repository.confirm_group_ban(confirmation, group.id).status == "queued"
    with app_context.session_factory() as session:
        request_id = session.query(GroupBanRequestRecord.id).scalar()

    began = app_context.client.post(
        f"/internal/group-bans/{request_id}/begin-execution", headers=headers,
        json={"now": NOW.isoformat()},
    )
    assert began.status_code == 200
    assert began.json() == {"chatroom_id": "group-main", "target_platform_id": "outsider"}
    completed = app_context.client.post(
        f"/internal/group-bans/{request_id}/complete", headers=headers,
        json={"outcome": "succeeded", "detail": None, "now": NOW.isoformat()},
    )
    assert completed.json() == {"accepted": True}


def test_database_backed_identifiers_reject_more_than_255_characters(
    client, headers, payload
):
    oversized = "x" * 256
    payload["platform_message_id"] = oversized

    inbound = client.post("/internal/inbound", headers=headers, json=payload)
    heartbeat = client.post(
        "/internal/heartbeat",
        headers=headers,
        json={
            "worker_id": oversized,
            "login_state": "ready",
            "recorded_at": NOW.isoformat(),
        },
    )
    sent = client.post(
        "/internal/outbound/00000000-0000-0000-0000-000000000000/sent",
        headers=headers,
        json={
            "worker_id": "worker-a",
            "lease_token": "00000000-0000-0000-0000-000000000000",
            "platform_sent_id": oversized,
            "now": NOW.isoformat(),
        },
    )

    assert inbound.status_code == 422
    assert heartbeat.status_code == 422
    assert sent.status_code == 422


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/internal/outbound/claim"),
        ("post", "/internal/outbound/00000000-0000-0000-0000-000000000000/sent"),
        ("post", "/internal/outbound/00000000-0000-0000-0000-000000000000/failed"),
        ("post", "/internal/outbound/00000000-0000-0000-0000-000000000000/retry"),
        ("post", "/internal/heartbeat"),
        ("get", "/internal/login-state"),
        ("get", "/internal/status"),
        ("get", "/internal/game/activity-settings"),
        ("patch", "/internal/game/activity-settings"),
        ("patch", "/internal/game/command-templates"),
        ("post", "/internal/daily-jobs/run"),
        ("post", "/internal/worker-commands"),
        ("post", "/internal/worker-commands/claim"),
        (
            "post",
            "/internal/worker-commands/00000000-0000-0000-0000-000000000000/complete",
        ),
    ],
)
def test_every_internal_route_requires_core_token(client, method, path):
    assert client.request(method, path, json={}).status_code == 401


def test_outbound_claim_and_fenced_sent_acknowledgement(
    app_context, headers, payload
):
    inbound = app_context.client.post(
        "/internal/inbound", headers=headers, json=payload
    ).json()
    outbound = app_context.repository.enqueue_outbound(
        inbound["message_id"], "reply"
    )

    first = app_context.client.post(
        "/internal/outbound/claim",
        headers=headers,
        json={"worker_id": "worker-a", "now": NOW.isoformat(), "lease_seconds": 30},
    ).json()
    second = app_context.client.post(
        "/internal/outbound/claim",
        headers=headers,
        json={
            "worker_id": "worker-b",
            "now": (NOW + timedelta(seconds=31)).isoformat(),
            "lease_seconds": 30,
        },
    ).json()

    stale = app_context.client.post(
        f"/internal/outbound/{outbound.id}/sent",
        headers=headers,
        json={
            "worker_id": "worker-a",
            "lease_token": first["lease_token"],
            "platform_sent_id": "stale-send",
            "now": (NOW + timedelta(seconds=32)).isoformat(),
        },
    )
    with app_context.session_factory() as session:
        persisted_after_stale = session.scalar(
            select(OutboundRecord).where(OutboundRecord.id == outbound.id)
        )
        assert persisted_after_stale.status == "leased"
        assert persisted_after_stale.lease_worker_id == "worker-b"
        assert persisted_after_stale.lease_token == UUID(second["lease_token"])
        assert persisted_after_stale.platform_sent_id is None

    fresh = app_context.client.post(
        f"/internal/outbound/{outbound.id}/sent",
        headers=headers,
        json={
            "worker_id": "worker-b",
            "lease_token": second["lease_token"],
            "platform_sent_id": "sent-1",
            "now": (NOW + timedelta(seconds=32)).isoformat(),
        },
    )

    assert first["id"] == str(outbound.id)
    assert (first["content_type"], first["image_url"], first["image_alt"]) == (
        "text", None, None,
    )
    assert first["recall_after_seconds"] is None
    assert second["id"] == str(outbound.id)
    assert stale.status_code == 200
    assert stale.json() == {"accepted": False}
    assert fresh.json() == {"accepted": True}
    assert (
        app_context.client.post(
            "/internal/outbound/claim",
            headers=headers,
            json={
                "worker_id": "worker-c",
                "now": (NOW + timedelta(seconds=63)).isoformat(),
                "lease_seconds": 30,
            },
        ).json()
        is None
    )


def test_image_outbound_claim_serializes_image_content(app_context, headers, payload):
    inbound = app_context.client.post(
        "/internal/inbound", headers=headers, json=payload
    ).json()
    outbound = app_context.repository.enqueue_image_outbound(
        inbound["message_id"], "https://cdn.example.com/profile.png", image_alt="档案形象"
    )

    claimed = app_context.client.post(
        "/internal/outbound/claim",
        headers=headers,
        json={"worker_id": "worker-a", "now": NOW.isoformat(), "lease_seconds": 30},
    ).json()

    assert claimed["id"] == str(outbound.id)
    assert (claimed["content_type"], claimed["text"], claimed["image_url"], claimed["image_alt"]) == (
        "image", "", "https://cdn.example.com/profile.png", "档案形象",
    )


def test_novel_outbound_claim_serializes_novel_content(app_context, headers, payload):
    inbound = app_context.client.post(
        "/internal/inbound", headers=headers, json=payload
    ).json()
    outbound = app_context.repository.enqueue_outbound(
        inbound["message_id"],
        "66408bb3-60a0-40e1-a434-ee40efee4d27",
        content_type="novel",
    )

    claimed = app_context.client.post(
        "/internal/outbound/claim",
        headers=headers,
        json={"worker_id": "worker-a", "now": NOW.isoformat(), "lease_seconds": 30},
    ).json()

    assert (claimed["id"], claimed["content_type"], claimed["text"]) == (
        str(outbound.id), "novel", "66408bb3-60a0-40e1-a434-ee40efee4d27",
    )


def test_profile_image_upload_internal_api_claims_and_completes(app_context, headers):
    app_context.repository.create_user("upload-player", "上传玩家", NOW, 30)
    app_context.repository.set_personal_profile_by_admin("upload-player", "个人介绍")
    created = app_context.client.post(
        "/internal/game/users/upload-player/profile-image-uploads",
        headers=headers,
        json={
            "temp_path": "/tmp/profile.png", "original_filename": "profile.png",
            "mime_type": "image/png", "now": NOW.isoformat(),
        },
    )
    task_id = created.json()["id"]

    claimed = app_context.client.post(
        "/internal/profile-image-uploads/claim",
        headers=headers,
        json={"worker_id": "worker-a", "now": NOW.isoformat(), "lease_seconds": 30},
    )
    claim = claimed.json()
    completed = app_context.client.post(
            f"/internal/profile-image-uploads/{task_id}/completed",
        headers=headers,
        json={
            "worker_id": "worker-a", "lease_token": claim["lease_token"],
            "result_url": "https://cdn.example.com/profile.png",
            "now": NOW.isoformat(),
        },
    )

    assert claimed.status_code == 200
    assert created.json()["status"] == "pending"
    assert (claim["id"], claim["temp_path"], claim["mime_type"]) == (
        task_id, "/tmp/profile.png", "image/png",
    )
    assert completed.json() == {"accepted": True}
    status_response = app_context.client.get(
        f"/internal/profile-image-uploads/{task_id}", headers=headers
    )
    assert status_response.json()["status"] == "completed"
    assert app_context.repository.find_user("upload-player").profile_image_url == (
        "https://cdn.example.com/profile.png"
    )
    cleanup_claim = app_context.client.post(
        "/internal/profile-image-cleanups/claim",
        headers=headers,
        json={
            "worker_id": "worker-a",
            "now": (NOW + timedelta(seconds=1)).isoformat(),
            "lease_seconds": 30,
        },
    ).json()
    cleaned = app_context.client.post(
        f"/internal/profile-image-cleanups/{task_id}/completed",
        headers=headers,
        json={
            "worker_id": "worker-a",
            "lease_token": cleanup_claim["lease_token"],
            "now": (NOW + timedelta(seconds=2)).isoformat(),
        },
    )
    assert cleanup_claim["temp_path"] == "/tmp/profile.png"
    assert cleaned.json() == {"accepted": True}
    assert app_context.repository.get_profile_image_upload(task_id).temp_path == ""


def test_outbound_sent_requires_all_fencing_fields(client, headers):
    response = client.post(
        "/internal/outbound/00000000-0000-0000-0000-000000000000/sent",
        headers=headers,
        json={"platform_sent_id": "sent-1"},
    )

    assert response.status_code == 422
    assert {error["loc"][-1] for error in response.json()["detail"]} == {
        "worker_id",
        "lease_token",
        "now",
    }


def test_outbound_failed_releases_the_current_lease(app_context, headers, payload):
    inbound = app_context.client.post(
        "/internal/inbound", headers=headers, json=payload
    ).json()
    outbound = app_context.repository.enqueue_outbound(inbound["message_id"], "reply")
    claim = app_context.client.post(
        "/internal/outbound/claim",
        headers=headers,
        json={"worker_id": "worker-a", "now": NOW.isoformat(), "lease_seconds": 30},
    ).json()

    response = app_context.client.post(
        f"/internal/outbound/{outbound.id}/failed",
        headers=headers,
        json={
            "worker_id": "worker-a",
            "lease_token": claim["lease_token"],
            "now": NOW.isoformat(),
        },
    )

    assert response.json() == {"accepted": True}
    with app_context.session_factory() as session:
        assert session.get(OutboundRecord, outbound.id).status == "failed"


def test_outbound_retry_releases_the_current_lease_after_its_delay(
    app_context, headers, payload
):
    inbound = app_context.client.post(
        "/internal/inbound", headers=headers, json=payload
    ).json()
    outbound = app_context.repository.enqueue_outbound(inbound["message_id"], "reply")
    claim = app_context.client.post(
        "/internal/outbound/claim",
        headers=headers,
        json={"worker_id": "worker-a", "now": NOW.isoformat(), "lease_seconds": 30},
    ).json()

    response = app_context.client.post(
        f"/internal/outbound/{outbound.id}/retry",
        headers=headers,
        json={
            "worker_id": "worker-a",
            "lease_token": claim["lease_token"],
            "now": NOW.isoformat(),
        },
    )
    before_due = app_context.client.post(
        "/internal/outbound/claim",
        headers=headers,
        json={
            "worker_id": "worker-b",
            "now": (NOW + timedelta(seconds=4)).isoformat(),
            "lease_seconds": 30,
        },
    )
    retried = app_context.client.post(
        "/internal/outbound/claim",
        headers=headers,
        json={
            "worker_id": "worker-b",
            "now": (NOW + timedelta(seconds=5)).isoformat(),
            "lease_seconds": 30,
        },
    ).json()

    assert response.json() == {"accepted": True}
    assert before_due.json() is None
    assert retried["id"] == str(outbound.id)


def test_heartbeat_updates_login_state_and_health_age(app_context, headers):
    before = app_context.client.get("/healthz")
    heartbeat = app_context.client.post(
        "/internal/heartbeat",
        headers=headers,
        json={
            "worker_id": "worker-a",
            "login_state": "ready",
            "listening": False,
            "bot_delivery_state": "captcha_required",
            "bot_delivery_error": "captcha_required",
            "recorded_at": (NOW - timedelta(seconds=12)).isoformat(),
        },
    )
    login_state = app_context.client.get(
        "/internal/login-state", headers=headers
    )
    after = app_context.client.get("/healthz")

    assert before.json() == {
        "database_available": True,
        "latest_worker_heartbeat_age_seconds": None,
    }
    assert heartbeat.status_code == 200
    assert heartbeat.json() == {
        "worker_id": "worker-a",
        "login_state": "ready",
        "listening": False,
        "listening_desired": True,
        "bot_delivery_state": "captcha_required",
        "bot_delivery_error": "captcha_required",
        "recorded_at": "2026-08-04T19:59:48+08:00",
    }
    assert login_state.json() == heartbeat.json()
    assert after.json() == {
        "database_available": True,
        "latest_worker_heartbeat_age_seconds": 12.0,
    }
    assert "token" not in after.text.lower()


def test_health_reports_database_unavailability_without_details(app_context):
    app_context.engine.dispose()

    response = app_context.client.get("/healthz")

    assert response.status_code == 503
    assert response.json() == {
        "database_available": False,
        "latest_worker_heartbeat_age_seconds": None,
    }


def test_internal_status_returns_real_queue_counts_and_latest_heartbeat(
    app_context, headers, payload
):
    inbound = app_context.client.post(
        "/internal/inbound", headers=headers, json=payload
    ).json()
    app_context.repository.enqueue_outbound(inbound["message_id"], "reply")
    app_context.client.post(
        "/internal/heartbeat",
        headers=headers,
        json={
            "worker_id": "worker-a",
            "login_state": "auth_required",
            "listening": False,
            "bot_delivery_state": "captcha_required",
            "bot_delivery_error": "captcha_required",
            "recorded_at": NOW.isoformat(),
        },
    )
    app_context.repository.enqueue_worker_command("pause_listening")

    response = app_context.client.get("/internal/status", headers=headers)

    assert response.status_code == 200
    assert response.json() == {
        "state": "auth_required",
        "listening": False,
        "listening_desired": False,
        "bot_delivery_state": "captcha_required",
        "bot_delivery_error": "captcha_required",
        "last_heartbeat": "2026-08-04T20:00:00+08:00",
        "queue_counts": {
            "inbound_accepted": 1,
            "outbound_pending": 1,
            "worker_commands_pending": 1,
        },
    }


@pytest.mark.parametrize(
    "command",
    [
        "pause_listening",
        "resume_listening",
        "restart_browser",
        "start_auth",
        "finish_auth",
        "retract_test",
    ],
)
def test_allowed_worker_command_can_be_enqueued(client, headers, command):
    response = client.post(
        "/internal/worker-commands", headers=headers, json={"command": command}
    )

    assert response.status_code == 200
    assert response.json()["command"] == command
    assert response.json()["status"] == "pending"


def test_unknown_worker_command_is_rejected(client, headers):
    response = client.post(
        "/internal/worker-commands",
        headers=headers,
        json={"command": "delete_profile"},
    )

    assert response.status_code == 422


def test_worker_command_claim_and_fenced_completion(app_context, headers):
    command = app_context.client.post(
        "/internal/worker-commands",
        headers=headers,
        json={"command": "restart_browser"},
    ).json()
    first = app_context.client.post(
        "/internal/worker-commands/claim",
        headers=headers,
        json={"worker_id": "worker-a", "now": NOW.isoformat(), "lease_seconds": 30},
    ).json()
    second = app_context.client.post(
        "/internal/worker-commands/claim",
        headers=headers,
        json={
            "worker_id": "worker-b",
            "now": (NOW + timedelta(seconds=31)).isoformat(),
            "lease_seconds": 30,
        },
    ).json()

    stale = app_context.client.post(
        f"/internal/worker-commands/{command['id']}/complete",
        headers=headers,
        json={
            "worker_id": "worker-a",
            "lease_token": first["lease_token"],
            "status": "completed",
            "now": (NOW + timedelta(seconds=32)).isoformat(),
        },
    )
    with app_context.session_factory() as session:
        persisted_after_stale = session.scalar(
            select(WorkerCommandRecord).where(
                WorkerCommandRecord.id == UUID(command["id"])
            )
        )
        assert persisted_after_stale.status == "leased"
        assert persisted_after_stale.lease_worker_id == "worker-b"
        assert persisted_after_stale.lease_token == UUID(second["lease_token"])
        assert persisted_after_stale.completed_at is None

    fresh = app_context.client.post(
        f"/internal/worker-commands/{command['id']}/complete",
        headers=headers,
        json={
            "worker_id": "worker-b",
            "lease_token": second["lease_token"],
            "status": "completed",
            "now": (NOW + timedelta(seconds=32)).isoformat(),
        },
    )

    assert first["id"] == command["id"]
    assert second["id"] == command["id"]
    assert stale.json() == {"accepted": False}
    assert fresh.json() == {"accepted": True}
    assert (
        app_context.client.post(
            "/internal/worker-commands/claim",
            headers=headers,
            json={
                "worker_id": "worker-c",
                "now": (NOW + timedelta(seconds=63)).isoformat(),
                "lease_seconds": 30,
            },
        ).json()
        is None
    )


def test_worker_command_completion_requires_all_fencing_fields(client, headers):
    response = client.post(
        "/internal/worker-commands/00000000-0000-0000-0000-000000000000/complete",
        headers=headers,
        json={"status": "completed"},
    )

    assert response.status_code == 422
    assert {error["loc"][-1] for error in response.json()["detail"]} == {
        "worker_id",
        "lease_token",
        "now",
    }


def test_random_event_settings_are_available_through_internal_api(client, headers, app_context):
    group = app_context.repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=api-event-origin", NOW
    )
    group_id = str(group.id)
    invite_urls = {group_id: "https://www.aikda.com/invite/event-code"}
    response = client.patch(
        "/internal/game/random-events/settings",
        headers=headers,
        json={
            "schedule_times": ["10:00", "14:00"],
            "signup_notice_template": "可选身份：{可选身份}",
            "signup_timeout_minutes": 15,
            "reminder_interval_minutes": 5,
            "signup_allowed_commands": ["/加入", "/退出", "/打卡"],
            "in_progress_allowed_commands": ["/退出", "/打卡"],
            "blocked_message": "当前有随机事件发生，监事不会处理。",
            "global_completion_reward": 50,
            "tipping_duration_seconds": 75,
            "signup_notice_group_ids": [group_id],
            "signup_invite_urls": invite_urls,
        },
    )

    assert response.status_code == 200
    assert response.json()["schedule_times"] == ["10:00", "14:00"]
    assert response.json()["signup_allowed_commands"] == ["/加入", "/退出", "/打卡"]
    assert response.json()["in_progress_allowed_commands"] == ["/退出", "/打卡"]
    assert response.json()["global_completion_reward"] == 50
    assert response.json()["tipping_duration_seconds"] == 75
    assert response.json()["signup_notice_group_ids"] == [group_id]
    assert response.json()["signup_invite_urls"] == invite_urls
    invalid_group = client.patch(
        "/internal/game/random-events/settings",
        headers=headers,
        json={**response.json(), "signup_notice_group_ids": ["00000000-0000-0000-0000-000000000042"]},
    )
    assert invalid_group.status_code == 422
    invalid_invite = client.patch(
        "/internal/game/random-events/settings",
        headers=headers,
        json={**response.json(), "signup_invite_urls": {group_id: group.chat_url}},
    )
    assert invalid_invite.status_code == 422
    refreshed = client.get("/internal/game/random-events/settings", headers=headers).json()
    assert refreshed["signup_notice_group_ids"] == [group_id]
    assert refreshed["signup_invite_urls"] == invite_urls
    for duration in (9, 3601):
        invalid = client.patch(
            "/internal/game/random-events/settings",
            headers=headers,
            json={
                **response.json(),
                "tipping_duration_seconds": duration,
            },
        )
        assert invalid.status_code == 422


def test_random_event_tipping_is_visible_in_gameplay_and_event_details(
    app_context, headers
):
    from dzmm_bot.core.schema import OutboundRecord, RandomEventRecord
    from dzmm_bot.runtime.contracts import InboundMessage

    repository = app_context.repository
    now = NOW.astimezone(ZoneInfo("Asia/Shanghai"))
    repository.create_random_event_scene(
        "茶水间", "报名", ["正式开始。"], 1, 1, [("员工", 1)]
    )
    repository.set_random_event_settings(
        [now.strftime("%H:%M")],
        "{可选身份}",
        15,
        5,
        tipping_duration_seconds=120,
    )
    repository.create_user("api-tip-target", "接口收款人", now, 0)
    repository.create_user("api-tip-donor", "接口打赏人", now, 10)
    schedule = repository.schedule_random_events(now)[0]
    repository.run_random_event_jobs(now)
    with app_context.session_factory.begin() as session:
        event = session.scalar(
            select(RandomEventRecord).where(RandomEventRecord.state == "signup")
        )
        assert event is not None
        assert event.signup_notice_outbound_id is not None
        notice = session.get(OutboundRecord, event.signup_notice_outbound_id)
        assert notice is not None
        notice.status = "sent"
    assert repository.join_random_event("api-tip-target", "员工", now) == "started"
    assert repository.leave_random_event("api-tip-target", now) == "left_without_reward"
    repository.accept_inbound(
        InboundMessage(
            "api-tip-message",
            "api-tip-donor",
            "/打赏 接口收款人 3",
            now,
        )
    )
    assert repository.tip_random_event(
        "api-tip-donor", "接口收款人", 3, "api-tip-message", now
    ).status == "tipped"

    current = app_context.client.get("/internal/gameplay/current", headers=headers)
    details = app_context.client.get(
        f"/internal/game/random-events/today/{schedule.id}/details",
        headers=headers,
    )

    assert current.status_code == 200
    gameplay = current.json()["items"][0]
    assert gameplay["state"] == "tipping"
    assert gameplay["tipping_deadline"] == (
        now + timedelta(seconds=120)
    ).isoformat()
    assert gameplay["tip_total"] == 3
    assert [item["display_name"] for item in gameplay["participants"]] == [
        "接口收款人"
    ]
    assert details.json()["tips"] == [
        {
            "sender_display_name": "接口打赏人",
            "recipient_display_name": "接口收款人",
            "amount": 3,
            "created_at": now.isoformat(),
        }
    ]


def test_random_event_scene_is_created_through_internal_api(client, headers):
    response = client.post(
        "/internal/game/random-events/scenes",
        headers=headers,
        json={
            "name": "茶水间",
            "signup_text": "今天的公司茶水间随机事件来啦，快点加入吧。",
            "openings": ["咖啡机突然发出一声巨响。"],
            "reward": 30,
            "target_rounds": 15,
            "seats": [{"role": "员工", "capacity": 2}],
        },
    )

    assert response.status_code == 201
    assert response.json()["signup_text"] == "今天的公司茶水间随机事件来啦，快点加入吧。"
    assert response.json()["openings"] == ["咖啡机突然发出一声巨响。"]
    assert response.json()["seats"] == [{"role": "员工", "capacity": 2}]


def test_random_event_scene_duplicate_name_returns_clear_validation_error(client, headers):
    payload = {
        "name": "茶水间",
        "signup_text": "今天的公司茶水间随机事件来啦，快点加入吧。",
        "openings": ["咖啡机突然发出一声巨响。"],
        "reward": 30,
        "target_rounds": 15,
        "seats": [{"role": "员工", "capacity": 2}],
    }
    assert (
        client.post(
            "/internal/game/random-events/scenes", headers=headers, json=payload
        ).status_code
        == 201
    )

    response = client.post(
        "/internal/game/random-events/scenes", headers=headers, json=payload
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "场景名称已存在"


def test_random_event_scene_requires_a_formal_opening(client, headers):
    response = client.post(
        "/internal/game/random-events/scenes",
        headers=headers,
        json={
            "name": "茶水间",
            "signup_text": "今天的公司茶水间随机事件来啦，快点加入吧。",
            "openings": [],
            "reward": 30,
            "target_rounds": 15,
            "seats": [{"role": "员工", "capacity": 2}],
        },
    )

    assert response.status_code == 422


def test_random_event_scene_api_returns_named_events(client, headers):
    response = client.post(
        "/internal/game/random-events/scenes",
        headers=headers,
        json={
            "name": "茶水间",
            "signup_text": "报名",
            "events": [{"name": "咖啡事故", "opening_text": "开场"}],
            "reward": 30,
            "target_rounds": 15,
            "seats": [{"role": "员工", "capacity": 1}],
        },
    )

    assert response.status_code == 201
    assert response.json()["events"] == [{"name": "咖啡事故", "opening_text": "开场"}]


def test_today_random_event_can_be_added_and_removed_through_internal_api(
    client, headers, app_context
):
    repository = app_context.repository
    primary = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=manual-event-main", NOW
    )
    target = repository.create_group_chat(
        "活动测试群", "https://www.aikda.com/chat?c=manual-event-target",
        True, True, True, True, NOW,
    )
    disabled = repository.create_group_chat(
        "未开启随机事件群", "https://www.aikda.com/chat?c=manual-event-disabled",
        True, True, False, True, NOW,
    )
    scene = client.post(
        "/internal/game/random-events/scenes",
        headers=headers,
        json={
            "name": "茶水间",
            "signup_text": "报名",
            "events": [{"name": "咖啡事故", "opening_text": "开场"}],
            "reward": 30,
            "target_rounds": 15,
            "seats": [{"role": "员工", "capacity": 1}],
        },
    ).json()

    path = "/internal/game/random-events/today"
    payload = {
        "scene_id": scene["id"],
        "event_name": "咖啡事故",
        "scheduled_at": "2026-08-04T21:00:00+08:00",
    }
    assert client.post(path, headers=headers, json=payload).status_code == 422
    invalid_group = client.post(
        path, headers=headers, json={**payload, "group_chat_id": str(disabled.id)}
    )
    assert invalid_group.status_code == 422
    created = client.post(
        path, headers=headers, json={**payload, "group_chat_id": str(target.id)}
    )

    assert created.status_code == 200
    assert created.json()["scene_name"] == "茶水间"
    assert created.json()["event_name"] == "咖啡事故"
    assert created.json()["group_chat_id"] == str(target.id)
    assert repository.list_today_random_event_schedules(NOW, primary.id) == []
    schedule, = repository.list_today_random_event_schedules(NOW, target.id)
    assert str(schedule.id) == created.json()["id"]
    assert client.delete(
        f"/internal/game/random-events/today/{created.json()['id']}", headers=headers
    ).json() == {"accepted": True}


def test_random_event_history_api_returns_filtered_paginated_results(
    app_context, headers
):
    group = app_context.repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=history-api", NOW
    )
    with app_context.session_factory.begin() as session:
        ended = RandomEventScheduleRecord(
            group_chat_id=group.id,
            event_date=(NOW - timedelta(days=2)).date(),
            scheduled_at=NOW - timedelta(days=2),
            status="ended",
            scene_name="历史场景",
            event_name="历史事件",
            created_at=NOW - timedelta(days=2),
        )
        session.add(ended)
        session.flush()
        session.add(
            RandomEventRecord(
                group_chat_id=group.id,
                schedule_id=ended.id,
                group_key=str(group.id),
                state="ended",
                scene_name="历史场景",
                event_name="历史事件",
                signup_text="报名",
                formal_opening_text="开场",
                reward=1,
                target_rounds=1,
                signup_deadline=NOW - timedelta(days=2),
                started_at=NOW - timedelta(days=2),
                ended_at=NOW - timedelta(days=2) + timedelta(minutes=5),
            )
        )
        session.add(
            RandomEventScheduleRecord(
                group_chat_id=group.id,
                event_date=(NOW - timedelta(days=1)).date(),
                scheduled_at=NOW - timedelta(days=1),
                status="skipped",
                scene_name="跳过场景",
                event_name="跳过事件",
                created_at=NOW - timedelta(days=1),
            )
        )

    response = app_context.client.get(
        "/internal/game/random-events/history",
        headers=headers,
        params={
            "page": 1,
            "page_size": 10,
            "status": "ended",
            "group_chat_id": str(group.id),
            "start_date": (NOW - timedelta(days=3)).date().isoformat(),
            "end_date": (NOW - timedelta(days=1)).date().isoformat(),
        },
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["pages"] == 1
    assert response.json()["items"][0]["event_name"] == "历史事件"
    assert response.json()["items"][0]["has_details"] is True


def test_trigger_random_event_rejects_active_game_through_internal_api(
    app_context, headers
):
    repository = app_context.repository
    repository.create_user("u1", "小明", NOW, 0)
    repository.start_memory_assessment_single("u1", NOW)
    repository.create_random_event_scene(
        "茶水间",
        "报名",
        [{"name": "咖啡事故", "opening_text": "开场"}],
        1,
        1,
        [("员工", 1)],
    )
    repository.set_random_event_settings(["20:00"], "{可选身份}", 15, 5)
    schedule = repository.schedule_random_events(NOW)[0]

    response = app_context.client.post(
        f"/internal/game/random-events/today/{schedule.id}/trigger", headers=headers
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "当前有游戏进行中"}
    assert repository.list_today_random_event_schedules(NOW)[0].status == "pending"


def _enable_random_event_vote(repository):
    settings = repository.get_random_event_settings()
    repository.set_random_event_settings(
        settings.schedule_times,
        settings.signup_notice_template,
        settings.signup_timeout_minutes,
        settings.reminder_interval_minutes,
        vote_enabled=True,
    )


def test_random_event_vote_report_and_admin_actions(app_context, headers):
    """后台看票型、强制截止、手动指定与作废。"""
    repository = app_context.repository
    client = app_context.client
    _enable_random_event_vote(repository)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=event-vote-admin", NOW
    )
    repository.create_user("vote-1", "投票甲", NOW, 100)
    repository.create_user("vote-2", "投票乙", NOW, 100)
    for name in ("甲", "乙", "丙"):
        repository.create_random_event_scene(
            name, "报名", ["开场"], 6, 3, [("主持", 1)]
        )
    target = NOW + timedelta(hours=3)
    with app_context.session_factory.begin() as session:
        session.add(
            RandomEventScheduleRecord(
                group_chat_id=group.id,
                event_date=target.date(),
                scheduled_at=target,
                status="pending",
            )
        )
    view = repository.create_random_event_poll(NOW)
    repository.cast_random_event_vote("vote-1", 1, NOW)
    repository.cast_random_event_vote("vote-2", 1, NOW)
    repository.cast_random_event_vote("vote-1", 2, NOW)

    assert (
        client.get("/internal/game/random-events/vote").status_code == 401
    )
    report = client.get(
        "/internal/game/random-events/vote", headers=headers
    ).json()["poll"]

    assert report["status"] == "open"
    assert report["group_name"] == group.name
    assert report["total_votes"] == 2
    assert [item["position"] for item in report["candidates"]] == [1, 2, 3, 4]
    assert [item["votes"] for item in report["candidates"]] == [1, 1, 0, 0]
    assert report["candidates"][0]["voters"] == ["投票乙"]
    assert report["candidates"][1]["voters"] == ["投票甲"]
    assert report["candidates"][3]["vacant"] is True
    assert report["candidates"][3]["source"] == "ad_slot"
    assert report["winner_position"] is None

    overridden = client.post(
        "/internal/game/random-events/vote/close",
        headers=headers,
        json={"winner_position": 3},
    ).json()["poll"]

    assert overridden["status"] == "closed"
    assert overridden["winner_position"] == 3
    assert overridden["fallback_reason"] == "manual"
    assert view is not None


def test_random_event_vote_can_be_cancelled_from_the_admin(app_context, headers):
    repository = app_context.repository
    client = app_context.client
    _enable_random_event_vote(repository)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=event-vote-cancel", NOW
    )
    for name in ("甲", "乙", "丙"):
        repository.create_random_event_scene(
            name, "报名", ["开场"], 6, 3, [("主持", 1)]
        )
    target = NOW + timedelta(hours=3)
    with app_context.session_factory.begin() as session:
        session.add(
            RandomEventScheduleRecord(
                group_chat_id=group.id,
                event_date=target.date(),
                scheduled_at=target,
                status="pending",
            )
        )
    repository.create_random_event_poll(NOW)

    cancelled = client.post(
        "/internal/game/random-events/vote/cancel", headers=headers
    ).json()["poll"]

    assert cancelled["status"] == "cancelled"

def test_random_event_vote_settings_round_trip(client, headers):
    """七个投票配置项要能从后台读、改、并把越界值挡回去。"""
    path = "/internal/game/random-events/settings"
    initial = client.get(path, headers=headers).json()
    assert initial["vote_enabled"] is False
    assert initial["vote_close_offset_minutes"] == 10
    assert initial["vote_broadcast_interval_minutes"] == 30
    assert initial["vote_random_candidates"] == 3
    assert initial["vote_ad_slot_limit"] == 1
    assert initial["vote_fallback_minutes"] == 30
    assert initial["vote_allow_change"] is True

    updated = client.patch(
        path,
        headers=headers,
        json={
            "schedule_times": initial["schedule_times"],
            "signup_notice_template": initial["signup_notice_template"],
            "signup_timeout_minutes": initial["signup_timeout_minutes"],
            "reminder_interval_minutes": initial["reminder_interval_minutes"],
            "signup_allowed_commands": initial["signup_allowed_commands"],
            "in_progress_allowed_commands": initial["in_progress_allowed_commands"],
            "blocked_message": initial["blocked_message"],
            "vote_close_offset_minutes": 15,
            "vote_broadcast_interval_minutes": 45,
            "vote_random_candidates": 4,
            "vote_ad_slot_limit": 0,
            "vote_fallback_minutes": 20,
            "vote_allow_change": False,
            "vote_enabled": False,
        },
    )

    assert updated.status_code == 200
    body = updated.json()
    assert body["vote_close_offset_minutes"] == 15
    assert body["vote_broadcast_interval_minutes"] == 45
    assert body["vote_random_candidates"] == 4
    assert body["vote_ad_slot_limit"] == 0
    assert body["vote_fallback_minutes"] == 20
    assert body["vote_allow_change"] is False
    assert body["vote_enabled"] is False

    rejected = client.patch(
        path,
        headers=headers,
        json={
            "schedule_times": initial["schedule_times"],
            "signup_notice_template": initial["signup_notice_template"],
            "signup_timeout_minutes": initial["signup_timeout_minutes"],
            "reminder_interval_minutes": initial["reminder_interval_minutes"],
            "signup_allowed_commands": initial["signup_allowed_commands"],
            "in_progress_allowed_commands": initial["in_progress_allowed_commands"],
            "blocked_message": initial["blocked_message"],
            "vote_random_candidates": 99,
        },
    )
    assert rejected.status_code == 422


def test_closing_a_vote_is_not_allowed_before_its_deadline(app_context, headers):
    """自动定稿只在截止后发生；后台要提前结束必须显式 force。"""
    repository = app_context.repository
    _enable_random_event_vote(repository)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=vote-settings", NOW
    )
    for name in ("甲", "乙", "丙"):
        repository.create_random_event_scene(
            name, "报名", ["开场"], 6, 3, [("主持", 1)]
        )
    target = NOW + timedelta(hours=3)
    with app_context.session_factory.begin() as session:
        session.add(
            RandomEventScheduleRecord(
                group_chat_id=group.id,
                event_date=target.date(),
                scheduled_at=target,
                status="pending",
            )
        )
    repository.create_random_event_poll(NOW)

    assert repository.close_random_event_poll(NOW).status == "not_due"
    assert repository.close_random_event_poll(NOW, force=True).status == "closed"

def test_random_event_vote_end_to_end(app_context, headers):
    """开投 → 投票 → 播报 → 定稿 → 预告 → 开演，全走两个真实入口。"""
    from dzmm_bot.core.company_lottery import BEIJING

    repository = app_context.repository
    client = app_context.client
    _enable_random_event_vote(repository)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=vote-e2e", NOW
    )
    repository.create_user("vote-e2e-1", "投票甲", NOW, 100)
    repository.create_user("vote-e2e-2", "投票乙", NOW, 100)
    for name in ("候选甲", "候选乙", "候选丙"):
        repository.create_random_event_scene(
            name, "报名", ["开场"], 6, 3, [("主持", 1)]
        )
    # 只留一个当日晚间场次，让目标场次确定
    repository.set_random_event_settings(["23:59"], "{可选身份}", 15, 5)

    def tick(when):
        response = client.post(
            "/internal/daily-jobs/run", headers=headers, json={"now": when.isoformat()}
        )
        assert response.status_code == 200

    def outbound():
        from dzmm_bot.core.schema import OutboundRecord

        with app_context.session_factory() as session:
            return list(
                session.scalars(
                    select(OutboundRecord.text).order_by(
                        OutboundRecord.reply_index, OutboundRecord.created_at
                    )
                )
            )

    def send(message_id, sender, content, when):
        response = client.post(
            "/internal/inbound",
            headers=headers,
            json={
                "platform_message_id": message_id,
                "sender_platform_id": sender,
                "content": content,
                "received_at": when.isoformat(),
                "chatroom_id": group.chatroom_id,
            },
        )
        assert response.status_code == 200

    beijing = NOW.astimezone(BEIJING)
    open_tick = beijing.replace(hour=20, minute=0)
    close_tick = beijing.replace(hour=23, minute=49)
    preview_tick = beijing.replace(hour=23, minute=54)
    start_tick = beijing.replace(hour=23, minute=59)

    # 开投：上一场结束（这里没有上一场，直接开投）
    tick(open_tick)
    opened = "\n".join(outbound())
    assert "【事件投票】" in opened
    assert "优选投稿位待定" in opened
    assert "候选甲" in opened or "候选乙" in opened or "候选丙" in opened

    # 投票（两个人投同一个候选）
    report = repository.random_event_poll_report()
    target = next(c for c in report.candidates if not c.vacant)
    send("vote-e2e-a", "vote-e2e-1", f"/事件投票 {target.position}", open_tick)
    send("vote-e2e-b", "vote-e2e-2", f"/事件投票 {target.position}", open_tick)
    assert repository.random_event_poll_report().total_votes == 2

    # 播报（半小时间隔后）
    tick(open_tick + timedelta(minutes=45))
    assert any("票型" in text for text in outbound())

    # 截止定稿
    tick(close_tick)
    closed = repository.random_event_poll_report()
    assert closed.status == "closed"
    assert closed.winner_position == target.position
    assert any("【事件投票·结果】" in text for text in outbound())

    # 预告：此时事件名已经定稿
    tick(preview_tick)
    texts = outbound()
    result_index = next(i for i, text in enumerate(texts) if "【事件投票·结果】" in text)
    notice_index = next(i for i, text in enumerate(texts) if "【随机事件预告】" in text)
    assert result_index < notice_index
    assert target.scene_name in texts[notice_index]

    # 开演：报名中
    tick(start_tick)
    assert repository.current_company_lottery_round() is not None
    assert any("报名" in text for text in outbound())

def test_birthday_settings_are_managed_over_core_api(client, headers):
    initial = client.get("/internal/game/birthday/settings", headers=headers)
    payload = dict(initial.json())
    payload.update(
        {
            "enabled": False,
            "greet_times": ["08:30", "18:00"],
            "preview_enabled": False,
            "preview_time": "21:00",
            "gift_amount": 30,
            "same_day_backfill": False,
            "edit_limit_per_year": 2,
            "checkin_multiplier": 3,
            "shop_discount_percent": 90,
            "lottery_free_tickets": 2,
            "event_reward_bonus_percent": 100,
            "tips_enabled": False,
            "tip_max_amount": 50,
            "tip_window_minutes": 30,
            "anniversary_enabled": False,
            "greet_template": "生日快乐，{寿星}！",
            "preview_template": "明天是 {寿星} 的生日。",
            "tips_summary_template": "{寿星} 收到 {随礼总额} 摸鱼币。",
        }
    )
    updated = client.patch(
        "/internal/game/birthday/settings", headers=headers, json=payload
    )
    rejected = client.patch(
        "/internal/game/birthday/settings",
        headers=headers,
        json={**payload, "shop_discount_percent": 0},
    )

    assert initial.status_code == 200
    assert initial.json()["enabled"] is True
    assert initial.json()["greet_times"] == ["09:00", "12:00", "17:00"]
    assert initial.json()["gift_amount"] == 20
    assert initial.json()["lottery_free_tickets"] == 5
    assert updated.status_code == 200
    assert updated.json()["enabled"] is False
    assert updated.json()["greet_times"] == ["08:30", "18:00"]
    assert updated.json()["shop_discount_percent"] == 90
    assert rejected.status_code == 422


def test_birthday_settings_reject_a_malformed_time(client, headers):
    initial = client.get("/internal/game/birthday/settings", headers=headers)
    payload = dict(initial.json())
    payload["greet_times"] = ["9点"]

    rejected = client.patch(
        "/internal/game/birthday/settings", headers=headers, json=payload
    )

    assert rejected.status_code == 422

def test_birthday_members_and_manual_greet_over_core_api(
    client, headers, app_context
):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from sqlalchemy import select

    from dzmm_bot.core.schema import BirthdayGreetingRecord, UserRecord

    repository = app_context.repository
    now = datetime(2026, 9, 17, 10, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
    repository.create_user("birthday-1", "小明", now, 0)
    repository.create_user("birthday-2", "小红", now, 0)
    repository.set_employee_birthday("birthday-1", "9-17", now)
    settings = repository.get_birthday_settings()
    from dataclasses import replace

    repository.set_birthday_settings(**vars(replace(settings, enabled=True)))

    members = client.get(
        "/internal/game/birthday/members",
        headers=headers,
        params={"now": now.isoformat()},
    )
    dry = client.post(
        "/internal/game/birthday/greet",
        headers=headers,
        json={"platform_id": "birthday-1", "dry_run": True, "now": now.isoformat()},
    )
    real = client.post(
        "/internal/game/birthday/greet",
        headers=headers,
        json={"platform_id": "birthday-1", "dry_run": False, "now": now.isoformat()},
    )
    missing = client.post(
        "/internal/game/birthday/greet",
        headers=headers,
        json={"platform_id": "nobody", "now": now.isoformat()},
    )

    assert members.status_code == 200
    rows = {row["display_name"]: row for row in members.json()}
    assert rows["小明"]["month"] == 9 and rows["小明"]["is_today"] is True
    assert rows["小红"]["month"] is None
    assert dry.status_code == 200
    assert "【生日祝福】" in dry.json()["text"]
    assert dry.json()["delivered"] is False
    assert real.status_code == 200
    assert real.json()["delivered"] is True
    assert missing.status_code == 404
    with app_context.session_factory() as session:
        user_id = session.scalar(
            select(UserRecord.id).where(UserRecord.platform_id == "birthday-1")
        )
        greetings = list(session.scalars(select(BirthdayGreetingRecord)))
        balance = session.scalar(
            select(UserRecord.balance).where(UserRecord.id == user_id)
        )
    assert balance == 20  # dry-run 没发钱，真发那次发了 20
    assert len(greetings) == 1


def test_the_group_birthday_switch_round_trips_over_the_api(
    client, headers, app_context
):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    repository = app_context.repository
    now = datetime(2026, 9, 17, 10, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
    target = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=birthday-switch", now
    )
    assert target.birthdays_enabled is True

    updated = repository.update_group_chat(target.id, birthdays_enabled=False, now=now)
    groups = client.get("/internal/group-chats", headers=headers)

    assert updated.birthdays_enabled is False
    assert [
        group["birthdays_enabled"]
        for group in groups.json()
        if group["id"] == str(target.id)
    ] == [False]

def test_birthday_flow_end_to_end(client, headers, app_context):
    """真实入口串一遍：登记 → 预告 → 祝福（礼金+特权）→ 随礼 → 零点结算。"""
    from dataclasses import replace
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    from sqlalchemy import select

    from dzmm_bot.core.schema import (
        BirthdayGreetingRecord,
        OutboundRecord,
        UserRecord,
    )

    repository = app_context.repository
    repository.list_ranks()
    beijing = ZoneInfo("Asia/Shanghai")
    joined = datetime(2024, 2, 10, 12, 0, tzinfo=beijing)
    morning = datetime(2026, 9, 17, 8, 0, tzinfo=beijing)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=e2e-birthday", morning
    )
    repository.create_user("e2e-a", "小明", joined, 100)
    repository.create_user("e2e-b", "小红", joined, 100)
    repository.set_birthday_settings(
        **vars(replace(repository.get_birthday_settings(), enabled=True))
    )

    def inbound(message_id, platform_id, content, when):
        return client.post(
            "/internal/inbound",
            headers=headers,
            json={
                "platform_message_id": message_id,
                "sender_platform_id": platform_id,
                "content": content,
                "received_at": when.isoformat(),
                "source_type": "group",
                "chatroom_id": group.chatroom_id,
            },
        )

    def tick(when):
        return client.post(
            "/internal/daily-jobs/run",
            headers=headers,
            json={"now": when.isoformat()},
        )

    def outbound_texts():
        with app_context.session_factory() as session:
            return [
                record.text
                for record in session.scalars(
                    select(OutboundRecord).order_by(OutboundRecord.created_at)
                )
            ]

    # 1) 登记生日（走真实入站入口）
    assert inbound("e2e-register", "e2e-a", "/设置生日 9-17", morning).status_code == 200
    # 2) 前一晚 20:00 的预告
    assert tick(datetime(2026, 9, 16, 20, 0, tzinfo=beijing)).status_code == 200
    # 3) 生日当天 09:00 的祝福
    assert tick(datetime(2026, 9, 17, 9, 0, tzinfo=beijing)).status_code == 200
    # 4) 同事随礼（回复寿星的消息即可）
    assert inbound("e2e-tip", "e2e-b", "/随礼 10", datetime(2026, 9, 17, 9, 30, tzinfo=beijing)).status_code == 200
    # 5) 寿星当天打卡（双倍）
    assert inbound("e2e-checkin", "e2e-a", "/打卡", datetime(2026, 9, 17, 10, 0, tzinfo=beijing)).status_code == 200
    # 6) 过了当天 24:00 结算随礼
    assert tick(datetime(2026, 9, 18, 0, 0, 5, tzinfo=beijing)).status_code == 200
    # 7) 再跑一个 tick，确认不重复
    assert tick(datetime(2026, 9, 18, 0, 0, 6, tzinfo=beijing)).status_code == 200

    texts = outbound_texts()
    joined_text = "\n".join(texts)
    assert "【生日预告】" in joined_text and "明天是 小明 的生日" in joined_text
    assert "【生日祝福】" in joined_text and "生日礼金 20 摸鱼币" in joined_text
    assert "/随礼 金额" in joined_text
    assert "已给 小明 随礼 10" in joined_text
    assert "【生日祝福·随礼】" in joined_text and "1 位同事" in joined_text
    assert joined_text.count("【生日祝福·随礼】") == 1

    with app_context.session_factory() as session:
        balances = {
            user.platform_id: user.balance
            for user in session.scalars(select(UserRecord))
        }
        greeting = session.scalar(select(BirthdayGreetingRecord))
    assert greeting is not None
    assert greeting.tips_count == 1 and greeting.tips_total == 10
    assert greeting.status == "settled"
    assert greeting.gift_amount == 20
    # 寿星：礼金 20 + 随礼 10 + 打卡双倍 10 = 140；同事：随礼 -10
    assert balances["e2e-a"] == 100 + 20 + 10 + 10
    assert balances["e2e-b"] == 100 - 10


@pytest.mark.parametrize("field,value", [
    ("deathmatch_daily_start_limit",0),("deathmatch_daily_start_limit",101),
    ("brawl_max_hands",-1),("brawl_max_hands",101),("brawl_small_blind_percent",0),
    ("brawl_small_blind_percent",100),("brawl_small_blind_percent",10),
    ("brawl_small_blind_percent",11),("brawl_big_blind_percent",5),
    ("brawl_big_blind_percent",0),("brawl_big_blind_percent",101),
    ("brawl_small_blind_percent",True),("brawl_small_blind_percent",False),
    ("brawl_big_blind_percent",True),("brawl_big_blind_percent",False),
    ("brawl_action_timeout_seconds",9),("brawl_action_timeout_seconds",3601),
    ("brawl_timeout_kick_threshold",-1),("brawl_timeout_kick_threshold",11),
    ("brawl_exit_penalty_percent",-1),("brawl_exit_penalty_percent",101),
    ("brawl_max_hands",True),("brawl_small_blind_percent",1.5),
])
def test_v3_texas_settings_reject_invalid_values_without_changes(client,headers,field,value):
    path = "/internal/game/texas-holdem/settings"
    initial = client.get(path,headers=headers).json()
    assert client.patch(path,headers=headers,json={**initial,field:value}).status_code == 422
    assert client.get(path,headers=headers).json() == initial


def test_v3_texas_legacy_patch_preserves_all_new_fields(client,headers):
    path = "/internal/game/texas-holdem/settings"
    initial = client.get(path,headers=headers).json()
    updates = {"deathmatch_daily_start_limit":7,"brawl_max_hands":0,"brawl_small_blind_percent":99,
               "brawl_big_blind_percent":100,"brawl_action_timeout_seconds":90,
               "brawl_timeout_kick_threshold":0,"brawl_exit_penalty_percent":75}
    changed = client.patch(path,headers=headers,json={**initial,**updates})
    assert changed.status_code == 200
    legacy = {k:v for k,v in initial.items() if k not in updates}
    assert client.patch(path,headers=headers,json=legacy).json() == {**initial,**updates}


def test_group_chats_response_ignores_unknown_enabled_game_types(app_context, headers):
    app_context.repository.bootstrap_primary_group("https://www.aikda.com/chat?c=primary-room", NOW)
    with app_context.session_factory.begin() as session:
        group = session.get(GroupChatRecord, PRIMARY_GROUP_CHAT_ID)
        assert group is not None
        group.enabled_game_types = [*group.enabled_game_types, "unknown_game"]

    response = app_context.client.get("/internal/group-chats", headers=headers)
    assert response.status_code == 200
    items = response.json()
    assert len(items) == 1
    assert "unknown_game" not in items[0]["enabled_game_types"]
    assert "blackjack" in items[0]["enabled_game_types"]
    assert "texas_holdem" in items[0]["enabled_game_types"]



def test_blackjack_settings_history_auth_and_validation(app_context, headers):
    client=app_context.client
    endpoint="/internal/game/blackjack/settings"
    assert client.get(endpoint).status_code==401
    rules=client.get(endpoint,headers=headers).json()
    assert rules["maximum_players"]==8 and rules["action_seconds"]==120
    assert rules["predeal_seconds"] == 0 and rules["betting_seconds"] == 60
    old_client = client.patch(endpoint, headers=headers, json={**rules, "predeal_seconds": 60, "betting_seconds": 0})
    assert old_client.status_code == 200
    assert (old_client.json()["predeal_seconds"], old_client.json()["betting_seconds"]) == (0, 60)
    assert client.patch(endpoint, headers=headers, json={**rules, "betting_seconds": 30}).status_code == 422
    assert client.patch(endpoint, headers=headers, json={**rules, "reminder_seconds": 60}).status_code == 422
    assert client.patch(endpoint,headers=headers,json={**rules,"maximum_players":9}).status_code==422
    assert client.patch(endpoint,headers=headers,json={**rules,"maximum_players":8}).status_code==200
    assert client.patch(endpoint,headers=headers,json={**rules,"enabled":"false"}).status_code==422
    assert client.patch(endpoint,headers=headers,json={**rules,"action_seconds":30}).status_code==200
    history="/internal/game/blackjack/history"
    assert client.get(history).status_code==401
    assert client.get(history,headers=headers).json()["items"]==[]
    assert client.get(history+"?page=0",headers=headers).status_code==422
    assert client.get(history+"?game_id=invalid",headers=headers).status_code==422
    path="/internal/game/blackjack/00000000-0000-0000-0000-000000000000/void-hand"
    assert client.post(path,json={"number":1}).status_code==401
    assert client.post(path,headers=headers,json={"number":True}).status_code==422
    assert client.post(path,headers=headers,json={"number":1}).status_code==409
