"""New defaults through real transactions; SQLite and isolated PostgreSQL."""
from dataclasses import asdict
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import (Base, BEIJING, UserRecord, IntimacyRecord, OutboundRecord,
    TexasHoldemGameRecord, TexasHoldemPlayerRecord, BlackjackGameRecord, RelationshipIntimacyEventRecord)
from dzmm_bot.core.newcomer_config import defaults as default_config, validate as validate_config
from dzmm_bot.core.newcomer_integration import _welcome_message
from dzmm_bot.core.random_event_vote import pick_fair
from .test_blackjack_v3 import postgres_database
from .test_random_event_vote_repository import add_scene, add_schedule, add_performed

NOW = datetime(2026,12,15,10,tzinfo=BEIJING)


@pytest.fixture(params=["sqlite","postgres"])
def rules_context(request):
    pg = request.param == "postgres"
    engine = request.getfixturevalue("postgres_database") if pg else create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    if pg:
        with engine.begin() as conn:
            conn.exec_driver_sql("TRUNCATE " + ",".join(engine.dialect.identifier_preparer.quote(t.name) for t in Base.metadata.tables.values()) + " RESTART IDENTITY CASCADE")
    else:
        Base.metadata.create_all(engine)
    factory=sessionmaker(engine,expire_on_commit=False);repo=CoreRepository(factory);repo.ensure_command_definitions()
    group=repo.bootstrap_primary_group("https://example.invalid/chat?c=rules-test",NOW)
    users={}
    for pid,name in [("p1","甲"),("p2","乙"),("p3","丙")]:
        users[pid]=repo.create_user(pid,name,NOW,5000)[0]
    repo.upsert_direct_chats([(pid,"direct-"+pid) for pid in users],NOW)
    yield SimpleNamespace(repo=repo,factory=factory,group=group,users=users,now=NOW)
    if not pg:engine.dispose()


@pytest.mark.parametrize("mode",["brawl","deathmatch"])
def test_tournament_caps_and_frozen_escalation(rules_context,mode):
    t=rules_context;repo=t.repo;settings=repo.get_texas_holdem_settings()
    assert getattr(settings,mode+"_maximum_buy_in")==100
    assert getattr(settings,mode+"_blind_increase_hands")==3
    assert repo.start_texas_holdem_signup("p1",101,NOW,mode=mode).status=="invalid_buy_in"
    assert repo.find_user("p1").balance==5000
    result=repo.start_texas_holdem_signup("p1",100,NOW,mode=mode)
    assert result.status=="created"
    with t.factory() as session:
        game=session.get(TexasHoldemGameRecord,result.game_id)
        assert game.brawl_rules_version==2
        for hand,expected in [(1,(5,10)),(3,(5,10)),(4,(10,20)),(7,(20,40)),(13,(80,160))]:
            game.hand_number=hand
            assert repo._texas_brawl_blinds(game)==expected
        repo.set_texas_holdem_settings(**{**asdict(settings),mode+"_blind_increase_hands":1})
        assert CoreRepository(t.factory)._texas_brawl_blinds(game)==(80,160)
        game.brawl_rules_version=1
        assert repo._texas_brawl_blinds(game)==(5,10)
    assert repo.abort_texas_holdem(result.game_id,NOW)
    assert repo.find_user("p1").balance==5000


def test_short_stack_blinds_are_real_all_in_and_chips_are_conserved(rules_context):
    t=rules_context;repo=t.repo
    result=repo.start_texas_holdem_signup("p1",100,NOW,mode="deathmatch")
    assert repo.join_texas_holdem("p2",NOW).status=="joined"
    assert repo.start_texas_holdem_hand("p1",NOW).status=="dealing"
    with repo.transaction(),repo._session() as session:
        game=session.get(TexasHoldemGameRecord,result.game_id);game.hand_number=4
        players=list(session.scalars(select(TexasHoldemPlayerRecord).where(TexasHoldemPlayerRecord.game_id==game.id).order_by(TexasHoldemPlayerRecord.seat_number)))
        for player,stack in zip(players,[3,197]):
            player.stack=stack;player.state="active"
        rows=[(player,session.get(UserRecord,player.user_id)) for player in players]
        repo._deal_texas_hand(session,game,rows,NOW)
        assert (game.small_blind_amount,game.big_blind_amount)==(10,20)
        assert players[0].stack==0 and players[0].state=="all_in" and players[0].total_contribution==3
        assert sum(player.stack+player.total_contribution for player in players)==200


def test_bound_and_unbound_decay_have_independent_bases_and_same_stair_step(rules_context):
    t=rules_context;repo=t.repo
    assert repo.get_relationship_settings()["daily_decay"]==10
    assert repo.get_relationship_settings()["bound_daily_decay"]==5
    with repo.transaction(),repo._session() as session:
        for pid in ["p2","p3"]:
            repo._relationship_intimacy(session,t.users["p1"].id,t.users[pid].id).value=100
    repo.relationship_command("p1","/绑定关系 乙 爱人 爱人",NOW)
    assert "成功" in repo.relationship_command("p2","/同意绑定 1",NOW)
    balances={p:repo.find_user(p).balance for p in t.users}
    repo.run_relationship_daily_jobs(NOW)
    assert "100/100" in repo.relationship_command("p1","/亲密度 乙",NOW)
    # Do not pre-decay the never-bound pair before comparing the next day.
    with t.factory.begin() as session:
        pair=session.scalar(select(IntimacyRecord).where(IntimacyRecord.user_a.in_([t.users["p1"].id,t.users["p3"].id]),IntimacyRecord.user_b.in_([t.users["p1"].id,t.users["p3"].id])))
        pair.value=100
        from sqlalchemy import delete
        session.execute(delete(RelationshipIntimacyEventRecord).where(RelationshipIntimacyEventRecord.pair==pair.pair))
    for day,bound,unbound in [(1,95,90),(2,85,75)]:
        at=NOW+timedelta(days=day);repo.run_relationship_daily_jobs(at);repo.run_relationship_daily_jobs(at)
        assert f"{bound}/100" in repo.relationship_command("p1","/亲密度 乙",at)
        assert f"{unbound}/100" in repo.relationship_command("p1","/亲密度 丙",at)
    assert {p:repo.find_user(p).balance for p in t.users}==balances


def test_blackjack_buy_in_limit_is_frozen_and_failures_do_not_charge(rules_context):
    t=rules_context;repo=t.repo
    assert repo.get_blackjack_settings()["maximum_buy_in"]==100
    repo.open_blackjack("p1",1000,NOW,t.group.id)
    denied=repo.blackjack_command("/加入","p2",NOW,t.group.id,amount=101)
    assert "100" in denied and repo.find_user("p2").balance==5000
    repo.set_blackjack_settings({**repo.get_blackjack_settings(),"maximum_buy_in":50})
    assert "入座" in repo.blackjack_command("/加入","p2",NOW,t.group.id,amount=100)
    assert repo.find_user("p2").balance==4900


def test_poll_has_three_random_one_paid_and_sends_first_paragraph_once(rules_context):
    t=rules_context;repo=t.repo
    settings=repo.get_random_event_settings()
    assert (settings.vote_random_candidates,settings.vote_ad_slot_limit,settings.global_completion_reward)==(3,1,50)
    repo.set_random_event_settings(["20:00"],"{可选身份}",15,5,vote_enabled=True)
    with t.factory.begin() as session:
        for name in ["旧故事","新故事一","新故事二","新故事三"]:
            add_scene(session,name,events=("第一段简介。\n\n第二段正文不应提前公开。",),reward=9)
        schedule=add_schedule(session,when=NOW+timedelta(hours=4));schedule_id=schedule.id
    poll=repo.create_random_event_poll(NOW)
    assert len(poll.candidates)==4 and poll.candidates[3].vacant
    assert all(c.reward==50 for c in poll.candidates[:3])
    result=repo.close_random_event_poll(NOW,winner_position=1)
    assert result.status=="closed"
    repo.close_random_event_poll(NOW,winner_position=1)
    with t.factory() as session:
        from dzmm_bot.core.schema import RandomEventScheduleRecord
        assert session.get(RandomEventScheduleRecord,schedule_id).reward==50
        messages=list(session.scalars(select(OutboundRecord).where(OutboundRecord.text.contains("【剧场·本场简介】"))))
        assert len(messages)==1 and messages[0].group_chat_id==t.group.id
        assert "第一段简介" in messages[0].text and "第二段" not in messages[0].text


def test_fair_rotation_reaches_old_and_new_scenes_without_duplicates():
    names=["旧故事"]+[f"新{i}" for i in range(11)];exposures={}
    for _ in range(4):
        chosen=pick_fair(names,3,exposures,set(),lambda n:0)
        assert len(chosen)==len(set(chosen))==3
        for name in chosen:exposures[name]=exposures.get(name,0)+1
    assert set(exposures)==set(names) and set(exposures.values())=={1}


def test_welcome_name_variable_is_validated_and_preserves_literal_name():
    rules=default_config()
    assert _welcome_message(rules,"小明").startswith("欢迎小明加入摸鱼公司！")
    rules["welcome_text"]="欢迎{name}！{hours}小时，{total}币，{title}"
    validate_config(rules)
    assert _welcome_message(rules,"甲{name}").startswith("欢迎甲{name}！72小时")


def test_real_settings_api_round_trips_mode_controls_and_rejects_bad_ranges(rules_context):
    from fastapi.testclient import TestClient
    from dzmm_bot.core.app import create_app
    t=rules_context;client=TestClient(create_app(t.repo,"test-rules-api"));headers={"X-Core-Token":"test-rules-api"}
    path="/internal/game/texas-holdem/settings"
    initial=client.get(path,headers=headers).json()
    response=client.patch(path,headers=headers,json={**initial,"brawl_blind_increase_hands":2,"deathmatch_blind_increase_hands":4,"deathmatch_maximum_buy_in":90})
    assert response.status_code==200,response.text
    saved=client.get(path,headers=headers).json()
    assert (saved["brawl_blind_increase_hands"],saved["deathmatch_blind_increase_hands"],saved["deathmatch_maximum_buy_in"])==(2,4,90)
    invalid=client.patch(path,headers=headers,json={**saved,"brawl_minimum_buy_in":91})
    assert invalid.status_code==422


def test_event_completion_credits_exactly_fifty_once(rules_context):
    from tests.core.test_repository import _mark_random_event_signup_notice_sent
    from dzmm_bot.core.schema import BalanceTransactionRecord
    t=rules_context;repo=t.repo
    repo.set_random_event_settings(["10:00"],"{可选身份}",15,5)
    repo.create_random_event_scene("奖励场","报名",["开场简介"],9,1,[("员工",2)])
    repo.schedule_random_events(NOW);repo.run_random_event_jobs(NOW)
    _mark_random_event_signup_notice_sent(repo)
    assert repo.join_random_event("p1","员工",NOW)=="joined"
    assert repo.join_random_event("p2","员工",NOW)=="started"
    # Uniform task reward is independent of the scene's old reward field.
    for i in range(15):repo.record_random_event_round("p1",NOW,f"台词{i}")
    before=repo.find_user("p1").balance
    assert repo.leave_random_event("p1",NOW)=="rewarded"
    repo.leave_random_event("p1",NOW)
    assert repo.find_user("p1").balance==before+50
    with t.factory() as session:
        rewards=list(session.scalars(select(BalanceTransactionRecord).where(BalanceTransactionRecord.user_id==t.users["p1"].id,BalanceTransactionRecord.amount==50)))
        assert len(rewards)==1
