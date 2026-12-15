from datetime import UTC, datetime, timedelta
import json
from random import Random
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from dzmm_bot.runtime.contracts import InboundMessage, MessageReference


BEIJING = ZoneInfo("Asia/Shanghai")


def _service(
    *,
    preserve_long_group_messages=False,
    red_packet_random=None,
    number_bomb_random=None,
    texas_holdem_random=None,
):
    from dzmm_bot.core.commands import GroupCommandHandler
    from dzmm_bot.core.repository import CoreRepository
    from dzmm_bot.core.schema import Base
    from dzmm_bot.core.service import CoreService

    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repository = CoreRepository(
        factory,
        preserve_long_group_messages=preserve_long_group_messages,
        red_packet_random=red_packet_random,
        number_bomb_random=number_bomb_random,
        texas_holdem_random=texas_holdem_random,
    )
    from dzmm_bot.core.schema import RankRecord

    repository.list_ranks()
    with factory.begin() as session:
        session.scalar(
            select(RankRecord).where(RankRecord.sort_order == 1)
        ).multiplayer_game_limit = 999
    return CoreService(repository, GroupCommandHandler(repository)), repository, factory


def _receive(service, message_id, sender, content, received_at):
    return service.receive_inbound(
        InboundMessage(message_id, sender, content, received_at)
    )


def _latest_reply(factory):
    from dzmm_bot.core.schema import OutboundRecord

    with factory() as session:
        latest = session.scalar(
            select(OutboundRecord).order_by(OutboundRecord.created_at.desc())
        )
        if latest is None:
            return None
        if latest.inbound_message_id is None:
            return latest.text
        return "\n".join(
            session.scalars(
                select(OutboundRecord.text)
                .where(OutboundRecord.inbound_message_id == latest.inbound_message_id)
                .order_by(OutboundRecord.reply_index)
            )
        )


def test_group_ban_confirmation_is_one_shot():
    from dzmm_bot.core.schema import WorkerCommandRecord

    service, repository, factory = _service()
    now = datetime(2026, 10, 10, 12, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group("https://www.aikda.com/chat?c=group-main", now)
    repository.create_user("operator", "操作员", now, 0)
    repository.update_group_chat(group.id, ban_operator_platform_ids=["operator"], now=now)
    reference = MessageReference("target-message", "outsider", "text", text="一条需要处理的消息")
    service.receive_inbound(InboundMessage("ban-1", "operator", "/ban 违规发言", now, chatroom_id="group-main", reference=reference))
    assert "是否移除 UID outsider" in _latest_reply(factory)
    with factory() as session:
        assert session.query(WorkerCommandRecord).filter(WorkerCommandRecord.command.like("ban:%")).count() == 0

    service.receive_inbound(InboundMessage("yes-1", "operator", "/是", now + timedelta(seconds=1), chatroom_id="group-main"))
    assert "正在移除" in _latest_reply(factory)
    service.receive_inbound(InboundMessage("yes-2", "operator", "/是", now + timedelta(seconds=2), chatroom_id="group-main"))
    assert "待确认" in _latest_reply(factory)
    with factory() as session:
        assert session.query(WorkerCommandRecord).filter(WorkerCommandRecord.command.like("ban:%")).count() == 1


def test_group_ban_preserves_traditional_free_form_reason():
    from dzmm_bot.core.schema import GroupBanRequestRecord

    service, repository, factory = _service()
    now = datetime(2026, 10, 10, 12, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=group-main", now
    )
    repository.create_user("operator", "操作员", now, 0)
    repository.update_group_chat(
        group.id, ban_operator_platform_ids=["operator"], now=now
    )

    service.receive_inbound(InboundMessage(
        "ban-traditional-reason", "operator", "/ban 違規發言", now,
        chatroom_id="group-main",
        reference=MessageReference("target-message", "outsider", "text", text="正文"),
    ))

    assert "是否移除 UID outsider" in _latest_reply(factory)
    with factory() as session:
        assert session.scalar(select(GroupBanRequestRecord.reason)) == "違規發言"


def test_group_ban_rejections():
    service, repository, factory = _service()
    now = datetime(2026, 10, 10, 12, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group("https://www.aikda.com/chat?c=group-main", now)
    repository.create_user("operator", "操作员", now, 0)
    repository.create_user("employee", "员工", now, 0)
    repository.update_group_chat(group.id, ban_operator_platform_ids=["operator"], now=now)
    cases = [
        ("stranger", "/ban 理由", MessageReference("m1", "outsider", "text", text="正文"), "权限"),
        ("operator", "/ban", MessageReference("m2", "outsider", "text", text="正文"), "原因"),
        ("operator", "/ban 理由", None, "回复"),
        ("operator", "/ban 理由", MessageReference("m3", "operator", "text", text="正文"), "自己"),
        ("operator", "/ban 理由", MessageReference("m4", "employee", "text", text="正文"), "已入职"),
    ]
    for index, (sender, content, reference, expected) in enumerate(cases):
        service.receive_inbound(InboundMessage(f"bad-{index}", sender, content, now, chatroom_id="group-main", reference=reference))
        assert expected in _latest_reply(factory)


def test_group_ban_expiry_and_preview():
    service, repository, factory = _service()
    now = datetime(2026, 10, 10, 12, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group("https://www.aikda.com/chat?c=group-main", now)
    repository.create_user("operator", "操作员", now, 0)
    repository.update_group_chat(group.id, ban_operator_platform_ids=["operator"], now=now)
    reference = MessageReference("m1", "outsider", "text", text="第一行\n/bad " + "x" * 150)
    service.receive_inbound(InboundMessage("ban-1", "operator", "/ban 理由", now, chatroom_id="group-main", reference=reference))
    reply = _latest_reply(factory)
    assert "\n/bad" not in reply
    assert len(reply) < 260
    service.receive_inbound(InboundMessage("yes-1", "operator", "/是", now + timedelta(seconds=60), chatroom_id="group-main"))
    assert "过期" in _latest_reply(factory)


def test_group_ban_replacement_cross_actor_and_target_onboarding():
    from dzmm_bot.core.schema import GroupBanRequestRecord, WorkerCommandRecord

    service, repository, factory = _service()
    now = datetime(2026, 10, 10, 12, 0, tzinfo=BEIJING)
    first = repository.bootstrap_primary_group("https://www.aikda.com/chat?c=group-main", now)
    repository.create_group_chat("第二群", "https://www.aikda.com/chat?c=group-2", True, True, True, True, now)
    repository.create_user("operator", "操作员", now, 0)
    repository.create_user("other", "另一个操作员", now, 0)
    repository.update_group_chat(first.id, ban_operator_platform_ids=["operator", "other"], now=now)
    for number, target in enumerate(("outsider-1", "outsider-2"), start=1):
        service.receive_inbound(InboundMessage(
            f"ban-{number}", "operator", "/ban 理由", now,
            chatroom_id="group-main",
            reference=MessageReference(f"target-{number}", target, "image"),
        ))
    assert "[图片]" in _latest_reply(factory)
    service.receive_inbound(InboundMessage("other-yes", "other", "/是", now, chatroom_id="group-main"))
    assert "待确认" in _latest_reply(factory)
    service.receive_inbound(InboundMessage("other-group-yes", "operator", "/是", now, chatroom_id="group-2"))
    assert "待确认" in _latest_reply(factory)
    repository.create_user("outsider-2", "新员工", now, 0)
    service.receive_inbound(InboundMessage("owner-yes", "operator", "/是", now, chatroom_id="group-main"))
    assert "已入职" in _latest_reply(factory)
    with factory() as session:
        statuses = session.scalars(select(GroupBanRequestRecord.status).order_by(GroupBanRequestRecord.created_at, GroupBanRequestRecord.id)).all()
        assert sorted(statuses) == ["replaced", "target_joined"]
        assert session.query(WorkerCommandRecord).filter(WorkerCommandRecord.command.like("ban:%")).count() == 0


def test_group_ban_bypasses_gameplay_gates(monkeypatch):
    service, repository, factory = _service()
    now = datetime(2026, 10, 10, 12, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group("https://www.aikda.com/chat?c=group-main", now)
    repository.create_user("operator", "操作员", now, 0)
    repository.update_group_chat(group.id, ban_operator_platform_ids=["operator"], now=now)
    def gameplay_should_not_run(*args, **kwargs):
        raise AssertionError("management command entered gameplay")
    monkeypatch.setattr(repository, "active_performance_state", gameplay_should_not_run)
    monkeypatch.setattr(repository, "record_random_event_round", gameplay_should_not_run)
    service.receive_inbound(InboundMessage(
        "ban-1", "operator", "/ban 理由", now, chatroom_id="group-main",
        reference=MessageReference("target-message", "outsider", "text", text="正文"),
    ))
    assert "是否移除" in _latest_reply(factory)
    service.receive_inbound(InboundMessage("yes-1", "operator", "/是", now, chatroom_id="group-main"))
    assert "正在移除" in _latest_reply(factory)


def _queued_group_ban():
    from dzmm_bot.core.schema import GroupBanRequestRecord

    service, repository, factory = _service()
    now = datetime(2026, 10, 10, 12, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group("https://www.aikda.com/chat?c=group-main", now)
    repository.create_user("operator", "操作员", now, 0)
    repository.update_group_chat(group.id, ban_operator_platform_ids=["operator"], now=now)
    service.receive_inbound(InboundMessage(
        "ban-1", "operator", "/ban 理由", now, chatroom_id="group-main",
        reference=MessageReference("target-message", "outsider", "text", text="正文"),
    ))
    service.receive_inbound(InboundMessage("yes-1", "operator", "/是", now, chatroom_id="group-main"))
    with factory() as session:
        request_id = session.scalar(select(GroupBanRequestRecord.id))
    return repository, factory, group, request_id, now


def test_group_ban_execution_rechecks_target_and_operator():
    repository, factory, group, request_id, now = _queued_group_ban()
    repository.create_user("outsider", "新员工", now, 0)
    assert repository.claim_group_ban_execution(request_id, now) is None
    assert "已入职" in _latest_reply(factory)

    repository, factory, group, request_id, now = _queued_group_ban()
    repository.update_group_chat(group.id, ban_operator_platform_ids=[], now=now)
    assert repository.claim_group_ban_execution(request_id, now) is None
    assert "授权" in _latest_reply(factory)


def test_group_ban_completion_reports_once():
    from dzmm_bot.core.schema import OutboundRecord

    repository, factory, group, request_id, now = _queued_group_ban()
    execution = repository.claim_group_ban_execution(request_id, now)
    assert execution.chatroom_id == "group-main"
    assert execution.target_platform_id == "outsider"
    assert repository.complete_group_ban_execution(request_id, "succeeded", None, now)
    assert "已移出" in _latest_reply(factory)
    with factory() as session:
        count = session.query(OutboundRecord).count()
    assert not repository.complete_group_ban_execution(request_id, "succeeded", None, now)
    with factory() as session:
        assert session.query(OutboundRecord).count() == count

    repository, factory, group, request_id, now = _queued_group_ban()
    assert repository.claim_group_ban_execution(request_id, now) is not None
    assert repository.complete_group_ban_execution(request_id, "failed", "platform rejected", now)
    assert "移除失败" in _latest_reply(factory)
    assert "已移出" not in _latest_reply(factory)


def test_group_ban_uncertain_attempt_is_not_repeated():
    repository, factory, group, request_id, now = _queued_group_ban()
    assert repository.claim_group_ban_execution(request_id, now) is not None
    assert repository.claim_group_ban_execution(request_id, now + timedelta(seconds=30)) is None
    assert "结果不明" in _latest_reply(factory)
    assert not repository.complete_group_ban_execution(request_id, "succeeded", None, now)


def test_group_ban_room_change_never_redirects_removal():
    from dzmm_bot.core.schema import GroupBanRequestRecord

    repository, factory, group, request_id, now = _queued_group_ban()
    repository.update_group_chat(
        group.id, chat_url="https://www.aikda.com/chat?c=other-room", now=now
    )
    assert repository.claim_group_ban_execution(request_id, now) is None
    with factory() as session:
        assert session.get(GroupBanRequestRecord, request_id).status == "unauthorized"


def test_group_ban_revoked_pending_request_stays_invalid_after_regrant():
    from dzmm_bot.core.schema import GroupBanRequestRecord, WorkerCommandRecord

    service, repository, factory = _service()
    now = datetime(2026, 10, 10, 12, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group("https://www.aikda.com/chat?c=group-main", now)
    repository.create_user("operator", "操作员", now, 0)
    repository.update_group_chat(group.id, ban_operator_platform_ids=["operator"], now=now)
    service.receive_inbound(InboundMessage(
        "ban-1", "operator", "/ban 理由", now, chatroom_id="group-main",
        reference=MessageReference("target-message", "outsider", "text", text="正文"),
    ))
    repository.update_group_chat(group.id, ban_operator_platform_ids=[], now=now)
    repository.update_group_chat(group.id, ban_operator_platform_ids=["operator"], now=now)
    service.receive_inbound(InboundMessage(
        "yes-1", "operator", "/是", now + timedelta(seconds=1), chatroom_id="group-main"
    ))
    assert "待确认" in _latest_reply(factory)
    with factory() as session:
        assert session.scalar(select(GroupBanRequestRecord.status)) == "unauthorized"
        assert session.query(WorkerCommandRecord).filter(WorkerCommandRecord.command.like("ban:%")).count() == 0


def test_group_ban_completion_and_outbox_rollback_together(monkeypatch):
    from dzmm_bot.core.schema import GroupBanRequestRecord, OutboundRecord

    repository, factory, group, request_id, now = _queued_group_ban()
    assert repository.claim_group_ban_execution(request_id, now) is not None
    with factory() as session:
        original_count = session.query(OutboundRecord).count()
    original_enqueue = repository.enqueue_outbound

    def fail_after_enqueue(*args, **kwargs):
        original_enqueue(*args, **kwargs)
        raise RuntimeError("injected failure after enqueue")

    monkeypatch.setattr(repository, "enqueue_outbound", fail_after_enqueue)
    with pytest.raises(RuntimeError, match="injected failure"):
        repository.complete_group_ban_execution(request_id, "succeeded", None, now)
    with factory() as session:
        assert session.get(GroupBanRequestRecord, request_id).status == "executing"
        assert session.query(OutboundRecord).count() == original_count


def test_group_ban_execution_reserves_target_until_result():
    from dzmm_bot.core.repository import GroupBanInProgressError

    repository, factory, group, request_id, now = _queued_group_ban()
    assert repository.claim_group_ban_execution(request_id, now) is not None
    with pytest.raises(GroupBanInProgressError):
        repository.create_user("outsider", "新员工", now, 0)
    assert repository.complete_group_ban_execution(request_id, "failed", None, now)
    _, created = repository.create_user("outsider", "新员工", now, 0)
    assert created

    repository, factory, group, request_id, now = _queued_group_ban()
    assert repository.claim_group_ban_execution(request_id, now) is not None
    assert repository.claim_group_ban_execution(request_id, now + timedelta(seconds=30)) is None
    with pytest.raises(GroupBanInProgressError):
        repository.create_user("outsider", "新员工", now, 0)


def _mark_random_event_signup_notice_sent(repository):
    from dzmm_bot.core.schema import OutboundRecord, RandomEventRecord

    with repository._session() as session:
        active = session.scalar(
            select(RandomEventRecord).where(RandomEventRecord.state == "signup")
        )
        assert active is not None
        assert active.signup_notice_outbound_id is not None
        notice = session.get(OutboundRecord, active.signup_notice_outbound_id)
        assert notice is not None
        notice.status = "sent"
        notice.platform_sent_id = f"test-signup-{active.id}"


def test_group_game_switch_blocks_only_new_game_creation():
    service, repository, factory = _service()
    now = datetime(2026, 8, 18, 10, 0, tzinfo=BEIJING)
    repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=group-main", now
    )
    group = repository.create_group_chat(
        "休息群",
        "https://www.aikda.com/chat?c=group-rest",
        True,
        False,
        True,
        True,
        now,
    )
    repository.create_user("switch-player", "开关玩家", now, 0)

    service.receive_inbound(
        InboundMessage(
            "switch-create",
            "switch-player",
            "/蹦蹦数字炸弹",
            now,
            source_type="group",
            chatroom_id=group.chatroom_id,
        )
    )

    assert _latest_reply(factory) == "蹦蹦数字炸弹当前未开放。"
    assert repository.active_gameplay_summary(
        "switch-player", now, group.id
    ).game_type is None


def test_never_have_i_ever_group_command_flow():
    service, repository, factory = _service()
    now = datetime(2026, 8, 31, 12, 0, tzinfo=BEIJING)
    repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=never-have-i-ever", now
    )
    for platform_id, name in (("host", "主持"), ("u2", "二号"), ("u3", "三号")):
        _group_receive(
            service,
            f"join-{platform_id}",
            platform_id,
            f"/入职 {name}",
            now,
            "never-have-i-ever",
        )

    _group_receive(service, "create", "host", "/我有你没有", now, "never-have-i-ever")
    assert "主持 发起了报名" in _latest_reply(factory)
    _group_receive(service, "game-join-2", "u2", "/加入", now, "never-have-i-ever")
    _group_receive(service, "game-join-3", "u3", "/加入", now, "never-have-i-ever")
    _group_receive(service, "begin", "host", "/开始", now, "never-have-i-ever")
    assert "请 1号 主持" in _latest_reply(factory)
    _group_receive(service, "current", "host", "/当前游戏", now, "never-have-i-ever")
    assert "你的编号：1号，心数：❤️❤️❤️❤️❤️" in _latest_reply(factory)
    _group_receive(service, "statement", "host", "/发言 我得过5km第一", now, "never-have-i-ever")
    assert "发送 /扣（没有这项经历）或 /不扣" in _latest_reply(factory)
    _group_receive(service, "deduct", "u2", "/扣", now, "never-have-i-ever")
    assert "二号 已选择（1/2）。" == _latest_reply(factory)
    _group_receive(service, "keep", "u3", "/不扣", now, "never-have-i-ever")
    assert "2. 二号：❤️❤️❤️❤️🖤" in _latest_reply(factory)


def test_king_game_group_command_flow():
    service, repository, factory = _service()
    now = datetime(2026, 9, 3, 12, 0, tzinfo=BEIJING)
    repository.bootstrap_primary_group("https://www.aikda.com/chat?c=king-game", now)
    for platform_id, name in (("host", "主持"), ("u2", "二号"), ("u3", "三号")):
        _group_receive(service, f"join-{platform_id}", platform_id, f"/入职 {name}", now, "king-game")

    _group_receive(service, "create", "host", "/国王游戏", now, "king-game")
    assert "报名已开启" in _latest_reply(factory)
    _group_receive(service, "join-2", "u2", "/加入", now, "king-game")
    _group_receive(service, "join-3", "u3", "/加入", now, "king-game")
    _group_receive(service, "current", "host", "/当前游戏", now, "king-game")
    assert "状态：报名中（当前 3 人）" in _latest_reply(factory)
    _group_receive(service, "begin", "host", "/开始", now, "king-game")
    assert "本轮国王" in _latest_reply(factory)
    summary = repository.active_gameplay_summary("host", now, None)
    assert summary.game_type == "king_game"
    with repository._session() as session:
        from dzmm_bot.core.schema import KingGameRecord, UserRecord
        game = session.scalar(select(KingGameRecord))
        king = session.get(UserRecord, game.current_king_user_id)
    _group_receive(service, "reveal", king.platform_id, "/公开 1，2", now, "king-game")
    assert "第 1 轮公开" in _latest_reply(factory)
    with factory() as session:
        from dzmm_bot.core.schema import DepartmentGamePlayRecord

        assert sorted(session.scalars(select(DepartmentGamePlayRecord.count))) == [1, 1, 1]
    _group_receive(service, "continue", "u2", "/继续", now, "king-game")
    assert "第 2 轮" in _latest_reply(factory)


def test_king_game_participant_can_end_from_group_command():
    service, repository, factory = _service()
    now = datetime(2026, 9, 3, 12, 0, tzinfo=BEIJING)
    repository.bootstrap_primary_group("https://www.aikda.com/chat?c=king-end-command", now)
    for platform_id, name in (("host", "主持"), ("u2", "二号"), ("u3", "三号")):
        _group_receive(
            service, f"join-{platform_id}", platform_id, f"/入职 {name}", now,
            "king-end-command",
        )
    _group_receive(service, "create", "host", "/国王游戏", now, "king-end-command")
    _group_receive(service, "join-2", "u2", "/加入", now, "king-end-command")
    _group_receive(service, "join-3", "u3", "/加入", now, "king-end-command")
    _group_receive(service, "begin", "host", "/开始", now, "king-end-command")

    _group_receive(service, "end", "u2", "/结束游戏", now, "king-end-command")

    assert _latest_reply(factory).startswith("【国王游戏】参与者已结束本局游戏。\n【国王游戏数据】")
    assert repository.active_gameplay_summary("u2", now).game_type is None


def test_king_game_data_reports_live_and_final_round_statistics():
    service, repository, factory = _service()
    now = datetime(2026, 9, 14, 12, 0, tzinfo=BEIJING)
    repository.bootstrap_primary_group("https://www.aikda.com/chat?c=king-data", now)
    for platform_id, name in (("host", "主持"), ("u2", "二号"), ("u3", "三号")):
        _group_receive(
            service, f"join-{platform_id}", platform_id, f"/入职 {name}", now,
            "king-data",
        )
    _group_receive(service, "create", "host", "/国王游戏", now, "king-data")
    _group_receive(service, "join-2", "u2", "/加入", now, "king-data")
    _group_receive(service, "join-3", "u3", "/加入", now, "king-data")
    _group_receive(service, "begin", "host", "/开始", now, "king-data")
    with repository._session() as session:
        from dzmm_bot.core.schema import KingGameRecord, KingGameRoundRecord, UserRecord

        game = session.scalar(select(KingGameRecord))
        assert game is not None
        king = session.get(UserRecord, game.current_king_user_id)
        round_record = session.scalar(
            select(KingGameRoundRecord).where(KingGameRoundRecord.game_id == game.id)
        )
        assert king is not None
        assert round_record is not None
        king_number = round_record.number_map[str(king.id)]

    _group_receive(service, "reveal", king.platform_id, f"/公开 {king_number}", now, "king-data")
    _group_receive(service, "data", "u2", "/国王游戏数据", now, "king-data")

    expected = f"{king.display_name}（1 次）"
    assert _latest_reply(factory) == (
        "【国王游戏数据】\n"
        f"国王次数最多：{expected}\n"
        f"受罚次数最多：{expected}\n"
        f"回旋镖次数最多：{expected}"
    )

    _group_receive(service, "help", "u2", "/帮助 国王游戏", now, "king-data")
    assert "/国王游戏数据：查看当前局国王、受罚和回旋镖实时统计" in _latest_reply(factory)

    _group_receive(service, "end", "u2", "/结束游戏", now, "king-data")

    assert _latest_reply(factory) == (
        "【国王游戏】参与者已结束本局游戏。\n"
        "【国王游戏数据】\n"
        f"国王次数最多：{expected}\n"
        f"受罚次数最多：{expected}\n"
        f"回旋镖次数最多：{expected}"
    )


def test_king_game_join_during_a_round_takes_effect_next_round():
    service, repository, factory = _service()
    now = datetime(2026, 9, 3, 12, 0, tzinfo=BEIJING)
    repository.bootstrap_primary_group("https://www.aikda.com/chat?c=king-game-queue", now)
    for platform_id, name in (
        ("host", "主持"),
        ("u2", "二号"),
        ("u3", "三号"),
        ("u4", "四号"),
    ):
        _group_receive(
            service,
            f"join-{platform_id}",
            platform_id,
            f"/入职 {name}",
            now,
            "king-game-queue",
        )

    _group_receive(service, "create", "host", "/国王游戏", now, "king-game-queue")
    _group_receive(service, "game-join-2", "u2", "/加入", now, "king-game-queue")
    _group_receive(service, "game-join-3", "u3", "/加入", now, "king-game-queue")
    _group_receive(service, "begin", "host", "/开始", now, "king-game-queue")

    _group_receive(service, "queue-4", "u4", "/加入", now, "king-game-queue")
    assert _latest_reply(factory) == "已加入下一轮候选，下一轮开始时自动加入。"

    with repository._session() as session:
        from dzmm_bot.core.schema import KingGameRecord, KingGameRoundRecord, UserRecord

        game = session.scalar(select(KingGameRecord))
        assert game is not None
        first_round = session.scalar(
            select(KingGameRoundRecord).where(KingGameRoundRecord.game_id == game.id)
        )
        queued_user = session.scalar(select(UserRecord).where(UserRecord.platform_id == "u4"))
        king = session.get(UserRecord, game.current_king_user_id)
        assert first_round is not None
        assert queued_user is not None
        assert king is not None
        assert str(queued_user.id) not in first_round.number_map

    _group_receive(service, "reveal", king.platform_id, "/公开 1", now, "king-game-queue")
    _group_receive(service, "continue", "u2", "/继续", now, "king-game-queue")

    with repository._session() as session:
        from dzmm_bot.core.schema import KingGameRecord, KingGameRoundRecord, UserRecord

        game = session.scalar(select(KingGameRecord))
        queued_user = session.scalar(select(UserRecord).where(UserRecord.platform_id == "u4"))
        assert game is not None
        assert queued_user is not None
        second_round = session.scalar(
            select(KingGameRoundRecord).where(
                KingGameRoundRecord.game_id == game.id,
                KingGameRoundRecord.sequence == 2,
            )
        )
        assert second_round is not None
        assert str(queued_user.id) in second_round.number_map


def test_king_game_blocks_single_memory_assessment_command():
    service, repository, factory = _service()
    now = datetime(2026, 9, 3, 12, 0, tzinfo=BEIJING)
    repository.bootstrap_primary_group("https://www.aikda.com/chat?c=king-memory", now)
    for platform_id, name in (("king-host", "国王主持"), ("memory-player", "考核玩家")):
        _group_receive(
            service,
            f"join-{platform_id}",
            platform_id,
            f"/入职 {name}",
            now,
            "king-memory",
        )

    _group_receive(service, "king-game", "king-host", "/国王游戏", now, "king-memory")
    _group_receive(service, "memory-game", "memory-player", "/记忆考核", now, "king-memory")

    assert _latest_reply(factory) == "当前已有多人玩法进行中，暂不能发起记忆考核。"


def test_groups_can_enable_number_bomb_and_texas_holdem_independently():
    service, repository, factory = _service()
    now = datetime(2026, 8, 19, 10, 0, tzinfo=BEIJING)
    repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=group-main", now
    )
    number_group = repository.create_group_chat(
        "数字群",
        "https://www.aikda.com/chat?c=group-number",
        True,
        True,
        True,
        True,
        now,
        enabled_game_types=("number_bomb",),
    )
    texas_group = repository.create_group_chat(
        "德州群",
        "https://www.aikda.com/chat?c=group-texas",
        True,
        True,
        True,
        True,
        now,
        enabled_game_types=("texas_holdem",),
    )
    repository.create_user("number-player", "数字玩家", now, 100)
    repository.create_user("texas-player", "德州玩家", now, 100)
    repository.upsert_direct_chats(
        [("number-player", "direct-number"), ("texas-player", "direct-texas")],
        now,
    )

    blocked_texas = _group_receive(
        service,
        "number-group-texas",
        "number-player",
        "/德州扑克 20",
        now,
        number_group.chatroom_id,
    )
    assert _replies_for(factory, blocked_texas.message_id) == [
        "本群未开启「德州扑克」。"
    ]
    number_started = _group_receive(
        service,
        "number-group-number",
        "number-player",
        "/蹦蹦数字炸弹",
        now,
        number_group.chatroom_id,
    )
    assert "蹦蹦数字炸弹" in "".join(
        _replies_for(factory, number_started.message_id)
    )

    blocked_number = _group_receive(
        service,
        "texas-group-number",
        "texas-player",
        "/蹦蹦数字炸弹",
        now,
        texas_group.chatroom_id,
    )
    assert _replies_for(factory, blocked_number.message_id) == [
        "本群未开启「蹦蹦数字炸弹」。"
    ]
    texas_started = _group_receive(
        service,
        "texas-group-texas",
        "texas-player",
        "/德州扑克 20",
        now,
        texas_group.chatroom_id,
    )
    assert "德州扑克报名" in "".join(
        _replies_for(factory, texas_started.message_id)
    )


@pytest.mark.parametrize(
    ("command", "game_label"),
    (
        ("/发红包 2 2", "发红包"),
        ("/抢红包", "发红包"),
        ("/开始摸鱼躲藏", "摸鱼躲猫猫"),
        ("/记忆考核", "记忆考核"),
        ("/收手", "记忆考核"),
        ("/谁是卧底 4", "谁是卧底"),
        ("/开始投票", "谁是卧底"),
        ("/甩锅游戏 2", "甩锅游戏"),
        ("/甩锅 1 测试", "甩锅游戏"),
        ("/过牌", "德州扑克"),
    ),
)
def test_disabled_group_game_blocks_start_and_specific_follow_up_commands(
    command, game_label
):
    service, repository, factory = _service()
    now = datetime(2026, 8, 19, 10, 0, tzinfo=BEIJING)
    repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=group-main", now
    )
    group = repository.create_group_chat(
        "禁用玩法群",
        "https://www.aikda.com/chat?c=group-disabled-games",
        True,
        True,
        True,
        True,
        now,
        enabled_game_types=(),
    )
    repository.create_user("disabled-player", "禁用玩家", now, 100)

    result = _group_receive(
        service,
        f"disabled-{command}",
        "disabled-player",
        command,
        now,
        group.chatroom_id,
    )

    assert _replies_for(factory, result.message_id) == [
        f"本群未开启「{game_label}」。"
    ]


def _replies_for(factory, inbound_id):
    from dzmm_bot.core.schema import OutboundRecord

    with factory() as session:
        return list(
            session.scalars(
                select(OutboundRecord.text)
                .where(OutboundRecord.inbound_message_id == inbound_id)
                .order_by(OutboundRecord.reply_index)
            )
        )


def _outbounds_for(factory, inbound_id):
    from dzmm_bot.core.schema import OutboundRecord

    with factory() as session:
        return list(
            session.scalars(
                select(OutboundRecord)
                .where(OutboundRecord.inbound_message_id == inbound_id)
                .order_by(OutboundRecord.reply_index)
            )
        )


def _group_receive(service, message_id, sender, content, now, chatroom_id):
    return service.receive_inbound(
        InboundMessage(
            message_id,
            sender,
            content,
            now,
            source_type="group",
            chatroom_id=chatroom_id,
        )
    )


def test_custom_command_replies_with_five_types_in_monitored_groups():
    from dzmm_bot.core.schema import OutboundRecord

    service, repository, factory = _service()
    now = datetime(2026, 10, 12, 12, 0, tzinfo=BEIJING)
    first = repository.bootstrap_primary_group("https://www.aikda.com/chat?c=group-main", now)
    second = repository.create_group_chat(
        "第二群", "https://www.aikda.com/chat?c=group-two",
        True, True, True, True, now,
    )
    repository.create_custom_command("/公告", "公告", "text", "今天开会", None, True)
    repository.create_custom_command(
        "/群入口", "群入口", "group_invite",
        "https://www.ivorune.xyz/invite/group-code", None, True,
    )
    repository.create_custom_command(
        "/小说", "小说", "novel",
        "https://www.ivorune.xyz/novel/66408bb3-60a0-40e1-a434-ee40efee4d27", None, True,
    )
    repository.create_custom_command(
        "/游戏", "游戏", "character",
        "https://www.aikda.com/chat?card=3799452", None, True,
    )
    task = repository.create_custom_command_image_upload(
        "/tmp/custom.png", "custom.png", "image/png", now,
    )
    claim = repository.claim_custom_command_image_upload("worker", now, 30)
    repository.complete_custom_command_image_upload(
        task.id, "worker", claim.lease_token, "https://cdn.example.com/custom.png", now,
    )
    repository.create_custom_command("/图片", "图片", "image", None, task.id, True)
    expected = [
        ("/公告", "text", "今天开会", None),
        ("/群入口", "group_invite", "group-code", None),
        ("/小说", "novel", "66408bb3-60a0-40e1-a434-ee40efee4d27", None),
        ("/游戏", "character", "3799452", None),
        ("/图片", "image", "", "https://cdn.example.com/custom.png"),
    ]
    for index, (command, kind, text, image_url) in enumerate(expected):
        group = first if index % 2 == 0 else second
        result = _group_receive(
            service, f"custom-{index}", "outsider", command, now, group.chatroom_id,
        )
        with factory() as session:
            [reply] = session.scalars(select(OutboundRecord).where(
                OutboundRecord.inbound_message_id == result.message_id
            )).all()
        assert (reply.content_type, reply.text, reply.image_url) == (kind, text, image_url)
        assert reply.destination_chatroom_id == group.chatroom_id


def test_custom_command_ignores_direct_unmonitored_disabled_and_arguments():
    service, repository, factory = _service()
    now = datetime(2026, 10, 12, 12, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group("https://www.aikda.com/chat?c=group-main", now)
    repository.create_custom_command("/公告", "公告", "text", "今天开会", None, True)
    direct = service.receive_inbound(InboundMessage(
        "custom-direct", "outsider", "/公告", now,
        source_type="direct", chatroom_id="direct-a",
    ))
    unknown = _group_receive(service, "custom-other", "outsider", "/公告", now, "unknown-group")
    extra = _group_receive(service, "custom-extra", "outsider", "/公告 now", now, group.chatroom_id)
    assert _replies_for(factory, direct.message_id) == []
    assert _replies_for(factory, unknown.message_id) == []
    assert _replies_for(factory, extra.message_id) == []
    repository.set_command_enabled("/公告", False)
    disabled = _group_receive(service, "custom-disabled", "outsider", "/公告", now, group.chatroom_id)
    assert _replies_for(factory, disabled.message_id) == []
    repository.delete_custom_command("/公告")
    removed = _group_receive(service, "custom-removed", "outsider", "/公告", now, group.chatroom_id)
    assert _replies_for(factory, removed.message_id) == []


def test_help_lists_only_enabled_custom_commands():
    service, repository, factory = _service()
    now = datetime(2026, 10, 12, 12, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group("https://www.aikda.com/chat?c=group-main", now)
    repository.create_custom_command("/公告", "今日公告", "text", "今天开会", None, True)

    index = _group_receive(service, "custom-help-index", "viewer", "/帮助", now, group.chatroom_id)
    detail = _group_receive(service, "custom-help-detail", "viewer", "/帮助 自定义", now, group.chatroom_id)
    assert "/帮助 自定义" in "\n".join(_replies_for(factory, index.message_id))
    assert "/公告：今日公告" in "\n".join(_replies_for(factory, detail.message_id))

    repository.set_command_enabled("/公告", False)
    disabled = _group_receive(service, "custom-help-disabled", "viewer", "/帮助 自定义", now, group.chatroom_id)
    assert "/公告" not in "\n".join(_replies_for(factory, disabled.message_id))
    repository.delete_custom_command("/公告")
    removed = _group_receive(service, "custom-help-removed", "viewer", "/帮助 自定义", now, group.chatroom_id)
    assert "/公告" not in "\n".join(_replies_for(factory, removed.message_id))


def test_custom_command_does_not_bypass_random_event_gate():
    service, repository, factory = _service()
    now = datetime(2026, 10, 12, 10, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group("https://www.aikda.com/chat?c=group-main", now)
    repository.create_custom_command("/公告", "公告", "text", "今天开会", None, True)
    repository.create_random_event_scene(
        "茶水间", "咖啡机响了。", ["开始。"], 4, 1, [("员工", 2)]
    )
    repository.set_random_event_settings(
        ["10:00"], "可选身份：{可选身份}", 15, 5,
        blocked_message="活动进行中，监事暂不处理。",
    )
    repository.schedule_random_events(now)
    repository.run_random_event_jobs(now)
    result = _group_receive(service, "custom-event", "outsider", "/公告", now, group.chatroom_id)
    assert _replies_for(factory, result.message_id) == ["活动进行中，监事暂不处理。"]


def test_traditional_independent_command_remains_available_during_random_event():
    service, repository, factory = _service()
    now = datetime(2026, 10, 12, 10, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=group-main", now
    )
    repository.create_user("employee", "员工", now, 8)
    repository.create_random_event_scene(
        "茶水间", "咖啡机响了。", ["开始。"], 4, 1, [("员工", 2)]
    )
    repository.set_random_event_settings(
        ["10:00"], "可选身份：{可选身份}", 15, 5,
        blocked_message="活动进行中，监事暂不处理。",
    )
    repository.schedule_random_events(now)
    repository.run_random_event_jobs(now)

    result = _group_receive(
        service, "traditional-balance", "employee", "/餘額", now,
        group.chatroom_id,
    )

    assert "当前余额：8 摸鱼币。" in "".join(
        _replies_for(factory, result.message_id)
    )


def test_q_records_the_replied_employee_message() -> None:
    service, repository, factory = _service()
    now = datetime(2026, 9, 18, 12, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=black-history-command", now
    )
    repository.create_user("recorder", "记录者", now, 1)
    repository.create_user("subject", "当事人", now, 0)

    service.receive_inbound(
        InboundMessage(
            "q-command", "recorder", "/q", now, source_type="group",
            chatroom_id=group.chatroom_id,
            reference=MessageReference("source-q", "subject", "text", text="原话"),
        )
    )

    assert _latest_reply(factory) == "已记入当事人的黑历史册。"


def test_black_history_text_is_queued_as_an_image_card() -> None:
    service, repository, factory = _service()
    now = datetime(2026, 9, 18, 12, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=black-history-card", now
    )
    repository.create_user("recorder", "记录者", now, 1)
    repository.create_user("subject", "当事人", now, 0)
    service.receive_inbound(InboundMessage(
        "q-card", "recorder", "/q", now, source_type="group",
        chatroom_id=group.chatroom_id,
        reference=MessageReference("source-card", "subject", "text", text="原话"),
    ))

    result = service.receive_inbound(InboundMessage(
        "draw-card", "recorder", "/黑历史", now, source_type="group",
        chatroom_id=group.chatroom_id,
        reference=MessageReference("target-card", "subject", "text", text="随便一条"),
    ))

    outbound = _outbounds_for(factory, result.message_id)[0]
    assert outbound.content_type == "history_card"
    assert json.loads(outbound.text) == {
        "display_name": "当事人", "rank_name": "实习生", "text": "原话"
    }


def test_black_history_image_resends_the_original_image() -> None:
    service, repository, factory = _service()
    now = datetime(2026, 9, 18, 12, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=black-history-image", now
    )
    repository.create_user("recorder", "记录者", now, 1)
    repository.create_user("subject", "当事人", now, 0)
    service.receive_inbound(InboundMessage(
        "q-image", "recorder", "/q", now, source_type="group",
        chatroom_id=group.chatroom_id,
        reference=MessageReference(
            "source-image", "subject", "image",
            image_url="https://cdn.example.com/history.png", alt="旧图",
        ),
    ))

    result = service.receive_inbound(InboundMessage(
        "draw-image", "recorder", "/黑历史", now, source_type="group",
        chatroom_id=group.chatroom_id,
        reference=MessageReference("target-image", "subject", "text", text="任意"),
    ))

    outbounds = _outbounds_for(factory, result.message_id)
    assert [item.content_type for item in outbounds] == ["text", "history_image"]
    assert json.loads(outbounds[1].text)["image_url"] == "https://cdn.example.com/history.png"


def test_private_black_history_next_page_and_delete_feedback() -> None:
    service, repository, factory = _service()
    now = datetime(2026, 9, 18, 12, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=black-history-pages", now
    )
    repository.create_user("owner", "本人", now, 20)
    for index in range(6):
        repository.record_black_history(
            "owner", "owner", group.id, f"source-{index}", "text",
            f"记录 {index}", None, None, now,
        )

    _direct_receive(service, "list-1", "owner", "/删除黑历史", now, "direct-owner")
    second = _direct_receive(service, "list-2", "owner", "/下一页", now, "direct-owner")
    second_text = _replies_for(factory, second.message_id)[0]
    assert "第 2 页" in second_text
    entry_id = repository.list_own_black_history("owner", 2)[0][0].id

    deleted = _direct_receive(
        service, "delete-1", "owner", f"/删除黑历史 {entry_id}", now, "direct-owner"
    )

    assert "剩余 5 条" in _replies_for(factory, deleted.message_id)[0]


def test_traditional_private_black_history_command_and_fixed_next_page() -> None:
    service, repository, factory = _service()
    now = datetime(2026, 9, 18, 12, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=black-history-traditional", now
    )
    repository.create_user("owner", "本人", now, 20)
    for index in range(6):
        repository.record_black_history(
            "owner", "owner", group.id, f"traditional-source-{index}", "text",
            f"记录 {index}", None, None, now,
        )

    first = _direct_receive(
        service, "traditional-list-1", "owner", "/刪除黑歷史", now,
        "direct-owner",
    )
    second = _direct_receive(
        service, "traditional-list-2", "owner", "/刪除黑歷史 下一頁", now,
        "direct-owner",
    )

    assert "第 1 页" in _replies_for(factory, first.message_id)[0]
    assert "第 2 页" in _replies_for(factory, second.message_id)[0]


def _direct_receive(service, message_id, sender, content, now, chatroom_id):
    return service.receive_inbound(
        InboundMessage(
            message_id,
            sender,
            content,
            now,
            source_type="direct",
            chatroom_id=chatroom_id,
        )
    )


def _configure_dark_market(repository, group_id, now):
    settings = repository.get_dark_market_settings()
    repository.set_dark_market_settings(
        enabled=True,
        announcement_group_id=group_id,
        duration_hours=3,
        fee_percent=5,
        disclosure_duration_value=settings.disclosure_duration_value,
        disclosure_duration_unit=settings.disclosure_duration_unit,
        rank_limits={item.rank_id: item.daily_limit for item in settings.rank_limits},
        expected_version=settings.version,
        now=now,
    )


def test_dark_market_listing_wizard_is_private_and_login_is_group_scoped():
    service, repository, factory = _service()
    now = datetime(2026, 8, 24, 10, 0, tzinfo=BEIJING)
    market = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=dark-command-market", now
    )
    other = repository.create_group_chat(
        "普通群",
        "https://www.aikda.com/chat?c=dark-command-other",
        True,
        True,
        True,
        True,
        now,
    )
    repository.create_user("dark-seller", "暗网卖家", now, 100)
    repository.upsert_direct_chats(
        [("dark-seller", "direct-dark-seller")], now
    )
    _configure_dark_market(repository, market.id, now)

    wrong_channel = _group_receive(
        service,
        "dark-start-group",
        "dark-seller",
        "/上架暗网",
        now,
        market.chatroom_id,
    )
    wrong_group = _group_receive(
        service,
        "dark-login-other",
        "dark-seller",
        "/登陆暗网",
        now,
        other.chatroom_id,
    )

    assert "私聊" in "".join(_replies_for(factory, wrong_channel.message_id))
    assert _replies_for(factory, wrong_group.message_id) == [
        "本群不是暗网交易所入口。"
    ]


def test_dark_market_commands_complete_listing_bid_and_query_in_group_and_direct():
    service, repository, factory = _service()
    now = datetime(2026, 8, 24, 10, 0, tzinfo=BEIJING)
    market = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=dark-command-flow", now
    )
    for platform_id, name in (("seller", "卖家"), ("buyer", "买家")):
        repository.create_user(platform_id, name, now, 100)
    repository.upsert_direct_chats(
        [("seller", "direct-seller"), ("buyer", "direct-buyer")], now
    )
    _configure_dark_market(repository, market.id, now)

    messages = [
        ("start", "/上架暗网"),
        ("name", "旧钥匙"),
        ("purpose", "开门"),
        ("details", "来历不明"),
        ("gender", "保密"),
        ("price", "10"),
        ("confirm", "/确认"),
    ]
    last = None
    for suffix, content in messages:
        last = _direct_receive(
            service,
            f"dark-{suffix}",
            "seller",
            content,
            now,
            "direct-seller",
        )
    assert last is not None
    assert "上架成功" in "".join(_replies_for(factory, last.message_id))


    bid = _direct_receive(
        service,
        "dark-bid",
        "buyer",
        "/报价 1 20",
        now,
        "direct-buyer",
    )
    assert "报价成功" in "".join(_replies_for(factory, bid.message_id))
    for index, command in enumerate(
        (
            "/查看暗网 1",
            "/登陆暗网 1",
            "/登录暗网 1",
            "/暗网 1",
        )
    ):
        login = _group_receive(
            service,
            f"dark-login-{index}",
            "buyer",
            command,
            now,
            market.chatroom_id,
        )
        outbounds = _outbounds_for(factory, login.message_id)
        assert len(outbounds) == 1
        assert outbounds[0].destination_chatroom_id == "direct-buyer"
        assert outbounds[0].delivery_kind == "direct"
        assert "旧钥匙" in outbounds[0].text
        assert "当前 20" in outbounds[0].text
        assert "卖家" not in outbounds[0].text
        assert "截止" not in outbounds[0].text
    private_query = _direct_receive(
        service, "dark-direct-query", "buyer", "/查看暗网", now, "direct-buyer"
    )
    outbounds = _outbounds_for(factory, private_query.message_id)
    assert len(outbounds) == 2
    assert outbounds[0].destination_chatroom_id == "direct-buyer"
    assert outbounds[0].delivery_kind == "direct"
    assert outbounds[0].text == "暗网查询结果已发布至吸烟室，请前往群聊查看。"
    assert outbounds[1].destination_chatroom_id == market.chatroom_id
    assert outbounds[1].delivery_kind == "group"
    assert "旧钥匙" in outbounds[1].text

    group_list = _group_receive(
        service, "dark-group-list", "buyer", "/查看暗网", now, market.chatroom_id
    )
    assert _outbounds_for(factory, group_list.message_id) == []


def test_company_story_collection_enqueues_configured_novel_for_group_and_direct():
    from dzmm_bot.core.schema import OutboundRecord

    service, repository, factory = _service()
    now = datetime(2026, 9, 8, 10, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=company-story-group", now
    )
    repository.upsert_direct_chats([("reader", "company-story-direct")], now)
    repository.set_game_settings(
        "摸鱼币",
        0,
        5,
        5,
        company_story_novel_url=(
            "https://www.ivorune.xyz/novel/66408bb3-60a0-40e1-a434-ee40efee4d27"
        ),
    )

    group_result = _group_receive(
        service,
        "company-story-group-command",
        "reader",
        "/公司的故事集",
        now,
        group.chatroom_id,
    )
    direct_result = _direct_receive(
        service,
        "company-story-direct-command",
        "reader",
        "/公司的故事集",
        now,
        "company-story-direct",
    )

    with factory() as session:
        group_outbound = list(
            session.scalars(
                select(OutboundRecord).where(
                    OutboundRecord.inbound_message_id == group_result.message_id
                )
            )
        )
        direct_outbound = list(
            session.scalars(
                select(OutboundRecord).where(
                    OutboundRecord.inbound_message_id == direct_result.message_id
                )
            )
        )

    assert [(item.content_type, item.text, item.delivery_kind) for item in group_outbound] == [
        ("novel", "66408bb3-60a0-40e1-a434-ee40efee4d27", "group")
    ]
    assert [(item.content_type, item.text, item.delivery_kind) for item in direct_outbound] == [
        ("novel", "66408bb3-60a0-40e1-a434-ee40efee4d27", "direct")
    ]


def test_company_story_collection_reports_when_no_novel_is_configured():
    service, repository, factory = _service()
    now = datetime(2026, 9, 8, 10, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=company-story-unconfigured", now
    )

    _group_receive(
        service,
        "company-story-unconfigured-command",
        "reader",
        "/公司的故事集",
        now,
        group.chatroom_id,
    )

    assert _latest_reply(factory) == "公司故事集暂未配置，请联系管理员。"


def test_dark_market_list_query_reuses_a_pending_group_delivery():
    service, repository, factory = _service()
    now = datetime(2026, 8, 24, 10, 0, tzinfo=BEIJING)
    market = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=dark-query-dedup", now
    )
    repository.create_user("seller", "卖家", now, 100)
    repository.create_user("buyer", "买家", now, 100)
    repository.upsert_direct_chats(
        [("seller", "direct-seller"), ("buyer", "direct-buyer")], now
    )
    _configure_dark_market(repository, market.id, now)
    for suffix, content in (
        ("start", "/上架暗网"),
        ("name", "旧钥匙"),
        ("purpose", "开门"),
        ("details", "来历不明"),
        ("gender", "保密"),
        ("price", "10"),
        ("confirm", "/确认"),
    ):
        _direct_receive(
            service, f"dark-dedup-{suffix}", "seller", content, now, "direct-seller"
        )

    first = _group_receive(
        service, "dark-dedup-group-first", "buyer", "/暗网", now, market.chatroom_id
    )
    duplicate_group = _group_receive(
        service,
        "dark-dedup-group-second",
        "buyer",
        "/查看暗网",
        now,
        market.chatroom_id,
    )

    assert len(_outbounds_for(factory, first.message_id)) == 1
    assert _replies_for(factory, duplicate_group.message_id) == []


def test_dark_market_group_list_query_does_not_require_a_direct_chat():
    service, repository, factory = _service()
    now = datetime(2026, 8, 24, 10, 0, tzinfo=BEIJING)
    market = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=dark-command-private-required", now
    )
    repository.create_user("seller-with-direct", "卖家", now, 100)
    repository.create_user("buyer-without-direct", "未私聊买家", now, 100)
    repository.upsert_direct_chats(
        [("seller-with-direct", "direct-seller-with-direct")], now
    )
    _configure_dark_market(repository, market.id, now)
    for index, content in enumerate(
        ("/上架暗网", "旧钥匙", "开门", "来历不明", "保密", "10", "/确认")
    ):
        _direct_receive(
            service,
            f"dark-private-required-listing-{index}",
            "seller-with-direct",
            content,
            now,
            "direct-seller-with-direct",
        )

    result = _group_receive(
        service,
        "dark-login-without-direct",
        "buyer-without-direct",
        "/暗网",
        now,
        market.chatroom_id,
    )

    outbounds = _outbounds_for(factory, result.message_id)
    assert len(outbounds) == 1
    assert "旧钥匙" in outbounds[0].text
    assert outbounds[0].destination_chatroom_id == market.chatroom_id
    assert outbounds[0].delivery_kind == "group"


@pytest.mark.parametrize(
    ("command", "private_text"),
    (
        ("/暗网", "暗网交易所当前没有竞价中的商品。"),
        ("/暗网 999", "未找到该竞价中的暗网商品。"),
    ),
)
def test_dark_market_group_empty_result_is_sent_to_the_smoking_room_and_missing_item_is_private(
    command, private_text
):
    service, repository, factory = _service()
    now = datetime(2026, 8, 24, 10, 0, tzinfo=BEIJING)
    market = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=dark-command-empty-private", now
    )
    repository.create_user("dark-empty-buyer", "空市场买家", now, 100)
    repository.upsert_direct_chats(
        [("dark-empty-buyer", "direct-dark-empty-buyer")], now
    )
    _configure_dark_market(repository, market.id, now)

    result = _group_receive(
        service,
        f"dark-empty-{command}",
        "dark-empty-buyer",
        command,
        now,
        market.chatroom_id,
    )

    outbounds = _outbounds_for(factory, result.message_id)
    if command == "/暗网":
        assert [outbound.text for outbound in outbounds] == [private_text]
        assert outbounds[0].destination_chatroom_id == market.chatroom_id
        assert outbounds[0].delivery_kind == "group"
    else:
        assert [outbound.text for outbound in outbounds] == [private_text]
        assert outbounds[0].destination_chatroom_id == "direct-dark-empty-buyer"
        assert outbounds[0].delivery_kind == "direct"


def test_dark_market_receipt_commands_are_private_and_confirm_the_order():
    service, repository, factory = _service()
    now = datetime(2026, 8, 24, 10, 0, tzinfo=BEIJING)
    market = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=dark-receipt-command", now
    )
    for platform_id, name in (("seller", "卖家"), ("buyer", "买家")):
        repository.create_user(platform_id, name, now, 100)
    repository.upsert_direct_chats(
        [("seller", "direct-seller"), ("buyer", "direct-buyer")], now
    )
    _configure_dark_market(repository, market.id, now)
    for suffix, content in (
        ("start", "/上架暗网"),
        ("name", "旧钥匙"),
        ("purpose", "开门"),
        ("details", "来历不明"),
        ("gender", "保密"),
        ("price", "10"),
        ("confirm", "/确认"),
    ):
        _direct_receive(
            service,
            f"dark-receipt-{suffix}",
            "seller",
            content,
            now,
            "direct-seller",
        )
    _direct_receive(
        service,
        "dark-receipt-bid",
        "buyer",
        "/报价 1 20",
        now,
        "direct-buyer",
    )
    repository.run_dark_market_jobs(now + timedelta(hours=3))

    group_attempt = _group_receive(
        service,
        "dark-receipt-group-confirm",
        "buyer",
        "/确认收货 1",
        now + timedelta(hours=4),
        market.chatroom_id,
    )
    confirmed = _direct_receive(
        service,
        "dark-receipt-direct-confirm",
        "buyer",
        "/确认收货 1",
        now + timedelta(hours=4),
        "direct-buyer",
    )

    assert "私聊" in "".join(_replies_for(factory, group_attempt.message_id))
    assert "确认收货成功" in "".join(_replies_for(factory, confirmed.message_id))
    assert repository.get_user_profile("seller").user.balance == 119


def test_dark_market_complaint_command_reports_pending_board_review():
    service, repository, factory = _service()
    now = datetime(2026, 8, 24, 10, 0, tzinfo=BEIJING)
    market = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=dark-complaint-command", now
    )
    for platform_id, name in (("seller", "卖家"), ("buyer", "买家")):
        repository.create_user(platform_id, name, now, 100)
    repository.upsert_direct_chats(
        [("seller", "direct-seller"), ("buyer", "direct-buyer")], now
    )
    _configure_dark_market(repository, market.id, now)
    for suffix, content in (
        ("start", "/上架暗网"),
        ("name", "旧钥匙"),
        ("purpose", "开门"),
        ("details", "来历不明"),
        ("gender", "保密"),
        ("price", "10"),
        ("confirm", "/确认"),
    ):
        _direct_receive(
            service,
            f"dark-complaint-{suffix}",
            "seller",
            content,
            now,
            "direct-seller",
        )
    _direct_receive(
        service,
        "dark-complaint-bid",
        "buyer",
        "/报价 1 20",
        now,
        "direct-buyer",
    )
    repository.run_dark_market_jobs(now + timedelta(hours=3))

    complained = _direct_receive(
        service,
        "dark-complaint-submit",
        "buyer",
        "/投诉 1",
        now + timedelta(hours=4),
        "direct-buyer",
    )

    assert "等待董事会审核" in "".join(
        _replies_for(factory, complained.message_id)
    )
    assert repository.get_user_profile("buyer").user.balance == 80
    assert repository.get_user_profile("seller").user.balance == 100


def test_help_dark_market_lists_exact_commands_and_anonymity_rules():
    service, repository, factory = _service()
    now = datetime(2026, 8, 24, 10, 0, tzinfo=BEIJING)
    repository.create_user("dark-help", "暗网新手", now, 100)

    result = _receive(
        service,
        "dark-help-message",
        "dark-help",
        "/帮助 暗网交易所",
        now,
    )
    text = "".join(_replies_for(factory, result.message_id))

    for command in (
        "/上架暗网",
        "/取消上架",
        "/确认",
        "/报价 商品编号 金额",
        "/查看暗网",
        "/公开",
        "/不公开",
        "/确认收货",
        "/投诉",
    ):
        assert command in text
    assert "/登陆暗网" not in text
    assert "双方都同意" in text
    assert "不显示" in text
    assert "完整列表在吸烟室" in text


def test_texas_holdem_group_commands_create_join_start_and_deal_privately():
    service, repository, factory = _service(
        preserve_long_group_messages=True,
        texas_holdem_random=Random(7),
    )
    now = datetime(2026, 8, 18, 10, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=texas-command", now
    )
    repository.create_user("texas-command-1", "牌手甲", now, 100)
    repository.create_user("texas-command-2", "牌手乙", now, 100)
    repository.upsert_direct_chats(
        [
            ("texas-command-1", "direct-command-1"),
            ("texas-command-2", "direct-command-2"),
        ],
        now,
    )

    created = _group_receive(
        service, "texas-create", "texas-command-1", "/德州扑克 20", now,
        group.chatroom_id,
    )
    assert "德州扑克报名" in "".join(_replies_for(factory, created.message_id))
    joined = _group_receive(
        service, "texas-join", "texas-command-2", "/加入", now,
        group.chatroom_id,
    )
    assert "已加入德州扑克" in "".join(_replies_for(factory, joined.message_id))
    started = _group_receive(
        service, "texas-start", "texas-command-2", "/开始", now,
        group.chatroom_id,
    )
    assert "正在私聊发牌" in "".join(_replies_for(factory, started.message_id))

    from dzmm_bot.core.schema import OutboundRecord

    with factory() as session:
        card_messages = list(
            session.scalars(
                select(OutboundRecord).where(
                    OutboundRecord.delivery_kind == "texas_holdem_card"
                )
            )
        )
    assert {message.destination_chatroom_id for message in card_messages} == {
        "direct-command-1", "direct-command-2"
    }
    assert all(message.group_chat_id is None for message in card_messages)
    for index, delivery_key in enumerate(
        ("direct-command-1", "direct-command-2"), start=1
    ):
        claimed = repository.claim_outbound(
            "texas-command-worker", now, 30, required_delivery_key=delivery_key
        )
        assert claimed is not None
        assert repository.confirm_sent(
            claimed.id,
            "texas-command-worker",
            claimed.lease_token,
            f"texas-command-card-{index}",
            now,
        )
    summary = repository.texas_holdem_summary(now, group.id)
    actor = next(
        player for player in summary.players
        if player.seat_number == summary.current_seat
    )
    current = _group_receive(
        service,
        "texas-current",
        actor.platform_id,
        "/当前游戏",
        now,
        group.chatroom_id,
    )
    current_reply = "".join(_replies_for(factory, current.message_id))
    assert f"座位 {actor.seat_number}号" in current_reply
    assert "筹码 19" in current_reply
    assert "当前需跟 1" in current_reply
    acted = _group_receive(
        service, "texas-call", actor.platform_id, "/跟注", now, group.chatroom_id
    )
    action_replies = _replies_for(factory, acted.message_id)
    assert len(action_replies) == 1
    after_call = repository.texas_holdem_summary(now, group.id)
    next_player = next(
        player for player in after_call.players
        if player.seat_number == after_call.current_seat
    )
    assert action_replies[0].splitlines() == [
        f"{actor.seat_number}号 {actor.display_name} 跟注 1，剩余筹码 18。",
        "【标准模式｜翻牌前】",
        "公共牌：尚未翻牌",
        f"下一位：{next_player.seat_number}号 {next_player.display_name}",
        "底池：4摸鱼币",
        "已投入：2 | 需补齐：0",
        "/过牌 —— 不投入筹码",
        "/加注 4 —— 最低加到本轮总额4",
        "/全下 —— 投入剩余18",
        "/弃牌 —— 放弃本手，已投入筹码不退",
        "/退出 —— 放弃本手，已投入筹码不退",
        "请在120秒内行动；超时将自动过牌。",
    ]

    all_in = _group_receive(
        service, "texas-all-in", next_player.platform_id, "/全下", now, group.chatroom_id
    )
    all_in_replies = _replies_for(factory, all_in.message_id)
    assert len(all_in_replies) == 1
    assert all_in_replies[0].splitlines() == [
        f"{next_player.seat_number}号 {next_player.display_name} 全下并投入 18，剩余筹码 0。",
        "【标准模式｜翻牌前】",
        "公共牌：尚未翻牌",
        f"{next_player.seat_number}号 {next_player.display_name} 已全下，本手累计投入20，跳过后续行动，保留对应底池争夺资格。",
        f"下一位：{actor.seat_number}号 {actor.display_name}",
        "底池：22摸鱼币",
        "已投入：2 | 需补齐：18",
        "/跟注 —— 投入18并全下",
        "/全下 —— 投入剩余18",
        "/弃牌 —— 放弃本手，已投入筹码不退",
        "/退出 —— 放弃本手，已投入筹码不退",
        "请在120秒内行动；超时将自动弃牌。",
    ]


def test_texas_holdem_look_cards_is_private_only():
    service, repository, factory = _service(texas_holdem_random=Random(7))
    now = datetime(2026, 8, 18, 10, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=texas-look", now
    )
    for platform_id, name in (("texas-look-1", "看牌甲"), ("texas-look-2", "看牌乙")):
        repository.create_user(platform_id, name, now, 100)
    repository.upsert_direct_chats(
        [("texas-look-1", "direct-look-1"), ("texas-look-2", "direct-look-2")],
        now,
    )
    _group_receive(service, "look-create", "texas-look-1", "/德州扑克 20", now, group.chatroom_id)
    _group_receive(service, "look-join", "texas-look-2", "/加入", now, group.chatroom_id)
    _group_receive(service, "look-start", "texas-look-1", "/开始", now, group.chatroom_id)

    group_result = _group_receive(service, "look-group", "texas-look-1", "/看牌", now, group.chatroom_id)
    group_reply = "".join(_replies_for(factory, group_result.message_id))
    assert group_reply == "请在私聊中发送 /看牌，群内不会展示底牌。"
    assert not any(suit in group_reply for suit in "♠♥♣♦")

    direct_result = service.receive_inbound(
        InboundMessage(
            "look-direct", "texas-look-1", "/看牌", now,
            source_type="direct", chatroom_id="direct-look-1",
        )
    )
    direct_reply = "".join(_replies_for(factory, direct_result.message_id))
    assert "你的德州扑克底牌" in direct_reply
    assert any(suit in direct_reply for suit in "♠♥♣♦")


def test_texas_holdem_private_look_accepts_group_number_for_multiple_tables():
    service, repository, factory = _service(texas_holdem_random=Random(7))
    now = datetime(2026, 8, 18, 10, 0, tzinfo=BEIJING)
    primary = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=texas-look-main", now
    )
    second = repository.create_group_chat(
        "第二牌桌",
        "https://www.aikda.com/chat?c=texas-look-second",
        True,
        True,
        True,
        True,
        now,
    )
    for platform_id, name in (
        ("multi-look", "多桌玩家"),
        ("main-opponent", "主群对手"),
        ("second-opponent", "二群对手"),
    ):
        repository.create_user(platform_id, name, now, 100)
    repository.upsert_direct_chats(
        [
            ("multi-look", "direct-multi-look"),
            ("main-opponent", "direct-main-opponent"),
            ("second-opponent", "direct-second-opponent"),
        ],
        now,
    )
    for group, creator, joiner, suffix in (
        (primary, "multi-look", "main-opponent", "main"),
        (second, "second-opponent", "multi-look", "second"),
    ):
        _group_receive(
            service, f"multi-create-{suffix}", creator,
            "/德州扑克 20", now, group.chatroom_id,
        )
        _group_receive(
            service, f"multi-join-{suffix}", joiner,
            "/加入", now, group.chatroom_id,
        )
        _group_receive(
            service, f"multi-start-{suffix}", creator,
            "/开始", now, group.chatroom_id,
        )

    choose = service.receive_inbound(
        InboundMessage(
            "multi-look-choose", "multi-look", "/看牌", now,
            source_type="direct", chatroom_id="direct-multi-look",
        )
    )
    choose_reply = "".join(_replies_for(factory, choose.message_id))
    assert "1." in choose_reply
    assert "2." in choose_reply
    assert "第二牌桌" in choose_reply
    selected = service.receive_inbound(
        InboundMessage(
            "multi-look-selected", "multi-look", "/看牌 2", now,
            source_type="direct", chatroom_id="direct-multi-look",
        )
    )
    selected_reply = "".join(_replies_for(factory, selected.message_id))
    assert "你的德州扑克底牌" in selected_reply
    assert any(suit in selected_reply for suit in "♠♥♣♦")


def test_texas_holdem_help_lists_every_player_command():
    service, repository, factory = _service()
    now = datetime(2026, 8, 18, 10, 0, tzinfo=BEIJING)
    repository.create_user("texas-help", "帮助牌手", now, 0)

    help_result = _receive(service, "texas-help-message", "texas-help", "/帮助 德州扑克", now)

    reply = "".join(_replies_for(factory, help_result.message_id))
    for command in ("/德州扑克", "/加入", "/开始", "/看牌", "/过牌", "/跟注", "/加注", "/全下", "/弃牌", "/退出"):
        assert command in reply


def _prepare_group_tip_event(repository, now):
    repository.create_random_event_scene(
        "打赏命令场", "报名", ["开始"], 1, 1, [("员工", 1)]
    )
    repository.set_random_event_settings(
        ["12:00"], "{可选身份}", 15, 5, tipping_duration_seconds=120
    )
    repository.create_user("group-tip-target", "收款 员工", now, 0)
    repository.create_user("group-tip-donor", "热心员工", now, 10)
    repository.schedule_random_events(now)
    repository.run_random_event_jobs(now)
    _mark_random_event_signup_notice_sent(repository)
    assert repository.join_random_event("group-tip-target", "员工", now) == "started"
    assert repository.leave_random_event("group-tip-target", now) == "left_without_reward"


def test_random_event_tip_command_parses_spaced_name_and_replies_to_source():
    service, repository, factory = _service()
    now = datetime(2026, 8, 17, 12, 0, tzinfo=BEIJING)
    _prepare_group_tip_event(repository, now)

    result = _receive(
        service,
        "group-tip-success",
        "group-tip-donor",
        "/打赏 收款 员工 5",
        now,
    )

    assert _replies_for(factory, result.message_id) == [
        "热心员工 向 收款 员工 打赏了 5 摸鱼币。"
    ]
    assert repository.find_user("group-tip-donor").balance == 5
    assert repository.find_user("group-tip-target").balance == 5

    current = _receive(
        service,
        "group-tip-current",
        "group-tip-donor",
        "/当前游戏",
        now,
    )
    current_reply = _replies_for(factory, current.message_id)[0]
    assert "当前游戏：随机事件" in current_reply
    assert "状态：打赏中" in current_reply
    assert "可用指令：/打赏 员工名称 金额" in current_reply


def test_random_event_tip_command_reaches_business_validation_before_tipping():
    service, repository, factory = _service()
    now = datetime(2026, 8, 17, 12, 0, tzinfo=BEIJING)
    repository.create_random_event_scene(
        "进行中场景", "报名", ["开始"], 1, 1, [("员工", 1)]
    )
    repository.set_random_event_settings(["12:00"], "{可选身份}", 15, 5)
    repository.create_user("in-progress-player", "进行中玩家", now, 10)
    repository.schedule_random_events(now)
    repository.run_random_event_jobs(now)
    _mark_random_event_signup_notice_sent(repository)
    assert repository.join_random_event("in-progress-player", "员工", now) == "started"

    result = _receive(
        service,
        "tip-before-phase",
        "in-progress-player",
        "/打赏 进行中玩家 1",
        now,
    )

    assert _replies_for(factory, result.message_id) == [
        "当前不在随机事件打赏阶段。"
    ]
    assert repository.find_user("in-progress-player").balance == 10


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("/打赏", "请用 /打赏 员工名称 金额。"),
        ("/打赏 收款 员工", "打赏金额必须是正整数。"),
        ("/打赏 收款 员工 ０", "打赏金额必须是正整数。"),
        ("/打赏 收款 员工 -1", "打赏金额必须是正整数。"),
        ("/打赏 不存在 1", "未找到该员工。"),
    ],
)
def test_random_event_tip_command_reports_validation(content, expected):
    service, repository, factory = _service()
    now = datetime(2026, 8, 17, 12, 0, tzinfo=BEIJING)
    _prepare_group_tip_event(repository, now)

    _receive(service, f"group-tip-invalid-{content}", "group-tip-donor", content, now)

    assert _latest_reply(factory) == expected


def test_lucky_red_packet_commands_create_claim_complete_and_are_idempotent():
    service, repository, factory = _service(red_packet_random=Random(1))
    now = datetime(2026, 8, 11, 12, 0, tzinfo=UTC)
    repository.create_user("packet-issuer", "发包人", now, 10)
    repository.create_user("packet-other", "抢包人", now, 0)

    _receive(service, "packet-create", "packet-issuer", "/发红包 2 2", now)
    assert _latest_reply(factory) == (
        "【随机运气红包】发包人发出 2 份共 2 摸鱼币的红包，"
        "10 分钟内发送 /抢红包。"
    )

    first = _receive(
        service, "packet-claim-1", "packet-issuer", "/抢红包", now
    )
    duplicate = _receive(
        service, "packet-claim-1", "packet-issuer", "/抢红包", now
    )
    assert first.inserted is True
    assert duplicate.inserted is False
    assert len(_replies_for(factory, first.message_id)) == 1

    second = _receive(
        service, "packet-claim-2", "packet-other", "/抢红包", now
    )
    replies = _replies_for(factory, second.message_id)
    assert len(replies) == 2
    assert "抢包人抢到" in replies[0]
    assert "剩余 0/2 份" in replies[0]
    assert "手气最佳" in replies[1]
    assert "手气最差" in replies[1]
    assert "空包" in replies[1]
    assert sum(user.balance for user in repository.list_users()) == 10


@pytest.mark.parametrize(
    "content",
    (
        "/发红包",
        "/发红包 ２ 2",
        "/发红包 2 2.0",
        "/发红包 1 2",
        "/发红包 51 51",
        "/发红包 3 2",
        "/发红包 2 100000",
    ),
)
def test_lucky_red_packet_rejects_invalid_creation_syntax(content):
    service, repository, factory = _service()
    now = datetime(2026, 8, 11, 12, 0, tzinfo=UTC)
    repository.create_user("packet-invalid", "参数玩家", now, 100000)

    _receive(service, f"invalid-{content}", "packet-invalid", content, now)

    reply = _latest_reply(factory)
    assert reply in {
        "请用 /发红包 人数 总金额 创建红包。",
        "红包人数必须是 2–50，总金额必须是人数至 99999 的半角整数。",
    }
    assert repository.find_user("packet-invalid").balance == 100000


def test_lucky_red_packet_reports_business_rejections_and_help():
    service, repository, factory = _service()
    now = datetime(2026, 8, 11, 12, 0, tzinfo=UTC)
    repository.create_user("packet-poor", "穷玩家", now, 1)

    _receive(service, "packet-poor-create", "packet-poor", "/发红包 2 2", now)
    assert _latest_reply(factory) == "余额不足，无法发出这个红包。"
    _receive(service, "packet-no-active", "packet-poor", "/抢红包", now)
    assert _latest_reply(factory) == "当前没有可以领取的红包。"
    _receive(service, "packet-help", "packet-poor", "/帮助 基础", now)
    reply = _latest_reply(factory)
    assert "/发红包 人数 总金额" in reply
    assert "/抢红包" in reply


def test_join_registers_employee_with_zero_balance_and_beijing_timestamp():
    from dzmm_bot.core.schema import UserRecord

    service, repository, factory = _service()
    received_at = datetime(2026, 8, 5, 1, 5, tzinfo=UTC)

    _receive(service, "message-1", "platform-xiaoming", "/入职 小明", received_at)

    with factory() as session:
        employee = session.scalar(select(UserRecord))
        assert employee.platform_id == "platform-xiaoming"
        assert employee.display_name == "小明"
        assert employee.employee_number == 1
        assert employee.balance == 0
        assert employee.joined_at == received_at.astimezone(BEIJING)
    assert _latest_reply(factory) == (
        "小明，欢迎入职摸鱼公司。你的工号：#0001。"
        "当前余额：0 摸鱼币。"
    )

    me = _receive(service, "message-me", "platform-xiaoming", "/我", received_at)
    assert "工号：#0001" in _replies_for(factory, me.message_id)[0]
    balance = _receive(
        service, "message-balance", "platform-xiaoming", "/余额", received_at
    )
    assert "#0001" not in _replies_for(factory, balance.message_id)[0]


def test_join_and_rename_commands_reject_occupied_names():
    service, repository, factory = _service()
    now = datetime(2026, 8, 11, 12, 0, tzinfo=UTC)
    repository.create_user("rename-1", "甲", now, 10)
    repository.create_user("rename-2", "乙", now, 20)

    join_conflict = _receive(
        service, "join-conflict", "rename-3", "/入职 乙", now
    )
    rename_conflict = _receive(
        service, "rename-conflict", "rename-1", "/修改名称 乙", now
    )
    existing_platform = _receive(
        service, "join-existing", "rename-1", "/入职 乙", now
    )

    assert _replies_for(factory, join_conflict.message_id) == ["名称已被占用。"]
    assert _replies_for(factory, rename_conflict.message_id) == ["名称已被占用。"]
    assert _replies_for(factory, existing_platform.message_id) == [
        "甲已经在职，当前余额：10 摸鱼币。"
    ]
    employee = repository.find_user("rename-1")
    assert employee.display_name == "甲"
    assert employee.employee_number == 1
    assert employee.balance == 10


def test_rename_command_reports_usage_validation_membership_and_no_change():
    service, repository, factory = _service()
    now = datetime(2026, 8, 11, 12, 0, tzinfo=UTC)
    repository.create_user("rename-errors", "原名", now, 0)

    cases = (
        ("rename-usage", "rename-errors", "/修改名称", "请用 /修改名称 新名称 修改自己的名称。"),
        (
            "rename-long",
            "rename-errors",
            f"/修改名称 {'名' * 65}",
            "名称长度必须为 1–64 个字符。",
        ),
        ("rename-missing", "missing", "/修改名称 新名", "请先用 /入职 名字 加入摸鱼公司。"),
        ("rename-same", "rename-errors", "/修改名称 原名", "名称没有变化。"),
    )
    for message_id, sender, content, expected in cases:
        result = _receive(service, message_id, sender, content, now)
        assert _replies_for(factory, result.message_id) == [expected]

    help_result = _receive(
        service, "rename-help", "rename-errors", "/帮助 基础", now
    )
    assert "/修改名称 新名称" in _replies_for(factory, help_result.message_id)[0]


def test_personal_profile_commands_edit_and_show_only_profile_text():
    service, repository, factory = _service()
    now = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
    repository.create_user("profile-player", "档案玩家", now, 20)

    _receive(service, "profile-edit", "profile-player", "/编辑档案 喜欢桌游\n住在上海", now)
    assert _latest_reply(factory) == "个人档案已更新。"
    _receive(service, "profile-show", "profile-player", "/我的档案", now)
    assert _latest_reply(factory) == "喜欢桌游\n住在上海"
    assert repository.find_user("profile-player").balance == 10
    assert repository.get_profile_settings().shared_labor == 4

    help_result = _receive(
        service, "profile-help", "profile-player", "/帮助 基础", now
    )
    help_reply = _replies_for(factory, help_result.message_id)[0]
    assert "/编辑档案 档案内容" in help_reply
    assert "/我的档案" in help_reply


def test_personal_profile_commands_validate_membership_length_and_empty_state():
    service, repository, factory = _service()
    now = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
    repository.create_user("profile-player", "档案玩家", now, 20)

    cases = (
        ("profile-missing", "missing", "/编辑档案 内容", "请先用 /入职 名字 加入摸鱼公司。"),
        ("profile-usage", "profile-player", "/编辑档案", "请用 /编辑档案 档案内容 更新个人档案。"),
        ("profile-long", "profile-player", f"/编辑档案 {'字' * 801}", "个人档案不能超过 800 个字符。"),
        ("profile-empty", "profile-player", "/我的档案", "你还没有填写个人档案，请发送 /编辑档案 档案内容"),
    )
    for message_id, sender, content, expected in cases:
        _receive(service, message_id, sender, content, now)
        assert _latest_reply(factory) == expected

    _receive(service, "profile-max", "profile-player", f"/编辑档案 {'字' * 800}", now)
    assert _latest_reply(factory) == "个人档案已更新。"


def test_personal_profile_unchanged_and_resource_failures_do_not_partially_charge():
    service, repository, factory = _service()
    now = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
    repository.create_user("profile-player", "档案玩家", now, 10)

    _receive(service, "profile-first", "profile-player", "/编辑档案 第一版", now)
    _receive(service, "profile-same", "profile-player", "/编辑档案 第一版", now)
    assert _latest_reply(factory) == "档案内容没有变化。"
    assert repository.get_profile_settings().shared_labor == 4

    _receive(service, "profile-poor", "profile-player", "/编辑档案 第二版", now)
    assert _latest_reply(factory) == "余额不足，编辑档案需要 10 摸鱼币。"
    assert repository.get_profile_settings().shared_labor == 4

    repository.set_profile_settings(0, 0, expected_version=0)
    _receive(service, "profile-no-labor", "profile-player", "/编辑档案 第二版", now)
    assert _latest_reply(factory) == "当前公共人力不足，暂时无法编辑档案。"
    assert repository.get_personal_profile("profile-player") == "第一版"


def test_profile_image_command_validates_reference_and_profile_prerequisite():
    service, repository, _ = _service()
    now = datetime(2026, 8, 13, 12, 0, tzinfo=UTC)
    repository.create_user("image-player", "形象玩家", now, 20)
    handler = service._command_handler

    assert handler.handle(InboundMessage(
        "image-usage", "image-player", "/编辑档案形象", now
    )) == "请先完成个人档案，再设置档案形象。"
    reference = MessageReference(
        "source-image", "other", "image", "https://cdn.example.com/profile.png"
    )
    assert handler.handle(InboundMessage(
        "image-no-profile", "image-player", "/编辑档案形象", now,
        reference=reference,
    )) == "请先完成个人档案，再设置档案形象。"
    assert handler.handle(InboundMessage(
        "image-not-joined", "missing", "/编辑档案形象", now,
        reference=reference,
    )) == "请先用 /入职 名字 加入摸鱼公司。"

    repository.set_personal_profile_by_admin("image-player", "个人介绍")
    assert handler.handle(InboundMessage(
        "image-invalid-url", "image-player", "/编辑档案形象", now,
        reference=MessageReference("invalid", "other", "image", "not-a-url"),
    )) == "请回复一张图片后发送 /编辑档案形象。"
    assert repository.find_user("image-player").balance == 20


def test_basic_help_lists_profile_image_command():
    service, repository, factory = _service()
    now = datetime(2026, 8, 13, 12, 0, tzinfo=UTC)
    repository.create_user("image-player", "形象玩家", now, 20)

    _receive(service, "profile-image-help", "image-player", "/帮助 基础", now)

    assert "/编辑档案形象（回复一张图片）" in _latest_reply(factory)


def test_profile_image_command_updates_and_my_profile_returns_optional_image_reply():
    from dzmm_bot.core.service import CommandReply

    service, repository, _ = _service()
    now = datetime(2026, 8, 13, 12, 0, tzinfo=UTC)
    repository.create_user("image-player", "形象玩家", now, 30)
    repository.set_personal_profile_by_admin("image-player", "喜欢桌游")
    handler = service._command_handler
    image_url = "https://cdn.example.com/profile.webp"
    reference = MessageReference("source-image", "other", "image", image_url)

    assert handler.handle(InboundMessage(
        "image-update", "image-player", "/编辑档案形象", now,
        reference=reference,
    )) == "档案形象已更新。"
    shown = handler.handle(InboundMessage(
        "image-show", "image-player", "/我的档案", now
    ))

    assert shown == [
        CommandReply("喜欢桌游"),
        CommandReply("", content_type="image", image_url=image_url, image_alt="档案形象"),
    ]
    assert repository.find_user("image-player").balance == 20
    assert repository.get_profile_settings().shared_labor == 4


def test_my_profile_service_queues_text_then_image():
    from dzmm_bot.core.schema import OutboundRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 13, 12, 0, tzinfo=UTC)
    repository.create_user("image-player", "形象玩家", now, 30)
    repository.set_personal_profile_by_admin("image-player", "喜欢桌游")
    repository.set_profile_image_by_admin(
        "image-player", "https://cdn.example.com/profile.webp"
    )

    result = _receive(service, "image-show-service", "image-player", "/我的档案", now)

    with factory() as session:
        replies = list(session.scalars(
            select(OutboundRecord)
            .where(OutboundRecord.inbound_message_id == result.message_id)
            .order_by(OutboundRecord.reply_index)
        ))
    assert [reply.content_type for reply in replies] == ["text", "image"]
    assert [reply.text for reply in replies] == ["喜欢桌游", ""]
    assert replies[1].image_url == "https://cdn.example.com/profile.webp"


def test_profile_image_command_unchanged_and_resource_failures_are_reported():
    service, repository, _ = _service()
    now = datetime(2026, 8, 13, 12, 0, tzinfo=UTC)
    repository.create_user("image-player", "形象玩家", now, 10)
    repository.set_personal_profile_by_admin("image-player", "个人介绍")
    handler = service._command_handler
    first_url = "https://cdn.example.com/a.png"

    assert handler.handle(InboundMessage(
        "image-first", "image-player", "/编辑档案形象", now,
        reference=MessageReference("a", "other", "image", first_url),
    )) == "档案形象已更新。"
    assert handler.handle(InboundMessage(
        "image-same", "image-player", "/编辑档案形象", now,
        reference=MessageReference("a", "other", "image", first_url),
    )) == "档案形象没有变化。"
    assert handler.handle(InboundMessage(
        "image-poor", "image-player", "/编辑档案形象", now,
        reference=MessageReference("b", "other", "image", "https://cdn.example.com/b.png"),
    )) == "余额不足，编辑档案形象需要 10 摸鱼币。"

    repository.set_profile_settings(0, 0, expected_version=0)
    assert handler.handle(InboundMessage(
        "image-no-labor", "image-player", "/编辑档案形象", now,
        reference=MessageReference("c", "other", "image", "https://cdn.example.com/c.png"),
    )) == "当前公共人力不足，暂时无法编辑档案形象。"


def test_number_bomb_group_commands_start_join_and_reject_group_reports():
    service, repository, factory = _service(number_bomb_random=Random(5))
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
    for index in range(1, 4):
        _receive(service, f"join-{index}", f"bomb-p{index}", f"/入职 炸弹{index}", now)
    repository.upsert_direct_chats(
        [(f"bomb-p{index}", f"direct-bomb-p{index}") for index in range(1, 4)],
        now,
    )

    _receive(service, "bad-start", "bomb-p1", "/蹦蹦数字炸弹 6", now)
    assert _latest_reply(factory) == (
        "请发送 /蹦蹦数字炸弹 创建普通局，或发送 /蹦蹦数字炸弹 积分赛 "
        "创建固定8人、12轮积分赛。"
    )
    _receive(service, "start", "bomb-p1", "/蹦蹦数字炸弹", now)
    assert "炸弹1 发起了报名，当前 1 人" in _latest_reply(factory)
    _receive(service, "add-2", "bomb-p2", "/加入", now)
    assert "当前 2 人" in _latest_reply(factory)
    _receive(service, "add-3", "bomb-p3", "/加入", now)
    assert "当前 3 人" in _latest_reply(factory)
    _receive(service, "manual-start", "bomb-p2", "/开始", now)
    started = _latest_reply(factory)
    assert "第 1 轮 - 真心话" in started
    assert "参与者：炸弹1、炸弹2、炸弹3" in started
    assert started.count("请按这个格式报数给我 /报数 数字") == 3
    assert "倍率" not in started
    assert "×1.2" not in started

    reminder = repository.run_number_bomb_jobs(now + timedelta(seconds=15))[0]
    assert "倍率" not in reminder
    assert "×1.2" not in reminder

    _receive(service, "group-report", "bomb-p1", "/报数 29", now)
    assert _latest_reply(factory) == "请私聊总监事发送 /报数 1-100，群内报数不会生效。"


def test_number_bomb_points_tournament_command_auto_starts_at_eight_players():
    service, repository, factory = _service(number_bomb_random=Random(5))
    now = datetime(2026, 8, 18, 12, 0, tzinfo=UTC)
    for index in range(1, 9):
        repository.create_user(
            f"points-command-p{index}", f"积分玩家{index}", now, 0
        )
    repository.upsert_direct_chats(
        [
            (f"points-command-p{index}", f"direct-points-command-p{index}")
            for index in range(1, 9)
        ],
        now,
    )

    _receive(
        service,
        "points-command-start",
        "points-command-p1",
        "/蹦蹦数字炸弹 积分赛",
        now,
    )
    assert "固定 8 人" in _latest_reply(factory)
    assert "当前 1/8 人" in _latest_reply(factory)
    for index in range(2, 8):
        _receive(
            service,
            f"points-command-join-{index}",
            f"points-command-p{index}",
            "/加入",
            now,
        )

    _receive(
        service,
        "points-command-join-8",
        "points-command-p8",
        "/加入",
        now,
    )

    reply = _latest_reply(factory)
    assert "第 1/12 轮 - 真心话" in reply
    assert "积分玩家1、积分玩家2、积分玩家3、积分玩家4" in reply
    assert reply.count("请按这个格式报数给我 /报数 数字") == 8
    assert repository.number_bomb_game_summary().state == "collecting"


def test_number_bomb_points_tournament_exit_and_end_publish_tournament_result():
    service, repository, factory = _service(number_bomb_random=Random(5))
    now = datetime(2026, 8, 18, 12, 0, tzinfo=UTC)
    for index in range(1, 9):
        repository.create_user(
            f"points-control-p{index}", f"控制玩家{index}", now, 0
        )
    repository.upsert_direct_chats(
        [
            (f"points-control-p{index}", f"direct-points-control-p{index}")
            for index in range(1, 9)
        ],
        now,
    )
    repository.start_number_bomb_game(
        "points-control-p1", now, mode="points_tournament"
    )
    for index in range(2, 9):
        repository.join_number_bomb_game(f"points-control-p{index}", now)

    _receive(
        service,
        "points-control-exit",
        "points-control-p8",
        "/退出",
        now + timedelta(seconds=1),
    )
    assert "退出积分赛" in _latest_reply(factory)
    assert "后续每轮 -3 分" in _latest_reply(factory)

    _receive(
        service,
        "points-control-current",
        "points-control-p1",
        "/当前游戏",
        now + timedelta(seconds=1),
    )
    assert "蹦蹦数字炸弹积分赛" in _latest_reply(factory)
    assert "第 1/12 轮" in _latest_reply(factory)
    assert "你的积分：0 分" in _latest_reply(factory)

    _receive(
        service,
        "points-control-end",
        "points-control-p1",
        "/结束游戏",
        now + timedelta(seconds=2),
    )
    reply = _latest_reply(factory)
    assert "提前结束" in reply
    assert "最终积分榜" in reply


def test_current_game_reports_number_bomb_and_next_commands():
    service, repository, factory = _service()
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
    repository.create_user("current-p1", "甲", now, 20)
    repository.upsert_direct_chats([("current-p1", "direct-current-p1")], now)
    repository.start_number_bomb_game("current-p1", now)

    _receive(service, "current-game", "current-p1", "/当前游戏", now)

    reply = _latest_reply(factory)
    assert "蹦蹦数字炸弹" in reply
    assert "报名中" in reply
    assert "/开始" in reply


def test_number_bomb_skip_command_removes_targets_from_entire_game():
    service, repository, factory = _service()
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
    for index in range(1, 6):
        repository.create_user(f"skip-command-p{index}", f"跳过玩家{index}", now, 0)
        repository.upsert_direct_chats(
            [(f"skip-command-p{index}", f"direct-skip-command-p{index}")], now
        )
    repository.start_number_bomb_game("skip-command-p1", now)
    for index in range(2, 6):
        repository.join_number_bomb_game(f"skip-command-p{index}", now)
    repository.start_number_bomb_round("skip-command-p1", now)

    _receive(service, "skip-early", "skip-command-p1", "/跳过 2", now)
    assert "首次未报数提醒后" in _latest_reply(factory)
    repository.run_number_bomb_jobs(now + timedelta(seconds=15))
    _receive(service, "skip-batch", "skip-command-p1", "/跳过 2 4", now)

    reply = _latest_reply(factory)
    assert "2号 跳过玩家2" in reply
    assert "4号 跳过玩家4" in reply
    assert "已从整场移除" in reply
    assert [(player.roster_order, player.state) for player in repository.number_bomb_game_summary().players] == [
        (1, "current"), (3, "current"), (5, "current")
    ]


def test_skip_without_a_matching_game_reports_unavailable():
    service, _, factory = _service()
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)

    _receive(service, "skip-no-game", "outsider", "/跳过 2", now)

    assert _latest_reply(factory) == "当前没有可执行跳过的游戏。"


def test_end_game_hits_waiting_memory_duel_instead_of_undercover_fallback():
    service, repository, factory = _service()
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
    repository.create_user("memory-host", "甲", now, 20)
    repository.start_memory_assessment_duel("memory-host", now)

    _receive(service, "end-memory", "memory-host", "/结束游戏", now)

    reply = _latest_reply(factory)
    assert "记忆考核" in reply
    assert "谁是卧底" not in reply
    assert repository.active_gameplay_summary("memory-host", now).game_type is None


def test_generic_exit_cancels_waiting_memory_duel_immediately():
    service, repository, factory = _service()
    now = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)
    repository.create_user("memory-exit-host", "甲", now, 20)
    repository.start_memory_assessment_duel("memory-exit-host", now)

    _receive(service, "exit-memory", "memory-exit-host", "/退出", now)

    assert "已取消" in _latest_reply(factory)
    assert repository.active_gameplay_summary("memory-exit-host", now).game_type is None
    assert repository.find_user("memory-exit-host").balance == 20


def test_board_member_can_force_end_another_players_memory_assessment():
    from dzmm_bot.core.schema import RankRecord, UserRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 11, 1, 0, tzinfo=UTC)
    repository.create_user("memory-player", "记忆玩家", now, 0)
    repository.create_user("board", "董事", now, 0)
    with factory.begin() as session:
        board_rank = session.scalar(
            select(RankRecord).where(RankRecord.is_board.is_(True))
        )
        board = session.scalar(
            select(UserRecord).where(UserRecord.platform_id == "board")
        )
        assert board_rank is not None
        assert board is not None
        board.rank_id = board_rank.id
    repository.start_memory_assessment_single("memory-player", now)

    _receive(service, "board-force-end", "board", "/结束游戏", now)

    assert repository.active_gameplay_summary("board", now).game_type is None
    assert _latest_reply(factory) == "【记忆考核】管理员已强制结束当前游戏。"


def test_nonboard_group_manager_cannot_force_end_another_players_game():
    from dzmm_bot.core.schema import RankRecord, UserRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 11, 1, 0, tzinfo=UTC)
    repository.create_user("memory-player", "记忆玩家", now, 0)
    repository.create_user("manager", "负责人", now, 0)
    with factory.begin() as session:
        manager_rank = session.scalar(
            select(RankRecord).where(
                RankRecord.has_group_management.is_(True),
                RankRecord.is_board.is_(False),
            )
        )
        manager = session.scalar(
            select(UserRecord).where(UserRecord.platform_id == "manager")
        )
        assert manager_rank is not None
        assert manager is not None
        manager.rank_id = manager_rank.id
    repository.start_memory_assessment_single("memory-player", now)

    _receive(service, "manager-force-end", "manager", "/结束游戏", now)

    assert _latest_reply(factory) == (
        "已命中当前记忆考核；对战开始后请发送 /退出 执行投降，"
        "等待对手阶段可直接取消。"
    )
    assert (
        repository.active_gameplay_summary("manager", now).game_type
        == "memory_single"
    )


def test_board_member_force_end_is_not_blocked_by_random_event_rules():
    from dzmm_bot.core.schema import RankRecord, UserRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 11, 10, 0, tzinfo=BEIJING)
    repository.create_user("board", "董事", now, 0)
    with factory.begin() as session:
        board_rank = session.scalar(
            select(RankRecord).where(RankRecord.is_board.is_(True))
        )
        board = session.scalar(
            select(UserRecord).where(UserRecord.platform_id == "board")
        )
        assert board_rank is not None
        assert board is not None
        board.rank_id = board_rank.id
    repository.create_random_event_scene(
        "会议室", "临时会议开始。", ["正式开始。"], 4, 1, [("员工", 1)]
    )
    repository.set_random_event_settings(
        ["10:00"], "可选身份：{可选身份}", 15, 5
    )
    repository.schedule_random_events(now)
    repository.run_random_event_jobs(now)

    _receive(service, "board-force-end-event", "board", "/结束游戏", now)

    assert repository.active_gameplay_summary("board", now).game_type is None
    assert _latest_reply(factory) == "【随机事件】管理员已强制结束当前游戏。"


def test_board_member_force_end_settles_random_event_tipping_phase():
    from dzmm_bot.core.schema import RankRecord, UserRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 11, 10, 0, tzinfo=BEIJING)
    repository.create_user("tipping-board", "打赏董事", now, 0)
    repository.create_user("tipping-player", "事件玩家", now, 0)
    with factory.begin() as session:
        board_rank = session.scalar(
            select(RankRecord).where(RankRecord.is_board.is_(True))
        )
        board = session.scalar(
            select(UserRecord).where(UserRecord.platform_id == "tipping-board")
        )
        assert board_rank is not None
        assert board is not None
        board.rank_id = board_rank.id
    repository.create_random_event_scene(
        "强制结算场", "报名", ["正式开始。"], 4, 1, [("员工", 1)]
    )
    repository.set_random_event_settings(
        ["10:00"], "可选身份：{可选身份}", 15, 5
    )
    repository.schedule_random_events(now)
    repository.run_random_event_jobs(now)
    _mark_random_event_signup_notice_sent(repository)
    assert repository.join_random_event("tipping-player", "员工", now) == "started"
    assert repository.leave_random_event("tipping-player", now) == "left_without_reward"

    _receive(
        service,
        "board-force-end-tipping",
        "tipping-board",
        "/结束游戏",
        now,
    )

    assert repository.active_gameplay_summary("tipping-board", now).game_type is None
    assert _latest_reply(factory).startswith("【随机事件打赏已强制结束】")


def test_board_bonus_command_grants_single_and_all_employees():
    from dzmm_bot.core.schema import RankRecord, UserRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 11, 10, 0, tzinfo=BEIJING)
    board, _ = repository.create_user("board", "董事", now, 0)
    repository.create_user("recipient", "苏  白", now, 0)
    repository.create_user("other", "其他员工", now, 0)
    with factory.begin() as session:
        board_rank = session.scalar(
            select(RankRecord).where(RankRecord.is_board.is_(True))
        )
        assert board_rank is not None
        session.get(UserRecord, board.id).rank_id = board_rank.id

    _receive(service, "single-bonus", "board", "/发奖金 苏  白 10", now)

    assert _latest_reply(factory) == "【奖金】董事向苏  白发放 10 摸鱼币。"
    assert repository.find_user("recipient").balance == 10

    _receive(service, "all-bonus", "board", "/发奖金 全部 7", now)

    assert _latest_reply(factory) == "【奖金】董事向全体 3 名员工每人发放 7 摸鱼币。"
    assert {user.platform_id: user.balance for user in repository.list_users()} == {
        "board": 7,
        "recipient": 17,
        "other": 7,
    }


def test_board_bonus_all_target_precedes_name_lookup_and_is_idempotent():
    from dzmm_bot.core.schema import RankRecord, UserRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 11, 10, 0, tzinfo=BEIJING)
    board, _ = repository.create_user("board", "董事", now, 0)
    repository.create_user("reserved-name", "全部", now, 0)
    with factory.begin() as session:
        board_rank = session.scalar(
            select(RankRecord).where(RankRecord.is_board.is_(True))
        )
        assert board_rank is not None
        session.get(UserRecord, board.id).rank_id = board_rank.id

    first = _receive(service, "same-bonus", "board", "/发奖金 全部 7", now)
    duplicate = _receive(service, "same-bonus", "board", "/发奖金 全部 7", now)

    assert first.inserted is True
    assert duplicate.inserted is False
    assert _latest_reply(factory) == "【奖金】董事向全体 2 名员工每人发放 7 摸鱼币。"
    assert {user.platform_id: user.balance for user in repository.list_users()} == {
        "board": 7,
        "reserved-name": 7,
    }


def test_board_bonus_command_rejects_nonboard_and_missing_targets():
    from dzmm_bot.core.schema import RankRecord, UserRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 11, 10, 0, tzinfo=BEIJING)
    board, _ = repository.create_user("board", "董事", now, 0)
    manager, _ = repository.create_user("manager", "负责人", now, 0)
    repository.create_user("target", "目标员工", now, 0)
    with factory.begin() as session:
        board_rank = session.scalar(
            select(RankRecord).where(RankRecord.is_board.is_(True))
        )
        manager_rank = session.scalar(
            select(RankRecord).where(
                RankRecord.has_group_management.is_(True),
                RankRecord.is_board.is_(False),
            )
        )
        assert board_rank is not None
        assert manager_rank is not None
        session.get(UserRecord, board.id).rank_id = board_rank.id
        session.get(UserRecord, manager.id).rank_id = manager_rank.id

    _receive(service, "unauthorized-bonus", "manager", "/发奖金 目标员工 10", now)
    assert _latest_reply(factory) == "只有核心董事会成员可以发放奖金。"
    _receive(service, "unauthorized-bonus-traditional", "manager", "/發獎金 目标员工 10", now)
    assert _latest_reply(factory) == "只有核心董事会成员可以发放奖金。"
    _receive(service, "missing-bonus", "board", "/发奖金 不存在 10", now)
    assert _latest_reply(factory) == "未找到该员工，请检查员工名。"
    assert all(user.balance == 0 for user in repository.list_users())

    _receive(service, "numbered-bonus", "board", "/发奖金 #0003 10", now)
    assert _latest_reply(factory) == "【奖金】董事向目标员工发放 10 摸鱼币。"
    assert repository.find_user("target").balance == 10


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("/发奖金", "请回复目标员工发送 /发奖金 金额，或使用 /发奖金 员工名 金额、/发奖金 全部 金额。"),
        ("/发奖金 苏白", "请回复目标员工发送 /发奖金 金额，或使用 /发奖金 员工名 金额、/发奖金 全部 金额。"),
        ("/发奖金 苏白 0", "奖金金额必须是 1–99999 的整数。"),
        ("/发奖金 苏白 -1", "奖金金额必须是 1–99999 的整数。"),
        ("/发奖金 苏白 1.5", "奖金金额必须是 1–99999 的整数。"),
        ("/发奖金 苏白 １００", "奖金金额必须是 1–99999 的整数。"),
        ("/发奖金 苏白 100000", "奖金金额必须是 1–99999 的整数。"),
    ],
)
def test_board_bonus_command_rejects_invalid_syntax_and_amounts(content, expected):
    from dzmm_bot.core.schema import RankRecord, UserRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 11, 10, 0, tzinfo=BEIJING)
    board, _ = repository.create_user("board", "董事", now, 0)
    repository.create_user("recipient", "苏白", now, 0)
    with factory.begin() as session:
        board_rank = session.scalar(
            select(RankRecord).where(RankRecord.is_board.is_(True))
        )
        assert board_rank is not None
        session.get(UserRecord, board.id).rank_id = board_rank.id

    _receive(service, f"invalid-bonus-{content}", "board", content, now)

    assert _latest_reply(factory) == expected
    assert all(user.balance == 0 for user in repository.list_users())


def test_board_bonus_can_target_replied_employee():
    from dzmm_bot.core.schema import RankRecord, UserRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 25, 10, 0, tzinfo=BEIJING)
    board, _ = repository.create_user("board-reply", "董事", now, 0)
    recipient, _ = repository.create_user("recipient-reply", "苏白", now, 0)
    with factory.begin() as session:
        board_rank = session.scalar(select(RankRecord).where(RankRecord.is_board.is_(True)))
        session.get(UserRecord, board.id).rank_id = board_rank.id

    service.receive_inbound(
        InboundMessage(
            "reply-bonus",
            "board-reply",
            "/发奖金 6",
            now,
            reference=MessageReference(
                message_id="target-message",
                sender_platform_id="recipient-reply",
                content_type="text",
                text="你好",
            ),
        )
    )

    assert "向苏白发放 6 摸鱼币" in _latest_reply(factory)
    assert repository.find_user("recipient-reply").balance == 6


def test_help_basic_lists_board_bonus_command():
    service, _, factory = _service()
    now = datetime(2026, 8, 11, 10, 0, tzinfo=BEIJING)

    _receive(service, "bonus-help", "viewer", "/帮助 基础", now)

    assert (
        "回复目标发送 /发奖金 金额；也支持 /发奖金 员工名 金额、"
        "/发奖金 全部 金额：仅核心董事会发放"
    ) in _latest_reply(factory)


def test_checkin_awards_five_once_per_beijing_date_and_uses_beijing_dates():
    from dzmm_bot.core.schema import DailyCheckinRecord, UserRecord

    service, _, factory = _service()
    _receive(
        service,
        "message-1",
        "platform-xiaoming",
        "/入职 小明",
        datetime(2026, 8, 5, 15, 0, tzinfo=UTC),
    )

    _receive(
        service,
        "message-2",
        "platform-xiaoming",
        "/打卡",
        datetime(2026, 8, 5, 15, 30, tzinfo=UTC),
    )
    assert _latest_reply(factory) == "打卡成功，领取 5 摸鱼币。当前余额：5 摸鱼币。"

    _receive(
        service,
        "message-3",
        "platform-xiaoming",
        "/打卡",
        datetime(2026, 8, 5, 15, 45, tzinfo=UTC),
    )
    assert _latest_reply(factory) == "今天已经打过卡啦，明天再来。"

    _receive(
        service,
        "message-4",
        "platform-xiaoming",
        "/打卡",
        datetime(2026, 8, 5, 16, 0, tzinfo=UTC),
    )
    assert _latest_reply(factory) == "打卡成功，领取 5 摸鱼币。当前余额：10 摸鱼币。"

    with factory() as session:
        employee = session.scalar(select(UserRecord))
        checkins = session.scalars(
            select(DailyCheckinRecord).order_by(DailyCheckinRecord.checkin_date)
        ).all()
        assert employee.balance == 10
        assert [record.checkin_date.isoformat() for record in checkins] == [
            "2026-08-05",
            "2026-08-06",
        ]
        assert checkins[0].checked_in_at.tzinfo == BEIJING


def test_updated_economy_applies_to_future_join_but_checkin_uses_rank_reward():
    service, repository, factory = _service()
    repository.set_game_settings("工分", 3, 7, 5)
    received_at = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)

    _receive(service, "join", "platform-xiaoming", "/入职 小明", received_at)
    assert _latest_reply(factory) == (
        "小明，欢迎入职摸鱼公司。你的工号：#0001。当前余额：3 工分。"
    )

    _receive(service, "checkin", "platform-xiaoming", "/打卡", received_at)
    assert _latest_reply(factory) == "打卡成功，领取 5 工分。当前余额：8 工分。"

    _receive(service, "help", "platform-xiaoming", "/帮助 基础", received_at)
    assert "/打卡：按当前职位领取每日奖励" in _latest_reply(factory)


def test_balance_inventory_and_shop_require_employee_and_return_persisted_data():
    service, repository, factory = _service()
    received_at = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)

    _receive(service, "message-1", "platform-xiaoming", "/余额", received_at)
    assert _latest_reply(factory) == "请先用 /入职 名字 加入摸鱼公司。"

    _receive(service, "message-2", "platform-xiaoming", "/入职 小明", received_at)
    _receive(service, "message-3", "platform-xiaoming", "/我的物品", received_at)
    assert _latest_reply(factory) == "小明的物品：\n暂时空空如也。"

    nap_coupon = repository.add_item("工位午睡券", "允许正大光明眯十分钟。", 5, 3)
    gift = next(item for item in repository.list_shop_items() if item.system_key == "gift_basic")
    _receive(service, "message-4", "platform-xiaoming", "/商店", received_at)
    reply = _latest_reply(factory)
    assert f"#{gift.public_number} 初级赠送卡（3 摸鱼币，库存 不限，需 LV2）" in reply
    assert (
        f"#{nap_coupon.public_number} 工位午睡券（5 摸鱼币，库存 3）\n"
        "说明：允许正大光明眯十分钟。"
    ) in reply


def test_shop_lists_items_grouped_by_category_with_other_fallback():
    service, repository, factory = _service()
    received_at = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    _receive(service, "group-1", "platform-xiaoming", "/入职 小明", received_at)
    repository.add_item("纪念章", "自建收藏品", 1, 5, category="收藏")
    repository.add_item("杂物", "未分类商品", 2, 5)

    _receive(service, "group-2", "platform-xiaoming", "/商店", received_at)
    reply = _latest_reply(factory)

    assert "◆ 礼物赠送" in reply
    assert "◆ 刮刮乐" in reply
    assert "◆ 功能道具" in reply
    assert "◆ 收藏" in reply
    assert "◆ 其他" in reply
    assert (
        reply.index("◆ 礼物赠送")
        < reply.index("◆ 刮刮乐")
        < reply.index("◆ 功能道具")
        < reply.index("◆ 收藏")
        < reply.index("◆ 其他")
    )


def test_shop_purchase_inventory_and_scratch_use_group_commands():
    service, repository, factory = _service()
    now = datetime(2026, 8, 25, 10, 0, tzinfo=BEIJING)
    repository.bootstrap_primary_group("https://www.aikda.com/chat?c=shop-main", now)
    repository.create_user("shopper", "购物者", now, 20)
    scratch = next(
        item for item in repository.list_shop_items() if item.system_key == "scratch_a"
    )

    for message_id, content in (
        ("buy", f"/购买 {scratch.public_number}"),
        ("inventory", "/我的物品"),
        ("use", f"/使用 {scratch.public_number}"),
    ):
        service.receive_inbound(
            InboundMessage(
                message_id,
                "shopper",
                content,
                now,
                source_type="group",
                chatroom_id="shop-main",
            )
        )
        reply = _latest_reply(factory)
        if message_id == "buy":
            assert "已购买" in reply and "余额 15 摸鱼币" in reply
        elif message_id == "inventory":
            assert f"#{scratch.public_number} 刮刮卡 A × 1" in reply
        else:
            assert "刮出" in reply


def test_shop_commands_reject_direct_chat():
    service, repository, factory = _service()
    now = datetime(2026, 8, 25, 10, 0, tzinfo=BEIJING)
    repository.create_user("shopper", "购物者", now, 20)

    service.receive_inbound(
        InboundMessage(
            "direct-shop",
            "shopper",
            "/商店",
            now,
            source_type="direct",
            chatroom_id="direct-shopper",
        )
    )

    assert _latest_reply(factory) == "请回到群里发送 /商店。"


def test_adult_card_command_sends_private_scene_prompt_and_authorization_notice():
    from dzmm_bot.core.schema import (
        GroupChatRecord,
        OutboundRecord,
        PRIMARY_GROUP_CHAT_ID,
    )

    service, repository, factory = _service()
    now = datetime(2026, 8, 25, 10, 0, tzinfo=BEIJING)
    repository.bootstrap_primary_group("https://www.aikda.com/chat?c=adult-main", now)
    repository.create_user("adult-command-owner", "发起者", now, 100)
    repository.create_user("adult-command-target", "目标", now, 0)
    repository.upsert_direct_chats(
        [("adult-command-owner", "direct-adult-command")], now
    )
    with factory.begin() as session:
        session.get(GroupChatRecord, PRIMARY_GROUP_CHAT_ID).adult_shop_enabled = True
    item = next(
        row for row in repository.list_shop_items() if row.system_key == "adult_flirt"
    )

    for message_id, content in (
        ("adult-buy", f"/购买 {item.public_number}"),
        ("adult-use", f"/使用 {item.public_number}"),
    ):
        service.receive_inbound(
            InboundMessage(
                message_id,
                "adult-command-owner",
                content,
                now,
                source_type="group",
                chatroom_id="adult-main",
                reference=(
                    None
                    if message_id == "adult-buy"
                    else MessageReference(
                        message_id="target-source",
                        sender_platform_id="adult-command-target",
                        content_type="text",
                        text="目标消息",
                    )
                ),
            )
        )
    with factory.begin() as session:
        private_prompt = session.scalar(
            select(OutboundRecord).where(
                OutboundRecord.destination_chatroom_id == "direct-adult-command"
            )
        )
        assert "请发送 1–200 字" in private_prompt.text

    service.receive_inbound(
        InboundMessage(
            "adult-scene",
            "adult-command-owner",
            "双方同意的虚构场景",
            now,
            source_type="direct",
            chatroom_id="direct-adult-command",
        )
    )

    with factory.begin() as session:
        assert session.scalar(
            select(OutboundRecord.id).where(
                OutboundRecord.text.contains("卡片授权")
            )
        ) is not None


def test_me_alias_shows_balance_level_and_today_income_without_count():
    service, repository, factory = _service()
    received_at = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    repository.set_game_settings("摸鱼币", 3, 5, 5)

    _receive(service, "join", "platform-xiaoming", "/入职 小明", received_at)
    _receive(
        service,
        "activity",
        "platform-xiaoming",
        "一二三四五六七八九十",
        received_at,
    )
    _receive(service, "me", "platform-xiaoming", "/me", received_at)

    reply = _latest_reply(factory)
    assert reply.splitlines()[0] == "小明"
    assert "工号：#0001" in reply
    assert "3 摸鱼币" in reply
    assert "LV1" in reply
    assert "今日收益：3 摸鱼币" in reply
    assert "连续打卡：0 天" in reply
    assert "10" not in reply

    user = repository.find_user("platform-xiaoming")
    repository.record_balance_change(user.id, -5, "test", received_at)
    _receive(service, "me-net", "platform-xiaoming", "/我", received_at)
    assert "今日收益：-2 摸鱼币" in _latest_reply(factory)


@pytest.mark.parametrize('disable_mid_game', [False, True])
def test_undercover_group_commands_signup_deal_vote_and_settle(disable_mid_game):
    from dzmm_bot.core.schema import (
        UndercoverGamePlayerRecord,
        UndercoverGameRecord,
        UndercoverWordSetRecord,
        UserRecord,
    )

    service, repository, factory = _service()
    now = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    receive = _receive
    if disable_mid_game:
        group = repository.bootstrap_primary_group('https://www.aikda.com/chat?c=undercover-switch', now)
        receive = lambda *args: _group_receive(*args, group.chatroom_id)
    platform_ids = ["undercover-1", "undercover-2", "undercover-3", "undercover-4"]
    for number, platform_id in enumerate(platform_ids, start=1):
        receive(service, f"join-{number}", platform_id, f"/入职 员工{number}", now)
    with factory.begin() as session:
        session.add(
            UndercoverWordSetRecord(
                category="测试",
                civilian_word="咖啡",
                undercover_word="奶茶",
                enabled=True,
                created_at=now,
            )
        )
    repository.upsert_direct_chats(
        [(platform_id, f"direct-{platform_id}") for platform_id in platform_ids], now
    )

    receive(service, "undercover-start", platform_ids[0], "/谁是卧底 4", now)
    assert "报名开启" in _latest_reply(factory)
    for index, platform_id in enumerate(platform_ids[1:], start=2):
        receive(service, f"undercover-join-{index}", platform_id, "/加入", now)
    assert "正在私聊发放身份" in _latest_reply(factory)

    with factory() as session:
        game = session.scalar(select(UndercoverGameRecord))
        assert game is not None
        players = list(
            session.execute(
                select(
                    UserRecord.platform_id,
                    UndercoverGamePlayerRecord.role,
                    UndercoverGamePlayerRecord.seat_number,
                )
                .join(UserRecord, UserRecord.id == UndercoverGamePlayerRecord.user_id)
                .where(UndercoverGamePlayerRecord.game_id == game.id)
            )
        )
    for platform_id in platform_ids:
        repository.record_undercover_card_delivery(game.id, platform_id, True, now)
    undercover_seat = next(seat for _, role, seat in players if role == "undercover")
    seat_by_platform_id = {platform_id: seat for platform_id, _, seat in players}

    receive(service, "undercover-exit-next", platform_ids[0], "/退出", now)
    exit_reply = _latest_reply(factory)
    assert "下一轮退出" in exit_reply
    assert "员工1" in exit_reply
    assert repository.undercover_session_summary().state == "speaking"

    if disable_mid_game:
        from dzmm_bot.core.schema import PRIMARY_GROUP_CHAT_ID
        from dzmm_bot.core.group_games import GROUP_GAME_TYPES
        repository.update_group_chat(PRIMARY_GROUP_CHAT_ID, games_enabled=False,
            enabled_game_types=[key for key in GROUP_GAME_TYPES if key != 'undercover'], now=now)

    receive(service, "undercover-vote", platform_ids[0], "/开始投票", now)
    assert "投票开始" in _latest_reply(factory)
    receive(
        service,
        "undercover-ballot-1",
        platform_ids[0],
        f"/投票 {undercover_seat}",
        now,
    )
    assert (
        f"{seat_by_platform_id[platform_ids[0]]}号 员工1 已投票（1/4）"
        in _latest_reply(factory)
    )
    receive(
        service,
        "undercover-skip-3",
        platform_ids[1],
        f"/跳过 {seat_by_platform_id[platform_ids[2]]}",
        now,
    )
    skip_reply = _latest_reply(factory)
    assert (
        f"{seat_by_platform_id[platform_ids[2]]}号 员工3 本轮弃票（2/4"
        in skip_reply
    )
    assert "已投票 1 人、弃票 1 人" in skip_reply
    receive(
        service,
        "undercover-abstained-ballot",
        platform_ids[2],
        f"/投票 {undercover_seat}",
        now,
    )
    assert "本轮已经弃票" in _latest_reply(factory)
    for index, platform_id in ((2, platform_ids[1]), (4, platform_ids[3])):
        receive(
            service,
            f"undercover-ballot-{index}",
            platform_id,
            f"/投票 {undercover_seat}",
            now,
        )
    final_reply = _latest_reply(factory)
    assert "平民阵营获胜" in final_reply
    assert "平民词：咖啡" in final_reply
    assert "卧底词：奶茶" in final_reply
    assert "全部身份：" in final_reply
    for number in range(1, 5):
        assert f"员工{number}" in final_reply
    assert "手动弃票：" in final_reply
    assert "员工3" in final_reply
    assert "下一轮退出：员工1" in final_reply
    assert repository.undercover_session_summary().state == "awaiting_continue"


def test_help_lists_undercover_commands():
    service, _, factory = _service()
    now = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)

    _receive(service, "help-undercover", "employee", "/帮助 谁是卧底", now)

    reply = _latest_reply(factory)
    assert "/谁是卧底 人数：" in reply
    assert "/开始投票：" in reply
    assert "/退出：" in reply
    assert "/退出谁是卧底：" not in reply


def test_blame_group_commands_create_join_transfer_and_end():
    from dzmm_bot.core.schema import RankRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    repository.create_user("blame-1", "甲", now, 100)
    repository.create_user("blame-2", "乙", now, 100)
    repository.create_blame_incident_card(
        "咖啡事故", "咖啡泼到了报表", ["咖啡", "报表"]
    )
    with factory.begin() as session:
        rank = session.scalar(select(RankRecord).where(RankRecord.sort_order == 1))
        rank.multiplayer_game_limit = 3

    _receive(service, "blame-start", "blame-1", "/甩锅游戏 2", now)
    assert "报名" in _latest_reply(factory)
    _receive(service, "blame-join", "blame-2", "/加入", now)
    start_reply = _latest_reply(factory)
    assert "咖啡事故" in start_reply
    assert "咖啡、报表" in start_reply

    summary = repository.blame_game_summary(now)
    holder = next(
        player for player in summary.players if player.seat_number == summary.current_holder_number
    )
    target = next(player for player in summary.players if player.platform_id != holder.platform_id)
    _receive(
        service,
        "blame-transfer",
        holder.platform_id,
        f"/甩锅 {target.seat_number} 咖啡弄脏了报表",
        now,
    )
    assert f"{target.display_name}" in _latest_reply(factory)
    assert "温热" in _latest_reply(factory)

    _receive(service, "blame-end", target.platform_id, "/结束游戏", now)
    assert "已结束" in _latest_reply(factory)


def _start_three_player_blame_group(service, repository, factory, now):
    from dzmm_bot.core.schema import RankRecord

    for platform_id, display_name in (("blame-a", "甲"), ("blame-b", "乙"), ("blame-c", "丙")):
        repository.create_user(platform_id, display_name, now, 100)
    repository.create_blame_incident_card(
        "咖啡事故", "咖啡泼到了报表", ["咖啡", "报表"]
    )
    with factory.begin() as session:
        rank = session.scalar(select(RankRecord).where(RankRecord.sort_order == 1))
        rank.multiplayer_game_limit = 3
    _receive(service, "blame-start-complete", "blame-a", "/甩锅游戏 3", now)
    _receive(service, "blame-join-b-complete", "blame-b", "/加入", now)
    _receive(service, "blame-join-c-complete", "blame-c", "/加入", now)


def test_generic_exit_hits_active_blame_game():
    service, repository, factory = _service()
    now = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    _start_three_player_blame_group(service, repository, factory, now)

    _receive(service, "blame-generic-exit", "blame-a", "/退出", now)

    assert "甲 主动退出并背锅" in _latest_reply(factory)


@pytest.mark.parametrize("growth_enabled", [False, True])
def test_blame_settlement_only_announces_applied_intimacy(growth_enabled):
    from dzmm_bot.core.schema import OutboundRecord, RelationshipIntimacyEventRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    repository.set_relationship_settings({"growth_enabled": growth_enabled, "game_intimacy_gain": 4})
    _start_three_player_blame_group(service, repository, factory, now)
    _receive(service, "blame-intimacy-exit", "blame-a", "/退出", now)

    with factory() as session:
        gains = session.scalars(select(RelationshipIntimacyEventRecord.gain).where(
            RelationshipIntimacyEventRecord.source == "game",
        )).all()
        notices = session.scalars(select(OutboundRecord.text).where(
            OutboundRecord.text.contains("亲密度"),
        )).all()
    assert gains == ([4, 4, 4] if growth_enabled else [])
    assert notices == (["🎮 参与甩锅游戏，全员亲密度 +4。"] if growth_enabled else [])


def test_blame_active_leave_complete_settlement_notice_includes_net_results():
    service, repository, factory = _service()
    now = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    _start_three_player_blame_group(service, repository, factory, now)

    _receive(service, "blame-leave-complete", "blame-a", "/退出甩锅", now)

    assert _latest_reply(factory) == (
        "【甩锅游戏】甲 主动退出并背锅，扣除 2 摸鱼币；"
        "乙、丙 获胜，每人获得 1 摸鱼币。"
    )


def test_blame_due_transfer_complete_settlement_notice_keeps_timeout_reason():
    from dzmm_bot.core.schema import BlameGamePlayerRecord, BlameGameRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    _start_three_player_blame_group(service, repository, factory, now)
    with factory.begin() as session:
        game = session.scalar(select(BlameGameRecord))
        players = list(
            session.scalars(
                select(BlameGamePlayerRecord)
                .where(BlameGamePlayerRecord.game_id == game.id)
                .order_by(BlameGamePlayerRecord.seat_number)
            )
        )
        game.current_holder_user_id = players[0].user_id
        game.explosion_deadline = now.astimezone(BEIJING) + timedelta(seconds=30)
        game.turn_deadline = now.astimezone(BEIJING)

    _receive(
        service,
        "blame-transfer-due-complete",
        "blame-a",
        "/甩锅 2 咖啡碰到报表",
        now + timedelta(seconds=1),
    )

    assert _latest_reply(factory) == (
        "【甩锅游戏】操作超时，甲 背锅，扣除 2 摸鱼币；"
        "乙、丙 获胜，每人获得 1 摸鱼币。"
    )


def test_department_join_application_keeps_employee_in_default_department_until_approved():
    service, _, factory = _service()
    now = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)

    _receive(service, "join", "platform-xiaoming", "/入职 小明", now)
    _receive(service, "department", "platform-xiaoming", "/加入部门 核心技术部", now)
    assert "已提交加入核心技术部申请" in _latest_reply(factory)

    _receive(service, "me", "platform-xiaoming", "/我", now)
    reply = _latest_reply(factory)
    assert "职位：实习生（LV1）" in reply
    assert "部门：未分配部门" in reply


def test_department_commands_apply_only_after_target_department_approval():
    from dzmm_bot.core.schema import DepartmentRecord, RankRecord, UserRecord

    service, _, factory = _service()
    now = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    _receive(service, "join-1", "u1", "/入职 小明", now)
    _receive(service, "join-2", "u2", "/入职 小红", now)
    with factory.begin() as session:
        target = session.scalar(
            select(DepartmentRecord).where(DepartmentRecord.name == "核心技术部")
        )
        rank_two = session.scalar(select(RankRecord).where(RankRecord.sort_order == 2))
        approver = session.scalar(select(UserRecord).where(UserRecord.platform_id == "u2"))
        assert target is not None
        assert rank_two is not None
        assert approver is not None
        approver.department_id = target.id
        approver.rank_id = rank_two.id

    _receive(service, "apply", "u1", "/加入部门 核心技术部", now)
    assert _latest_reply(factory) == "小明已提交加入核心技术部申请，等待该部门更高职位成员审批。"
    _receive(service, "list", "u2", "/部门申请列表", now)
    assert "1. 小明：未分配部门 → 核心技术部" in _latest_reply(factory)
    _receive(service, "approve", "u2", "/同意部门 1", now)
    assert _latest_reply(factory) == "小明已加入核心技术部。"
    _receive(service, "departments", "u1", "/部门", now)
    assert "核心技术部" in _latest_reply(factory)


def test_department_headcount_commands_show_totals_rank_counts_and_members():
    from dzmm_bot.core.schema import DepartmentRecord, RankRecord, UserRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
    for platform_id, name in (
        ("mine", "查询人"),
        ("default", "未分配同事"),
        ("tech-1", "技术甲"),
        ("tech-2", "技术乙"),
    ):
        repository.create_user(platform_id, name, now, 0)
    with factory.begin() as session:
        tech = session.scalar(
            select(DepartmentRecord).where(DepartmentRecord.name == "核心技术部")
        )
        rank_two = session.scalar(
            select(RankRecord).where(RankRecord.sort_order == 2)
        )
        assert tech is not None
        assert rank_two is not None
        for platform_id in ("mine", "tech-1", "tech-2"):
            session.scalar(
                select(UserRecord).where(UserRecord.platform_id == platform_id)
            ).department_id = tech.id
        session.scalar(
            select(UserRecord).where(UserRecord.platform_id == "tech-2")
        ).rank_id = rank_two.id

    tech_headcount = repository.get_user_department_headcount("mine")
    assert tech_headcount is not None
    assert [
        (rank.rank_name, [member.display_name for member in rank.members])
        for rank in tech_headcount.ranks
    ] == [
        ("实习生", ["查询人", "技术甲"]),
        ("正式员工", ["技术乙"]),
    ]
    all_headcounts = repository.list_department_headcounts()
    listed_tech = next(
        item for item in all_headcounts if item.department_name == "核心技术部"
    )
    assert [
        (rank.rank_name, [member.display_name for member in rank.members])
        for rank in listed_tech.ranks
    ] == [
        ("实习生", ["查询人", "技术甲"]),
        ("正式员工", ["技术乙"]),
    ]

    all_result = _receive(service, "all-counts", "mine", "/部门人数", now)
    all_reply = "\n".join(_replies_for(factory, all_result.message_id))
    assert all_reply == (
        "【部门人数统计】\n"
        "核心技术部：共 3 人\n实习生：2 人\n正式员工：1 人\n"
        "职位人员：\n1. 正式员工：技术乙\n2. 实习生：查询人、技术甲"
    )

    mine_result = _receive(
        service, "mine-counts", "mine", "/我的部门人数", now
    )
    assert "\n".join(_replies_for(factory, mine_result.message_id)) == (
        "【我的部门人数统计】\n"
        "核心技术部：共 3 人\n实习生：2 人\n正式员工：1 人\n"
        "职位人员：\n1. 正式员工：技术乙\n2. 实习生：查询人、技术甲"
    )


def test_department_headcount_shows_all_tied_highest_rank_members():
    from dzmm_bot.core.schema import DepartmentRecord, RankRecord, UserRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
    repository.create_user("viewer", "查询人", now, 0)
    repository.create_user("highest-1", "最高甲", now, 0)
    repository.create_user("highest-2", "最高乙", now, 0)
    with factory.begin() as session:
        tech = session.scalar(
            select(DepartmentRecord).where(DepartmentRecord.name == "核心技术部")
        )
        rank_two = session.scalar(
            select(RankRecord).where(RankRecord.sort_order == 2)
        )
        assert tech is not None
        assert rank_two is not None
        for platform_id in ("viewer", "highest-1", "highest-2"):
            session.scalar(
                select(UserRecord).where(UserRecord.platform_id == platform_id)
            ).department_id = tech.id
        for platform_id in ("highest-1", "highest-2"):
            session.scalar(
                select(UserRecord).where(UserRecord.platform_id == platform_id)
            ).rank_id = rank_two.id

    result = _receive(service, "duplicate-heads", "viewer", "/部门人数", now)
    reply = _replies_for(factory, result.message_id)[0]

    assert "1. 正式员工：最高甲、最高乙" in reply
    assert "2. 实习生：查询人" in reply
    assert "查询人 #" not in reply


def test_department_headcount_shows_all_members_of_top_three_ranks():
    from dzmm_bot.core.schema import DepartmentRecord, RankRecord, UserRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
    employees = (
        ("viewer", "查询人", 1),
        ("rank-two", "正式甲", 2),
        ("rank-three", "组长甲", 3),
        ("rank-four-a", "副主管甲", 4),
        ("rank-four-b", "副主管乙", 4),
    )
    for platform_id, name, _ in employees:
        repository.create_user(platform_id, name, now, 0)
    with factory.begin() as session:
        tech = session.scalar(
            select(DepartmentRecord).where(DepartmentRecord.name == "核心技术部")
        )
        ranks = {
            rank.sort_order: rank
            for rank in session.scalars(
                select(RankRecord).where(RankRecord.sort_order.in_((1, 2, 3, 4)))
            )
        }
        assert tech is not None
        assert set(ranks) == {1, 2, 3, 4}
        for platform_id, _, sort_order in employees:
            employee = session.scalar(
                select(UserRecord).where(UserRecord.platform_id == platform_id)
            )
            employee.department_id = tech.id
            employee.rank_id = ranks[sort_order].id

    headcount = repository.get_user_department_headcount("viewer")
    assert headcount is not None
    assert [
        (rank.rank_name, [member.display_name for member in rank.members])
        for rank in headcount.ranks
    ] == [
        ("实习生", ["查询人"]),
        ("正式员工", ["正式甲"]),
        ("小组长", ["组长甲"]),
        ("副主管", ["副主管甲", "副主管乙"]),
    ]

    result = _receive(service, "top-three-ranks", "viewer", "/部门人数", now)
    reply = _replies_for(factory, result.message_id)[0]

    assert "职位人员：\n" in reply
    assert "1. 副主管：副主管甲、副主管乙" in reply
    assert "2. 小组长：组长甲" in reply
    assert "3. 正式员工：正式甲" in reply
    assert "4. 实习生" not in reply
    assert "查询人" not in reply


@pytest.mark.parametrize("command", ("/部门人数", "/我的部门人数"))
def test_department_headcount_commands_require_employment(command):
    service, _, factory = _service()
    now = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)

    result = _receive(service, f"outsider-{command}", "outsider", command, now)

    assert _replies_for(factory, result.message_id) == [
        "请先用 /入职 名字 加入摸鱼公司。"
    ]


def test_department_headcount_command_honors_template_disable_and_help():
    service, repository, factory = _service()
    now = datetime(2026, 8, 12, 12, 0, tzinfo=UTC)
    repository.create_user("employee", "员工", now, 0)
    repository.set_reply_template("/部门人数", "shown", "统计如下：\n{部门统计}")

    customized = _receive(service, "custom-counts", "employee", "/部门人数", now)
    assert _replies_for(factory, customized.message_id) == ["统计如下：\n"]

    help_result = _receive(service, "department-help", "employee", "/帮助 部门", now)
    help_reply = _replies_for(factory, help_result.message_id)[0]
    assert "/部门人数：查看全部非空部门人数与职位分布" in help_reply
    assert "/我的部门人数：查看自己部门人数与职位分布" in help_reply

    repository.set_command_enabled("/部门人数", False)
    disabled = _receive(service, "disabled-counts", "employee", "/部门人数", now)
    assert _replies_for(factory, disabled.message_id) == []


def test_department_change_cooldown_blocks_for_24h():
    from dzmm_bot.core.schema import RankRecord, UserRecord

    service, _, factory = _service()
    now = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    _receive(service, "join-1", "board", "/入职 董事", now)
    with factory.begin() as session:
        board_rank = session.scalar(
            select(RankRecord).where(RankRecord.is_board.is_(True))
        )
        session.scalar(
            select(UserRecord).where(UserRecord.platform_id == "board")
        ).rank_id = board_rank.id

    _receive(service, "join-2", "board", "/加入部门 核心技术部", now)
    assert _latest_reply(factory) == "董事已直接加入核心技术部。"

    # 24 小时内再次更换被拒，并提示剩余时间
    _receive(service, "sw-1", "board", "/切换部门 学院", now + timedelta(hours=2))
    assert "24 小时后才能再次更换" in _latest_reply(factory)
    assert "还剩约" in _latest_reply(factory)

    # 满 24 小时后可再次更换
    _receive(service, "sw-2", "board", "/切换部门 学院", now + timedelta(hours=25))
    assert _latest_reply(factory) == "董事已直接切换至学院。"


def test_board_members_can_directly_change_departments_and_review_all_requests():
    from dzmm_bot.core.schema import RankRecord, UserRecord

    service, _, factory = _service()
    now = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    _receive(service, "join-1", "u1", "/入职 小明", now)
    _receive(service, "join-2", "board", "/入职 董事", now)
    with factory.begin() as session:
        board_rank = session.scalar(select(RankRecord).where(RankRecord.is_board.is_(True)))
        board = session.scalar(select(UserRecord).where(UserRecord.platform_id == "board"))
        assert board_rank is not None
        assert board is not None
        board.rank_id = board_rank.id

    _receive(service, "board-change", "board", "/加入部门 核心技术部", now)
    assert _latest_reply(factory) == "董事已直接加入核心技术部。"
    _receive(
        service, "board-switch", "board", "/切换部门 学院", now + timedelta(hours=25)
    )
    assert _latest_reply(factory) == "董事已直接切换至学院。"
    _receive(service, "apply", "u1", "/加入部门 核心技术部", now)
    _receive(service, "list", "board", "/部门申请列表", now)
    assert "1. 小明：未分配部门 → 核心技术部" in _latest_reply(factory)


def test_promotion_request_list_and_numbered_approval():
    from dzmm_bot.core.schema import RankRecord, UserRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    _receive(service, "join-1", "u1", "/入职 小明", now)
    _receive(service, "join-2", "u2", "/入职 小红", now)
    applicant = repository.find_user("u1")
    assert applicant is not None
    repository.record_balance_change(applicant.id, 80, "test", now)
    with factory.begin() as session:
        approver = session.scalar(select(UserRecord).where(UserRecord.platform_id == "u2"))
        rank_two = session.scalar(select(RankRecord).where(RankRecord.sort_order == 2))
        assert approver is not None
        assert rank_two is not None
        approver.rank_id = rank_two.id

    _receive(service, "apply", "u1", "/晋升", now)
    assert _latest_reply(factory) == "小明已提交晋升申请：实习生 → 正式员工，需要 80 摸鱼币。"

    _receive(service, "list", "u2", "/晋升申请列表", now)
    assert "1. 小明：实习生 → 正式员工（80 摸鱼币" in _latest_reply(factory)

    _receive(service, "approve", "u2", "/同意 1", now)
    assert _latest_reply(factory) == "小明已晋升为正式员工，扣除 80 摸鱼币。"


def test_positions_and_reject_promotion():
    from dzmm_bot.core.schema import RankRecord, UserRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    _receive(service, "join-1", "u1", "/入职 小明", now)
    _receive(service, "join-2", "u2", "/入职 小红", now)
    applicant = repository.find_user("u1")
    assert applicant is not None
    repository.record_balance_change(applicant.id, 80, "test", now)
    with factory.begin() as session:
        approver = session.scalar(select(UserRecord).where(UserRecord.platform_id == "u2"))
        rank_two = session.scalar(select(RankRecord).where(RankRecord.sort_order == 2))
        assert approver is not None
        assert rank_two is not None
        approver.rank_id = rank_two.id

    _receive(service, "positions", "u1", "/职位", now)
    assert "正式员工（LV2）：晋升价格 80 摸鱼币" in _latest_reply(factory)
    _receive(service, "apply", "u1", "/晋升", now)
    _receive(service, "reject", "u2", "/拒绝 1", now)
    assert _latest_reply(factory) == "已拒绝小明的晋升申请。"
    assert repository.find_user("u1").balance == 80


def test_promotion_reply_uses_the_next_enabled_rank():
    from dzmm_bot.core.schema import RankRecord

    service, _, factory = _service()
    now = datetime(2026, 8, 7, 10, 0, tzinfo=BEIJING)
    _receive(service, "join", "u1", "/入职 小明", now)
    with factory.begin() as session:
        rank_two = session.scalar(select(RankRecord).where(RankRecord.sort_order == 2))
        assert rank_two is not None
        rank_two.enabled = False

    requested = _receive(service, "promotion", "u1", "/晋升", now)

    assert "实习生 → 小组长" in _replies_for(factory, requested.message_id)[0]


def test_random_event_commands_join_count_rounds_and_settle_on_exit():
    service, repository, factory = _service()
    now = datetime(2026, 8, 6, 10, 0, tzinfo=BEIJING)
    repository.create_random_event_scene(
        "茶水间",
        "咖啡机突然发出一声巨响。",
        ["咖啡机突然发出一声巨响。"],
        4,
        2,
        [("员工", 2)],
    )
    repository.set_random_event_settings(
        ["10:00"], "可选身份：{可选身份}；截止：{报名截止分钟}", 15, 5
    )
    _receive(service, "join-1", "u1", "/入职 小明", now)
    _receive(service, "join-2", "u2", "/入职 小红", now)
    repository.schedule_random_events(now)
    repository.run_random_event_jobs(now)
    assert "可选身份：员工 × 2；截止：15" in _latest_reply(factory)
    _mark_random_event_signup_notice_sent(repository)

    _receive(service, "event-join-1", "u1", "/加入 员工", now)
    assert _latest_reply(factory) == "小明 已加入随机事件，担任 员工。\n剩余可选身份：员工 × 1"
    _receive(service, "event-join-2", "u2", "/加入 员工", now)
    _receive(service, "round-1", "u1", "第一句", now)
    _receive(service, "round-2", "u1", "第二句", now)
    _receive(service, "event-leave", "u1", "/退出", now)

    assert "领取 50 摸鱼币" in _latest_reply(factory)


def test_random_event_join_explains_that_signup_notice_is_still_sending():
    service, repository, factory = _service()
    now = datetime(2026, 8, 6, 10, 0, tzinfo=BEIJING)
    repository.create_random_event_scene(
        "通知发送测试场", "报名", ["正式开始。"], 1, 1, [("员工", 1)]
    )
    repository.set_random_event_settings(["10:00"], "{可选身份}", 15, 5)
    _receive(service, "notice-player-join", "notice-player", "/入职 通知玩家", now)
    repository.schedule_random_events(now)
    repository.run_random_event_jobs(now)

    joined = _receive(
        service,
        "event-join-before-notice",
        "notice-player",
        "/加入 员工",
        now,
    )

    assert _replies_for(factory, joined.message_id) == [
        "随机事件报名通知正在发送，请稍候。"
    ]


@pytest.mark.parametrize("seat_count", [2, 1])
def test_random_event_replies_when_blocking_checkin_but_keeps_required_event_actions(seat_count):
    from dzmm_bot.core.schema import UserRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 6, 10, 0, tzinfo=BEIJING)
    repository.create_random_event_scene(
        "茶水间", "咖啡机突然发出一声巨响。", ["正式开始。"], 4, 1, [("员工", seat_count)]
    )
    repository.set_random_event_settings(["10:00"], "可选身份：{可选身份}", 15, 5)
    _receive(service, "join-1", "u1", "/入职 小明", now)
    _receive(service, "join-2", "u2", "/入职 小红", now)
    repository.schedule_random_events(now)
    repository.run_random_event_jobs(now)
    _mark_random_event_signup_notice_sent(repository)

    if seat_count == 1:
        _receive(service, "start-event", "u2", "/加入 员工", now)

    checkin = _receive(service, f"checkin-{seat_count}", "u1", "/打卡", now)
    assert _replies_for(factory, checkin.message_id) == [
        "当前有随机事件发生，监事不会处理。"
    ]
    with factory() as session:
        employee = session.scalar(
            select(UserRecord).where(UserRecord.platform_id == "u1")
        )
        assert employee.balance == 0

    if seat_count == 2:
        joined = _receive(service, "event-join", "u1", "/加入 员工", now)
        assert "已加入随机事件" in _replies_for(factory, joined.message_id)[0]


@pytest.mark.parametrize("seat_count", [2, 1])
def test_random_event_executes_checkin_when_admin_explicitly_allows_it(seat_count):
    from dzmm_bot.core.schema import UserRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 6, 10, 0, tzinfo=BEIJING)
    repository.create_random_event_scene(
        "茶水间", "咖啡机突然发出一声巨响。", ["正式开始。"], 4, 1, [("员工", seat_count)]
    )
    repository.set_random_event_settings(
        ["10:00"],
        "可选身份：{可选身份}",
        15,
        5,
        signup_allowed_commands=["/打卡"],
        in_progress_allowed_commands=["/打卡"],
        blocked_message="当前有随机事件发生，监事不会处理。",
    )
    _receive(service, "join-1", "u1", "/入职 小明", now)
    _receive(service, "join-2", "u2", "/入职 小红", now)
    repository.schedule_random_events(now)
    repository.run_random_event_jobs(now)
    _mark_random_event_signup_notice_sent(repository)
    if seat_count == 1:
        assert repository.join_random_event("u2", "员工", now) == "started"

    checkin = _receive(service, f"checkin-allowed-{seat_count}", "u1", "/打卡", now)
    assert _replies_for(factory, checkin.message_id) == [
        "打卡成功，领取 5 摸鱼币。当前余额：5 摸鱼币。"
    ]
    with factory() as session:
        employee = session.scalar(
            select(UserRecord).where(UserRecord.platform_id == "u1")
        )
        assert employee.balance == 5


def test_random_event_uses_the_configured_block_message():
    service, repository, factory = _service()
    now = datetime(2026, 8, 6, 10, 0, tzinfo=BEIJING)
    repository.create_random_event_scene(
        "茶水间", "咖啡机突然发出一声巨响。", ["正式开始。"], 4, 1, [("员工", 2)]
    )
    repository.set_random_event_settings(
        ["10:00"],
        "可选身份：{可选身份}",
        15,
        5,
        blocked_message="活动进行中，监事暂不处理。",
    )
    _receive(service, "join", "u1", "/入职 小明", now)
    repository.schedule_random_events(now)
    repository.run_random_event_jobs(now)

    blocked = _receive(service, "blocked", "u1", "/打卡", now)

    assert _replies_for(factory, blocked.message_id) == ["活动进行中，监事暂不处理。"]


def test_hide_and_seek_short_commands_list_places_and_patrol(monkeypatch):
    service, _, factory = _service()
    now = datetime(2026, 8, 6, 10, 0, tzinfo=BEIJING)
    _receive(service, "join", "u1", "/入职 小明", now)
    monkeypatch.setattr("dzmm_bot.core.repository.randbelow", lambda _: 0)

    _receive(service, "start", "u1", "/开始摸鱼躲藏", now)
    started_reply = _latest_reply(factory)
    chosen = _receive(service, "choose", "u1", "/躲 7", now)
    finished_replies = _replies_for(factory, chosen.message_id)

    assert "1（" in started_reply and "7（" in started_reply
    assert "开局不扣除" in started_reply
    assert len(finished_replies) == 2
    assert "【系统巡查·第一轮】巡查" in finished_replies[0]
    assert "奇怪，人躲哪里去了......." in finished_replies[0]
    assert "【系统巡查·第二轮】巡查" in finished_replies[1]
    assert "躲藏成功" in finished_replies[1]


def test_hide_and_seek_found_template_receives_frozen_penalty_amount(monkeypatch):
    service, repository, factory = _service()
    now = datetime(2026, 8, 6, 10, 0, tzinfo=BEIJING)
    _receive(service, "join", "u1", "/入职 小明", now)
    repository.set_reply_template(
        "/摸鱼躲猫猫",
        "found_first_round",
        "{昵称}，扣除 {惩罚金额} {货币}，当前余额 {余额} {货币}。",
    )
    monkeypatch.setattr("dzmm_bot.core.repository.randbelow", lambda _: 0)

    _receive(service, "start", "u1", "/开始摸鱼躲藏", now)
    _receive(service, "choose", "u1", "/躲 1", now)

    assert _latest_reply(factory) == "小明，扣除 1 摸鱼币，当前余额 -1 摸鱼币。"


def test_hide_and_seek_first_round_found_sends_only_one_reply(monkeypatch):
    service, _, factory = _service()
    now = datetime(2026, 8, 6, 10, 0, tzinfo=BEIJING)
    _receive(service, "join", "u1", "/入职 小明", now)
    monkeypatch.setattr("dzmm_bot.core.repository.randbelow", lambda _: 0)

    _receive(service, "start", "u1", "/开始摸鱼躲藏", now)
    chosen = _receive(service, "choose", "u1", "/躲 1", now)
    replies = _replies_for(factory, chosen.message_id)

    assert len(replies) == 1
    assert "【系统巡查·第一轮】巡查" in replies[0]
    assert "【系统巡查·第二轮】" not in replies[0]


def test_memory_assessment_single_uses_continue_and_cash_out_commands(monkeypatch):
    from dzmm_bot.core.schema import MemoryAssessmentRoundRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 6, 10, 0, tzinfo=BEIJING)
    _receive(service, "join", "u1", "/入职 小明", now)
    monkeypatch.setattr("dzmm_bot.core.repository.choice", lambda _: "A")

    _receive(service, "start", "u1", "/记忆考核", now)
    with factory() as session:
        round_record = session.scalar(select(MemoryAssessmentRoundRecord))
    _receive(service, "too-early", "u1", "/答案 AAAAA", now)
    repository.mark_memory_assessment_round_recalled(round_record.id, now)
    _receive(service, "answer", "u1", "/答案 AAAAA", now)
    _receive(service, "cash-out", "u1", "/收手", now)

    assert _latest_reply(factory) == "小明 收手成功，获得 1 摸鱼币。当前余额：1 摸鱼币。"


def test_memory_assessment_single_reports_late_answer_as_timeout(monkeypatch):
    from dzmm_bot.core.schema import MemoryAssessmentRoundRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 6, 10, 0, tzinfo=BEIJING)
    _receive(service, "timeout-join", "timeout-player", "/入职 超时玩家", now)
    monkeypatch.setattr("dzmm_bot.core.repository.choice", lambda _: "A")
    _receive(service, "timeout-start", "timeout-player", "/记忆考核", now)
    with factory() as session:
        round_record = session.scalar(select(MemoryAssessmentRoundRecord))
    repository.mark_memory_assessment_round_recalled(round_record.id, now)

    answered = _receive(
        service,
        "timeout-answer",
        "timeout-player",
        "/答案 AAAAA",
        now + timedelta(seconds=15),
    )

    assert _replies_for(factory, answered.message_id) == [
        "作答超时，本次记忆考核失败。"
    ]


def test_memory_assessment_only_accepts_answers_prefixed_with_answer_command(monkeypatch):
    from dzmm_bot.core.schema import MemoryAssessmentRoundRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 6, 10, 0, tzinfo=BEIJING)
    _receive(service, "join", "u1", "/入职 小明", now)
    monkeypatch.setattr("dzmm_bot.core.repository.choice", lambda _: "A")

    _receive(service, "start", "u1", "/记忆考核", now)
    with factory() as session:
        round_record = session.scalar(select(MemoryAssessmentRoundRecord))
    repository.mark_memory_assessment_round_recalled(round_record.id, now)

    casual = _receive(service, "casual", "u1", "今天正常聊天", now)
    with factory() as session:
        assert session.get(MemoryAssessmentRoundRecord, round_record.id).state == "awaiting_answer"
    assert _replies_for(factory, casual.message_id) == []

    answer = _receive(service, "answer", "u1", "/答案 AAAAA", now)

    assert _replies_for(factory, answer.message_id) == [
        "第 1 级通过。现在收手可获得 1 摸鱼币，或发送 /继续 挑战下一层。"
    ]


def test_memory_assessment_prompt_is_queued_for_automatic_recall(monkeypatch):
    from dzmm_bot.core.schema import MemoryAssessmentRoundRecord, OutboundRecord

    service, _, factory = _service()
    now = datetime(2026, 8, 6, 10, 0, tzinfo=BEIJING)
    _receive(service, "join", "u1", "/入职 小明", now)
    monkeypatch.setattr("dzmm_bot.core.repository.choice", lambda _: "A")

    _receive(service, "start", "u1", "/记忆考核", now)

    with factory() as session:
        outbound = session.scalar(
            select(OutboundRecord).where(OutboundRecord.recall_after_seconds.is_not(None))
        )
        round_record = session.scalar(select(MemoryAssessmentRoundRecord))
    assert outbound.recall_after_seconds == 3
    assert round_record.outbound_message_id == outbound.id


def test_memory_assessment_duel_is_joined_with_plain_join_command(monkeypatch):
    from dzmm_bot.core.schema import MemoryAssessmentRoundRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 6, 10, 0, tzinfo=BEIJING)
    _receive(service, "join-1", "u1", "/入职 小明", now)
    _receive(service, "join-2", "u2", "/入职 小红", now)
    monkeypatch.setattr("dzmm_bot.core.repository.choice", lambda _: "A")

    _receive(service, "duel", "u1", "/记忆考核 对战", now)
    _receive(service, "duel-join", "u2", "/加入", now)
    with factory() as session:
        round_record = session.scalar(select(MemoryAssessmentRoundRecord))
    repository.mark_memory_assessment_round_recalled(round_record.id, now)
    _receive(service, "answer", "u1", "/答案 " + "A" * 13, now)

    assert "小明 最先答对，赢得奖池 10 摸鱼币。" in _latest_reply(factory)


def test_memory_assessment_duel_replies_when_multiplayer_game_is_active():
    """Fails if a multiplayer conflict crashes inbound command handling."""
    service, repository, factory = _service()
    now = datetime(2026, 8, 6, 10, 0, tzinfo=BEIJING)
    _receive(service, "join", "u1", "/入职 小明", now)
    repository.upsert_direct_chats([("u1", "direct-u1")], now)
    assert repository.start_undercover_signup("u1", 4, now).status == "signup_started"

    _receive(service, "duel", "u1", "/记忆考核 对战", now)

    assert _latest_reply(factory) == "当前已有多人玩法进行中，暂不能发起记忆考核对战。"


def test_memory_guild_match_command_flow_uses_private_lineups_and_recalled_question(
    monkeypatch,
):
    from dzmm_bot.core.schema import MemoryGuildRoundRecord

    service, repository, factory = _service()
    now = datetime(2026, 8, 30, 10, 0, tzinfo=BEIJING)
    group = repository.bootstrap_primary_group(
        "https://www.aikda.com/chat?c=memory-guild-command", now
    )
    for platform_id, name in (
        ("guild-host", "主持人"),
        ("guild-red", "G"),
        ("guild-blue", "玩家A"),
    ):
        repository.create_user(platform_id, name, now, 0)
        repository.upsert_direct_chats(
            [(platform_id, f"direct-{platform_id}")], now
        )
    monkeypatch.setattr("dzmm_bot.core.repository.choice", lambda _: "A")

    commands = (
        ("guild-create", "/记忆考核 公会赛 1"),
        ("guild-team1", "/队伍1 女仆公馆队"),
        ("guild-team1-members", "/队伍1人员 G"),
        ("guild-team2", "/队伍2 摸鱼事务所队"),
        ("guild-team2-members", "/队伍2人员 玩家A"),
        ("guild-series", "/第1场 1/1"),
    )
    for message_id, content in commands:
        _group_receive(
            service,
            message_id,
            "guild-host",
            content,
            now,
            group.chatroom_id,
        )

    first = _direct_receive(
        service,
        "guild-lineup-red",
        "guild-red",
        "/上场 G",
        now,
        "direct-guild-red",
    )
    assert "已锁定" in "".join(_replies_for(factory, first.message_id))
    second = _direct_receive(
        service,
        "guild-lineup-blue",
        "guild-blue",
        "/上场 玩家A",
        now,
        "direct-guild-blue",
    )
    second_outbounds = _outbounds_for(factory, second.message_id)
    assert any(outbound.delivery_kind == "direct" for outbound in second_outbounds)
    assert any(
        outbound.delivery_kind == "group"
        and "G" in outbound.text
        and "玩家A" in outbound.text
        for outbound in second_outbounds
    )

    started = _group_receive(
        service,
        "guild-round",
        "guild-host",
        "/开始对战",
        now,
        group.chatroom_id,
    )
    outbounds = _outbounds_for(factory, started.message_id)
    assert len(outbounds) == 1
    assert outbounds[0].recall_after_seconds == 3
    with factory() as session:
        round_record = session.scalar(select(MemoryGuildRoundRecord))
        assert round_record.outbound_message_id == outbounds[0].id


def test_disabled_command_does_not_reply_or_change_data():
    from dzmm_bot.core.schema import UserRecord

    service, repository, factory = _service()
    repository.set_command_enabled("/入职", False)

    _receive(
        service,
        "message-1",
        "platform-xiaoming",
        "/入职 小明",
        datetime(2026, 8, 5, 2, 0, tzinfo=UTC),
    )

    with factory() as session:
        assert session.scalar(select(UserRecord)) is None
    assert _latest_reply(factory) is None


def test_custom_checkin_template_receives_current_balance_and_reward():
    """Fails if a successful check-in ignores the administrator's template."""
    service, repository, factory = _service()
    received_at = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    repository.set_reply_template(
        "/打卡", "checked_in", "{昵称} 今日 +{打卡奖励}，余额 {余额}"
    )

    _receive(service, "join", "platform-xiaoming", "/入职 小明", received_at)
    _receive(service, "checkin", "platform-xiaoming", "/打卡", received_at)

    assert _latest_reply(factory) == "小明 今日 +5，余额 5"


def test_template_date_uses_the_beijing_calendar_date():
    service, repository, factory = _service()
    repository.set_reply_template("/余额", "shown", "{日期} {昵称}")

    _receive(
        service,
        "join",
        "platform-xiaoming",
        "/入职 小明",
        datetime(2026, 8, 5, 15, 59, tzinfo=UTC),
    )
    _receive(
        service,
        "balance",
        "platform-xiaoming",
        "/余额",
        datetime(2026, 8, 5, 16, 1, tzinfo=UTC),
    )

    assert _latest_reply(factory) == "2026-08-06 小明"


def test_invalid_persisted_template_falls_back_after_checkin_awards_balance():
    from dzmm_bot.core.schema import CommandReplyTemplateRecord, UserRecord

    service, _, factory = _service()
    received_at = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    _receive(service, "join", "platform-xiaoming", "/入职 小明", received_at)

    with factory() as session:
        template = session.scalar(
            select(CommandReplyTemplateRecord).where(
                CommandReplyTemplateRecord.command == "/打卡",
                CommandReplyTemplateRecord.scenario == "checked_in",
            )
        )
        template.template = "{商店列表}"
        session.commit()

    _receive(service, "checkin", "platform-xiaoming", "/打卡", received_at)

    assert _latest_reply(factory) == "打卡成功，领取 5 摸鱼币。当前余额：5 摸鱼币。"
    with factory() as session:
        assert session.scalar(select(UserRecord)).balance == 5


def test_checkin_uses_the_configured_reward_for_each_rank():
    from dzmm_bot.core.schema import UserRecord

    service, repository, factory = _service()
    received_at = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    intern_rank, employee_rank = repository.list_ranks()[:2]
    repository.update_rank(
        intern_rank.id,
        name=intern_rank.name,
        promotion_price=intern_rank.promotion_price,
        vote_weight=intern_rank.vote_weight,
        multiplayer_game_limit=intern_rank.multiplayer_game_limit,
        has_group_management=intern_rank.has_group_management,
        enabled=intern_rank.enabled,
        checkin_reward=2,
    )
    repository.update_rank(
        employee_rank.id,
        name=employee_rank.name,
        promotion_price=employee_rank.promotion_price,
        vote_weight=employee_rank.vote_weight,
        multiplayer_game_limit=employee_rank.multiplayer_game_limit,
        has_group_management=employee_rank.has_group_management,
        enabled=employee_rank.enabled,
        checkin_reward=8,
    )
    repository.create_user("intern", "实习生", received_at, 0)
    employee, _ = repository.create_user("employee", "正式员工", received_at, 0)
    with factory.begin() as session:
        session.get(UserRecord, employee.id).rank_id = employee_rank.id

    _receive(service, "checkin-intern", "intern", "/打卡", received_at)
    assert _latest_reply(factory) == "打卡成功，领取 2 摸鱼币。当前余额：2 摸鱼币。"

    _receive(service, "checkin-employee", "employee", "/打卡", received_at)
    assert _latest_reply(factory) == "打卡成功，领取 8 摸鱼币。当前余额：8 摸鱼币。"


def test_monday_checkin_shows_the_weekly_attendance_reward():
    from dzmm_bot.core.schema import UserRecord

    service, repository, factory = _service()
    monday = datetime(2026, 8, 10, 9, 0, tzinfo=BEIJING)
    employee, _ = repository.create_user(
        "weekly-employee", "全勤员工", monday - timedelta(days=8), 0
    )
    formal_rank = repository.list_ranks()[1]
    repository.set_game_settings("摸鱼币", 0, 5, 14)
    with factory.begin() as session:
        session.get(UserRecord, employee.id).rank_id = formal_rank.id
    for offset in range(7, 0, -1):
        repository.check_in(employee, monday - timedelta(days=offset), 0)
    repository.run_daily_jobs(monday)

    _receive(service, "weekly-checkin", "weekly-employee", "/打卡", monday)

    assert _latest_reply(factory) == (
        "打卡成功，领取 5 摸鱼币。当前余额：19 摸鱼币。\n"
        "已连续打卡 7 天，获得本周全勤奖，职位是正式员工，获得 14 摸鱼币。"
    )


def test_help_lists_only_enabled_commands_and_uses_its_template():
    """Fails if help does not reflect the command library or its template."""
    service, repository, factory = _service()
    received_at = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)
    repository.set_command_enabled("/打卡", False)
    repository.set_reply_template("/帮助", "shown", "可用：\n{指令列表}")

    _receive(service, "help", "platform-xiaoming", "/帮助 基础", received_at)

    assert "【基础与资产】" in _latest_reply(factory)
    assert "/打卡" not in _latest_reply(factory)


def test_help_shows_category_entrypoints_instead_of_all_commands():
    service, _, factory = _service()
    received_at = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)

    _receive(service, "help", "platform-xiaoming", "/帮助", received_at)

    reply = _latest_reply(factory)
    assert "发送 /帮助 分类，查看详细用法：" in reply
    assert "/帮助 基础" in reply
    assert "/帮助 亲密度" in reply
    assert "/帮助 新手" in reply
    assert "/帮助 游戏" in reply
    assert "/帮助 随机事件" in reply
    assert "/帮助 职位" in reply
    assert "/帮助 部门" in reply
    assert "/同意部门" not in reply


@pytest.mark.parametrize("topic", ["亲密度", "亲密关系", "親密度"])
def test_intimacy_help_documents_current_relationship_flow_and_personal_numbers(topic):
    service, _, factory = _service()
    _receive(service, "help-intimacy", "reader", f"/帮助 {topic}",
             datetime(2026, 11, 27, 12, tzinfo=BEIJING))
    reply = _latest_reply(factory)
    assert "💗 亲密度与关系" in reply
    for text in ("/我的亲密度", "前5名", "互动、小游戏和随机事件", "达到 100", "冻结 500",
                 "/绑定关系 名字 我的称谓 对方称谓", "/同意绑定 申请编号",
                 "/拒绝绑定 申请编号", "/修改关系 序号", "修改称谓 100 币", "主动解绑 100 币",
                 "个人序号", "每日亲密度 -10", "断凿额外扣除", "低于 60", "解除后仍继续衰减",
                 "亲密度清零卡", "/购买", "/使用", "已有关系同时解除", "查看引导"):
        assert text in reply


@pytest.mark.parametrize("topic", ["新手", "新手任务", "新手任務"])
def test_newcomer_help_describes_stock_task_rewards_and_group_receipts(topic):
    service, _, factory = _service()
    _receive(service, "help-newcomer", "reader", f"/帮助 {topic}",
             datetime(2026, 11, 27, 12, tzinfo=BEIJING))
    reply = _latest_reply(factory)
    assert "【新手任务】" in reply
    for text in ("72 小时", "20 项任务", "4 个阶段", "入职报到 → 了解公司 → 升职加薪 → 真正摸鱼",
                 "/新手 全部", "/新手替换 2-2", "奈宝总监事", "/已知悉", "认识股市",
                 "不要求买入", "每项奖励 5", "再得 10", "另得 30", "合计 170",
                 "有效期一个月", "对应阶段解锁后到账", "私聊完成发回入职群", "正常结算后提醒",
                 "/新手 提醒关闭", "下一步指引始终显示"):
        assert text in reply
    assert "记忆考核" not in reply


def test_new_help_reads_configured_fees_growth_and_newcomer_rewards():
    from dzmm_bot.core import newcomer

    service, repository, factory = _service()
    now = datetime(2026, 11, 27, 12, tzinfo=BEIJING)
    repository.set_relationship_settings({"threshold": 80, "fee": 650, "chop_intimacy_gain": 3,
        "critical_intimacy_gain": 4, "climax_intimacy_gain": 8, "game_intimacy_gain": 2,
        "random_event_intimacy_gain": 15, "daily_decay": 7, "break_decay_step": 3,
        "auto_end_threshold": 50, "expiry_hours": 12, "growth_percent": 75, "growth_enabled": False})
    _receive(service, "dynamic-intimacy", "reader", "/帮助 亲密度", now)
    reply = _latest_reply(factory)
    for text in ("达到 80", "冻结 650", "每日亲密度 -7", "低于 50"):
        assert text in reply
    with factory.begin() as session:
        newcomer.save_settings(session, {"hours": 48, "task_reward": 8, "stage_reward": 12,
            "graduation_reward": 40, "title": "新人达人"}, actor="test", at=now, expected_version=0)
    _receive(service, "dynamic-newcomer", "reader", "/帮助 新手", now)
    reply = _latest_reply(factory)
    for text in ("48 小时", "每项奖励 8", "再得 12", "另得 40", "新人达人", "合计 248"):
        assert text in reply


def test_intimacy_help_uses_current_reset_card_number_and_price():
    from dzmm_bot.core.schema import ItemRecord
    from dzmm_bot.core.shop_cards import INTIMACY_RESET_KEY

    service, repo, factory = _service()
    with repo._session() as session:
        repo._ensure_shop_catalog(session)
        card = session.scalar(select(ItemRecord).where(ItemRecord.system_key == INTIMACY_RESET_KEY))
        card.price = 170
        number = card.public_number
    _receive(service, "reset-card-help", "reader", "/帮助 亲密度",
             datetime(2026, 11, 27, 12, tzinfo=BEIJING))
    reply = _latest_reply(factory)
    assert f"/购买 {number}（170 币）" in reply
    assert f"/使用 {number} 名字" in reply
    assert f"单独 /使用 {number} 查看引导" in reply


def test_new_help_categories_follow_command_switches():
    from dzmm_bot.core.relationships import RELATIONSHIP_COMMANDS

    service, repository, factory = _service()
    now = datetime(2026, 11, 27, 12, tzinfo=BEIJING)
    repository.set_command_enabled("/新手", False)
    for command in RELATIONSHIP_COMMANDS:
        repository.set_command_enabled(command, False)
    _receive(service, "disabled-category-index", "reader", "/帮助", now)
    reply = _latest_reply(factory)
    assert "/帮助 新手" not in reply and "/帮助 亲密度" not in reply
    for topic in ("新手", "亲密度"):
        _receive(service, f"disabled-{topic}", "reader", f"/帮助 {topic}", now)
        assert "该分类暂未开放" in _latest_reply(factory)


def test_traditional_help_routes_with_fixed_topic_and_keeps_original_inbound():
    from dzmm_bot.core.schema import InboundRecord

    service, _, factory = _service()
    received_at = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)

    result = _receive(
        service, "traditional-help", "platform-xiaoming", "/幫助 遊戲", received_at
    )

    reply = _latest_reply(factory)
    assert "【游戏玩法】" in reply
    with factory() as session:
        assert session.get(InboundRecord, result.message_id).content == "/幫助 遊戲"


def test_help_random_event_topic_lists_submission_entrypoints():
    service, _, factory = _service()
    received_at = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)

    _receive(service, "help-random-event", "platform-xiaoming", "/帮助 随机事件", received_at)

    reply = _latest_reply(factory)
    assert "/投稿 随机事件" in reply
    assert "/我的投稿" in reply
    assert "/撤回投稿 编号" in reply
    assert "/打赏 员工名称 金额" in reply
    assert "真实转移" in reply


def test_help_game_topic_links_to_each_game_guide():
    service, _, factory = _service()
    received_at = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)

    _receive(service, "help-games", "platform-xiaoming", "/帮助 游戏", received_at)

    reply = _latest_reply(factory)
    assert "【游戏玩法】" in reply
    assert "/帮助 摸鱼躲藏" in reply
    assert "/帮助 记忆考核" in reply
    assert "/帮助 谁是卧底" in reply
    assert "/帮助 蹦蹦数字炸弹" in reply
    assert "/帮助 我有你没有" in reply
    assert "/帮助 公演预约" in reply
    for command in (
        "/蹦蹦数字炸弹", "/加入", "/开始", "/报数 数字",
        "/跳过 编号", "/继续", "/结束游戏",
    ):
        assert command in reply
    assert "3-10" not in reply
    assert "3 至 10" not in reply
    assert "无操作释放" not in reply


def test_help_performance_reservation_alias_shows_booking_flow():
    service, _, factory = _service()
    received_at = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)

    _receive(service, "help-performance", "platform-xiaoming", "/帮助 公演预约", received_at)

    reply = _latest_reply(factory)
    assert "【公演场次预约】" in reply
    assert "/预约公演" in reply
    assert "/公演日程" in reply


def test_help_number_bomb_topic_shows_group_and_private_commands():
    service, _, factory = _service()
    received_at = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)

    _receive(
        service,
        "help-number-bomb",
        "platform-xiaoming",
        "/帮助 蹦蹦数字炸弹",
        received_at,
    )

    reply = _latest_reply(factory)
    assert "【蹦蹦数字炸弹】" in reply
    for command in (
        "/蹦蹦数字炸弹", "/加入", "/开始", "/报数 数字",
        "/跳过 编号", "/退出", "/继续", "/结束游戏",
    ):
        assert command in reply
    assert "第1名 +10" in reply
    assert "第7名 -3" in reply
    assert "第8名 +2" in reply
    assert "并列" in reply
    assert "提前结束" in reply
    assert "/蹦蹦数字炸弹 人数" not in reply
    assert "3-10" not in reply
    assert "3 至 10" not in reply
    assert "无操作释放" not in reply


def test_help_hide_and_seek_topic_shows_start_and_followup_syntax():
    service, _, factory = _service()
    received_at = datetime(2026, 8, 5, 2, 0, tzinfo=UTC)

    _receive(service, "help-hide-and-seek", "platform-xiaoming", "/帮助 摸鱼躲藏", received_at)

    reply = _latest_reply(factory)
    assert "【摸鱼躲藏】" in reply
    assert "/开始摸鱼躲藏" in reply
    assert "/躲 序号" in reply
    assert "/摸鱼躲猫猫" not in reply
