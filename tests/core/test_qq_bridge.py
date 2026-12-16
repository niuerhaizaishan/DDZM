from base64 import b64encode
from datetime import UTC, datetime, timedelta
import json

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from dzmm_bot.core.app import create_app
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import (
    Base, InboundRecord, ItemRecord, OutboundRecord, PRIMARY_GROUP_CHAT_ID, QQRelayLineRecord,
    RandomEventRecord, RankRecord, RedPacketRecord,
    UndercoverGameRecord, UndercoverWordSetRecord, UserRecord,
)
from dzmm_bot.qq_worker import QQWorker


def make_bridge(engine=None):
    if engine is None:
        engine = create_engine("sqlite://", poolclass=StaticPool,
                               connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory)
    now = [datetime(2026, 11, 25, 1, tzinfo=UTC)]
    repo.bootstrap_primary_group("https://www.aikda.com/chat?c=main", now[0])
    employee, _ = repo.create_user("dz-alice", "小林", now[0], 0)
    repo.create_user("dz-bob", "小周", now[0], 0)
    with factory.begin() as session:
        session.get(RankRecord, session.get(UserRecord, employee.id).rank_id).multiplayer_game_limit = 1
    client = TestClient(create_app(repo, "token", clock=lambda: now[0], qq_app_id="qq-app"))
    client.headers.update({"X-Core-Token": "token"})
    settings = {
        "enabled": True, "relay_enabled": True, "group_chat_id": str(PRIMARY_GROUP_CHAT_ID), "qq_group": "qq-room",
        "batch_seconds": 10, "batch_size": 8, "minute_limit": 3, "daily_limit": 5,
        "minute_reserve": 1, "daily_reserve": 1,
    }
    response = client.put("/internal/qq/settings", json=settings)
    assert response.status_code == 200, response.text
    return client, repo, factory, now, employee


def qq(client, message_id, text, *, openid="qq-alice", room=None):
    response = client.post("/internal/qq/events", json={
        "message_id": message_id, "openid": openid, "room": room,
        "display_name": "QQ 小林", "text": text,
    })
    assert response.status_code == 200, response.text
    return response.json()


def dz(client, now, message_id, content, *, sender="dz-alice", source_type="group", room="main"):
    response = client.post("/internal/inbound", json={
        "platform_message_id": message_id, "sender_platform_id": sender,
        "chatroom_id": room, "source_type": source_type, "content": content,
        "received_at": now.isoformat(),
    })
    assert response.status_code == 200, response.text


def test_binding_checks_real_dz_author_and_deduplicates_checkin():
    client, repo, factory, now, employee = make_bridge()
    repo.create_group_chat("分群", "https://www.aikda.com/chat?c=other", True, False, False, False, now[0])
    request = qq(client, "bind", f"/绑定 #{employee.employee_number:04d}")
    code = request["code"]
    assert qq(client, "bind", f"/绑定 #{employee.employee_number:04d}")["code"] == code

    dz(client, now[0], "wrong-person", f"/绑定QQ {code}", sender="dz-bob")
    dz(client, now[0], "wrong-source", f"/绑定QQ {code}", source_type="direct")
    dz(client, now[0], "wrong-group", f"/绑定QQ {code}", room="other")
    assert "绑定" in qq(client, "unbound", "/余额", room="qq-room")["reply"]
    dz(client, now[0], "right-person", f"/绑定QQ {code}")
    assert "摸鱼币" in qq(client, "balance", "/余额")["reply"]
    assert "摸鱼币" in qq(client, "group-balance", "/余额", room="qq-room")["reply"]
    reply = qq(client, "check", "/打卡", room="qq-room")["reply"]
    assert "打卡" in reply
    balance = repo.find_user("dz-alice").balance
    assert balance > 0
    qq(client, "check", "/打卡", room="qq-room")
    dz(client, now[0], "dz-check", "/打卡")
    assert repo.find_user("dz-alice").balance == balance
    dz(client, now[0], "unlink", "/解绑QQ")
    dz(client, now[0], "replayed-code", f"/绑定QQ {code}")
    assert "/绑定" in qq(client, "after-replay", "/余额")["reply"]
    with factory() as session:
        texts = list(session.scalars(select(OutboundRecord.text)))
        stored = list(session.scalars(select(InboundRecord.content)))
    assert any("QQ 绑定成功" in line for line in texts)
    assert all(code not in text for text in texts)
    assert all(code not in text for text in stored)


def grant_relay_management(client, factory, now, employee):
    with factory.begin() as session:
        board = session.scalar(select(RankRecord).where(RankRecord.is_board.is_(True)))
        session.get(UserRecord, employee.id).rank_id = board.id
    code = qq(client, "bind-manager", f"/绑定 #{employee.employee_number}", room="qq-room")["code"]
    dz(client, now, "confirm-manager", f"/绑定QQ {code}", sender=employee.platform_id)


def test_relay_switch_can_be_managed_from_either_platform_by_the_bound_board():
    client, repo, factory, now, employee = make_bridge()
    settings = "/internal/qq/settings"
    bob = repo.find_user("dz-bob")
    code = qq(client, "bind-bob", f"/绑定 #{bob.employee_number}", openid="qq-bob", room="qq-room")["code"]
    dz(client, now[0], "confirm-bob", f"/绑定QQ {code}", sender=bob.platform_id)
    assert "仅已绑定" in qq(client, "unbound-off", "/互通 关", room="qq-room")["reply"]
    assert "核心董事会" in qq(client, "employee-off", "/互通 关", room="qq-room", openid="qq-bob")["reply"]
    dz(client, now[0], "employee-off-dz", "/互通 关", sender=bob.platform_id)
    assert client.get(settings).json()["relay_enabled"] is True

    grant_relay_management(client, factory, now[0], employee)
    assert "QQ 互通群" in qq(client, "private-off", "/互通 关")["reply"]
    assert qq(client, "other-qq-room", "/互通 关", room="elsewhere") == {}
    reply = qq(client, "board-off", "/互通 关", room="qq-room")["reply"]
    assert "消息互通已关闭" in reply
    assert "摸鱼币" in qq(client, "balance-off", "/余额", room="qq-room")["reply"]
    dz(client, now[0], "ignored-relay", "关闭期间的 DZ 消息")
    qq(client, "ignored-relay-qq", "关闭期间的 QQ 消息", room="qq-room")
    assert client.get(settings).json()["pending"] == 0

    dz(client, now[0], "board-on", "/互通 开")
    assert qq(client, "board-off", "/互通 关", room="qq-room") == {}
    assert "消息互通已开启" in qq(client, "relay-status", "/互通", room="qq-room")["reply"]
    with factory() as session:
        assert any("消息互通已开启" in reply for reply in session.scalars(select(OutboundRecord.text)))


def test_qq_can_list_and_switch_dz_groups_without_carrying_over_queued_chat():
    client, repo, factory, now, employee = make_bridge()
    grant_relay_management(client, factory, now[0], employee)
    lounge = repo.create_group_chat("顶层茶水间", "https://www.aikda.com/chat?c=lounge", True, False, False, False, now[0])
    repo.create_group_chat("停用群", "https://www.aikda.com/chat?c=disabled", False, False, False, False, now[0])
    listing = qq(client, "list", "/切换群聊", room="qq-room")["reply"]
    assert "（当前）" in listing and "茶水间" in listing and "停用群" not in listing
    assert "找不到" in qq(client, "disabled-target", "/切停用群", room="qq-room")["reply"]
    assert "找不到" not in qq(client, "existing-command", "/切换部门", room="qq-room")["reply"]
    dz(client, now[0], "queued-before-switch", "切换前的 DZ 聊天")
    qq(client, "queued-before-switch-qq", "切换前的 QQ 聊天", room="qq-room")
    settings = "/internal/qq/settings"
    before = client.get(settings).json()
    assert before["pending"] == 2

    assert "已设为「顶层茶水间」" in qq(client, "switch", "/切茶水间", room="qq-room")["reply"]
    after = client.get(settings).json()
    assert after["group_chat_id"] == str(lounge.id)
    assert after["pending"] == 0
    for field in ("qq_group", "relay_enabled", "daily_limit", "daily_reserve", "minute_limit", "minute_reserve"):
        assert after[field] == before[field]

    dz(client, now[0], "previous-group-off", "/互通 关")
    dz(client, now[0], "previous-group-message", "旧群新聊天")
    dz(client, now[0], "lounge-message", "茶水间新聊天", room="lounge")
    qq(client, "after-switch-qq", "切换后的 QQ 聊天", room="qq-room")
    now[0] += timedelta(seconds=10)
    batch = client.post("/internal/qq/relay/claim").json()
    assert batch["room"] == "qq-room"
    assert batch["text"] == "【DZ】\n小林：茶水间新聊天"
    with factory() as session:
        relayed = session.scalars(select(OutboundRecord).where(OutboundRecord.text.like("【次元之力】%"))).all()
    assert [(record.destination_chatroom_id, record.text) for record in relayed] == [
        ("lounge", "【次元之力】\n小林：切换后的 QQ 聊天"),
    ]
    main_name = next(group.name for group in repo.list_group_chats() if group.id == PRIMARY_GROUP_CHAT_ID)
    assert "已设为" in qq(client, "switch-back", f"/切换群聊 {main_name}", room="qq-room")["reply"]
    assert qq(client, "switch", "/切茶水间", room="qq-room") == {}
    repo.create_group_chat("楼下茶水间", "https://www.aikda.com/chat?c=other-lounge", True, False, False, False, now[0])
    assert "有多个" in qq(client, "ambiguous-target", "/切茶水间", room="qq-room")["reply"]
    assert client.get(settings).json()["group_chat_id"] == str(PRIMARY_GROUP_CHAT_ID)


def test_third_party_bot_commands_stay_in_their_original_group():
    client, _, factory, now, _ = make_bridge()
    for index, prefix in enumerate(("/", "／", "!", "！")):
        dz(client, now[0], f"dz-command-{index}", f"  {prefix}测试")
        qq(client, f"qq-command-{index}", f"  {prefix}测试", room="qq-room")
    dz(client, now[0], "dz-chat", "收到了！")
    qq(client, "qq-chat", "好了! 谢谢", room="qq-room")

    assert client.get("/internal/qq/settings").json()["pending"] == 2
    now[0] += timedelta(seconds=10)
    assert client.post("/internal/qq/relay/claim").json()["text"] == "【DZ】\n小林：收到了！"
    with factory() as session:
        delivered = session.scalars(select(OutboundRecord.text).where(OutboundRecord.text.like("【次元之力】%"))).all()
    assert delivered == ["【次元之力】\nQQ 小林：好了! 谢谢"]


def test_bidirectional_text_and_reserved_batch_limits():
    client, repo, factory, now, employee = make_bridge()
    claim = "/internal/qq/relay/claim"
    guest, _ = repo.create_user("dz-guest", "未绑定员工", now[0], 0)
    with factory.begin() as session:
        session.get(UserRecord, guest.id).platform_nickname = "DZ 小沈"
    for openid, user in (("qq-alice", employee), ("qq-bob", repo.find_user("dz-bob"))):
        code = qq(client, f"bind-{openid}", f"/绑定 #{user.employee_number}", room="qq-room", openid=openid)["code"]
        dz(client, now[0], f"confirm-{openid}", f"/绑定QQ {code}", sender=user.platform_id)
    dz(client, now[0], "first", "第一句")
    dz(client, now[0], "unbound-dz", "未绑定DZ发言", sender="dz-guest")
    dz(client, now[0], "non-employee-dz", "非员工也可聊天", sender="dz-visitor")
    dz(client, now[0], "second", "第二句", sender="dz-bob")
    assert client.post(claim).json() is None
    now[0] += timedelta(seconds=10)
    batch = client.post(claim).json()
    assert batch["text"].splitlines() == [
        "【DZ】", "小林：第一句", "DZ 小沈：未绑定DZ发言", "DZ 群友：非员工也可聊天", "小周：第二句",
    ]
    assert client.post(claim).json() is None
    assert client.post(f"/internal/qq/relay/{batch['id']}/finish", json={"status":"sent"}).status_code == 200

    dz(client, now[0], "third", "第三句")
    now[0] += timedelta(seconds=10)
    second = client.post(claim).json()
    assert second is not None
    client.post(f"/internal/qq/relay/{second['id']}/finish", json={"status":"sent"})
    dz(client, now[0], "fourth", "第四句")
    now[0] += timedelta(seconds=10)
    assert client.post(claim).json() is None
    assert client.get("/internal/qq/settings").json()["pending"] == 1
    repo.enqueue_system_outbound(
        "同局游戏开始", group_chat_id=PRIMARY_GROUP_CHAT_ID, destination_chatroom_id="main",
        relay_to_qq=True,
    )
    assert client.post(claim).json()["text"] == "同局游戏开始"
    assert client.get("/internal/qq/settings").json()["minute_used"] == 3
    settings = client.get("/internal/qq/settings").json()
    assert client.put("/internal/qq/settings", json={**settings, "daily_limit": 3}).status_code == 200
    now[0] += timedelta(minutes=1)
    assert client.get("/internal/qq/settings").json()["minute_used"] == 0
    assert client.post(claim).json() is None
    now[0] += timedelta(minutes=5)
    assert client.get("/internal/qq/settings").json()["expired"] == 1

    assert repo.rename_user("dz-bob", "小周新昵称").status == "renamed"
    qq(client, "ordinary", "QQ 来了", room="qq-room")
    qq(client, "ordinary", "QQ 来了", room="qq-room")
    qq(client, "ordinary-2", "第二条", room="qq-room", openid="qq-bob")
    qq(client, "unbound-ordinary", "未绑定账号消息", room="qq-room", openid="qq-unbound")
    qq(client, "outside", "外部群", room="elsewhere")
    assert client.post(claim).json() is None
    with factory() as session:
        outbound = [text for text in session.scalars(select(OutboundRecord.text)) if "QQ 来了" in text]
    assert outbound == []
    now[0] += timedelta(seconds=10)
    assert client.post(claim).json() is None
    relay_usage = client.get("/internal/qq/settings").json()
    assert relay_usage["minute_used"] == 0
    assert relay_usage["dz_minute_used"] == 1
    with factory() as session:
        outbound = [text for text in session.scalars(select(OutboundRecord.text)) if "QQ 来了" in text]
    assert outbound == ["【次元之力】\n小林：QQ 来了\n小周新昵称：第二条\nQQ 小林：未绑定账号消息"]
    dz(client, now[0], "dz-echo", outbound[0])
    dz(client, now[0], "dz-legacy-echo", "【QQ】\n小林　先前已转发")
    qq(client, "qq-echo", "【DZ】\n小林　先前已转发", room="qq-room")
    dz(client, now[0], "unbind-bob", "/解绑QQ", sender="dz-bob")
    dz(client, now[0], "dz-after-unbind", "解绑后DZ发言", sender="dz-bob")
    qq(client, "qq-after-unbind", "解绑后QQ发言", room="qq-room", openid="qq-bob")
    now[0] += timedelta(seconds=10)
    assert client.post(claim).json() is None
    assert client.get("/internal/qq/settings").json()["pending"] == 1
    with factory() as session:
        assert "小周新昵称：解绑后DZ发言" in session.scalars(select(QQRelayLineRecord.text)).all()
        assert "【次元之力】\nQQ 小林：解绑后QQ发言" in session.scalars(select(OutboundRecord.text)).all()


def test_dz_to_qq_batches_images_mentions_and_compact_replies_without_media_urls():
    client, repo, factory, now, _ = make_bridge()
    bob = repo.find_user("dz-bob")
    guest, _ = repo.create_user("dz-guest", "访客员工名", now[0], 0)
    with factory.begin() as session:
        session.get(UserRecord, bob.id).platform_nickname = "小周的平台名"
        session.get(UserRecord, guest.id).platform_nickname = "夜猫猫"
    code = qq(client, "bind-reference", f"/绑定 #{bob.employee_number}", openid="qq-bob", room="qq-room")["code"]
    dz(client, now[0], "confirm-reference", f"/绑定QQ {code}", sender="dz-bob")
    image_url = "https://images.example.com/photo.png"
    original = {
        "message_id": "original", "sender_platform_id": "dz-bob",
        "content_type": "text", "text": "明天照常",
    }
    messages = [
        {"content": "[图片]", "content_type": "image", "image_url": image_url},
        {"content": "[表情]", "content_type": "sticker"},
        {"content": "@小周 收到 🙂", "reference": original},
        {"content": "这张真好看", "reference": {**original, "content_type": "image", "text": None, "image_url": image_url}},
        {"content": "这位", "reference": {
            "message_id": "original-sticker", "sender_platform_id": "dz-guest", "content_type": "sticker",
        }},
        {"content": "收到", "reference": {**original, "text": "【次元之力】\n甲：第一条\n乙：第二条"}},
        {"content": "确认好了", "reference": {**original, "text": "/綁定QQ ABCDEFGHIJ"}},
    ]
    for index, message in enumerate(messages):
        payload = {
            "platform_message_id": f"rich-dz-{index}", "sender_platform_id": "dz-alice",
            "chatroom_id": "main", "received_at": now[0].isoformat(), **message,
        }
        result = client.post("/internal/inbound", json=payload)
        assert result.status_code == 200, result.text
    now[0] += timedelta(seconds=10)
    batch = client.post("/internal/qq/relay/claim").json()
    assert batch["text"].splitlines() == [
        "【DZ】",
        "小林：[图片]",
        "小林：[表情]",
        "小林：@小周 收到 🙂（回复「小周：明天照常」）",
        "小林：这张真好看（回复「小周：[图片]」）",
        "小林：这位（回复「夜猫猫：[表情]」）",
        "小林：收到（回复 QQ 合并消息）",
        "小林：确认好了（回复 DZ 消息）",
    ]


def test_qq_employee_commands_use_dz_arguments_permissions_and_receipts():
    client, repo, factory, now, employee = make_bridge()
    assert "/购买" in qq(client, "help", "/帮助", room="qq-room")["reply"]
    unbound = qq(client, "unbound-buy", "/购买 9876", room="qq-room", openid="qq-bob")
    assert "/绑定" in unbound["reply"]
    code = qq(client, "shop-bind", f"/绑定 #{employee.employee_number}", room="qq-room")["code"]
    dz(client, now[0], "shop-confirm", f"/绑定QQ {code}")
    with factory.begin() as session:
        session.get(UserRecord, employee.id).balance = 10
        session.add(ItemRecord(public_number=9876, name="测试品", description="商店联调", price=3, stock=3))
    assert "小林" in qq(client, "profile", "/我", room="qq-room")["reply"]
    assert "群" in qq(client, "private-buy", "/购买 9876")["reply"]
    assert repo.find_user("dz-alice").balance == 10
    assert "测试品" in qq(client, "buy", "／購買 9876", room="qq-room")["reply"]
    assert qq(client, "buy", "/购买 9876", room="qq-room") == {}
    assert repo.find_user("dz-alice").balance == 7
    assert "测试品" in qq(client, "inventory", "/我的物品", room="qq-room")["reply"]
    assert qq(client, "privileged", "/ban 原因", room="qq-room") == {}


def test_random_event_keeps_qq_chat_and_red_packet_replies_local():
    client, repo, factory, now, employee = make_bridge()
    code = qq(client, "event-bind", f"/绑定 #{employee.employee_number}", room="qq-room")["code"]
    dz(client, now[0], "event-confirm", f"/绑定QQ {code}")
    observer = repo.find_user("dz-bob")
    code = qq(client, "observer-bind", f"/绑定 #{observer.employee_number}", openid="qq-bob", room="qq-room")["code"]
    dz(client, now[0], "observer-confirm", f"/绑定QQ {code}", sender="dz-bob")
    for command in ("/随机事件时间表", "/事件投票情况", "/事件投票"):
        assert command not in qq(client, "event-help", "/帮助", room="qq-room")["reply"]
        assert qq(client, command, f"{command} 1", room="qq-room") == {}

    claim = "/internal/qq/relay/claim"
    repo.set_red_packet_settings(expiry_minutes=10, empty_probability_percent=0)
    with factory.begin() as session:
        session.get(UserRecord, employee.id).balance = 10
        session.get(UserRecord, observer.id).balance = 10
        for outbound in session.scalars(select(OutboundRecord)):
            outbound.status = "sent"
    assert qq(client, "qq-batched-before", "活动前已进入 DZ 出站队列", room="qq-room") == {}
    now[0] += timedelta(seconds=10)
    assert client.post(claim).json() is None
    dz(client, now[0], "before-event", "事件开始前的普通聊天")
    assert qq(client, "qq-early", "活动前待合批的 QQ 发言", room="qq-room") == {}
    repo.create_random_event_scene("茶水间", "报名剧情", ["正式剧情"], 4, 1, [("员工", 1)])
    repo.set_random_event_settings(["09:00"], "可选身份：{可选身份}", 15, 5)
    repo.schedule_random_events(now[0])
    repo.run_random_event_jobs(now[0])
    with factory.begin() as session:
        event = session.scalar(select(RandomEventRecord).where(RandomEventRecord.state == "signup"))
        notice = session.get(OutboundRecord, event.signup_notice_outbound_id)
        notice.status = "sent"
        notice.platform_sent_id = "test-event-notice"
        event_id = event.id
    now[0] += timedelta(seconds=10)
    assert client.post(claim).json() is None
    native = repo.enqueue_system_outbound(
        "DZ 主群正常通知", group_chat_id=PRIMARY_GROUP_CHAT_ID, destination_chatroom_id="main",
    )
    delivery = repo.claim_outbound("bridge-test", now[0], 30, required_delivery_key="main")
    assert delivery.id == native.id, delivery.text
    assert repo.confirm_sent(delivery.id, "bridge-test", delivery.lease_token, "test-native", now[0])
    dz(client, now[0], "event-signup-chat", "报名阶段聊天")
    assert "随机事件" not in qq(client, "event-current", "/当前游戏", room="qq-room")["reply"]
    assert "没有可从 QQ 操作" in qq(client, "event-qq-join", "/加入 员工", room="qq-room")["reply"]
    assert repo.join_random_event("dz-alice", "员工", now[0]) == "started"
    dz(client, now[0], "event-roleplay", "剧情发言")
    dz(client, now[0], "event-spectator", "（围观剧情）", sender="dz-bob")
    assert qq(client, "event-qq-chat", "活动期间里的 QQ 发言", room="qq-room") == {}
    assert "发出 2 份" in qq(client, "event-qq-send-packet", "/发红包 2 3", room="qq-room")["reply"]
    assert qq(client, "event-qq-send-packet", "/发红包 2 3", room="qq-room") == {}
    assert "小周抢到" in qq(
        client, "event-qq-claim-packet", "/抢红包", room="qq-room", openid="qq-bob",
    )["reply"]
    assert repo.find_user("dz-alice").balance == 7
    claimed_amount = repo.find_user("dz-bob").balance - 10
    assert claimed_amount in (1, 2)
    with factory() as session:
        packet = session.scalar(select(RedPacketRecord))
        assert not packet.announce_expiry_in_dz
    repo.enqueue_system_outbound(
        "DZ 内游戏公告", group_chat_id=PRIMARY_GROUP_CHAT_ID, destination_chatroom_id="main",
        relay_to_qq=True,
    )
    assert "摸鱼币" in qq(client, "event-qq-balance", "/余额", room="qq-room")["reply"]
    assert client.post(claim).json() is None
    repo.leave_random_event("dz-alice", now[0])
    assert repo.active_random_event_state(PRIMARY_GROUP_CHAT_ID) == "tipping"
    dz(client, now[0], "event-tipping-chat", "打赏阶段聊天", sender="dz-bob")
    assert client.post(claim).json() is None
    assert client.get("/internal/qq/settings").json()["pending"] == 2
    assert repo.force_end_gameplay("random_event", event_id, now[0], PRIMARY_GROUP_CHAT_ID)
    with factory() as session:
        dz_replies = list(session.scalars(select(OutboundRecord.text)))
        assert any("人员已齐" in line for line in dz_replies)
        assert any("随机事件打赏已强制结束" in line for line in dz_replies)
        assert not any("活动期间里的 QQ 发言" in line for line in dz_replies)
        assert not any("发出 2 份" in line or "小周抢到" in line for line in dz_replies)
        assert list(session.scalars(select(QQRelayLineRecord.text).order_by(QQRelayLineRecord.ordering))) == [
            "小林：活动前已进入 DZ 出站队列", "小林：事件开始前的普通聊天", "小林：活动前待合批的 QQ 发言",
        ]
    batch = client.post(claim).json()
    assert batch["text"] == "【DZ】\n小林：事件开始前的普通聊天"
    assert repo.expire_red_packets(packet.expires_at, PRIMARY_GROUP_CHAT_ID) == ()
    with factory() as session:
        expired = session.get(RedPacketRecord, packet.id)
        assert expired.state == "expired"
        assert expired.refunded_amount == 3 - claimed_amount


def test_qq_and_dz_share_one_red_packet_and_mirror_public_replies():
    client, repo, factory, now, employee = make_bridge()
    code = qq(client, "packet-bind", f"/绑定 #{employee.employee_number}", room="qq-room")["code"]
    dz(client, now[0], "packet-confirm", f"/绑定QQ {code}")
    with factory.begin() as session:
        session.get(UserRecord, employee.id).balance = 10
    assert qq(client, "packet-open", "/发红包 2 2", room="qq-room") == {}
    assert repo.find_user("dz-alice").balance == 8
    dz(client, now[0], "packet-dz-claim", "/抢红包", sender="dz-bob")
    assert qq(client, "packet-qq-claim", "/抢红包", room="qq-room") == {}
    assert qq(client, "packet-qq-claim", "/抢红包", room="qq-room") == {}
    with factory() as session:
        qq_lines = list(session.scalars(select(QQRelayLineRecord.text)))
        dz_replies = list(session.scalars(select(OutboundRecord.text)))
    assert any("抢包" in text or "小周抢到" in text for text in qq_lines)
    assert any("手气最佳" in text for text in qq_lines)
    assert sum("手气最佳" in text for text in dz_replies) == 1


def test_shared_number_bomb_keeps_dz_private_prompts_out_of_qq():
    client, repo, factory, now, employee = make_bridge()
    repo.create_user("dz-third", "小吴", now[0], 0)
    repo.upsert_direct_chats([(name, f"direct-{name}") for name in ("dz-alice", "dz-bob", "dz-third")], now[0])
    code = qq(client, "bomb-bind", f"/绑定 #{employee.employee_number}", room="qq-room")["code"]
    dz(client, now[0], "bomb-confirm", f"/绑定QQ {code}")
    dz(client, now[0], "bomb-create", "/蹦蹦数字炸弹", sender="dz-bob")
    assert qq(client, "bomb-join", "/加入", room="qq-room") == {}
    dz(client, now[0], "bomb-third", "/加入", sender="dz-third")
    dz(client, now[0], "bomb-start", "/开始", sender="dz-bob")
    with factory() as session:
        mirrored = list(session.scalars(select(QQRelayLineRecord.text)))
        private = list(session.scalars(select(OutboundRecord.text).where(
            OutboundRecord.delivery_kind == "number_bomb_private",
        )))
    assert any("小林" in text and "当前 2 人" in text for text in mirrored)
    assert any("参与者" in text and "小吴" in text for text in mirrored)
    assert len(private) == 3
    assert all(prompt not in mirrored for prompt in private)


def test_shared_undercover_deals_privately_and_announces_to_both_groups():
    client, repo, factory, now, employee = make_bridge()
    repo.create_user("dz-third", "小吴", now[0], 0)
    repo.create_user("dz-fourth", "小王", now[0], 0)
    players = ("dz-alice", "dz-bob", "dz-third", "dz-fourth")
    repo.upsert_direct_chats([(name, f"direct-{name}") for name in players], now[0])
    with factory.begin() as session:
        session.add(UndercoverWordSetRecord(
            category="互通测试", civilian_word="咖啡", undercover_word="奶茶",
            enabled=True, created_at=now[0],
        ))
    code = qq(client, "undercover-bind", f"/绑定 #{employee.employee_number}", room="qq-room")["code"]
    dz(client, now[0], "undercover-confirm", f"/绑定QQ {code}")
    assert qq(client, "undercover-open", "/谁是卧底 4", room="qq-room") == {}
    for sender in players[1:]:
        dz(client, now[0], f"undercover-join-{sender}", "/加入", sender=sender)
    with factory() as session:
        game = session.scalar(select(UndercoverGameRecord))
        cards = list(session.scalars(select(OutboundRecord.text).where(
            OutboundRecord.delivery_kind == "undercover_card",
        )))
    assert game.state == "dealing"
    assert len(cards) == 4
    for sender in players:
        repo.record_undercover_card_delivery(game.id, sender, True, now[0])
    with factory() as session:
        mirrored = list(session.scalars(select(QQRelayLineRecord.text)))
    assert any("所有词语已私聊发放" in line for line in mirrored)
    assert all(card not in mirrored for card in cards)


def test_expired_code_and_unapproved_settings():
    client, _, _, now, employee = make_bridge()
    bind = f"/绑定 #{employee.employee_number:04d}"
    code = qq(client, "expiry", bind)["code"]
    now[0] += timedelta(minutes=5)
    dz(client, now[0], "expired", f"/绑定QQ {code}")
    assert "/绑定" in qq(client, "still-unbound", "/余额")["reply"]
    assert "code" not in qq(client, "expiry", bind)
    settings = client.get("/internal/qq/settings").json()
    assert client.put("/internal/qq/settings", json={**settings, "minute_limit": 21}).status_code == 422
    assert client.post("/internal/qq/relay/claim", headers={"X-Core-Token": "wrong"}).status_code == 401


def test_commands_can_run_without_chat_or_notice_relay():
    client, repo, factory, now, employee = make_bridge()
    code = qq(client, "pilot-bind", f"/绑定 #{employee.employee_number:04d}", room="qq-room")["code"]
    dz(client, now[0], "pilot-confirm", f"/绑定QQ {code}")
    settings_url = "/internal/qq/settings"
    claim_url = "/internal/qq/relay/claim"
    settings = client.get(settings_url).json()
    dz(client, now[0], "before-disable", "停用转发前的聊天")
    assert client.get(settings_url).json()["pending"] == 1
    assert client.put(settings_url, json={**settings, "relay_enabled": False}).status_code == 200
    assert "摸鱼币" in qq(client, "pilot-balance", "/余额", room="qq-room")["reply"]

    qq(client, "qq-chat", "仅用于测试的QQ聊天", room="qq-room")
    dz(client, now[0], "dz-chat", "仅用于测试的DZ聊天")
    repo.enqueue_system_outbound(
        "仅用于测试的DZ公告", group_chat_id=PRIMARY_GROUP_CHAT_ID, destination_chatroom_id="main",
        relay_to_qq=True,
    )
    now[0] += timedelta(seconds=10)
    assert client.get(settings_url).json()["pending"] == 0
    assert client.post(claim_url).json() is None
    with factory() as session:
        assert not any("仅用于测试的QQ聊天" in text for text in session.scalars(select(OutboundRecord.text)))
    assert client.put(settings_url, json=settings).status_code == 200
    assert client.post(claim_url).json() is None


def test_qq_worker_binds_group_sender_and_sends_one_proactive_batch():
    client, _, _, now, employee = make_bridge()
    sent = []

    def mock_qq(request):
        if request.url.path == "/app/getAppAccessToken":
            return httpx.Response(200, json={"access_token": "mock", "expires_in": 7200})
        assert request.headers["Authorization"] == "QQBot mock"
        sent.append((request.url.path, request.read().decode()))
        return httpx.Response(200, json={"id": "sent"})

    worker = QQWorker("qq-app", "mock-secret", httpx.Client(
        base_url="https://api.bot.qq.com", transport=httpx.MockTransport(mock_qq)
    ), client)
    command = f"/绑定 #{employee.employee_number:04d}"
    assert qq(client, "outside-bind", command, room="another-room") == {}
    worker.handle_message("GROUP_MESSAGE_CREATE", {
        "id": "m-1", "author": {"member_openid": "qq-alice"}, "group_openid": "qq-room",
        "content": command,
        "message_scene": {"ext": ["msg_idx=REFIDX_m1"]},
    })
    assert sent[0][0] == "/v2/groups/qq-room/messages"
    body = json.loads(sent[0][1])
    assert body["msg_id"] == "m-1"
    assert body["message_reference"] == {"message_id": "REFIDX_m1"}
    code = body["content"].split("/绑定QQ ", 1)[1].split("，", 1)[0]
    dz(client, now[0], "wrong-dz-author", f"/绑定QQ {code}", sender="dz-bob")
    assert "/绑定" in qq(client, "alice-before", "/余额", room="qq-room")["reply"]
    dz(client, now[0], "confirm", f"/绑定QQ {code}")
    assert "/绑定" in qq(client, "bob-after", "/余额", room="qq-room", openid="qq-bob")["reply"]
    worker.handle_message("GROUP_MESSAGE_CREATE", {
        "id": "m-2", "author": {"member_openid": "qq-alice"},
        "group_openid": "qq-room", "content": "/余额",
    })
    assert sent[1][0] == "/v2/groups/qq-room/messages"
    assert "摸鱼币" in sent[1][1]
    dz(client, now[0], "line-1", "第一条")
    dz(client, now[0], "line-2", "第二条")
    now[0] += timedelta(seconds=10)
    worker.deliver_batch()
    worker.deliver_batch()
    assert len(sent) == 3
    assert sent[2][0] == "/v2/groups/qq-room/messages"
    assert "第一条" in sent[2][1] and "第二条" in sent[2][1]
    assert "msg_id" not in sent[2][1]


def test_qq_to_dz_renders_mentions_quotes_faces_and_image_only_messages_in_one_batch():
    client, _, factory, now, _ = make_bridge()
    sender = {"member_openid": "unbound-user", "username": "QQ 小陈"}
    face = b64encode(json.dumps({"text": "[捂脸]"}, ensure_ascii=False).encode()).decode()
    with httpx.Client() as qq_api:
        worker = QQWorker("qq-app", "mock-secret", qq_api, client)
        worker.handle_message("GROUP_MESSAGE_CREATE", {
            "id": "rich", "author": sender, "group_openid": "qq-room", "message_type": 103,
            "content": f'<@robot> <@!other-user> 好的 <faceType=4,faceId="",ext="{face}"> <emoji:14>',
            "mentions": [
                {"member_openid": "robot", "is_you": True},
                {"member_openid": "other-user", "nickname": "群里的小周"},
            ],
            "message_scene": {"ext": ["msg_idx=reply-index", "ref_msg_idx=source-index"]},
            "msg_elements": [{"msg_idx": "source-index", "content": "原消息 🙂"}],
        })
        worker.handle_message("GROUP_MESSAGE_CREATE", {
            "id": "sticker", "author": sender, "group_openid": "qq-room",
            "attachments": [{
                "content_type": "image/gif",
                "url": "https://multimedia.nt.qq.com.cn/download?fileid=example&rkey=example",
            }],
        })
        worker.handle_message("GROUP_MESSAGE_CREATE", {
            "id": "animated-face", "author": sender, "group_openid": "qq-room",
            "content": '<faceType=6,faceId="0",ext="eyJ0ZXh0IjpudWxsfQ==">',
        })
        worker.handle_message("GROUP_AT_MESSAGE_CREATE", {
            "id": "no-preview", "author": {"member_openid": "another-user"}, "group_openid": "qq-room",
            "content": '<@unknown> <faceType=4,faceId="",ext="bad"> <qqbot-at-everyone />',
            "message_scene": {"ext": ["ref_msg_idx=missing-source"]},
        })
        worker.handle_message("GROUP_MESSAGE_CREATE", {
            "id": "nested-quote", "author": sender, "group_openid": "qq-room", "message_type": 103,
            "content": "那就照常",
            "msg_elements": [{"content": (
                "=== 消息 1 ===\n[消息内容] 今天计划照常\n[消息类型] 引用消息\n"
                "[关联消息]\n--- 第1条 ---\n[消息内容] 昨天的讨论\n[消息类型] 文本"
            )}],
        })
        worker.handle_message("GROUP_MESSAGE_CREATE", {
            "id": "bind-quote", "author": sender, "group_openid": "qq-room", "message_type": 103,
            "content": "这是回复",
            "msg_elements": [{"content": "在 DZ 主群发 /绑定QQ ABCDEFGHIJ，5 分钟内有效。"}],
        })
        worker.handle_message("GROUP_MESSAGE_CREATE", {
            "id": "image-quote", "author": sender, "group_openid": "qq-room", "message_type": 103,
            "content": "这张真好看",
            "msg_elements": [{"attachments": [{"content_type": "image/gif"}]}],
        })
        worker.handle_message("GROUP_MESSAGE_CREATE", {
            "id": "merged-dz-quote", "author": sender, "group_openid": "qq-room", "message_type": 103,
            "content": "唔",
            "msg_elements": [{
                "content": "=== 消息 1 === [消息内容] 【DZ】 小林：第一条 小周：第二条 [消息类型] 文本",
            }],
        })
    now[0] += timedelta(seconds=10)
    assert client.post("/internal/qq/relay/claim").json() is None
    with factory() as session:
        assert session.scalars(select(OutboundRecord.text)).all() == [
            "【次元之力】\n"
            "QQ 小陈：@群里的小周 好的 [捂脸] [表情]（回复「原消息 🙂」）\n"
            "QQ 小陈：[图片]\n"
            "QQ 小陈：[表情]\n"
            "QQ 群友：@QQ 群友 [表情] @全体成员（回复 QQ 消息）\n"
            "QQ 小陈：那就照常（回复「今天计划照常」）\n"
            "QQ 小陈：这是回复（回复 QQ 消息）\n"
            "QQ 小陈：这张真好看（回复「[图片]」）\n"
            "QQ 小陈：唔（回复 DZ 合并消息）"
        ]


def test_qq_mentions_use_current_bound_employee_name_in_text_and_quotes():
    client, repo, factory, now, employee = make_bridge()
    code = qq(client, "bind-mention-target", f"/绑定 #{employee.employee_number}", room="qq-room")["code"]
    dz(client, now[0], "confirm-mention-target", f"/绑定QQ {code}")
    assert repo.rename_user("dz-alice", "林员工").status == "renamed"

    with httpx.Client() as qq_api:
        worker = QQWorker("qq-app", "mock-secret", qq_api, client)
        worker.handle_message("GROUP_MESSAGE_CREATE", {
            "id": "mention-bound", "author": {"member_openid": "guest", "username": "发言人"},
            "group_openid": "qq-room", "message_type": 103,
            "content": "<@qq-alias> 看这里 <@unbound>",
            "mentions": [
                {"id": "qq-alias", "member_openid": "qq-alice", "nickname": "同一个QQ昵称"},
                {"member_openid": "unbound", "nickname": "同一个QQ昵称"},
            ],
            "msg_elements": [{"content": "<@!qq-alice> 先前说的话"}],
        })
    now[0] += timedelta(seconds=10)
    assert client.post("/internal/qq/relay/claim").json() is None
    with factory() as session:
        batches = [text for text in session.scalars(select(OutboundRecord.text)) if text.startswith("【次元之力】\n")]
    assert batches == ["【次元之力】\n发言人：@林员工 看这里 @同一个QQ昵称（回复「@林员工 先前说的话」）"]


def test_worker_connects_to_gateway_returned_by_qq(monkeypatch):
    gateway_url = "wss://api.sgroup.qq.com/websocket"

    def mock_qq(request):
        if request.url.path == "/app/getAppAccessToken":
            return httpx.Response(200, json={"access_token": "mock", "expires_in": 7200})
        assert request.url.path == "/gateway"
        return httpx.Response(200, json={"url": gateway_url})

    packets = iter([
        json.dumps({"op": 10, "d": {"heartbeat_interval": 45000}}),
        json.dumps({"op": 0, "s": 1, "t": "READY", "d": {"session_id": "mock"}}),
        "",
    ])
    identified = []

    class Socket:
        def recv(self):
            return next(packets)

        def send(self, payload):
            identified.append(json.loads(payload))

        def settimeout(self, timeout):
            pass

        def close(self):
            pass

    def connect(url, timeout):
        assert url == gateway_url
        return Socket()

    monkeypatch.setattr("dzmm_bot.qq_worker.create_connection", connect)
    with (
        httpx.Client(base_url="https://api.bot.qq.com", transport=httpx.MockTransport(mock_qq)) as qq_api,
        httpx.Client(base_url="http://localhost", transport=httpx.MockTransport(
            lambda _: httpx.Response(200, content=b"null")
        )) as core,
    ):
        QQWorker("qq-app", "mock-secret", qq_api, core).gateway_connection()
    assert identified[0]["op"] == 2
    assert identified[0]["d"]["intents"] == 1 << 25
