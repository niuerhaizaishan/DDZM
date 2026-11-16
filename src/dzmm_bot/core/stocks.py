"""Small, serialized stock pilot using the existing wallet and outbound queue."""

from copy import deepcopy
from datetime import datetime, timedelta, time
from decimal import Decimal, InvalidOperation, ROUND_FLOOR
import re
from threading import Lock
from uuid import UUID, uuid4

import httpx
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .schema import BEIJING, StockExchangeRecord, UserRecord


DEFAULT_SYMBOLS = [
    "sh600519", "sz000858", "sh600036", "sh601398", "sh601318", "sh600900",
    "sz000333", "sz000651", "sz002594", "sz300750", "sh601899", "sh600030",
    "sh601288", "sh601939", "sh601988", "sh600028", "sh601857", "sh600050",
    "sh601728", "sh600941", "sh601088", "sh600188", "sh600031", "sz000425",
    "sh600104", "sh601633", "sz000063", "sz002415", "sz002475", "sz000725",
    "sh600690", "sh600887", "sh603288", "sh600309", "sh600276", "sh601668",
]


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
    freshness_seconds: int = Field(default=15, ge=5, le=60, strict=True)
    report_enabled: StrictBool = False
    report_time: str = "15:15"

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
            timestamp = datetime.strptime(fields[30], "%Y%m%d%H%M%S").replace(tzinfo=BEIJING)
            if not price.is_finite() or price <= 0 or not previous.is_finite() or previous <= 0:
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


def proceeds(position, price):
    if "remaining_shares" in position:
        return int((Decimal(position["remaining_shares"]) * Decimal(price) / Decimal(position.get("yuan_per_coin", 1))).to_integral_value(rounding=ROUND_FLOOR))
    if position.get("purchase_mode") == "amount":
        return int((Decimal(position["amount"]) * Decimal(price) / Decimal(position["price"])).to_integral_value(rounding=ROUND_FLOOR))
    if "shares" in position:
        return int((Decimal(position["shares"]) * Decimal(price) / Decimal(position.get("yuan_per_coin", 1))).to_integral_value(rounding=ROUND_FLOOR))
    return int((Decimal(position["amount"]) * Decimal(price) / Decimal(position["price"])).to_integral_value(rounding=ROUND_FLOOR))


def position_shares(position):
    if "remaining_shares" in position:
        return Decimal(position["remaining_shares"])
    if position.get("purchase_mode") == "amount" or "shares" not in position:
        return Decimal(position["amount"]) * Decimal(position.get("yuan_per_coin", 1)) / Decimal(position["price"])
    return Decimal(position["shares"])


def sale_settlement(position, price):
    gross = proceeds(position, price)
    net = gross * 90 // 100
    return gross, gross - net, net


def stock_display_name(name):
    name = "".join(name.split())
    return name if len(name) <= 1 else name[0] + "*" + name[-1]


def quote_line(stock_code, quote):
    if quote is None:
        return f"（{stock_code}）行情待补齐"
    change = Decimal(quote["change"])
    marker, arrow = ("🔴", "↑") if change > 0 else ("🟢", "↓") if change < 0 else ("⚪", "➖")
    return f"{marker}{stock_display_name(quote['name'])}（{stock_code}） · ¥{quote['price']} · {change:+.2f}% {arrow}"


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


class StockExchangeMixin:
    def run_stock_jobs(self, now, refresh=False):
        now = now.astimezone(BEIJING)
        settings = self.get_stock_settings()
        if not settings["enabled"] or now.weekday() > 4 or now.strftime("%H:%M") < settings["report_time"]:
            return
        day = now.date().isoformat()
        with self._session() as session:
            if day in self._stock_record(session).state["reports"] and not refresh:
                return
        try:
            quotes = TencentStockFeed().quotes(self.stock_quote_symbols(), now)
        except (httpx.HTTPError, UnicodeError):
            return
        if not any(datetime.fromisoformat(q["time"]).date() == now.date() and datetime.fromisoformat(q["time"]).hour >= 15 for q in quotes.values()):
            return
        with self.transaction(), self._session() as session:
            row = self._stock_record(session)
            state = deepcopy(row.state)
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
                value = sum(proceeds(p, valid[p["symbol"]]["price"]) for p in positions) if complete else None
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
            rising = sum(Decimal(q["change"]) > 0 for q in pool_quotes)
            falling = sum(Decimal(q["change"]) < 0 for q in pool_quotes)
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
            for gid in settings["group_ids"]:
                groups[gid] = text
                if settings["report_enabled"] and str(gid) in (settings.get("report_group_ids") if settings.get("report_group_ids") is not None else settings["group_ids"]) and not existed:
                    outbound = self.enqueue_system_outbound(text, group_chat_id=UUID(gid), destination_chatroom_id=self.group_chat_destination(UUID(gid)))
                    state.setdefault("report_deliveries", []).append({"day": day, "group": gid, "outbound": str(outbound.id), "time": now.isoformat()})
            state["reports"][day] = {"groups": groups, "personal": personal, "values": values}
            row.state = state

    def _stock_record(self, session):
        dialect = session.get_bind().dialect.name
        insert = pg_insert if dialect == "postgresql" else sqlite_insert
        session.execute(insert(StockExchangeRecord).values(
            id=1, settings=StockSettings().model_dump(mode="json"),
            state={"pool": 0, "orders": {}, "positions": {}, "reports": {}},
        ).on_conflict_do_nothing(index_elements=["id"]))
        row = session.scalar(select(StockExchangeRecord).where(StockExchangeRecord.id == 1).with_for_update())
        state = deepcopy(row.state)
        codes = state.setdefault("stock_codes", {})
        symbols = row.settings["symbols"] + [p["symbol"] for p in state["positions"].values()]
        for symbol in symbols:
            if symbol not in codes:
                codes[symbol] = f"{max((int(value) for value in codes.values()), default=0) + 1:03d}"
        if state != row.state:
            row.state = state
        return row

    def get_stock_settings(self):
        with self._session() as session:
            row = self._stock_record(session)
            return {**row.settings, "pool_balance": row.state["pool"]}

    def set_stock_settings(self, data, actor="系统"):
        settings = StockSettings.model_validate(data).model_dump(mode="json")
        with self.transaction(), self._session() as session:
            row = self._stock_record(session)
            for group_id in settings["group_ids"]:
                from .schema import GroupChatRecord
                if session.get(GroupChatRecord, UUID(group_id)) is None:
                    raise ValueError("目标群不存在")
            if settings["report_group_ids"] is not None and not set(settings["report_group_ids"]).issubset(settings["group_ids"]):
                raise ValueError("战报接收群必须为已开放群")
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
            row = self._stock_record(session)
            return sorted(set(row.settings["symbols"]) | {
                p["symbol"] for p in row.state["positions"].values() if not p.get("sold")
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

    def stock_request(self, platform_id, args, now, quotes, group_id=None, direct=False, message_id=None):
        now = now.astimezone(BEIJING)
        with self.transaction(), self._session() as session:
            row = self._stock_record(session)
            settings = StockSettings.model_validate(row.settings)
            state = deepcopy(row.state)
            user = session.scalar(select(UserRecord).where(UserRecord.platform_id == platform_id).with_for_update())
            action = args[0] if args else "看盘"
            order_id = ("buy:" if action == "买入" else "sell:") + platform_id + ":" + str(message_id) if action in {"买入", "卖出"} and message_id else uuid4().hex
            if action in {"买入", "卖出"} and state["orders"].get(order_id, {}).get("done"):
                return state["orders"][order_id]["result"]
            if not direct and str(group_id) not in row.settings["group_ids"]:
                return "本群尚未开放摸鱼交易所。"
            if action in {"买入", "卖出", "持仓"} and user is None:
                return "请先在群内发送 /入职 名字。"
            own = {} if user is None else {k: p for k, p in state["positions"].items() if p["user"] == str(user.id)}
            currency = self.get_game_settings().currency_name
            if action == "持仓":
                holdings = [(number, position) for number, position in own.items() if not position.get("sold")]
                if not holdings:
                    return f"{user.display_name}，你还没有在持股票。"
                lines = []
                total, principal = 0, 0
                complete = True
                for index, (number, position) in enumerate(holdings, 1):
                    quote = quotes.get(position["symbol"])
                    value = position_shares(position) * Decimal(quote["price"]) / Decimal(position.get("yuan_per_coin", 1)) if quote else None
                    principal += position["amount"]
                    complete = complete and value is not None
                    total += value or 0
                    rate = f"{Decimal(value - position['amount']) / position['amount'] * 100:+.2f}%" if value is not None else "待补齐"
                    shares = position_shares(position)
                    lines.append(f"[{index}] {stock_display_name(position['name'])}（{state['stock_codes'][position['symbol']]}）持股 {shares:.4f} · 本金 {position['amount']} · 现值 {format(value, '.2f') if value is not None else '待补齐'}（{rate}）\n持仓编号 H{number}")
                summary = [
                    f"{user.display_name}，你的摸鱼持仓如下：",
                    f"-总持仓: {total:.2f}{currency}" if complete else "-总持仓: 待补齐",
                    f"-持仓盈亏: {total - principal:+.2f}{currency}（{Decimal(total - principal) / principal * 100:+.2f}%）" if complete else "-持仓盈亏: 待补齐",
                    "-持有股票:",
                ]
                return "\n".join(summary + lines + ["现值为扣除卖出手续费前的金额，卖出收取10%手续费。"])
            if action == "战报":
                day = args[1] if len(args) > 1 else max(state["reports"], default="")
                report = state["reports"].get(day)
                if report is None:
                    return "该交易日战报尚未生成。"
                if direct:
                    return report["personal"].get(str(user.id), "该交易日没有个人股市记录。") if user else "请先入职。"
                return report["groups"].get(str(group_id), "该交易日没有本群战报。")
            if action in {"看盘", "行情", "下一页", "上一页"} or action.isascii() and action.isdigit():
                selected = settings.symbols
                if action == "行情":
                    if len(args) != 2:
                        return "用法 /股市 行情 001"
                    selected = [s for s in settings.symbols if args[1] in {s[2:], s, state["stock_codes"][s]}]
                    if not selected:
                        return "该股票尚未加入股票池。"
                footer = []
                if action != "行情":
                    pages = (len(selected) + 8) // 9
                    cursors = state.setdefault("quote_pages", {})
                    cursor_key = f"{group_id if not direct else 'direct'}:{platform_id}"
                    page = int(action) if action.isascii() and action.isdigit() else cursors.get(cursor_key, 1) + (1 if action == "下一页" else -1 if action == "上一页" else 0)
                    if action == "看盘":
                        page = 1
                    if page < 1 or page > pages:
                        return f"已是{'第一页' if page < 1 else '最后一页'}，共 {pages} 页。发送 /股市 1 查看第一页。"
                    cursors[cursor_key] = page
                    row.state = state
                    selected = selected[(page - 1) * 9:page * 9]
                    navigation = f"下一页：/股市 {page + 1}" if page < pages else "首页：/股市 1"
                    footer = [f"第{page}/{pages}页 · 本页{len(selected)}支 · 共{len(settings.symbols)}支 · {navigation}"]
                stamp = max(
                    (datetime.fromisoformat(quotes[symbol]["time"]).astimezone(BEIJING)
                     for symbol in selected if quotes.get(symbol)), default=None,
                )
                timestamp = stamp.strftime("%Y-%m-%dT%H:%M:%S") if stamp else "行情时间待补齐"
                return "\n".join([f"📈 摸鱼交易所（{timestamp}）"] + [
                    quote_line(state["stock_codes"][symbol], quotes.get(symbol))
                    for symbol in selected
                ] + footer)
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
                available = sum((position_shares(p) * price / Decimal(p.get("yuan_per_coin", 1)) for _, p in positions), Decimal(0))
                requested = available if args[2] == "全部" else Decimal(args[2])
                if available <= 0:
                    return "这只股票暂无可卖部分。当天买的股票，下个交易日才能卖出。"
                if requested > available:
                    return f"可卖金额不足，当前扣费前可卖 {available:.2f} {currency}。"
                gross = int(requested.to_integral_value(rounding=ROUND_FLOOR))
                if gross < 1:
                    return "可卖金额不足 1 币，请稍后再卖。"
                paid = gross * 90 // 100
                fee = gross - paid
                if state["pool"] < paid:
                    return "结算资金暂不足，持仓保留，请稍后再卖。"
                remaining = requested
                basis = 0
                for number, p in positions:
                    value = position_shares(p) * price / Decimal(p.get("yuan_per_coin", 1))
                    if remaining <= 0:
                        break
                    portion = min(remaining, value)
                    record = state["positions"][number]
                    if portion == value:
                        basis += p["amount"]
                        record["sold"] = now.isoformat()
                    else:
                        original_shares = position_shares(p)
                        allocated = int((Decimal(p["amount"]) * portion / value).to_integral_value(rounding=ROUND_FLOOR))
                        basis += allocated
                        record["amount"] -= allocated
                        record["remaining_shares"] = str(original_shares * (value - portion) / value)
                    remaining -= portion
                state["pool"] -= paid
                result = f"✅ 卖出成功\n{stock_display_name(quote['name'])}（{state['stock_codes'][symbol]}）· 卖出 {gross} 币\n手续费 {fee} 币，到账 {paid} 币。"
                state["orders"][order_id] = {
                    "user": str(user.id), "action": "卖出", "symbol": symbol, "name": quote["name"],
                    "price": quote["price"], "quote_time": quote["time"], "amount": basis,
                    "gross": gross, "fee": fee, "paid": paid, "done": now.isoformat(), "result": result,
                }
                self._apply_balance_change(user, paid, "stock_sell", now, memo=f"股市订单 {order_id} {symbol}")
                row.state = state
                return result
            if action in {"买入", "卖出"}:
                if action == "买入":
                    if len(args) != 3 or not args[2].isdigit():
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
                if holding + order["amount"] > settings.holding_limit:
                    return f"持有股票的买入金额不能超过 {settings.holding_limit} 币，先卖出一些再买吧。"
                if user.balance < order["amount"]:
                    return f"余额不足，本次需要 {order['amount']} {currency}。"
            else:
                position = own.get(order["position"])
                if not position or position.get("sold"):
                    return "该持仓已卖出。"
                if position["date"] >= now.date().isoformat():
                    return "这部分股票是今天买的，下个交易日才能卖出。"
            order = {**order, "price": quote["price"], "name": quote["name"], "quote_time": quote["time"]}
            if order["action"] == "买入":
                number = uuid4().hex[:12]
                state["positions"][number] = {**order, "date": now.date().isoformat(), "group": str(settings.group_ids[0])}
                order["holding_id"] = number
                paid = -order["amount"]
                state["pool"] += order["amount"]
                result = f"✅ 买入成功\n{stock_display_name(order['name'])}（{state['stock_codes'][order['symbol']]}）· 花费 {order['amount']} 币\n下个交易日可卖出。\n查看股票：/我的持仓"
            else:
                gross, fee, paid = sale_settlement(position, order["price"])
                if state["pool"] < paid:
                    return "结算资金暂不足，持仓保留，请稍后重新获取卖出报价。"
                state["pool"] -= paid
                state["positions"][order["position"]]["sold"] = now.isoformat()
                order["gross"], order["fee"] = gross, fee
                result = f"✅ 卖出成功\n{stock_display_name(order['name'])}（{state['stock_codes'][order['symbol']]}）· 卖出 {gross} 币\n手续费 {fee} 币，到账 {paid} 币。"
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
            state, settings = deepcopy(row.state), dict(row.settings)
            users = {str(u.id): u for u in session.scalars(select(UserRecord))}
            orders = [{**o, "id": key, "employee": users[o['user']].display_name if o['user'] in users else "已删除员工"}
                      for key, o in state['orders'].items() if o.get('done')]
            today = [o for o in orders if o['done'][:10] == now.date().isoformat()]
            holdings = []
            for key, p in state['positions'].items():
                if p.get('sold'):
                    continue
                q = quotes.get(p['symbol'])
                value = position_shares(p) * Decimal(q['price']) / Decimal(p.get('yuan_per_coin', 1)) if q else None
                holdings.append({**p, 'id': key, 'code': state['stock_codes'][p['symbol']],
                    'employee': users[p['user']].display_name if p['user'] in users else '已删除员工',
                    'value': str(value) if value is not None else None,
                    'profit': str(value - p['amount']) if value is not None else None,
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
            return {
                'settings': {**settings, 'pool_balance': state['pool']}, 'groups': groups,
                'summary': {'traders': len({o['user'] for o in today}), 'trades': len(today),
                    'bought': sum(-o['paid'] for o in today if o['action']=='买入'),
                    'sold': sum(o.get('gross',o['paid']) for o in today if o['action']=='卖出'),
                    'fees': sum(o.get('fee',0) for o in today), 'holders': len({p['user'] for p in holdings}),
                    'principal': sum(p['amount'] for p in holdings),
                    'value': str(sum(Decimal(p['value']) for p in holdings)) if complete else None,
                    'pool': state['pool'], 'status': '已暂停' if not settings['enabled'] else '交易中' if market_open else '休市',
                    'quote_time': max((q['time'] for q in quotes.values()),default=None), 'feed_error':feed_error},
                'stocks': [{'symbol':symbol, 'code':state['stock_codes'][symbol], 'paused':symbol in settings.get('paused_symbols',[]),
                            **quotes.get(symbol,{})} for symbol in settings['symbols']],
                'orders': sorted(orders,key=lambda o:o['done'],reverse=True), 'holdings':holdings,
                'employees':[{'id':uid,'name':u.display_name,'number':u.employee_number,'balance':u.balance,
                    'daily_bought':sum(-o['paid'] for o in today if o['user']==uid and o['action']=='买入')} for uid,u in users.items()],
                'reports':[{'day':day,'text':next(iter(r['groups'].values()),''),'deliveries':[d for d in deliveries if d['day']==day]}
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
            row = self._stock_record(session)
            state = deepcopy(row.state)
            if key in state.setdefault('report_send_keys', {}):
                return state['report_send_keys'][key]
            if gid not in row.settings['group_ids'] or day not in state['reports']:
                raise ValueError('请选择已开放群和已生成战报')
            history = [d for d in state.get('report_deliveries',[]) if d['day']==day and d['group']==gid]
            if history:
                last = session.get(OutboundRecord, UUID(history[-1]['outbound']))
                if last and last.status in {'pending','leased','held_performance'}:
                    raise ValueError('战报仍在发送队列，请勿重复提交')
                if last and last.status != 'failed' and request.get('confirm_resend') is not True:
                    raise ValueError('该群已有发送记录，请确认后补发')
            text = state['reports'][day]['groups'].get(gid) or next(iter(state['reports'][day]['groups'].values()),None)
            if not text:
                raise ValueError('战报内容为空')
            outbound = self.enqueue_system_outbound(text,group_chat_id=UUID(gid),destination_chatroom_id=self.group_chat_destination(UUID(gid)))
            state.setdefault('report_deliveries',[]).append({'day':day,'group':gid,'outbound':str(outbound.id),'time':now.isoformat()})
            state.setdefault('admin_log',[]).append({'time':now.isoformat(),'action':'补发战报','operator':request.get('_actor','系统'),'day':day,'group':gid})
            result={'queued':True,'outbound':str(outbound.id)}
            state['report_send_keys'][key]=result
            row.state=state
            return result
