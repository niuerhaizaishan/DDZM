from __future__ import annotations

from datetime import datetime, timedelta
from random import SystemRandom
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .club_card_games import blackjack_total
from .schema import BlackjackGameRecord, BlackjackWagerRecord, GroupChatRecord, UserRecord
from .texas_holdem import Card, build_deck, format_card


BLACKJACK_ACTIVE = ("signup", "betting", "playing")
MAX_BLACKJACK_AMOUNT = 99999
SIGNUP_TIME = timedelta(seconds=120)
BETTING_TIME = timedelta(seconds=45)
ACTION_TIME = timedelta(seconds=120)
OUTCOME_LABEL = {"win": "胜", "loss": "负", "push": "和", "void": "作废"}
STAKE_SOURCE = "blackjack_stake"
PAYOUT_SOURCE = "blackjack_payout"
REFUND_SOURCE = "blackjack_refund"


def _points(cards: list[list]) -> int:
    return blackjack_total(cards)[0]


def _hand(cards: list[list]) -> str:
    if not cards:
        return ""
    point = _points(cards)
    faces = " ".join(
        format_card(Card(suit, rank)).removesuffix("1") + "A" if rank == 14
        else format_card(Card(suit, rank))
        for suit, rank in cards
    )
    return f"{faces}（{point} 点{'，爆牌' if point > 21 else ''}）"


def _seat_name(seat: int) -> str:
    return f"闲家{seat}" if seat else "庄家"


def _seat_outcome(points: int, dealer: int) -> str:
    if points > 21:
        return "loss"
    if dealer > 21 or points > dealer:
        return "win"
    return "loss" if points < dealer else "push"


class BlackjackRepositoryMixin:
    @staticmethod
    def _blackjack_active(
        session: Session, group_chat_id: UUID, *, lock: bool = False,
    ) -> BlackjackGameRecord | None:
        stmt = select(BlackjackGameRecord).where(
            BlackjackGameRecord.group_chat_id == group_chat_id,
            BlackjackGameRecord.state.in_(BLACKJACK_ACTIVE),
        )
        return session.scalar(stmt.with_for_update() if lock else stmt)

    @staticmethod
    def _blackjack_seats(
        session: Session, game: BlackjackGameRecord,
    ) -> list[tuple[BlackjackWagerRecord, UserRecord]]:
        return list(session.execute(
            select(BlackjackWagerRecord, UserRecord)
            .join(UserRecord, UserRecord.id == BlackjackWagerRecord.user_id)
            .where(
                BlackjackWagerRecord.game_id == game.id,
                BlackjackWagerRecord.is_side.is_(False),
            )
            .order_by(BlackjackWagerRecord.seat)
        ))

    @staticmethod
    def _blackjack_capacity(session: Session, game: BlackjackGameRecord) -> int:
        reserved = session.scalar(
            select(func.coalesce(func.sum(BlackjackWagerRecord.amount), 0))
            .where(BlackjackWagerRecord.game_id == game.id)
        )
        return game.guarantee - reserved

    def open_blackjack(
        self, platform_id: str, stake: int, guarantee: int, now: datetime, group_chat_id: UUID,
    ) -> str:
        if not 1 <= stake <= guarantee <= MAX_BLACKJACK_AMOUNT:
            return f"底注和保证金须为 1～{MAX_BLACKJACK_AMOUNT} 的整数，保证金须至少覆盖一席底注。"
        with self.transaction(), self._session() as session:
            self._lock_gameplay_gate(session)
            group = session.get(GroupChatRecord, group_chat_id)
            if (
                group is None or group.deleted_at is not None or not group.games_enabled
                or "blackjack" not in group.enabled_game_types
            ):
                return "本群未开启「21 点」。"
            if (
                self._performance_blocks_new_game_locked(session, group_chat_id)
                or self._active_random_event(session, group_chat_id) is not None
                or self._has_active_game(session, group_chat_id)
                or any(self._group_has_active_game_type(session, group_chat_id, game)
                       for game in ("star_disk", "liar_dice", "truth_trade"))
            ):
                return "当前群已有游戏或活动进行中，请结束后再开桌。"
            dealer = session.scalar(
                select(UserRecord).where(UserRecord.platform_id == platform_id).with_for_update()
            )
            if dealer is None:
                return "请先用 /入职 名字 加入摸鱼公司。"
            if dealer.balance < guarantee:
                return "余额不足，无法锁定庄家保证金。"
            game = BlackjackGameRecord(
                group_chat_id=group_chat_id, dealer_user_id=dealer.id, state="signup",
                stake=stake, guarantee=guarantee, deadline=now + SIGNUP_TIME, created_at=now,
                rake_percent_snapshot=self.get_club_game_economy_settings("blackjack").rake_percent,
            )
            session.add(game)
            session.flush()
            self._apply_balance_change(
                dealer, -guarantee, STAKE_SOURCE, now, memo=f"{game.id} 庄家保证金",
            )
            self._blackjack_record_join(session, game, dealer.id, now)
            return self._blackjack_status(session, game)

    @staticmethod
    def _blackjack_record_join(session, game, user_id, now):
        from .newcomer_games import queue_join
        queue_join(session, "blackjack", BlackjackGameRecord, game.id, user_id, now)

    def blackjack_status(self, platform_id: str, group_chat_id: UUID) -> str:
        with self._session() as session:
            game = self._blackjack_active(session, group_chat_id)
            if game is None:
                return "本群当前没有 21 点牌局。"
            return self._blackjack_status(session, game, platform_id=platform_id)

    def _blackjack_status(
        self, session: Session, game: BlackjackGameRecord, *, platform_id: str | None = None,
    ) -> str:
        dealer = session.get(UserRecord, game.dealer_user_id)
        seats = self._blackjack_seats(session, game)
        names = {wager.seat: user.display_name for wager, user in seats}
        names[0] = dealer.display_name
        currency = self.get_game_settings().currency_name
        phase = {"signup": "报名中", "betting": "边注开放", "playing": "进行中"}[game.state]
        lines = [f"【21 点 · {phase}】",
                 f"庄家 {dealer.display_name} {_hand(game.dealer_cards)}".rstrip()]
        lines.extend(
            f"闲家{wager.seat} {user.display_name} {_hand(wager.cards)}".rstrip()
            for wager, user in seats
        )
        if game.state == "signup":
            lines.append(f"底注 {game.stake} {currency} · 庄家保证金 {game.guarantee} {currency}")
            lines.append("闲家发 /加入，庄家发 /开始。")
        elif game.state == "betting":
            lines.append(f"剩余可接边注 {self._blackjack_capacity(session, game)} {currency}")
            lines.append("观众可发 /边注 闲家1 20，每人一笔，开牌前封盘。")
        else:
            action = "/要牌"
            if game.current_seat or _points(game.dealer_cards) >= 17:
                action += " 或 /停牌"
            lines.append(f"轮到{_seat_name(game.current_seat)} {names[game.current_seat]}，请发 {action}。")
        lines.append(f"截止 {game.deadline:%H:%M:%S}")
        if platform_id:
            wager = session.scalar(
                select(BlackjackWagerRecord)
                .join(UserRecord, UserRecord.id == BlackjackWagerRecord.user_id)
                .where(
                    BlackjackWagerRecord.game_id == game.id, UserRecord.platform_id == platform_id,
                )
            )
            if wager is not None and wager.is_side:
                lines.append(f"你的边注：闲家{wager.seat} · {wager.amount} {currency}，待结算。")
        return "\n".join(lines)

    def blackjack_command(
        self, command: str, platform_id: str, now: datetime, group_chat_id: UUID,
        *, seat: int | None = None, amount: int | None = None, game_id: UUID | None = None,
    ) -> str:
        with self.transaction(), self._session() as session:
            self._lock_gameplay_gate(session)
            game = self._blackjack_active(session, group_chat_id, lock=True)
            if game is None or (game_id is not None and game.id != game_id):
                return "本群当前没有这桌 21 点牌局。"
            if now >= game.deadline:
                self._blackjack_announce(
                    group_chat_id, self._blackjack_expire(session, game, now),
                )
                return "上一阶段已到时，请按最新牌桌提示操作。"
            user = session.scalar(select(UserRecord).where(UserRecord.platform_id == platform_id))
            if user is None:
                return "请先用 /入职 名字 加入摸鱼公司。"
            wager = session.get(BlackjackWagerRecord, (game.id, user.id))
            dealer = user.id == game.dealer_user_id
            if command == "/开始":
                if game.state != "signup" or not dealer:
                    return "只有庄家可在报名阶段发 /开始。"
                if not self._blackjack_seats(session, game):
                    return "至少一位闲家入座后才能开始。"
                game.state = "betting"
                game.deadline = now + BETTING_TIME
                return self._blackjack_status(session, game)
            if command == "/退出":
                return self._blackjack_leave(session, game, user, wager, dealer, now)
            if command in {"/要牌", "/停牌"}:
                return self._blackjack_player_action(session, game, wager, dealer, command, now)
            if command == "/加入":
                if game.state != "signup":
                    return "报名已截止。"
                if dealer or wager is not None:
                    return "你已在本桌入座。"
                seats = self._blackjack_seats(session, game)
                if len(seats) == 5:
                    return "本桌已满 5 位闲家。"
                seat = len(seats) + 1
                amount = game.stake
            elif command == "/边注":
                if game.state != "betting":
                    return "边注仅在庄家开始后、发牌前开放。"
                if dealer or wager is not None:
                    return "每位观众每局限下一笔边注；庄家和闲家已在桌上参局。"
                if not any(row.seat == seat for row, _ in self._blackjack_seats(session, game)):
                    return "请选择本局已入座的闲家 1～5。"
                if amount is None or not 1 <= amount <= MAX_BLACKJACK_AMOUNT:
                    return f"边注金额须为 1～{MAX_BLACKJACK_AMOUNT} 的整数。"
            else:
                raise ValueError(f"unknown blackjack command: {command}")
            available = self._blackjack_capacity(session, game)
            if amount > available:
                return f"庄家保证金剩余可承保 {available}，本笔未成功。"
            session.refresh(user, with_for_update=True)
            if user.balance < amount:
                return "余额不足，本笔未成功。"
            is_side = command == "/边注"
            session.add(BlackjackWagerRecord(
                game_id=game.id, user_id=user.id, seat=seat, amount=amount, is_side=is_side,
            ))
            target = f"边注 闲家{seat}" if is_side else f"闲家{seat} 底注"
            self._apply_balance_change(
                user, -amount, STAKE_SOURCE, now, memo=f"{game.id} {target}",
            )
            if not is_side:
                self._blackjack_record_join(session, game, user.id, now)
            currency = self.get_game_settings().currency_name
            return f"{user.display_name}：{target} 已确认，锁定 {amount} {currency}。"

    def _blackjack_leave(self, session, game, user, wager, dealer, now) -> str:
        if game.state != "signup":
            return "已锁定座位和下注，请等待本局结算。"
        if dealer:
            self._blackjack_finish(session, game, now, void=True)
            return "庄家已退出，21 点牌局取消，已退回全部锁定款项。"
        if wager is None:
            return "你当前没有在本桌报名。"
        original_seat = wager.seat
        self._apply_balance_change(
            user, wager.amount, REFUND_SOURCE, now, memo=f"{game.id} 报名退出",
        )
        session.delete(wager)
        for later, _ in self._blackjack_seats(session, game):
            if later.seat > original_seat:
                later.seat -= 1
        return "已退出 21 点报名，底注已退回，剩余闲家按报名顺序重新编号。"

    def _blackjack_player_action(self, session, game, wager, dealer, command, now) -> str:
        actor_seat = 0 if dealer else wager.seat if wager is not None and not wager.is_side else None
        if game.state != "playing" or actor_seat != game.current_seat:
            return "请等轮到你的座位再行动。"
        cards = game.dealer_cards if dealer else wager.cards
        if dealer and command == "/停牌" and _points(cards) < 17:
            return "庄家低于 17 点必须 /要牌。"
        if command == "/要牌":
            cards = [*cards, self._blackjack_draw(game)]
            if dealer:
                game.dealer_cards = cards
            else:
                wager.cards = cards
        action_text = f"{_seat_name(actor_seat)}{'要牌' if command == '/要牌' else '停牌'}，{_hand(cards)}"
        if command == "/停牌" or _points(cards) >= 21:
            if dealer:
                return f"{action_text}\n{self._blackjack_finish(session, game, now)}"
            self._blackjack_next(session, game, now)
        else:
            game.deadline = now + ACTION_TIME
        return f"{action_text}\n{self._blackjack_status(session, game)}"

    @staticmethod
    def _blackjack_draw(game: BlackjackGameRecord) -> list:
        card = game.deck[-1]
        game.deck = game.deck[:-1]
        return card

    def _blackjack_next(self, session: Session, game: BlackjackGameRecord, now: datetime) -> None:
        game.current_seat = next(
            (wager.seat for wager, _ in self._blackjack_seats(session, game)
             if wager.seat > game.current_seat and _points(wager.cards) < 21),
            0,
        )
        game.deadline = now + ACTION_TIME

    def _blackjack_finish(self, session, game, now, *, void: bool = False) -> str:
        seats = self._blackjack_seats(session, game)
        dealer_total = _points(game.dealer_cards)
        outcomes = {
            wager.seat: "void" if void else _seat_outcome(_points(wager.cards), dealer_total)
            for wager, _ in seats
        }
        wagers = list(session.scalars(select(BlackjackWagerRecord).where(
            BlackjackWagerRecord.game_id == game.id,
        )))
        users = {user.id: user for user in session.scalars(
            select(UserRecord)
            .where(
                (UserRecord.id == game.dealer_user_id)
                | UserRecord.id.in_(select(BlackjackWagerRecord.user_id).where(
                    BlackjackWagerRecord.game_id == game.id,
                ))
            )
            .order_by(UserRecord.id)
            .with_for_update()
        )}
        source = REFUND_SOURCE if void else PAYOUT_SOURCE
        available = game.guarantee
        total_rake = 0
        for wager in wagers:
            wager.outcome = outcomes[wager.seat]
            multiplier = {"win": 2, "loss": 0, "push": 1, "void": 1}[wager.outcome]
            gross_payout = wager.amount * multiplier
            available += wager.amount - gross_payout
            rake = max(0, gross_payout - wager.amount) * game.rake_percent_snapshot // 100
            wager.payout = gross_payout - rake
            total_rake += rake
            target = "边注" if wager.is_side else "底注"
            self._apply_balance_change(
                users[wager.user_id], wager.payout, source, now,
                memo=f"{game.id} {target} 闲家{wager.seat} {OUTCOME_LABEL[wager.outcome]}",
            )
        if available < 0:
            raise RuntimeError("blackjack guarantee is insufficient")
        dealer_rake = max(0, available - game.guarantee) * game.rake_percent_snapshot // 100
        available -= dealer_rake
        total_rake += dealer_rake
        self._apply_balance_change(
            users[game.dealer_user_id], available, source, now, memo=f"{game.id} 庄家",
        )
        game.dealer_payout = available
        game.rake_amount = total_rake
        game.state = "cancelled" if void else "finished"
        game.deadline = None
        game.current_seat = None
        game.finished_at = now
        if void:
            return "21 点牌局已作废，庄家保证金、闲家底注和边注本金均已退回。"
        currency = self.get_game_settings().currency_name
        dealer = users[game.dealer_user_id]
        lines = [
            "【21 点结算】",
            f"庄家 {dealer.display_name} {_hand(game.dealer_cards)} · 净额 {available - game.guarantee:+} {currency}",
        ]
        lines.extend(
            f"闲家{wager.seat} {user.display_name} {_hand(wager.cards)} · {OUTCOME_LABEL[wager.outcome]}"
            f"（净额 {wager.payout - wager.amount:+} {currency}）"
            for wager, user in seats
        )
        lines.append(f"系统抽水：{total_rake} {currency}（{game.rake_percent_snapshot}%）")
        if any(wager.is_side for wager in wagers):
            lines.append("边注已随所押闲家结算。")
        return "\n".join(lines)

    def _blackjack_expire(self, session, game, now) -> str:
        if game.state == "signup":
            self._blackjack_finish(session, game, now, void=True)
            return "21 点报名超时，已自动取消并退回全部锁定款项。"
        if game.state == "betting":
            deck = list(build_deck())
            SystemRandom().shuffle(deck)
            game.deck = [[card.suit, card.rank] for card in deck]
            game.dealer_cards = [self._blackjack_draw(game)]
            for wager, _ in self._blackjack_seats(session, game):
                wager.cards = [self._blackjack_draw(game), self._blackjack_draw(game)]
            game.state = "playing"
            game.current_seat = 0
            self._blackjack_next(session, game, now)
            return f"边注已封盘，庄家先亮一张牌。\n{self._blackjack_status(session, game)}"
        if game.current_seat:
            previous_seat = game.current_seat
            self._blackjack_next(session, game, now)
            return f"闲家{previous_seat} 超时，自动停牌。\n{self._blackjack_status(session, game)}"
        cards = list(game.dealer_cards)
        while _points(cards) < 17:
            cards.append(self._blackjack_draw(game))
        game.dealer_cards = cards
        return f"庄家超时，系统已补牌并完成结算。\n{self._blackjack_finish(session, game, now)}"

    def _blackjack_announce(self, group_chat_id: UUID, message: str) -> None:
        self.enqueue_system_outbound(
            message, group_chat_id=group_chat_id,
            destination_chatroom_id=self.group_chat_destination(group_chat_id),
        )

    def run_blackjack_jobs(self, now: datetime, group_chat_id: UUID) -> None:
        with self.transaction(), self._session() as session:
            self._lock_gameplay_gate(session)
            game = self._blackjack_active(session, group_chat_id, lock=True)
            if game is not None and now >= game.deadline:
                self._blackjack_announce(group_chat_id, self._blackjack_expire(session, game, now))

    def blackjack_bill(self, platform_id: str, group_chat_id: UUID) -> str:
        with self._session() as session:
            row = session.execute(
                select(BlackjackGameRecord, BlackjackWagerRecord)
                .select_from(UserRecord)
                .join(BlackjackGameRecord, BlackjackGameRecord.group_chat_id == group_chat_id)
                .outerjoin(BlackjackWagerRecord,
                           (BlackjackWagerRecord.game_id == BlackjackGameRecord.id)
                           & (BlackjackWagerRecord.user_id == UserRecord.id))
                .where(
                    UserRecord.platform_id == platform_id,
                    (BlackjackGameRecord.dealer_user_id == UserRecord.id)
                    | BlackjackWagerRecord.user_id.is_not(None),
                )
                .order_by(BlackjackGameRecord.created_at.desc(), BlackjackGameRecord.id.desc())
                .limit(1)
            ).first()
            if row is None:
                return "你在本群还没有 21 点账单。"
            game, wager = row
            if wager is None:
                label, paid, returned = "庄家保证金", game.guarantee, game.dealer_payout
                result = "作废" if game.state == "cancelled" else "已结算"
            else:
                label = ("边注 " if wager.is_side else "底注 ") + _seat_name(wager.seat)
                paid, returned = wager.amount, wager.payout
                result = OUTCOME_LABEL.get(wager.outcome, "")
            currency = self.get_game_settings().currency_name
            heading = f"【21 点账单】{game.created_at:%m-%d %H:%M} · {label} {paid} {currency}"
            if returned is None:
                return f"{heading}\n待结算"
            return f"{heading}\n{result}，到账 {returned} {currency}，净额 {returned - paid:+} {currency}。"
