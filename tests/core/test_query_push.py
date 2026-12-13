from datetime import datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from dzmm_bot.core.app import create_app
from dzmm_bot.core.commands import GroupCommandHandler
from dzmm_bot.core.query_push import QUERY_PUSH_LABELS, set_query_push_groups
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import Base, BEIJING, GroupChatRecord, OutboundRecord
from dzmm_bot.core.service import CoreService
from dzmm_bot.runtime.contracts import InboundMessage

NOW = datetime(2026, 12, 11, 10, tzinfo=BEIJING)


@pytest.fixture(params=["sqlite", "postgresql"])
def routing(request):
    url = (request.getfixturevalue("mistrealm_database_url") if request.param == "postgresql"
           else "sqlite+pysqlite:///:memory:")
    options = {} if request.param == "postgresql" else {
        "connect_args": {"check_same_thread": False}, "poolclass": StaticPool}
    engine = create_engine(url, **options)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory)
    repo.bootstrap_primary_group("https://www.aikda.com/chat?c=source", NOW)
    source = repo.resolve_enabled_group_chat("source")
    target = repo.create_group_chat("信息公示群", "https://www.aikda.com/chat?c=target",
                                   True, True, True, True, NOW)
    repo.create_user("player", "测试员工", NOW, 100)

    class Feed:
        def quotes(self, symbols, now):
            return {symbol: {"price": "20", "previous_close": "19", "time": now.isoformat(),
                             "volume": 100, "change": "5"} for symbol in symbols}

    handler = GroupCommandHandler(repo)
    handler._stock_feed = Feed()
    service = CoreService(repo, handler)
    client = TestClient(create_app(repo, "query-test-token", clock=lambda: NOW))
    yield repo, factory, service, source, target, client
    engine.dispose()


def receive(routing, content, *, identifier=None, **kwargs):
    _, factory, service, _, _, _ = routing
    message = InboundMessage(identifier or uuid4().hex, "player", content, NOW,
                             chatroom_id="source", **kwargs)
    result = service.receive_inbound(message)
    with factory() as session:
        rows = list(session.scalars(select(OutboundRecord).where(
            OutboundRecord.inbound_message_id == result.message_id).order_by(OutboundRecord.reply_index)))
    return message, result, rows


@pytest.mark.parametrize("command", QUERY_PUSH_LABELS)
def test_cross_group_content_receipt_metadata_and_duplicate_message(routing, command):
    repo, factory, service, source, target, _ = routing
    set_query_push_groups(repo, command, [target.id, target.id])
    message, _, rows = receive(routing, command)
    remote = [row for row in rows if row.destination_chatroom_id == "target"]
    receipts = [row for row in rows if row.destination_chatroom_id == "source"]
    assert remote and all(row.group_chat_id == target.id for row in remote)
    assert all(row.reference_message_id is None for row in remote)
    assert len(receipts) == 1
    assert receipts[0].group_chat_id == source.id
    assert receipts[0].text == f"{QUERY_PUSH_LABELS[command]}已推送至「信息公示群」，请前往查看。"
    assert service.receive_inbound(message).inserted is False
    with factory() as session:
        assert len(list(session.scalars(select(OutboundRecord)))) == len(rows)


@pytest.mark.parametrize("command", QUERY_PUSH_LABELS)
def test_empty_or_same_group_keeps_full_result_without_receipt(routing, command):
    repo, _, _, source, _, _ = routing
    for destinations in ([], [source.id]):
        set_query_push_groups(repo, command, destinations)
        _, _, rows = receive(routing, command)
        assert rows and all(row.destination_chatroom_id == "source" for row in rows)
        assert all("已推送至" not in row.text for row in rows)


@pytest.mark.parametrize("invalid", ["deleted_at", "listening_enabled", "announcements_enabled", "chatroom_id"])
def test_unavailable_target_falls_back_to_source_with_full_result(routing, invalid):
    repo, factory, _, _, target, _ = routing
    set_query_push_groups(repo, "/部门", [target.id])
    with factory.begin() as session:
        row = session.get(GroupChatRecord, target.id)
        setattr(row, invalid, NOW if invalid == "deleted_at" else None if invalid == "chatroom_id" else False)
    _, _, rows = receive(routing, "/部门")
    text = "\n".join(row.text for row in rows)
    assert "推送群暂不可用" in text and "色色事业部" in text
    assert "已推送至" not in text
    assert all(row.destination_chatroom_id == "source" for row in rows)


def test_multiple_targets_and_command_settings_are_independent(routing):
    repo, factory, _, source, target, _ = routing
    set_query_push_groups(repo, "/部门", [source.id, target.id])
    _, _, rows = receive(routing, "/部门")
    assert len([row for row in rows if "已推送至" in row.text]) == 1
    assert any(row.group_chat_id == source.id and "色色事业部" in row.text for row in rows)
    assert any(row.group_chat_id == target.id and "色色事业部" in row.text for row in rows)
    _, _, rows = receive(routing, "/工位收益表")
    assert all(row.destination_chatroom_id == "source" for row in rows)


@pytest.mark.parametrize("content", ["/股市 持仓", "/我的持仓", "/股市 流水", "/股市 委托", "/股市 买入 001 1"])
def test_stock_personal_and_trade_replies_stay_at_source(routing, content):
    repo, _, _, _, target, _ = routing
    set_query_push_groups(repo, "/股市", [target.id])
    _, _, rows = receive(routing, content)
    assert rows and all(row.destination_chatroom_id == "source" for row in rows)
    assert all("已推送至" not in row.text for row in rows)


@pytest.mark.parametrize("content", ["/股市 涨 3", "/股市 行情 不存在", "/股市 战报 1999-01-01"])
def test_stock_errors_are_returned_to_source_without_success_receipt(routing, content):
    repo, _, _, _, target, _ = routing
    set_query_push_groups(repo, "/股市", [target.id])
    _, _, rows = receive(routing, content)
    assert rows and all(row.destination_chatroom_id == "source" for row in rows)
    assert all("已推送至" not in row.text for row in rows)


@pytest.mark.parametrize("content", ["/股市", "/股市 涨", "/股市 跌 10", "/股市 行情", "/股市 行情 001", "/股市 规则"])
def test_stock_public_queries_use_configured_target(routing, content):
    repo, _, _, _, target, _ = routing
    set_query_push_groups(repo, "/股市", [target.id])
    _, _, rows = receive(routing, content)
    assert any(row.destination_chatroom_id == "target" for row in rows)
    assert any(row.destination_chatroom_id == "source" and "已推送至" in row.text for row in rows)


def test_direct_queries_are_not_broadcast(routing):
    repo, factory, service, _, target, _ = routing
    set_query_push_groups(repo, "/股市", [target.id])
    result = service.receive_inbound(InboundMessage(
        "private-query", "player", "/股市", NOW, source_type="direct", chatroom_id="private-player"))
    with factory() as session:
        rows = list(session.scalars(select(OutboundRecord).where(OutboundRecord.inbound_message_id == result.message_id)))
    assert rows and all(row.delivery_kind == "direct" and row.destination_chatroom_id == "private-player" for row in rows)


def test_invalid_workstation_command_and_unregistered_headcount_stay_at_source(routing):
    repo, factory, service, _, target, _ = routing
    set_query_push_groups(repo, "/工位收益表", [target.id])
    _, _, rows = receive(routing, "/工位收益表 错误")
    assert all(row.destination_chatroom_id == "source" for row in rows)
    set_query_push_groups(repo, "/部门人数", [target.id])
    result = service.receive_inbound(InboundMessage("outsider", "outsider", "/部门人数", NOW, chatroom_id="source"))
    with factory() as session:
        rows = list(session.scalars(select(OutboundRecord).where(OutboundRecord.inbound_message_id == result.message_id)))
    assert rows and all(row.destination_chatroom_id == "source" for row in rows)


def test_core_configuration_auth_validation_and_round_trip(routing):
    repo, factory, _, _, target, client = routing
    path = "/internal/game/command-push-groups"
    body = {"command": "/部门", "push_group_ids": [str(target.id), str(target.id)]}
    assert client.patch(path, json=body).status_code == 401
    headers = {"X-Core-Token": "query-test-token"}
    response = client.patch(path, headers=headers, json=body)
    assert response.status_code == 200 and response.json()["push_group_ids"] == [str(target.id)]
    commands = client.get("/internal/game/commands", headers=headers).json()
    command = next(row for row in commands if row["command"] == "/部门")
    assert command["push_routing_supported"] and command["push_group_ids"] == [str(target.id)]
    for invalid in [dict(body, command="/余额"), dict(body, push_group_ids=["invalid"]),
                    dict(body, push_group_ids=[str(uuid4())]), dict(body, push_group_ids="all")]:
        assert client.patch(path, headers=headers, json=invalid).status_code == 422
    with factory.begin() as session:
        session.get(GroupChatRecord, target.id).announcements_enabled = False
    assert client.patch(path, headers=headers, json=body).status_code == 422
    assert client.patch(path, headers=headers, json={**body, "push_group_ids": []}).status_code == 200
