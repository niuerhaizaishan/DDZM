from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import os
from threading import Barrier
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from dzmm_bot.core import blackjack_repository
from dzmm_bot.core.commands import GroupCommandHandler
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import (
    BalanceTransactionRecord,
    Base,
    BlackjackGameRecord,
    BlackjackWagerRecord,
    OutboundRecord,
    UserRecord,
)
from dzmm_bot.core.service import CoreService
from dzmm_bot.core.texas_holdem import Card, build_deck
from dzmm_bot.runtime.contracts import InboundMessage


class LegacyBlackjackHandler(GroupCommandHandler):
    """Start old persisted fixtures with their original creation protocol."""
    def _blackjack_command(self, message, command, content, now, group_chat_id, **kwargs):
        parts = content.split()
        if command == "/21点" and len(parts) == 3:
            return self._repository.open_blackjack(message.sender_platform_id, int(parts[1]), int(parts[2]), now, group_chat_id)
        return super()._blackjack_command(message, command, content, now, group_chat_id, **kwargs)


NOW = datetime(2026, 12, 5, 12, tzinfo=ZoneInfo("Asia/Shanghai"))
PLAYERS = ("dealer", "one", "two", "three", "win", "loss", "push", "extra")


@pytest.fixture
def table(request):
    dialect = getattr(request, "param", "sqlite")
    schema = f"test_blackjack_{uuid4().hex}"
    if dialect == "postgres":
        url = os.getenv("MISTREALM_TEST_DATABASE_URL")
        if not url:
            pytest.skip("requires disposable PostgreSQL MISTREALM_TEST_DATABASE_URL")
        engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
        with engine.begin() as conn:
            conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    else:
        engine = create_engine("sqlite+pysqlite:///:memory:")
    try:
        Base.metadata.create_all(engine)
        factory = sessionmaker(engine, expire_on_commit=False)
        repository = CoreRepository(factory)
        # These cases preserve the pre-upgrade one-hand rules, including live side bets.
        repository.open_blackjack = blackjack_repository.BlackjackRepositoryMixin.open_blackjack.__get__(repository)
        repository.ensure_command_definitions()
        group = repository.bootstrap_primary_group("https://www.aikda.com/chat?c=blackjack-test", NOW)
        for player in PLAYERS:
            repository.create_user(player, player, NOW, 300)
        yield repository, factory, group
    finally:
        if dialect == "postgres":
            with engine.begin() as conn:
                conn.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        engine.dispose()


def _send(repository, factory, group, player, command, at, *, message_id=None):
    service = CoreService(repository, LegacyBlackjackHandler(repository))
    accepted = service.receive_inbound(InboundMessage(
        message_id or uuid4().hex, player, command, NOW + timedelta(seconds=at),
        chatroom_id=group.chatroom_id,
    ))
    with factory() as session:
        replies = session.scalars(
            select(OutboundRecord.text).where(OutboundRecord.inbound_message_id == accepted.message_id)
            .order_by(OutboundRecord.reply_index)
        )
        return accepted.inserted, "\n".join(replies)


def _balances(factory):
    with factory() as session:
        return dict(session.execute(select(UserRecord.platform_id, UserRecord.balance)).all())


def _rig_deck(monkeypatch, drawn):
    leftovers = [card for card in build_deck() if card not in drawn]

    class FixedShuffle:
        def shuffle(self, deck):
            deck[:] = [*leftovers, *reversed(drawn)]

    monkeypatch.setattr(blackjack_repository, "SystemRandom", FixedShuffle)


@pytest.mark.parametrize("table", ["sqlite", "postgres"], indirect=True)
def test_blackjack_group_commands_win_loss_push_and_persisted_turns(table, monkeypatch):
    repository, factory, group = table
    _rig_deck(monkeypatch, [
        Card("spades", 10),
        Card("hearts", 10), Card("clubs", 13),
        Card("hearts", 11), Card("diamonds", 8),
        Card("spades", 9), Card("diamonds", 10),
        Card("diamonds", 7), Card("spades", 2),
    ])

    def send(player, command, at, **kwargs):
        return _send(repository, factory, group, player, command, at, **kwargs)

    assert "保证金须至少" in send("dealer", "/21点 20 10", 0)[1]
    assert "报名中" in send("dealer", "/21点 20 120", 1, message_id="open")[1]
    assert send("dealer", "/21点 20 120", 2, message_id="open")[0] is False
    assert _balances(factory)["dealer"] == 180
    assert "已有" in send("extra", "/21点 20 120", 2)[1]
    for index, player in enumerate(("one", "two", "three"), 1):
        assert f"闲家{index} 底注" in send(player, "/加入", index + 2)[1]
    assert "只有庄家" in send("one", "/开始", 6)[1]
    assert "边注开放" in send("dealer", "/开始", 7)[1]
    with factory() as session:
        game = session.scalar(select(BlackjackGameRecord))
        assert game.deck == []
        assert game.dealer_cards == []

    assert "请选择" in send("extra", "/边注 闲家5 20", 8)[1]
    assert "可选本局" in send("extra", "/边注 庄家 20", 8)[1]
    assert "庄家和闲家" in send("dealer", "/边注 闲家1 20", 9)[1]
    assert "庄家和闲家" in send("one", "/边注 闲家2 20", 9)[1]
    for index, player in enumerate(("win", "loss", "push"), 1):
        assert f"边注 闲家{index}" in send(player, f"/边注 闲家{index} 20", 10 + index)[1]
    assert "限下一笔" in send("win", "/边注 闲家2 20", 14)[1]
    assert "剩余可承保 0" in send("extra", "/边注 闲家2 20", 15)[1]
    assert "待结算" in repository.blackjack_bill("win", group.id)

    # The normal scheduler deals only after betting has closed.
    repository.run_daily_jobs(NOW + timedelta(seconds=52))
    reopened = CoreRepository(factory)
    status = _send(reopened, factory, group, "win", "/当前游戏", 53)[1]
    assert "庄家 dealer ♠️10（10 点）" in status
    assert "轮到闲家1" in status
    assert "请等轮到" in send("dealer", "/要牌", 54)[1]
    assert "发牌前开放" in send("extra", "/边注 闲家2 20", 54)[1]
    assert "强制作废" in send("dealer", "/结束游戏", 55)[1]
    for index, player in enumerate(("one", "two", "three"), 1):
        text = send(player, "/停牌", 55 + index)[1]
        assert ("轮到庄家" if index == 3 else f"轮到闲家{index + 1}") in text
    assert "低于 17 点" in send("dealer", "/停牌", 59)[1]
    assert "17 点" in send("dealer", "/要牌", 60)[1]
    assert "19 点" in send("dealer", "/要牌", 61)[1]
    settled = send("dealer", "/停牌", 62, message_id="settle")[1]
    assert "21 点结算" in settled
    assert "闲家1 one" in settled and "胜（净额 +18" in settled
    assert "闲家2 two" in settled and "负（净额 -20" in settled
    assert "闲家3 three" in settled and "和（净额 +0" in settled
    assert send("dealer", "/停牌", 63, message_id="settle")[0] is False

    assert _balances(factory) == dict(zip(PLAYERS, (300, 318, 280, 300, 318, 280, 300, 300)))
    assert "到账 38" in repository.blackjack_bill("win", group.id)
    assert "到账 0" in repository.blackjack_bill("loss", group.id)
    assert "到账 20" in repository.blackjack_bill("push", group.id)
    with factory() as session:
        game = session.scalar(select(BlackjackGameRecord))
        assert game.state == "finished"
        assert session.scalar(select(func.sum(BalanceTransactionRecord.amount)).where(
            BalanceTransactionRecord.source.like("blackjack_%"),
        )) == -4


def test_blackjack_timeouts_and_both_bust_outcome(table, monkeypatch):
    repository, factory, group = table
    _rig_deck(monkeypatch, [
        Card("spades", 10),
        Card("hearts", 10), Card("clubs", 13),
        Card("hearts", 11), Card("diamonds", 8),
        Card("diamonds", 7),
        Card("spades", 6), Card("spades", 11),
    ])

    def send(player, command, at):
        return _send(repository, factory, group, player, command, at)[1]

    send("dealer", "/21点 10 50", 0)
    send("one", "/加入", 1)
    send("two", "/加入", 2)
    assert "已退出" in send("one", "/退出", 3)
    assert "闲家2 底注" in send("one", "/加入", 4)
    send("dealer", "/开始", 5)
    send("win", "/边注 闲家1 10", 6)
    send("loss", "/边注 闲家2 10", 7)
    assert "上一阶段已到时" in send("extra", "/边注 闲家1 10", 50)
    assert "轮到闲家1 two" in send("extra", "/当前游戏", 51)
    assert "轮到闲家2 one" in send("two", "/要牌", 52)
    # Seat 1 drew a 7 from 20, seat 2 times out and holds 19; dealer draws to 27.
    repository.run_blackjack_jobs(NOW + timedelta(seconds=172), group.id)
    assert "轮到庄家" in send("extra", "/当前游戏", 173)
    repository.run_blackjack_jobs(NOW + timedelta(seconds=292), group.id)
    repository.run_blackjack_jobs(NOW + timedelta(seconds=293), group.id)
    assert _balances(factory) == dict(zip(PLAYERS, (300, 309, 290, 300, 290, 309, 300, 300)))
    with factory() as session:
        notices = list(session.scalars(select(OutboundRecord.text).where(
            OutboundRecord.inbound_message_id.is_(None),
        )))
    assert sum("21 点结算" in notice for notice in notices) == 1


@pytest.mark.parametrize("table", ["postgres"], indirect=True)
def test_blackjack_concurrent_bets_cannot_overcommit_and_void_refunds_once(table, monkeypatch):
    repository, factory, group = table
    repository.open_blackjack("dealer", 20, 40, NOW, group.id)
    repository.blackjack_command("/加入", "one", NOW, group.id)
    repository.blackjack_command("/开始", "dealer", NOW, group.id)
    ready = Barrier(2)

    def place(player):
        ready.wait(timeout=10)
        return CoreRepository(factory).blackjack_command(
            "/边注", player, NOW, group.id, seat=1, amount=20,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        replies = list(executor.map(place, ("win", "loss")))
    assert sum("已确认" in reply for reply in replies) == 1
    assert sum("剩余可承保 0" in reply for reply in replies) == 1
    with factory() as session:
        game_id = session.scalar(select(BlackjackGameRecord.id))
        assert session.scalar(select(func.sum(BlackjackWagerRecord.amount))) == 40
    assert not repository.force_end_gameplay("blackjack", uuid4(), NOW, group.id)
    locked_balances = _balances(factory)
    refund = repository._apply_balance_change

    def fail_after_refund(*args, **kwargs):
        refund(*args, **kwargs)
        raise RuntimeError("test payout failure")

    with monkeypatch.context() as patch:
        patch.setattr(repository, "_apply_balance_change", fail_after_refund)
        with pytest.raises(RuntimeError, match="test payout failure"):
            repository.force_end_gameplay("blackjack", game_id, NOW, group.id)
    assert _balances(factory) == locked_balances
    assert repository.force_end_gameplay("blackjack", game_id, NOW, group.id)
    assert not repository.force_end_gameplay("blackjack", game_id, NOW, group.id)
    assert _balances(factory) == dict.fromkeys(PLAYERS, 300)


def test_blackjack_and_texas_cannot_open_in_the_same_group(table):
    repository, factory, group = table
    repository.upsert_direct_chats([("one", "direct-one")], NOW)
    assert "报名中" in _send(repository, factory, group, "dealer", "/21点 20 120", 0)[1]
    result = repository.start_texas_holdem_signup("one", 20, NOW, group_chat_id=group.id)
    assert result.status == "multiplayer_active"
    with factory() as session:
        game_id = session.scalar(select(BlackjackGameRecord.id))
    assert repository.force_end_gameplay("blackjack", game_id, NOW, group.id)
    assert repository.start_texas_holdem_signup("one", 20, NOW, group_chat_id=group.id).status == "created"
    assert "已有游戏或活动" in _send(repository, factory, group, "dealer", "/21点 20 120", 1)[1]


def test_blackjack_and_texas_help_are_available(table):
    repository, factory, group = table
    help21 = _send(repository, factory, group, "one", "/帮助 21点", 0)[1]
    assert "【真人坐庄 21 点】" in help21
    assert "/21点 保证金" in help21 and "/分牌" in help21
    assert "/保险" not in help21 and "/21点账单" not in help21
    assert "/要牌" in help21 and "/停牌" in help21
    games = _send(repository, factory, group, "one", "/帮助 游戏", 1)[1]
    assert "/帮助 21点" in games
    poker = _send(repository, factory, group, "one", "/帮助 德州扑克", 2)[1]
    assert "/德州扑克 带入金额：创建 2 至 9 人标准模式\n/德州扑克 乱斗 [金额] [手数]：默认带入100、默认20手\n/德州扑克 赌命 [金额]：剩1人结束" in poker


@pytest.mark.parametrize("table", ["sqlite", "postgres"], indirect=True)
def test_blackjack_dealer_profit_rake_is_snapshotted_at_open(table, monkeypatch):
    repository, factory, group = table
    _rig_deck(monkeypatch, [Card("spades", 10), Card("hearts", 10), Card("clubs", 8), Card("diamonds", 10)])
    assert "报名中" in _send(repository, factory, group, "dealer", "/21点 20 120", 0)[1]
    settings = repository.get_club_game_economy_settings("blackjack")
    assert settings.rake_percent == 13
    repository.set_club_game_economy_settings("blackjack", coin_stakes=settings.coin_stakes, rake_percent=0)
    _send(repository, factory, group, "one", "/加入", 1)
    _send(repository, factory, group, "dealer", "/开始", 2)
    repository.run_daily_jobs(NOW + timedelta(seconds=48))
    _send(repository, factory, group, "one", "/停牌", 49)
    _send(repository, factory, group, "dealer", "/要牌", 50)
    result = _send(repository, factory, group, "dealer", "/停牌", 51)[1]
    assert "系统抽水：2 摸鱼币（13%）" in result
    assert _balances(factory)["dealer"] == 318
    assert _balances(factory)["one"] == 280
    with factory() as session:
        game = session.scalar(select(BlackjackGameRecord))
        assert game.rake_percent_snapshot == 13 and game.rake_amount == 2
        assert session.scalar(select(func.sum(BalanceTransactionRecord.amount)).where(
            BalanceTransactionRecord.source.like("blackjack_%"))) == -2


def test_legacy_table_rejects_new_operations_without_exception(table):
    repository,factory,group=table
    repository.open_blackjack("dealer",20,120,NOW,group.id)
    for command in ("/保险","/加倍","/投降","/继续","/补充保证金 20"):
        text=_send(repository,factory,group,"dealer",command,1)[1]
        assert "本局沿用升级前的旧规则" in text
    assert _balances(factory)["dealer"]==180
