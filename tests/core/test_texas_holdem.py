from __future__ import annotations

from dataclasses import replace

import pytest

from dzmm_bot.core.texas_holdem import (
    BettingPlayer,
    BettingRound,
    Card,
    TexasHoldemRuleError,
    apply_betting_action,
    build_deck,
    build_side_pots,
    deal_layout,
    evaluate_best,
    evaluate_best_five,
    format_card,
    postflop_first_seat,
    preflop_first_seat,
)


# Repository behavior tests use persisted hands and real balance transactions.
from datetime import datetime, timedelta
from random import Random
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import (
    Base, BEIJING, PRIMARY_GROUP_CHAT_ID, BalanceTransactionRecord,
    TexasHoldemGameRecord, TexasHoldemPlayerRecord, TexasHoldemPotRecord,
    TexasHoldemActionRecord, TexasHoldemDailyStartRecord, ShopDailyBonusRecord,
)
from dzmm_bot.core.texas_holdem import brawl_ante, brawl_blinds
from dzmm_bot.runtime.contracts import InboundMessage


_SUITS = {"S": "spades", "H": "hearts", "C": "clubs", "D": "diamonds"}
_RANKS = {"A": 14, "K": 13, "Q": 12, "J": 11, "T": 10}


def _cards(text: str) -> tuple[Card, ...]:
    return tuple(
        Card(_SUITS[token[0]], _RANKS.get(token[1:], int(token[1:]) if token[1:].isdigit() else 0))
        for token in text.split()
    )


def _round(
    *,
    stacks: dict[int, int],
    bets: dict[int, int] | None = None,
    current_bet: int = 0,
    last_full_raise: int = 2,
    current_seat: int = 1,
) -> BettingRound:
    street_bets = bets or {seat: 0 for seat in stacks}
    return BettingRound(
        players=tuple(
            BettingPlayer(
                seat=seat,
                stack=stack,
                street_bet=street_bets.get(seat, 0),
            )
            for seat, stack in sorted(stacks.items())
        ),
        current_bet=current_bet,
        last_full_raise=last_full_raise,
        current_seat=current_seat,
        acted_seats=frozenset(),
        raise_open_seats=frozenset(stacks),
    )


def test_display_ace_as_one_but_rank_wheel_below_six_high() -> None:
    wheel = evaluate_best(_cards("SA H2 C3 D4 S5 H9 CK"))
    six_high = evaluate_best(_cards("S2 H3 C4 D5 S6 H9 CK"))

    assert format_card(Card("spades", 14)) == "♠️1"
    assert wheel.category_name == "顺子"
    assert six_high > wheel


@pytest.mark.parametrize(
    ("cards", "category"),
    [
        ("SA SK SQ SJ ST H2 C3", "同花顺"),
        ("SA HA CA DA S2 H3 C4", "四条"),
        ("SA HA CA SK HK H3 C4", "葫芦"),
        ("SA SJ S8 S4 S2 H3 C5", "同花"),
        ("SA H2 C3 D4 S5 H9 CK", "顺子"),
        ("SA HA CA SK H8 D3 C4", "三条"),
        ("SA HA CK DK S8 H3 C4", "两对"),
        ("SA HA CK DQ S8 H3 C4", "一对"),
        ("SA HK CQ D9 S8 H3 C4", "高牌"),
    ],
)
def test_standard_hand_categories(cards: str, category: str) -> None:
    assert evaluate_best(_cards(cards)).category_name == category


def test_deal_layout_burns_before_each_board_street() -> None:
    layout = deal_layout(tuple(build_deck()), player_count=2)

    assert len(layout.hole_cards) == 2
    assert len(layout.burn_cards) == 3
    assert len(layout.board) == 5
    assert len(set(layout.all_dealt_cards)) == 12
    assert layout.hole_cards[0] == (Card("clubs", 2), Card("clubs", 4))
    assert layout.burn_cards[0] == Card("clubs", 6)
    assert layout.board[:3] == (Card("clubs", 7), Card("clubs", 8), Card("clubs", 9))


def test_side_pots_exclude_folded_players_but_keep_their_money() -> None:
    pots = build_side_pots({1: 100, 2: 60, 3: 20}, folded_seats={2})

    assert [(pot.amount, pot.eligible_seats) for pot in pots] == [
        (60, (1, 3)),
        (80, (1,)),
        (40, (1,)),
    ]


def test_heads_up_preflop_and_postflop_order_helpers() -> None:
    assert preflop_first_seat((1, 2), button_seat=1) == 1
    assert postflop_first_seat((1, 2), button_seat=1) == 2
    assert preflop_first_seat((1, 2, 3, 4), button_seat=1) == 4
    assert postflop_first_seat((1, 2, 3, 4), button_seat=1) == 2


def test_short_all_in_raises_call_amount_without_reopening_raise_rights() -> None:
    state = _round(
        stacks={1: 80, 2: 5, 3: 80},
        bets={1: 0, 2: 20, 3: 20},
        current_bet=20,
        last_full_raise=20,
        current_seat=1,
    )
    state = apply_betting_action(state, 1, "call").state
    state = replace(state, current_seat=2)
    state = apply_betting_action(state, 2, "all_in").state

    assert state.current_bet == 25
    assert 1 not in state.raise_open_seats
    assert state.to_call(1) == 5

    state = replace(state, current_seat=1)
    with pytest.raises(TexasHoldemRuleError, match="raise_not_reopened"):
        apply_betting_action(state, 1, "all_in")


def test_best_five_cards_match_the_rank_used_for_showdown() -> None:
    rank, cards = evaluate_best_five(_cards("SA HA CA SK HK H3 C4"))

    assert rank.category_name == "葫芦"
    assert {card.rank for card in cards} == {14, 13}
    assert len(cards) == 5


def test_full_raise_reopens_action_and_moves_to_next_player() -> None:
    state = _round(stacks={1: 100, 2: 100, 3: 100}, current_seat=1)
    result = apply_betting_action(state, 1, "raise", 10)

    assert result.committed == 10
    assert result.state.current_bet == 10
    assert result.state.last_full_raise == 10
    assert result.state.current_seat == 2
    assert result.state.raise_open_seats == frozenset({2, 3})


def test_round_completes_only_after_every_actionable_player_matches() -> None:
    state = _round(stacks={1: 100, 2: 100}, current_seat=1)
    state = apply_betting_action(state, 1, "check").state
    result = apply_betting_action(state, 2, "check")

    assert result.round_complete
    assert result.state.current_seat is None


def test_illegal_check_fails_when_facing_a_bet() -> None:
    state = _round(
        stacks={1: 100, 2: 90}, bets={1: 0, 2: 10}, current_bet=10, current_seat=1
    )

    with pytest.raises(TexasHoldemRuleError) as exc_info:
        apply_betting_action(state, 1, "check")

    assert exc_info.value.code == "cannot_check"


@pytest.mark.parametrize("interval,hand,blinds,ante", [
    (2, 1, (5, 10), 0), (2, 2, (5, 10), 1), (2, 3, (7, 15), 2),
    (2, 4, (7, 15), 2), (2, 5, (10, 20), 3), (2, 6, (10, 20), 3),
    (2, 7, (15, 30), 5), (2, 101, (15, 30), 5),
    (1, 2, (5, 10), 1), (1, 3, (7, 15), 2), (1, 4, (10, 20), 3),
    (1, 5, (15, 30), 5),
    (5, 3, (5, 10), 1), (5, 6, (7, 15), 2), (5, 11, (10, 20), 3),
    (5, 16, (15, 30), 5), (5, 21, (15, 30), 5),
])
def test_brawl_blinds_and_ante_share_stages(interval, hand, blinds, ante):
    assert brawl_blinds(100, 5, 10, hand, interval) == blinds
    assert brawl_ante(100, hand, interval) == ante


@pytest.mark.parametrize("buy_in", [1, 2, 3, 50, 99, 100, 200])
def test_brawl_blind_caps_and_integer_rounding(buy_in):
    for percent in [(1, 2), (5, 10), (99, 100)]:
        for hand in [1, 6, 11, 16, 10001]:
            sb, bb = brawl_blinds(buy_in, *percent, hand, 5)
            assert 1 <= sb < bb
            if buy_in >= 2:
                assert bb <= buy_in and sb <= max(1, bb // 2)
    assert brawl_blinds(50, 5, 10, 6, 5) == (4, 8)


@pytest.mark.parametrize("buy_in,expected", [
    (1, (0, 1, 1, 1, 1, 1, 1, 1)),
    (50, (0, 1, 1, 1, 2, 2, 3, 3)),
    (75, (0, 1, 2, 2, 3, 3, 4, 4)),
    (100, (0, 1, 2, 2, 3, 3, 5, 5)),
    (101, (0, 2, 3, 3, 4, 4, 6, 6)),
    (200, (0, 2, 4, 4, 6, 6, 10, 10)),
])
def test_brawl_ante_ladder(buy_in, expected):
    hands = (1, 2, 3, 4, 5, 6, 7, 20)
    assert tuple(brawl_ante(buy_in, hand, 2) for hand in hands) == expected


@pytest.fixture
def brawl_table():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory, texas_holdem_random=Random(7))
    # These cases cover the earlier 200-coin tournament configuration.
    from dataclasses import asdict
    repo.set_texas_holdem_settings(**{**asdict(repo.get_texas_holdem_settings()), "brawl_maximum_buy_in": 200, "deathmatch_maximum_buy_in": 200})
    now = datetime(2026, 12, 2, 12, tzinfo=BEIJING)
    repo.bootstrap_primary_group("https://example.com/chat?c=brawl", now)
    for i in range(1, 7):
        repo.create_user(f"brawl-{i}", f"玩家{i}", now, 1000)
    repo.upsert_direct_chats([(f"brawl-{i}", f"direct-brawl-{i}") for i in range(1, 7)], now)
    yield SimpleNamespace(repo=repo, factory=factory, now=now)
    engine.dispose()


def _brawl_start(t, count=2, buy_in=100, deliver=True, mode="brawl"):
    result = t.repo.start_texas_holdem_signup("brawl-1", buy_in, t.now, mode=mode)
    assert result.status == "created"
    # Recreate an already-open V1 fixed-blind table for the legacy regressions.
    with t.factory.begin() as session:
        session.get(TexasHoldemGameRecord, result.game_id).brawl_rules_version = 1
    for i in range(2, count + 1):
        assert t.repo.join_texas_holdem(f"brawl-{i}", t.now).status == "joined"
    result = t.repo.start_texas_holdem_hand("brawl-1", t.now)
    assert result.status == "dealing"
    if deliver:
        _brawl_deliver(t)
    return result.game_id


def _brawl_deliver(t):
    with t.factory() as session:
        game = session.scalar(select(TexasHoldemGameRecord).where(TexasHoldemGameRecord.active_key.is_not(None)))
        rows = list(session.scalars(select(TexasHoldemPlayerRecord).where(
            TexasHoldemPlayerRecord.game_id == game.id,
            TexasHoldemPlayerRecord.state.in_(("active", "all_in")),
            TexasHoldemPlayerRecord.private_delivery_state != "sent")))
        ids = [(p.user_id, p.private_outbound_id) for p in rows]
    from dzmm_bot.core.schema import UserRecord
    for user_id, outbound_id in ids:
        with t.factory() as session:
            platform = session.get(UserRecord, user_id).platform_id
        claimed = t.repo.claim_outbound("brawl-worker", t.now, 30, required_delivery_key=f"direct-{platform}")
        assert claimed is not None and claimed.id == outbound_id
        assert t.repo.confirm_sent(claimed.id, "brawl-worker", claimed.lease_token, str(uuid4()), t.now)


def _brawl_current(t):
    summary = t.repo.texas_holdem_summary(t.now)
    return next(p for p in summary.players if p.seat_number == summary.current_seat)


def _brawl_act(t, action, amount=None):
    player = _brawl_current(t)
    inbound, _ = t.repo.accept_inbound(InboundMessage(str(uuid4()), player.platform_id, action, t.now))
    return t.repo.act_texas_holdem(player.platform_id, action, amount, inbound.id, t.now)


def _brawl_rows(t, game_id):
    with t.factory() as session:
        game = session.get(TexasHoldemGameRecord, game_id)
        rows = list(session.scalars(select(TexasHoldemPlayerRecord).where(
            TexasHoldemPlayerRecord.game_id == game_id).order_by(TexasHoldemPlayerRecord.seat_number)))
        return game, rows


@pytest.mark.parametrize("mode", ["brawl", "deathmatch"])
@pytest.mark.parametrize("buy_in,sb,bb", [(50, 5, 10), (100, 5, 10), (200, 5, 10)])
def test_percent_blinds_no_ante_across_hands_and_frozen_settings(brawl_table, mode, buy_in, sb, bb):
    t = brawl_table
    t.repo.set_texas_holdem_settings(**replace(t.repo.get_texas_holdem_settings(),
        small_blind_percent=20, big_blind_percent=40).__dict__)
    game_id = _brawl_start(t, mode=mode, buy_in=buy_in)
    first = t.repo.texas_holdem_summary(t.now)
    assert (first.small_blind, first.big_blind) == (sb, bb)
    game, _ = _brawl_rows(t, game_id)
    assert (game.brawl_small_blind_percent_snapshot, game.brawl_big_blind_percent_snapshot) == (5, 10)
    t.repo.set_texas_holdem_settings(**replace(t.repo.get_texas_holdem_settings(),
        brawl_small_blind_percent=7, brawl_big_blind_percent=14, brawl_blind_increase_hands=1).__dict__)
    for hand in range(1, 8):
        before = t.repo.texas_holdem_summary(t.now)
        result = _brawl_act(t, "fold")
        assert result.status == "dealing"
        game, rows = _brawl_rows(t, game_id)
        assert (game.hand_number, game.small_blind_amount, game.big_blind_amount) == (hand + 1, sb, bb)
        assert game.button_seat != before.button_seat
        assert sum(p.total_contribution for p in rows) == sb + bb
        assert "正在私聊发放第" in result.public_message
        _brawl_deliver(t)
    with t.factory() as session:
        assert not list(session.scalars(select(TexasHoldemActionRecord).where(TexasHoldemActionRecord.action == "ante")))
    assert "轮到行动：" in _brawl_act(t, "call").public_message


@pytest.mark.parametrize("mode", ["brawl", "deathmatch"])
@pytest.mark.parametrize("buy_in,sb_percent,bb_percent,expected", [
    (1, 5, 10, (5, 10)), (2, 5, 10, (5, 10)),
    (50, 99, 100, (5, 10)), (2, 99, 100, (5, 10)),
])
def test_brawl_percent_blinds_rounding_caps_and_signup_snapshot(
    brawl_table, mode, buy_in, sb_percent, bb_percent, expected
):
    t = brawl_table
    t.repo.set_texas_holdem_settings(**replace(t.repo.get_texas_holdem_settings(),
        brawl_minimum_buy_in=1, brawl_small_blind_percent=sb_percent,
        brawl_big_blind_percent=bb_percent).__dict__)
    created = t.repo.start_texas_holdem_signup("brawl-1", buy_in, t.now, mode=mode)
    assert created.status == "created"
    summary = t.repo.texas_holdem_summary(t.now)
    assert (summary.small_blind, summary.big_blind) == expected
    t.repo.set_texas_holdem_settings(**replace(t.repo.get_texas_holdem_settings(),
        brawl_small_blind_percent=6, brawl_big_blind_percent=12).__dict__)
    assert t.repo.join_texas_holdem("brawl-2", t.now).status == "joined"
    assert t.repo.start_texas_holdem_hand("brawl-1", t.now).status == "dealing"
    game, rows = _brawl_rows(t, created.game_id)
    assert (game.small_blind_amount, game.big_blind_amount) == expected
    assert sum(p.total_contribution for p in rows) == sum(min(blind, buy_in) for blind in expected)


@pytest.mark.parametrize("stage", ["dealing", "preflop", "flop", "turn", "river", "folded"])
@pytest.mark.parametrize("on_turn", [True, False])
def test_brawl_exit_keeps_investments_and_refunds_half_once(brawl_table, stage, on_turn):
    t = brawl_table
    game_id = _brawl_start(t, count=3, deliver=stage != "dealing")
    if stage not in {"dealing", "preflop", "folded"}:
        while t.repo.texas_holdem_summary(t.now).state != stage:
            _brawl_act(t, "call" if t.repo.texas_holdem_summary(t.now).to_call else "check")
    summary = t.repo.texas_holdem_summary(t.now)
    if stage == "folded":
        leaving = _brawl_current(t)
        _brawl_act(t, "fold")
    elif stage == "dealing":
        leaving = summary.players[0 if on_turn else 1]
    else:
        leaving = next(p for p in summary.players if (p.seat_number == summary.current_seat) == on_turn)
    inbound, _ = t.repo.accept_inbound(InboundMessage(str(uuid4()), leaving.platform_id, "/退出", t.now))
    old_balance = t.repo.find_user(leaving.platform_id).balance
    result = t.repo.leave_texas_holdem(leaving.platform_id, t.now, inbound_message_id=inbound.id)
    assert result.status in {"withdrawn", "dealing", "street_advanced"}
    game, rows = _brawl_rows(t, game_id)
    p = next(p for p in rows if p.seat_number == leaving.seat_number)
    assert p.state == "withdrawn" and p.left_at == t.now and p.finish_rank == 3
    assert p.exit_refund_amount == max(0, leaving.stack - 50)
    assert p.exit_penalty_amount == 50
    assert p.stack == 0 and p.eliminated_hand == 1
    assert p.total_contribution == leaving.total_contribution
    assert game.forfeit_pool == p.exit_penalty_amount
    assert t.repo.find_user(leaving.platform_id).balance == old_balance + p.exit_refund_amount
    assert t.repo.leave_texas_holdem(leaving.platform_id, t.now, inbound_message_id=inbound.id).status == "duplicate"
    assert t.repo.get_texas_holdem_private_cards(leaving.platform_id, t.now).status == "no_cards"
    assert f"direct-{leaving.platform_id}" not in t.repo.direct_inbound_chatroom_ids(t.now)
    assert t.repo.find_user(leaving.platform_id).balance == old_balance + p.exit_refund_amount
    if stage == "dealing":
        _brawl_deliver(t)
        assert t.repo.texas_holdem_summary(t.now).state == "preflop"
    assert t.repo.abort_texas_holdem(game_id, t.now)
    assert all(t.repo.find_user(f"brawl-{i}").balance == 1000 for i in range(1, 4))
    assert not t.repo.abort_texas_holdem(game_id, t.now)


@pytest.mark.parametrize("all_in", [False, True])
def test_brawl_champion_rakes_once_and_honors_match_actual_balances(brawl_table, all_in):
    t = brawl_table
    game_id = _brawl_start(t)
    leaving = _brawl_current(t)
    if all_in:
        _brawl_act(t, "all_in")
        leaving = next(p for p in t.repo.texas_holdem_summary(t.now).players if p.platform_id == leaving.platform_id)
    inbound, _ = t.repo.accept_inbound(InboundMessage(str(uuid4()), leaving.platform_id, "/退出", t.now))
    result = t.repo.leave_texas_holdem(leaving.platform_id, t.now, inbound_message_id=inbound.id)
    assert result.status == "settled" and "【摸鱼币流水｜淘汰/退赛顺序】" in result.public_message
    game, rows = _brawl_rows(t, game_id)
    champion = next(p for p in rows if p.state == "finished")
    withdrawn = next(p for p in rows if p.state == "withdrawn")
    assert game.settlement_complete and game.active_key is None and champion.finish_rank == 1
    assert withdrawn.stack == withdrawn.exit_refund_amount
    assert champion.stack + withdrawn.stack + game.rake_amount == 200 + withdrawn.exit_extra_charge_amount
    assert game.rake_amount == ((200 + withdrawn.exit_extra_charge_amount - withdrawn.stack - 100) * 13 // 100)
    from dzmm_bot.core.schema import UserRecord
    with t.factory() as session:
        for player in rows:
            user = session.get(UserRecord, player.user_id)
            assert player.stack - player.original_buy_in - player.exit_extra_charge_amount == user.balance - 1000
        _, scores, _ = t.repo._honor_metrics(session,
            {"group_ids": [str(PRIMARY_GROUP_CHAT_ID)], "activity_rules": []}, t.now.date() - timedelta(days=t.now.weekday()))
        for player in rows:
            net = player.stack - player.original_buy_in - player.exit_extra_charge_amount
            assert scores["poker_profit"][player.user_id] == max(0, net)
            assert scores["poker_loss"][player.user_id] == max(0, -net)
        payouts = list(session.scalars(select(BalanceTransactionRecord).where(
            BalanceTransactionRecord.source == "texas_holdem_settlement")))
        assert len(payouts) == 1 and payouts[0].amount == champion.stack
    assert t.repo.leave_texas_holdem(leaving.platform_id, t.now, inbound_message_id=inbound.id).status == "duplicate"
    assert not t.repo.abort_texas_holdem(game_id, t.now)


def test_brawl_cash_quotas_independent_bonus_and_abort_refunds_mode(brawl_table):
    t = brawl_table
    cash_id = _brawl_start(t, buy_in=20, mode="cash")
    _brawl_act(t, "fold")
    assert t.repo.start_texas_holdem_signup("brawl-1", 20, t.now).status == "daily_limit"
    brawl_id = _brawl_start(t)
    _brawl_act(t, "fold")  # automatic next hand does not consume another start
    with t.factory() as session:
        assert {r.mode: r.count for r in session.scalars(select(TexasHoldemDailyStartRecord))} == {"cash": 1, "brawl": 1}
    assert t.repo.abort_texas_holdem(brawl_id, t.now)
    with t.factory() as session:
        assert {r.mode: r.count for r in session.scalars(select(TexasHoldemDailyStartRecord))} == {"cash": 1, "brawl": 0}
    user = t.repo.find_user("brawl-1")
    with t.factory.begin() as session:
        session.add(ShopDailyBonusRecord(user_id=user.id, usage_date=t.now.date(), multiplayer_total=1, multiplayer_used=0))
    cash_id = _brawl_start(t, buy_in=20, mode="cash")
    game, _ = _brawl_rows(t, cash_id)
    assert game.start_quota_source == "bonus"
    assert t.repo.abort_texas_holdem(cash_id, t.now)
    with t.factory() as session:
        assert session.scalar(select(ShopDailyBonusRecord.multiplayer_used)) == 0
    brawl_id = _brawl_start(t)
    _brawl_act(t, "fold")
    assert t.repo.abort_texas_holdem(brawl_id, t.now)


def test_brawl_restart_preserves_next_hand_and_expired_actions(brawl_table):
    t = brawl_table
    game_id = _brawl_start(t)
    _brawl_act(t, "fold")
    game, rows = _brawl_rows(t, game_id)
    expected = (game.deck, game.button_seat, game.hand_seats, [p.hole_cards for p in rows])
    t.repo = CoreRepository(t.factory, texas_holdem_random=Random(999))
    assert t.repo.run_texas_holdem_jobs(t.now) == []
    game, rows = _brawl_rows(t, game_id)
    assert (game.deck, game.button_seat, game.hand_seats, [p.hole_cards for p in rows]) == expected
    _brawl_deliver(t)
    deadline = t.repo.texas_holdem_summary(t.now).action_deadline
    t.repo = CoreRepository(t.factory)
    messages = t.repo.run_texas_holdem_jobs(deadline + timedelta(seconds=1))
    assert len(messages) == 1 and "超时，已自动弃牌" in messages[0]
    assert t.repo.texas_holdem_summary(t.now).hand_number == 3
    assert t.repo.run_texas_holdem_jobs(deadline + timedelta(seconds=1)) == []


def _brawl_rig_deck(t, game_id, hands):
    """Deterministic complete deck, preserving real deal_layout indices."""
    with t.factory.begin() as session:
        game = session.get(TexasHoldemGameRecord, game_id)
        prefix = [hands[seat][i] for i in (0, 1) for seat in sorted(hands)]
        prefix += list(_cards("C2 D3 H7 S9 C4 D5 HJ C6"))
        assert len(set(prefix)) == len(prefix)
        deck = prefix + [card for card in build_deck() if card not in prefix]
        game.deck = [t.repo._texas_card_payload(card) for card in deck]
        layout = deal_layout(deck, len(hands))
        for player, hole in zip(session.scalars(select(TexasHoldemPlayerRecord).where(
                TexasHoldemPlayerRecord.game_id == game_id,
                TexasHoldemPlayerRecord.seat_number.in_(hands)).order_by(TexasHoldemPlayerRecord.seat_number)), layout.hole_cards):
            player.hole_cards = [t.repo._texas_card_payload(card) for card in hole]


def test_brawl_button_eliminated_three_to_heads_up_deal_and_action_order(brawl_table):
    t = brawl_table
    game_id = _brawl_start(t, count=3, deliver=False)
    game, rows = _brawl_rows(t, game_id)
    loser = game.button_seat
    winner = next((p.seat_number for p in rows if p.seat_number > loser), rows[0].seat_number)
    third = next(p.seat_number for p in rows if p.seat_number not in {loser, winner})
    hands = {loser: _cards("H2 D2"), winner: _cards("SA HA"), third: _cards("SK HK")}
    _brawl_rig_deck(t, game_id, hands)
    with t.factory.begin() as session:
        for player in session.scalars(select(TexasHoldemPlayerRecord).where(TexasHoldemPlayerRecord.game_id == game_id)):
            invested = 100 if player.seat_number != third else 0
            player.stack = 100 - invested
            player.street_contribution = player.total_contribution = invested
            player.state = "all_in" if invested else "folded"
    _brawl_deliver(t)  # Last card callback runs out the board and starts hand 2.
    game, rows = _brawl_rows(t, game_id)
    assert game.hand_number == 2 and game.button_seat == winner
    assert game.hand_seats == sorted([winner, third])
    assert game.small_blind_seat == winner and game.big_blind_seat == third
    eliminated = next(p for p in rows if p.seat_number == loser)
    assert eliminated.state == "eliminated" and eliminated.eliminated_hand == 1 and eliminated.finish_rank == 3
    assert eliminated.hole_cards is None
    from dzmm_bot.core.schema import UserRecord, OutboundRecord
    with t.factory() as session:
        platform = session.get(UserRecord, eliminated.user_id).platform_id
        assert len(list(session.scalars(select(OutboundRecord).where(OutboundRecord.delivery_kind == "texas_holdem_card")))) == 5
    assert t.repo.get_texas_holdem_private_cards(platform, t.now).status == "no_cards"
    assert f"direct-{platform}" not in t.repo.direct_inbound_chatroom_ids(t.now)
    _brawl_deliver(t)
    assert t.repo.texas_holdem_summary(t.now).current_seat == winner
    _brawl_act(t, "call")
    _brawl_act(t, "check")
    assert t.repo.texas_holdem_summary(t.now).current_seat == third
    assert t.repo.abort_texas_holdem(game_id, t.now)
    assert all(t.repo.find_user(f"brawl-{i}").balance == 1000 for i in range(1, 4))


def test_brawl_short_blind_all_in_callback_and_final_showdown(brawl_table):
    t = brawl_table
    game_id = _brawl_start(t, deliver=False)
    game, rows = _brawl_rows(t, game_id)
    sb, bb = game.small_blind_seat, game.big_blind_seat
    _brawl_rig_deck(t, game_id, {sb: _cards("H2 D2"), bb: _cards("SA HA")})
    with t.factory.begin() as session:
        for player in session.scalars(select(TexasHoldemPlayerRecord).where(TexasHoldemPlayerRecord.game_id == game_id)):
            # Force a valid short-blind hand without changing the escrow total.
            player.stack = 0 if player.seat_number == sb else 185
            player.street_contribution = player.total_contribution = 5 if player.seat_number == sb else 10
            player.state = "all_in" if player.seat_number == sb else "active"
    _brawl_deliver(t)
    game, rows = _brawl_rows(t, game_id)
    assert game.state == "settled" and game.hand_number == 1
    assert next(p for p in rows if p.seat_number == bb).stack == 187
    assert game.rake_amount == 13
    assert next(p for p in rows if p.seat_number == sb).state == "eliminated"


def test_brawl_withdrawal_does_not_shift_current_board_or_revive_player(brawl_table):
    t = brawl_table
    game_id = _brawl_start(t, count=4)
    before_game, _ = _brawl_rows(t, game_id)
    expected = t.repo._texas_layout_for_game(before_game, 4).board
    leaving = next(p for p in t.repo.texas_holdem_summary(t.now).players if p.seat_number != before_game.current_seat)
    t.repo.leave_texas_holdem(leaving.platform_id, t.now)
    while t.repo.texas_holdem_summary(t.now).hand_number == 1:
        summary = t.repo.texas_holdem_summary(t.now)
        if summary.board:
            assert summary.board == tuple(format_card(card) for card in expected[:len(summary.board)])
        _brawl_act(t, "call" if summary.to_call else "check")
    game, rows = _brawl_rows(t, game_id)
    assert leaving.seat_number not in game.hand_seats
    assert next(p for p in rows if p.seat_number == leaving.seat_number).state == "withdrawn"
    assert len(game.hand_seats) == 3


def test_brawl_failed_delivery_retries_only_current_live_players(brawl_table):
    t = brawl_table
    game_id = _brawl_start(t, count=3, deliver=False)
    summary = t.repo.texas_holdem_summary(t.now)
    leaving = summary.players[0]
    from dzmm_bot.core.schema import OutboundRecord
    with t.factory.begin() as session:
        for player in session.scalars(select(TexasHoldemPlayerRecord).where(TexasHoldemPlayerRecord.game_id == game_id)):
            player.private_delivery_state = "failed"
            session.get(OutboundRecord, player.private_outbound_id).status = "failed"
    t.repo.leave_texas_holdem(leaving.platform_id, t.now)
    messages = t.repo.run_texas_holdem_jobs(t.now)
    assert len(messages) == 2
    assert all(leaving.display_name not in message for message in messages)
    _brawl_deliver(t)
    assert t.repo.texas_holdem_summary(t.now).state == "preflop"


@pytest.mark.parametrize("command,amount,accepted", [
    ("/德州扑克 乱斗", 100, True), ("/德州扑克 乱斗 50", 50, True),
    ("/德州扑克 乱斗 200", 200, True), ("/德州扑克 乱斗 49", 49, True),
    ("/德州扑克 乱斗 201", 201, False), ("/德州扑克 乱斗 1.5", 0, False),
    ("/德州扑克 乱斗 50 多余", 0, False)])
def test_brawl_command_creation_defaults_and_ranges(brawl_table, command, amount, accepted):
    from dzmm_bot.core.commands import GroupCommandHandler
    t = brawl_table
    reply = GroupCommandHandler(t.repo).handle(InboundMessage(str(uuid4()), "brawl-1", command, t.now))
    summary = t.repo.texas_holdem_summary(t.now)
    assert (summary.state == "signup") == accepted
    assert t.repo.find_user("brawl-1").balance == 1000 - (amount if accepted else 0)
    if accepted:
        assert summary.mode == "brawl" and summary.buy_in == amount
        expected = (5, 10)
        assert (summary.small_blind, summary.big_blind) == expected
        player_name = t.repo.find_user("brawl-1").display_name
        assert f"【德州扑克｜乱斗｜报名】\n发起人：{player_name}\n带入：{amount}摸鱼币" in reply
        assert "当前人数：1人" in reply and "手数：20手" in reply
        assert "扣原始带入的50%" in reply


@pytest.mark.parametrize("hand_limit", [1, 10, 100])
def test_brawl_command_sets_this_table_hand_limit(brawl_table, hand_limit):
    t = brawl_table
    reply = _texas_command_service(t)("brawl-1", f"/德州扑克 乱斗 200 {hand_limit}")
    assert f"手数：{hand_limit}手" in reply
    assert t.repo.texas_holdem_summary(t.now).brawl_max_hands == hand_limit
    assert t.repo.get_texas_holdem_settings().brawl_max_hands == 20


@pytest.mark.parametrize("suffix", ["乱斗 200 0", "乱斗 200 101", "乱斗 200 1.5", "赌命 200 10", "200 10"])
def test_invalid_hand_limit_leaves_balance_and_signup_unchanged(brawl_table, suffix):
    t = brawl_table
    reply = _texas_command_service(t)("brawl-1", f"/德州扑克 {suffix}")
    assert "/德州扑克 乱斗 100 10" in reply
    assert t.repo.texas_holdem_summary(t.now).state is None
    assert t.repo.find_user("brawl-1").balance == 1000


def test_brawl_settles_at_custom_hand_limit_even_if_default_changes(brawl_table):
    t = brawl_table
    _texas_command_service(t)("brawl-1", "/德州扑克 乱斗 200 10")
    assert t.repo.join_texas_holdem("brawl-2", t.now).status == "joined"
    t.repo.set_texas_holdem_settings(**replace(t.repo.get_texas_holdem_settings(), brawl_max_hands=1).__dict__)
    assert t.repo.start_texas_holdem_hand("brawl-1", t.now).status == "dealing"
    _brawl_deliver(t)
    for _ in range(9):
        assert _brawl_act(t, "fold").status == "dealing"
        _brawl_deliver(t)
    assert _brawl_act(t, "fold").status == "settled"


@pytest.mark.parametrize("command", ["/帮助 德州扑克", "/规则 德州扑克", "/德州扑克"])
def test_brawl_help_explains_percent_blinds(brawl_table, command):
    from dzmm_bot.core.commands import GroupCommandHandler
    t = brawl_table
    reply = GroupCommandHandler(t.repo).handle(InboundMessage(str(uuid4()), "brawl-1", command, t.now))
    if command == "/德州扑克":
        assert "小盲5、大盲10" in reply
        assert "每次加注增量至少10" in reply
    else:
        assert "/德州扑克 带入金额：创建 2 至 9 人标准模式" in reply
    assert "/德州扑克 乱斗 [金额]" in reply
    assert "/德州扑克 赌命 [金额]" in reply and "/ 德州扑克" not in reply


@pytest.mark.parametrize("question", ["乱斗怎么下盲注", "有前注吗", "会涨盲吗"])
def test_brawl_ai_rules_use_current_percentages(brawl_table, question):
    t = brawl_table
    t.repo.set_texas_holdem_settings(**replace(t.repo.get_texas_holdem_settings(),
        brawl_small_blind_percent=6, brawl_big_blind_percent=12).__dict__)
    context = t.repo.build_ai_authoritative_context("brawl-1", question, t.now)
    assert "texas_holdem" in context.topics
    assert "乱斗每3手、赌命每3手盲注翻倍" in context.live_facts_text
    assert "旧局沿用开局快照" in context.live_facts_text
    assert "/德州扑克 赌命 [金额]" in context.commands_text
    assert "创建德州扑克标准模式、乱斗或赌命报名" in context.commands_text


@pytest.mark.parametrize("field,value", [
    ("brawl_small_blind_percent", 0), ("brawl_small_blind_percent", 100),
    ("brawl_small_blind_percent", 10), ("brawl_small_blind_percent", 11),
    ("brawl_big_blind_percent", 5), ("brawl_big_blind_percent", 101),
    ("brawl_small_blind_percent", True), ("brawl_big_blind_percent", False),
])
def test_brawl_repository_rejects_invalid_percentages(brawl_table, field, value):
    t = brawl_table
    before = t.repo.get_texas_holdem_settings()
    with pytest.raises(ValueError):
        t.repo.set_texas_holdem_settings(**{**before.__dict__, field: value})
    assert t.repo.get_texas_holdem_settings() == before


def test_brawl_default_100_obeys_custom_range_and_signup_timeout_refunds(brawl_table):
    from dzmm_bot.core.commands import GroupCommandHandler
    t = brawl_table
    settings = t.repo.get_texas_holdem_settings().__dict__
    t.repo.set_texas_holdem_settings(**{**settings, "brawl_maximum_buy_in": 90})
    reply = GroupCommandHandler(t.repo).handle(InboundMessage(str(uuid4()), "brawl-1", "/德州扑克 乱斗", t.now))
    assert "90" in reply and t.repo.texas_holdem_summary(t.now).state is None
    assert t.repo.start_texas_holdem_signup("brawl-1", 50, t.now, mode="brawl").status == "created"
    assert t.repo.leave_texas_holdem("brawl-1", t.now).status == "signup_left"
    assert t.repo.find_user("brawl-1").balance == 1000
    assert t.repo.start_texas_holdem_signup("brawl-1", 50, t.now, mode="brawl").status == "created"
    t.repo.run_texas_holdem_jobs(t.now + timedelta(seconds=121))
    assert t.repo.find_user("brawl-1").balance == 1000
    with t.factory() as session:
        assert session.scalar(select(func.count()).select_from(TexasHoldemDailyStartRecord)) == 0


def test_brawl_entire_tournament_eliminates_to_one_and_preserves_escrow(brawl_table):
    t = brawl_table
    game_id = _brawl_start(t, count=3)
    for _ in range(60):
        summary = t.repo.texas_holdem_summary(t.now)
        if summary.state is None:
            break
        assert all(t.repo.find_user(f"brawl-{i}").balance == 900 for i in (1, 2, 3))
        if summary.state == "dealing":
            _brawl_deliver(t)
        else:
            current = _brawl_current(t)
            _brawl_act(t, "all_in" if current.stack + current.street_contribution > summary.to_call else "call")
    else:
        pytest.fail("Tournament did not finish")
    game, rows = _brawl_rows(t, game_id)
    assert game.state == "settled" and game.settlement_complete
    assert len([p for p in rows if p.state == "eliminated"]) == 2
    assert sorted(p.finish_rank for p in rows) == [1, 2, 3]
    assert sum(p.stack for p in rows) + game.rake_amount == 300
    assert sum(t.repo.find_user(f"brawl-{i}").balance for i in (1, 2, 3)) + game.rake_amount == 3000


def test_brawl_exit_and_champion_payment_roll_back_together_on_failure(brawl_table, monkeypatch):
    t = brawl_table
    game_id = _brawl_start(t)
    leaving = _brawl_current(t)
    apply = t.repo._apply_balance_change
    def fail_champion(user, amount, source, now):
        if source == "texas_holdem_settlement":
            raise RuntimeError("injected payout failure")
        return apply(user, amount, source, now)
    monkeypatch.setattr(t.repo, "_apply_balance_change", fail_champion)
    with pytest.raises(RuntimeError, match="injected payout failure"):
        t.repo.leave_texas_holdem(leaving.platform_id, t.now)
    game, rows = _brawl_rows(t, game_id)
    assert game.state == "preflop" and game.forfeit_pool == 0
    assert all(p.state == "active" and p.exit_refund_amount == 0 for p in rows)
    assert all(t.repo.find_user(f"brawl-{i}").balance == 900 for i in (1, 2))
    with t.factory() as session:
        assert not list(session.scalars(select(TexasHoldemActionRecord).where(TexasHoldemActionRecord.action == "withdraw")))


def test_brawl_bonus_start_and_abort_only_return_bonus(brawl_table):
    t = brawl_table
    _brawl_start(t)
    leaving = _brawl_current(t)
    t.repo.leave_texas_holdem(leaving.platform_id, t.now)
    assert t.repo.start_texas_holdem_signup("brawl-1", 100, t.now, mode="brawl").status == "daily_limit"
    with t.factory.begin() as session:
        session.add(ShopDailyBonusRecord(user_id=t.repo.find_user("brawl-1").id,
            usage_date=t.now.date(), multiplayer_total=1, multiplayer_used=0))
    game_id = _brawl_start(t)
    game, _ = _brawl_rows(t, game_id)
    assert game.start_quota_source == "bonus"
    with t.factory() as session:
        assert session.scalar(select(ShopDailyBonusRecord.multiplayer_used)) == 1
    assert t.repo.abort_texas_holdem(game_id, t.now)
    assert not t.repo.abort_texas_holdem(game_id, t.now)
    with t.factory() as session:
        assert session.scalar(select(ShopDailyBonusRecord.multiplayer_used)) == 0
        assert session.scalar(select(TexasHoldemDailyStartRecord.count).where(TexasHoldemDailyStartRecord.mode == "brawl")) == 1


def test_brawl_non_blind_posts_no_ante(brawl_table):
    t = brawl_table
    game_id = _brawl_start(t, count=3)
    for _ in range(2):
        _brawl_act(t, "fold")
    game, players = _brawl_rows(t, game_id)
    assert game.hand_number == 2
    assert sum(p.total_contribution for p in players) == game.small_blind_amount + game.big_blind_amount
    _brawl_deliver(t)
    current = _brawl_current(t)
    assert current.seat_number == game.button_seat
    non_blind = next(p for p in players if p.seat_number == current.seat_number)
    assert non_blind.total_contribution == 0 and non_blind.street_contribution == 0
    _brawl_act(t, "call")
    _, players = _brawl_rows(t, game_id)
    non_blind = next(p for p in players if p.seat_number == current.seat_number)
    assert non_blind.street_contribution == game.big_blind_amount
    assert non_blind.total_contribution == game.big_blind_amount
    _brawl_act(t, "fold")
    assert _brawl_act(t, "fold").status == "dealing"
    with t.factory() as session:
        pots = list(session.scalars(select(TexasHoldemPotRecord).where(
            TexasHoldemPotRecord.game_id == game_id, TexasHoldemPotRecord.hand_number == 2,
        )))
        assert sum(pot.amount for pot in pots) == game.small_blind_amount + 2 * game.big_blind_amount
        assert all(pot.winner_seats == [current.seat_number] for pot in pots)


@pytest.mark.parametrize("short_on_button", [True, False])
def test_brawl_short_blind_runs_out_without_calling_a_nominal_blind(brawl_table, short_on_button):
    t = brawl_table
    game_id = _brawl_start(t)
    with t.repo.transaction(), t.repo._session() as session:
        game = session.get(TexasHoldemGameRecord, game_id)
        rows = t.repo._texas_players(session, game_id, lock=True)
        game.hand_number = 3
        for player, _ in rows:
            on_button = player.seat_number == game.button_seat
            player.stack = 1 if on_button == short_on_button else 199
        t.repo._deal_texas_hand(session, game, rows, t.now)
        short = next(p for p, _ in rows if p.state == "all_in")
        assert short.stack == 0 and short.total_contribution == 1 and short.street_contribution == 1
        assert sum(p.stack + p.total_contribution for p, _ in rows) == 200
    _brawl_deliver(t)
    game, _ = _brawl_rows(t, game_id)
    assert game.hand_number == 4 or game.state == "settled"
    with t.factory() as session:
        main_pot = session.scalar(select(TexasHoldemPotRecord).where(
            TexasHoldemPotRecord.game_id == game_id, TexasHoldemPotRecord.hand_number == 3,
            TexasHoldemPotRecord.pot_number == 1,
        ))
        assert main_pot.amount == 2 and len(main_pot.eligible_seats) == 2


def test_brawl_group_exit_records_inbound_id_and_replay_cannot_refund_twice(brawl_table):
    from dzmm_bot.core.commands import GroupCommandHandler
    t = brawl_table
    _brawl_start(t, count=3)
    leaving = _brawl_current(t)
    message = InboundMessage(str(uuid4()), leaving.platform_id, "/退出", t.now)
    inbound, _ = t.repo.accept_inbound(message)
    handler = GroupCommandHandler(t.repo)
    assert "已退赛" in handler.handle(message)
    balance = t.repo.find_user(leaving.platform_id).balance
    handler.handle(message)
    assert t.repo.find_user(leaving.platform_id).balance == balance
    with t.factory() as session:
        assert session.scalar(select(func.count()).select_from(TexasHoldemActionRecord).where(
            TexasHoldemActionRecord.inbound_message_id == inbound.id)) == 1


@pytest.mark.parametrize("stack", [0, 1])
def test_brawl_exit_caps_forfeit_at_remaining_chips(brawl_table, stack):
    t = brawl_table
    game_id = _brawl_start(t)
    leaving = _brawl_current(t)
    with t.factory.begin() as session:
        rows = list(session.scalars(select(TexasHoldemPlayerRecord).where(TexasHoldemPlayerRecord.game_id == game_id)))
        other = next(p for p in rows if p.seat_number != leaving.seat_number)
        player = next(p for p in rows if p.seat_number == leaving.seat_number)
        other.stack += player.stack - stack
        player.stack = stack
    balance_before = t.repo.find_user(leaving.platform_id).balance
    assert t.repo.leave_texas_holdem(leaving.platform_id, t.now).status == "settled"
    game, rows = _brawl_rows(t, game_id)
    player = next(p for p in rows if p.seat_number == leaving.seat_number)
    assert player.exit_penalty_amount == stack and player.exit_extra_charge_amount == 0 and player.exit_refund_amount == 0
    assert game.forfeit_pool == stack and player.stack == 0
    assert t.repo.find_user(leaving.platform_id).balance == balance_before
    assert sum(p.stack for p in rows) + game.rake_amount == 200
    with t.factory() as session:
        assert not list(session.scalars(select(BalanceTransactionRecord).where(
            BalanceTransactionRecord.source.in_(("texas_holdem_brawl_exit_refund", "texas_holdem_brawl_exit_penalty")))))


@pytest.mark.parametrize("spend_balance", [False, True])
def test_brawl_abort_recovers_excess_after_profitable_withdrawal(brawl_table, spend_balance):
    t = brawl_table
    initial_balances = {f"brawl-{i}": t.repo.find_user(f"brawl-{i}").balance for i in range(1, 6)}
    game_id = _brawl_start(t, count=5, deliver=False)
    _brawl_rig_deck(t, game_id, {1: _cards("SA HA"), 2: _cards("H2 D2"),
        3: _cards("HQ DQ"), 4: _cards("SK HK"), 5: _cards("C8 D8")})
    _brawl_deliver(t)
    for action in ("fold", "fold", "all_in", "call", "call"):
        _brawl_act(t, action)
    game, rows = _brawl_rows(t, game_id)
    assert game.hand_number == 2 and game.hand_seats == [1, 4, 5]
    winner = next(p for p in t.repo.texas_holdem_summary(t.now).players if p.seat_number == 1)
    assert t.repo.leave_texas_holdem(winner.platform_id, t.now).status == "withdrawn"
    game, rows = _brawl_rows(t, game_id)
    withdrawn = next(p for p in rows if p.state == "withdrawn")
    assert withdrawn.original_buy_in == 100 and withdrawn.exit_refund_amount > 100
    before_abort = t.repo.find_user(winner.platform_id).balance
    assert before_abort == initial_balances[winner.platform_id] - 100 + withdrawn.exit_refund_amount
    expected_balances = initial_balances.copy()
    if spend_balance:
        # Spending outside the table must not prevent recovery into a negative balance.
        t.repo.record_balance_change(withdrawn.user_id, -before_abort, "test_spending", t.now)
        expected_balances[winner.platform_id] -= before_abort
        before_abort = 0
    with t.factory() as session:
        assert session.scalar(select(TexasHoldemDailyStartRecord.count).where(
            TexasHoldemDailyStartRecord.mode == "brawl")) == 1
    assert t.repo.abort_texas_holdem(game_id, t.now)
    assert t.repo.find_user(winner.platform_id).balance == before_abort + 100 - withdrawn.exit_refund_amount
    assert {platform: t.repo.find_user(platform).balance for platform in initial_balances} == expected_balances
    if spend_balance:
        assert t.repo.find_user(winner.platform_id).balance < 0
    game, cancelled = _brawl_rows(t, game_id)
    assert game.state == "aborted" and game.active_key is None
    assert all(p.state == "cancelled" for p in cancelled)
    assert not t.repo.abort_texas_holdem(game_id, t.now)
    with t.factory() as session:
        refunds = list(session.scalars(select(BalanceTransactionRecord).where(
            BalanceTransactionRecord.source == "texas_holdem_abort_refund")))
        assert len(refunds) == 5
        assert {r.user_id: r.amount for r in refunds} == {
            p.user_id: p.original_buy_in - p.exit_refund_amount for p in rows}
        assert sum(r.amount for r in refunds) + withdrawn.exit_refund_amount == 500
        assert session.scalar(select(TexasHoldemDailyStartRecord.count).where(
            TexasHoldemDailyStartRecord.mode == "brawl")) == 0


@pytest.mark.parametrize("operation", ["withdraw", "abort"])
@pytest.mark.parametrize("status", ["pending", "leased"])
@pytest.mark.parametrize("callback", ["confirm_sent", "mark_outbound_failed"])
def test_brawl_cancel_detaches_delivery_without_modifying_leases(brawl_table, operation, status, callback):
    from dzmm_bot.core.schema import OutboundRecord, UserRecord
    t = brawl_table
    game_id = _brawl_start(t, count=3, deliver=False)
    _, rows = _brawl_rows(t, game_id)
    player = rows[0]
    with t.factory() as session:
        platform = session.get(UserRecord, player.user_id).platform_id
    outbound_id = player.private_outbound_id
    lease = None
    if status == "leased":
        lease = t.repo.claim_outbound("race-worker", t.now, 30, required_delivery_key=f"direct-{platform}")
        assert lease.id == outbound_id
    with t.factory() as session:
        outbound = session.get(OutboundRecord, outbound_id)
        before = (outbound.status, outbound.lease_worker_id, outbound.lease_token, outbound.lease_expires_at)
    if operation == "withdraw":
        assert t.repo.leave_texas_holdem(platform, t.now).status == "withdrawn"
    else:
        assert t.repo.abort_texas_holdem(game_id, t.now)
    with t.factory() as session:
        detached = session.get(TexasHoldemPlayerRecord, player.id)
        assert detached.private_outbound_id is None and detached.private_delivery_state is None
        outbound = session.get(OutboundRecord, outbound_id)
        after = (outbound.status, outbound.lease_worker_id, outbound.lease_token, outbound.lease_expires_at)
        assert after == (before if lease else ("cancelled", None, None, None))
    def snapshot():
        game, players = _brawl_rows(t, game_id)
        return (game.state, game.hand_number, game.current_seat, game.forfeit_pool,
                [(p.state, p.stack, p.private_outbound_id, p.private_delivery_state) for p in players],
                [t.repo.find_user(f"brawl-{i}").balance for i in range(1, 4)])
    before_callback = snapshot()
    if lease:
        args = (outbound_id, "race-worker", lease.lease_token)
        if callback == "confirm_sent":
            assert t.repo.confirm_sent(*args, "late-platform-id", t.now)
            assert not t.repo.confirm_sent(*args, "late-platform-id", t.now)
        else:
            assert t.repo.mark_outbound_failed(*args, t.now)
            assert not t.repo.mark_outbound_failed(*args, t.now)
        assert snapshot() == before_callback


def _texas_command_service(t):
    from dzmm_bot.core.commands import GroupCommandHandler
    from dzmm_bot.core.service import CoreService
    from dzmm_bot.core.schema import OutboundRecord
    service = CoreService(t.repo, GroupCommandHandler(t.repo))
    def command(platform, content, direct=False):
        result = service.receive_inbound(InboundMessage(
            str(uuid4()), platform, content, t.now,
            source_type="direct" if direct else "group",
            chatroom_id=f"direct-{platform}" if direct else "brawl"))
        with t.factory() as session:
            return "\n".join(session.scalars(select(OutboundRecord.text).where(
                OutboundRecord.inbound_message_id == result.message_id).order_by(OutboundRecord.reply_index)))
    return command


@pytest.mark.parametrize("ending", ["settled", "street_advanced"])
def test_cash_leave_command_keeps_fold_acknowledgement(brawl_table, ending):
    t = brawl_table
    _brawl_start(t, count=2 if ending == "settled" else 3, mode="cash")
    if ending == "street_advanced":
        _brawl_act(t, "call")
        _brawl_act(t, "call")
    command = _texas_command_service(t)
    text = command(_brawl_current(t).platform_id, "/退出")
    assert text.startswith("你已退出本手德州扑克，按弃牌处理。\n\n")
    if ending == "settled":
        assert "结算" in text and t.repo.texas_holdem_summary(t.now).state is None
    else:
        assert t.repo.texas_holdem_summary(t.now).state == "flop"
        assert "【德州扑克｜标准｜翻牌】" in text


def test_brawl_commands_create_fold_next_hand_and_withdraw(brawl_table):
    t = brawl_table
    command = _texas_command_service(t)
    assert "乱斗" in command("brawl-1", "/德州扑克 乱斗")
    assert "已加入" in command("brawl-2", "/加入")
    assert "正在私聊发牌" in command("brawl-1", "/开始")
    _brawl_deliver(t)
    assert "私聊" in command("brawl-1", "/看牌")
    assert any(suit in command("brawl-1", "/看牌", direct=True) for suit in "♠♥♣♦")
    assert "【德州扑克｜乱斗" in command("brawl-1", "/当前游戏")
    folded = command(_brawl_current(t).platform_id, "/弃牌")
    assert "【德州扑克｜乱斗 第1/20手｜本手结束】" in folded and "第2手底牌" in folded
    summary = t.repo.texas_holdem_summary(t.now)
    assert summary.hand_number == 2 and summary.state == "dealing"
    leaving = summary.players[0]
    old_balance = t.repo.find_user(leaving.platform_id).balance
    text = command(leaving.platform_id, "/退出")
    assert "已退赛" in text and "按弃牌处理" not in text
    assert f"退回余额：{max(0,leaving.stack - 50)}摸鱼币" in text
    assert "退赛扣除：50" in text
    assert t.repo.find_user(leaving.platform_id).balance == old_balance + max(0,leaving.stack - 50)


def _brawl_uneven_second_hand(t):
    game_id = _brawl_start(t, count=5, deliver=False)
    _brawl_rig_deck(t, game_id, {1: _cards("SA HA"), 2: _cards("H2 D2"),
        3: _cards("HQ DQ"), 4: _cards("SK HK"), 5: _cards("C8 D8")})
    _brawl_deliver(t)
    result = None
    for action in ("fold", "fold", "all_in", "call", "call"):
        result = _brawl_act(t, action)
    assert result.status == "dealing"
    assert "：" in result.public_message and "）" in result.public_message and "?" not in result.public_message
    assert "最佳五张：" in result.public_message
    roster = result.public_message.split("当前筹码：", 1)[1].split("正在私聊发放", 1)[0]
    assert all(f"{seat}号 " in roster for seat in (1, 4, 5))
    assert "?" not in roster
    game, rows = _brawl_rows(t, game_id)
    assert game.hand_seats == [1, 4, 5]
    assert {p.seat_number for p in rows if p.state == "eliminated"} == {2, 3}
    return game_id


def test_brawl_unequal_all_ins_create_main_and_side_pot_and_eliminate_short_stack(brawl_table):
    t = brawl_table
    game_id = _brawl_uneven_second_hand(t)
    _brawl_rig_deck(t, game_id, {1: _cards("SK HK"), 4: _cards("SA HA"), 5: _cards("HQ DQ")})
    _brawl_deliver(t)
    for _ in range(3):
        result = _brawl_act(t, "all_in")
    assert result.status == "dealing"
    with t.factory() as session:
        pots = list(session.scalars(select(TexasHoldemPotRecord).where(
            TexasHoldemPotRecord.game_id == game_id, TexasHoldemPotRecord.hand_number == 2
        ).order_by(TexasHoldemPotRecord.pot_number)))
    assert [(p.amount, p.winner_seats) for p in pots] == [(300, [4]), (200, [1])]
    assert set(pots[0].eligible_seats) == {1, 4, 5} and pots[1].eligible_seats == [1]
    game, rows = _brawl_rows(t, game_id)
    short = next(p for p in rows if p.seat_number == 5)
    assert short.state == "eliminated" and short.stack == 0 and short.eliminated_hand == 2
    assert sum(p.stack + p.total_contribution + p.exit_refund_amount for p in rows) + game.forfeit_pool == 500


def test_brawl_tied_odd_chip_goes_clockwise_after_button_across_empty_seats(brawl_table):
    t = brawl_table
    game_id = _brawl_uneven_second_hand(t)
    _brawl_rig_deck(t, game_id, {1: _cards("SA HK"), 4: _cards("H2 D2"), 5: _cards("HA SK")})
    with t.factory.begin() as session:
        game = session.get(TexasHoldemGameRecord, game_id)
        assert game.button_seat == 4
        for p in session.scalars(select(TexasHoldemPlayerRecord).where(
                TexasHoldemPlayerRecord.game_id == game_id, TexasHoldemPlayerRecord.seat_number.in_((1, 4, 5)))):
            p.stack = 497 if p.seat_number == 4 else 0
            p.street_contribution = p.total_contribution = 1
            p.state = "folded" if p.seat_number == 4 else "all_in"
    _brawl_deliver(t)
    with t.factory() as session:
        pot = session.scalar(select(TexasHoldemPotRecord).where(
            TexasHoldemPotRecord.game_id == game_id, TexasHoldemPotRecord.hand_number == 2))
        assert pot.amount == 3 and set(pot.winner_seats) == {1, 5}
    game, rows = _brawl_rows(t, game_id)
    assert game.hand_number == 3
    assert {p.seat_number: p.stack + p.total_contribution for p in rows if p.seat_number in (1, 4, 5)} == {1: 1, 4: 497, 5: 2}


def test_texas_quota_aggregates_cash_and_brawl_starts_and_exit_source_label(brawl_table):
    from dzmm_bot.core.repository import balance_source_label
    t = brawl_table
    _brawl_start(t, mode="cash")
    _brawl_act(t, "fold")
    _brawl_start(t)
    quota = t.repo.integration_game_quota("brawl-1", t.now)
    assert quota["used_today"]["texas_holdem"] == 2
    with t.factory() as session:
        assert {r.mode: r.count for r in session.scalars(select(TexasHoldemDailyStartRecord))} == {"cash": 1, "brawl": 1}
    assert balance_source_label("texas_holdem_brawl_exit_refund") == "德州乱斗退赛返还"


@pytest.mark.parametrize("action", ["raise", "all_in"])
def test_unrestricted_raise_reopens_after_short_all_in(action):
    state = _round(stacks={1:100, 2:3, 3:100}, bets={1:10, 2:10, 3:10},
                   current_bet=10, last_full_raise=10, current_seat=2)
    state = replace(state, acted_seats=frozenset({1,3}), raise_open_seats=frozenset({2}))
    result = apply_betting_action(state, 2, action, 13 if action == "raise" else None,
                                  allow_unrestricted_raise=True)
    assert result.state.raise_open_seats == frozenset({1,3})
    assert result.state.acted_seats == frozenset({2})
    # A player whose rights were closed may raise by one, but cash retains the restriction.
    closed = replace(state, current_seat=1)
    with pytest.raises(TexasHoldemRuleError, match="raise_not_reopened"):
        apply_betting_action(closed, 1, "raise", 11)
    assert apply_betting_action(closed, 1, "raise", 11, allow_unrestricted_raise=True).committed == 1


@pytest.mark.parametrize("alias,mode", [("乱斗","brawl"),("乱斗局","brawl"),
    ("赌命","deathmatch"),("读命","deathmatch"),("赌命局","deathmatch"),("读命局","deathmatch")])
@pytest.mark.parametrize("amount,accepted", [(None,True),(50,True),(200,True),(49,True),(201,False)])
def test_three_mode_aliases_and_buy_in_validation(brawl_table, alias, mode, amount, accepted):
    t = brawl_table
    service = _texas_command_service(t)
    content = f"/德州扑克 {alias}" + (f" {amount}" if amount is not None else "")
    service("brawl-1", content)
    summary = t.repo.texas_holdem_summary(t.now)
    assert (summary.state == "signup") == accepted
    if accepted:
        assert summary.mode == mode and summary.buy_in == (100 if amount is None else amount)


@pytest.mark.parametrize("mode", ["乱斗", "赌命"])
@pytest.mark.parametrize("timeout,threshold,penalty,timeout_text", [
    (60, 3, 50, "每次行动限时60秒。累计超时3次将被踢出，按退赛规则扣除。"),
    (90, 0, 25, "每次行动限时90秒。本局不因累计超时踢出。"),
])
def test_multihand_signup_copy_with_configured_rules(brawl_table, mode, timeout, threshold, penalty, timeout_text):
    t = brawl_table
    t.repo.set_texas_holdem_settings(**replace(
        t.repo.get_texas_holdem_settings(),
        brawl_max_hands=0,
        brawl_action_timeout_seconds=timeout,
        brawl_timeout_kick_threshold=threshold,
        brawl_exit_penalty_percent=penalty,
    ).__dict__)
    player_name = t.repo.find_user("brawl-1").display_name
    reply = _texas_command_service(t)("brawl-1", f"/德州扑克 {mode} 200")
    lines = [f"【德州扑克｜{mode}｜报名】", f"发起人：{player_name}", "带入：200摸鱼币"]
    if mode == "乱斗":
        lines.append("手数：不限")
    lines.extend([
        "当前人数：1人",
        "发送 /加入 金额 自选带入，省略金额时按本桌上限带入。",
        "至少2人后可发送 /开始。",
        timeout_text,
        f"/退出 —— 退赛，扣原始带入的{penalty}%，最多扣完剩余筹码",
    ])
    assert reply.splitlines() == lines


@pytest.mark.parametrize(("mode", "scenario"), [("乱斗", "created_brawl"), ("赌命", "created_deathmatch")])
def test_saved_default_signup_uses_current_copy(brawl_table, mode, scenario):
    from dzmm_bot.core.reply_templates import TEXAS_PREVIOUS_DEFAULTS

    t = brawl_table
    old_default = TEXAS_PREVIOUS_DEFAULTS[("/德州扑克", scenario)][0]
    t.repo.set_reply_template("/德州扑克", scenario, old_default)
    reply = _texas_command_service(t)("brawl-1", f"/德州扑克 {mode}")
    assert reply.startswith(f"【德州扑克｜{mode}｜报名】\n发起人：玩家1\n带入：100摸鱼币\n")
    assert "/退出 —— 退赛，扣原始带入的50%，最多扣完剩余筹码" in reply


@pytest.mark.parametrize("mode,scenario", [("乱斗", "created_brawl"), ("赌命", "created_deathmatch")])
def test_signup_fixes_spelling_in_saved_templates(brawl_table, mode, scenario):
    t = brawl_table
    t.repo.set_reply_template("/德州扑克", scenario, "自定义文案：中途退出扣除代入筹码的{退赛比例}%！")
    reply = _texas_command_service(t)("brawl-1", f"/德州扑克 {mode}")
    assert reply == "自定义文案：中途退出扣除带入筹码的50%！"


@pytest.mark.parametrize("mode", ["brawl", "deathmatch"])
def test_minimum_ten_chip_repository_raise_and_frozen_sixty_seconds(brawl_table, mode):
    t = brawl_table
    game_id = _brawl_start(t, count=3, mode=mode)
    assert t.repo.texas_holdem_summary(t.now).action_deadline == t.now + timedelta(seconds=60)
    t.repo.set_texas_holdem_settings(**replace(t.repo.get_texas_holdem_settings(), brawl_action_timeout_seconds=90).__dict__)
    assert _brawl_act(t, "raise", 11).status == "raise_too_small"
    assert _brawl_act(t, "raise", 20).status == "acted"
    summary = t.repo.texas_holdem_summary(t.now)
    assert summary.to_call > 0 and summary.action_deadline == t.now + timedelta(seconds=60)
    assert _brawl_rows(t, game_id)[0].brawl_action_timeout_seconds_snapshot == 60


@pytest.mark.parametrize("mode", ["brawl", "deathmatch"])
def test_timeout_counts_across_hands_then_kicks_even_with_nothing_to_call(brawl_table, mode):
    t = brawl_table
    game_id = _brawl_start(t, mode=mode)
    target = _brawl_current(t)
    for count in (1, 2):
        deadline = t.repo.texas_holdem_summary(t.now).action_deadline
        t.now = deadline
        messages = t.repo.run_texas_holdem_jobs(t.now)
        assert len(messages) == 1 and f"累计超时 {count}/3 次" in messages[0]
        assert "超时，已自动弃牌" in messages[0]
        _brawl_deliver(t)
        # Fold the opponent's turn to return the next hand's button to the target.
        assert _brawl_current(t).platform_id != target.platform_id
        _brawl_act(t, "fold")
        _brawl_deliver(t)
        player = next(p for p in _brawl_rows(t, game_id)[1] if p.seat_number == target.seat_number)
        assert player.consecutive_timeouts == count
    with t.factory.begin() as session:
        game = session.get(TexasHoldemGameRecord, game_id)
        player = session.scalar(select(TexasHoldemPlayerRecord).where(
            TexasHoldemPlayerRecord.game_id == game_id, TexasHoldemPlayerRecord.seat_number == target.seat_number))
        # A valid zero-to-call turn still must fold on the third timeout.
        game.current_bet = player.street_contribution
    t.now = t.repo.texas_holdem_summary(t.now).action_deadline
    messages = t.repo.run_texas_holdem_jobs(t.now)
    assert len(messages) == 1 and "累计超时3次，已被踢出" in messages[0]
    game, rows = _brawl_rows(t, game_id)
    kicked = next(p for p in rows if p.seat_number == target.seat_number)
    assert kicked.state == "kicked" and kicked.consecutive_timeouts == 3
    assert kicked.exit_penalty_amount == 50 and kicked.left_at == t.now
    assert kicked.eliminated_hand == 5 and kicked.finish_rank == 2
    assert game.state == "settled"
    assert t.repo.get_texas_holdem_private_cards(target.platform_id, t.now).status == "no_cards"
    assert f"direct-{target.platform_id}" not in t.repo.direct_inbound_chatroom_ids(t.now)
    with t.factory() as session:
        assert session.scalar(select(TexasHoldemActionRecord.action).where(
            TexasHoldemActionRecord.game_id == game_id,
            TexasHoldemActionRecord.user_id == kicked.user_id,
            TexasHoldemActionRecord.hand_number == 5)) == "timeout_kick"


@pytest.mark.parametrize("action", ["fold", "check", "call", "raise", "all_in"])
@pytest.mark.parametrize("mode", ["brawl", "deathmatch"])
def test_successful_manual_action_preserves_cumulative_timeouts(brawl_table, action, mode):
    t = brawl_table
    game_id = _brawl_start(t, count=3, mode=mode)
    current = _brawl_current(t)
    with t.factory.begin() as session:
        game = session.get(TexasHoldemGameRecord, game_id)
        player = session.scalar(select(TexasHoldemPlayerRecord).where(
            TexasHoldemPlayerRecord.game_id == game_id, TexasHoldemPlayerRecord.seat_number == current.seat_number))
        player.consecutive_timeouts = 2
        if action == "check":
            game.current_bet = player.street_contribution
    assert _brawl_act(t, "raise", 0).status == "raise_too_small"
    assert next(p for p in _brawl_rows(t,game_id)[1] if p.seat_number == current.seat_number).consecutive_timeouts == 2
    assert _brawl_act(t, action, 20 if action == "raise" else None).status in {"acted","street_advanced"}
    assert next(p for p in _brawl_rows(t,game_id)[1] if p.seat_number == current.seat_number).consecutive_timeouts == 2


@pytest.mark.parametrize("mode", ["cash","brawl","deathmatch"])
def test_disabled_kick_and_cash_timeout_never_eject(brawl_table, mode):
    t = brawl_table
    t.repo.set_texas_holdem_settings(**replace(t.repo.get_texas_holdem_settings(), brawl_timeout_kick_threshold=0).__dict__)
    game_id = _brawl_start(t, count=3, mode=mode)
    with t.factory.begin() as session:
        game = session.get(TexasHoldemGameRecord, game_id)
        player = session.scalar(select(TexasHoldemPlayerRecord).where(
            TexasHoldemPlayerRecord.game_id == game_id, TexasHoldemPlayerRecord.seat_number == game.current_seat))
        player.consecutive_timeouts = 8
    assert (t.repo.texas_holdem_summary(t.now).action_deadline - t.now).total_seconds() == (120 if mode == "cash" else 60)
    t.repo.run_texas_holdem_jobs(t.repo.texas_holdem_summary(t.now).action_deadline)
    assert not any(p.state == "kicked" for p in _brawl_rows(t, game_id)[1])


@pytest.mark.parametrize("mode", ["brawl","deathmatch"])
@pytest.mark.parametrize("kicked", [False,True])
def test_shortfall_never_charges_wallet_and_abort_is_idempotent(brawl_table, mode, kicked):
    t = brawl_table
    game_id = _brawl_start(t, count=3, mode=mode)
    current = _brawl_current(t)
    with t.factory.begin() as session:
        rows = list(session.scalars(select(TexasHoldemPlayerRecord).where(TexasHoldemPlayerRecord.game_id == game_id)))
        player = next(p for p in rows if p.seat_number == current.seat_number)
        other = next(p for p in rows if p != player)
        other.stack += player.stack - 1
        player.stack = 1
        player.consecutive_timeouts = 2
    user = t.repo.find_user(current.platform_id)
    t.repo.record_balance_change(user.id, -user.balance, "test_spend", t.now)
    inbound, _ = t.repo.accept_inbound(InboundMessage(str(uuid4()),current.platform_id,"/退出",t.now))
    if kicked:
        t.now = t.repo.texas_holdem_summary(t.now).action_deadline
        t.repo.run_texas_holdem_jobs(t.now)
        t.repo.run_texas_holdem_jobs(t.now)
    else:
        t.repo.leave_texas_holdem(current.platform_id,t.now,inbound_message_id=inbound.id)
        assert t.repo.leave_texas_holdem(current.platform_id,t.now,inbound_message_id=inbound.id).status == "duplicate"
    game, rows = _brawl_rows(t,game_id)
    player = next(p for p in rows if p.seat_number == current.seat_number)
    assert (player.exit_penalty_amount,player.exit_extra_charge_amount,player.exit_refund_amount) == (1,0,0)
    assert player.state == ("kicked" if kicked else "withdrawn")
    assert game.forfeit_pool == 1 and t.repo.find_user(current.platform_id).balance == 0
    with t.factory() as session:
        assert session.scalar(select(func.count()).select_from(BalanceTransactionRecord).where(
            BalanceTransactionRecord.source == "texas_holdem_brawl_exit_penalty")) == 0
    assert t.repo.abort_texas_holdem(game_id,t.now)
    assert t.repo.find_user(current.platform_id).balance == 100
    assert not t.repo.abort_texas_holdem(game_id,t.now)


@pytest.mark.parametrize("mode,limit,expected", [("brawl",20,"settled"),("brawl",0,"dealing"),("deathmatch",1,"dealing")])
def test_twenty_hands_cap_and_deathmatch_ignores_cap(brawl_table, mode, limit, expected):
    t = brawl_table
    t.repo.set_texas_holdem_settings(**replace(t.repo.get_texas_holdem_settings(), brawl_max_hands=limit).__dict__)
    game_id = _brawl_start(t,mode=mode)
    for hand in range(1,21):
        result = _brawl_act(t,"fold")
        assert result.status == (expected if hand == 20 else "dealing")
        if result.status == "dealing":
            _brawl_deliver(t)
    game, rows = _brawl_rows(t, game_id)
    if expected == "settled":
        assert all(p.state == "finished" and p.finish_rank == 1 for p in rows)
        assert sum(p.stack for p in rows) + game.rake_amount == 200
    else:
        assert game.hand_number == 21 and len(t.repo._texas_survivors([(p,None) for p in rows])) == 2


def test_cap_splits_forfeits_with_button_odd_chip_and_one_profit_rake(brawl_table):
    t = brawl_table
    t.repo.set_texas_holdem_settings(**replace(t.repo.get_texas_holdem_settings(), brawl_exit_penalty_percent=51).__dict__)
    game_id = _brawl_start(t,count=4,deliver=False)
    nonblind = next(p for p in t.repo.texas_holdem_summary(t.now).players if p.total_contribution == 0)
    t.repo.leave_texas_holdem(nonblind.platform_id,t.now)
    with t.repo.transaction(), t.repo._session() as session:
        game = session.get(TexasHoldemGameRecord,game_id)
        rows = t.repo._texas_players(session,game_id,lock=True)
        live = [row for row in rows if row[0].state != "withdrawn"]
        for p,_ in rows:
            p.street_contribution = p.total_contribution = 0
        a,b = live[:2]
        a[0].stack = b[0].stack = 150
        live[2][0].stack = 0
        live[2][0].state = "eliminated"
        game.button_seat = b[0].seat_number
        game.hand_number = 20
        result = t.repo._finish_texas_brawl(session,game,rows,[a,b],t.now,"")
        assert result.status == "settled"
        assert (a[0].stack,b[0].stack,game.rake_amount) == (166,167,18)
        assert (a[0].finish_rank,b[0].finish_rank) == (2,1)
        assert live[2][0].exit_extra_charge_amount == 0
    assert sum(t.repo.find_user(f"brawl-{i}").balance for i in range(1,5)) == 4000-18


def test_no_survivors_returns_unclaimed_funds_without_hanging(brawl_table):
    t = brawl_table
    game_id = _brawl_start(t,deliver=False)
    with t.repo.transaction(), t.repo._session() as session:
        game = session.get(TexasHoldemGameRecord,game_id)
        rows = t.repo._texas_players(session,game_id,lock=True)
        for p,_ in rows:
            p.state = "folded"
            p.total_contribution += p.stack
            p.stack = 0
        result = t.repo._settle_texas_holdem(session,game,rows,t.now,reason="no_contenders")
        assert result.status == "settled" and game.finish_reason == "no_survivors"
        assert game.forfeit_pool == 200
    assert all(t.repo.find_user(f"brawl-{i}").balance == 1000 for i in (1,2))


def test_three_daily_quotas_bonus_and_abort_restore_exact_mode(brawl_table):
    t = brawl_table
    for mode in ("cash","brawl","deathmatch"):
        _brawl_start(t,mode=mode)
        t.repo.leave_texas_holdem(_brawl_current(t).platform_id,t.now)
        assert t.repo.start_texas_holdem_signup("brawl-1",100,t.now,mode=mode).status == "daily_limit"
    with t.factory.begin() as session:
        session.add(ShopDailyBonusRecord(user_id=t.repo.find_user("brawl-1").id,
            usage_date=t.now.date(),multiplayer_total=1,multiplayer_used=0))
    for mode in ("cash","brawl","deathmatch"):
        game_id = _brawl_start(t,mode=mode)
        assert _brawl_rows(t,game_id)[0].start_quota_source == "bonus"
        assert t.repo.abort_texas_holdem(game_id,t.now)
        with t.factory() as session:
            assert {r.mode:r.count for r in session.scalars(select(TexasHoldemDailyStartRecord))} == {"cash":1,"brawl":1,"deathmatch":1}
            assert session.scalar(select(ShopDailyBonusRecord.multiplayer_used)) == 0


@pytest.mark.parametrize("operation", ["leave", "act", "start", "jobs", "abort", "join", "signup",
                                       "confirm_sent", "mark_outbound_failed"])
def test_texas_gate_precedes_actual_game_row_locks(brawl_table, monkeypatch, operation):
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    from sqlalchemy.sql import operators, visitors
    from sqlalchemy.sql.elements import BinaryExpression
    from dzmm_bot.core.schema import OutboundRecord, UserRecord

    t = brawl_table
    game_id = _brawl_start(t, count=3, deliver=False)
    callback = operation in {"confirm_sent", "mark_outbound_failed"}
    if callback:
        _, players = _brawl_rows(t, game_id)
        with t.factory() as session:
            platforms = [session.get(UserRecord, p.user_id).platform_id for p in players]
        leases = [t.repo.claim_outbound("order-worker", t.now, 30,
                    required_delivery_key=f"direct-{platform}") for platform in platforms[:2]]
        assert all(lease is not None for lease in leases)
        pending_id = players[2].private_outbound_id
        preserved = leases[1]

    seen = []
    cancellation_updates = []
    gate = t.repo._lock_gameplay_gate
    def lock_gate(session):
        gate(session)
        seen.append("gate")
    def before_execute(execute_state):
        statement = execute_state.statement
        if getattr(statement, "_for_update_arg", None) is not None:
            tables = {node.name for clause in statement.get_final_froms()
                      for node in visitors.iterate(clause) if hasattr(node, "name")}
            if "texas_holdem_games" in tables:
                assert "gate" in seen
                seen.append("game")
            if "texas_holdem_players" in tables:
                assert "gate" in seen and "game" in seen
                seen.append("player")
        if getattr(statement, "is_update", False) and statement.table.name == "outbound_messages":
            predicates = [(getattr(node.left, "name", None), node.operator,
                           getattr(node.right, "value", None))
                          for node in visitors.iterate(statement) if isinstance(node, BinaryExpression)]
            # Check the executed UPDATE predicate as well as the resulting leased row.
            assert ("status", operators.eq, "pending") in predicates
            cancellation_updates.append(statement)
    monkeypatch.setattr(t.repo, "_lock_gameplay_gate", lock_gate)
    event.listen(Session, "do_orm_execute", before_execute)
    try:
        if operation == "leave": t.repo.leave_texas_holdem("brawl-1", t.now)
        elif operation == "act": t.repo.act_texas_holdem("brawl-1", "fold", None, None, t.now)
        elif operation == "start": t.repo.start_texas_holdem_hand("brawl-1", t.now)
        elif operation == "jobs": t.repo.run_texas_holdem_jobs(t.now)
        elif operation == "abort": t.repo.abort_texas_holdem(game_id, t.now)
        elif operation == "join": t.repo.join_texas_holdem("brawl-4", t.now)
        elif operation == "signup": t.repo.start_texas_holdem_signup("brawl-4", 100, t.now)
        else:
            args = (leases[0].id, "order-worker", leases[0].lease_token)
            if operation == "confirm_sent":
                assert t.repo.confirm_sent(*args, "order-platform-id", t.now)
            else:
                assert t.repo.mark_outbound_failed(*args, t.now)
            assert seen.index("gate") < seen.index("game") < seen.index("player")
            assert t.repo.abort_texas_holdem(game_id, t.now)
            assert cancellation_updates
            with t.factory() as session:
                outbound = session.get(OutboundRecord, preserved.id)
                assert (outbound.status, outbound.lease_worker_id, outbound.lease_token,
                        outbound.lease_expires_at) == ("leased", "order-worker", preserved.lease_token,
                                                      preserved.lease_expires_at)
                assert session.get(OutboundRecord, pending_id).status == "cancelled"
    finally:
        event.remove(Session, "do_orm_execute", before_execute)
    assert seen[0] == "gate" and "game" in seen


@pytest.mark.parametrize("callback", ["confirm_sent", "mark_outbound_failed"])
@pytest.mark.parametrize("settings_present", [True, False])
def test_texas_delivery_callbacks_use_one_connection(tmp_path, callback, settings_present):
    from sqlalchemy import delete, event
    from sqlalchemy.pool import QueuePool
    from dzmm_bot.core.schema import OutboundRecord, RandomEventSettingsRecord

    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'single-connection.db'}",
        poolclass=QueuePool, pool_size=1, max_overflow=0, pool_timeout=0.1)
    try:
        Base.metadata.create_all(engine)
        factory = sessionmaker(engine, expire_on_commit=False)
        repo = CoreRepository(factory, texas_holdem_random=Random(7))
        now = datetime(2026, 12, 2, 12, tzinfo=BEIJING)
        repo.bootstrap_primary_group("https://example.com/chat?c=brawl", now)
        for i in (1, 2):
            repo.create_user(f"brawl-{i}", f"玩家{i}", now, 1000)
        repo.upsert_direct_chats([(f"brawl-{i}", f"direct-brawl-{i}") for i in (1, 2)], now)
        t = SimpleNamespace(repo=repo, factory=factory, now=now)
        game_id = _brawl_start(t, deliver=False)
        leases = [repo.claim_outbound("single-worker", now, 30,
            required_delivery_key=f"direct-brawl-{i}") for i in (1, 2)]
        assert all(lease is not None for lease in leases)
        if not settings_present:
            with factory.begin() as session:
                session.execute(delete(RandomEventSettingsRecord))
        checkouts = []
        def checkout(*args):
            checkouts.append(1)
            assert engine.pool.checkedout() == 1
        event.listen(engine, "checkout", checkout)
        try:
            for lease in leases:
                args = (lease.id, "single-worker", lease.lease_token)
                if callback == "confirm_sent":
                    assert repo.confirm_sent(*args, str(uuid4()), now)
                else:
                    assert repo.mark_outbound_failed(*args, now)
                assert repo._active_session.get() is None
            assert len(checkouts) == 2
        finally:
            event.remove(engine, "checkout", checkout)
        with factory() as session:
            assert session.get(RandomEventSettingsRecord, 1) is not None
            assert {session.get(OutboundRecord, lease.id).status for lease in leases} == {
                "sent" if callback == "confirm_sent" else "failed"}
            assert session.get(TexasHoldemGameRecord, game_id).state == (
                "preflop" if callback == "confirm_sent" else "dealing")
    finally:
        engine.dispose()


@pytest.mark.parametrize("state", ["empty", "signup", "preflop"])
def test_texas_summary_uses_no_gate_or_for_update(brawl_table, monkeypatch, state):
    from sqlalchemy import event
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.orm import Session

    t = brawl_table
    if state == "signup":
        assert t.repo.start_texas_holdem_signup("brawl-1", 100, t.now, mode="brawl").status == "created"
    elif state == "preflop":
        _brawl_start(t)
    gates, statements = [], []
    monkeypatch.setattr(t.repo, "_lock_gameplay_gate", lambda session: gates.append(session))
    def before_execute(execute_state):
        statements.append(execute_state.statement)
    event.listen(Session, "do_orm_execute", before_execute)
    try:
        summary = t.repo.texas_holdem_summary(t.now)
    finally:
        event.remove(Session, "do_orm_execute", before_execute)
    assert summary.state == (None if state == "empty" else state)
    assert not gates
    assert statements
    assert all(getattr(statement, "_for_update_arg", None) is None for statement in statements)
    assert all("FOR UPDATE" not in str(statement.compile(dialect=postgresql.dialect())) for statement in statements)


@pytest.mark.parametrize("mode", ["cash", "brawl", "deathmatch"])
@pytest.mark.parametrize("quota_source", ["base", "bonus"])
def test_texas_abort_refunds_beijing_start_date_when_loaded_as_utc(brawl_table, mode, quota_source):
    from datetime import timezone
    from sqlalchemy import event
    from sqlalchemy.orm.attributes import set_committed_value

    t = brawl_table
    t.now = t.now.replace(hour=0, minute=30)
    today, yesterday = t.now.date(), t.now.date() - timedelta(days=1)
    creator_id = t.repo.find_user("brawl-1").id
    with t.factory.begin() as session:
        session.add_all([
            TexasHoldemDailyStartRecord(user_id=creator_id, play_date=yesterday, mode=mode, count=3),
            TexasHoldemDailyStartRecord(user_id=creator_id, play_date=today, mode=mode,
                count=1 if quota_source == "bonus" else 0),
            ShopDailyBonusRecord(user_id=creator_id, usage_date=yesterday, multiplayer_total=1, multiplayer_used=1),
            ShopDailyBonusRecord(user_id=creator_id, usage_date=today, multiplayer_total=1, multiplayer_used=0),
        ])
    game_id = _brawl_start(t, mode=mode, buy_in=20 if mode == "cash" else 100, deliver=False)
    assert _brawl_rows(t, game_id)[0].start_quota_source == quota_source
    loaded_dates = []
    def load_utc(game, context):
        if game.started_at is not None:
            set_committed_value(game, "started_at", game.started_at.astimezone(timezone.utc))
            loaded_dates.append(game.started_at.date())
    event.listen(TexasHoldemGameRecord, "load", load_utc)
    try:
        assert t.repo.abort_texas_holdem(game_id, t.now)
        assert not t.repo.abort_texas_holdem(game_id, t.now)
    finally:
        event.remove(TexasHoldemGameRecord, "load", load_utc)
    assert loaded_dates == [yesterday]
    with t.factory() as session:
        assert {row.play_date: row.count for row in session.scalars(select(TexasHoldemDailyStartRecord))} == {
            yesterday: 3, today: 1 if quota_source == "bonus" else 0}
        assert {row.usage_date: row.multiplayer_used for row in session.scalars(select(ShopDailyBonusRecord))} == {
            yesterday: 1, today: 0}


@pytest.mark.parametrize("mode", ["brawl","deathmatch"])
def test_kicked_player_filtered_from_summary_private_delivery_and_next_seats(brawl_table,mode):
    t = brawl_table
    game_id = _brawl_start(t,count=3,mode=mode)
    target = _brawl_current(t)
    with t.factory.begin() as session:
        player = session.scalar(select(TexasHoldemPlayerRecord).where(
            TexasHoldemPlayerRecord.game_id == game_id,TexasHoldemPlayerRecord.seat_number == target.seat_number))
        player.consecutive_timeouts = 2
    t.now = t.repo.texas_holdem_summary(t.now).action_deadline
    t.repo.run_texas_holdem_jobs(t.now)
    summary = t.repo.active_gameplay_summary(target.platform_id,t.now)
    assert summary.actor_role == "超时踢出" and summary.available_commands == ()
    assert t.repo.get_texas_holdem_private_cards(target.platform_id,t.now).status == "no_cards"
    assert f"direct-{target.platform_id}" not in t.repo.direct_inbound_chatroom_ids(t.now)
    _brawl_act(t,"fold")
    game,rows = _brawl_rows(t,game_id)
    kicked = next(p for p in rows if p.seat_number == target.seat_number)
    assert kicked.state == "kicked" and target.seat_number not in game.hand_seats
    assert kicked.private_outbound_id is None
    with t.repo.transaction(), t.repo._session() as session:
        player = session.get(TexasHoldemPlayerRecord,kicked.id)
        t.repo._record_texas_card_delivery(session,player,t.now)
        assert player.private_delivery_state is None
    assert t.repo.run_texas_holdem_jobs(t.now) == []
    _brawl_deliver(t)
    assert t.repo.texas_holdem_summary(t.now).state == "preflop"


@pytest.fixture(scope="module")
def texas_postgres_schema():
    import os
    from sqlalchemy import text

    database_url = os.environ.get("MISTREALM_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("MISTREALM_TEST_DATABASE_URL is not set; isolated PostgreSQL row-lock concurrency requires a disposable database")
    root_engine = create_engine(database_url)
    assert root_engine.dialect.name == "postgresql"
    schema = "texas_lock_" + uuid4().hex
    engine = None
    with root_engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    try:
        url = root_engine.url
        options = url.query.get("options", "")
        url = url.update_query_dict({"options": f"{options} -csearch_path={schema} -clock_timeout=5000 -cstatement_timeout=15000".strip()})
        engine = create_engine(url)
        Base.metadata.create_all(engine)
        yield SimpleNamespace(engine=engine, schema=schema)
    finally:
        if engine is not None:
            engine.dispose()
        with root_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        root_engine.dispose()


@pytest.fixture
def postgres_brawl_table(texas_postgres_schema):
    from sqlalchemy import text

    engine, schema = texas_postgres_schema.engine, texas_postgres_schema.schema
    # Reset only the private schema created by this test module.
    quote = engine.dialect.identifier_preparer.quote
    tables = ", ".join(f"{quote(schema)}.{quote(table.name)}" for table in Base.metadata.tables.values())
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE TABLE {tables} CASCADE"))
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory, texas_holdem_random=Random(7))
    now = datetime(2026, 12, 2, 12, tzinfo=BEIJING)
    repo.bootstrap_primary_group("https://example.com/chat?c=brawl", now)
    for i in range(1, 4):
        repo.create_user(f"brawl-{i}", f"玩家{i}", now, 1000)
    repo.upsert_direct_chats([(f"brawl-{i}", f"direct-brawl-{i}") for i in range(1, 4)], now)
    return SimpleNamespace(repo=repo, factory=factory, now=now, engine=engine)


@pytest.mark.parametrize("callback", ["confirm_sent", "mark_outbound_failed"])
@pytest.mark.parametrize("operation", ["leave", "act", "abort", "jobs"])
@pytest.mark.parametrize("first", ["callback", "entry"])
def test_postgres_texas_delivery_and_game_entry_contend_without_deadlock(
    postgres_brawl_table, monkeypatch, callback, operation, first,
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event, local
    from time import monotonic
    from sqlalchemy import event, text
    from dzmm_bot.core.schema import OutboundRecord, UserRecord

    t = postgres_brawl_table
    game_id = _brawl_start(t, count=3, deliver=False)
    game, players = _brawl_rows(t, game_id)
    with t.factory() as session:
        platforms = {p.seat_number: session.get(UserRecord, p.user_id).platform_id for p in players}
    actor = platforms[preflop_first_seat(tuple(game.hand_seats), game.button_seat)]
    target = players[0]
    target_platform = platforms[target.seat_number]
    lease = t.repo.claim_outbound("pg-race-worker", t.now, 30,
                                  required_delivery_key=f"direct-{target_platform}")
    assert lease is not None and lease.id == target.private_outbound_id
    # Leave this last card leased; confirming it will enter a real betting round.
    for player in players[1:]:
        other = t.repo.claim_outbound("pg-race-worker", t.now, 30,
            required_delivery_key=f"direct-{platforms[player.seat_number]}")
        assert other is not None
        assert t.repo.confirm_sent(other.id, "pg-race-worker", other.lease_token, str(uuid4()), t.now)

    attempted = {role: Event() for role in ("callback", "entry")}
    acquired, release = Event(), Event()
    thread = local()
    pids, locking_sql = {}, []
    original_gate = t.repo._lock_gameplay_gate
    def coordinated_gate(session):
        role = getattr(thread, "role", None)
        if role is None:
            return original_gate(session)
        pids[role] = session.execute(text("SELECT pg_backend_pid()")).scalar_one()
        attempted[role].set()
        original_gate(session)
        if role == first and not acquired.is_set():
            acquired.set()
            assert release.wait(10), "other transaction did not reach the gameplay gate"
    def record_locks(connection, cursor, statement, parameters, context, executemany):
        if "FOR UPDATE" in statement.upper():
            locking_sql.append(statement)
    monkeypatch.setattr(t.repo, "_lock_gameplay_gate", coordinated_gate)
    event.listen(t.engine, "before_cursor_execute", record_locks)

    def run(role):
        thread.role = role
        if role == "callback":
            args = (lease.id, "pg-race-worker", lease.lease_token)
            if callback == "confirm_sent":
                return t.repo.confirm_sent(*args, "pg-platform-id", t.now)
            return t.repo.mark_outbound_failed(*args, t.now)
        if operation == "leave": return t.repo.leave_texas_holdem(target_platform, t.now)
        if operation == "act": return t.repo.act_texas_holdem(actor, "fold", None, None, t.now)
        if operation == "abort": return t.repo.abort_texas_holdem(game_id, t.now)
        return t.repo.run_texas_holdem_jobs(t.now + timedelta(seconds=60))

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = {first: executor.submit(run, first)}
            try:
                assert acquired.wait(5), "first transaction failed to acquire the real gate row lock"
                second = "entry" if first == "callback" else "callback"
                futures[second] = executor.submit(run, second)
                assert attempted[second].wait(5), "second transaction did not attempt the gate"
                # Prove PostgreSQL actually blocked the second backend on the first.
                deadline = monotonic() + 3
                blocked = False
                with t.engine.connect() as observer:
                    while monotonic() < deadline:
                        blocked = observer.execute(text("SELECT :first = ANY(pg_blocking_pids(:second))"),
                            {"first": pids[first], "second": pids[second]}).scalar_one()
                        if blocked:
                            break
                        Event().wait(0.01)
                assert blocked, "transactions did not overlap on a real PostgreSQL row lock"
            finally:
                release.set()
            # DeadlockDetected, lock timeouts and failed callbacks must propagate as failures.
            assert futures["callback"].result(timeout=15) is True
            result = futures["entry"].result(timeout=15)
    finally:
        release.set()
        event.remove(t.engine, "before_cursor_execute", record_locks)
    assert all(any(table in sql for sql in locking_sql)
               for table in ("random_event_settings", "texas_holdem_games", "texas_holdem_players"))
    if operation == "abort":
        assert result is True
    elif operation == "leave":
        assert result.status == "withdrawn"
    elif operation == "act":
        assert result.status == ("acted" if first == "callback" and callback == "confirm_sent" else "cannot_act")
    else:
        assert len(result) == (1 if first == "callback" else 0)
    with t.factory() as session:
        assert session.get(OutboundRecord, lease.id).status == ("sent" if callback == "confirm_sent" else "failed")
    game, players = _brawl_rows(t, game_id)
    if game.active_key is not None:
        assert sum(p.stack + p.total_contribution + p.exit_refund_amount for p in players) + game.forfeit_pool == sum(
            p.original_buy_in + p.exit_extra_charge_amount for p in players)
        assert t.repo.abort_texas_holdem(game_id, t.now)
    assert all(t.repo.find_user(f"brawl-{i}").balance == 1000 for i in range(1, 4))


@pytest.mark.parametrize("mode", ["cash", "brawl", "deathmatch"])
def test_texas_end_denial_explains_fold_and_penalized_exit_without_changing_money(brawl_table, mode):
    t = brawl_table
    _brawl_start(t, count=3, mode=mode)
    t.repo.set_reply_template(
        "/结束游戏", "texas_cannot_end",
        "德州扑克发起人和参与者不能结束整局；/弃牌 放弃本手。现金桌 /退出 按弃牌处理；乱斗/赌命 /退出 将退赛并按开局比例扣原始带入，不足从余额补扣。",
    )
    before = t.repo.texas_holdem_summary(t.now)
    balances = [t.repo.find_user(f"brawl-{i}").balance for i in range(1, 4)]
    reply = _texas_command_service(t)("brawl-1", "/结束游戏")
    assert "/弃牌 放弃本手" in reply and "现金桌 /退出 按弃牌处理" in reply
    assert "乱斗/赌命 /退出 将退赛" in reply and "不足从余额补扣" in reply
    after = t.repo.texas_holdem_summary(t.now)
    assert (after.state, after.current_seat, after.total_pot) == (before.state, before.current_seat, before.total_pot)
    assert [t.repo.find_user(f"brawl-{i}").balance for i in range(1, 4)] == balances


@pytest.mark.parametrize("mode", ["cash", "brawl", "deathmatch"])
def test_new_tables_snapshot_thirteen_percent_rake(brawl_table, mode):
    t = brawl_table
    game_id = _brawl_start(t, mode=mode)
    game, _ = _brawl_rows(t, game_id)
    assert t.repo.get_texas_holdem_settings().rake_percent == 13
    assert game.rake_percent_snapshot == 13
    t.repo.set_texas_holdem_settings(**replace(t.repo.get_texas_holdem_settings(), rake_percent=25).__dict__)
    game, _ = _brawl_rows(t, game_id)
    assert game.rake_percent_snapshot == 13


@pytest.mark.parametrize("mode,label", [("brawl", "乱斗 第1/20手"), ("deathmatch", "赌命 第1手")])
def test_tournament_action_prompt_format(brawl_table, mode, label):
    t = brawl_table
    game_id = _brawl_start(t, mode=mode, buy_in=200)
    with t.repo._session() as session:
        game = session.get(TexasHoldemGameRecord, game_id)
        rows = t.repo._texas_hand_players(session, game)
        prompt = t.repo._texas_action_prompt(session, game, rows)
    assert prompt.startswith(f"【德州扑克｜{label}｜翻牌前】\n【轮到行动：")
    assert "本轮已投入：5 | 需补齐：5\n/跟注 —— 投入5" in prompt
    assert "公共牌：" not in prompt
    assert "/退出 —— 退赛，扣原始带入的50%，最多扣完剩余筹码" in prompt
    assert "/加注 20 —— 最低加到本轮总额20" in prompt
    assert "可操作：" not in prompt and "盲注按带入" not in prompt
    assert prompt.endswith("请在60秒内行动，超时将自动弃牌。")


@pytest.mark.parametrize("fixture_name", ["brawl_table", "postgres_brawl_table"])
@pytest.mark.parametrize("mode", ["brawl", "deathmatch"])
def test_uncontested_side_pot_goes_to_forfeit_pool_after_withdrawal(request, fixture_name, mode):
    t = request.getfixturevalue(fixture_name)
    game_id = _brawl_start(t, count=3, buy_in=50, mode=mode)
    with t.factory.begin() as session:
        game = session.get(TexasHoldemGameRecord, game_id)
        rows = t.repo._texas_players(session, game_id, lock=True)
        for index, (player, _) in enumerate(rows):
            player.stack = 0
            player.street_contribution = player.total_contribution = 100 if index == 0 else 25
            player.state = "all_in"
        leaving = rows[0][1].platform_id
    result = t.repo.leave_texas_holdem(leaving, t.now)
    assert result.status == "settled"
    with t.factory() as session:
        game = session.get(TexasHoldemGameRecord, game_id)
        pots = list(session.scalars(select(TexasHoldemPotRecord).where(
            TexasHoldemPotRecord.game_id == game_id).order_by(TexasHoldemPotRecord.pot_number)))
        assert [(pot.amount, pot.eligible_seats) for pot in pots] == [(75, [2, 3]), (75, [])]
        assert pots[1].winner_seats == []
        assert game.forfeit_pool == 75
        assert sum(p.stack for p in session.scalars(select(TexasHoldemPlayerRecord).where(
            TexasHoldemPlayerRecord.game_id == game_id))) + game.rake_amount == 150


@pytest.mark.parametrize("fixture_name", ["brawl_table", "postgres_brawl_table"])
def test_cash_settlement_cancels_pending_private_cards(request, fixture_name):
    from dzmm_bot.core.schema import OutboundRecord
    t = request.getfixturevalue(fixture_name)
    game_id = _brawl_start(t, buy_in=100, mode="cash", deliver=False)
    game, players = _brawl_rows(t, game_id)
    outbound_ids = [player.private_outbound_id for player in players]
    assert len(outbound_ids) == 2 and all(outbound_ids)
    result = t.repo.leave_texas_holdem("brawl-1", t.now)
    assert result.status == "settled"
    with t.factory() as session:
        assert all(session.get(OutboundRecord, oid).status == "cancelled" for oid in outbound_ids)
        players = session.scalars(select(TexasHoldemPlayerRecord).where(
            TexasHoldemPlayerRecord.game_id == game_id)).all()
        assert all(player.private_outbound_id is None for player in players)
    assert t.repo.leave_texas_holdem("brawl-1", t.now).status == "no_game"



@pytest.mark.parametrize("fixture_name", ["brawl_table", "postgres_brawl_table"])
@pytest.mark.parametrize("winner,expected,rake", [(2, {1:50, 2:120, 3:0}, 10), (3, {1:50, 2:40, 3:83}, 7)])
def test_unequal_buy_ins_real_all_in_side_pots(request, monkeypatch, fixture_name, winner, expected, rake):
    t = request.getfixturevalue(fixture_name)
    prefix = _cards("S2 HA CK D2 DA DK C3 S4 H7 C9 C5 DJ C6 HQ" if winner == 2 else
                    "S2 HK CA D2 DK DA C3 S4 H7 C9 C5 DJ C6 HQ")
    deck = [*prefix, *(card for card in build_deck() if card not in prefix)]
    def shuffle(items):
        if isinstance(items[0], Card):
            items[:] = deck
        else:
            items.sort(key=lambda row: row[1].platform_id)
    monkeypatch.setattr(t.repo._texas_holdem_random, "shuffle", shuffle)
    created = t.repo.start_texas_holdem_signup("brawl-1", 100, t.now, mode="brawl", brawl_max_hands=1)
    assert created.status == "created"
    for player, amount in ((2,50),(3,30)):
        assert t.repo.join_texas_holdem(f"brawl-{player}",t.now,buy_in=amount).status == "joined"
        assert t.repo.join_texas_holdem(f"brawl-{player}",t.now,buy_in=amount).status == "already_joined"
    assert t.repo.start_texas_holdem_hand("brawl-1",t.now).status == "dealing"
    _brawl_deliver(t)
    for _ in range(6):
        if t.repo.texas_holdem_summary(t.now).state is None:
            break
        result = _brawl_act(t,"all_in")
        assert result.status in {"acted", "street_advanced", "settled"}
    game, players = _brawl_rows(t,created.game_id)
    assert game.settlement_complete and game.rake_amount == rake
    assert {p.seat_number:p.stack for p in players} == expected
    with t.factory() as session:
        pots = list(session.scalars(select(TexasHoldemPotRecord).where(TexasHoldemPotRecord.game_id==created.game_id).order_by(TexasHoldemPotRecord.pot_number)))
        assert [p.amount for p in pots] == [90,40,50]
        assert pots[0].winner_seats == [winner] and pots[1].winner_seats == [2] and pots[2].winner_seats == [1]
    assert sum(t.repo.find_user(f"brawl-{i}").balance for i in range(1,4)) == 3000-rake
    assert t.repo.run_texas_holdem_jobs(t.now) == []


@pytest.mark.parametrize("mode", ["brawl", "deathmatch"])
def test_join_amount_command_validates_table_cap_and_refunds_own_amount(brawl_table, mode):
    t=brawl_table
    send=_texas_command_service(t)
    send("brawl-1",f"/德州扑克 {'乱斗' if mode=='brawl' else '赌命'} 100")
    for invalid in ("0","-1","101","201","1.5","50 extra"):
        send("brawl-2",f"/加入 {invalid}")
        assert t.repo.find_user("brawl-2").balance == 1000
    assert "已加入" in send("brawl-2","/加入 50")
    assert t.repo.find_user("brawl-2").balance == 950
    assert "已加入" in send("brawl-3","/加入")
    assert t.repo.find_user("brawl-3").balance == 900
    send("brawl-2","/退出")
    assert t.repo.find_user("brawl-2").balance == 1000
    t.repo.abort_texas_holdem(t.repo.texas_holdem_summary(t.now).game_id, t.now)
    assert t.repo.find_user("brawl-3").balance == 1000


@pytest.mark.parametrize(("mode", "label"), [
    ("cash", "标准"), ("brawl", "乱斗 第1/20手"), ("deathmatch", "赌命 第1手"),
])
def test_public_cards_and_only_latest_all_in_appear_in_action_prompt(brawl_table, mode, label):
    t = brawl_table
    _brawl_start(t, count=4, mode=mode)
    title = f"【德州扑克｜{label}｜翻牌】"
    for _ in range(4):
        _brawl_act(t, "call" if t.repo.texas_holdem_summary(t.now).to_call else "check")
    summary = t.repo.texas_holdem_summary(t.now)
    assert summary.state == "flop" and len(summary.board) == 3
    board_line = "公共牌：" + " ".join(summary.board)
    first = _brawl_current(t)
    command = _texas_command_service(t)
    assert board_line in command(first.platform_id, "/当前游戏")
    reply = command(first.platform_id, "/全下")
    first_line = f"{first.seat_number}号 {first.display_name} 已全下。"
    assert reply.splitlines()[:3] == [title, board_line, first_line]

    second = _brawl_current(t)
    reply = command(second.platform_id, "/跟注")
    second_line = f"{second.seat_number}号 {second.display_name} 已全下。"
    assert reply.splitlines()[1:4] == [title, board_line, second_line]
    assert first_line not in reply and reply.count("已全下。") == 1

    third = _brawl_current(t)
    reply = command(third.platform_id, "/弃牌")
    assert "已全下。" not in reply
    assert board_line in reply
    assert "【轮到行动：" in reply


def test_new_brawl_short_all_in_does_not_reopen_raise_rights():
    state=BettingRound(players=(BettingPlayer(1,100,20),BettingPlayer(2,5,20),BettingPlayer(3,100,20)),
        current_bet=20,last_full_raise=10,current_seat=2,acted_seats=frozenset({1}),raise_open_seats=frozenset({2,3}))
    result=apply_betting_action(state,2,"all_in",minimum_raise_increment=10)
    assert result.state.current_bet==25 and 1 not in result.state.raise_open_seats
    with pytest.raises(TexasHoldemRuleError,match="raise_too_small"):
        apply_betting_action(state,2,"raise",25,minimum_raise_increment=10)


@pytest.mark.parametrize("fixture_name", ["brawl_table", "postgres_brawl_table"])
def test_mixed_buy_in_withdrawal_and_void_use_each_players_own_basis(request, fixture_name):
    t = request.getfixturevalue(fixture_name)
    created = t.repo.start_texas_holdem_signup("brawl-1", 100, t.now, mode="brawl")
    for number, amount in ((2, 50), (3, 30)):
        assert t.repo.join_texas_holdem(f"brawl-{number}", t.now, buy_in=amount).status == "joined"
    t.repo.start_texas_holdem_hand("brawl-1", t.now)
    user = t.repo.find_user("brawl-2")
    _, rows = _brawl_rows(t, created.game_id)
    player = next(p for p in rows if p.user_id == user.id)
    refund = max(0, player.stack - 25)
    t.repo.leave_texas_holdem("brawl-2", t.now)
    assert t.repo.find_user("brawl-2").balance == 950 + refund
    assert t.repo.abort_texas_holdem(created.game_id, t.now)
    assert all(t.repo.find_user(f"brawl-{i}").balance == 1000 for i in (1, 2, 3))
    assert not t.repo.abort_texas_holdem(created.game_id, t.now)


def test_pre_upgrade_brawl_keeps_its_percentage_blinds_and_same_buy_in(brawl_table):
    t = brawl_table
    created = t.repo.start_texas_holdem_signup("brawl-1", 50, t.now, mode="brawl")
    with t.factory.begin() as session:
        session.get(TexasHoldemGameRecord, created.game_id).brawl_rules_version = 0
    assert t.repo.join_texas_holdem("brawl-2", t.now, buy_in=25).status == "invalid_buy_in"
    assert t.repo.join_texas_holdem("brawl-2", t.now).status == "joined"
    t.repo.start_texas_holdem_hand("brawl-1", t.now)
    _brawl_deliver(t)
    summary = t.repo.texas_holdem_summary(t.now)
    assert (summary.small_blind, summary.big_blind) == (3, 5)
    assert _brawl_act(t, "raise", 6).status == "acted"
