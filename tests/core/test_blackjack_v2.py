from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import os
from threading import Barrier
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker

from dzmm_bot.core import blackjack_v2_repository as bj
from dzmm_bot.core.commands import GroupCommandHandler
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import Base, BlackjackGameRecord, BlackjackHandRecord, BalanceTransactionRecord, OutboundRecord, UserRecord
from dzmm_bot.core.service import CoreService
from dzmm_bot.core.texas_holdem import Card, build_deck
from dzmm_bot.runtime.contracts import InboundMessage
from tests.core.test_blackjack import LegacyBlackjackHandler

NOW = datetime(2026, 12, 10, 12, tzinfo=ZoneInfo("Asia/Shanghai"))


@pytest.fixture(params=["sqlite", "postgres"])
def table(request):
    schema = f"bj_v2_{uuid4().hex}"
    postgres = request.param == "postgres"
    if postgres:
        url = os.getenv("MISTREALM_TEST_DATABASE_URL")
        if not url:
            pytest.skip("requires isolated PostgreSQL")
        engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
        with engine.begin() as c:
            c.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    else:
        engine = create_engine("sqlite+pysqlite:///:memory:")
    try:
        Base.metadata.create_all(engine)
        factory = sessionmaker(engine, expire_on_commit=False)
        repo = CoreRepository(factory)
        # Exercise persisted V2 sessions independently of the new-game default.
        for method in ("open_blackjack", "get_blackjack_settings", "set_blackjack_settings"):
            setattr(repo, method, getattr(bj.BlackjackRepositoryMixin, method).__get__(repo))
        repo.ensure_command_definitions()
        group = repo.bootstrap_primary_group("https://www.aikda.com/chat?c=blackjack-v2-test", NOW)
        for name in ["dealer", *[f"p{i}" for i in range(1, 11)]]:
            repo.create_user(name, name, NOW, 1000)
        repo.upsert_direct_chats([("dealer", "bj-direct-dealer")], NOW)
        yield repo, factory, group
    finally:
        if postgres:
            with engine.begin() as c:
                c.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        engine.dispose()


def send(table, who, text, at=0, message_id=None, direct=False):
    repo, factory, group = table
    service = CoreService(repo, LegacyBlackjackHandler(repo))
    accepted = service.receive_inbound(InboundMessage(message_id or uuid4().hex, who, text, NOW+timedelta(seconds=at),
        chatroom_id="bj-direct-dealer" if direct else group.chatroom_id,
        source_type="direct" if direct else "group"))
    with factory() as s:
        return "\n".join(s.scalars(select(OutboundRecord.text).where(OutboundRecord.inbound_message_id == accepted.message_id)))


def rig(monkeypatch, *drawn):
    cards = [Card(suit, rank) for suit, rank in drawn]
    assert len(set(cards)) == len(cards)
    leftovers = [c for c in build_deck() if c not in cards]
    class Shuffle:
        def shuffle(self, deck):
            deck[:] = [*leftovers, *reversed(cards)]
    monkeypatch.setattr(bj, "SystemRandom", Shuffle)


def game(table):
    with table[1]() as s:
        return s.scalar(select(BlackjackGameRecord).order_by(BlackjackGameRecord.created_at.desc()))


def balances(table):
    with table[1]() as s:
        return dict(s.execute(select(UserRecord.platform_id, UserRecord.balance)).all())


def ack(table, at=4, failed=False):
    repo, factory, _ = table
    g = game(table)
    with factory() as s:
        h = s.get(BlackjackHandRecord, (g.id, g.runtime["number"]))
        o = s.get(OutboundRecord, h.private_outbound_id)
        key = o.delivery_key
    leased = repo.claim_outbound("bj-worker", NOW+timedelta(seconds=at), 30, required_delivery_key=key)
    while leased.id != o.id:
        assert leased.delivery_kind != "blackjack_card"
        assert repo.confirm_sent(leased.id, "bj-worker", leased.lease_token, "sent", NOW+timedelta(seconds=at))
        leased = repo.claim_outbound("bj-worker", NOW+timedelta(seconds=at), 30, required_delivery_key=key)
    if failed:
        assert repo.mark_outbound_failed(leased.id, "bj-worker", leased.lease_token, NOW+timedelta(seconds=at))
    else:
        assert repo.confirm_sent(leased.id, "bj-worker", leased.lease_token, "sent", NOW+timedelta(seconds=at))
    return leased


def start(table, monkeypatch, cards=None, players=1):
    if cards:
        rig(monkeypatch, *cards)
    assert "报名中" in send(table, "dealer", "/21点 20 320", 0)
    for i in range(1, players+1):
        assert "已入座" in send(table, f"p{i}", "/加入", i)
    assert "私聊" in send(table, "dealer", "/开始", players+1)
    ack(table, at=players+2)


def assert_conserved(table):
    g = game(table)
    with table[1]() as s:
        movement = s.scalar(select(func.sum(BalanceTransactionRecord.amount)).where(BalanceTransactionRecord.source.like("blackjack_%")))
    assert movement + g.rake_amount + (g.runtime["remaining"] if g.state == "playing" else 0) == 0


def test_multihand_fixed_seats_queue_and_ledger(table, monkeypatch):
    # Two players: p1 18 vs dealer 17, p2 19 wins; then p2 leaves after hand.
    start(table, monkeypatch, [("hearts",10),("clubs",10),("spades",10),
                              ("hearts",8),("clubs",9),("spades",7)], players=2)
    assert "候场" in send(table, "p3", "/加入", 6)
    assert balances(table)["p3"] == 1000
    assert "结束后离席" in send(table, "p1", "/退出", 7)
    assert "闲家行动" in send(table, "p1", "/停牌", 8)
    send(table, "p2", "/停牌", 9)
    text = send(table, "dealer", "/停牌", 10, message_id="settle")
    assert "流水校验" in text and "返还38" in text
    assert "手间等待" in text
    assert balances(table)["p1"] == 1018
    assert balances(table)["dealer"] == 680
    assert_conserved(table)
    send(table, "dealer", "/停牌", 11, message_id="settle")
    assert balances(table)["p1"] == 1018
    # Next hand keeps p2 number 2; candidate p3 takes freed number 1.
    rig(monkeypatch, ("hearts",10),("clubs",10),("spades",10),
                      ("hearts",8),("clubs",9),("spades",7))
    send(table, "dealer", "/继续", 12)
    g = game(table)
    assert sorted(p["seat"] for p in g.runtime["seats"]) == [1,2]
    assert next(p["seat"] for p in g.runtime["seats"] if p["user_id"] == str(iter_user(table, "p2")[0])) == 2
    ack(table, 13)
    send(table, "p3", "/投降", 14)
    send(table, "p2", "/加倍", 15)
    g = game(table)
    if g.runtime["phase"] == "dealer":
        send(table, "dealer", "/停牌", 16)
    assert "补充" in send(table, "dealer", "/补充保证金 100", 17)
    text = send(table, "dealer", "/结束游戏", 18)
    assert "整局结束" in text and "流水校验" in text
    assert_conserved(table)
    assert game(table).state == "finished"


def iter_user(table, name):
    with table[1]() as s:
        return s.scalars(select(UserRecord.id).where(UserRecord.platform_id == name)).all()


@pytest.mark.parametrize("dealer_natural,player_natural,insurance,net", [
    (True,False,True,0), (True,True,True,18), (True,True,False,0),
    (False,True,False,27), (False,True,True,18),
])
def test_naturals_and_insurance_combined_rake(table, monkeypatch, dealer_natural, player_natural, insurance, net):
    start(table, monkeypatch, [("hearts",14 if player_natural else 9), ("spades",14),
                              ("clubs",13 if player_natural else 8), ("diamonds",13 if dealer_natural else 9)])
    assert game(table).runtime["phase"] == "insurance"
    before = balances(table)
    if insurance:
        text = send(table, "p1", "/保险", 5)
        assert "已购买" in text
    else:
        table[0].run_blackjack_jobs(NOW+timedelta(seconds=35), table[2].id)
    assert game(table).runtime["phase"] == "between"
    assert balances(table)["p1"] == 1000+net
    assert_conserved(table)
    assert "已返还" in send(table, "dealer", "/结束游戏", 36)
    assert_conserved(table)


def test_delivery_gate_retry_expiry_privacy_and_resume(table, monkeypatch):
    rig(monkeypatch, ("hearts",10),("spades",6),("clubs",7),("diamonds",9))
    send(table,"dealer","/21点 20 200",0)
    send(table,"p1","/加入",1)
    text = send(table,"dealer","/开始",2)
    assert "暗牌：🂠" in text and "♦️9" not in text
    assert "硬15" not in str(table[0].blackjack_admin())
    assert "请等轮到" in send(table,"p1","/停牌",3)
    assert "硬15" in send(table,"dealer","/看牌",4,direct=True)
    old = ack(table,5,failed=True)
    table[0].run_blackjack_jobs(NOW+timedelta(seconds=6),table[2].id)
    with table[1]() as s:
        h = s.get(BlackjackHandRecord,(game(table).id,1))
        assert h.private_outbound_id != old.id
    ack(table,7)
    assert game(table).runtime["phase"] == "players"
    # New repository object resumes persisted cards and absolute deadline.
    repo = CoreRepository(table[1])
    g = game(table)
    repo.run_blackjack_jobs(g.deadline, table[2].id)
    assert game(table).runtime["phase"] == "dealer"
    assert "低于17点" in repo.blackjack_command("/停牌","dealer",g.deadline+timedelta(seconds=1),table[2].id)
    repo.run_blackjack_jobs(game(table).deadline,table[2].id)
    assert game(table).runtime["phase"] == "between"
    assert_conserved(table)
    repo.run_blackjack_jobs(game(table).deadline,table[2].id)
    assert game(table).state == "finished"
    assert_conserved(table)


def test_void_only_current_hand_rollback_and_stale_action(table, monkeypatch):
    start(table,monkeypatch,[("hearts",10),("spades",10),("clubs",8),("diamonds",7)])
    send(table,"p1","/停牌",5)
    send(table,"dealer","/停牌",6)
    settled = balances(table)["p1"]
    send(table,"dealer","/继续",7)
    g = game(table)
    original = table[0]._apply_balance_change
    def fail(*args,**kwargs):
        original(*args,**kwargs)
        raise RuntimeError("payout failed")
    before=balances(table)
    with monkeypatch.context() as p:
        p.setattr(table[0],"_apply_balance_change",fail)
        with pytest.raises(RuntimeError,match="payout failed"):
            table[0].void_blackjack_hand(str(g.id),2,NOW+timedelta(seconds=8))
    assert balances(table)==before
    assert table[0].void_blackjack_hand(str(g.id),2,NOW+timedelta(seconds=8))["ok"]
    assert balances(table)["p1"] == settled
    with pytest.raises(ValueError,match="已变化或已结算"):
        table[0].void_blackjack_hand(str(g.id),2,NOW+timedelta(seconds=9))
    assert_conserved(table)
    assert table[0].force_end_gameplay("blackjack",g.id,NOW+timedelta(seconds=9),table[2].id)
    assert_conserved(table)


def test_delivery_timeout_voids_once_without_reveal(table,monkeypatch):
    send(table,"dealer","/21点 20 200",0)
    send(table,"p1","/加入",1)
    send(table,"dealer","/开始",2)
    table[0].run_blackjack_jobs(NOW+timedelta(seconds=92),table[2].id)
    assert balances(table)["p1"] == 1000
    assert game(table).runtime["phase"] == "between"
    data=table[0].blackjack_admin(game_id=str(game(table).id))
    assert "dealer_cards" not in data["items"][0]["hands"][0]
    table[0].run_blackjack_jobs(NOW+timedelta(seconds=93),table[2].id)
    assert balances(table)["p1"] == 1000
    assert_conserved(table)


def test_settings_capacity_and_snapshot(table,monkeypatch):
    assert "正偶数" in send(table,"dealer","/21点 3 20")
    assert "最高500" in send(table,"dealer","/21点 20 501")
    send(table,"dealer","/21点 20 320",0)
    rules=table[0].get_blackjack_settings()
    table[0].set_blackjack_settings({**rules,"action_seconds":30,"rake_percent":0,"enabled":False})
    for i in range(1,9):
        assert f"编号{i}" in send(table,f"p{i}","/加入",i)
    assert "候场" in send(table,"p9","/加入",9)
    g=game(table)
    assert g.rake_percent_snapshot == 13 and g.runtime["rules"]["action_seconds"]==90
    assert "私聊" in send(table,"dealer","/开始",10)
    ack(table,11)
    assert len(game(table).runtime["seats"])==8
    assert "边注" in send(table,"p9","/边注 闲家1 20",12)


def test_postgres_concurrent_seat_and_insurance(table,monkeypatch):
    if table[1].kw["bind"].dialect.name != "postgresql":
        return
    send(table,"dealer","/21点 20 40",0)
    barrier=Barrier(2)
    def join(who):
        barrier.wait(timeout=10)
        return CoreRepository(table[1]).blackjack_command("/加入",who,NOW+timedelta(seconds=1),table[2].id)
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies=list(pool.map(join,["p1","p2"]))
    assert sum("已入座" in r for r in replies)==1
    assert sum("候场" in r for r in replies)==1
    rig(monkeypatch,("hearts",10),("spades",14),("clubs",8),("diamonds",7))
    send(table,"dealer","/开始",2)
    ack(table,3)
    g=game(table)
    uid=g.runtime["seats"][0]["user_id"]
    with table[1]() as s:
        who=s.get(UserRecord, __import__('uuid').UUID(uid)).platform_id
    barrier=Barrier(2)
    def buy(_):
        barrier.wait(timeout=10)
        return CoreRepository(table[1]).blackjack_command("/保险",who,NOW+timedelta(seconds=4),table[2].id)
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies=list(pool.map(buy,range(2)))
    assert sum("已购买" in r for r in replies)==1
    assert balances(table)[who]==970


def test_only_blackjack_enabled_and_disabled_midhand_still_allows_surrender(table,monkeypatch):
    from dzmm_bot.core.schema import GroupChatRecord
    start(table,monkeypatch,[("hearts",10),("spades",10),("clubs",8),("diamonds",7)])
    with table[1].begin() as s:
        group=s.get(GroupChatRecord,table[2].id)
        group.enabled_game_types=[]
        group.games_enabled=False
    assert "已投降" in send(table,"p1","/投降",5)
    assert balances(table)["p1"] == 990
    assert game(table).runtime["phase"] == "between"
    assert "整局结束" in send(table,"dealer","/结束游戏",6)
    assert_conserved(table)


def test_active_hand_forced_end_persists_audit_and_cancels_private(table,monkeypatch):
    send(table,"dealer","/21点 20 200",0)
    send(table,"p1","/加入",1)
    send(table,"dealer","/开始",2)
    g=game(table)
    assert table[0].force_end_gameplay("blackjack",g.id,NOW+timedelta(seconds=3),table[2].id)
    assert balances(table)["p1"]==1000 and balances(table)["dealer"]==1000
    g=game(table)
    assert g.state=="cancelled" and g.runtime["seats"]==[] and g.runtime["queue"]==[]
    assert g.runtime["stats"] and all(p["returned"]==p["paid"] for p in g.runtime["stats"].values())
    with table[1]() as s:
        h=s.get(BlackjackHandRecord,(g.id,1))
        assert h.settled_at and h.payload["void"] and h.payload["players"][0]["payout"]==20
        assert s.get(OutboundRecord,h.private_outbound_id).status=="cancelled"
    assert not table[0].force_end_gameplay("blackjack",g.id,NOW+timedelta(seconds=4),table[2].id)
    assert_conserved(table)


def test_waiting_queue_cannot_be_overtaken_and_manual_play_is_evidence(table,monkeypatch):
    from dzmm_bot.core.newcomer_games import _qualified_users
    start(table,monkeypatch,[("hearts",10),("spades",10),("clubs",8),("diamonds",7)])
    send(table,"p2","/加入",5)
    send(table,"p1","/退出",6)
    send(table,"p1","/停牌",7)
    send(table,"dealer","/停牌",8)
    # p3 must join behind the already waiting p2, even with an empty seat.
    assert "候场" in send(table,"p3","/加入",9)
    g=game(table)
    assert g.runtime["queue"]==[str(iter_user(table,"p2")[0]),str(iter_user(table,"p3")[0])]
    with table[1]() as s:
        assert iter_user(table,"p1")[0] in _qualified_users(s,"blackjack",s.get(BlackjackGameRecord,g.id))


def test_legal_actions_failures_do_not_extend_timer_or_charge(table,monkeypatch):
    start(table,monkeypatch,[("hearts",3),("spades",10),("clubs",4),("diamonds",7),("hearts",2)])
    deadline=game(table).deadline
    before=balances(table)
    assert "请等轮到" in send(table,"p2","/加倍",5)
    assert "请等轮到" in send(table,"dealer","/要牌",6)
    assert game(table).deadline==deadline and balances(table)==before
    send(table,"p1","/要牌",7)
    deadline=game(table).deadline
    assert "初始两张" in send(table,"p1","/加倍",8)
    assert "初始两张" in send(table,"p1","/投降",9)
    assert game(table).deadline==deadline and balances(table)==before


def test_late_ack_cannot_start_voided_hand(table,monkeypatch):
    send(table,"dealer","/21点 20 200",0)
    send(table,"p1","/加入",1)
    send(table,"dealer","/开始",2)
    # A valid but late transport acknowledgement refunds this hand instead of starting it.
    ack(table,92)
    assert game(table).runtime["phase"]=="between"
    assert balances(table)["p1"]==1000
    assert_conserved(table)


@pytest.mark.parametrize("void",[False,True])
def test_newcomer_signup_credit_survives_voided_hand(table,monkeypatch,void):
    from dzmm_bot.core import newcomer
    from dzmm_bot.core.newcomer_models import NewcomerTask
    with table[1].begin() as s:
        newcomer.save_settings(s,{"enabled":True},actor="test",at=NOW,expected_version=0)
        for name in ("dealer","p1"):
            newcomer.enroll(s,s.scalar(select(UserRecord.id).where(UserRecord.platform_id==name)),NOW,group_id=table[2].id)
    start(table,monkeypatch,[("hearts",10),("spades",10),("clubs",8),("diamonds",7)])
    with table[1]() as s:
        assert s.get(NewcomerTask, (iter_user(table,"p1")[0], "v2:4-1")) is not None
    send(table,"p1","/停牌",5)
    if void:
        table[0].force_end_gameplay("blackjack",game(table).id,NOW+timedelta(seconds=6),table[2].id)
    else:
        send(table,"dealer","/停牌",6)
        send(table,"dealer","/结束游戏",7)
    with table[1]() as s:
        credited=set(s.scalars(select(NewcomerTask.task_id).where(NewcomerTask.user_id==iter_user(table,"p1")[0])))
        assert "v2:4-1" in credited


def test_signup_refunds_included_in_actual_session_ledger(table):
    send(table,"dealer","/21点 20 200",0)
    send(table,"p1","/加入",1)
    send(table,"p1","/退出",2)
    send(table,"p2","/加入",3)
    text=send(table,"dealer","/退出",4)
    assert "闲家累计投入40" in text and "闲家累计返还40" in text
    assert all(b==1000 for b in balances(table).values())
    assert game(table).runtime["stats"][str(iter_user(table,"p1")[0])]["returned"]==20
    assert_conserved(table)


def test_unavailable_actions_currency_and_void_audit(table,monkeypatch):
    from dzmm_bot.core.schema import AuditEventRecord
    start(table,monkeypatch,[("hearts",10),("spades",10),("clubs",8),("diamonds",7)])
    assert "分牌暂未开放" in send(table,"p1","/分牌",5)
    assert "不开放边注" in send(table,"p2","/边注",6)
    assert "摸鱼币" in send(table,"p1","/当前游戏",7)
    send(table,"p1","/退出",8)
    assert "本手结束后离席" in send(table,"p1","/当前游戏",9)
    g=game(table)
    assert table[0].blackjack_admin(game_id=str(g.id))["items"][0]["private_delivery"]=="sent"
    table[0].void_blackjack_hand(str(g.id),1,NOW+timedelta(seconds=10),actor="验收管理员",reason="手动纠正测试")
    with table[1]() as s:
        h=s.get(BlackjackHandRecord,(g.id,1))
        assert h.payload["void_actor"]=="验收管理员" and h.payload["void_reason"]=="手动纠正测试"
        event=s.scalar(select(AuditEventRecord).where(AuditEventRecord.event_type=="blackjack_hand_void"))
        assert event.actor=="验收管理员" and event.payload["refunds"]==20
    assert_conserved(table)
