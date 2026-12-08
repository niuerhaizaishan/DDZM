from copy import deepcopy
from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from dzmm_bot.core.app import create_app
from dzmm_bot.core.commands import GroupCommandHandler
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import (
    BEIJING, PRIMARY_GROUP_CHAT_ID, Base, ItemRecord, OutboundRecord,
    ShopItemUseRecord, StockExchangeRecord, UserItemRecord, InboundRecord, CommandDefinitionRecord,
)
from dzmm_bot.core.service import CoreService
from dzmm_bot.core.stock_naming import CARD_KEY, CARD_DESCRIPTION, LEGACY_CARD_DESCRIPTIONS
from dzmm_bot.runtime.contracts import InboundMessage


NOW = datetime(2026, 11, 21, 10, tzinfo=BEIJING)


@pytest.fixture
def naming():
    engine = create_engine("sqlite+pysqlite:///:memory:",
                          connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory)
    repo.bootstrap_primary_group("https://www.dzmm.ai/chat?c=stock", NOW)
    settings = repo.get_stock_settings()
    settings.pop("pool_balance")
    repo.set_stock_settings({**settings, "enabled": True, "group_ids": [str(PRIMARY_GROUP_CHAT_ID)]})
    return repo, factory


def transport(repo, factory):
    service = CoreService(repo, GroupCommandHandler(repo))

    def send(text, platform_id="employee", message_id=None, *, now=NOW, room="stock", source_type="group"):
        message = InboundMessage(message_id or str(uuid4()), platform_id, text, now,
                                 source_type=source_type, chatroom_id=room)
        result = service.receive_inbound(message)
        with factory() as session:
            replies = session.scalars(
                select(OutboundRecord.text).where(OutboundRecord.inbound_message_id == result.message_id)
                .order_by(OutboundRecord.reply_index)
            )
            return "\n".join(replies)

    return send


def buy_card(repo, send, name="小明", platform_id="employee"):
    employee, _ = repo.create_user(platform_id, name, NOW, 500)
    send("/购买 003", platform_id)
    return employee


def card_count(factory, employee):
    with factory() as session:
        card = session.scalar(select(ItemRecord).where(ItemRecord.system_key == CARD_KEY))
        bag = session.scalar(select(UserItemRecord).where(UserItemRecord.user_id == employee.id,
                                                         UserItemRecord.item_id == card.id))
        return bag.quantity if bag else 0


def test_one_command_names_stock_and_spends_one_card_with_replay(naming):
    repo, factory = naming
    send = transport(repo, factory)
    employee = buy_card(repo, send)
    send("/购买 003")
    result = send("/股票冠名 005 猫猫科技 独家纪念章", message_id="one-step-name")
    assert "冠名成功｜005 猫猫科技" in result
    assert "专属收藏品：独家纪念章" in result
    assert "已消耗1张" in result
    assert card_count(factory, employee) == 1
    assert send("/股票冠名 005 猫猫科技 独家纪念章", message_id="one-step-name") == result
    assert repo.stock_naming_command("employee", "005 猫猫科技 独家纪念章", PRIMARY_GROUP_CHAT_ID,
                                    NOW, "one-step-name") == result
    restarted = CoreRepository(factory)
    assert restarted.stock_naming_command("employee", "006 其他名称 其他收藏品", PRIMARY_GROUP_CHAT_ID,
                                         NOW, "one-step-name") == result
    assert card_count(factory, employee) == 1
    profile = repo.stock_naming_admin()["profiles"][4]
    assert (profile["name"], profile["gift"], profile["description"]) == ("猫猫科技", "独家纪念章", "")
    assert profile["owner_user_id"] == str(employee.id)
    with factory() as session:
        receipt = session.scalars(select(ShopItemUseRecord)).one()
        inbound = session.get(InboundRecord, receipt.inbound_message_id)
        assert inbound.platform_message_id == "one-step-name"
        assert receipt.result["stock_code"] == "005"
        assert "naming_drafts" not in session.get(StockExchangeRecord, 1).state
    assert "冠名成功｜040 新股名" in send("/股票冠名 040 新股名 新收藏品")
    assert card_count(factory, employee) == 0
    assert "已购买" in send("/购买 003")
    assert "冠名成功｜006 第三支" in send("/股票冠名 006 第三支 第三份收藏品")
    owned = {p["code"] for p in repo.stock_naming_admin()["profiles"] if p["owner_user_id"] == str(employee.id)}
    assert owned == {"005", "006", "040"}
    assert card_count(factory, employee) == 0


def test_number_without_padding_and_collection_with_spaces(naming):
    repo, factory = naming
    send = transport(repo, factory)
    employee = buy_card(repo, send)
    assert "冠名成功｜005 猫猫科技" in send("/股票冠名 5 猫猫科技 独家 纪念章")
    assert repo.stock_naming_admin()["profiles"][4]["gift"] == "独家 纪念章"
    assert card_count(factory, employee) == 0


def test_collectible_command_edits_only_owned_stocks_and_updates_holder_inventory(naming):
    from dzmm_bot.core.stock_catalog import DEFAULT_SYMBOLS
    from dzmm_bot.core.stock_shareholders import shareholder_collectibles

    repo, factory = naming
    send = transport(repo, factory)
    owner = buy_card(repo, send)
    shareholder, _ = repo.create_user("holder", "股东", NOW, 500)
    assert "冠名成功" in send("/股票冠名 005 猫猫科技 首发纪念章")
    with factory.begin() as session:
        row = session.get(StockExchangeRecord, 1)
        state = deepcopy(row.state)
        state["positions"]["holder-position"] = {
            "user": str(shareholder.id), "symbol": DEFAULT_SYMBOLS[4],
            "date": NOW.date().isoformat(), "shares": "1",
        }
        row.state = state
    assert "只有股票冠名者" in send("/定义股东收藏品 股东自改", "holder")
    assert "已设为「星光 纪念章」" in send("/定义股东收藏品 星光 纪念章")
    assert "已购买" in send("/购买 003")
    assert "冠名成功" in send("/股票冠名 006 小熊科技 小熊徽章")
    assert "005 猫猫科技、006 小熊科技" in send("/定义股东收藏品 未指定股票")
    assert "请选择你冠名的股票" in send("/定义股东收藏品 001 其他股票")
    assert "群内" in send("/定义股东收藏品 005 私聊修改", room="private-room", source_type="direct")
    assert "已设为「夜空纪念章」" in send("/定义股东收藏品 005 夜空纪念章")
    with factory() as session:
        state = session.get(StockExchangeRecord, 1).state
        assert shareholder_collectibles(state, shareholder.id) == ["夜空纪念章｜005 猫猫科技 · 最大股东"]
        assert not shareholder_collectibles(state, owner.id)
    assert repo.stock_naming_admin()["profiles"][5]["gift"] == "小熊徽章"


def test_help_and_using_card_only_show_the_direct_command(naming):
    repo, factory = naming
    send = transport(repo, factory)
    employee = buy_card(repo, send)
    for command in ("/使用 003", "/股票冠名", "/股票冠名 确认"):
        result = send(command)
        assert "/股票冠名 编号 名称 收藏品" in result
        assert "冠名预览" not in result and "5分钟" not in result
    assert card_count(factory, employee) == 1
    with factory() as session:
        state = session.get(StockExchangeRecord, 1).state
        assert "naming_drafts" not in state and not state.get("naming_applications")
        assert not session.scalars(select(ShopItemUseRecord)).all()


@pytest.mark.parametrize("description", [*LEGACY_CARD_DESCRIPTIONS, "管理员自定义说明"])
def test_card_instructions_refresh_old_defaults_and_preserve_custom_text(naming, description):
    repo, factory = naming
    repo.list_active_items()
    with factory.begin() as session:
        card = session.scalar(select(ItemRecord).where(ItemRecord.system_key == CARD_KEY))
        card.description = description
        version = card.configuration_version
    for _ in range(2):
        repo.list_active_items()
    with factory() as session:
        card = session.scalar(select(ItemRecord).where(ItemRecord.system_key == CARD_KEY))
        migrated = description in LEGACY_CARD_DESCRIPTIONS
        assert card.description == (CARD_DESCRIPTION if migrated else description)
        assert card.configuration_version == version + int(migrated)


def test_command_help_updates_legacy_default_and_preserves_disabled_switch(naming):
    repo, factory = naming
    send = transport(repo, factory)
    employee = buy_card(repo, send)
    with factory.begin() as session:
        command = session.get(CommandDefinitionRecord, "/股票冠名")
        command.syntax = "/股票冠名 股名"
        command.description = "使用商品003后填写股名，确认即生效并扣卡"
        command.enabled = False
    repo.ensure_command_definitions()
    with factory() as session:
        command = session.get(CommandDefinitionRecord, "/股票冠名")
        assert command.syntax == "/股票冠名 编号 名称 收藏品"
        assert command.description == "一次提交股名与收藏品，成功后消耗1张冠名卡"
        assert command.enabled is False
    assert send("/股票冠名 005 猫猫科技 独家纪念章") == ""
    assert card_count(factory, employee) == 1
    with factory.begin() as session:
        command = session.get(CommandDefinitionRecord, "/股票冠名")
        command.enabled = True
        command.description = "管理员自定义说明"
    repo.ensure_command_definitions()
    with factory() as session:
        assert session.get(CommandDefinitionRecord, "/股票冠名").description == "管理员自定义说明"
    assert "/股票冠名 005 股名 收藏品" in send("/帮助 股市")


@pytest.mark.parametrize("arguments", [
    "", "005 猫猫科技", "0 猫猫科技 收藏品", "999 猫猫科技 收藏品", "0005 猫猫科技 收藏品",
    "００５ 猫猫科技 收藏品", "001 猫猫科技 收藏品", "005 待冠名 收藏品", "005 未冠名 收藏品",
    "005 abcdefgh 收藏品", "005 猫猫科技 " + "x" * 33, "005 猫猫科技\n收藏品",
])
def test_invalid_command_preserves_card_and_name(naming, arguments):
    repo, factory = naming
    send = transport(repo, factory)
    employee = buy_card(repo, send)
    result = send("/股票冠名 " + arguments)
    assert "冠名成功" not in result
    assert card_count(factory, employee) == 1
    assert repo.stock_naming_admin()["available_count"] == 36
    with factory() as session:
        assert not session.scalars(select(ShopItemUseRecord)).all()


def test_missing_card_group_and_paused_market_cannot_name(naming):
    repo, factory = naming
    send = transport(repo, factory)
    employee, _ = repo.create_user("employee", "小明", NOW, 500)
    assert "没有股票冠名卡" in send("/股票冠名 005 猫猫科技 收藏品")
    send("/购买 003")
    repo.create_group_chat("其他群", "https://www.dzmm.ai/chat?c=other-stock", True, True, False, False, NOW)
    assert "开放股市" in send("/股票冠名 005 猫猫科技 收藏品", room="other-stock")
    assert "群内" in send("/股票冠名 005 猫猫科技 收藏品", room="direct-stock", source_type="direct")
    settings = repo.get_stock_settings()
    settings.pop("pool_balance")
    repo.set_stock_settings({**settings, "enabled": False})
    assert "已暂停" in send("/股票冠名 005 猫猫科技 收藏品")
    assert card_count(factory, employee) == 1
    assert repo.stock_naming_admin()["available_count"] == 36


def test_slot_and_name_conflicts_preserve_second_players_card(naming):
    repo, factory = naming
    send = transport(repo, factory)
    first = buy_card(repo, send)
    second = buy_card(repo, send, "小王", "other")
    assert "冠名成功" in send("/股票冠名 005 Cat 独家纪念章")
    assert "已冠名" in send("/股票冠名 005 Dog 独家纪念章", "other")
    assert "股名已被使用" in send("/股票冠名 006 cat 独家纪念章", "other")
    assert card_count(factory, second) == 1
    assert "冠名成功" in send("/股票冠名 006 Dog 独家纪念章", "other")
    assert card_count(factory, first) == card_count(factory, second) == 0


def test_failed_transaction_rolls_back_card_consumption(naming, monkeypatch):
    from dzmm_bot.core import stock_naming
    repo, factory = naming
    send = transport(repo, factory)
    employee = buy_card(repo, send)

    def fail_after_inventory_flush(item):
        repo._active_session.get().flush()
        raise RuntimeError("simulated receipt failure")

    monkeypatch.setattr(stock_naming, "item_effect_snapshot", fail_after_inventory_flush)
    with pytest.raises(RuntimeError, match="simulated receipt failure"):
        send("/股票冠名 005 猫猫科技 独家纪念章")
    assert card_count(factory, employee) == 1
    assert repo.stock_naming_admin()["profiles"][4]["name"] == "未冠名"
    with factory() as session:
        assert not session.scalars(select(ShopItemUseRecord)).all()


def test_legacy_drafts_are_cancelled_without_spending_cards_or_changing_completed_names(naming):
    repo, factory = naming
    send = transport(repo, factory)
    employee = buy_card(repo, send)
    other, _ = repo.create_user("other", "老股东", NOW, 500)
    with factory.begin() as session:
        row = session.get(StockExchangeRecord, 1)
        state = deepcopy(row.state)
        state["naming_drafts"] = {str(employee.id): {"step": "name", "code": "005"}}
        state["naming_applications"] = {
            "old-pending": {"id": "old-pending", "owner_user_id": str(employee.id), "status": "pending",
                "code": "005", "name": "旧草稿", "gift": "旧收藏品", "description": "",
                "owner_name": employee.display_name, "submitted_at": NOW.isoformat(), "sequence": 0},
            "old-completed": {"id": "old-completed", "owner_user_id": str(other.id), "status": "completed",
                "code": "006", "name": "历史股份", "gift": "旧纪念章", "description": "原说明",
                "owner_name": other.display_name, "submitted_at": NOW.isoformat(), "sequence": 1},
        }
        state.setdefault("stock_profiles", {})["006"] = {"name": "历史股份", "gift": "旧纪念章",
            "description": "原说明", "owner_user_id": str(other.id), "owner_name": other.display_name}
        row.state = state
    info = repo.stock_naming_admin()
    assert next(app for app in info["applications"] if app["id"] == "old-pending")["status"] == "cancelled"
    assert next(app for app in info["applications"] if app["id"] == "old-completed")["status"] == "completed"
    assert (info["profiles"][5]["name"], info["profiles"][5]["description"]) == ("历史股份", "原说明")
    assert card_count(factory, employee) == 1
    assert "冠名成功" in send("/股票冠名 005 新股份 新纪念章")
    with factory() as session:
        assert "naming_drafts" not in session.get(StockExchangeRecord, 1).state
        assert len(session.scalars(select(ShopItemUseRecord)).all()) == 1


def test_legacy_item_at_003_keeps_inventory(naming):
    repo, factory = naming
    employee, _ = repo.create_user("employee", "小明", NOW, 500)
    old_id = uuid4()
    with factory.begin() as session:
        session.add(ItemRecord(id=old_id, public_number=3, name="旧道具", description="旧道具", price=3, stock=1))
        session.add(UserItemRecord(user_id=employee.id, item_id=old_id, quantity=2, created_at=NOW))
    items = repo.list_active_items()
    assert next(item for item in items if item.public_number == 3).id == old_id
    card = next(item for item in items if item.system_key == CARD_KEY)
    assert card.public_number > 3
    preserved = next(item for item in items if item.id == old_id)
    assert (preserved.name, preserved.price, preserved.stock) == ("旧道具", 3, 1)
    assert [(item.public_number, item.quantity) for item in repo.list_user_shop_items(employee.id)] == [
        (3, 2),
    ]
    send = transport(repo, factory)
    assert f"/购买 {card.public_number}" in send("/股票冠名 005 我的股份 我的收藏")
    assert "已购买" in send(f"/购买 {card.public_number}")
    inventory = send("/我的物品")
    assert "#3 旧道具 × 2" in inventory
    assert f"#{card.public_number:03d} {card.name} × 1" in inventory
    assert "用法：/股票冠名" in send(f"/使用 {card.public_number}")
    assert "冠名成功" in send("/股票冠名 005 我的股份 我的收藏")


def test_null_owner_clears_founder_binding_and_survives_refresh(naming):
    repo, factory = naming
    founder, _ = repo.create_user("founder", "彻", NOW, 500)
    original = repo.stock_naming_admin()["profiles"][0]
    assert original["owner_user_id"] == str(founder.id)
    client = TestClient(create_app(repo, "core-test", clock=lambda: NOW))
    headers = {"X-Core-Token": "core-test"}
    response = client.patch("/internal/stocks/naming/profiles/001", headers=headers, json={
        "name": original["name"], "gift": original["gift"], "description": original["description"],
        "owner_user_id": None,
    })
    assert response.status_code == 200, response.text
    cleared = response.json()
    assert cleared["owner_user_id"] is None and cleared["owner_name"] == ""
    assert all(cleared[key] == original[key] for key in ("name", "gift", "description"))
    for _ in range(2):
        profile = client.get("/internal/stocks/naming", headers=headers).json()["profiles"][0]
        assert profile["owner_user_id"] is None and profile["owner_name"] == ""
    restarted = CoreRepository(factory)
    assert restarted.stock_naming_admin()["profiles"][0]["owner_user_id"] is None
    replacement, _ = repo.create_user("replacement", "接任员工", NOW, 500)
    rebound = repo.edit_stock_naming("001", original["gift"], original["description"],
        str(replacement.id), "test", NOW, name=original["name"])
    assert rebound["owner_user_id"] == str(replacement.id)
    assert restarted.stock_naming_admin()["profiles"][0]["owner_user_id"] == str(replacement.id)


def test_omitted_owner_does_not_clear_binding_when_editing_other_fields(naming):
    repo, _ = naming
    founder, _ = repo.create_user("founder", "彻", NOW, 500)
    original = repo.stock_naming_admin()["profiles"][0]
    client = TestClient(create_app(repo, "core-test", clock=lambda: NOW))
    result = client.patch("/internal/stocks/naming/profiles/001", headers={"X-Core-Token": "core-test"}, json={
        "name": original["name"], "gift": "新纪念章", "description": "新介绍",
    })
    assert result.status_code == 200, result.text
    assert result.json()["owner_user_id"] == str(founder.id)
    assert result.json()["gift"] == "新纪念章"
