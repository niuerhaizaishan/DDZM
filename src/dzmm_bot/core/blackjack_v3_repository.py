"""Public single-card blackjack with split hands and audited round settlement.

V1 and V2 games keep their original engine. V3 snapshots all rules, actions,
individual stakes, and immutable references to real wallet transactions.
"""
from __future__ import annotations

from collections import defaultdict
from contextlib import contextmanager
from copy import deepcopy
from datetime import timedelta
from random import SystemRandom
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

from .blackjack_repository import BLACKJACK_ACTIVE, STAKE_SOURCE, PAYOUT_SOURCE, REFUND_SOURCE, _points, _hand
from .blackjack_v2_repository import BlackjackRepositoryMixin as PreviousBlackjackRepositoryMixin
from .schema import (AuditEventRecord, BalanceTransactionRecord, BlackjackGameRecord,
                     BlackjackHandRecord, BlackjackSettingsRecord, GroupChatRecord, UserRecord)
from .texas_holdem import build_deck


DEFAULT_RULES = dict(enabled=True, maximum_players=8, maximum_buy_in=100, maximum_opening_guarantee=99999,
                     signup_seconds=120, predeal_seconds=0, betting_seconds=60,
                     reminder_seconds=10, action_seconds=120)
MAX_SPLITS = 2
LEGACY_MAX_SPLITS = 3
PHASES = dict(signup="报名", predeal="外围开放", betting="首张明牌", players="闲家行动",
              dealer="庄家行动", settlement="待结算", finished="已结算", cancelled="已作废")
LABELS = dict(win="胜", loss="负", push="和", void="作废")


class LedgerMismatch(RuntimeError):
    """A persisted game claim disagrees with actual wallet transactions."""


def outcome(cards, dealer):
    p, d = _points(cards), _points(dealer)
    if p > 21:
        return "push" if d > 21 else "loss"
    return "win" if d > 21 or p > d else "push" if p == d else "loss"


class BlackjackRepositoryMixin(PreviousBlackjackRepositoryMixin):
    @staticmethod
    @contextmanager
    def _bj3_scope(session):
        try:
            yield
        finally:
            for row in list(session.identity_map.values()):
                if isinstance(row, BlackjackGameRecord) and row.rules_version == 3:
                    flag_modified(row, "runtime")
                elif isinstance(row, BlackjackHandRecord):
                    flag_modified(row, "payload")

    def get_blackjack_settings(self):
        with self._session() as session:
            row = session.get(BlackjackSettingsRecord, 1)
            # Previous settings describe a different game. Preserve them for old
            # games, but never silently apply insurance/private-card settings here.
            stored = ({"enabled": row.rules.get("enabled", True), **row.rules.get("public_v3", {})}
                      if row else {})
            return {**DEFAULT_RULES, **stored, "predeal_seconds": DEFAULT_RULES["predeal_seconds"],
                    "betting_seconds": DEFAULT_RULES["betting_seconds"],
                    "rake_percent": self.get_club_game_economy_settings("blackjack").rake_percent}

    def set_blackjack_settings(self, values):
        values = {"maximum_buy_in": self.get_blackjack_settings()["maximum_buy_in"], **values}
        if set(values) != set(DEFAULT_RULES) | {"rake_percent"}:
            raise ValueError("请提交完整的21点设置，且不含未知字段")
        if type(values["enabled"]) is not bool:
            raise ValueError("开关须为布尔值")
        limits = {"maximum_players": (1, 8), "maximum_buy_in": (1, 99999), "maximum_opening_guarantee": (1, 99999),
                  "rake_percent": (0, 100)}
        limits.update({key: (10, 3600) for key in ("signup_seconds", "reminder_seconds", "action_seconds")})
        for key, (low, high) in limits.items():
            if type(values[key]) is not int or not low <= values[key] <= high:
                raise ValueError(f"{key} 须为 {low}～{high} 的整数")
        # Accept the fixed fields echoed by older admin tabs.
        for key in ("predeal_seconds", "betting_seconds"):
            if type(values[key]) is not int or values[key] not in {0, 60}:
                raise ValueError("外围仅在首张明牌后开放60秒")
            values[key] = DEFAULT_RULES[key]
        if values["reminder_seconds"] >= values["betting_seconds"]:
            raise ValueError("最后提醒须短于首张明牌后的外围时间")
        with self.transaction(), self._session() as session:
            self._lock_gameplay_gate(session)
            row = session.get(BlackjackSettingsRecord, 1)
            rules = {k: values[k] for k in DEFAULT_RULES}
            if row is None:
                session.add(BlackjackSettingsRecord(id=1, rules={"public_v3": rules}))
            else:
                row.rules = {**row.rules, "public_v3": rules}
            economy = self.get_club_game_economy_settings("blackjack")
            self.set_club_game_economy_settings("blackjack", coin_stakes=economy.coin_stakes,
                                               rake_percent=values["rake_percent"])
        return self.get_blackjack_settings()

    @staticmethod
    def _bj3_people(game, user, role):
        game.runtime["people"][str(user.id)] = dict(name=user.display_name, role=role)

    def _bj3_money(self, game, user, amount, source, now):
        if not amount:
            return
        key = f"bj3:{game.id}:{uuid4()}"
        self._apply_balance_change(user, amount, source, now, memo=key)
        game.runtime["ledger"].append(dict(memo=key, user_id=str(user.id), amount=amount, source=source))

    @staticmethod
    def _bj3_capacity(game):
        d = game.runtime
        return game.guarantee - sum(h["amount"] for h in d["hands"]) - sum(b["amount"] for b in d["bets"])

    @staticmethod
    def _bj3_label(hand, d=None):
        split = d is not None and sum(h["user_id"] == hand["user_id"] for h in d["hands"]) > 1
        return f"闲家{hand['seat']}{chr(65 + hand['index']) if split else ''}"

    @staticmethod
    def _bj3_can_split(d, hand):
        cards = hand["cards"]
        return (
            len(cards) == 2
            and not hand["doubled"]
            and d["splits"].get(hand["user_id"], 0) < d.get("maximum_splits", LEGACY_MAX_SPLITS)
            and (d.get("variable_stakes") or cards[0][1] == cards[1][1])
        )

    def _bj3_operations(self, game):
        d = game.runtime
        actions = ["/要牌", "/停牌"]
        if d["phase"] == "players":
            hand = d["hands"][d["current"]]
            if not hand["doubled"]:
                actions.append("/加倍")
            if self._bj3_can_split(d, hand):
                actions.append("/分牌")
        return f"操作：\n{' '.join(actions)}，截止 {game.deadline:%H:%M:%S}"

    def _bj3_prompt(self, game):
        d = game.runtime
        if d["phase"] == "settlement":
            return "本局待结算，请等待资金核对。"
        operations = self._bj3_operations(game)
        if d["phase"] == "dealer":
            return f"轮到庄家 {d['dealer_name']}：\n{_hand(game.dealer_cards)}\n{operations}"
        hand = d["hands"][d["current"]]
        return (f"轮到{self._bj3_label(hand, d)} {d['people'][hand['user_id']]['name']}：\n"
                f"牌型：{_hand(hand['cards'])}｜赌注 {hand['amount']}\n{operations}")

    def _blackjack_status(self, session, game, *, platform_id=None, now=None):
        if game.rules_version != 3:
            return super()._blackjack_status(session, game, platform_id=platform_id, now=now)
        d = game.runtime
        lines = [f"【21点·{PHASES[d['phase']]}】",
                 f"庄家 {d['dealer_name']}：{_hand(game.dealer_cards) or '待发牌'}"]
        for h in sorted(d["hands"], key=lambda h: (h["seat"], h["index"])):
            state = dict(active="待行动", stood="停牌", bust="爆牌", twenty_one="21点", forfeited="退赛判负")[h["state"]]
            lines.append(f"{self._bj3_label(h, d)} {d['people'][h['user_id']]['name']}：{_hand(h['cards']) or '待发牌'}｜赌注 {h['amount']}｜{state}")
        if d["phase"] == "signup":
            lines.extend([f"保证金 {game.guarantee}｜剩余承保 {self._bj3_capacity(game)}",
                          f"/加入 金额 自定下注，庄家 /开始。截止 {game.deadline:%H:%M:%S}"])
        elif d["phase"] in {"predeal", "betting"}:
            lines.extend([f"外围开放，可重复 /边注 闲家1 20；剩余承保 {self._bj3_capacity(game)}。",
                          f"{game.deadline:%H:%M:%S} {'发第一张牌' if d['phase'] == 'predeal' else '封盘后闲家开始行动'}。"])
        elif game.state in BLACKJACK_ACTIVE:
            lines.extend(["外围已封盘。", self._bj3_prompt(game)])
        return "\n".join(lines)

    def open_blackjack(self, platform_id, guarantee, now, group_chat_id):
        rules = self.get_blackjack_settings()
        if not rules["enabled"]:
            return "21点暂未开启。"
        if type(guarantee) is not int or not 1 <= guarantee <= rules["maximum_opening_guarantee"]:
            return f"保证金须为1～{rules['maximum_opening_guarantee']}的整数。"
        with self.transaction(), self._session() as session, self._bj3_scope(session):
            self._lock_gameplay_gate(session)
            group = session.get(GroupChatRecord, group_chat_id)
            if group is None or group.deleted_at or not group.games_enabled or "blackjack" not in group.enabled_game_types:
                return "本群未开启「21 点」。"
            if (self._performance_blocks_new_game_locked(session, group_chat_id)
                or self._active_random_event(session, group_chat_id) is not None
                or self._has_active_game(session, group_chat_id)
                or any(self._group_has_active_game_type(session, group_chat_id, k) for k in ("star_disk", "liar_dice", "truth_trade"))):
                return "当前群已有游戏或活动，请结束后再开桌。"
            user = session.scalar(select(UserRecord).where(UserRecord.platform_id == platform_id).with_for_update())
            if user is None:
                return "请先 /入职 名字。"
            if user.balance < guarantee:
                return "余额不足，未锁定保证金。"
            game = BlackjackGameRecord(group_chat_id=group_chat_id, dealer_user_id=user.id, state="signup",
                rules_version=3, stake=1, guarantee=guarantee, rake_percent_snapshot=rules["rake_percent"],
                created_at=now, deadline=now + timedelta(seconds=rules["signup_seconds"]),
                runtime=dict(rules=rules, variable_stakes=True, maximum_splits=MAX_SPLITS, phase="signup", dealer_name=user.display_name, seats=[],
                             hands=[], bets=[], splits={}, people={}, ledger=[], current=0, manual_users=[]))
            session.add(game)
            session.flush()
            self._bj3_people(game, user, "庄家")
            self._bj3_money(game, user, -guarantee, STAKE_SOURCE, now)
            self._blackjack_record_join(session, game, user.id, now)
            return self._blackjack_status(session, game)

    def blackjack_command(self, command, platform_id, now, group_chat_id, *, seat=None, amount=None, game_id=None):
        with self.transaction(), self._session() as session, self._bj3_scope(session):
            self._lock_gameplay_gate(session)
            game = self._blackjack_active(session, group_chat_id, lock=True)
            if game is None or game_id is not None and game.id != game_id:
                return "本群当前没有这桌21点。"
            if game.rules_version != 3:
                if game.rules_version == 2 and command == "/分牌":
                    return "分牌暂未开放。"
                return super().blackjack_command(command, platform_id, now, group_chat_id,
                                                 seat=seat, amount=amount, game_id=game_id)
            if now >= game.deadline:
                expired = self._blackjack_expire(session, game, now)
                if expired:
                    self._blackjack_announce(group_chat_id, expired)
                if (command == "/边注" and (not game.runtime["rules"]["predeal_seconds"]
                                              or not game.runtime["rules"]["betting_seconds"])
                        and game.runtime["phase"] in {"players", "dealer", "settlement", "finished"}):
                    return "外围已封盘，本局不再接受下注。"
                return "上一阶段已到时，请按最新提示操作。"
            d = game.runtime
            user = session.scalar(select(UserRecord).where(UserRecord.platform_id == platform_id).with_for_update())
            if user is None:
                return "请先 /入职 名字。"
            uid = str(user.id)
            dealer = user.id == game.dealer_user_id
            member = next((p for p in d["seats"] if p["user_id"] == uid), None)
            if command == "/加入":
                if d["phase"] != "signup":
                    return "报名已结束。"
                if dealer or member:
                    return "你已在桌上。"
                if len(d["seats"]) >= d["rules"]["maximum_players"]:
                    return f"本桌闲家已满（最多{d['rules']['maximum_players']}位）。"
                if not d.get("variable_stakes"):
                    amount = game.stake
                maximum = d["rules"].get("maximum_buy_in", 99999)
                if type(amount) is not int or not 1 <= amount <= maximum:
                    return f"请发送 /加入 金额，例如 /加入 20；带入金额为1～{maximum}整数。"
                error = self._bj3_funds(game, user, amount)
                if error:
                    if "承保" in error:
                        available = self._bj3_capacity(game)
                        retry = (f"也可降低下注，发送 /加入 {available} 或更低金额。"
                                 if available > 0 else "当前无剩余承保额度，请等待庄家补充后再加入。")
                        return (f"{error}本次未加入，不占座。\n"
                                f"庄家可发送 /补充保证金 {amount - available} 或更多；"
                                f"补充后请闲家重新发送 /加入 {amount}。\n{retry}")
                    return error
                number = len(d["seats"]) + 1
                d["seats"].append(dict(user_id=uid, seat=number))
                d["hands"].append(dict(user_id=uid, seat=number, index=0, cards=[], amount=amount, state="active", doubled=False))
                self._bj3_people(game, user, f"闲家{number}")
                self._bj3_money(game, user, -amount, STAKE_SOURCE, now)
                self._blackjack_record_join(session, game, user.id, now)
                return (f"{user.display_name} 入座闲家{number}，锁定 {amount}。"
                        f"当前 {len(d['seats'])}/{d['rules']['maximum_players']} 人。\n"
                        f"剩余承保额度 {self._bj3_capacity(game)}。")
            if command == "/补充保证金":
                if not dealer or d["phase"] not in {"signup", "predeal", "betting", "players", "dealer"}:
                    return "仅本局庄家可在牌局结束前补充保证金。"
                if type(amount) is not int or not 1 <= amount <= 99999:
                    return "请发送 /补充保证金 金额，金额为1～99999整数。"
                if game.guarantee + amount > d["rules"]["maximum_opening_guarantee"]:
                    return f"本局保证金上限为 {d['rules']['maximum_opening_guarantee']}。"
                if user.balance < amount:
                    return "余额不足，未补充保证金。"
                game.guarantee += amount
                d["added_guarantee"] = d.get("added_guarantee", 0) + amount
                self._bj3_money(game, user, -amount, STAKE_SOURCE, now)
                return f"庄家已追加保证金 {amount}，当前保证金 {game.guarantee}，剩余承保 {self._bj3_capacity(game)}。"
            if command == "/退出":
                if d["phase"] != "signup":
                    if not d.get("variable_stakes"):
                        return "已开始，不能退出或撤回下注。"
                    if d["phase"] not in {"predeal", "betting", "players", "dealer"}:
                        return "牌局正在结算，不能退出。"
                    if dealer:
                        d["dealer_forfeited"] = True
                        return self._bj3_prepare_settlement(session, game, now, reason="庄家中途退出")
                    if member is None:
                        return "仅庄家或已入座的闲家可退出。"
                    if uid in d.setdefault("forfeited_users", []):
                        return "你已退出本局。"
                    d["forfeited_users"].append(uid)
                    for hand in d["hands"]:
                        if hand["user_id"] == uid:
                            hand["state"] = "forfeited"
                    text = f"闲家{member['seat']} {user.display_name} 中途退出，所有手牌及跟随外围判负。"
                    if d["phase"] == "players" and d["hands"][d["current"]]["user_id"] == uid:
                        return text + "\n" + self._bj3_next(session, game, now)
                    return text
                if dealer:
                    return self._bj3_prepare_settlement(session, game, now, void=True)
                if member is None:
                    return "你未在本桌报名。"
                amount = next(h["amount"] for h in d["hands"] if h["user_id"] == uid and h["index"] == 0)
                self._bj3_money(game, user, amount, REFUND_SOURCE, now)
                d["seats"].remove(member)
                d["hands"] = [h for h in d["hands"] if h["user_id"] != uid]
                for number, p in enumerate(d["seats"], 1):
                    p["seat"] = number
                    next(h for h in d["hands"] if h["user_id"] == p["user_id"])["seat"] = number
                roster = "、".join(f"闲家{p['seat']} {d['people'][p['user_id']]['name']}" for p in d["seats"]) or "暂无闲家"
                return f"{user.display_name} 已退出，退回 {amount}。\n当前座位：{roster}"
            if command == "/开始":
                if not dealer or d["phase"] != "signup":
                    return "仅庄家可在报名时 /开始。"
                if not d["seats"]:
                    return "至少1位闲家后才能开始。"
                game.state, d["phase"], d["reminded"] = "betting", "predeal", False
                game.deadline = now + timedelta(seconds=d["rules"]["predeal_seconds"])
                if not d["rules"]["predeal_seconds"]:
                    return self._blackjack_expire(session, game, now)
                roster = "、".join(f"闲家{p['seat']} {d['people'][p['user_id']]['name']}" for p in d["seats"])
                return (f"【21点·外围开放】\n{roster}\n/边注 闲家1 20，可多次下注、投注不同闲家。\n"
                        f"剩余额度 {self._bj3_capacity(game)}，{game.deadline:%H:%M:%S} 发第一张牌。")
            if command == "/边注":
                if d["phase"] not in {"predeal", "betting"}:
                    return "外围尚未开放。" if d["phase"] == "signup" else "外围已封盘，本局不再接受下注。"
                if dealer or member:
                    return "庄家和闲家不能押外围。"
                if seat not in {p["seat"] for p in d["seats"]}:
                    return "请选择本桌已入座的闲家。"
                if type(amount) is not int or not 1 <= amount <= 99999:
                    return "每笔金额须为1～99999整数。"
                error = self._bj3_funds(game, user, amount)
                if error:
                    return (f"{error}\n请庄家补充保证金：/补充保证金 金额。"
                            if "承保" in error else error)
                self._bj3_people(game, user, "外围")
                d["bets"].append(dict(id=str(uuid4()), user_id=uid, seat=seat, amount=amount))
                self._bj3_money(game, user, -amount, STAKE_SOURCE, now)
                total = sum(b["amount"] for b in d["bets"] if b["user_id"] == uid and b["seat"] == seat)
                return f"{user.display_name} 押闲家{seat} +{amount}，该目标累计 {total}。\n剩余承保额度 {self._bj3_capacity(game)}。"
            if command in {"/要牌", "/停牌", "/加倍", "/分牌"}:
                if d["phase"] in {"predeal", "betting"}:
                    return ("外围下注中，请等待首张发牌及封盘。" if d["phase"] == "predeal" else
                            f"外围下注中，{game.deadline:%H:%M:%S} 封盘后开始行动。")
                if d["phase"] not in {"players", "dealer"}:
                    return "当前不在行动阶段。"
                return self._bj3_action(session, game, user, command, now)
            return "当前操作不适用于本局，请查看 /当前游戏。"

    @staticmethod
    def _bj3_funds(game, user, amount):
        available = BlackjackRepositoryMixin._bj3_capacity(game)
        if user.balance < amount:
            return "余额不足，本次未成功，未扣款。"
        if available < amount:
            return f"剩余承保 {available}，本次需 {amount}，未扣款。"
        return None

    def _bj3_next(self, session, game, now):
        d = game.runtime
        game.state = "playing"
        pending = sorted((i for i, h in enumerate(d["hands"]) if h["state"] == "active"),
                         key=lambda i: (d["hands"][i]["seat"], d["hands"][i]["index"]))
        if pending:
            d["current"] = pending[0]
            game.current_seat = d["hands"][pending[0]]["seat"]
            d["phase"] = "players"
        else:
            if d["hands"] and all(h["state"] in {"bust", "forfeited"} for h in d["hands"]):
                return "全部闲家手牌已爆牌或退赛，庄家自动获胜。\n" + self._bj3_prepare_settlement(session, game, now)
            d["phase"], game.current_seat = "dealer", 0
        game.deadline = now + timedelta(seconds=d["rules"]["action_seconds"])
        prompt = self._bj3_prompt(game)
        if d["phase"] == "dealer":
            hands = sorted(d["hands"], key=lambda h: (h["seat"], h["index"]))
            summary = ["【所有闲家牌型】"]
            summary.extend(
                f"{self._bj3_label(h, d)} {d['people'][h['user_id']]['name']}：{_hand(h['cards'])}"
                for h in hands
            )
            return "\n".join(summary) + "\n" + prompt
        return prompt

    def _bj3_action(self, session, game, user, command, now):
        d, uid = game.runtime, str(user.id)
        dealer = d["phase"] == "dealer"
        h = None if dealer else d["hands"][d["current"]]
        if (dealer and user.id != game.dealer_user_id) or (not dealer and h["user_id"] != uid):
            return "请等待自己的回合。"
        if dealer and command not in {"/要牌", "/停牌"}:
            return "庄家仅可 /要牌 或 /停牌。"
        if command == "/分牌":
            maximum_splits = d.get("maximum_splits", LEGACY_MAX_SPLITS)
            if d["splits"].get(uid, 0) >= maximum_splits:
                return f"本局已分牌{maximum_splits}次，不能再分。"
            if not self._bj3_can_split(d, h):
                return "需当前手恰好两张牌且未加倍才能分牌。"
            error = self._bj3_funds(game, user, h["amount"])
            if error:
                return (f"{error}\n请庄家补充保证金：/补充保证金 金额。"
                        if "承保" in error else error)
            index = max(p["index"] for p in d["hands"] if p["user_id"] == uid) + 1
            moved = h["cards"].pop()
            split_amount = h["amount"]
            other = dict(user_id=uid, seat=h["seat"], index=index, cards=[moved], amount=split_amount, state="active", doubled=False)
            d["hands"].append(other)
            d["splits"][uid] = d["splits"].get(uid, 0) + 1
            self._bj3_money(game, user, -split_amount, STAKE_SOURCE, now)
            self._bj3_manual(d, uid)
            game.deadline = now + timedelta(seconds=d["rules"]["action_seconds"])
            text = (f"闲家{h['seat']} 分牌 +{split_amount}，已分 {d['splits'][uid]}/{maximum_splits} 次。\n"
                    f"{self._bj3_label(h, d)}：牌型：{_hand(h['cards'])}｜赌注 {h['amount']}\n\n"
                    f"{self._bj3_label(other, d)}：牌型：{_hand(other['cards'])}｜赌注 {other['amount']}\n")
            if d["splits"][uid] == 1:
                text += "已有外围跟随A手。\n"
            return text + "\n" + self._bj3_operations(game)
        if command == "/加倍":
            error = self._bj3_funds(game, user, h["amount"])
            if error:
                return (f"{error}\n请庄家补充保证金：/补充保证金 金额。"
                        if "承保" in error else error)
        if command != "/停牌" and not game.deck:
            return self._bj3_prepare_settlement(session, game, now, void=True, reason="牌堆耗尽")
        self._bj3_manual(d, uid)
        label = f"庄家 {d['dealer_name']}" if dealer else f"{self._bj3_label(h, d)} {d['people'][uid]['name']}"
        if command == "/加倍":
            self._bj3_money(game, user, -h["amount"], STAKE_SOURCE, now)
            h["amount"] *= 2
            h["doubled"] = True
        cards = game.dealer_cards if dealer else h["cards"]
        drawn = None
        if command != "/停牌":
            drawn = self._blackjack_draw(game)
            cards = [*cards, drawn]
            if dealer:
                game.dealer_cards = cards
            else:
                h["cards"] = cards
        points = _points(cards)
        done = command in {"/停牌", "/加倍"} or points > 21 or (dealer and points == 21)
        status = "爆牌待结算" if points > 21 else "21点自动停牌" if dealer and points == 21 else "停牌" if done else ""
        action = f"加倍至 {h['amount']}，" if command == "/加倍" else ""
        text = (f"{label} {action}" + (f"补到 {_hand([drawn])}：\n" if drawn else "")
                + f"牌型：{_hand(cards)}" + (f"，{status}" if status else ""))
        if done:
            if dealer:
                return text + "\n" + self._bj3_prepare_settlement(session, game, now)
            h["state"] = "bust" if points > 21 else "twenty_one" if points == 21 else "stood"
            return text + "\n" + self._bj3_next(session, game, now)
        game.deadline = now + timedelta(seconds=d["rules"]["action_seconds"])
        return text + "\n\n" + self._bj3_operations(game)

    @staticmethod
    def _bj3_manual(d, uid):
        if uid not in d["manual_users"]:
            d["manual_users"].append(uid)

    def _blackjack_expire(self, session, game, now):
        if game.rules_version != 3:
            return super()._blackjack_expire(session, game, now)
        d = game.runtime
        if d["phase"] == "signup":
            return self._bj3_prepare_settlement(session, game, now, void=True, reason="报名超时")
        if d["phase"] == "predeal":
            betting_seconds = d["rules"]["betting_seconds"]
            deck = list(build_deck())
            SystemRandom().shuffle(deck)
            game.deck = [[c.suit, c.rank] for c in deck]
            game.dealer_cards = [self._blackjack_draw(game)]
            for h in d["hands"]:
                h["cards"] = [self._blackjack_draw(game)]
            betting_deadline = game.deadline + timedelta(seconds=betting_seconds)
            if betting_seconds and now < betting_deadline:
                d["phase"], d["reminded"] = "betting", False
                game.deadline = betting_deadline
                remaining = int((betting_deadline - now).total_seconds())
                return self._blackjack_status(session, game) + f"\n外围还剩{remaining}秒，封盘后闲家开始行动。"
            return self._bj3_close_betting(session, game, now, show_first_cards=True)
        if d["phase"] == "betting":
            return self._bj3_close_betting(session, game, now)
        if d["phase"] == "players":
            h = d["hands"][d["current"]]
            h["state"] = "stood"
            return f"{self._bj3_label(h, d)} 超时停牌：{_hand(h['cards'])}\n" + self._bj3_next(session, game, now)
        if d["phase"] == "dealer":
            return f"庄家超时停牌：{_hand(game.dealer_cards)}\n" + self._bj3_prepare_settlement(session, game, now)
        return self._bj3_try_settle(session, game, now)

    def _bj3_close_betting(self, session, game, now, *, show_first_cards=False):
        d = game.runtime
        lines = []
        if show_first_cards:
            lines = ["【21点·首张明牌】", f"庄家 {d['dealer_name']}：{_hand(game.dealer_cards)}"]
            lines.extend(f"{self._bj3_label(h, d)} {d['people'][h['user_id']]['name']}：{_hand(h['cards'])}" for h in d["hands"])
        lines.append(f"【外围已封盘】{len(d['bets'])}笔，共 {sum(b['amount'] for b in d['bets'])}。")
        lines.append(self._bj3_next(session, game, now))
        return "\n".join(lines)

    def run_blackjack_jobs(self, now, group_chat_id):
        with self.transaction(), self._session() as session, self._bj3_scope(session):
            self._lock_gameplay_gate(session)
            game = self._blackjack_active(session, group_chat_id, lock=True)
            if game is None:
                return
            if game.rules_version != 3:
                return super().run_blackjack_jobs(now, group_chat_id)
            if now >= game.deadline:
                text = self._blackjack_expire(session, game, now)
                if text:
                    self._blackjack_announce(group_chat_id, text)
            else:
                d = game.runtime
                reminder_phase = "betting" if d["rules"]["betting_seconds"] else "predeal"
                seconds = d["rules"]["reminder_seconds"]
                if d["phase"] == reminder_phase and not d.get("reminded") and now >= game.deadline - timedelta(seconds=seconds):
                    d["reminded"] = True
                    self._blackjack_announce(
                        group_chat_id,
                        f"【外围最后{seconds}秒】\n{game.deadline:%H:%M:%S} 统一封盘，可继续 /边注 闲家1 20。",
                    )

    @staticmethod
    def _bj3_check_ledger(session, game):
        session.flush()
        rows = list(session.scalars(select(BalanceTransactionRecord).where(
            BalanceTransactionRecord.memo.startswith(f"bj3:{game.id}:"))))
        actual = {r.memo: (str(r.user_id), r.amount, r.source) for r in rows}
        expected = {r["memo"]: (r["user_id"], r["amount"], r["source"]) for r in game.runtime["ledger"]}
        if len(actual) != len(rows) or len(expected) != len(game.runtime["ledger"]) or actual != expected:
            raise LedgerMismatch("本局逐笔余额流水不符")
        return rows

    def _bj3_prepare_settlement(self, session, game, now, *, void=False, reason=""):
        d = game.runtime
        d.update(phase="settlement", void=void, void_reason=reason)
        game.current_seat = None
        game.deadline = now + timedelta(seconds=60)
        # Flush the final card/result before the payout savepoint. A failed audit
        # must preserve this exact outcome and all previously committed stakes.
        flag_modified(game, "runtime")
        session.flush()
        return self._bj3_try_settle(session, game, now)

    def _bj3_try_settle(self, session, game, now):
        try:
            with session.begin_nested():
                return self._bj3_settle(session, game, now)
        except LedgerMismatch as error:
            d = game.runtime
            first = not d.get("audit_error")
            d["audit_error"] = str(error)
            game.deadline = now + timedelta(seconds=60)
            flag_modified(game, "runtime")
            if first:
                session.add(AuditEventRecord(event_type="blackjack_ledger_mismatch", actor="system",
                    payload=dict(game_id=str(game.id), error=str(error)), created_at=now))
                return "本局资金校验异常，暂未完成结算，待核对后处理。"
            return ""

    def _bj3_settle(self, session, game, now):
        d = game.runtime
        void = d["void"]
        rows = self._bj3_check_ledger(session, game)
        paid, refunded, gross = defaultdict(int), defaultdict(int), defaultdict(int)
        for row in rows:
            uid = str(row.user_id)
            if row.source == STAKE_SOURCE and row.amount < 0:
                paid[uid] -= row.amount
            elif row.source == REFUND_SOURCE and row.amount > 0:
                refunded[uid] += row.amount
            else:
                raise LedgerMismatch("结算前出现非预期资金记录")
        locked = defaultdict(int, {str(game.dealer_user_id): game.guarantee})
        for h in d["hands"]:
            locked[h["user_id"]] += h["amount"]
            h["result"] = "void" if void else "loss" if h.get("state") == "forfeited" else outcome(h["cards"], game.dealer_cards)
            h["gross"] = h["amount"] * ({"win": 2, "push": 1, "loss": 0, "void": 1}[h["result"]])
            gross[h["user_id"]] += h["gross"]
        for bet in d["bets"]:
            locked[bet["user_id"]] += bet["amount"]
            target = next(h for h in d["hands"] if h["seat"] == bet["seat"] and h["index"] == 0)
            bet["result"] = target["result"]
            bet["gross"] = bet["amount"] * {"win": 2, "push": 1, "loss": 0, "void": 1}[bet["result"]]
            gross[bet["user_id"]] += bet["gross"]
        if d.get("dealer_forfeited") and not void:
            # Return all non-forfeited bets, then share the dealer's guarantee
            # by their actual stake, preserving insertion order for remainders.
            weights = defaultdict(int)
            order = []
            for item in [*d["hands"], *d["bets"]]:
                uid = item["user_id"]
                target = item if "index" in item else next(h for h in d["hands"] if h["seat"] == item["seat"] and h["index"] == 0)
                if target["state"] == "forfeited":
                    continue
                if uid not in weights:
                    order.append(uid)
                weights[uid] += item["amount"]
                gross[uid] += item["amount"] - item["gross"]
                item["result"] = "push"
                item["gross"] = item["amount"]
            total_weight = sum(weights.values())
            if not total_weight:
                d["dealer_forfeited"] = False
            else:
                order = [uid for uid in d["people"] if uid in weights]
                shares = {uid: game.guarantee * weights[uid] // total_weight for uid in order}
                remainder = game.guarantee - sum(shares.values())
                for uid in order[:remainder]:
                    shares[uid] += 1
                for uid, share in shares.items():
                    gross[uid] += share
                d["dealer_forfeit_shares"] = shares
        all_ids = set(paid) | set(refunded) | set(locked)
        if any(paid[uid] - refunded[uid] != locked[uid] for uid in all_ids):
            raise LedgerMismatch("逐人有效锁款与投注不符")
        dealer_id = str(game.dealer_user_id)
        gross[dealer_id] = sum(locked.values()) - sum(gross.values())
        if gross[dealer_id] < 0 or self._bj3_capacity(game) < 0:
            raise LedgerMismatch("庄家保证金不足")
        deductions = {uid: 0 if void else max(0, gross[uid] + refunded[uid] - paid[uid]) * game.rake_percent_snapshot // 100
                      for uid in all_ids}
        payouts = {uid: gross[uid] - deductions[uid] for uid in all_ids}
        rake = sum(deductions.values())
        total, refunds = sum(paid.values()), sum(refunded.values())
        if sum(payouts.values()) + refunds + rake != total:
            raise LedgerMismatch("预计返还、退款与抽水不守恒")
        users = {str(u.id): u for u in session.scalars(select(UserRecord).where(
            UserRecord.id.in_([UUID(uid) for uid in all_ids])).order_by(UserRecord.id).with_for_update())}
        balances = {uid: user.balance for uid, user in users.items()}
        for uid in sorted(all_ids):
            self._bj3_money(game, users[uid], payouts[uid], REFUND_SOURCE if void else PAYOUT_SOURCE, now)
        flag_modified(game, "runtime")
        session.flush()
        self._bj3_check_ledger(session, game)
        actual_balances = {str(uid): balance for uid, balance in session.execute(
            select(UserRecord.id, UserRecord.balance).where(UserRecord.id.in_([UUID(uid) for uid in all_ids])))}
        if any(actual_balances[uid] != balances[uid] + payouts[uid] for uid in all_ids):
            raise LedgerMismatch("实际钱包返还不符")
        actual = list(session.scalars(select(BalanceTransactionRecord).where(
            BalanceTransactionRecord.memo.startswith(f"bj3:{game.id}:"))))
        if sum(r.amount for r in actual) != -rake:
            raise LedgerMismatch("实际资金流水不守恒")
        stats = {uid: dict(name=d["people"][uid]["name"], role=d["people"][uid]["role"], hands=1,
                          paid=paid[uid], refunded=refunded[uid], returned=payouts[uid] + refunded[uid],
                          payout=payouts[uid], rake=deductions[uid], net=payouts[uid]+refunded[uid]-paid[uid]) for uid in all_ids}
        d.update(stats=stats, phase="cancelled" if void else "finished", audit_error=None,
                 audit=dict(total=total, refunded=refunds, payout=sum(payouts.values()), rake=rake, verified=True))
        game.dealer_payout = payouts[dealer_id]
        game.rake_amount = rake
        game.state, game.finished_at = ("cancelled" if void else "finished"), now
        game.deadline = game.current_seat = None
        session.add(BlackjackHandRecord(game_id=game.id, number=1, created_at=game.created_at, settled_at=now,
            payload=dict(void=void, dealer_cards=list(game.dealer_cards), players=deepcopy(d["hands"]),
                         bets=deepcopy(d["bets"]), manual_users=list(d["manual_users"]), audit=deepcopy(d["audit"]))))
        flag_modified(game, "runtime")
        session.flush()
        return self._bj3_result(game)

    def _bj3_result(self, game):
        d, audit = game.runtime, game.runtime["audit"]
        if d["void"]:
            return (f"【本局作废】{d.get('void_reason') or '牌局取消'}，未退本金与保证金已退回，不抽水。\n"
                    f"退款校验：已退 {audit['refunded']}＋本次退 {audit['payout']}＝总锁款 {audit['total']} ✓")
        lines = ["【21点·结算】",
                 f"庄家 {d['dealer_name']}：{_hand(game.dealer_cards)}"]
        if d.get("dealer_forfeited"):
            lines.append("庄家中途退出，保证金按有效下注比例分配。")
        for h in sorted(d["hands"], key=lambda h: (h["seat"], h["index"])):
            lines.append(f"{self._bj3_label(h, d)} {d['people'][h['user_id']]['name']}：{_hand(h['cards'])}｜{LABELS[h['result']]}")
        lines.append("【资金流水】")
        for uid, p in sorted(d["stats"].items(), key=lambda item: (item[0] != str(game.dealer_user_id), item[1]["role"], item[0])):
            refund = f"｜已退 {p['refunded']}" if p["refunded"] else ""
            lines.append(f"{p['name']}：投入 {p['paid']}｜返还 {p['payout']}{refund}｜净收益 {p['net']:+}")
        counts = {result: sum(b["result"] == result for b in d["bets"]) for result in ("win", "loss", "push")}
        lines.extend([f"外围 {len(d['bets'])}笔：胜{counts['win']}／负{counts['loss']}／和{counts['push']}",
                      f"抽水 {audit['rake']}（{game.rake_percent_snapshot}%）",
                      f"流水校验：返还 {audit['payout']}＋已退款 {audit['refunded']}＋抽水 {audit['rake']}＝总锁款 {audit['total']} ✓"])
        return "\n".join(lines)

    def _blackjack_finish(self, session, game, now, *, void=False):
        if game.rules_version != 3:
            return super()._blackjack_finish(session, game, now, void=void)
        with self._bj3_scope(session):
            if game.runtime["phase"] == "settlement":
                return self._bj3_try_settle(session, game, now)
            return self._bj3_prepare_settlement(session, game, now, void=void, reason="管理员作废" if void else "")

    def blackjack_admin(self, *, page=1, game_id=None, hand_page=1, active_only=False):
        result = super().blackjack_admin(page=page, game_id=game_id, hand_page=hand_page, active_only=active_only)
        with self._session() as session:
            for item in result["items"]:
                if item["version"] != 3:
                    continue
                game = session.get(BlackjackGameRecord, UUID(item["id"]))
                d = game.runtime
                stats = deepcopy(d.get("stats", {}))
                if not stats:
                    for uid, person in d["people"].items():
                        entries = [e for e in d["ledger"] if e["user_id"] == uid]
                        stats[uid] = dict(name=person["name"], role=person["role"], hands=0,
                            paid=-sum(e["amount"] for e in entries if e["amount"] < 0),
                            returned=sum(e["amount"] for e in entries if e["amount"] > 0), rake=0)
                item.update(phase=PHASES[d["phase"]], number=0 if d["phase"] == "signup" else 1,
                    remaining=game.dealer_payout if game.finished_at else game.guarantee,
                    contributed=game.guarantee, stats=stats, currency=self.get_game_settings().currency_name,
                    reserved=sum(h["amount"] for h in d["hands"]) + sum(b["amount"] for b in d["bets"]),
                    added=d.get("added_guarantee", 0), dealer_rake=d.get("stats", {}).get(str(game.dealer_user_id), {}).get("rake", 0),
                    private_delivery="not_applicable", table=self._blackjack_status(session, game),
                    public_hands=deepcopy(d["hands"]), side_bets=deepcopy(d["bets"]),
                    transactions=deepcopy(d["ledger"]), audit=deepcopy(d.get("audit")),
                    audit_error=d.get("audit_error"), has_more_hands=False)
        return result

    def void_blackjack_hand(self, game_id, number, now, *, end=False, actor="管理员", reason="管理员手动作废"):
        with self.transaction(), self._session() as session, self._bj3_scope(session):
            self._lock_gameplay_gate(session)
            game = session.get(BlackjackGameRecord, UUID(str(game_id)), with_for_update=True)
            if game is None or game.rules_version != 3:
                return super().void_blackjack_hand(game_id, number, now, end=end, actor=actor, reason=reason)
            expected = 0 if game.runtime["phase"] == "signup" else 1
            if game.state not in BLACKJACK_ACTIVE or number != expected or game.runtime["phase"] == "settlement":
                raise ValueError("牌局状态已变化或正在核对资金，请刷新")
            text = self._bj3_prepare_settlement(session, game, now, void=True, reason=reason)
            session.add(AuditEventRecord(event_type="blackjack_hand_void", actor=actor,
                payload=dict(game_id=str(game.id), number=number, reason=reason, end=True,
                             completed=game.state == "cancelled"), created_at=now))
            if text:
                self._blackjack_announce(game.group_chat_id, text)
            return dict(ok=game.state == "cancelled", pending=game.state != "cancelled")
