"""Multi-hand group blackjack; legacy tables and rules remain readable in place."""
from __future__ import annotations

from copy import deepcopy
from contextlib import contextmanager
from datetime import datetime, timedelta
from math import ceil
from random import SystemRandom
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

from .blackjack_repository import (
    BLACKJACK_ACTIVE, BlackjackRepositoryMixin as LegacyBlackjackRepositoryMixin,
    STAKE_SOURCE, PAYOUT_SOURCE, REFUND_SOURCE, _points, _hand,
)
from .club_card_games import blackjack_total
from .schema import (
    AuditEventRecord, BlackjackGameRecord, BlackjackHandRecord, BlackjackSettingsRecord,
    DirectChatRecord, GroupChatRecord, OutboundRecord, UserRecord,
)
from .texas_holdem import build_deck


DEFAULT_RULES = dict(enabled=True, maximum_players=8, maximum_opening_guarantee=500,
                     signup_seconds=120, between_seconds=60, delivery_seconds=90,
                     insurance_seconds=30, action_seconds=90)
PHASES = dict(signup="报名中", delivering="等待庄家私牌送达", insurance="保险购买中",
              players="闲家行动", dealer="庄家行动", between="手间等待")


def natural(cards):
    return len(cards) == 2 and _points(cards) == 21


def hand_text(cards):
    total, soft = blackjack_total(cards)
    return f"{_hand(cards)}｜{'爆牌' if total > 21 else ('软' if soft else '硬') + str(total)}"


class BlackjackRepositoryMixin(LegacyBlackjackRepositoryMixin):
    @staticmethod
    @contextmanager
    def _bj_write_scope(session):
        # Nested JSON edits can occur after an autoflush triggered by balance queries.
        try:
            yield
        finally:
            for record in list(session.identity_map.values()):
                if isinstance(record, BlackjackGameRecord) and record.rules_version == 2:
                    flag_modified(record, "runtime")
                elif isinstance(record, BlackjackHandRecord):
                    flag_modified(record, "payload")

    def get_blackjack_settings(self):
        with self._session() as session:
            row = session.get(BlackjackSettingsRecord, 1)
            return {**DEFAULT_RULES, **(row.rules if row else {}),
                    "rake_percent": self.get_club_game_economy_settings("blackjack").rake_percent}

    def set_blackjack_settings(self, values):
        if set(values) != set(DEFAULT_RULES) | {"rake_percent"}:
            raise ValueError("请提交完整的21点设置，且不含未知字段")
        if type(values["enabled"]) is not bool:
            raise ValueError("开关须为布尔值")
        limits = {"maximum_players": (1, 8), "maximum_opening_guarantee": (4, 500),
                  "rake_percent": (0, 100)}
        for key in DEFAULT_RULES:
            if key.endswith("_seconds"):
                limits[key] = (10, 3600)
        for key, (low, high) in limits.items():
            if type(values[key]) is not int or not low <= values[key] <= high:
                raise ValueError(f"{key} 须为 {low}～{high} 的整数")
        with self.transaction(), self._session() as session, self._bj_write_scope(session):
            self._lock_gameplay_gate(session)
            row = session.get(BlackjackSettingsRecord, 1)
            rules = {key: values[key] for key in DEFAULT_RULES}
            if row is None:
                session.add(BlackjackSettingsRecord(id=1, rules=rules))
            else:
                row.rules = rules
            economy = self.get_club_game_economy_settings("blackjack")
            self.set_club_game_economy_settings("blackjack", coin_stakes=economy.coin_stakes,
                                               rake_percent=values["rake_percent"])
        return self.get_blackjack_settings()

    @staticmethod
    def _bj_account(d, uid, name, cost, returned, rake=0, hands=0):
        total = d["stats"].setdefault(uid, dict(name=name, hands=0, paid=0, returned=0, rake=0))
        total["hands"] += hands
        total["paid"] += cost
        total["returned"] += returned
        total["rake"] += rake

    def blackjack_rules_version(self, group_chat_id):
        with self._session() as session:
            game = self._blackjack_active(session, group_chat_id)
            return game.rules_version if game else None

    @staticmethod
    def _bj_data(game):
        flag_modified(game, "runtime")
        return game.runtime

    @staticmethod
    def _bj_hand(session, game):
        hand = session.get(BlackjackHandRecord, (game.id, game.runtime["number"]))
        if hand is not None:
            flag_modified(hand, "payload")
        return hand

    @staticmethod
    def _bj_users(session, game):
        ids = {game.dealer_user_id, *(UUID(p["user_id"]) for p in game.runtime["seats"]),
               *(UUID(uid) for uid in game.runtime["queue"])}
        return {str(u.id): u for u in session.scalars(
            select(UserRecord).where(UserRecord.id.in_(ids)).order_by(UserRecord.id).with_for_update())}

    @staticmethod
    def _bj_capacity(game):
        d = game.runtime
        return min(d["rules"]["maximum_players"], d["remaining"] // (2 * game.stake))

    @staticmethod
    def _bj_deadline(game, now, setting):
        game.deadline = now + timedelta(seconds=game.runtime["rules"][setting + "_seconds"])

    def open_blackjack(self, platform_id, stake, guarantee, now, group_chat_id):
        rules = self.get_blackjack_settings()
        if not rules["enabled"]:
            return "21点暂未开启。"
        if type(stake) is not int or stake <= 0 or stake % 2:
            return "底注须为正偶数，例如20、50、100。"
        if type(guarantee) is not int or not 2 * stake <= guarantee <= rules["maximum_opening_guarantee"]:
            return f"保证金须至少为底注的2倍，开局最高{rules['maximum_opening_guarantee']}。本次未扣款。"
        with self.transaction(), self._session() as session, self._bj_write_scope(session):
            self._lock_gameplay_gate(session)
            group = session.get(GroupChatRecord, group_chat_id)
            if group is None or group.deleted_at or not group.games_enabled or "blackjack" not in group.enabled_game_types:
                return "本群未开启「21 点」。"
            if (self._performance_blocks_new_game_locked(session, group_chat_id)
                or self._active_random_event(session, group_chat_id) is not None
                or self._has_active_game(session, group_chat_id)
                or any(self._group_has_active_game_type(session, group_chat_id, k)
                       for k in ("star_disk", "liar_dice", "truth_trade"))):
                return "当前群已有游戏或活动进行中，请结束后再开局。"
            user = session.scalar(select(UserRecord).where(UserRecord.platform_id == platform_id).with_for_update())
            if user is None:
                return "请先用 /入职 名字 加入摸鱼公司。"
            if user.balance < guarantee:
                return "余额不足，无法锁定庄家保证金。"
            game = BlackjackGameRecord(group_chat_id=group_chat_id, dealer_user_id=user.id,
                state="signup", rules_version=2, stake=stake, guarantee=guarantee,
                rake_percent_snapshot=rules["rake_percent"], created_at=now,
                runtime=dict(rules=rules, phase="signup", number=0, seats=[], queue=[],
                             remaining=guarantee, contributed=guarantee, stats={}, dealer_rake=0))
            self._bj_deadline(game, now, "signup")
            session.add(game)
            session.flush()
            self._apply_balance_change(user, -guarantee, STAKE_SOURCE, now, memo=f"{game.id} 庄家保证金")
            self._blackjack_record_join(session, game, user.id, now)
            return self._blackjack_status(session, game, now=now)

    def blackjack_status(self, platform_id, group_chat_id, now=None):
        with self._session() as session:
            game = self._blackjack_active(session, group_chat_id)
            return self._blackjack_status(session, game, platform_id=platform_id, now=now) if game else "本群当前没有21点牌局。"

    def _blackjack_status(self, session, game, *, platform_id=None, now=None):
        if game.rules_version != 2:
            return super()._blackjack_status(session, game, platform_id=platform_id)
        d = game.runtime
        dealer = session.get(UserRecord, game.dealer_user_id)
        currency = self.get_game_settings().currency_name
        lines = [f"🃏【21点｜{str(game.id)[:8]}｜" + (f"第{d['number']}手｜" if d["number"] else "") + f"{PHASES[d['phase']]}】",
                 f"庄家：{dealer.display_name}", f"底注：{game.stake}{currency}｜留局保证金：{d['remaining']}{currency}",
                 f"闲家：{len(d['seats'])}/{self._bj_capacity(game)}人"]
        hand = session.get(BlackjackHandRecord, (game.id, d["number"])) if d["number"] else None
        if hand and d["phase"] not in {"signup", "between"}:
            shown = hand.payload.get("revealed", False)
            lines.append("庄家手牌：" + (hand_text(game.dealer_cards) if shown else _hand(game.dealer_cards[:1]) + "｜暗牌：🂠"))
            for p in hand.payload["players"]:
                label = dict(active="待行动", stood="已停牌", bust="已爆牌", surrender="已投降", natural="黑杰克")[p["state"]]
                leaving = any(m["user_id"] == p["user_id"] and m["leave"] for m in d["seats"])
                lines.append(f"{p['seat']}号 {p['name']}：{hand_text(p['cards'])}｜主注{p['amount']}｜{label}" + ("｜本手结束后离席" if leaving else ""))
        else:
            for p in d["seats"]:
                user = session.get(UserRecord, UUID(p["user_id"]))
                lines.append(f"{p['seat']}号 {user.display_name}")
        if d["queue"]:
            lines.append("候场：" + "、".join(session.get(UserRecord, UUID(uid)).display_name for uid in d["queue"]))
        if d["phase"] == "signup":
            lines.extend(["发送 /加入 入座，至少1位闲家后庄家 /开始。",
                          "入座后默认留座，后续每手开始自动扣底注；/退出 可离席。"])
        elif d["phase"] == "between":
            lines.append("庄家 /继续 开下一手，或 /补充保证金 金额、/结束游戏。")
        elif d["phase"] == "delivering":
            lines.append("庄家暗牌私聊发送中，确认送达后开始行动；失败会重试，请庄家先与总监事建立私聊。")
        elif d["phase"] == "insurance":
            lines.append(f"本手闲家可 /保险，下注{game.stake // 2}；不购买无需操作。")
        elif d["phase"] == "dealer":
            lines.append("轮到庄家，/要牌" + (" /停牌" if _points(game.dealer_cards) >= 17 else "（未满17点须要牌）"))
        else:
            player = next(p for p in hand.payload["players"] if p["seat"] == game.current_seat)
            actions = "/要牌 /停牌" + (" /加倍 /投降" if len(player["cards"]) == 2 else "")
            lines.append(f"当前：{player['seat']}号 {player['name']}｜可用：{actions}")
        if game.deadline:
            current = now or datetime.now(game.deadline.tzinfo)
            seconds = max(0, ceil((game.deadline-current).total_seconds()))
            lines.append(f"剩余：{seconds}秒｜本阶段截止：{game.deadline:%H:%M:%S}（北京时间）")
        return "\n".join(lines)

    def blackjack_command(self, command, platform_id, now, group_chat_id, *, seat=None, amount=None, game_id=None):
        with self.transaction(), self._session() as session, self._bj_write_scope(session):
            self._lock_gameplay_gate(session)
            game = self._blackjack_active(session, group_chat_id, lock=True)
            if game is None or game_id is not None and game.id != game_id:
                return "本群当前没有这局21点。"
            if game.rules_version != 2:
                if command == "/结束游戏":
                    return "21 点只能由核心董事会成员或管理后台强制作废。报名阶段可用 /退出。"
                if command not in {"/开始", "/退出", "/要牌", "/停牌", "/加入", "/边注"}:
                    return "本局沿用升级前的旧规则，不支持该操作；新开局可使用新版玩法。"
                return super().blackjack_command(command, platform_id, now, group_chat_id,
                                                 seat=seat, amount=amount, game_id=game_id)
            if now >= game.deadline:
                self._blackjack_announce(group_chat_id, self._blackjack_expire(session, game, now))
                return "上一阶段已到时，请按最新牌局提示操作。"
            d = self._bj_data(game)
            user = session.scalar(select(UserRecord).where(UserRecord.platform_id == platform_id).with_for_update())
            if user is None:
                return "请先用 /入职 名字 加入摸鱼公司。"
            uid = str(user.id)
            dealer = user.id == game.dealer_user_id
            member = next((p for p in d["seats"] if p["user_id"] == uid), None)
            if command == "/边注":
                return "本玩法不开放边注，可 /加入 从下一手作为闲家参与。"
            if command == "/加入":
                if dealer or member:
                    return "你已经在座，无需重复加入。"
                if uid in d["queue"]:
                    return "你已在候场名单中，请等待下一手。"
                if d["phase"] not in {"signup", "between"} or d["queue"] or len(d["seats"]) >= self._bj_capacity(game):
                    d["queue"].append(uid)
                    self._blackjack_record_join(session, game, user.id, now)
                    return f"{user.display_name} 已登记候场，从下一手参与，本次未扣款。"
                if user.balance < game.stake:
                    return "余额不足，本次未扣款。"
                number = next(n for n in range(1, 9) if n not in {p['seat'] for p in d['seats']})
                prepaid = d["phase"] == "signup"
                d["seats"].append(dict(user_id=uid, seat=number, leave=False, prepaid=prepaid))
                if prepaid:
                    self._apply_balance_change(user, -game.stake, STAKE_SOURCE, now, memo=f"{game.id} 首手底注")
                self._blackjack_record_join(session, game, user.id, now)
                return f"✅ {user.display_name} 已入座，编号{number}。" + (f"已锁定底注{game.stake}。" if prepaid else "下一手开始才扣底注。") + "\n入座后默认留座，后续每手开始自动扣底注；不再参与请 /退出。\n" + self._blackjack_status(session, game, now=now)
            if command == "/退出":
                if uid in d["queue"]:
                    d["queue"].remove(uid)
                    return "已取消候场，未扣款。"
                if dealer:
                    return self._bj_end(session, game, now) if d["phase"] == "signup" else "庄家可在手间 /结束游戏；当前手须正常完成。"
                if member is None:
                    return "你当前未在本局入座或候场。"
                if d["phase"] not in {"signup", "between"}:
                    member["leave"] = True
                    return "已登记本手结束后离席，当前下注继续有效，请完成本手行动。"
                if member["prepaid"]:
                    self._apply_balance_change(user, game.stake, REFUND_SOURCE, now, memo=f"{game.id} 报名退出")
                    self._bj_account(d, uid, user.display_name, game.stake, game.stake)
                d["seats"].remove(member)
                if d["phase"] == "signup":
                    for number, p in enumerate(d["seats"], 1):
                        p["seat"] = number
                return "已退出21点。" + ("首手底注已原额退回。" if member["prepaid"] else "本次未扣款。")
            if command == "/补充保证金":
                if not dealer or d["phase"] != "between":
                    return "仅庄家可在手间补充保证金。"
                if type(amount) is not int or not 1 <= amount <= 99999:
                    return "补充金额须为1～99999的整数。"
                if user.balance < amount:
                    return "余额不足，本次未扣款。"
                self._apply_balance_change(user, -amount, STAKE_SOURCE, now, memo=f"{game.id} 补充保证金")
                d["remaining"] += amount
                d["contributed"] += amount
                return f"保证金已补充{amount}，当前{d['remaining']}，不计作游戏盈利。"
            if command == "/结束游戏":
                if not dealer or d["phase"] != "between":
                    return "仅庄家可在手间结束整局，进行中的手须正常完成。"
                return self._bj_end(session, game, now)
            if command in {"/开始", "/继续"}:
                expected = "signup" if command == "/开始" else "between"
                if not dealer or d["phase"] != expected:
                    return "只有庄家可在报名阶段 /开始，或在手间 /继续。"
                return self._bj_start_hand(session, game, now)
            hand = self._bj_hand(session, game)
            if hand is None or hand.settled_at:
                return "当前不在行动阶段。"
            p = next((p for p in hand.payload["players"] if p["user_id"] == uid), None)
            if command == "/保险":
                if dealer or p is None or d["phase"] != "insurance":
                    return "仅本手闲家可在保险购买窗口发送 /保险。"
                if p["insurance"]:
                    return "你已购买保险，不能重复购买或撤销。"
                if user.balance < game.stake // 2:
                    return "余额不足，本次未扣款；不购买无需操作。"
                p["insurance"] = game.stake // 2
                self._apply_balance_change(user, -p["insurance"], STAKE_SOURCE, now, memo=f"{game.id} 第{hand.number}手保险")
                text = f"保险已购买，锁定{p['insurance']}。"
                if all(p["insurance"] for p in hand.payload["players"]):
                    text += "\n" + self._bj_after_insurance(session, game, hand, now)
                return text
            if command in {"/要牌", "/停牌", "/加倍", "/投降"}:
                return self._bj_action(session, game, hand, p, user, dealer, command, now)
            return "当前阶段不支持该操作，请发送 /当前游戏。"

    def _bj_start_hand(self, session, game, now):
        d = game.runtime
        users = self._bj_users(session, game)
        missing = [p for p in d["seats"] if not p["prepaid"] and users[p["user_id"]].balance < game.stake]
        if missing:
            d["seats"] = [p for p in d["seats"] if p not in missing]
            return "余额不足，以下玩家已离席：" + "、".join(users[p["user_id"]].display_name for p in missing) + "。未扣款，请庄家再 /继续。"
        if len(d["seats"]) > self._bj_capacity(game):
            return "庄家赔付额度不足，请补充保证金或由玩家退出后重试；本次未扣款。"
        rejected = []
        for uid in list(d["queue"]):
            if len(d["seats"]) >= self._bj_capacity(game):
                break
            d["queue"].remove(uid)
            if users[uid].balance < game.stake:
                rejected.append(users[uid].display_name)
                continue
            seat = next(n for n in range(1, 9) if n not in {p["seat"] for p in d["seats"]})
            d["seats"].append(dict(user_id=uid, seat=seat, leave=False, prepaid=False))
        if not d["seats"]:
            return "至少一位闲家入座后才能开始；候场余额不足者已移出：" + ("、".join(rejected) or "无")
        d["number"] += 1
        players = []
        for p in sorted(d["seats"], key=lambda p: p["seat"]):
            user = users[p["user_id"]]
            if not p["prepaid"]:
                self._apply_balance_change(user, -game.stake, STAKE_SOURCE, now, memo=f"{game.id} 第{d['number']}手底注")
            p["prepaid"] = False
            players.append(dict(user_id=p["user_id"], name=user.display_name, seat=p["seat"],
                                cards=[], amount=game.stake, insurance=0, state="active"))
        deck = list(build_deck())
        SystemRandom().shuffle(deck)
        game.deck = [[c.suit, c.rank] for c in deck]
        game.dealer_cards = []
        for _ in range(2):
            for p in players:
                p["cards"].append(self._blackjack_draw(game))
            game.dealer_cards = [*game.dealer_cards, self._blackjack_draw(game)]
        for p in players:
            if natural(p["cards"]):
                p["state"] = "natural"
        hand = BlackjackHandRecord(game_id=game.id, number=d["number"], created_at=now,
            payload=dict(players=players, revealed=False, guarantee_before=d["remaining"]))
        session.add(hand)
        game.state = "playing"
        d["phase"] = "delivering"
        game.current_seat = None
        self._bj_deadline(game, now, "delivery")
        self._bj_queue_private(session, game, hand)
        text = "本手名单已锁定，正在私聊发送庄家暗牌。"
        if rejected:
            text += "候场余额不足未入座：" + "、".join(rejected) + "。"
        return text + "\n" + self._blackjack_status(session, game, now=now)

    def _bj_private_text(self, game):
        return f"🔒【21点｜{game.id}｜第{game.runtime['number']}手｜庄家手牌】\n{hand_text(game.dealer_cards)}\n请等待全部闲家行动完成，私聊 /看牌 可再次查看。"

    def _bj_queue_private(self, session, game, hand):
        dealer = session.get(UserRecord, game.dealer_user_id)
        room = session.scalar(select(DirectChatRecord.chatroom_id).where(DirectChatRecord.platform_user_id == dealer.platform_id))
        if room:
            outbound = self.enqueue_system_outbound(self._bj_private_text(game), destination_chatroom_id=room, delivery_kind="blackjack_card")
            outbound.group_chat_id = None
            hand.private_outbound_id = outbound.id

    def _bj_card_delivered(self, session, outbound_id, now):
        with self._bj_write_scope(session):
            hand = session.scalar(select(BlackjackHandRecord).where(BlackjackHandRecord.private_outbound_id == outbound_id).with_for_update())
            if hand is None or hand.settled_at:
                return
            game = session.get(BlackjackGameRecord, hand.game_id, with_for_update=True)
            if game.state not in BLACKJACK_ACTIVE or game.runtime["phase"] != "delivering":
                return
            self._bj_data(game)
            if now >= game.deadline:
                text = self._bj_settle(session, game, hand, now, void=True)
            elif game.dealer_cards[0][1] == 14:
                game.runtime["phase"] = "insurance"
                self._bj_deadline(game, now, "insurance")
                text = self._blackjack_status(session, game, now=now)
            else:
                text = self._bj_after_insurance(session, game, hand, now)
            self._blackjack_announce(game.group_chat_id, text)

    def _bj_after_insurance(self, session, game, hand, now):
        if natural(game.dealer_cards):
            return self._bj_settle(session, game, hand, now)
        game.current_seat = 0
        return self._bj_next(session, game, hand, now)

    def _bj_next(self, session, game, hand, now):
        players = hand.payload["players"]
        active = next((p for p in players if p["state"] == "active"), None)
        if active:
            game.runtime["phase"] = "players"
            game.current_seat = active["seat"]
        else:
            hand.payload["revealed"] = True
            flag_modified(hand, "payload")
            if all(p["state"] in {"bust", "surrender", "natural"} for p in players) or _points(game.dealer_cards) >= 21:
                return self._bj_settle(session, game, hand, now)
            game.runtime["phase"] = "dealer"
            game.current_seat = 0
        self._bj_deadline(game, now, "action")
        return self._blackjack_status(session, game, now=now)

    def _bj_action(self, session, game, hand, p, user, dealer, command, now):
        d = game.runtime
        if not ((dealer and d["phase"] == "dealer") or
                (not dealer and p and d["phase"] == "players" and p["seat"] == game.current_seat)):
            return "请等轮到你的座位再行动。"
        cards = game.dealer_cards if dealer else p["cards"]
        if command in {"/加倍", "/投降"}:
            if dealer or len(cards) != 2 or p["state"] != "active":
                return "仅闲家初始两张牌且尚未操作时可加倍或投降。"
            if command == "/加倍":
                if user.balance < game.stake:
                    return "余额不足，无法加倍，本次未扣款。"
                self._apply_balance_change(user, -game.stake, STAKE_SOURCE, now, memo=f"{game.id} 第{hand.number}手加倍")
                p["amount"] += game.stake
            else:
                p["state"] = "surrender"
                hand.payload.setdefault("manual_users", []).append(str(user.id))
                return "已投降，本手结束退回一半主注；保险独立结算。\n" + self._bj_next(session, game, hand, now)
        if dealer and command == "/停牌" and _points(cards) < 17:
            return "庄家低于17点必须 /要牌。"
        hand.payload.setdefault("manual_users", []).append(str(user.id))
        if command in {"/要牌", "/加倍"}:
            cards = [*cards, self._blackjack_draw(game)]
            if dealer:
                game.dealer_cards = cards
            else:
                p["cards"] = cards
        text = f"{user.display_name} {command[1:]}：{hand_text(cards)}\n"
        if command in {"/停牌", "/加倍"} or _points(cards) >= 21:
            if dealer:
                return text + self._bj_settle(session, game, hand, now)
            p["state"] = "bust" if _points(cards) > 21 else "stood"
            return text + self._bj_next(session, game, hand, now)
        self._bj_deadline(game, now, "action")
        return text + self._blackjack_status(session, game, now=now)

    def _bj_cancel_delivery(self, session, hand):
        if hand.private_outbound_id:
            outbound = session.get(OutboundRecord, hand.private_outbound_id, with_for_update=True)
            if outbound and outbound.status in {"pending", "leased", "failed"}:
                outbound.status = "cancelled"
                outbound.lease_token = outbound.lease_worker_id = outbound.lease_expires_at = None

    def _bj_settle(self, session, game, hand, now, *, void=False):
        if hand.settled_at:
            return "本手已结算，请查看最新牌局。"
        d = self._bj_data(game)
        flag_modified(hand, "payload")
        self._bj_cancel_delivery(session, hand)
        users = self._bj_users(session, game)
        before = d["remaining"]
        paid = returned = rake_total = 0
        dealer_delta = 0
        lines = [f"🧾【21点｜{str(game.id)[:8]}｜第{hand.number}手{'已作废' if void else '结算'}】", f"资金单位：{self.get_game_settings().currency_name}"]
        if not void:
            lines.append("庄家：" + hand_text(game.dealer_cards))
        for p in hand.payload["players"]:
            cost = p["amount"] + p["insurance"]
            if void:
                gross, result = cost, "作废"
            else:
                if p["state"] == "surrender":
                    main, result = p["amount"] // 2, "投降"
                elif natural(game.dealer_cards):
                    main, result = (p["amount"], "和") if natural(p["cards"]) else (0, "负")
                elif natural(p["cards"]):
                    main, result = p["amount"] * 5 // 2, "黑杰克胜"
                elif _points(p["cards"]) > 21:
                    main, result = 0, "负"
                elif _points(game.dealer_cards) > 21 or _points(p["cards"]) > _points(game.dealer_cards):
                    main, result = 2 * p["amount"], "胜"
                elif _points(p["cards"]) == _points(game.dealer_cards):
                    main, result = p["amount"], "和"
                else:
                    main, result = 0, "负"
                gross = main + (3 * p["insurance"] if natural(game.dealer_cards) else 0)
            rake = max(0, gross - cost) * game.rake_percent_snapshot // 100
            payout = gross - rake
            self._apply_balance_change(users[p["user_id"]], payout, REFUND_SOURCE if void else PAYOUT_SOURCE,
                                       now, memo=f"{game.id} 第{hand.number}手 {result}")
            p.update(result=result, paid=cost, gross=gross, payout=payout, rake=rake, net=payout - cost)
            self._bj_account(d, p["user_id"], p["name"], cost, payout, rake, 0 if void else 1)
            paid += cost
            returned += payout
            rake_total += rake
            dealer_delta += cost - gross
            lines.append(f"{p['seat']}号 {p['name']}｜{result}｜投入{cost}｜返还{payout}（含本金、已扣抽水{rake}）｜净收益{payout-cost:+}")
        dealer_rake = max(0, dealer_delta) * game.rake_percent_snapshot // 100
        d["remaining"] += dealer_delta - dealer_rake
        if d["remaining"] < 0:
            raise RuntimeError("blackjack guarantee is insufficient")
        d["dealer_rake"] += dealer_rake
        rake_total += dealer_rake
        game.rake_amount += rake_total
        hand.payload.update(void=void, revealed=not void, dealer_cards=list(game.dealer_cards),
                            dealer_net=dealer_delta-dealer_rake, dealer_rake=dealer_rake,
                            rake=rake_total, guarantee_after=d["remaining"])
        flag_modified(hand, "payload")
        hand.settled_at = now
        if not void:
            d["completed_hands"] = d.get("completed_hands", 0) + 1
        d["seats"] = [p for p in d["seats"] if not p["leave"]]
        d["phase"] = "between"
        game.current_seat = None
        self._bj_deadline(game, now, "between")
        if paid + before != returned + d["remaining"] + rake_total:
            raise RuntimeError("blackjack hand ledger does not balance")
        lines.extend([f"庄家本手净收益{dealer_delta-dealer_rake:+}｜留局保证金{d['remaining']}（尚未返还）",
                      f"系统抽水：{rake_total}（{game.rake_percent_snapshot}%）",
                      f"流水校验：闲家投入{paid}+手前保证金{before}=闲家返还{returned}+留局保证金{d['remaining']}+抽水{rake_total}",
                      self._blackjack_status(session, game, now=now)])
        return "\n".join(lines)

    def _bj_end(self, session, game, now):
        d = self._bj_data(game)
        lines = []
        if d["phase"] not in {"signup", "between"}:
            lines.append(self._bj_settle(session, game, self._bj_hand(session, game), now, void=True))
        users = self._bj_users(session, game)
        for p in d["seats"]:
            if p["prepaid"]:
                self._apply_balance_change(users[p["user_id"]], game.stake, REFUND_SOURCE, now, memo=f"{game.id} 首手取消")
                self._bj_account(d, p["user_id"], users[p["user_id"]].display_name, game.stake, game.stake)
        dealer = session.get(UserRecord, game.dealer_user_id, with_for_update=True)
        self._apply_balance_change(dealer, d["remaining"], PAYOUT_SOURCE if d["number"] else REFUND_SOURCE,
                                   now, memo=f"{game.id} 庄家保证金返还")
        game.dealer_payout = d["remaining"]
        game.state = "finished" if d.get("completed_hands", 0) else "cancelled"
        game.finished_at = now
        game.deadline = game.current_seat = None
        lines.append(f"🏁【21点｜{str(game.id)[:8]}｜整局结束】共{d['number']}手（含作废手）")
        lines.append(f"资金单位：{self.get_game_settings().currency_name}")
        for p in d["stats"].values():
            lines.append(f"{p['name']}｜参与{p['hands']}手｜累计投入{p['paid']}｜返还{p['returned']}｜净收益{p['returned']-p['paid']:+}｜抽水{p['rake']}")
        lines.append(f"庄家保证金转入及补充{d['contributed']}｜已返还{d['remaining']}｜净收益{d['remaining']-d['contributed']:+}｜抽水{d['dealer_rake']}")
        paid = sum(p["paid"] for p in d["stats"].values())
        returned = sum(p["returned"] for p in d["stats"].values())
        if paid + d["contributed"] != returned + d["remaining"] + game.rake_amount:
            raise RuntimeError("blackjack session ledger does not balance")
        lines.append(f"流水校验：闲家累计投入{paid}+保证金转入{d['contributed']}=闲家累计返还{returned}+庄家返还{d['remaining']}+抽水{game.rake_amount}")
        d["seats"], d["queue"] = [], []
        return "\n".join(lines)

    def _blackjack_finish(self, session, game, now, *, void=False):
        if game.rules_version != 2:
            return super()._blackjack_finish(session, game, now, void=void)
        with self._bj_write_scope(session):
            return self._bj_end(session, game, now) if void else self._bj_settle(session, game, self._bj_hand(session, game), now)

    def _blackjack_expire(self, session, game, now):
        if game.rules_version != 2:
            return super()._blackjack_expire(session, game, now)
        d = self._bj_data(game)
        if d["phase"] in {"signup", "between"}:
            return "等待超时，自动结束。\n" + self._bj_end(session, game, now)
        hand = self._bj_hand(session, game)
        if d["phase"] == "delivering":
            return "庄家私牌超过时限未送达。\n" + self._bj_settle(session, game, hand, now, void=True)
        if d["phase"] == "insurance":
            return "保险窗口结束，未购买默认不保险。\n" + self._bj_after_insurance(session, game, hand, now)
        if d["phase"] == "players":
            p = next(p for p in hand.payload["players"] if p["seat"] == game.current_seat)
            p["state"] = "stood"
            return f"{p['seat']}号 {p['name']} 超时自动停牌。\n" + self._bj_next(session, game, hand, now)
        while _points(game.dealer_cards) < 17:
            game.dealer_cards = [*game.dealer_cards, self._blackjack_draw(game)]
        return "庄家超时，系统补到至少17点并停牌。\n" + self._bj_settle(session, game, hand, now)

    def run_blackjack_jobs(self, now, group_chat_id):
        with self.transaction(), self._session() as session, self._bj_write_scope(session):
            self._lock_gameplay_gate(session)
            game = self._blackjack_active(session, group_chat_id, lock=True)
            if game is None:
                return
            if now >= game.deadline:
                self._blackjack_announce(group_chat_id, self._blackjack_expire(session, game, now))
            elif game.rules_version == 2 and game.runtime["phase"] == "delivering":
                hand = self._bj_hand(session, game)
                outbound = session.get(OutboundRecord, hand.private_outbound_id) if hand.private_outbound_id else None
                if outbound is None or outbound.status == "failed":
                    self._bj_queue_private(session, game, hand)

    def blackjack_private_cards(self, platform_id, game_id=None):
        with self._session() as session:
            games = list(session.scalars(select(BlackjackGameRecord).join(UserRecord, UserRecord.id == BlackjackGameRecord.dealer_user_id)
                .where(UserRecord.platform_id == platform_id, BlackjackGameRecord.rules_version == 2,
                       BlackjackGameRecord.state.in_(BLACKJACK_ACTIVE))))
            games = [g for g in games if g.runtime["phase"] not in {"signup", "between"}]
            if not games:
                return None
            if game_id:
                games = [g for g in games if str(g.id) == game_id]
                if not games:
                    return None
            if len(games) != 1:
                return "请发送 /看牌 局号：\n" + "\n".join(str(g.id) for g in games)
            return self._bj_private_text(games[0])

    def blackjack_bill(self, platform_id, group_chat_id):
        with self._session() as session:
            game = session.scalar(select(BlackjackGameRecord).where(BlackjackGameRecord.group_chat_id == group_chat_id)
                                  .order_by(BlackjackGameRecord.created_at.desc()).limit(1))
            if game is not None and game.rules_version == 2:
                return "暂不开放21点账单查询；每手和整局结束会自动公布流水及校验。"
        return super().blackjack_bill(platform_id, group_chat_id)

    def blackjack_admin(self, *, page=1, game_id=None, hand_page=1, active_only=False):
        with self._session() as session:
            statement = select(BlackjackGameRecord).order_by(BlackjackGameRecord.created_at.desc(), BlackjackGameRecord.id)
            if active_only:
                statement = statement.where(BlackjackGameRecord.state.in_(BLACKJACK_ACTIVE))
            if game_id:
                statement = statement.where(BlackjackGameRecord.id == UUID(game_id))
            games = list(session.scalars(statement.offset((page-1)*20).limit(21)))
            items = []
            for game in games[:20]:
                item = dict(id=str(game.id), group_chat_id=str(game.group_chat_id), version=game.rules_version,
                            state=game.state, stake=game.stake, guarantee=game.guarantee, rake=game.rake_amount,
                            deadline=game.deadline.isoformat() if game.deadline else None,
                            created_at=game.created_at.isoformat(), hands=[])
                if game.rules_version == 2:
                    d = game.runtime
                    item.update(phase=PHASES[d["phase"]], number=d["number"], remaining=d["remaining"],
                                contributed=d["contributed"], stats=d["stats"], currency=self.get_game_settings().currency_name,
                            reserved=2*game.stake*len(d["seats"]) if d["phase"] != "between" else 0,
                            added=d["contributed"]-game.guarantee, dealer_rake=d["dealer_rake"],
                                table=self._blackjack_status(session, game) if game.state in BLACKJACK_ACTIVE else "本局已结束")
                    current_hand = session.get(BlackjackHandRecord, (game.id,d["number"])) if d["number"] else None
                    delivery = session.get(OutboundRecord, current_hand.private_outbound_id) if current_hand and current_hand.private_outbound_id else None
                    item["private_delivery"] = delivery.status if delivery else ("no_direct_chat" if d["phase"] == "delivering" else "not_started")
                    settled = select(BlackjackHandRecord).where(
                        BlackjackHandRecord.game_id == game.id, BlackjackHandRecord.settled_at.is_not(None)
                    ).order_by(BlackjackHandRecord.number.desc()).offset((hand_page-1)*20).limit(21)
                    hands = list(session.scalars(settled)) if game_id else []
                    item["has_more_hands"] = len(hands) > 20
                    for h in hands[:20]:
                        payload = deepcopy(h.payload)
                        if payload.get("void"):
                            payload.pop("dealer_cards", None)
                        item["hands"].append(dict(number=h.number, settled_at=h.settled_at.isoformat(), **payload))
                else:
                    item.update(phase="旧版 · " + game.state, table=self._blackjack_status(session, game) if game.state in BLACKJACK_ACTIVE else "旧版已结束")
                items.append(item)
            return dict(items=items, page=page, has_more=len(games)>20)

    def void_blackjack_hand(self, game_id, number, now, *, end=False, actor="管理员", reason="管理员手动作废"):
        with self.transaction(), self._session() as session, self._bj_write_scope(session):
            self._lock_gameplay_gate(session)
            game = session.get(BlackjackGameRecord, UUID(game_id), with_for_update=True)
            if game is None or game.rules_version != 2 or game.state not in BLACKJACK_ACTIVE:
                raise ValueError("该局已结束或不是新版21点")
            if game.runtime["number"] != number or game.runtime["phase"] in {"signup", "between"}:
                raise ValueError("当前手已变化或已结算，请刷新")
            hand = self._bj_hand(session, game)
            hand.payload.update(void_actor=actor, void_reason=reason)
            text = self._bj_end(session, game, now) if end else self._bj_settle(session, game, hand, now, void=True)
            session.add(AuditEventRecord(event_type="blackjack_hand_void", actor=actor,
                payload=dict(game_id=str(game.id), number=number, reason=reason, end=end,
                             refunds=sum(p["payout"] for p in hand.payload["players"])), created_at=now))
            self._blackjack_announce(game.group_chat_id, text)
            return {"ok": True}
