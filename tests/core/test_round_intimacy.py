"""Per-round credits through gameplay and real SQLite/isolated PG transactions."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import select,func

from dzmm_bot.core.game_round_intimacy import record_round_intimacy,ROUND_GAME_TYPES
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import (IntimacyRecord,RelationshipIntimacyEventRecord,GameParticipationRecord,
    KingGameRecord,KingGameRoundRecord,UserRecord,TexasHoldemGameRecord,TexasHoldemPlayerRecord)
from .test_texas_holdem import brawl_table,postgres_brawl_table,texas_postgres_schema,_brawl_start,_brawl_act,_brawl_deliver,_brawl_rows


@pytest.fixture(params=["sqlite","postgres"])
def context(request):
    return request.getfixturevalue("postgres_brawl_table" if request.param=="postgres" else "brawl_table")


def users(t,n=3):
    return [t.repo.find_user(f"brawl-{i}").id for i in range(1,n+1)]


def value(t,a,b):
    pair=":".join(sorted([str(a),str(b)]))
    with t.factory() as session:
        row=session.get(IntimacyRecord,pair)
        return row.value if row else 0


def queue(t,gid,unit,ids,kind="king_game"):
    with t.factory.begin() as session:record_round_intimacy(session,kind,gid,unit,ids,t.now)


@pytest.mark.parametrize("mode,hands",[("cash",1),("brawl",3),("deathmatch",3)])
def test_each_real_poker_hand_credits_before_match_end_without_final_bonus(context,mode,hands):
    t=context;ids=users(t,2)
    t.repo.set_texas_holdem_settings(**{**asdict(t.repo.get_texas_holdem_settings()),"brawl_max_hands":3})
    gid=_brawl_start(t,mode=mode)
    with t.factory.begin() as session:session.get(TexasHoldemGameRecord,gid).brawl_rules_version=2
    for hand in range(1,hands+1):
        result=_brawl_act(t,"fold")
        assert value(t,*ids)==hand
        assert value(t,ids[0],t.repo.find_user("brawl-3").id)==0
        if result.status=="dealing" and hand<hands:_brawl_deliver(t)
    if mode=="deathmatch":
        assert t.repo.abort_texas_holdem(gid,t.now)
    assert value(t,*ids)==hands
    with t.factory() as session:
        assert session.scalar(select(func.count()).select_from(RelationshipIntimacyEventRecord).where(RelationshipIntimacyEventRecord.source=="game"))==hands
        assert session.scalar(select(func.count()).select_from(GameParticipationRecord).where(GameParticipationRecord.game_id==gid))==(0 if mode=="deathmatch" else 2)


def test_round_roster_excludes_players_who_left_before_later_hands(context):
    t=context;ids=users(t);gid=_brawl_start(t,count=3)
    t.repo.leave_texas_holdem("brawl-3",t.now)
    # Finish the first hand if the withdrawal itself did not finish it.
    game,_=_brawl_rows(t,gid)
    if game.hand_number==1:_brawl_act(t,"fold")
    assert all(value(t,ids[i],ids[j])==1 for i,j in [(0,1),(0,2),(1,2)])
    _brawl_deliver(t);_brawl_act(t,"fold")
    assert value(t,ids[0],ids[1])==2
    assert value(t,ids[0],ids[2])==value(t,ids[1],ids[2])==1
    assert t.repo.abort_texas_holdem(gid,t.now)


@pytest.mark.parametrize("kind",sorted(ROUND_GAME_TYPES))
def test_unit_identity_deduplicates_retries_and_caps_without_replenishing_after_decay(context,kind):
    t=context;ids=users(t,2);gid=uuid4()
    queue(t,gid,"one",ids,kind);queue(t,gid,"one",list(reversed(ids)),kind)
    assert value(t,*ids)==1
    with t.factory.begin() as session:
        row=session.get(IntimacyRecord,":".join(sorted(map(str,ids))));row.value=99
    queue(t,gid,"two",ids,kind);queue(t,gid,"three",ids,kind)
    assert value(t,*ids)==100
    with t.factory.begin() as session:session.get(IntimacyRecord,":".join(sorted(map(str,ids)))).value=95
    queue(t,gid,"three",ids,kind)
    assert value(t,*ids)==95


def test_disabled_rounds_stay_zero_when_growth_is_later_enabled(context):
    t=context;ids=users(t);gid=uuid4();t.repo.set_relationship_settings({"growth_enabled":False})
    queue(t,gid,1,ids)
    with t.factory() as session:
        assert session.scalar(select(func.count()).select_from(IntimacyRecord))==0
        assert session.scalar(select(func.count()).select_from(RelationshipIntimacyEventRecord))==3
    t.repo.set_relationship_settings({"growth_enabled":True,"game_intimacy_gain":4})
    queue(t,gid,1,ids);assert value(t,ids[0],ids[1])==0
    queue(t,gid,2,ids);assert value(t,ids[0],ids[1])==4


def test_rollback_and_nested_rollback_never_credit_uncommitted_rounds(context):
    t=context;ids=users(t,2);gid=uuid4()
    with pytest.raises(RuntimeError):
        with t.factory.begin() as session:
            record_round_intimacy(session,"king_game",gid,1,ids,t.now)
            session.get(UserRecord,ids[0]).balance-=10
            raise RuntimeError("abort")
    assert t.repo.find_user("brawl-1").balance==1000 and value(t,*ids)==0
    with t.factory.begin() as session:
        record_round_intimacy(session,"king_game",gid,2,ids,t.now)
        with pytest.raises(RuntimeError):
            with session.begin_nested():
                record_round_intimacy(session,"king_game",gid,3,ids,t.now)
                raise RuntimeError("savepoint abort")
    assert value(t,*ids)==1


def test_concurrent_postgres_receipts_and_distinct_rounds_do_not_lose_growth(postgres_brawl_table):
    t=postgres_brawl_table
    ids=users(t);gid=uuid4();barrier=Barrier(2)
    def grant(unit):barrier.wait(timeout=10);queue(t,gid,unit,ids)
    with ThreadPoolExecutor(2) as pool:list(pool.map(grant,[1,1]))
    assert value(t,ids[0],ids[1])==1
    barrier=Barrier(2)
    with ThreadPoolExecutor(2) as pool:list(pool.map(grant,[2,3]))
    assert all(value(t,ids[i],ids[j])==3 for i,j in [(0,1),(0,2),(1,2)])


def test_king_game_two_completed_rounds_credit_before_final_game_participation():
    from .test_relationships import setup_people,NOW
    from .test_estrus_chop import _receive
    service,repo,factory=setup_people()
    repo.set_relationship_settings({"game_intimacy_gain":1})
    with factory.begin() as session:
        for row in session.scalars(select(IntimacyRecord)):row.value=0
    for mid,who,content in [('create','0','/国王游戏'),('join1','1','/加入'),('join2','2','/加入'),('begin','0','/开始')]:_receive(service,mid,who,content,NOW)
    def reveal(mid):
        with factory() as session:
            game=session.scalar(select(KingGameRecord).where(KingGameRecord.active_key.is_not(None)))
            turn=session.scalar(select(KingGameRoundRecord).where(KingGameRoundRecord.game_id==game.id,KingGameRoundRecord.state=='awaiting_reveal'))
            king=session.get(UserRecord,turn.king_user_id);numbers=[n for uid,n in turn.number_map.items() if uid!=str(king.id)]
        _receive(service,mid,king.platform_id,'/公开 '+' '.join(map(str,numbers)),NOW)
        return game.id
    gid=reveal('round1')
    with factory() as session:assert all(row.value==1 for row in session.scalars(select(IntimacyRecord)))
    _receive(service,'next','0','/继续',NOW);reveal('round2')
    with factory() as session:
        assert all(row.value==2 for row in session.scalars(select(IntimacyRecord)))
        assert session.scalar(select(func.count()).select_from(GameParticipationRecord).where(GameParticipationRecord.game_id==gid))==0
    _receive(service,'end','0','/结束游戏',NOW)
    with factory() as session:
        assert all(row.value==2 for row in session.scalars(select(IntimacyRecord)))
        assert session.scalar(select(func.count()).select_from(GameParticipationRecord).where(GameParticipationRecord.game_id==gid))==3


def test_cached_identity_is_refreshed_before_awarding_another_round(context):
    t=context;ids=users(t,2);gid=uuid4();queue(t,gid,1,ids)
    pair=":".join(sorted(map(str,ids)))
    with t.factory.begin() as session:
        cached=session.get(IntimacyRecord,pair);assert cached.value==1
        queue(t,gid,2,ids)
        record_round_intimacy(session,"king_game",gid,3,ids,t.now)
    assert value(t,*ids)==3


def test_postgres_round_and_integration_awards_share_one_pair_without_deadlock(postgres_brawl_table):
    from dzmm_bot.core.intimacy_integration import IntimacyAward,award_intimacy
    t=postgres_brawl_table;ids=users(t,2);gid=uuid4()
    for index in range(8):
        barrier=Barrier(2)
        def round_award():barrier.wait(timeout=10);queue(t,gid,index,ids)
        def integration_award():
            barrier.wait(timeout=10)
            request=IntimacyAward(platform_id_a="brawl-1",platform_id_b="brawl-2",amount=1,reason="并发验证",idempotency_key=f"round-mix-{index}")
            assert award_intimacy(CoreRepository(t.factory),request,t.now)[0]==200
        with ThreadPoolExecutor(2) as pool:
            futures=[pool.submit(round_award),pool.submit(integration_award)]
            for future in futures:future.result(timeout=30)
        assert value(t,*ids)==2*(index+1)


def test_successful_nested_rounds_wait_for_the_outer_commit(context):
    t=context;ids=users(t,2);gid=uuid4()
    with t.factory.begin() as session:
        record_round_intimacy(session,"king_game",gid,1,ids,t.now)
        with session.begin_nested():record_round_intimacy(session,"king_game",gid,2,ids,t.now)
        assert session.scalar(select(func.count()).select_from(RelationshipIntimacyEventRecord))==0
    assert value(t,*ids)==2


def test_award_failure_rolls_back_wallet_and_receipts_together(context,monkeypatch):
    from dzmm_bot.core import game_round_intimacy as module
    t=context;ids=users(t,2);gid=uuid4();original=module._award_pending
    def fail(session,pending):original(session,pending);raise RuntimeError("after award")
    monkeypatch.setattr(module,"_award_pending",fail)
    with pytest.raises(RuntimeError,match="after award"):
        with t.factory.begin() as session:
            session.get(UserRecord,ids[0]).balance-=10
            record_round_intimacy(session,"king_game",gid,1,ids,t.now)
    assert value(t,*ids)==0 and t.repo.find_user("brawl-1").balance==1000
    with t.factory() as session:assert session.scalar(select(func.count()).select_from(RelationshipIntimacyEventRecord))==0


def test_whole_match_statistics_never_backfill_round_growth(context):
    from dzmm_bot.core.game_statistics import record_game_participations
    t=context;ids=users(t);gid=uuid4()
    with t.factory.begin() as session:
        record_game_participations(session,"king_game",gid,t.repo.list_group_chats()[0].id,ids,t.now,award_intimacy=True)
    assert all(value(t,ids[i],ids[j])==0 for i,j in [(0,1),(0,2),(1,2)])


def test_postgres_round_growth_and_daily_decay_do_not_overwrite_each_other(postgres_brawl_table):
    t=postgres_brawl_table;ids=users(t,2);gid=uuid4()
    with t.repo.transaction(),t.repo._session() as session:t.repo._relationship_intimacy(session,*ids).value=30
    barrier=Barrier(2)
    def decay():barrier.wait(timeout=10);t.repo.run_relationship_daily_jobs(t.now)
    def grow():barrier.wait(timeout=10);queue(t,gid,1,ids)
    with ThreadPoolExecutor(2) as pool:
        futures=[pool.submit(decay),pool.submit(grow)]
        for future in futures:future.result(timeout=30)
    assert value(t,*ids)==21
