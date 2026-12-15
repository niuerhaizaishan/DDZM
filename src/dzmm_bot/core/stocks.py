"""Small, serialized stock pilot using the existing wallet and outbound queue."""

from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timedelta, time
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import re
from threading import Lock
from uuid import UUID, uuid4

import httpx
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .schema import BEIJING, StockExchangeRecord, UserRecord, GroupChatRecord
from .stock_catalog import DEFAULT_SYMBOLS, PUBLIC_CODES, SAMPLE_NAMES
from .stock_naming import OPEN_NAME, bind_founders, retire_naming_drafts, stock_profile
from .stock_shareholders import (
    capture_stock_close, current_holder, recent_benefit_usage, record_trade_holder,
    shareholder_detail, shareholder_report, shareholder_status,
)

from .stock_orders import execute_pending, normalize_stock_args, pending_request

STOCK_QUOTE_PAGE_SIZE = 10
STOCK_REPORT_RETRY_SECONDS = 60


class HoldingsReply(str):
    """Personal detail plus a separate public-safe portfolio summary."""

    def __new__(cls, detail, summary):
        result = super().__new__(cls, detail)
        result.summary = summary
        return result


class PublicStockReply(str):
    """A successful public query, eligible for configured group delivery."""


def weekly_stock_performance(state, start, end):
    """Compute mark-to-market net income from period boundaries and cash flows."""
    first, limit = start.isoformat(), end.isoformat()
    reports = state.get("reports", {})
    closes = state.get("stock_close_holders", {})
    opening_day = max((day for day in reports if day < first), default="")
    closing_day = max((day for day in reports if first <= day < limit), default="")
    prior_close = max((day for day in closes if day < first), default="")
    last_close = max((day for day in closes if first <= day < limit), default="")
    # Do not carry an older valuation across a known close that lacks prices.
    opening = reports.get(opening_day, {}).get("values", {}) if opening_day >= prior_close else {}
    closing = reports.get(closing_day, {}).get("values", {}) if closing_day >= last_close else {}

    opening_holders, closing_holders = set(), set()
    for position in state.get("positions", {}).values():
        bought = position["date"]
        sold = (position.get("sold") or "")[:10]
        if bought < first and (not sold or sold >= first):
            opening_holders.add(position["user"])
        if bought < limit and (not sold or sold >= limit):
            closing_holders.add(position["user"])

    cash_flow = defaultdict(int)
    stale_opening, stale_closing = set(), set()
    for order in state.get("orders", {}).values():
        day = order.get("done", "")[:10]
        if not day or day >= limit or order["action"] not in {"买入", "卖出"}:
            continue
        employee = order["user"]
        if day < first:
            if day > opening_day:
                stale_opening.add(employee)
        else:
            cash_flow[employee] += order["paid"]
        if day > closing_day:
            stale_closing.add(employee)

    net = {}
    for employee in opening_holders | closing_holders | cash_flow.keys():
        start_value = opening.get(employee) if employee in opening_holders else 0
        end_value = closing.get(employee) if employee in closing_holders else 0
        if start_value is None or end_value is None:
            continue
        if ((employee in opening_holders and employee in stale_opening)
                or (employee in closing_holders and employee in stale_closing)):
            continue
        net[employee] = end_value + cash_flow[employee] - start_value

    leaders = Counter(employee for symbol, employee in closes.get(last_close, {}).items()
                      if symbol in PUBLIC_CODES and employee)
    return net, leaders


class StockSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool = False
    buy_enabled: StrictBool = True
    symbols: list[str] = Field(default_factory=lambda: DEFAULT_SYMBOLS.copy(), min_length=1, max_length=60)
    group_ids: list[UUID] = Field(default_factory=list, max_length=50)
    employee_ids: list[UUID] = Field(default_factory=list, max_length=20)
    paused_symbols: list[str] = Field(default_factory=list, max_length=60)
    report_group_ids: list[UUID] | None = None
    amounts: list[int] = Field(default_factory=lambda: [10, 30, 50], min_length=1, max_length=10)
    daily_limit: int = Field(default=200, ge=1, le=10000, strict=True)
    holding_limit: int = Field(default=2000, ge=1, le=10000, strict=True)
    volatility_multiplier: float = Field(default=1, ge=0, le=10, strict=True, allow_inf_nan=False)
    sell_fee_percent: float = Field(default=3, ge=0, le=100, strict=True, allow_inf_nan=False)
    freshness_seconds: int = Field(default=15, ge=5, le=60, strict=True)
    report_enabled: StrictBool = False
    report_time: str = "15:15"
    quote_push_enabled: StrictBool = False
    quote_push_times: list[str] = Field(default_factory=lambda: ["09:30", "10:30", "11:20", "13:00", "14:00", "14:50"], max_length=12)

    @field_validator("quote_push_times")
    @classmethod
    def validate_push_times(cls, values):
        values = [re.sub(r"^(\d):", r"0\1:", value.replace("：", ":"))
                  for entry in values for value in re.split(r"[,，、;；\s]+", entry.strip()) if value]
        if len(values) > 12:
            raise ValueError("行情推送最多配置12个时点")
        if len(set(values)) != len(values) or any(not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value) for value in values):
            raise ValueError("推送时间须为不重复的 HH:MM 北京时间，最多12个")
        return sorted(values)

    @field_validator("symbols")
    @classmethod
    def validate_symbols(cls, values):
        if len(set(values)) != len(values) or any(not re.fullmatch(r"(sh60|sz00|sz30)\d{4}", v) for v in values):
            raise ValueError("股票代码须为不重复的沪深 A 股代码，如 sh600519")
        return values

    @field_validator("amounts")
    @classmethod
    def validate_amounts(cls, values):
        if len(set(values)) != len(values) or any(type(v) is not int or not 1 <= v <= 10000 for v in values):
            raise ValueError("投入档位须为不重复的正整数")
        return values

    @field_validator("report_time")
    @classmethod
    def validate_report_time(cls, value):
        if not re.fullmatch(r"(15:[1-5]\d|16:00)", value):
            raise ValueError("战报时间须为 15:10 至 16:00")
        return value


def parse_quotes(text):
    quotes = {}
    for symbol, payload in re.findall(r'v_([a-z]{2}\d{6})="([^"]*)";', text):
        fields = payload.split("~")
        if len(fields) < 33:
            continue
        try:
            price = Decimal(fields[3])
            previous = Decimal(fields[4])
            change = Decimal(fields[32])
            timestamp = datetime.strptime(fields[30], "%Y%m%d%H%M%S").replace(tzinfo=BEIJING)
            if (not price.is_finite() or price <= 0 or not previous.is_finite()
                    or previous <= 0 or not change.is_finite()):
                continue
            quotes[symbol] = {
                "name": fields[1], "price": str(price), "previous": str(previous),
                "time": timestamp.isoformat(), "change": fields[32],
                "volume": int(fields[6]), "security_type": fields[61] if len(fields) > 61 else "",
            }
        except (ValueError, InvalidOperation):
            continue
    return quotes


class TencentStockFeed:
    def __init__(self):
        self._lock = Lock()
        self._cached = {}
        self._updated = None

    def quotes(self, symbols, now):
        symbols = sorted(set(symbols))
        with self._lock:
            if self._updated and (now - self._updated).total_seconds() < 3 and all(s in self._cached for s in symbols):
                return {s: self._cached[s] for s in symbols}
            response = httpx.get(
                "https://qt.gtimg.cn/", params={"q": ",".join(symbols)}, timeout=5,
            )
            response.raise_for_status()
            result = parse_quotes(response.content.decode("gb18030"))
            self._cached.update(result)
            self._updated = now
            return result


def decimal_value(value):
    return Decimal(value.numerator) / Decimal(value.denominator)


def position_value_fraction(position, price, volatility_multiplier=1):
    """Apply the multiplier once to profit, retaining the original principal."""
    raw = position_shares_fraction(position) * Fraction(price) / Fraction(position.get("yuan_per_coin", 1))
    multiplier = Fraction(str(volatility_multiplier))
    if multiplier == 1:
        return raw
    basis = position_cost_basis(position)
    return max(Fraction(0), basis + (raw - basis) * multiplier)


def position_value(position, price, volatility_multiplier=1):
    return decimal_value(position_value_fraction(position, price, volatility_multiplier))


def position_cost_basis(position):
    if "remaining_cost_basis" in position:
        return Fraction(position["remaining_cost_basis"])
    if "remaining_shares" in position and "price" in position:
        # Old partial sales rounded the accounting principal to whole coins.
        # Recover their exact remaining purchase cost from shares and buy price.
        return Fraction(position["remaining_shares"]) * Fraction(position["price"]) / Fraction(position.get("yuan_per_coin", 1))
    return Fraction(position["amount"])


def proceeds(position, price, volatility_multiplier=1):
    value = position_value_fraction(position, price, volatility_multiplier)
    return value.numerator // value.denominator


def position_shares_fraction(position):
    if "remaining_shares_fraction" in position:
        return Fraction(position["remaining_shares_fraction"])
    if "remaining_shares" in position:
        return Fraction(position["remaining_shares"])
    if position.get("purchase_mode") == "amount" or "shares" not in position:
        return Fraction(position["amount"]) * Fraction(position.get("yuan_per_coin", 1)) / Fraction(position["price"])
    return Fraction(position["shares"])


def position_shares(position):
    return decimal_value(position_shares_fraction(position))


def fee_percent_text(sell_fee_percent):
    return format(Decimal(str(sell_fee_percent)).normalize(), 'f')


def settle_gross(gross, sell_fee_percent=3):
    payable = gross * (100 - Fraction(str(sell_fee_percent))) / 100
    net = payable.numerator // payable.denominator
    return gross, gross - net, net


def sale_settlement(position, price, volatility_multiplier=1, sell_fee_percent=3):
    return settle_gross(proceeds(position, price, volatility_multiplier), sell_fee_percent)


def public_stock_name(state, symbol, fallback=None):
    if symbol in PUBLIC_CODES:
        return stock_profile(state, PUBLIC_CODES[symbol])["name"]
    return fallback or SAMPLE_NAMES.get(symbol, symbol)


def quote_change(quote, volatility_multiplier=1):
    return Decimal(quote["change"]) * Decimal(str(volatility_multiplier))


def benchmark_line(quote):
    if quote is None:
        return "大盘 · 沪深300：行情待补齐"
    return f"大盘 · 沪深300：{Decimal(quote['price']):.2f} 点 · {Decimal(quote['change']):+.2f}%"


def quote_line(stock_code, name, quote, volatility_multiplier=1):
    if quote is None:
        return f"{name}（{stock_code}）行情待补齐"
    change = quote_change(quote, volatility_multiplier)
    marker, arrow = ("🔴", "↑") if change > 0 else ("🟢", "↓") if change < 0 else ("⚪", "➖")
    return f"{marker}{name}（{stock_code}） · ¥{quote['price']} · {change:+.2f}% {arrow}"


def stock_quote_pages(symbols, state, quotes, volatility_multiplier, heading, query_time, holding_line=None):
    total = len(symbols)
    pages = [symbols[start:start + STOCK_QUOTE_PAGE_SIZE] for start in range(0, total, STOCK_QUOTE_PAGE_SIZE)]
    messages = []
    for page, selected in enumerate(pages, 1):
        navigation = f"下一页：/股市 {page + 1}" if page < len(pages) else "首页：/股市 1"
        footer = f"第{page}/{len(pages)}页 · 本页{len(selected)}支 · 共{total}支 · {navigation}"
        title = f"📈 第{page}/{len(pages)}页 · 查询{query_time} · 摸鱼交易所"
        lines = []
        for symbol in selected:
            lines.append(quote_line(state["stock_codes"][symbol], public_stock_name(state, symbol),
                                    quotes.get(symbol), volatility_multiplier))
            if holding_line is not None:
                lines.append(holding_line(symbol))
        messages.append("\n".join([title, *heading, *lines, footer]))
    return messages


def tradable(quote, now, freshness):
    stamp = datetime.fromisoformat(quote["time"])
    age = (now - stamp).total_seconds()
    clock = now.time().replace(tzinfo=None)
    return (
        now.weekday() < 5 and stamp.date() == now.date()
        and (time(9, 30) <= clock < time(11, 30) or time(13) <= clock < time(15))
        and 0 <= age <= freshness and quote["volume"] > 0
        and "ST" not in quote["name"].upper() and "退" not in quote["name"]
        and Decimal(quote["previous"]) * Decimal("0.7") < Decimal(quote["price"]) < Decimal(quote["previous"]) * Decimal("1.3")
    )


def stock_holding_stats(state, quotes, multiplier=1, symbol=None):
    positions = [p for p in state["positions"].values()
                 if not p.get("sold") and (symbol is None or p["symbol"] == symbol)
                 and position_shares_fraction(p) > 0]
    complete = all(quotes.get(p["symbol"]) for p in positions)
    largest_holder = current_holder(state, symbol) if symbol else None
    largest_shares = sum((position_shares_fraction(p) for p in positions if p["user"] == largest_holder), Fraction())
    return {"largest_holder_shares": str(decimal_value(largest_shares)), "holding_shares": str(decimal_value(sum((position_shares_fraction(p) for p in positions), Fraction()))),
            "holder_count": len({p["user"] for p in positions}),
            "holding_principal": str(sum((decimal_value(position_cost_basis(p)) for p in positions), Decimal(0))),
            "holding_value": str(sum((position_value(p, quotes[p["symbol"]]["price"], multiplier) for p in positions), Decimal(0))) if complete else None}


def stock_push_groups(session, settings):
    groups = list(session.scalars(select(GroupChatRecord).where(
        GroupChatRecord.deleted_at.is_(None), GroupChatRecord.listening_enabled.is_(True),
        GroupChatRecord.announcements_enabled.is_(True))))
    selected = settings.get("report_group_ids")
    if selected is None:
        matches = [g for g in groups if g.name.strip() == "地下剧场"]
        return matches if len(matches) == 1 else []
    return [g for g in groups if str(g.id) in selected]


class StockExchangeMixin:
    def run_stock_quote_push_jobs(self, now):
        now = now.astimezone(BEIJING)
        if now.weekday() > 4:
            return
        def pending(settings, state):
            return [slot for slot in settings["quote_push_times"]
                    if 0 <= (now - datetime.combine(now.date(), time.fromisoformat(slot), BEIJING)).total_seconds() < 300
                    and f"{now.date()}:{slot}" not in state.get("quote_push_deliveries", {})]
        with self._session() as session:
            row = self._stock_record(session)
            settings = StockSettings.model_validate(row.settings).model_dump(mode="json")
            if (not settings["enabled"] or not settings["quote_push_enabled"]
                    or not pending(settings, row.state) or not stock_push_groups(session, settings)):
                return
        try:
            quotes = TencentStockFeed().quotes(self.stock_quote_symbols(), now)
        except (httpx.HTTPError, UnicodeError):
            return
        quotes = {s: q for s, q in quotes.items() if datetime.fromisoformat(q["time"]).astimezone(BEIJING).date() == now.date()}
        if not any(symbol in quotes for symbol in DEFAULT_SYMBOLS):
            return
        with self.transaction(), self._session() as session:
            self._lock_gameplay_gate(session)
            row = self._stock_record(session)
            settings = StockSettings.model_validate(row.settings).model_dump(mode="json")
            if not settings["enabled"] or not settings["quote_push_enabled"]:
                return
            state = deepcopy(row.state)
            stats = stock_holding_stats(state, quotes, settings["volatility_multiplier"])
            value = stats["holding_value"]
            value_text = f"{Decimal(value):.2f}" if value is not None else "待补齐"
            for slot in pending(settings, state):
                lines = [f"📈 股市定时播报 · {now:%m-%d} {slot}", benchmark_line(quotes.get("sh000300")),
                         f"持仓人数：{stats['holder_count']}人 · 持仓本金：{stats['holding_principal']}币",
                         f"持仓现值：{value_text}币", "股票行情："]
                for symbol in settings["symbols"]:
                    lines.append(quote_line(state["stock_codes"][symbol], public_stock_name(state, symbol),
                                            quotes.get(symbol), settings["volatility_multiplier"]))
                lines.append("发送 /股市 查看行情，/股市 行情 001 查看最大股东及持仓统计。")
                records = []
                for group in stock_push_groups(session, settings):
                    outbound = self.enqueue_system_outbound("\n".join(lines), group_chat_id=group.id, destination_chatroom_id=group.chatroom_id)
                    records.append({"group": str(group.id), "outbound": str(outbound.id)})
                if records:
                    state.setdefault("quote_push_deliveries", {})[f"{now.date()}:{slot}"] = records
            row.state = state

    def run_stock_jobs(self, now, refresh=False):
        now = now.astimezone(BEIJING)
        execute_pending(self, now)
        self.run_stock_quote_push_jobs(now)
        if now.weekday() > 4 or now.time() < time(15):
            return
        day = now.date().isoformat()
        minute = now.strftime("%H:%M")
        if not refresh and getattr(self, "_stock_job_next_check", now) > now:
            return
        if not refresh:
            self._stock_job_next_check = now + timedelta(seconds=STOCK_REPORT_RETRY_SECONDS)
        with self._session() as session:
            row = self._stock_record(session)
            settings = StockSettings.model_validate(row.settings)
            if not settings.enabled:
                return
            state = deepcopy(row.state)
            if capture_stock_close(state, settings.symbols, now):
                row.state = state
            if minute < settings.report_time:
                # Respect the configured send minute even if the close was
                # captured shortly before the report time.
                next_report = datetime.combine(now.date(), time.fromisoformat(settings.report_time), BEIJING)
                self._stock_job_next_check = next_report
                return
            if day in state["reports"] and not refresh:
                self._stock_job_next_check = datetime.combine(now.date() + timedelta(days=1), time(15), BEIJING)
                return
        try:
            quotes = TencentStockFeed().quotes(self.stock_quote_symbols(), now)
        except (httpx.HTTPError, UnicodeError):
            return
        if not any(datetime.fromisoformat(q["time"]).date() == now.date() and datetime.fromisoformat(q["time"]).hour >= 15 for q in quotes.values()):
            return
        with self.transaction(), self._session() as session:
            self._lock_gameplay_gate(session)
            row = self._stock_record(session)
            settings = StockSettings.model_validate(row.settings).model_dump(mode="json")
            state = deepcopy(row.state)
            if not settings["enabled"] or minute < settings["report_time"]:
                return
            existed = day in state["reports"]
            if existed and not refresh:
                return
            previous = state["reports"].get(max((d for d in state["reports"] if d < day), default=""), {})
            valid = {s: q for s, q in quotes.items() if datetime.fromisoformat(q["time"]).date().isoformat() == day and datetime.fromisoformat(q["time"]).hour >= 15}
            index = valid.get("sh000300")
            orders = [o for o in state["orders"].values() if o.get("done", "")[:10] == day]
            personal, values, earnings = {}, {}, []
            total_principal = 0
            for user in session.scalars(select(UserRecord)):
                uid = str(user.id)
                positions = [p for p in state["positions"].values() if p["user"] == uid and not p.get("sold")]
                own_orders = [o for o in orders if o["user"] == uid]
                if not positions and not own_orders:
                    continue
                complete = all(p["symbol"] in valid for p in positions)
                value = sum(proceeds(p, valid[p["symbol"]]["price"], settings["volatility_multiplier"]) for p in positions) if complete else None
                values[uid] = value
                total_principal += sum(p["amount"] for p in positions)
                opening = previous.get("values", {}).get(uid)
                if opening is None and not any(p["date"] < day for p in state["positions"].values() if p["user"] == uid):
                    opening = 0
                bought = sum(-o["paid"] for o in own_orders if o["action"] == "买入")
                sold = sum(o["paid"] for o in own_orders if o["action"] == "卖出")
                income = f"{value + sold - opening - bought:+d}" if value is not None and opening is not None else "待补齐"
                earnings.append((user.display_name, None if income == "待补齐" else int(income)))
                realized = sum(o["paid"] - o["amount"] for o in own_orders if o["action"] == "卖出")
                personal[uid] = f"📒 {day}摸鱼战报\n今日盈亏 {income}\n买入扣款 {bought}，卖出到账 {sold}\n今日卖出净收益 {realized:+d}\n收盘持仓现值 {format(value, '.2f') if value is not None else '待补齐'}\n下个交易日 {len(positions)} 笔符合 T+1"
            groups = {}
            complete = all(value is not None for value in values.values())
            total_value = sum(value or 0 for value in values.values())
            daily_complete = all(value is not None for _, value in earnings)
            daily_income = f"{sum(value or 0 for _, value in earnings):+d}" if daily_complete else "待补齐"
            bought_total = sum(-o["paid"] for o in orders if o["action"] == "买入")
            sold_total = sum(o.get("gross", o["paid"]) for o in orders if o["action"] == "卖出")
            fees = sum(o.get("fee", 0) for o in orders if o["action"] == "卖出")
            pool_quotes = [valid[s] for s in settings["symbols"] if s in valid]
            rising = sum(quote_change(q, settings["volatility_multiplier"]) > 0 for q in pool_quotes)
            falling = sum(quote_change(q, settings["volatility_multiplier"]) < 0 for q in pool_quotes)
            market = f"沪深300（大盘参考）· {index['change']}% {'↑' if Decimal(index['change']) > 0 else '↓' if Decimal(index['change']) < 0 else '➖'}" if index else "沪深300 · 待补齐"
            pool_line = f"股票池 · 🔴{rising}涨 🟢{falling}跌"
            if len(pool_quotes) < len(settings["symbols"]):
                pool_line += f" · {len(settings['symbols']) - len(pool_quotes)}只待补齐"
            holding_line = "总持仓或盈亏待补齐"
            if complete:
                profit = total_value - total_principal
                rate = Decimal(profit) / total_principal * 100 if total_principal else Decimal(0)
                holding_line = f"总持仓 {total_value} 币 · 盈亏 {profit:+d} 币（{rate:+.2f}%）"
            ranking = sorted(((name, value) for name, value in earnings if value is not None and value > 0), key=lambda item: (-item[1], item[0]))[:3]
            rank_lines = [f"{medal}{name} +{value}币" for medal, (name, value) in zip(("🥇", "🥈", "🥉"), ranking)]
            if not daily_complete:
                rank_lines = ["行情待补齐，榜单待生成"]
            elif not rank_lines:
                rank_lines = ["今日暂无盈利员工"]
            text = "\n".join([
                f"🔔 股市战报 · {day}", market, pool_line,
                f"💰 全体玩家今日合计{'赚了' if daily_income.startswith('+') else '亏了' if daily_income.startswith('-') else '盈亏'} {daily_income.lstrip('+-')} 币", holding_line,
                "🏆 今日收益前三", *rank_lines,
                f"📊 {len({o['user'] for o in orders})}人买卖{len(orders)}笔，共{bought_total + sold_total}币",
                f"卖出手续费共{fees}币",
            ])
            text += shareholder_report(session, state, day)
            for gid in dict.fromkeys([*settings["group_ids"], *(str(g.id) for g in stock_push_groups(session, settings))]):
                groups[gid] = text
                if settings["report_enabled"] and gid in {str(g.id) for g in stock_push_groups(session, settings)} and not existed:
                    outbound = self.enqueue_system_outbound(text, group_chat_id=UUID(gid), destination_chatroom_id=self.group_chat_destination(UUID(gid)))
                    state.setdefault("report_deliveries", []).append({"day": day, "group": gid, "outbound": str(outbound.id), "time": now.isoformat()})
            state["reports"][day] = {"groups": groups, "text": text, "personal": personal, "values": values,
                                     "volatility_multiplier": settings["volatility_multiplier"],
                                     "sell_fee_percent": settings["sell_fee_percent"]}
            row.state = state
        self._stock_job_next_check = datetime.combine(now.date() + timedelta(days=1), time(15), BEIJING)

    def _stock_record(self, session):
        dialect = session.get_bind().dialect.name
        insert = pg_insert if dialect == "postgresql" else sqlite_insert
        session.execute(insert(StockExchangeRecord).values(
            id=1, settings=StockSettings().model_dump(mode="json"),
            state={"pool": 0, "orders": {}, "positions": {}, "reports": {}},
        ).on_conflict_do_nothing(index_elements=["id"]))
        row = session.scalar(select(StockExchangeRecord).where(StockExchangeRecord.id == 1).with_for_update())
        state = deepcopy(row.state)
        if state.get("crowned_pool_version", 0) < 2:
            # The first 20 public numbers stay fixed. Positions and orders
            # remain keyed by the underlying symbols throughout the expansion.
            prior_codes = state.get("stock_codes", {})
            prior_symbols = dict.fromkeys([*row.settings["symbols"], *(p["symbol"] for p in state["positions"].values()), *prior_codes])
            codes = dict(PUBLIC_CODES)
            for symbol in prior_symbols:
                if symbol not in codes:
                    old_code = prior_codes.get(symbol)
                    codes[symbol] = f"旧{old_code}" if old_code and old_code.isdecimal() else old_code or symbol
            state.update(stock_codes=codes, crowned_pool_version=2, quote_pages={})
            row.settings = {**row.settings, "symbols": DEFAULT_SYMBOLS.copy(),
                            "paused_symbols": [s for s in row.settings.get("paused_symbols", []) if s in PUBLIC_CODES]}
        bind_founders(session, state)
        retire_naming_drafts(state)
        if state != row.state:
            row.state = state
        return row

    def get_stock_settings(self):
        with self._session() as session:
            row = self._stock_record(session)
            return {**StockSettings.model_validate(row.settings).model_dump(mode="json"), "pool_balance": row.state["pool"]}

    def set_stock_settings(self, data, actor="系统"):
        settings = StockSettings.model_validate(data).model_dump(mode="json")
        if settings["symbols"] != DEFAULT_SYMBOLS:
            raise ValueError(f"本期{len(DEFAULT_SYMBOLS)}支股票的标的与编号已固定，可按支暂停或恢复买入。")
        with self.transaction(), self._session() as session:
            row = self._stock_record(session)
            for group_id in settings["group_ids"]:
                if session.get(GroupChatRecord, UUID(group_id)) is None:
                    raise ValueError("目标群不存在")
            for gid in settings["report_group_ids"] or []:
                group = session.get(GroupChatRecord, UUID(gid))
                if group is None or group.deleted_at is not None or not group.listening_enabled or not group.announcements_enabled:
                    raise ValueError("推送接收群须已启用监听和接收公告")
            if not set(settings["paused_symbols"]).issubset(settings["symbols"]):
                raise ValueError("暂停买入的股票必须在股票池中")
            for user_id in settings["employee_ids"]:
                if session.get(UserRecord, UUID(user_id)) is None:
                    raise ValueError("试点员工不存在")
            state = deepcopy(row.state)
            state.setdefault("admin_log", []).append({"time": datetime.now(BEIJING).isoformat(), "action": "修改设置", "operator": actor, "before": row.settings, "after": settings})
            row.state = state
            row.settings = settings
        return self.get_stock_settings()

    def stock_quote_symbols(self):
        with self._session() as session:
            state = session.scalar(
                select(StockExchangeRecord.state).where(StockExchangeRecord.id == 1)
            ) or {}
            return sorted(set(DEFAULT_SYMBOLS) | {
                p["symbol"] for p in state.get("positions", {}).values() if not p.get("sold")
            } | {"sh000300"})

    def fund_stock_pool(self, amount, key, now, actor="系统"):
        if type(amount) is not int or not 1 <= amount <= 100000 or not key or len(key) > 100:
            raise ValueError("注资金额或幂等编号无效")
        with self.transaction(), self._session() as session:
            row = self._stock_record(session)
            state = deepcopy(row.state)
            funding = state.setdefault("funding", {})
            if key in funding:
                if funding[key]["amount"] != amount:
                    raise ValueError("注资编号已用于其他金额")
                return {"pool_balance": state["pool"], "replayed": True}
            state["pool"] += amount
            funding[key] = {"amount": amount, "time": now.isoformat()}
            state.setdefault("admin_log", []).append({"time": now.isoformat(), "action": "结算池注资", "operator": actor, "amount": amount, "key": key})
            row.state = state
            return {"pool_balance": state["pool"], "replayed": False}

    def stock_request(self, platform_id, args, now, quotes, group_id=None, direct=False, message_id=None, _order_id=None):
        now = now.astimezone(BEIJING)
        with self.transaction(), self._session() as session:
            self._lock_gameplay_gate(session)
            row = self._stock_record(session)
            settings = StockSettings.model_validate(row.settings)
            state = deepcopy(row.state)
            if settings.enabled and capture_stock_close(state, settings.symbols, now):
                row.state = deepcopy(state)
            user = session.scalar(select(UserRecord).where(UserRecord.platform_id == platform_id).with_for_update())
            args = normalize_stock_args(args)
            action = args[0] if args else "看盘"
            order_id = ("buy:" if action == "买入" else "sell:") + platform_id + ":" + str(message_id) if action in {"买入", "卖出"} and message_id else uuid4().hex
            order_id = _order_id or order_id
            if action in {"买入", "卖出"} and state["orders"].get(order_id, {}).get("done"):
                return state["orders"][order_id]["result"]
            query = action in {"看盘", "涨", "跌", "行情", "下一页", "上一页", "持仓", "战报", "流水", "规则"} or (action.isascii() and action.isdigit())
            if not direct and not query and str(group_id) not in row.settings["group_ids"]:
                return "本群尚未开放摸鱼交易所交易，请前往交易开放群。"
            if action in {"买入", "卖出", "持仓", "清仓", "一键清仓", "取消", "撤单", "委托"} and user is None:
                return "请先在群内发送 /入职 名字。"
            own = {} if user is None else {k: p for k, p in state["positions"].items() if p["user"] == str(user.id)}
            currency = self.get_game_settings().currency_name
            if action in {"清仓", "一键清仓"}:
                if len(args) > 2:
                    return "用法 /股市 清仓，或 /股市 清仓 001"
                symbols = list(dict.fromkeys(p["symbol"] for p in own.values() if not p.get("sold")))
                if len(args) == 2 and args[1] != "全部":
                    symbols = [symbol for symbol in symbols if args[1] in {
                        symbol, symbol[2:], state["stock_codes"].get(symbol)}]
                if not symbols:
                    return "暂无可清仓的股票。"
                results = []
                for symbol in symbols:
                    results.append(self.stock_request(
                        platform_id, ["卖出", state["stock_codes"][symbol], "全部"], now, quotes,
                        group_id=group_id, direct=direct,
                        message_id=f"{message_id}:clear:{symbol}" if message_id else None,
                    ))
                return "\n".join(results)
            if user is not None:
                result = pending_request(self, user, args or ["看盘"], state, settings, now, order_id)
                if result is not None:
                    row.state = state
                    return result
            if action == "规则":
                return PublicStockReply(f"所有已监听群可查询股市，买卖和冠名须在交易开放群操作。T+1；每日买入上限{settings.daily_limit}币，持仓本金上限{settings.holding_limit}币，卖出手续费{fee_percent_text(settings.sell_fee_percent)}%。")
            if action == "流水":
                if user is None:
                    return "请先在群内发送 /入职 名字。"
                orders = sorted((o for o in state["orders"].values() if o.get("done") and o["user"] == str(user.id)), key=lambda o: o["done"], reverse=True)[:10]
                return "\n".join(["📒 我的股市流水", *(f"{o['done'][:19]} {o['action']} {state['stock_codes'].get(o['symbol'], o['symbol'])} · 到账/扣款{o['paid']:+}币" for o in orders)]) if orders else "暂无个人股市流水。"
            if action == "持仓":
                holdings = {}
                for position in own.values():
                    if not position.get("sold"):
                        holdings.setdefault(position["symbol"], []).append(position)
                if not holdings:
                    return HoldingsReply(f"{user.display_name}，你还没有在持股票。",
                        f"{user.display_name}，你的摸鱼持仓如下：\n-总持仓: 0.00{currency}\n-持仓盈亏: +0.00{currency}（+0.00%）")
                lines = []
                total, principal = 0, 0
                complete = True
                for index, (symbol, positions) in enumerate(holdings.items(), 1):
                    quote = quotes.get(symbol)
                    value = decimal_value(sum((position_value_fraction(p, quote["price"], settings.volatility_multiplier) for p in positions), Fraction(0))) if quote else None
                    cost_basis = decimal_value(sum((position_cost_basis(p) for p in positions), Fraction(0)))
                    principal += cost_basis
                    complete = complete and value is not None
                    total += value or 0
                    rate = f"{(value - cost_basis) / cost_basis * 100:+.2f}%" if value is not None and cost_basis else "待补齐"
                    shares_fraction = sum((position_shares_fraction(p) for p in positions), Fraction(0))
                    shares = decimal_value(shares_fraction)
                    purchase_value = sum((position_shares_fraction(p) * Fraction(p["price"]) for p in positions), Fraction(0))
                    average_price = f"¥{decimal_value(purchase_value / shares_fraction):.2f}" if shares_fraction else "待补齐"
                    cost_text = format(cost_basis, '.0f' if cost_basis == cost_basis.to_integral_value() else '.2f')
                    code = state["stock_codes"][symbol]
                    name = public_stock_name(state, symbol, positions[0]["name"])
                    label = ""
                    if symbol not in PUBLIC_CODES:
                        label = f" · 仅可卖出：/股市 卖出 {code} 全部"
                    elif current_holder(state, symbol) == str(user.id):
                        label = " · 👑 最大股东"
                    lines.append(f"[{index}] {name}（{code}）持股 {shares:.4f} · 均价 {average_price} · 本金 {cost_text} · 现值 {format(value, '.2f') if value is not None else '待补齐'}（{rate}）{label}")
                summary = [
                    f"{user.display_name}，你的摸鱼持仓如下：",
                    f"-总持仓: {total:.2f}{currency}" if complete else "-总持仓: 待补齐",
                    f"-持仓盈亏: {total - principal:+.2f}{currency}（{Decimal(total - principal) / principal * 100:+.2f}%）" if complete and principal else "-持仓盈亏: 待补齐",
                    "-持有股票:",
                ]
                return HoldingsReply("\n".join(summary + lines + [f"现值为扣除卖出手续费前的金额，卖出收取 {fee_percent_text(settings.sell_fee_percent)}% 手续费，扣费后到账向下取整。"]), "\n".join(summary[:3]))
            if action == "战报":
                day = args[1] if len(args) > 1 else max(state["reports"], default="")
                report = state["reports"].get(day)
                if report is None:
                    return "该交易日战报尚未生成。"
                if direct:
                    return report["personal"].get(str(user.id), "该交易日没有个人股市记录。") if user else "请先入职。"
                text = report.get("text") or next(iter(report["groups"].values()), None)
                return PublicStockReply(text) if text else "该交易日战报尚未生成。"
            if action in {"涨", "跌"} or action == "行情" and len(args) == 1:
                if action in {"涨", "跌"} and (len(args) > 2 or len(args) == 2 and args[1] not in {"5", "10"}):
                    return f"用法 /股市 {action}，或 /股市 {action} 10"
                count = int(args[1]) if action in {"涨", "跌"} and len(args) == 2 else 5
                ranked = sorted(
                    (symbol for symbol in settings.symbols if quotes.get(symbol)),
                    key=lambda symbol: quote_change(quotes[symbol], settings.volatility_multiplier),
                    reverse=True,
                )
                if not ranked:
                    return "行情待补齐，暂无法查询涨跌排行。"
                lines = [f"📈 摸鱼交易所 · 查询{now:%m-%d %H:%M:%S}", benchmark_line(quotes.get("sh000300"))]
                sections = []
                if action in {"涨", "行情"}:
                    sections.append(("涨幅", ranked[:count]))
                if action in {"跌", "行情"}:
                    lowest = sorted(ranked, key=lambda symbol: quote_change(quotes[symbol], settings.volatility_multiplier))
                    sections.append(("跌幅", lowest[:count]))
                for label, symbols in sections:
                    lines.append(f"{label}前{len(symbols)}")
                    for index, symbol in enumerate(symbols, 1):
                        change = quote_change(quotes[symbol], settings.volatility_multiplier)
                        lines.append(f"{index}. {public_stock_name(state, symbol)}（{state['stock_codes'][symbol]}） · {change:+.2f}%")
                missing = len(settings.symbols) - len(ranked)
                if missing:
                    lines.append(f"{missing}支股票行情待补齐，暂未参与排行。")
                return PublicStockReply("\n".join(lines))
            if action in {"看盘", "行情", "下一页", "上一页"} or action.isascii() and action.isdigit():
                selected = settings.symbols
                if action == "行情":
                    if len(args) != 2:
                        return "用法 /股市 行情 001"
                    selected = [s for s in state["stock_codes"] if args[1] in {s[2:], s, state["stock_codes"][s]}]
                    if not selected:
                        return "该股票尚未加入股票池。"
                market_line = benchmark_line(quotes.get("sh000300"))
                heading = [market_line]
                if action == "行情":
                    symbol = selected[0]
                    code = state["stock_codes"][symbol]
                    name = public_stock_name(state, symbol, quotes.get(symbol, {}).get("name"))
                    line = quote_line(code, name, quotes.get(symbol), settings.volatility_multiplier)
                    stats = stock_holding_stats(state, quotes, settings.volatility_multiplier, symbol)
                    detail = ["📈 摸鱼交易所", *heading, line,
                              f"当前总持仓：{Decimal(stats['holding_shares']):.4f}股 · 持仓人数：{stats['holder_count']}人",
                              f"持仓本金：{stats['holding_principal']}币 · 持仓现值：{stats['holding_value'] or '待补齐'}币",
                              f"最大股东持仓：{Decimal(stats['largest_holder_shares']):.4f}股"]
                    if symbol in PUBLIC_CODES:
                        profile = stock_profile(state, code)
                        if profile["name"] != OPEN_NAME:
                            if profile.get("owner_name"):
                                detail.append(f"冠名者：{profile['owner_name']}")
                            if profile.get("description"):
                                detail.append(f"命名说明：{profile['description']}")
                            detail.append(f"专属收藏品：{profile.get('gift') or '待设置'}")
                        else:
                            detail.append("持有「股票冠名卡」后发送 /股票冠名 编号 名称 收藏品，成功即生效。")
                        detail.append(shareholder_detail(session, state, symbol, now, str(user.id) if user else None))
                    else:
                        detail.append("原股票池持仓仅可卖出。")
                    return PublicStockReply("\n".join(part for part in detail if part))
                def holding_line(symbol):
                    stats = stock_holding_stats(state, quotes, settings.volatility_multiplier, symbol)
                    holder_id = current_holder(state, symbol)
                    employee = session.get(UserRecord, UUID(holder_id)) if holder_id else None
                    holder = employee.display_name if employee else "已删除员工" if holder_id else "暂无"
                    value = stats["holding_value"]
                    total = f"{Decimal(value):.2f}{currency}" if value is not None else "待补齐"
                    return f"最大股东 {holder} | 持仓人数 {stats['holder_count']}人 | 持仓总额 {total}"

                messages = stock_quote_pages(selected, state, quotes, settings.volatility_multiplier,
                                            heading, now.strftime("%m-%d %H:%M:%S"), holding_line)
                cursors = state.setdefault("quote_pages", {})
                cursor_key = f"{group_id if not direct else 'direct'}:{platform_id}"
                previous = min(max(cursors.get(cursor_key, 1), 1), len(messages))
                page = int(action) if action.isascii() and action.isdigit() else previous + (1 if action == "下一页" else -1 if action == "上一页" else 0)
                if action == "看盘":
                    page = 1
                if page < 1 or page > len(messages):
                    return f"已是{'第一页' if page < 1 else '最后一页'}，共 {len(messages)} 页。发送 /股市 1 查看第一页。"
                cursors[cursor_key] = page
                row.state = state
                if user is not None and not direct:
                    from .newcomer import record_task
                    record_task(session, user.id, "v2:2-2", now,
                                f"stock-view:{message_id or now.isoformat()}")
                return PublicStockReply(messages[page - 1])
            if action not in {"买入", "卖出"}:
                return "发送 /帮助 股市 查看买卖方法。"
            if action == "卖出" and len(args) == 3:
                symbol = next((s for s, code in state["stock_codes"].items() if args[1] in {s, s[2:], code}), None)
                if symbol is None or (args[2] != "全部" and (not args[2].isascii() or not args[2].isdigit() or int(args[2]) < 1)):
                    return "用法 /股市 卖出 001 正整数金额，或 /股市 卖出 001 全部"
                quote = quotes.get(symbol)
                if not settings.enabled:
                    return "摸鱼交易所已暂停成交。"
                if quote is None or not tradable(quote, now, settings.freshness_seconds):
                    return "现在暂时不能交易，可能处于休市或行情未更新。交易日 9:30—11:30、13:00—15:00 可交易。"
                positions = sorted(
                    ((number, p) for number, p in own.items() if p["symbol"] == symbol and not p.get("sold") and p["date"] < now.date().isoformat()),
                    key=lambda item: (item[1]["date"], item[0]),
                )
                price = Decimal(quote["price"])
                available = sum((position_value_fraction(p, price, settings.volatility_multiplier) for _, p in positions), Fraction(0))
                sell_all = args[2] == "全部"
                requested = available if sell_all else Fraction(args[2])
                if not positions or (available <= 0 and not sell_all):
                    return "这只股票暂无可卖部分。当天买的股票，下个交易日才能卖出。"
                if requested > available:
                    return f"可卖金额不足，当前扣费前可卖 {decimal_value(available):.2f} {currency}。"
                gross = requested.numerator // requested.denominator
                if gross < 1 and not sell_all:
                    return "可卖金额不足 1 币，请稍后再卖。"
                gross, fee, paid = settle_gross(gross, settings.sell_fee_percent)
                if state["pool"] < paid:
                    return "结算资金暂不足，持仓保留，请稍后再卖。"
                remaining = requested
                basis = 0
                previous_holder = current_holder(state, symbol) if symbol in PUBLIC_CODES else None
                for number, p in positions:
                    value = position_value_fraction(p, price, settings.volatility_multiplier)
                    if remaining <= 0 and not sell_all:
                        break
                    portion = min(remaining, value)
                    record = state["positions"][number]
                    if portion == value:
                        basis += p["amount"]
                        record["sold"] = now.isoformat()
                    else:
                        original_shares = position_shares_fraction(p)
                        allocated = int(Fraction(p["amount"]) * portion / value)
                        basis += allocated
                        # Preserve the exact residual ratios so another sale cannot
                        # lose a coin when a repeating decimal is rounded down.
                        record["remaining_cost_basis"] = str(position_cost_basis(p) * (value - portion) / value)
                        record["amount"] -= allocated
                        remaining_shares = original_shares * (value - portion) / value
                        record["remaining_shares_fraction"] = str(remaining_shares)
                        record["remaining_shares"] = str(decimal_value(remaining_shares))
                    remaining -= portion
                state["pool"] -= paid
                name = public_stock_name(state, symbol, quote["name"])
                result = f"✅ 卖出成功\n{name}（{state['stock_codes'][symbol]}）· 卖出 {gross} 币\n手续费 {fee} 币，到账 {paid} 币（费率 {fee_percent_text(settings.sell_fee_percent)}%，到账向下取整）。"
                if symbol in PUBLIC_CODES:
                    result += record_trade_holder(session, state, symbol, previous_holder, now, str(user.id))
                state["orders"][order_id] = {
                    "user": str(user.id), "action": "卖出", "symbol": symbol, "name": name,
                    "price": quote["price"], "quote_time": quote["time"], "amount": basis,
                    "volatility_multiplier": settings.volatility_multiplier,
                    "sell_fee_percent": settings.sell_fee_percent,
                    "gross": gross, "fee": fee, "paid": paid, "done": now.isoformat(), "result": result,
                }
                self._apply_balance_change(user, paid, "stock_sell", now, memo=f"股市订单 {order_id} {symbol}")
                row.state = state
                return result
            if action in {"买入", "卖出"}:
                if action == "买入":
                    if len(args) != 3 or not args[2].isascii() or not args[2].isdigit():
                        return "用法 /股市 买入 001 20（投入 20 摸鱼币）"
                    symbol = next((s for s in settings.symbols if args[1] in {s, s[2:], state["stock_codes"][s]}), None)
                    amount = int(args[2])
                    if symbol is None or not 1 <= amount <= 10000:
                        return "请选择股票池中的股票，投入金额须为 1 至 10000 的整数。"
                    quote = quotes.get(symbol)
                    if quote is None:
                        return "行情待补齐，本次未成交。"
                    shares = str(Decimal(amount) / Decimal(quote["price"]))
                    position_id = None
                else:
                    position_id = args[1].removeprefix("H") if len(args) == 2 else ""
                    position = own.get(position_id)
                    if not position or position.get("sold"):
                        return "未找到属于你的在持股票。"
                    symbol, amount = position["symbol"], position["amount"]
                order = {"user": str(user.id), "action": action, "symbol": symbol, "amount": amount, "position": position_id}
                if action == "买入":
                    order["shares"] = f"{Decimal(shares):.4f}"
                    order["yuan_per_coin"] = 1
                    order["purchase_mode"] = "amount"
            quote = quotes.get(order["symbol"])
            if quote is None or not tradable(quote, now, settings.freshness_seconds):
                return "现在暂时不能交易，可能处于休市或行情未更新。交易日 9:30—11:30、13:00—15:00 可交易。"
            if not settings.enabled:
                return "摸鱼交易所已暂停成交。"
            if order["action"] == "买入":
                if not settings.buy_enabled or order["symbol"] not in settings.symbols or order["symbol"] in settings.paused_symbols:
                    return "当前未开放这笔买入。"
                if not settings.group_ids:
                    return "请先配置试点群。"
                holding = sum(p["amount"] for p in own.values() if not p.get("sold"))
                daily_bought = sum(-o["paid"] for o in state["orders"].values()
                                   if o["user"] == str(user.id) and o["action"] == "买入"
                                   and o.get("done", "")[:10] == now.date().isoformat())
                if daily_bought + order["amount"] > settings.daily_limit:
                    return f"今天还能买入 {max(0, settings.daily_limit - daily_bought)} 币，请减少金额。"
                reserved = sum(item["frozen"] for item in state.get("pending_orders", {}).values()
                               if item["user"] == str(user.id))
                if holding + reserved + order["amount"] > settings.holding_limit:
                    return f"持有股票的买入金额不能超过 {settings.holding_limit} 币，先卖出一些再买吧。"
                if user.balance < order["amount"]:
                    return f"余额不足，本次需要 {order['amount']} {currency}。"
            else:
                position = own.get(order["position"])
                if not position or position.get("sold"):
                    return "该持仓已卖出。"
                if position["date"] >= now.date().isoformat():
                    return "这部分股票是今天买的，下个交易日才能卖出。"
            symbol = order["symbol"]
            name = public_stock_name(state, symbol, quote["name"])
            order = {**order, "price": quote["price"], "name": name, "quote_time": quote["time"],
                     "volatility_multiplier": settings.volatility_multiplier,
                     "sell_fee_percent": settings.sell_fee_percent}
            previous_holder = current_holder(state, symbol) if symbol in PUBLIC_CODES else None
            if order["action"] == "买入":
                number = uuid4().hex[:12]
                state["positions"][number] = {**order, "date": now.date().isoformat(), "group": str(settings.group_ids[0])}
                order["holding_id"] = number
                paid = -order["amount"]
                state["pool"] += order["amount"]
                result = f"✅ 买入成功\n{name}（{state['stock_codes'][symbol]}）· 花费 {order['amount']} 币\n下个交易日可卖出。\n查看股票：/我的持仓"
            else:
                gross, fee, paid = sale_settlement(position, order["price"], settings.volatility_multiplier, settings.sell_fee_percent)
                if state["pool"] < paid:
                    return "结算资金暂不足，持仓保留，请稍后重新获取卖出报价。"
                state["pool"] -= paid
                state["positions"][order["position"]]["sold"] = now.isoformat()
                order["gross"], order["fee"] = gross, fee
                result = f"✅ 卖出成功\n{name}（{state['stock_codes'][symbol]}）· 卖出 {gross} 币\n手续费 {fee} 币，到账 {paid} 币（费率 {fee_percent_text(settings.sell_fee_percent)}%，到账向下取整）。"
            if symbol in PUBLIC_CODES:
                result += record_trade_holder(session, state, symbol, previous_holder, now, str(user.id))
            self._apply_balance_change(user, paid, "stock_buy" if paid < 0 else "stock_sell", now, memo=f"股市订单 {order_id} {order['symbol']}")
            order["done"], order["paid"] = now.isoformat(), paid
            order["result"] = result
            state["orders"][order_id] = order
            row.state = state
            return result
    def stock_admin_snapshot(self, now):
        from .schema import GroupChatRecord, OutboundRecord
        now = now.astimezone(BEIJING)
        try:
            quotes = TencentStockFeed().quotes(self.stock_quote_symbols(), now)
            feed_error = None
        except (httpx.HTTPError, UnicodeError) as error:
            quotes, feed_error = {}, "行情暂不可用，请稍后刷新"
        with self._session() as session:
            row = self._stock_record(session)
            state, settings = deepcopy(row.state), StockSettings.model_validate(row.settings).model_dump(mode="json")
            users = {str(u.id): u for u in session.scalars(select(UserRecord))}
            orders = [{**o, "id": key, "employee": users[o['user']].display_name if o['user'] in users else "已删除员工"}
                      for key, o in state['orders'].items() if o.get('done')]
            today = [o for o in orders if o['done'][:10] == now.date().isoformat()]
            holdings = []
            for key, p in state['positions'].items():
                if p.get('sold'):
                    continue
                symbol = p['symbol']
                q = quotes.get(symbol)
                value = position_value(p, q['price'], settings['volatility_multiplier']) if q else None
                cost_basis = decimal_value(position_cost_basis(p))
                holdings.append({**p, 'id': key, 'code': state['stock_codes'][symbol],
                    'name': public_stock_name(state, symbol, p.get('name')),
                    'employee': users[p['user']].display_name if p['user'] in users else '已删除员工',
                    'cost_basis': str(cost_basis),
                    'value': str(value) if value is not None else None,
                    'profit': str(value - cost_basis) if value is not None else None,
                    'can_sell': p['date'] < now.date().isoformat()})
            deliveries = []
            for d in state.get('report_deliveries', []):
                outbound = session.get(OutboundRecord, UUID(d['outbound']))
                deliveries.append({**d, 'status': outbound.status if outbound else 'unknown',
                                   'attempts': outbound.attempt_count if outbound else 0})
            complete = all(p['value'] is not None for p in holdings)
            clock = now.time().replace(tzinfo=None)
            market_open = now.weekday() < 5 and (time(9,30) <= clock < time(11,30) or time(13) <= clock < time(15))
            groups = [{'id': str(g.id), 'name': g.name} for g in session.scalars(select(GroupChatRecord).where(GroupChatRecord.deleted_at.is_(None)))]
            stocks = []
            for symbol in settings["symbols"]:
                quote = quotes.get(symbol)
                stocks.append({
                    **(quote or {}),
                    "symbol": symbol,
                    "code": state["stock_codes"][symbol],
                    "name": public_stock_name(state, symbol),
                    "underlying_name": quote["name"] if quote else SAMPLE_NAMES[symbol],
                    "paused": symbol in settings["paused_symbols"],
                    "raw_change": quote["change"] if quote else None,
                    "change": str(quote_change(quote, settings["volatility_multiplier"])) if quote else None,
                    **shareholder_status(session, state, symbol, now),
                    **stock_holding_stats(state, quotes, settings["volatility_multiplier"], symbol),
                })
            return {
                'settings': {**settings, 'pool_balance': state['pool']}, 'groups': groups,
                'push_group_ids': [str(g.id) for g in stock_push_groups(session, settings)],
                'quote_push_deliveries': [{**d, 'slot': slot, 'status': outbound.status if outbound else 'unknown'}
                    for slot, records in state.get('quote_push_deliveries', {}).items() for d in records
                    for outbound in [session.get(OutboundRecord, UUID(d['outbound']))]],
                'benchmark_line': benchmark_line(quotes.get('sh000300')),
                'quote_page_size': STOCK_QUOTE_PAGE_SIZE,
                'query_time': now.strftime('%m-%d %H:%M:%S'),
                'summary': {'traders': len({o['user'] for o in today}), 'trades': len(today),
                    'bought': sum(-o['paid'] for o in today if o['action']=='买入'),
                    'sold': sum(o.get('gross',o['paid']) for o in today if o['action']=='卖出'),
                    'fees': sum(o.get('fee',0) for o in today), 'holders': len({p['user'] for p in holdings}),
                    'principal': sum(p['amount'] for p in holdings),
                    'value': str(sum(Decimal(p['value']) for p in holdings)) if complete else None,
                    'pool': state['pool'], 'status': '已暂停' if not settings['enabled'] else '交易中' if market_open else '休市',
                    'quote_time': max((q['time'] for q in quotes.values()),default=None), 'feed_error':feed_error},
                'stocks': stocks,
                'benefit_usage': recent_benefit_usage(session, state),
                'orders': sorted(orders,key=lambda o:o['done'],reverse=True), 'holdings':holdings,
                'employees':[{'id':uid,'name':u.display_name,'number':u.employee_number,'balance':u.balance,
                    'daily_bought':sum(-o['paid'] for o in today if o['user']==uid and o['action']=='买入')} for uid,u in users.items()],
                'reports':[{'day':day,'text':r.get('text') or next(iter(r['groups'].values()),''),'deliveries':[d for d in deliveries if d['day']==day]}
                           for day,r in sorted(state['reports'].items(),reverse=True)],
                'funding':[{'key':key,**value} for key,value in state.get('funding',{}).items()],
                'log':state.get('admin_log',[])[-200:][::-1],
            }

    def stock_admin_send_report(self, request, now):
        from .schema import OutboundRecord
        day, gid, key = request.get('day'), request.get('group'), request.get('key')
        if not isinstance(key, str) or not 1 <= len(key) <= 100:
            raise ValueError('请求编号无效')
        with self.transaction(), self._session() as session:
            self._lock_gameplay_gate(session)
            row = self._stock_record(session)
            state = deepcopy(row.state)
            if key in state.setdefault('report_send_keys', {}):
                return state['report_send_keys'][key]
            if gid not in {str(g.id) for g in stock_push_groups(session, row.settings)} or day not in state['reports']:
                raise ValueError('请选择推送接收群和已生成战报')
            history = [d for d in state.get('report_deliveries',[]) if d['day']==day and d['group']==gid]
            if history:
                last = session.get(OutboundRecord, UUID(history[-1]['outbound']))
                if last and last.status in {'pending','leased','held_performance'}:
                    raise ValueError('战报仍在发送队列，请勿重复提交')
                if last and last.status != 'failed' and request.get('confirm_resend') is not True:
                    raise ValueError('该群已有发送记录，请确认后补发')
            text = state['reports'][day].get('text') or state['reports'][day]['groups'].get(gid) or next(iter(state['reports'][day]['groups'].values()),None)
            if not text:
                raise ValueError('战报内容为空')
            outbound = self.enqueue_system_outbound(text,group_chat_id=UUID(gid),destination_chatroom_id=self.group_chat_destination(UUID(gid)))
            state.setdefault('report_deliveries',[]).append({'day':day,'group':gid,'outbound':str(outbound.id),'time':now.isoformat()})
            state.setdefault('admin_log',[]).append({'time':now.isoformat(),'action':'补发战报','operator':request.get('_actor','系统'),'day':day,'group':gid})
            result={'queued':True,'outbound':str(outbound.id)}
            state['report_send_keys'][key]=result
            row.state=state
            return result
