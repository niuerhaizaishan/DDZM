"""Shareholder rankings and the daily benefits frozen at market close."""

from collections import defaultdict
from datetime import time, timedelta
from fractions import Fraction
from uuid import UUID

from sqlalchemy import select

from .schema import BEIJING, StockExchangeRecord, UserRecord
from .stock_catalog import PUBLIC_CODES
from .stock_naming import stock_profile


def current_holder(state, symbol):
    # Import locally because the trading module also uses these helpers.
    from .stocks import position_shares_fraction

    quantities = defaultdict(Fraction)
    earliest = {}
    for position_id, position in state["positions"].items():
        if position["symbol"] != symbol or position.get("sold"):
            continue
        user_id = position["user"]
        quantities[user_id] += position_shares_fraction(position)
        key = (position["date"], position.get("quote_time", ""), position_id)
        earliest[user_id] = min(earliest.get(user_id, key), key)
    largest = max(quantities.values(), default=0)
    if largest <= 0:
        return None
    incumbent = state.get("current_stock_holders", {}).get(symbol)
    if quantities.get(incumbent) == largest:
        return incumbent
    return min((uid for uid, shares in quantities.items() if shares == largest),
               key=earliest.__getitem__)


def capture_stock_close(state, symbols, now):
    """Capture the last completed trading session before changing positions."""
    now = now.astimezone(BEIJING)
    today = now.date()
    prior_day = today - timedelta(days=1)
    while prior_day.weekday() >= 5:
        prior_day -= timedelta(days=1)
    days = [prior_day.isoformat()]
    if today.weekday() < 5 and now.time() >= time(15):
        days.append(today.isoformat())
    snapshots = state.setdefault("stock_close_holders", {})
    latest_snapshot = max(snapshots, default="")
    if max(days) <= latest_snapshot:
        return False
    latest_trade = max((order.get("done", "")[:10] for order in state["orders"].values()), default="")
    # A holding can be carried forward after a missed job, but an old
    # timestamp must not backdate holdings changed by a later trade.
    missing = [day for day in days if day > latest_snapshot and day >= latest_trade]
    if not missing:
        return False
    holders = {symbol: current_holder(state, symbol) for symbol in symbols if symbol in PUBLIC_CODES}
    for day in missing:
        snapshots[day] = holders.copy()
    for stale in sorted(snapshots)[:-14]:
        del snapshots[stale]
    return True


def _benefit_for(state, symbol, now):
    day = now.astimezone(BEIJING).date().isoformat()
    closes = state.get("stock_close_holders", {})
    close = max((date for date in closes if date < day), default=None)
    holder = closes[close].get(symbol) if close else None
    used = symbol in state.get("stock_benefit_usage", {}).get(day, {})
    return holder, used


def _employee_name(session, user_id):
    if user_id is None:
        return None
    employee = session.get(UserRecord, UUID(user_id))
    return employee.display_name if employee else "已删除员工"


def record_trade_holder(session, state, symbol, previous_holder, now, actor_uid):
    holder = current_holder(state, symbol)
    state.setdefault("current_stock_holders", {})[symbol] = holder
    day = now.astimezone(BEIJING).date().isoformat()
    snapshots = state.get("stock_close_holders", {})
    # A queued trade with a pre-close timestamp can settle just after the
    # scheduled capture. Fold that trade into its close while still current.
    if snapshots and day == max(snapshots):
        snapshots[day][symbol] = holder
    profile = stock_profile(state, PUBLIC_CODES[symbol])
    if previous_holder == holder or not profile["owner_name"]:
        return ""
    changes = state.setdefault("stock_holder_changes", {})
    changes.setdefault(day, {})[symbol] = holder
    for stale in sorted(changes)[:-14]:
        del changes[stale]
    if holder == actor_uid:
        return (f"\n👑 你已成为{profile['code']}最大股东，"
                f"获得「{profile['gift']}」。")
    if previous_holder == actor_uid:
        if holder is None:
            return f"\n👑 {profile['code']}暂无股东，「{profile['gift']}」已收回。"
        successor = _employee_name(session, holder)
        return f"\n👑 {successor}成为{profile['code']}最大股东，获得「{profile['gift']}」。"
    return ""


def shareholder_report(session, state, day):
    changes = state.get("stock_holder_changes", {}).get(day, {})
    if not changes:
        return ""
    entries = [
        f"{PUBLIC_CODES[symbol]} {_employee_name(session, user_id) or '暂无股东'}"
        for symbol, user_id in sorted(changes.items(), key=lambda pair: PUBLIC_CODES[pair[0]])
    ]
    return "\n👑 今日最大股东变更：" + "、".join(entries)


def shareholder_status(session, state, symbol, now):
    current = current_holder(state, symbol)
    profile = stock_profile(state, PUBLIC_CODES[symbol])
    holder, used = _benefit_for(state, symbol, now) if profile["owner_user_id"] else (None, False)
    return {
        "current_holder_id": current,
        "current_holder_name": _employee_name(session, current),
        "benefit_holder_id": holder,
        "benefit_holder_name": _employee_name(session, holder),
        "benefit_used": used,
    }


def shareholder_detail(session, state, symbol, now, viewer_uid):
    status = shareholder_status(session, state, symbol, now)
    holder = status["benefit_holder_name"] or "暂无"
    if viewer_uid and viewer_uid == status["benefit_holder_id"]:
        holder += "（今日已使用）" if status["benefit_used"] else "（今日可用）"
    return (f"当前最大股东：{status['current_holder_name'] or '暂无'}\n"
            f"今日权益持有人：{holder}")


def recent_benefit_usage(session, state):
    entries = [
        {**entry, "date": date, "holder_name": _employee_name(session, entry["holder_id"]),
         "owner_name": _employee_name(session, entry["owner_id"])}
        for date, used in state.get("stock_benefit_usage", {}).items()
        for entry in used.values()
    ]
    return sorted(entries, key=lambda entry: entry["time"], reverse=True)[:50]


def stock_for_chop(session):
    """Acquire the market lock before either chop participant's account lock."""
    row = session.scalar(
        select(StockExchangeRecord).where(
            StockExchangeRecord.id == 1,
            StockExchangeRecord.settings["enabled"].as_boolean().is_(True),
        ).with_for_update().execution_options(populate_existing=True)
    )
    if row and row.state.get("crowned_pool_version"):
        return row
    return None


def spend_shareholder_critical(state, symbols, chopper, target, now):
    """Spend at most one qualifying entitlement in the chop transaction."""
    day = now.astimezone(BEIJING).date().isoformat()
    for symbol in symbols:
        code = PUBLIC_CODES.get(symbol)
        if code is None:
            continue
        profile = stock_profile(state, code)
        if profile["owner_user_id"] != str(target.id):
            continue
        holder, used = _benefit_for(state, symbol, now)
        if holder == str(chopper.id) and not used:
            usage = state.setdefault("stock_benefit_usage", {})
            usage.setdefault(day, {})[symbol] = {
                "time": now.isoformat(), "code": code, "stock_name": profile["name"],
                "holder_id": holder, "owner_id": profile["owner_user_id"],
            }
            for stale in sorted(usage)[:-31]:
                del usage[stale]
            return profile["name"]
    return None


def shareholder_collectibles(state, user_id):
    lines = []
    for symbol, code in PUBLIC_CODES.items():
        profile = stock_profile(state, code)
        if profile["gift"] and current_holder(state, symbol) == str(user_id):
            lines.append(f"{profile['gift']}｜{code} {profile['name']} · 最大股东")
    return lines
