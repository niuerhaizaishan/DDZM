"""Default multiplier behavior across quotes, portfolios and actual settlement."""
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import UserRecord, BalanceTransactionRecord
from dzmm_bot.core.stock_catalog import DEFAULT_SYMBOLS
from dzmm_bot.core.stocks import StockSettings
from .test_stocks import pilot, buy, quote, repo_state, ACTIVE_SYMBOL


def test_new_exchange_defaults_and_operator_changes_survive_reload(pilot):
    repo, factory, now, uid, gid = pilot
    config = StockSettings(enabled=True, group_ids=[gid]).model_dump(mode="json")
    assert config["volatility_multiplier"] == 3
    repo.set_stock_settings(config)
    config["volatility_multiplier"] = 1.5
    repo.set_stock_settings(config)
    assert CoreRepository(factory).get_stock_settings()["volatility_multiplier"] == 1.5


@pytest.mark.parametrize("raw,adjusted,price,value,gross,paid", [
    ("10", "+30.00%", "22", 52, 52, 50),
    ("-10", "-30.00%", "18", 28, 28, 27),
])
def test_default_triples_all_stock_quotes_portfolio_and_wallet(pilot, monkeypatch, raw, adjusted, price, value, gross, paid):
    repo, factory, now, uid, gid = pilot
    repo.set_stock_settings(StockSettings(enabled=True, group_ids=[gid]).model_dump(mode="json"))
    buy(repo, now)
    tomorrow = now + timedelta(days=1)
    quotes = {symbol: {**quote(tomorrow, price)[ACTIVE_SYMBOL], "change": raw} for symbol in DEFAULT_SYMBOLS}
    quotes["sh000300"] = {**quotes[ACTIVE_SYMBOL], "name": "沪深300", "price": "4000", "change": "1.25"}
    monkeypatch.setattr("dzmm_bot.core.stocks.TencentStockFeed.quotes", lambda *args: quotes)
    dashboard = repo.stock_admin_snapshot(tomorrow)
    assert len(dashboard["stocks"]) == len(DEFAULT_SYMBOLS)
    assert all(Decimal(s["change"]) == Decimal(raw)*3 for s in dashboard["stocks"])
    assert all(s["price"] == price and s["raw_change"] == raw for s in dashboard["stocks"])
    market = repo.stock_request("player", ["行情", "001"], tomorrow, quotes, direct=True)
    assert adjusted in market
    holdings = repo.stock_request("player", ["持仓"], tomorrow, quotes, direct=True)
    assert f"总持仓: {value}.00" in holdings
    assert "沪深300：4000.00 点 · +1.25%" in repo.stock_request("player", [], tomorrow, quotes, direct=True)
    position = next(iter(repo_state(factory)["positions"]))
    sell = repo.stock_request("player", ["卖出", position], tomorrow, quotes, direct=True, message_id="triple")
    assert f"卖出 {gross} 币" in sell and f"到账 {paid} 币" in sell
    assert repo.stock_request("player", ["卖出", position], tomorrow, {}, direct=True, message_id="triple") == sell
    with factory() as session:
        assert session.get(UserRecord, uid).balance == 460+paid
        assert len(list(session.scalars(select(BalanceTransactionRecord)))) == 2
    state = repo_state(factory)
    assert state["pool"] == 2040-paid
    assert state["orders"]["sell:player:triple"]["volatility_multiplier"] == 3
