"""Exercise public-card blackjack through real commands and real wallet writes."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import os
from threading import Barrier
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, create_mock_engine, select, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.orm.attributes import flag_modified

from dzmm_bot.core import blackjack_v3_repository as bj
from dzmm_bot.core.commands import GroupCommandHandler
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import (Base, BalanceTransactionRecord, BlackjackGameRecord,
    BlackjackHandRecord, CommandDefinitionRecord, CommandReplyTemplateRecord, OutboundRecord, UserRecord)
from dzmm_bot.core.service import CoreService
from dzmm_bot.core.texas_holdem import Card, build_deck
from dzmm_bot.runtime.contracts import InboundMessage

NOW = datetime(2026, 12, 14, 12, tzinfo=ZoneInfo("Asia/Shanghai"))


@pytest.fixture(scope="module")
def postgres_database():
    schema = "bj3_" + uuid4().hex
    url = os.getenv("MISTREALM_TEST_DATABASE_URL")
    if not url:
        pytest.fail("isolated MISTREALM_TEST_DATABASE_URL is required")
    engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    statements = []
    mock = create_mock_engine("postgresql+psycopg://", lambda sql, *a, **k: statements.append(str(sql.compile(dialect=engine.dialect))))
    Base.metadata.create_all(mock, checkfirst=False)
    with engine.begin() as conn:
        conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        conn.exec_driver_sql(";\n".join(statements))
    try:
        yield engine
    finally:
        with engine.begin() as conn:
            conn.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        engine.dispose()


@pytest.fixture(params=["sqlite", "postgres"])
def table(request):
    pg = request.param == "postgres"
    engine = request.getfixturevalue("postgres_database") if pg else create_engine("sqlite+pysqlite:///:memory:")
    if pg:
        names = ",".join(engine.dialect.identifier_preparer.quote(t.name) for t in Base.metadata.tables.values())
        with engine.begin() as conn:
            conn.exec_driver_sql(f"TRUNCATE {names} RESTART IDENTITY CASCADE")
    else:
        Base.metadata.create_all(engine)
    try:
        factory = sessionmaker(engine, expire_on_commit=False)
        repo = CoreRepository(factory)
        repo.ensure_command_definitions()
        # Legacy funding/concurrency regressions keep their original configured cap.
        repo.set_blackjack_settings({**repo.get_blackjack_settings(), "maximum_buy_in": 99999})
        group = repo.bootstrap_primary_group("https://www.aikda.com/chat?c=bj3-fixture", NOW)
        for name in ("dealer", "p1", "p2", "p3", "p4", "p5", "p6"):
            repo.create_user(name, name, NOW, 5000)
        yield repo, factory, group
    finally:
        if not pg:
            engine.dispose()


def send(table, who, content, at=0, message_id=None):
    repo, factory, group = table
    # Earlier V3 games retain their fixed stakes and timing snapshot after an
    # upgrade. These regression cases recreate that already-open legacy state.
    parts = content.split()
    legacy_open = len(parts) == 3 and parts[0] == "/21点"
    if legacy_open:
        content = f"/21点 {parts[2]}"
    accepted = CoreService(repo, GroupCommandHandler(repo)).receive_inbound(InboundMessage(
        message_id or uuid4().hex, who, content, NOW + timedelta(seconds=at), chatroom_id=group.chatroom_id))
    if legacy_open and accepted.inserted:
        with factory.begin() as session:
            row = session.scalar(select(BlackjackGameRecord).where(BlackjackGameRecord.state == "signup"))
            if row and row.runtime.get("variable_stakes"):
                row.runtime.pop("maximum_splits", None)
                row.stake = int(parts[1])
                row.runtime["variable_stakes"] = False
                row.runtime["rules"].update(predeal_seconds=15, betting_seconds=30)
                flag_modified(row, "runtime")
    with factory() as session:
        return "\n".join(session.scalars(select(OutboundRecord.text).where(
            OutboundRecord.inbound_message_id == accepted.message_id).order_by(OutboundRecord.reply_index)))


def game(table):
    with table[1]() as session:
        return session.scalar(select(BlackjackGameRecord).order_by(BlackjackGameRecord.created_at.desc()))


def balances(table):
    with table[1]() as session:
        return dict(session.execute(select(UserRecord.platform_id, UserRecord.balance)).all())


def rig(monkeypatch, *draws):
    cards = [Card(suit, rank) for suit, rank in draws]
    assert len(set(cards)) == len(cards)
    other = [c for c in build_deck() if c not in cards]
    class Shuffle:
        def shuffle(self, deck):
            deck[:] = [*other, *reversed(cards)]
    monkeypatch.setattr(bj, "SystemRandom", Shuffle)


def start(table, players=1, guarantee=1000):
    assert "报名" in send(table, "dealer", f"/21点 20 {guarantee}")
    for i in range(1, players + 1):
        assert "入座" in send(table, f"p{i}", "/加入", i)
    assert "外围开放" in send(table, "dealer", "/开始", 10)


def first(table):
    table[0].run_blackjack_jobs(NOW + timedelta(seconds=25), table[2].id)


def close(table):
    table[0].run_blackjack_jobs(NOW + timedelta(seconds=55), table[2].id)


def conserved(table):
    g = game(table)
    with table[1]() as session:
        rows = list(session.scalars(select(BalanceTransactionRecord).where(
            BalanceTransactionRecord.memo.startswith(f"bj3:{g.id}:"))))
    assert sum(r.amount for r in rows) == -g.rake_amount
    a = g.runtime["audit"]
    assert a["verified"] and a["payout"] + a["refunded"] + a["rake"] == a["total"]
    assert g.state in {"finished", "cancelled"}


def test_timed_window_repeat_bets_multiple_targets_and_no_queued_actions(table, monkeypatch):
    rig(monkeypatch, ("spades", 10), ("hearts", 8), ("clubs", 7))
    start(table, players=2)
    assert "下注中" in send(table, "p1", "/停牌", 11)
    assert "+10" in send(table, "p3", "/边注 闲家1 10", 15)
    first(table)
    g = game(table)
    assert len(g.dealer_cards) == 1 and all(len(h["cards"]) == 1 for h in g.runtime["hands"])
    assert "下注中" in send(table, "p1", "/要牌", 26)
    assert "下注中" in send(table, "p1", "/加倍", 27)
    assert "+20" in send(table, "p3", "/边注 闲家1 20", 28, "repeat")
    send(table, "p3", "/边注 闲家1 20", 28, "repeat")
    assert "累计 50" in send(table, "p3", "/边注 闲家1 20", 29)
    assert "+10" in send(table, "p3", "/边注 闲家2 10", 30)
    assert len(game(table).runtime["bets"]) == 4
    table[0].run_blackjack_jobs(NOW + timedelta(seconds=45), table[2].id)
    table[0].run_blackjack_jobs(NOW + timedelta(seconds=46), table[2].id)
    with table[1]() as session:
        assert session.scalar(select(func.count()).select_from(OutboundRecord).where(
            OutboundRecord.text.startswith("【外围最后10秒】"))) == 1
    before = balances(table)
    assert "已到时" in send(table, "p4", "/边注 闲家1 10", 55)
    assert balances(table) == before
    assert game(table).runtime["phase"] == "players"
    assert all(len(h["cards"]) == 1 for h in game(table).runtime["hands"])
    send(table, "p1", "/停牌", 56)
    send(table, "p2", "/停牌", 57)
    result = send(table, "dealer", "/停牌", 58)
    assert "流水校验" in result
    assert "p3：投入 60" in result
    conserved(table)


def test_first_card_double_and_dealer_can_stand_below_seventeen(table, monkeypatch):
    rig(monkeypatch, ("spades", 10), ("hearts", 10), ("clubs", 7))
    start(table)
    first(table)
    send(table, "p2", "/边注 闲家1 20", 30)
    close(table)
    text = send(table, "p1", "/加倍", 56)
    assert "加倍至 40" in text and "轮到庄家" in text
    g = game(table)
    assert len(g.runtime["hands"][0]["cards"]) == 2
    result = send(table, "dealer", "/停牌", 57, "settle-once")
    assert "流水校验" in result
    assert balances(table)["p1"] == 5035
    assert balances(table)["p2"] == 5018
    assert balances(table)["dealer"] == 4940
    send(table, "dealer", "/停牌", 58, "settle-once")
    assert balances(table)["p1"] == 5035
    conserved(table)


def test_all_bust_immediately_settles_dealer_win_and_side_bet_loss(table, monkeypatch):
    rig(monkeypatch, ("spades", 10), ("hearts", 10), ("clubs", 10),
        ("hearts", 5), ("diamonds", 10), ("clubs", 5))
    start(table)
    first(table)
    send(table, "p2", "/边注 闲家1 20", 30)
    close(table)
    send(table, "p1", "/要牌", 56)
    result = send(table, "p1", "/要牌", 57, 'last-bust')
    assert "庄家自动获胜" in result and "流水校验" in result
    assert game(table).state == "finished"
    assert len(game(table).dealer_cards) == 1
    assert balances(table)['dealer'] == 5035
    assert balances(table)['p1'] == balances(table)['p2'] == 4980
    assert game(table).runtime["hands"][0]["result"] == "loss"
    previous = balances(table)
    send(table, 'p1', '/要牌', 57, 'last-bust')
    table[0].run_blackjack_jobs(NOW + timedelta(seconds=200), table[2].id)
    assert balances(table) == previous
    conserved(table)


def test_player_twenty_one_keeps_turn_and_can_split_any_two_cards(table, monkeypatch):
    rig(monkeypatch, ('spades', 9), ('hearts', 14), ('clubs', 10))
    send(table, 'dealer', '/21点 1000')
    send(table, 'p1', '/加入 20', 1)
    send(table, 'dealer', '/开始', 2)
    table[0].run_blackjack_jobs(NOW + timedelta(seconds=62), table[2].id)
    table[0].run_blackjack_jobs(NOW + timedelta(seconds=122), table[2].id)
    reply = send(table, 'p1', '/要牌', 123)
    assert '21点自动停牌' not in reply
    assert game(table).runtime['phase'] == 'players'
    assert game(table).runtime['hands'][0]['state'] == 'active'
    assert '分牌 +20' in send(table, 'p1', '/分牌', 124)
    assert len(game(table).runtime['hands']) == 2
    send(table, 'p1', '/停牌', 125)
    send(table, 'p1', '/停牌', 126)
    send(table, 'dealer', '/停牌', 127)
    conserved(table)


def test_busted_hand_does_not_end_other_seats_and_mixed_double_bust_still_pushes(table, monkeypatch):
    rig(monkeypatch, ('spades', 10), ('hearts', 10), ('clubs', 7),
        ('diamonds', 10), ('hearts', 5), ('clubs', 10), ('clubs', 5))
    start(table, players=2)
    first(table)
    close(table)
    send(table, 'p1', '/要牌', 56)
    send(table, 'p1', '/要牌', 57)
    assert game(table).runtime['phase'] == 'players' and game(table).current_seat == 2
    send(table, 'p2', '/停牌', 58)
    send(table, 'dealer', '/要牌', 59)
    send(table, 'dealer', '/要牌', 60)
    results = [h['result'] for h in game(table).runtime['hands']]
    assert results == ['push', 'win']
    assert balances(table)['p1'] == 5000 and balances(table)['p2'] == 5018
    conserved(table)


def test_all_split_hands_must_bust_before_automatic_settlement(table, monkeypatch):
    rig(monkeypatch, ('spades', 9), ('hearts', 10), ('clubs', 8),
        ('diamonds', 10), ('hearts', 5), ('spades', 10), ('clubs', 5))
    send(table, 'dealer', '/21点 1000')
    send(table, 'p1', '/加入 20', 1)
    send(table, 'p2', '/边注 闲家1 10', 3)  # Signup rejects side bets.
    send(table, 'dealer', '/开始', 4)
    send(table, 'p2', '/边注 闲家1 10', 5)
    table[0].run_blackjack_jobs(NOW + timedelta(seconds=64), table[2].id)
    table[0].run_blackjack_jobs(NOW + timedelta(seconds=124), table[2].id)
    send(table, 'p1', '/要牌', 125)
    send(table, 'p1', '/分牌', 126)
    send(table, 'p1', '/要牌', 127)
    send(table, 'p1', '/要牌', 128)
    assert game(table).state == 'playing'
    send(table, 'p1', '/要牌', 129)
    result = send(table, 'p1', '/要牌', 130)
    assert '庄家自动获胜' in result
    assert len(game(table).dealer_cards) == 1
    assert all(h['result'] == 'loss' for h in game(table).runtime['hands'])
    assert game(table).runtime['bets'][0]['result'] == 'loss'
    conserved(table)


def test_three_splits_four_hands_all_doubled_and_side_bet_keeps_original_a(table, monkeypatch):
    rig(monkeypatch, ("spades", 9), ("spades", 8), ("hearts", 8),
        ("clubs", 8), ("diamonds", 8), ("spades", 2), ("hearts", 2), ("clubs", 2), ("diamonds", 2))
    start(table)
    first(table)
    send(table, "p2", "/边注 闲家1 20", 30)
    close(table)
    for at in (56, 58, 60):
        send(table, "p1", "/要牌", at)
        assert "分牌 +20" in send(table, "p1", "/分牌", at + 1)
    assert "已分牌3次" in send(table, "p1", "/分牌", 62)
    assert "已封盘" in send(table, "p2", "/边注 闲家1 20", 62)
    for at in range(63, 67):
        send(table, "p1", "/加倍", at)
    g = game(table)
    assert len(g.runtime["hands"]) == 4
    assert sum(h["amount"] for h in g.runtime["hands"]) == 160
    assert g.runtime["phase"] == "dealer"
    send(table, "dealer", "/停牌", 68)
    assert balances(table)["p1"] == 5140
    assert balances(table)["p2"] == 5018
    assert game(table).runtime["bets"][0]["result"] == "win"
    conserved(table)


def test_observer_multiple_targets_net_before_rake(table, monkeypatch):
    rig(monkeypatch, ("spades", 7), ("hearts", 10), ("clubs", 6))
    start(table, players=2)
    first(table)
    for at, target, amount in ((26, 1, 10), (27, 1, 20), (28, 2, 20)):
        send(table, "p3", f"/边注 闲家{target} {amount}", at)
    close(table)
    send(table, "p1", "/停牌", 56)
    send(table, "p2", "/停牌", 57)
    send(table, "dealer", "/停牌", 58)
    assert balances(table)["p3"] == 5009
    assert game(table).rake_amount == 3
    conserved(table)


def test_signup_refunds_rejoin_and_observer_stakes_are_audited(table, monkeypatch):
    rig(monkeypatch, ("spades", 7), ("hearts", 10))
    send(table, "dealer", "/21点 20 1000")
    send(table, "p1", "/加入", 1)
    for at in (2, 4):
        send(table, "p2", "/加入", at)
        send(table, "p2", "/退出", at+1)
    send(table, "dealer", "/开始", 10)
    first(table)
    send(table, "p2", "/边注 闲家1 10", 30)
    close(table)
    send(table, "p1", "/停牌", 56)
    text = send(table, "dealer", "/停牌", 57)
    assert "已退款 40" in text
    assert balances(table)["p2"] == 5009
    conserved(table)


def test_missing_stake_stays_pending_without_payout_then_recovers(table, monkeypatch):
    rig(monkeypatch, ("spades", 7), ("hearts", 10))
    start(table)
    first(table)
    close(table)
    send(table, "p1", "/停牌", 56)
    g = game(table)
    with table[1].begin() as session:
        row = session.scalar(select(BalanceTransactionRecord).where(
            BalanceTransactionRecord.memo.startswith(f"bj3:{g.id}:"), BalanceTransactionRecord.amount == -20))
        saved = {c.name: getattr(row, c.name) for c in row.__table__.columns}
        session.delete(row)
    before = balances(table)
    assert "资金校验异常" in send(table, "dealer", "/停牌", 57)
    assert balances(table) == before
    assert game(table).runtime["phase"] == "settlement"
    assert game(table).dealer_cards == g.dealer_cards
    with table[1].begin() as session:
        session.add(BalanceTransactionRecord(**saved))
    table[0].run_blackjack_jobs(NOW+timedelta(seconds=117), table[2].id)
    conserved(table)
    after = balances(table)
    table[0].run_blackjack_jobs(NOW+timedelta(seconds=180), table[2].id)
    assert balances(table) == after


def test_corrupt_payout_rolls_back_all_recipients(table, monkeypatch):
    rig(monkeypatch, ("spades", 7), ("hearts", 10))
    start(table)
    first(table)
    close(table)
    send(table, "p1", "/停牌", 56)
    repo = table[0]
    original = repo._apply_balance_change
    def broken(user, amount, source, now, **kwargs):
        return original(user, amount+1 if source == bj.PAYOUT_SOURCE else amount, source, now, **kwargs)
    monkeypatch.setattr(repo, "_apply_balance_change", broken)
    before = balances(table)
    assert "资金校验异常" in send(table, "dealer", "/停牌", 57)
    assert balances(table) == before
    monkeypatch.setattr(repo, "_apply_balance_change", original)
    repo.run_blackjack_jobs(NOW+timedelta(seconds=117), table[2].id)
    conserved(table)


def test_admin_void_refunds_all_bets_and_preserves_public_history(table, monkeypatch):
    rig(monkeypatch, ("spades", 7), ("hearts", 8), ("clubs", 8))
    start(table)
    first(table)
    send(table, "p2", "/边注 闲家1 20", 30)
    send(table, "p2", "/边注 闲家1 10", 31)
    close(table)
    send(table, "p1", "/要牌", 56)
    send(table, "p1", "/分牌", 57)
    g = game(table)
    assert table[0].void_blackjack_hand(str(g.id), 1, NOW+timedelta(seconds=58), end=True)["ok"]
    assert all(v == 5000 for v in balances(table).values())
    with pytest.raises(ValueError):
        table[0].void_blackjack_hand(str(g.id), 1, NOW+timedelta(seconds=59), end=True)
    item = table[0].blackjack_admin(game_id=str(g.id))["items"][0]
    assert len(item["public_hands"]) == 2 and len(item["side_bets"]) == 2
    assert item["audit"]["verified"] and "deck" not in item
    conserved(table)


def test_settings_snapshot_timeouts_and_retired_bill(table, monkeypatch):
    rig(monkeypatch, ("spades", 7), ("hearts", 10))
    start(table)
    rules = table[0].get_blackjack_settings()
    table[0].set_blackjack_settings({**rules, "enabled": False, "action_seconds": 30})
    first(table)
    close(table)
    assert game(table).deadline == NOW+timedelta(seconds=175)
    table[0].run_blackjack_jobs(NOW+timedelta(seconds=175), table[2].id)
    assert game(table).runtime["phase"] == "dealer"
    table[0].run_blackjack_jobs(NOW+timedelta(seconds=295), table[2].id)
    assert len(game(table).dealer_cards) == 1
    conserved(table)
    with table[1]() as session:
        assert session.get(CommandDefinitionRecord, "/21点账单") is None
    help_text = send(table, "p1", "/帮助 21点", 300)
    assert "/分牌" in help_text and "/边注" in help_text
    assert "/保险" not in help_text and "/21点账单" not in help_text


def test_postgres_concurrent_side_bets_cannot_overcommit(table):
    if table[1].kw["bind"].dialect.name != "postgresql":
        return
    start(table, guarantee=60)
    barrier = Barrier(2)
    def bet(who):
        barrier.wait(timeout=10)
        return CoreRepository(table[1]).blackjack_command("/边注", who, NOW+timedelta(seconds=15), table[2].id, seat=1, amount=30)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(bet, ("p2", "p3")))
    assert sum("+30" in result for result in results) == 1
    assert len(game(table).runtime["bets"]) == 1
    assert sum(5000 - balances(table)[p] for p in ("p2", "p3")) == 30


@pytest.mark.parametrize("recovered_at", [40, 100])
def test_restart_before_first_deal_keeps_original_betting_deadline(table, monkeypatch, recovered_at):
    rig(monkeypatch, ("spades", 7), ("hearts", 10))
    start(table)
    repo = CoreRepository(table[1])
    repo.run_blackjack_jobs(NOW + timedelta(seconds=recovered_at), table[2].id)
    g = game(table)
    assert len(g.dealer_cards) == 1 and len(g.runtime["hands"][0]["cards"]) == 1
    if recovered_at < 55:
        assert g.runtime["phase"] == "betting"
        assert g.deadline == NOW + timedelta(seconds=55)
        assert "+10" in send(table, "p2", "/边注 闲家1 10", 41)
        repo.run_blackjack_jobs(NOW + timedelta(seconds=55), table[2].id)
    else:
        assert g.runtime["phase"] == "players"
        before = balances(table)
        assert "已封盘" in send(table, "p2", "/边注 闲家1 10", 101)
        assert balances(table) == before
        with table[1]() as session:
            assert not any("外围最后" in text for text in session.scalars(select(OutboundRecord.text)))
    before = game(table)
    CoreRepository(table[1]).run_blackjack_jobs(NOW + timedelta(seconds=max(56, recovered_at + 2)), table[2].id)
    after = game(table)
    assert after.runtime["phase"] == "players"
    assert after.deadline == before.deadline
    assert after.deck == before.deck and after.dealer_cards == before.dealer_cards
