from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import StockExchangeRecord, Base, BEIJING, BalanceTransactionRecord, GroupChatRecord, UserRecord
from dzmm_bot.core.stocks import StockSettings, parse_quotes, tradable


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
    config = StockSettings(enabled=True, symbols=["sh600519"], group_ids=[gid], employee_ids=[uid]).model_dump(mode="json")
    repo.set_stock_settings(config)
    repo.fund_stock_pool(2000, "initial", now)
    return repo, factory, now, uid, gid


def quote(now, price="20"):
    return {"sh600519": {"name": "测试股票", "price": price, "previous": "20", "time": now.isoformat(), "volume": 100, "change": "0"}}


def buy(repo, now):
    reply = repo.stock_request("player", ["买入", "600519", "40"], now, quote(now), direct=True, message_id="buy-1")
    return "buy:player:buy-1", reply


def test_wallet_t1_sale_and_replay(pilot):
    repo, factory, now, uid, gid = pilot
    _, reply = buy(repo, now)
    position = next(iter(repo_state(factory)["positions"]))
    assert "下个交易日" in repo.stock_request("player", ["卖出", position], now, quote(now), direct=True)
    tomorrow = now + timedelta(days=1)
    result = repo.stock_request("player", ["卖出", position], tomorrow, quote(tomorrow,"22"), direct=True, message_id="sale-1")
    assert "到账 39" in result
    assert repo.stock_request("player", ["卖出", position], tomorrow, {}, direct=True, message_id="sale-1") == result
    with factory() as session:
        assert session.get(UserRecord,uid).balance == 499
        assert len(list(session.scalars(select(BalanceTransactionRecord)))) == 2
    assert repo.get_stock_settings()["pool_balance"] == 2001


def test_buy_replay_and_removed_commands(pilot):
    repo, factory, now, uid, gid = pilot
    _, reply = buy(repo,now)
    assert repo.stock_request("player", ["买入","600519","40"],now,quote(now),direct=True,message_id="buy-1") == reply
    assert "帮助" in repo.stock_request("player",["流水"],now,{},direct=True)
    assert "帮助" in repo.stock_request("player",["确认","old"],now,{},direct=True)


def test_stale_and_invalid_quotes():
    now = datetime(2026, 11, 11, 10, 0, tzinfo=BEIJING)
    assert tradable(quote(now)["sh600519"], now, 15)
    assert not tradable(quote(now)["sh600519"], now + timedelta(seconds=16), 15)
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
    from dzmm_bot.runtime.contracts import InboundMessage
    repo, factory, now, uid, gid = pilot
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda self, symbols, timestamp: quote(now))
    handler = GroupCommandHandler(repo)
    message = InboundMessage("stock-message", "player", "/股市 行情 600519", now, source_type="direct")
    assert "测*票" in handler.handle(message)


def test_group_buy_confirm_and_sell(pilot):
    repo, factory, now, uid, gid = pilot
    reply = repo.stock_request("player", ["买入", "600519", "40"], now, quote(now), group_id=gid, message_id="group-buy")
    assert "花费 40" in reply
    position = next(iter(repo_state(factory)["positions"]))
    assert position in repo.stock_request("player", ["持仓"], now, quote(now), group_id=gid)
    tomorrow = now + timedelta(days=1)
    assert "到账 39" in repo.stock_request("player", ["卖出", "H" + position], tomorrow, quote(tomorrow, "22"), group_id=gid)


def test_sale_fee_rounding():
    from dzmm_bot.core.stocks import sale_settlement
    assert sale_settlement({"amount":50,"price":"20"},"22") == (55,6,49)
    assert sale_settlement({"amount":50,"price":"20"},"20") == (50,5,45)


def test_stock_help(pilot):
    from dzmm_bot.core.commands import GroupCommandHandler
    from dzmm_bot.runtime.contracts import InboundMessage
    repo, factory, now, uid, gid = pilot
    handler = GroupCommandHandler(repo)
    message = InboundMessage("help-stock", "player", "/帮助 股市", now, source_type="direct")
    result = handler.handle(message)
    assert "/股市 买入 001 20" in result
    assert "花 20 币买入" in result
    assert "/股市 战报" not in result
    assert "【📈 摸鱼交易所】\n" in result
    assert "/股市 流水" not in result
    assert "/股市 确认" not in result
    assert "10% 手续费" in result


def test_quote_list_format_and_mask():
    from dzmm_bot.core.stocks import quote_line, stock_display_name
    now = datetime(2026,11,12,10,0,tzinfo=BEIJING)
    q = quote(now)["sh600519"]
    q["name"] = "五 粮 液"
    q["change"] = "-2.51"
    assert quote_line("002",q) == "🟢五*液（002） · ¥20 · -2.51% ↓"
    q["change"] = "1.2"
    assert "🔴五*液（001） · ¥20 · +1.20% ↑" in quote_line("001",q)
    assert stock_display_name("贵州茅台") == "贵*台"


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
    assert "[1] 测*票（001）持股 2.0000 · 本金 40 · 现值 44.00（+10.00%）" in result
    missing = repo.stock_request("player", ["持仓"], now, {}, direct=True)
    assert "-总持仓: 待补齐" in missing


def test_stock_short_code_survives_reorder(pilot):
    repo, factory, now, uid, gid = pilot
    assert "（001）" in repo.stock_request("player", ["行情","001"], now, quote(now), direct=True)
    result = repo.stock_request("player", ["买入","001","20"], now, quote(now), direct=True, message_id="short-buy")
    assert "花费 20" in result
    settings = repo.get_stock_settings()
    settings.pop("pool_balance")
    settings["symbols"] = ["sz000858","sh600519"]
    repo.set_stock_settings(settings)
    assert "（001）" in repo.stock_request("player", ["行情","001"], now, quote(now), direct=True)


def test_partial_sale_and_holding_cap(pilot):
    repo, factory, now, uid, gid = pilot
    buy(repo,now)
    tomorrow=now+timedelta(days=1)
    result=repo.stock_request("player",["卖出","001","20"],tomorrow,quote(tomorrow),direct=True,message_id="partial")
    assert "到账 18" in result
    assert result == repo.stock_request("player",["卖出","001","20"],tomorrow,{},direct=True,message_id="partial")
    holdings=repo.stock_request("player",["持仓"],tomorrow,quote(tomorrow),direct=True)
    assert "本金 20" in holdings
    assert "持股 1.0000" in holdings
    assert "花费 181" in repo.stock_request("player",["买入","001","181"],tomorrow,quote(tomorrow),direct=True)
    assert "到账 18" in repo.stock_request("player",["卖出","001","全部"],tomorrow,quote(tomorrow),direct=True)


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
    assert result == "📈 摸鱼交易所（2026-11-11T10:00:00）\n⚪测*票（001） · ¥20 · +0.00% ➖\n第1/1页 · 本页1支 · 共1支 · 首页：/股市 1"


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
        positions["cap"] = {"user": str(uid), "amount": 1801, "price": "20", "symbol": "sh600519", "name": "测试", "date": now.date().isoformat()}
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
    assert "到账 18" in repo.stock_request("player", ["卖出", "001", "全部"], tomorrow, quote(tomorrow), group_id=gid)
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
    assert "帮助 股市" in repo.stock_request("player", ["规则"], now, {}, direct=True)
    buy(repo, now)
    result = repo.stock_request("player", ["持仓"], now, quote(now), direct=True)
    assert "现值" in result
    assert "估值" not in result


def test_four_pages_and_personal_cursor(pilot):
    from dzmm_bot.core.stocks import DEFAULT_SYMBOLS
    repo, factory, now, uid, gid = pilot
    settings = repo.get_stock_settings(); settings.pop("pool_balance")
    settings["symbols"] = DEFAULT_SYMBOLS
    repo.set_stock_settings(settings)
    quotes = {symbol: dict(quote(now)["sh600519"]) for symbol in DEFAULT_SYMBOLS}
    first = repo.stock_request("player", [], now, quotes, direct=True)
    assert first.count("\n") == 10
    assert "第1/4页 · 本页9支 · 共36支" in first
    second = repo.stock_request("player", ["下一页"], now, quotes, direct=True)
    assert "第2/4页" in second and "（010）" in second
    assert "第1/4页" in repo.stock_request("someone", [], now, quotes, direct=True)
    assert "第1/4页" in repo.stock_request("player", ["上一页"], now, quotes, direct=True)
    assert "第4/4页" in repo.stock_request("player", ["4"], now, quotes, direct=True)
    assert "最后一页" in repo.stock_request("player", ["下一页"], now, quotes, direct=True)
    assert "共 4 页" in repo.stock_request("player", ["0"], now, quotes, direct=True)


def test_admin_snapshot_and_paused_stock(pilot, monkeypatch):
    repo, factory, now, uid, gid = pilot
    buy(repo, now)
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda self, symbols, timestamp: quote(now, "20.1"))
    dashboard = repo.stock_admin_snapshot(now)
    assert dashboard["summary"]["trades"] == 1
    assert dashboard["summary"]["value"] == "40.2"
    assert dashboard["holdings"][0]["employee"] == "小明"
    settings = repo.get_stock_settings(); settings.pop("pool_balance")
    settings["paused_symbols"] = ["sh600519"]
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
