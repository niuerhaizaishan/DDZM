"""Deferred stock orders reuse the normal settlement path under its transaction."""

from copy import deepcopy
from datetime import time
from uuid import UUID

import httpx
from sqlalchemy import select

from .schema import UserRecord


BUY_ALIASES = {"买入", "购买", "购入", "买", "买进", "购进", "买股", "购股", "建仓", "加仓", "增持"}
SELL_ALIASES = {"卖出", "出售", "售出", "卖", "卖股", "卖掉", "抛售", "抛出", "减仓", "减持", "出货"}


def normalize_stock_args(args):
    if not args:
        return []
    action = args[0]
    if action in BUY_ALIASES:
        action = "买入"
    elif action in SELL_ALIASES:
        action = "卖出"
    return [action, *args[1:]]


def market_open(now):
    clock = now.time().replace(tzinfo=None)
    return now.weekday() < 5 and (time(9, 30) <= clock < time(11, 30) or time(13) <= clock < time(15))


def pending_request(repo, user, args, state, settings, now, order_id):
    """Return None when the existing immediate trade path should handle the request."""
    action = args[0]
    pending = state.setdefault("pending_orders", {})
    uid = str(user.id)
    own = {key: order for key, order in pending.items() if order["user"] == uid}
    if order_id in state.get("cancelled_orders", {}):
        return state["cancelled_orders"][order_id]
    if action in {"委托", "取消", "撤单"}:
        if action == "委托":
            return "\n".join(f"{key} · {' '.join(order['args'])} · 取消：/股市 取消 {key}"
                             for key, order in own.items()) or "暂无待执行委托。"
        selected = own if len(args) == 1 or args[1] == "全部" else {
            key: order for key, order in own.items()
            if args[1] in {key, state["stock_codes"].get(order["symbol"])}
        }
        for key, order in selected.items():
            if order["frozen"]:
                repo._apply_balance_change(user, order["frozen"], "stock_order_cancel", now,
                                           memo=f"取消预委托 {key}")
            del pending[key]
            state.setdefault("cancelled_orders", {})[key] = "该预委托已取消，冻结金额已退回。"
        return f"已取消 {len(selected)} 笔预委托，冻结金额已退回。"
    if action not in {"买入", "卖出"}:
        return None
    if order_id in pending:
        return pending[order_id]["result"]
    positions = {key: p for key, p in state["positions"].items()
                 if p["user"] == uid and not p.get("sold")}
    symbol = next((s for s, code in state["stock_codes"].items()
                   if len(args) > 1 and args[1] in {s, s[2:], code}), None)
    if action == "卖出" and len(args) == 2:
        position = positions.get(args[1].removeprefix("H"))
        symbol = position["symbol"] if position else None
    if any(order["symbol"] == symbol and order["args"][0] == "卖出" for order in own.values()):
        return "该股票已有待执行卖出委托，请先取消后再操作。"
    if market_open(now):
        return None
    if not settings.enabled:
        return "摸鱼交易所已暂停成交。"
    frozen = 0
    if action == "买入":
        if (len(args) != 3 or not args[2].isascii() or not args[2].isdigit()
                or not 1 <= int(args[2]) <= 10000 or symbol not in settings.symbols):
            return "用法 /股市 买入 001 20（投入 20 摸鱼币）"
        if not settings.buy_enabled or symbol in settings.paused_symbols or not settings.group_ids:
            return "当前未开放这笔买入。"
        frozen = int(args[2])
        reserved = sum(order["frozen"] for order in own.values())
        holding = sum(p["amount"] for p in positions.values())
        if holding + reserved + frozen > settings.holding_limit or reserved + frozen > settings.daily_limit:
            return "预委托金额超过买入或持仓额度，请减少金额。"
        if user.balance < frozen:
            return f"余额不足，本次需要 {frozen} {repo.get_game_settings().currency_name}。"
        repo._apply_balance_change(user, -frozen, "stock_order_freeze", now,
                                   memo=f"预买入冻结 {order_id}")
    else:
        if (symbol is None or len(args) not in {2, 3}
                or len(args) == 3 and args[2] != "全部" and (
                    not args[2].isascii() or not args[2].isdigit() or int(args[2]) < 1)):
            return "用法 /股市 卖出 001 正整数金额，或 /股市 卖出 001 全部"
        if not any(p["symbol"] == symbol for p in positions.values()):
            return "该股票暂无在持部分。"
    result = f"已提交预{action}委托 {order_id}，开市后按有效行情执行。\n取消：/股市 取消 {order_id}"
    pending[order_id] = {"user": uid, "symbol": symbol, "args": args, "frozen": frozen,
                         "result": result}
    return result


def execute_pending(repo, now):
    from .stocks import TencentStockFeed

    if not market_open(now):
        return
    with repo._session() as session:
        pending = deepcopy(repo._stock_record(session).state.get("pending_orders", {}))
    if not pending:
        return
    try:
        quotes = TencentStockFeed().quotes(repo.stock_quote_symbols(), now)
    except (httpx.HTTPError, UnicodeError):
        return
    for order_id in pending:
        with repo.transaction(), repo._session() as session:
            repo._lock_gameplay_gate(session)
            row = repo._stock_record(session)
            state = deepcopy(row.state)
            order = state.get("pending_orders", {}).get(order_id)
            if order is None:
                continue
            user = session.scalar(select(UserRecord).where(UserRecord.id == UUID(order["user"])).with_for_update())
            if user is None:
                continue
            # Failed attempts leave the reservation and wallet exactly as they were.
            with session.begin_nested() as attempt:
                del state["pending_orders"][order_id]
                row.state = state
                if order["frozen"]:
                    repo._apply_balance_change(user, order["frozen"], "stock_order_release", now,
                                               memo=f"预委托执行 {order_id}")
                result = repo.stock_request(user.platform_id, order["args"], now, quotes,
                                            direct=True, _order_id=order_id)
                if not result.startswith("✅"):
                    attempt.rollback()
                    continue
            destination = repo.direct_chat_destination(user.platform_id)
            if destination:
                repo.enqueue_system_outbound(result, delivery_kind="direct",
                                             destination_chatroom_id=destination)
