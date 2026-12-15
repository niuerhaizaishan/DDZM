from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import StockExchangeRecord, Base, BEIJING, BalanceTransactionRecord, GroupChatRecord, UserRecord
from dzmm_bot.core.stocks import StockSettings, parse_quotes, tradable
from dzmm_bot.core.stock_catalog import DEFAULT_SYMBOLS


ACTIVE_SYMBOL = DEFAULT_SYMBOLS[0]


@pytest.fixture
def pilot():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    now = datetime(2026, 11, 11, 10, 0, tzinfo=BEIJING)
    uid, gid = uuid4(), uuid4()
    with factory.begin() as session:
        session.add(GroupChatRecord(id=gid, name="试点", chatroom_id="group-1", listening_enabled=True, games_enabled=True, random_events_enabled=False, announcements_enabled=True, created_at=now, updated_at=now))
        session.add(UserRecord(id=uid, platform_id="player", display_name="小明", employee_number=1, balance=500, joined_at=now))
    repo = CoreRepository(factory)
    config = StockSettings(volatility_multiplier=1, enabled=True, group_ids=[gid], report_group_ids=[gid], employee_ids=[uid]).model_dump(mode="json")
    with factory.begin() as session:
        session.add(StockExchangeRecord(id=1, settings=config, state={"pool": 0, "orders": {}, "positions": {}, "reports": {}}))
    repo.set_stock_settings(config)
    repo.fund_stock_pool(2000, "initial", now)
    return repo, factory, now, uid, gid


def quote(now, price="20"):
    return {ACTIVE_SYMBOL: {"name": "测试股票", "price": price, "previous": "20", "time": now.isoformat(), "volume": 100, "change": "0"}}


def test_weekly_returns_skip_values_older_than_known_closing_sessions():
    from datetime import date
    from dzmm_bot.core.stocks import weekly_stock_performance

    state = {
        "positions": {
            "carried": {"user": "carried", "date": "2026-11-17"},
            "new": {"user": "new", "date": "2026-11-24"},
        },
        "orders": {"buy": {"user": "new", "action": "买入", "paid": -40, "done": "2026-11-24"}},
        "reports": {
            "2026-11-17": {"values": {"carried": 100}},
            "2026-11-27": {"values": {"carried": 140, "new": 45}},
        },
        "stock_close_holders": {
            "2026-11-20": {ACTIVE_SYMBOL: "carried"},
            "2026-11-27": {ACTIVE_SYMBOL: "new"},
        },
    }
    week = (date(2026, 11, 23), date(2026, 11, 30))
    assert weekly_stock_performance(state, *week) == ({"new": 5}, {"new": 1})
    state["stock_close_holders"]["2026-11-27"] = {ACTIVE_SYMBOL: "carried"}
    state["reports"]["2026-11-26"] = state["reports"].pop("2026-11-27")
    assert weekly_stock_performance(state, *week) == ({}, {"carried": 1})


def buy(repo, now):
    reply = repo.stock_request("player", ["买入", "001", "40"], now, quote(now), direct=True, message_id="buy-1")
    return "buy:player:buy-1", reply


def test_pending_buy_freeze_cancel_execute_and_replay(pilot, monkeypatch):
    repo, factory, now, uid, gid = pilot
    closed = now.replace(hour=8)
    submit = lambda key: repo.stock_request("player", ["购买", "001", "40"], closed, {},
                                           group_id=gid, message_id=key)
    first = submit("pending-cancel")
    assert "预买入" in first
    assert submit("pending-cancel") == first
    with factory() as session:
        assert session.get(UserRecord, uid).balance == 460
    assert "1 笔" in repo.stock_request("player", ["取消", "全部"], closed, {}, group_id=gid)
    assert "0 笔" in repo.stock_request("player", ["取消"], closed, {}, group_id=gid)
    assert "已取消" in submit("pending-cancel")
    with factory() as session:
        assert session.get(UserRecord, uid).balance == 500
    submit("pending-execute")
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda *args: {})
    repo.run_stock_jobs(now)
    with factory() as session:
        assert session.get(UserRecord, uid).balance == 460
    assert len(repo_state(factory)["pending_orders"]) == 1
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda *args: quote(now, "25"))
    repo.run_stock_jobs(now)
    repo.run_stock_jobs(now)
    state = repo_state(factory)
    assert not state["pending_orders"]
    assert len(state["positions"]) == 1
    assert next(iter(state["positions"].values()))["price"] == "25"
    with factory() as session:
        assert session.get(UserRecord, uid).balance == 460
    assert "买入成功" in submit("pending-execute")
    assert len(repo_state(factory)["positions"]) == 1


def test_pending_sale_locks_stock_and_clears_after_t_plus_one(pilot, monkeypatch):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    closed = now.replace(hour=18)
    assert "预卖出" in repo.stock_request("player", ["清仓", "001"], closed, {}, group_id=gid, message_id="clear")
    assert "先取消" in repo.stock_request("player", ["出售", "001", "全部"], closed, {}, group_id=gid)
    tomorrow = now + timedelta(days=1)
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda *args: quote(tomorrow))
    repo.run_stock_jobs(tomorrow)
    state = repo_state(factory)
    assert not state["pending_orders"]
    assert all(p.get("sold") for p in state["positions"].values())
    with factory() as session:
        assert session.get(UserRecord, uid).balance == 498


def test_pending_orders_postgres_concurrent_submit_and_execute(mistrealm_database_url, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    engine = create_engine(mistrealm_database_url)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory)
    now = datetime(2026, 12, 11, 10, tzinfo=BEIJING)
    closed = now.replace(hour=8)
    group = repo.bootstrap_primary_group("https://example.com/chat?c=stock-test", now)
    user, _ = repo.create_user("pg-player", "测试员工", now, 500)
    repo.set_stock_settings(StockSettings(enabled=True, group_ids=[group.id]).model_dump(mode="json"))
    barrier = Barrier(2)
    def submit(_):
        barrier.wait()
        return repo.stock_request("pg-player", ["购入", "001", "40"], closed, {},
                                  group_id=group.id, message_id="concurrent-buy")
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(submit, range(2)))
    assert results[0] == results[1]
    with factory() as session:
        assert session.get(UserRecord, user.id).balance == 460
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda *args: quote(now))
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: repo.run_stock_jobs(now), range(2)))
    state = repo_state(factory)
    assert not state["pending_orders"]
    assert len(state["positions"]) == 1
    with factory() as session:
        assert session.get(UserRecord, user.id).balance == 460
    repo.stock_request("pg-player", ["买入", "001", "40"], closed, {},
                       group_id=group.id, message_id="cancel-race")
    barrier = Barrier(2)
    def compete(operation):
        barrier.wait()
        if operation == "cancel":
            repo.stock_request("pg-player", ["取消", "全部"], now, {}, group_id=group.id)
        else:
            repo.run_stock_jobs(now)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(compete, ["cancel", "execute"]))
    state = repo_state(factory)
    assert not state["pending_orders"]
    with factory() as session:
        assert session.get(UserRecord, user.id).balance + sum(
            position["amount"] for position in state["positions"].values()) == 500
    engine.dispose()


def test_clear_all_and_stock_synonyms_use_normal_settlement(pilot):
    repo, factory, now, uid, gid = pilot
    for index, action in enumerate(["购买", "购入", "买进", "加仓"]):
        assert "买入成功" in repo.stock_request("player", [action, "001", "10"], now, quote(now),
                                               group_id=gid, message_id=str(index))
    assert "当天买" in repo.stock_request("player", ["清仓"], now, quote(now), group_id=gid)
    tomorrow = now + timedelta(days=1)
    assert "卖出成功" in repo.stock_request("player", ["一键清仓"], tomorrow, quote(tomorrow),
                                           group_id=gid, message_id="clear-all")
    assert all(p.get("sold") for p in repo_state(factory)["positions"].values())


def test_wallet_t1_sale_and_replay(pilot):
    repo, factory, now, uid, gid = pilot
    _, reply = buy(repo, now)
    position = next(iter(repo_state(factory)["positions"]))
    assert "下个交易日" in repo.stock_request("player", ["卖出", position], now, quote(now), direct=True)
    tomorrow = now + timedelta(days=1)
    result = repo.stock_request("player", ["卖出", position], tomorrow, quote(tomorrow,"22"), direct=True, message_id="sale-1")
    assert "到账 42" in result
    assert repo.stock_request("player", ["卖出", position], tomorrow, {}, direct=True, message_id="sale-1") == result
    with factory() as session:
        assert session.get(UserRecord,uid).balance == 502
        assert len(list(session.scalars(select(BalanceTransactionRecord)))) == 2
    assert repo.get_stock_settings()["pool_balance"] == 1998


def test_buy_replay_and_removed_commands(pilot):
    repo, factory, now, uid, gid = pilot
    _, reply = buy(repo,now)
    assert repo.stock_request("player", ["买入","001","40"],now,quote(now),direct=True,message_id="buy-1") == reply
    assert "我的股市流水" in repo.stock_request("player",["流水"],now,{},direct=True)
    assert "帮助" in repo.stock_request("player",["确认","old"],now,{},direct=True)


def test_stale_and_invalid_quotes():
    now = datetime(2026, 11, 11, 10, 0, tzinfo=BEIJING)
    assert tradable(quote(now)[ACTIVE_SYMBOL], now, 15)
    assert not tradable(quote(now)[ACTIVE_SYMBOL], now + timedelta(seconds=16), 15)
    assert parse_quotes('v_sh600519="bad";') == {}
    with pytest.raises(ValueError):
        StockSettings(symbols=["sh000001"])


def test_report_archives_once_and_contains_private_profit(pilot, monkeypatch):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    close = now.replace(hour=15, minute=15)
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda self, symbols, timestamp: quote(close, "22"))
    repo.run_stock_jobs(close)
    repo.run_stock_jobs(close)
    report = repo.stock_request("player", ["战报"], close, {}, direct=True)
    assert "今日盈亏 +4" in report
    public = repo.stock_request("player", ["战报"], close, {}, group_id=gid)
    assert "1人买卖1笔，共40币" in public
    assert "全体玩家今日合计赚了 4" in public
    assert "🥇小明 +4币" in public
    assert "\n\n" not in public


def test_normal_command_entry(pilot, monkeypatch):
    from dzmm_bot.core.commands import GroupCommandHandler
    from dzmm_bot.core.schema import OutboundRecord
    from dzmm_bot.core.service import CoreService
    from dzmm_bot.runtime.contracts import InboundMessage

    repo, factory, now, _, _ = pilot
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda self, symbols, timestamp: quote(now))
    buy(repo, now)
    service = CoreService(repo, command_handler=GroupCommandHandler(repo))
    commands = ("/股市 行情 001", "/我的持仓", "/我的持股")
    for index, content in enumerate(commands):
        service.receive_inbound(InboundMessage(
            f"stock-direct-{index}", "player", content, now,
            source_type="direct", chatroom_id="stock-private",
        ))
    with factory() as session:
        replies = session.scalars(select(OutboundRecord.text)).all()
    assert len(replies) == len(commands)
    assert any("彻夜长硬（001）" in reply for reply in replies)
    assert sum("持仓" in reply for reply in replies) == 3


def test_group_buy_confirm_and_sell(pilot):
    repo, factory, now, uid, gid = pilot
    reply = repo.stock_request("player", ["买入", "001", "40"], now, quote(now), group_id=gid, message_id="group-buy")
    assert "花费 40" in reply
    position = next(iter(repo_state(factory)["positions"]))
    holdings = repo.stock_request("player", ["持仓"], now, quote(now), group_id=gid)
    assert position not in holdings
    assert "持仓编号" not in holdings
    tomorrow = now + timedelta(days=1)
    assert "到账 42" in repo.stock_request("player", ["卖出", "H" + position], tomorrow, quote(tomorrow, "22"), group_id=gid)


def test_sale_fee_rounding():
    from dzmm_bot.core.stocks import sale_settlement
    assert sale_settlement({"amount":50,"price":"20"},"22") == (55,2,53)
    assert sale_settlement({"amount":50,"price":"20"},"20") == (50,2,48)
    assert sale_settlement({"amount":50,"price":"20"},"22",sell_fee_percent=10) == (55,6,49)


def test_stock_help(pilot):
    from dzmm_bot.core.commands import GroupCommandHandler
    from dzmm_bot.runtime.contracts import InboundMessage
    repo, factory, now, uid, gid = pilot
    handler = GroupCommandHandler(repo)
    message = InboundMessage("help-stock", "player", "/帮助 股市", now, source_type="direct")
    result = handler.handle(message)
    assert "/股市 买入 001 20" in result
    assert "买入20币" in result
    assert "/股市 战报" not in result
    assert "📈 摸鱼股市\n" in result
    assert "/股市 流水" not in result
    assert "/股市 确认" not in result
    assert "3% 手续费" in result


def test_quote_list_uses_full_public_name():
    from dzmm_bot.core.stocks import quote_line

    now = datetime(2026, 11, 12, 10, 0, tzinfo=BEIJING)
    q = quote(now)[ACTIVE_SYMBOL]
    q["change"] = "-2.51"
    assert quote_line("002", "深V反弹", q) == "🟢深V反弹（002） · ¥20 · -2.51% ↓"
    q["change"] = "1.2"
    assert quote_line("001", "彻夜长硬", q) == "🔴彻夜长硬（001） · ¥20 · +1.20% ↑"


def test_ten_yuan_conversion_and_legacy():
    from dzmm_bot.core.stocks import proceeds
    assert proceeds({"shares":2,"yuan_per_coin":10},"72.39") == 14
    assert proceeds({"shares":2},"72.39") == 144
    assert proceeds({"amount":50,"price":"20"},"22") == 55


def test_amount_purchase_uses_exact_price_ratio():
    from dzmm_bot.core.stocks import proceeds
    p = {"purchase_mode":"amount", "amount":20,"price":"72.39","shares":"2.7628"}
    assert proceeds(p,"72.39") == 20
    assert proceeds(p,"79.629") == 22


def test_new_amount_position_uses_one_yuan_per_coin(pilot):
    from dzmm_bot.core.schema import StockExchangeRecord
    repo, factory, now, uid, gid = pilot
    _, reply = buy(repo, now)
    assert "花费 40 币" in reply
    with factory() as session:
        position = next(iter(session.get(StockExchangeRecord, 1).state["positions"].values()))
        assert position["yuan_per_coin"] == 1
        assert position["amount"] == 40


def test_holdings_summary(pilot):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    result = repo.stock_request("player", ["持仓"], now, quote(now, "22"), direct=True)
    assert "小明，你的摸鱼持仓如下：" in result
    assert "-总持仓: 44.00摸鱼币" in result
    assert "-持仓盈亏: +4.00摸鱼币（+10.00%）" in result
    assert "[1] 彻夜长硬（001）持股 2.0000 · 均价 ¥20.00 · 本金 40 · 现值 44.00（+10.00%）" in result
    missing = repo.stock_request("player", ["持仓"], now, {}, direct=True)
    assert "-总持仓: 待补齐" in missing


def test_frozen_pool_preserves_existing_positions_and_rejects_admin_reorder(pilot):
    repo, factory, now, uid, gid = pilot
    old_symbol = "sh600519"
    past = now - timedelta(days=1)
    with factory.begin() as session:
        row = session.get(StockExchangeRecord, 1)
        row.settings = {**row.settings, "symbols": [old_symbol]}
        state = {key: value for key, value in row.state.items() if key != "crowned_pool_version"}
        state["stock_codes"] = {old_symbol: "001"}
        state["positions"] = {"legacy": {
            "symbol": old_symbol, "user": str(uid), "amount": 40, "price": "20",
            "date": past.date().isoformat(), "name": "贵州茅台",
        }}
        row.state = state
    quotes = {**quote(now), old_symbol: {**quote(now, "22")[ACTIVE_SYMBOL], "name": "贵州茅台"}}
    assert "彻夜长硬（001）" in repo.stock_request("player", ["行情", "001"], now, quotes, direct=True)
    assert "贵州茅台（旧001）持股 2.0000 · 均价 ¥20.00 · 本金 40 · 现值 44.00" in repo.stock_request(
        "player", ["持仓"], now, quotes, direct=True
    )
    assert "未找到" not in repo.stock_request("player", ["行情", "旧001"], now, quotes, direct=True)
    assert "请选择股票池中的股票" in repo.stock_request(
        "player", ["买入", "旧001", "20"], now, quotes, direct=True
    )
    assert "到账 42" in repo.stock_request("player", ["卖出", "旧001", "全部"], now, quotes, direct=True)
    settings = repo.get_stock_settings()
    settings.pop("pool_balance")
    settings["symbols"] = list(reversed(DEFAULT_SYMBOLS))
    with pytest.raises(ValueError, match="编号已固定"):
        repo.set_stock_settings(settings)
    assert repo_state(factory)["stock_codes"][ACTIVE_SYMBOL] == "001"


def test_twenty_stock_pool_expands_without_changing_existing_records(pilot):
    from dzmm_bot.core.stock_catalog import ORIGINAL_CROWNED_SYMBOLS, PUBLIC_CODES

    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    restored_symbol = DEFAULT_SYMBOLS[-1]
    with factory.begin() as session:
        row = session.get(StockExchangeRecord, 1)
        row.settings = {**row.settings, "symbols": ORIGINAL_CROWNED_SYMBOLS,
                        "paused_symbols": [ORIGINAL_CROWNED_SYMBOLS[1]]}
        holdings = {**row.state["positions"], "restored": {
            "symbol": restored_symbol, "user": str(uid), "amount": 20, "price": "20",
            "date": now.date().isoformat(), "name": "历史持仓",
        }}
        profiles = {"005": {"name": "猫猫科技", "gift": "纪念章", "owner_user_id": str(uid)},
                    "006": {"name": "待冠名"}}
        orders = row.state["orders"]
        row.state = {**row.state, "crowned_pool_version": 1, "positions": holdings,
                     "stock_profiles": profiles, "stock_codes": {
                         **{s: PUBLIC_CODES[s] for s in ORIGINAL_CROWNED_SYMBOLS}, restored_symbol: "旧040",
                     }}

    for _ in range(2):
        settings = repo.get_stock_settings()
        state = repo_state(factory)
        assert settings["symbols"] == DEFAULT_SYMBOLS
        assert settings["paused_symbols"] == [ORIGINAL_CROWNED_SYMBOLS[1]]
        assert state["stock_codes"] == PUBLIC_CODES
        assert state["positions"] == holdings and state["orders"] == orders
        assert state["stock_profiles"] == profiles
    assert "未冠名（006）" in repo.stock_request("player", ["行情", "006"], now, {}, direct=True)
    quotes = {restored_symbol: quote(now)[ACTIVE_SYMBOL]}
    assert "未冠名（040）· 花费 20 币" in repo.stock_request(
        "player", ["买入", "040", "20"], now, quotes, direct=True, message_id="restored-buy",
    )


def test_unnamed_stock_can_trade_and_relabels_existing_holdings(pilot):
    repo, factory, now, uid, gid = pilot
    symbol = DEFAULT_SYMBOLS[4]
    quotes = {symbol: quote(now)[ACTIVE_SYMBOL]}
    receipt = repo.stock_request("player", ["买入", "005", "40"], now, quotes, group_id=gid, message_id="unnamed-buy")
    assert "未冠名（005）· 花费 40 币" in receipt
    with factory.begin() as session:
        row = session.get(StockExchangeRecord, 1)
        row.state = {**row.state, "stock_profiles": {**row.state.get("stock_profiles", {}), "005": {
            "name": "月下涨停", "owner_name": "小明", "owner_user_id": str(uid), "gift": "月亮纪念章",
        }}}
    reply = repo.stock_request("player", ["持仓"], now, quotes, group_id=gid)
    assert "月下涨停（005）持股 2.0000 · 均价 ¥20.00 · 本金 40" in reply
    assert repo.stock_request("player", ["买入", "005", "40"], now, {}, group_id=gid, message_id="unnamed-buy") == receipt
    tomorrow = now + timedelta(days=1)
    sale = repo.stock_request("player", ["卖出", "005", "全部"], tomorrow, {
        symbol: quote(tomorrow, "22")[ACTIVE_SYMBOL],
    }, group_id=gid)
    assert "月下涨停（005）· 卖出 44 币" in sale
    assert "到账 42 币" in sale


def test_partial_sale_and_holding_cap(pilot):
    repo, factory, now, uid, gid = pilot
    buy(repo,now)
    tomorrow=now+timedelta(days=1)
    result=repo.stock_request("player",["卖出","001","20"],tomorrow,quote(tomorrow),direct=True,message_id="partial")
    assert "到账 19" in result
    assert result == repo.stock_request("player",["卖出","001","20"],tomorrow,{},direct=True,message_id="partial")
    holdings=repo.stock_request("player",["持仓"],tomorrow,quote(tomorrow),direct=True)
    assert "本金 20" in holdings
    assert "持股 1.0000" in holdings
    assert "花费 181" in repo.stock_request("player",["买入","001","181"],tomorrow,quote(tomorrow),direct=True)
    assert "到账 19" in repo.stock_request("player",["卖出","001","全部"],tomorrow,quote(tomorrow),direct=True)


def test_holdings_preserve_fractional_profit(pilot):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    gain = repo.stock_request("player", ["持仓"], now, quote(now, "20.10"), direct=True)
    assert "总持仓: 40.20" in gain
    assert "持仓盈亏: +0.20" in gain
    assert "现值 40.20（+0.50%）" in gain
    loss = repo.stock_request("player", ["持仓"], now, quote(now, "19.90"), direct=True)
    assert "持仓盈亏: -0.20" in loss
    assert "现值 39.80（-0.50%）" in loss


def test_compact_market_display(pilot):
    repo, factory, now, uid, gid = pilot
    result = repo.stock_request("player", [], now, quote(now), direct=True)
    assert result.startswith("📈 第1/4页 · 查询11-11 10:00:00 · 摸鱼交易所\n大盘")
    assert "⚪彻夜长硬（001） · ¥20 · +0.00% ➖" in result
    assert "未冠名（005）行情待补齐" in result
    assert "板块" not in result


def test_scheduled_report_without_trades_and_no_duplicates(pilot, monkeypatch):
    repo, factory, now, uid, gid = pilot
    settings = repo.get_stock_settings()
    settings.pop("pool_balance")
    settings["report_enabled"] = True
    repo.set_stock_settings(settings)
    sent = []
    monkeypatch.setattr(repo, "enqueue_system_outbound", lambda text, **kwargs: (sent.append((text, kwargs)) or type("Outbound", (), {"id": uuid4()})()))
    monkeypatch.setattr(repo, "group_chat_destination", lambda group: "group-1")
    close = now.replace(hour=15, minute=15)
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda self, symbols, timestamp: quote(close))
    repo.run_stock_jobs(close - timedelta(minutes=1))
    assert not sent
    repo.run_stock_jobs(close)
    repo.run_stock_jobs(close + timedelta(minutes=1))
    assert len(sent) == 1
    assert "0人买卖0笔" in sent[0][0]
    assert sent[0][1]["group_chat_id"] == gid
    repo.run_stock_jobs(close + timedelta(days=3))
    assert len(sent) == 1  # Weekend or stale closing quotes never send.


def test_daily_buy_limit_and_total_principal_limit(pilot):
    from dzmm_bot.core.schema import StockExchangeRecord
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    assert "花费 160" in repo.stock_request("player", ["买入", "001", "160"], now, quote(now), direct=True)
    assert "今天还能买入 0" in repo.stock_request("player", ["买入", "001", "1"], now, quote(now), direct=True)
    tomorrow = now + timedelta(days=1)
    assert "花费 200" in repo.stock_request("player", ["买入", "001", "200"], tomorrow, quote(tomorrow), direct=True)
    repo.stock_request("player", ["卖出", "001", "全部"], tomorrow, quote(tomorrow), direct=True)
    assert "今天还能买入 0" in repo.stock_request("player", ["买入", "001", "1"], tomorrow, quote(tomorrow), direct=True)
    with factory.begin() as session:
        row = session.get(StockExchangeRecord, 1)
        state = dict(row.state)
        positions = dict(state["positions"])
        positions["cap"] = {"user": str(uid), "amount": 1801, "price": "20", "symbol": ACTIVE_SYMBOL, "name": "测试", "date": now.date().isoformat()}
        state["positions"] = positions
        row.state = state
    later = now + timedelta(days=2)
    assert "2000" in repo.stock_request("player", ["买入", "001", "200"], later, quote(later), direct=True)


def test_group_members_trade_without_employee_whitelist(pilot):
    repo, factory, now, uid, gid = pilot
    config = repo.get_stock_settings()
    config.pop("pool_balance")
    config["employee_ids"] = []
    repo.set_stock_settings(config)
    result = repo.stock_request("player", ["买入", "001", "20"], now, quote(now), group_id=gid)
    assert "花费 20" in result
    tomorrow = now + timedelta(days=1)
    assert "到账 19" in repo.stock_request("player", ["卖出", "001", "全部"], tomorrow, quote(tomorrow), group_id=gid)
    assert "尚未开放" in repo.stock_request("player", ["买入", "001", "20"], now, quote(now), group_id=uuid4())


def test_my_holdings_command(pilot, monkeypatch):
    from dzmm_bot.core.commands import GroupCommandHandler
    from dzmm_bot.runtime.contracts import InboundMessage
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda self, symbols, timestamp: quote(now))
    handler = GroupCommandHandler(repo)
    message = InboundMessage("holdings-message", "player", "/我的持仓", now, source_type="direct")
    assert "你的摸鱼持仓如下" in handler.handle(message)
    help_message = InboundMessage("holdings-help", "player", "/帮助 股市", now, source_type="direct")
    assert "/我的持仓" in handler.handle(help_message)


def repo_state(factory):
    with factory() as session:
        return session.get(StockExchangeRecord, 1).state


def test_rules_removed_and_holdings_wording(pilot):
    repo, factory, now, uid, gid = pilot
    assert "交易开放群" in repo.stock_request("player", ["规则"], now, {}, direct=True)
    buy(repo, now)
    result = repo.stock_request("player", ["持仓"], now, quote(now), direct=True)
    assert "现值" in result
    assert "估值" not in result


def test_ten_stock_pages_are_complete_in_group_messages_and_personal(pilot):
    import re
    from dzmm_bot.core.stocks import DEFAULT_SYMBOLS
    from dzmm_bot.core.schema import OutboundRecord
    from dzmm_bot.runtime.outbound import group_message_chunks
    repo, factory, now, uid, gid = pilot
    settings = repo.get_stock_settings(); settings.pop("pool_balance")
    settings["symbols"] = DEFAULT_SYMBOLS
    repo.set_stock_settings(settings)
    quotes = {symbol: dict(quote(now)[ACTIVE_SYMBOL]) for symbol in DEFAULT_SYMBOLS}
    first = repo.stock_request("player", [], now, quotes, direct=True)
    assert "大盘 · 沪深300：行情待补齐" in first
    assert "第1/4页 · 本页10支 · 共40支" in first
    assert first.splitlines()[2].startswith("⚪彻夜长硬（001）")
    assert first.startswith('📈 第1/4页 · 查询11-11 10:00:00 · 摸鱼交易所\n大盘')
    refreshed = repo.stock_request("player", [], now + timedelta(seconds=1), quotes, direct=True)
    assert refreshed.startswith('📈 第1/4页 · 查询11-11 10:00:01')
    assert refreshed.splitlines()[1:] == first.splitlines()[1:]
    assert "板块" not in first
    assert [name for name in ("彻夜长硬", "深V反弹", "紫薇盛开", "G点熔断") if name in first] == [
        "彻夜长硬", "深V反弹", "紫薇盛开", "G点熔断",
    ]
    assert first.count("未冠名（") == 6
    pages = int(re.search(r'第1/(\d+)页', first).group(1))
    second = repo.stock_request("player", ["下一页"], now, quotes, direct=True)
    assert f"第2/{pages}页" in second
    assert "本页10支" in second
    assert f"第1/{pages}页" in repo.stock_request("someone", [], now, quotes, direct=True)
    assert f"第1/{pages}页" in repo.stock_request("player", [], now, quotes, group_id=gid)
    assert f"第1/{pages}页" in repo.stock_request("player", ["上一页"], now, quotes, direct=True)
    found, messages = [], []
    production_repo = CoreRepository(factory)
    for page in range(1, pages + 1):
        message = repo.stock_request("player", [str(page)], now, quotes, direct=True)
        assert "本页10支" in message
        production_repo.enqueue_system_outbound(message, group_chat_id=gid, destination_chatroom_id="group-1")
        chunks = group_message_chunks(message)
        assert len(chunks) == 3
        assert message.count("持仓总额 ") == 10
        assert '\n'.join(chunks) == message
        assert all(group_message_chunks(chunk) == [chunk] for chunk in chunks)
        messages.extend(chunks)
        assert '板块' not in message
        found.extend(re.findall(r'（(\d{3})）', message))
    codes = repo_state(factory)['stock_codes']
    assert found == [codes[s] for s in DEFAULT_SYMBOLS]
    with factory() as session:
        assert [row.text for row in session.scalars(select(OutboundRecord).order_by(OutboundRecord.created_at))] == messages
    assert "最后一页" in repo.stock_request("player", ["下一页"], now, quotes, direct=True)
    assert f"共 {pages} 页" in repo.stock_request("player", ["0"], now, quotes, direct=True)


@pytest.mark.parametrize('missing', [False, True])
@pytest.mark.parametrize('total', [1, 10, 11, 20])
def test_stock_pagination_keeps_ten_stocks_with_long_or_missing_quotes(missing, total):
    import re
    from dzmm_bot.core.stocks import DEFAULT_SYMBOLS, stock_quote_pages
    now = datetime(2026, 11, 17, 10, 0, tzinfo=BEIJING)
    symbols = DEFAULT_SYMBOLS[:total]
    codes = {s: f'{i:03d}' for i, s in enumerate(symbols, 1)}
    quotes = {} if missing else {s:dict(quote(now, '9' * 150)[ACTIVE_SYMBOL]) for s in symbols}
    messages = stock_quote_pages(symbols, {'stock_codes': codes}, quotes, 2, ['行情', '大盘'], '11-17 10:00:00')
    assert len(messages) == (total + 9) // 10
    for page, message in enumerate(messages):
        count = min(10, total - page * 10)
        assert len(re.findall(r'（(\d{3})）', message)) == count
        assert f'本页{count}支 · 共{total}支' in message
    found = [code for message in messages for code in re.findall(r'（(\d{3})）', message)]
    assert found == list(codes.values())
    if missing:
        assert sum(message.count('行情待补齐') for message in messages) == total


def test_stock_list_shows_holding_summary_under_each_quote(pilot):
    repo, _, now, _, gid = pilot
    buy(repo, now)
    message = repo.stock_request("player", ["看盘"], now, quote(now, "20.1"), group_id=gid)
    lines = message.splitlines()
    first = next(i for i, line in enumerate(lines) if "（001）" in line)
    assert lines[first + 1] == "最大股东 小明 | 持仓人数 1人 | 持仓总额 40.20摸鱼币"
    assert "（002）" in lines[first + 2]
    assert lines[first + 3] == "最大股东 暂无 | 持仓人数 0人 | 持仓总额 0.00摸鱼币"
    missing = repo.stock_request("player", ["看盘"], now, {}, group_id=gid)
    assert "最大股东 小明 | 持仓人数 1人 | 持仓总额 待补齐" in missing


def test_admin_snapshot_and_paused_stock(pilot, monkeypatch):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda self, symbols, timestamp: quote(now, "20.1"))
    dashboard = repo.stock_admin_snapshot(now)
    assert dashboard["summary"]["trades"] == 1
    assert dashboard["summary"]["value"] == "40.2"
    assert dashboard["holdings"][0]["employee"] == "小明"
    settings = repo.get_stock_settings(); settings.pop("pool_balance")
    settings["paused_symbols"] = [ACTIVE_SYMBOL]
    repo.set_stock_settings(settings)
    assert "未开放" in repo.stock_request("player", ["买入", "001", "1"], now, quote(now), direct=True)
    tomorrow = now + timedelta(days=1)
    assert "卖出成功" in repo.stock_request("player", ["卖出", "001", "全部"], tomorrow, quote(tomorrow), direct=True)


def test_admin_report_send_deduplicates(pilot, monkeypatch):
    repo, factory, now, uid, gid = pilot
    close = now.replace(hour=15, minute=15)
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda self, symbols, timestamp: quote(close))
    repo.run_stock_jobs(close)
    monkeypatch.setattr(repo, "group_chat_destination", lambda group: "group-1")
    payload = {"day": now.date().isoformat(), "group": str(gid), "key": "admin-send"}
    first = repo.stock_admin_send_report(payload, close)
    assert first == repo.stock_admin_send_report(payload, close)
    with pytest.raises(ValueError, match="队列"):
        repo.stock_admin_send_report({**payload, "key": "again"}, close)


def set_multiplier(repo, multiplier):
    config = repo.get_stock_settings()
    config.pop("pool_balance")
    config["volatility_multiplier"] = multiplier
    return repo.set_stock_settings(config)


@pytest.mark.parametrize("invalid", [True, "2", -0.1, 10.01, float("inf"), float("nan"), None])
def test_volatility_multiplier_validation(invalid):
    with pytest.raises(ValueError):
        StockSettings(volatility_multiplier=invalid)


def test_old_settings_default_to_triple_volatility(pilot):
    repo, factory, now, uid, gid = pilot
    with factory.begin() as session:
        row = session.get(StockExchangeRecord, 1)
        row.settings = {key: value for key, value in row.settings.items() if key != "volatility_multiplier"}
    assert repo.get_stock_settings()["volatility_multiplier"] == 3
    assert set_multiplier(repo, 0)["volatility_multiplier"] == 0
    assert set_multiplier(repo, 10)["volatility_multiplier"] == 10


@pytest.mark.parametrize("price,multiplier,value", [
    ("22", 1, "44"), ("22", 2, "48"), ("18", 2, "32"),
    ("22", 0, "40"), ("18", 0.5, "38"), ("17", 10, "0"),
])
def test_multiplier_applies_only_to_profit(price, multiplier, value):
    from dzmm_bot.core.stocks import position_value, sale_settlement
    position = {"purchase_mode": "amount", "amount": 40, "price": "20", "shares": "2"}
    assert position_value(position, price, multiplier) == Decimal(value)
    gross, fee, paid = sale_settlement(position, price, multiplier)
    assert gross == int(value)
    assert paid == gross * 97 // 100
    assert fee + paid == gross


def test_multiplier_display_uses_raw_prices_and_adjusted_returns(pilot, monkeypatch):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    set_multiplier(repo, 2)
    quotes = quote(now, "21")
    quotes[ACTIVE_SYMBOL]["change"] = "5"
    quotes["sh000300"] = {**quotes[ACTIVE_SYMBOL], "name": "沪深300", "price": "4123.456", "change": "-1.25"}
    overview = repo.stock_request("player", [], now, quotes, direct=True)
    assert "大盘 · 沪深300：4123.46 点 · -1.25%" in overview
    market = repo.stock_request("player", ["行情", "001"], now, quotes, direct=True)
    assert "¥21 · +10.00%" in market
    holdings = repo.stock_request("player", ["持仓"], now, quotes, direct=True)
    assert "总持仓: 44.00" in holdings
    assert "持仓盈亏: +4.00摸鱼币（+10.00%）" in holdings
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda self, symbols, timestamp: quotes)
    dashboard = repo.stock_admin_snapshot(now)
    assert Decimal(dashboard["summary"]["value"]) == 44
    assert Decimal(dashboard["holdings"][0]["profit"]) == 4
    assert dashboard["stocks"][0]["price"] == "21"
    assert Decimal(dashboard["stocks"][0]["change"]) == 10
    assert dashboard["stocks"][0]["raw_change"] == "5"


@pytest.mark.parametrize("price,gross,paid", [("22", 48, 46), ("18", 32, 31)])
def test_multiplier_sell_wallet_pool_and_replay(pilot, price, gross, paid):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    set_multiplier(repo, 2)
    position = next(iter(repo_state(factory)["positions"]))
    tomorrow = now + timedelta(days=1)
    result = repo.stock_request("player", ["卖出", position], tomorrow, quote(tomorrow, price), direct=True, message_id="amplified")
    assert f"卖出 {gross} 币" in result
    assert f"到账 {paid} 币" in result
    set_multiplier(repo, 0)
    assert repo.stock_request("player", ["卖出", position], tomorrow, {}, direct=True, message_id="amplified") == result
    state = repo_state(factory)
    assert state["orders"]["sell:player:amplified"]["volatility_multiplier"] == 2
    assert state["pool"] == 2040 - paid
    with factory() as session:
        assert session.get(UserRecord, uid).balance == 460 + paid
        assert len(list(session.scalars(select(BalanceTransactionRecord)))) == 2


@pytest.mark.parametrize("multiplier,price", [(2, "22"), (2, "18"), (3, "21"), (0.5, "21.5"), (0, "22")])
def test_partial_sale_does_not_amplify_rounded_principal(pilot, multiplier, price):
    from dzmm_bot.core.stocks import position_value
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    set_multiplier(repo, multiplier)
    tomorrow = now + timedelta(days=1)
    position = next(iter(repo_state(factory)["positions"].values()))
    initial_value = position_value(position, price, multiplier)
    result = repo.stock_request("player", ["卖出", "001", "7"], tomorrow, quote(tomorrow, price), direct=True, message_id="partial-multiplier")
    assert "卖出 7 币" in result
    assert repo.stock_request("player", ["卖出", "001", "7"], tomorrow, {}, direct=True, message_id="partial-multiplier") == result
    remainder = next(iter(repo_state(factory)["positions"].values()))
    assert abs(position_value(remainder, price, multiplier) - (initial_value - 7)) < Decimal("1e-20")
    result = repo.stock_request("player", ["卖出", "001", "全部"], tomorrow, quote(tomorrow, price), direct=True, message_id="remainder")
    assert f"卖出 {int(initial_value - 7)} 币" in result
    state = repo_state(factory)
    assert all(p.get("sold") for p in state["positions"].values())
    sales = [o for o in state["orders"].values() if o["action"] == "卖出"]
    assert sum(o["amount"] for o in sales) == 40


def test_total_loss_can_be_closed_without_negative_settlement(pilot):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    set_multiplier(repo, 10)
    tomorrow = now + timedelta(days=1)
    result = repo.stock_request("player", ["卖出", "001", "全部"], tomorrow, quote(tomorrow, "17"), direct=True, message_id="total-loss")
    assert "卖出 0 币" in result
    assert "手续费 0 币，到账 0 币" in result
    assert all(p.get("sold") for p in repo_state(factory)["positions"].values())
    with factory() as session:
        assert session.get(UserRecord, uid).balance == 460
    assert repo.get_stock_settings()["pool_balance"] == 2040


def test_multiplier_report_uses_snapshot_and_keeps_benchmark_raw(pilot, monkeypatch):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    set_multiplier(repo, 2)
    close = now.replace(hour=15, minute=15)
    quotes = quote(close, "22")
    quotes[ACTIVE_SYMBOL]["change"] = "10"
    quotes["sh000300"] = {**quotes[ACTIVE_SYMBOL], "change": "1.5"}
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda self, symbols, timestamp: quotes)
    repo.run_stock_jobs(close)
    personal = repo.stock_request("player", ["战报"], close, {}, direct=True)
    public = repo.stock_request("player", ["战报"], close, {}, group_id=gid)
    assert "今日盈亏 +8" in personal
    assert "沪深300（大盘参考）· 1.5%" in public
    report = repo_state(factory)["reports"][now.date().isoformat()]
    assert report["volatility_multiplier"] == 2
    set_multiplier(repo, 0)
    repo.run_stock_jobs(close)
    assert repo.stock_request("player", ["战报"], close, {}, direct=True) == personal
    assert repo.stock_request("player", ["战报"], close, {}, group_id=gid) == public


def test_partial_sale_revalues_exact_remainder_after_price_and_multiplier_change(pilot):
    from dzmm_bot.core.stocks import position_value_fraction
    from fractions import Fraction
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    set_multiplier(repo, 2)
    tomorrow = now + timedelta(days=1)
    repo.stock_request("player", ["卖出", "001", "7"], tomorrow, quote(tomorrow, "22"), direct=True)
    remainder = next(iter(repo_state(factory)["positions"].values()))
    # 7/48 of the amplified holding was sold; 41/48 remains.
    assert position_value_fraction(remainder, "24", 3) == Fraction(64 * 41, 48)
    set_multiplier(repo, 3)
    result = repo.stock_request("player", ["卖出", "001", "全部"], tomorrow, quote(tomorrow, "24"), direct=True)
    assert "卖出 54 币" in result


def test_amount_sale_across_positions_uses_each_purchase_price(pilot):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    repo.stock_request("player", ["买入", "001", "40"], now, quote(now, "25"), direct=True, message_id="second-buy")
    set_multiplier(repo, 2)
    tomorrow = now + timedelta(days=1)
    # At 22, first lot is worth 48 and the second lot is worth 30.4.
    result = repo.stock_request("player", ["卖出", "001", "全部"], tomorrow, quote(tomorrow, "22"), direct=True)
    assert "卖出 78 币" in result
    assert "到账 75 币" in result
    state = repo_state(factory)
    assert all(p.get("sold") for p in state["positions"].values())
    assert state["pool"] == 2005


def test_amplified_sale_keeps_holdings_if_pool_is_insufficient(pilot):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    set_multiplier(repo, 2)
    with factory.begin() as session:
        row = session.get(StockExchangeRecord, 1)
        row.state = {**row.state, "pool": 40}
    before = repo_state(factory)
    tomorrow = now + timedelta(days=1)
    result = repo.stock_request("player", ["卖出", "001", "全部"], tomorrow, quote(tomorrow, "22"), direct=True)
    assert "结算资金暂不足" in result
    after = repo_state(factory)
    for key in ("pool", "positions", "orders"):
        assert after[key] == before[key]
    with factory() as session:
        assert session.get(UserRecord, uid).balance == 460


def test_legacy_partial_holding_recovers_unrounded_cost_basis():
    from dzmm_bot.core.stocks import position_value_fraction
    from fractions import Fraction
    old_partial = {"amount": 34, "price": "20", "remaining_shares": "1.65", "yuan_per_coin": 1}
    # The original 33-coin cost was rounded to 34 in legacy accounting.
    assert position_value_fraction(old_partial, "22", 2) == Fraction("39.6")


def test_zero_multiplier_displays_zero_profit_after_partial_sale(pilot, monkeypatch):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    set_multiplier(repo, 2)
    tomorrow = now + timedelta(days=1)
    repo.stock_request("player", ["卖出", "001", "7"], tomorrow, quote(tomorrow, "22"), direct=True)
    set_multiplier(repo, 0)
    result = repo.stock_request("player", ["持仓"], tomorrow, quote(tomorrow, "22"), direct=True)
    assert "持仓盈亏: +0.00摸鱼币（+0.00%）" in result
    assert "本金 34.17 · 现值 34.17（+0.00%）" in result
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda self, symbols, timestamp: quote(tomorrow, "22"))
    holding = repo.stock_admin_snapshot(tomorrow)["holdings"][0]
    assert Decimal(holding["profit"]) == 0
    assert holding["cost_basis"] == holding["value"]


def set_sell_fee(repo, rate):
    config = repo.get_stock_settings()
    config.pop("pool_balance")
    config["sell_fee_percent"] = rate
    return repo.set_stock_settings(config)


@pytest.mark.parametrize("invalid", [True, "3", -0.01, 100.01, float("inf"), float("nan"), None])
def test_sell_fee_validation(invalid):
    with pytest.raises(ValueError):
        StockSettings(sell_fee_percent=invalid)


def test_missing_sell_fee_defaults_to_three_percent(pilot):
    repo, factory, now, uid, gid = pilot
    with factory.begin() as session:
        row = session.get(StockExchangeRecord, 1)
        row.settings = {k: v for k, v in row.settings.items() if k != "sell_fee_percent"}
    assert repo.get_stock_settings()["sell_fee_percent"] == 3
    for rate in (0, 0.5, 100):
        assert set_sell_fee(repo, rate)["sell_fee_percent"] == rate


@pytest.mark.parametrize("gross,rate,fee,paid", [
    (55, 3, 2, 53), (55, 7.5, 5, 50), (250, 1.2, 3, 247),
    (1000, 0.1, 1, 999), (55, 0, 0, 55), (55, 100, 55, 0), (0, 3, 0, 0),
])
def test_configured_fee_rounds_net_once(gross, rate, fee, paid):
    from dzmm_bot.core.stocks import settle_gross
    assert settle_gross(gross, rate) == (gross, fee, paid)


@pytest.mark.parametrize("use_position_id", [False, True])
def test_new_fee_applies_to_existing_holding_and_replay_preserves_trade(pilot, use_position_id):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    set_multiplier(repo, 2)
    set_sell_fee(repo, 7.5)
    position = next(iter(repo_state(factory)["positions"]))
    args = ["卖出", "H" + position] if use_position_id else ["卖出", "001", "全部"]
    tomorrow = now + timedelta(days=1)
    result = repo.stock_request("player", args, tomorrow, quote(tomorrow, "21"), direct=True, message_id="fee-sale")
    assert "卖出 44 币" in result
    assert "手续费 4 币，到账 40 币（费率 7.5%" in result
    order = repo_state(factory)["orders"]["sell:player:fee-sale"]
    assert order["sell_fee_percent"] == 7.5
    assert repo.get_stock_settings()["pool_balance"] == 2000
    set_sell_fee(repo, 0)
    assert repo.stock_request("player", args, tomorrow, {}, direct=True, message_id="fee-sale") == result
    with factory() as session:
        assert session.get(UserRecord, uid).balance == 500
        assert len(list(session.scalars(select(BalanceTransactionRecord)))) == 2


def test_fee_change_between_partial_sales_does_not_charge_remaining_twice(pilot):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    tomorrow = now + timedelta(days=1)
    set_sell_fee(repo, 25)
    partial = repo.stock_request("player", ["卖出", "001", "20"], tomorrow, quote(tomorrow), direct=True, message_id="fee-partial")
    assert "手续费 5 币，到账 15 币" in partial
    set_sell_fee(repo, 0)
    rest = repo.stock_request("player", ["卖出", "001", "全部"], tomorrow, quote(tomorrow), direct=True, message_id="fee-rest")
    assert "手续费 0 币，到账 20 币（费率 0%" in rest
    state = repo_state(factory)
    assert state["orders"]["sell:player:fee-partial"]["sell_fee_percent"] == 25
    assert state["orders"]["sell:player:fee-rest"]["sell_fee_percent"] == 0
    assert state["pool"] == 2005
    with factory() as session:
        assert session.get(UserRecord, uid).balance == 495


def test_help_and_holdings_use_current_sell_fee(pilot):
    from dzmm_bot.core.commands import GroupCommandHandler
    from dzmm_bot.runtime.contracts import InboundMessage
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    set_sell_fee(repo, 12.5)
    handler = GroupCommandHandler(repo)
    message = InboundMessage("fee-help", "player", "/帮助 股市", now, source_type="direct")
    assert "卖出收取 12.5% 手续费" in handler.handle(message)
    assert "卖出收取 12.5% 手续费" in repo.stock_request("player", ["持仓"], now, quote(now), direct=True)


def test_fee_change_preserves_archived_report(pilot, monkeypatch):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    tomorrow = now + timedelta(days=1)
    repo.stock_request("player", ["卖出", "001", "全部"], tomorrow, quote(tomorrow, "22"), direct=True)
    close = tomorrow.replace(hour=15, minute=15)
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda self, symbols, timestamp: quote(close, "22"))
    repo.run_stock_jobs(close)
    report = repo.stock_request("player", ["战报"], close, {}, group_id=gid)
    assert "卖出手续费共2币" in report
    assert repo_state(factory)["reports"][close.date().isoformat()]["sell_fee_percent"] == 3
    set_sell_fee(repo, 30)
    repo.run_stock_jobs(close)
    assert repo.stock_request("player", ["战报"], close, {}, group_id=gid) == report



def test_holdings_merge_lots_using_share_weighted_price(pilot):
    from copy import deepcopy

    repo, factory, now, uid, gid = pilot
    buy(repo, now)  # 40 / 20 = 2 shares.
    tomorrow = now + timedelta(days=1)
    repo.stock_request("player", ["买入", "001", "60"], tomorrow, quote(tomorrow, "25"), direct=True)
    second_symbol = DEFAULT_SYMBOLS[1]
    quotes = {**quote(tomorrow, "25"), second_symbol: quote(tomorrow)[ACTIVE_SYMBOL]}
    repo.stock_request("player", ["买入", "002", "20"], tomorrow, quotes, direct=True)
    before = deepcopy(repo_state(factory)["positions"])

    result = repo.stock_request("player", ["持仓"], tomorrow, quotes, direct=True)
    assert result.count("（001）") == 1
    assert result.count("（002）") == 1
    # (20 * 2 + 25 * 2.4) / 4.4 = 22.727..., rather than 22.5.
    assert "持股 4.4000 · 均价 ¥22.73 · 本金 100 · 现值 110.00（+10.00%）" in result
    assert "-总持仓: 130.00摸鱼币" in result
    assert "-持仓盈亏: +10.00摸鱼币（+8.33%）" in result
    assert repo_state(factory)["positions"] == before
    missing = repo.stock_request("player", ["持仓"], tomorrow, {}, direct=True)
    assert missing.count("（001）") == 1
    assert "均价 ¥22.73 · 本金 100 · 现值 待补齐" in missing
    assert "-总持仓: 待补齐" in missing


def test_merged_holdings_recalculate_after_partial_sale_and_keep_t1(pilot):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    tomorrow = now + timedelta(days=1)
    repo.stock_request("player", ["买入", "001", "60"], tomorrow, quote(tomorrow, "25"), direct=True)
    result = repo.stock_request("player", ["卖出", "001", "20"], tomorrow, quote(tomorrow, "25"), direct=True)
    assert "卖出 20 币" in result
    holdings = repo.stock_request("player", ["持仓"], tomorrow, quote(tomorrow, "25"), direct=True)
    assert holdings.count("（001）") == 1
    assert "持股 3.6000 · 均价 ¥23.33 · 本金 84 · 现值 90.00（+7.14%）" in holdings
    # The merged display must not make today's shares available for sale.
    sold = repo.stock_request("player", ["卖出", "001", "全部"], tomorrow, quote(tomorrow, "25"), direct=True)
    assert "卖出 30 币" in sold
    remaining = repo.stock_request("player", ["持仓"], tomorrow, quote(tomorrow, "25"), direct=True)
    assert "持股 2.4000 · 均价 ¥25.00 · 本金 60 · 现值 60.00" in remaining
    state = repo_state(factory)
    assert len(state["positions"]) == 2
    assert sum(not p.get("sold") for p in state["positions"].values()) == 1


def test_merged_holdings_support_legacy_costs_and_per_lot_valuation(pilot):
    repo, factory, now, uid, gid = pilot
    set_multiplier(repo, 2)
    with factory.begin() as session:
        row = session.get(StockExchangeRecord, 1)
        common = {"user": str(uid), "symbol": ACTIVE_SYMBOL, "name": "测试股票", "date": now.date().isoformat()}
        row.state = {**row.state, "positions": {
            "low": {**common, "amount": 20, "price": "10"},
            "high": {**common, "amount": 80, "price": "40", "shares": "2"},
            "sold": {**common, "amount": 100, "price": "5", "sold": now.isoformat()},
            "other-user": {**common, "user": str(uuid4()), "amount": 200, "price": "5"},
        }}
    result = repo.stock_request("player", ["持仓"], now, quote(now), direct=True)
    # The high-cost lot has zero value at 2x volatility; sum each lot's value.
    assert result.count("（001）") == 1
    assert "持股 4.0000 · 均价 ¥25.00 · 本金 100 · 现值 60.00（-40.00%）" in result
    assert "-总持仓: 60.00摸鱼币" in result
    with factory.begin() as session:
        row = session.get(StockExchangeRecord, 1)
        row.state = {**row.state, "positions": {
            "old-partial": {**common, "amount": 34, "price": "20", "remaining_shares": "1.65", "yuan_per_coin": 1},
            "converted": {**common, "amount": 5, "price": "25", "shares": "2", "yuan_per_coin": 10},
        }}
    set_multiplier(repo, 1)
    result = repo.stock_request("player", ["持仓"], now, quote(now, "25"), direct=True)
    assert "持股 3.6500 · 均价 ¥22.74 · 本金 38 · 现值 46.25" in result



def test_query_any_group_but_money_and_naming_remain_restricted(pilot):
    repo,factory,now,uid,gid=pilot
    other=uuid4()
    for args in ([],["行情","001"],["持仓"],["流水"],["规则"]):
        assert "尚未开放" not in repo.stock_request("player",args,now,quote(now),group_id=other)
    before=repo.find_user("player").balance
    assert "尚未开放" in repo.stock_request("player",["买入","001","50"],now,quote(now),group_id=other)
    assert repo.find_user("player").balance==before
    assert "开放股市" in repo.stock_naming_command("player","005 测试股 纪念章",other,now)


def test_single_stock_stats_combine_users_and_exclude_sold_positions(pilot):
    repo,factory,now,uid,gid=pilot
    common={"symbol":ACTIVE_SYMBOL,"date":"2026-11-10","price":"20","amount":40,"user":str(uid)}
    with factory.begin() as session:
        row=session.get(StockExchangeRecord,1)
        row.state={**row.state,"positions":{"a":common,"b":{**common,"amount":20},"sold":{**common,"sold":True}}}
    result=repo.stock_request("player",["行情","001"],now,quote(now),group_id=gid)
    assert "当前总持仓：3.0000股 · 持仓人数：1人" in result
    assert "持仓本金：60币" in result and "当前最大股东：小明" in result
    assert "最大股东持仓：3.0000股" in result
    assert "行情更新：" not in result


def test_independent_push_groups_schedules_deduplicate_and_recover(pilot,monkeypatch):
    from dzmm_bot.core.schema import OutboundRecord
    repo,factory,now,uid,gid=pilot
    theater=uuid4()
    with factory.begin() as session:
        session.add(GroupChatRecord(id=theater,name="地下剧场",chatroom_id="theater",listening_enabled=True,
            announcements_enabled=True,games_enabled=True,random_events_enabled=False,created_at=now,updated_at=now))
    settings=repo.get_stock_settings();settings.pop("pool_balance")
    settings.update(group_ids=[],report_group_ids=[theater],report_enabled=True,quote_push_enabled=True,quote_push_times=["10:00","14:00"])
    repo.set_stock_settings(settings)
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes",lambda self,symbols,at:quote(at))
    repo.run_stock_jobs(now)
    repo.run_stock_jobs(now+timedelta(seconds=30))
    CoreRepository(factory).run_stock_jobs(now+timedelta(minutes=2))
    with factory() as session:
        messages=list(session.scalars(select(OutboundRecord).where(OutboundRecord.group_chat_id==theater)))
        push_count = len(messages)
        assert push_count > 1 and "股市定时播报" in messages[0].text
        full_message = "\n".join(message.text for message in messages)
        assert full_message.count("（") >= len(DEFAULT_SYMBOLS)
        assert "涨幅前三" not in full_message and "跌幅前三" not in full_message
        assert all(m.group_chat_id!=gid for m in messages)
    repo.run_stock_jobs(now.replace(hour=14,minute=6))
    with factory() as session:
        assert len(list(session.scalars(select(OutboundRecord))))==push_count
    repo.run_stock_jobs(now.replace(hour=15,minute=15))
    assert "股市战报" in repo.stock_request("player",["战报"],now.replace(hour=15,minute=16),{},group_id=gid)
    with factory() as session:
        text="\n".join(session.scalars(select(OutboundRecord.text).where(OutboundRecord.group_chat_id==theater)))
        assert "股市战报" in text
    # Explicit empty recipients disable delivery, independent of the trading groups.
    settings.update(report_group_ids=[],quote_push_times=["14:00"])
    repo.set_stock_settings(settings)
    repo.run_stock_jobs(now.replace(hour=14,minute=1))
    with factory() as session:
        assert len(list(session.scalars(select(OutboundRecord))))==push_count+1

def test_push_times_normalize_pasted_schedule_and_default():
    expected = ["09:30", "10:30", "11:20", "13:00", "14:00", "14:50"]
    assert StockSettings().quote_push_times == expected
    assert StockSettings(quote_push_times=["9:30，10:30", "11:20 13:00；14：00、14:50"]).quote_push_times == expected
    with pytest.raises(ValueError):
        StockSettings(quote_push_times=["9:30", "09:30"])

def test_stock_ranking_queries_use_adjusted_changes_and_keep_single_quote(pilot):
    import re
    repo, _, now, _, _ = pilot
    config = repo.get_stock_settings()
    config.pop("pool_balance")
    config["volatility_multiplier"] = 2
    repo.set_stock_settings(config)
    changes = [3, -2, 1, -5, 0, 4, -4, 2, -1, 5, -3, 6]
    quotes = {symbol: {**quote(now)[ACTIVE_SYMBOL], "change": str(change)}
              for symbol, change in zip(DEFAULT_SYMBOLS, changes)}
    codes = lambda text: re.findall(r"（(\d{3})）", text)
    high = repo.stock_request("player", ["涨"], now, quotes, direct=True)
    low = repo.stock_request("player", ["跌"], now, quotes, direct=True)
    assert codes(high) == ["012", "010", "006", "001", "008"]
    assert codes(low) == ["004", "007", "011", "002", "009"]
    assert "+12.00%" in high and "-10.00%" in low
    assert len(codes(repo.stock_request("player", ["涨", "10"], now, quotes, direct=True))) == 10
    combined = repo.stock_request("player", ["行情"], now, quotes, direct=True)
    assert codes(combined) == codes(high) + codes(low)
    assert "行情待补齐" in combined
    detail = repo.stock_request("player", ["行情", "001"], now, quotes, direct=True)
    assert "当前总持仓" in detail and codes(detail) == ["001"]
    assert "用法" in repo.stock_request("player", ["涨", "8"], now, quotes, direct=True)
    assert "暂无法查询" in repo.stock_request("player", ["跌"], now, {}, direct=True)
    sparse = repo.stock_request("player", ["涨"], now, quote(now), direct=True)
    assert codes(sparse) == ["001"]

@pytest.mark.parametrize("action", ["涨", "跌", "行情"])
def test_ranking_command_entry_fetches_quotes(pilot, monkeypatch, action):
    from dzmm_bot.core.commands import GroupCommandHandler
    from dzmm_bot.runtime.contracts import InboundMessage
    repo, _, now, _, _ = pilot
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda *args: quote(now))
    result = GroupCommandHandler(repo).handle(InboundMessage(
        "rank-entry-" + action, "player", "/股市 " + action, now,
        source_type="group", chatroom_id="group-1",
    ))
    assert "彻夜长硬（001）" in result
    assert "+0.00%" in result

def test_scheduled_quotes_cover_full_pool_and_round_holding_value(pilot, monkeypatch):
    import re
    from dzmm_bot.core.schema import OutboundRecord
    repo, factory, now, _, gid = pilot
    buy(repo, now)
    settings = repo.get_stock_settings()
    settings.pop("pool_balance")
    settings.update(quote_push_enabled=True, quote_push_times=["10:00"])
    repo.set_stock_settings(settings)
    quotes = {symbol: {**quote(now, "20.123456789")[ACTIVE_SYMBOL]} for symbol in DEFAULT_SYMBOLS}
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda *args: quotes)
    repo.run_stock_quote_push_jobs(now)
    with factory() as session:
        messages = list(session.scalars(select(OutboundRecord).order_by(OutboundRecord.created_at)))
        assert all(message.group_chat_id == gid for message in messages)
    text = "\n".join(message.text for message in messages)
    assert "持仓现值：40.25币" in text
    assert re.findall(r"（(\d{3})）", text) == [f"{number:03d}" for number in range(1, 41)]
    assert "涨幅前三" not in text
    repo.run_stock_quote_push_jobs(now + timedelta(minutes=1))
    with factory() as session:
        assert len(list(session.scalars(select(OutboundRecord)))) == len(messages)
