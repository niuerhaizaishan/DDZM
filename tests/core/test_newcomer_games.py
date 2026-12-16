from datetime import datetime, timedelta
import os
from random import Random
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from dzmm_bot.core import newcomer
from dzmm_bot.core.commands import GroupCommandHandler
from dzmm_bot.core.service import CoreService
from dzmm_bot.core.newcomer_games import process
from dzmm_bot.core.newcomer_config import task_groups
from dzmm_bot.core.newcomer_models import NewcomerReward, NewcomerSettings, NewcomerTask
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import (
    BalanceTransactionRecord, Base, HideAndSeekGameRecord, KingGamePlayerRecord, KingGameRecord, LiarDiceGameRecord, LiarDicePlayerRecord,
    MemoryAssessmentGameRecord, MemoryAssessmentRoundRecord,
    NumberBombGameRecord, OutboundRecord, RankRecord, TexasHoldemActionRecord,
    UndercoverGamePlayerRecord, UndercoverGameRecord, UndercoverWordSetRecord,
    UserRecord,
)
from dzmm_bot.runtime.contracts import InboundMessage


NOW = datetime(2026, 11, 21, 12, tzinfo=ZoneInfo("Asia/Shanghai"))


@pytest.fixture
def context(request):
    parameter = getattr(request, "param", 1)
    plan, dialect = parameter if isinstance(parameter, tuple) else (parameter, "sqlite")
    schema = None
    if dialect == "postgres":
        url = os.environ.get("MISTREALM_TEST_DATABASE_URL")
        if not url:
            pytest.skip("requires disposable PostgreSQL MISTREALM_TEST_DATABASE_URL")
        schema = f"test_newcomer_blackjack_{uuid4().hex}"
        engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
        with engine.begin() as connection:
            connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    else:
        engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory, texas_holdem_random=Random(7))
    group = repo.bootstrap_primary_group("https://www.aikda.com/chat?c=newcomer-games", NOW)
    repo.ensure_command_definitions()
    repo.list_ranks()
    with factory.begin() as session:
        if plan == 1:
            session.add(NewcomerSettings(id=1, config={"task_plan": 1}, version=0))
            session.flush()
        newcomer.save_settings(session, {"enabled": True}, actor="test", at=NOW, expected_version=0)
        session.scalar(select(RankRecord).where(RankRecord.sort_order == 1)).multiplayer_game_limit = 999
    users = []
    for index in range(3):
        user, _ = repo.create_user(f"new-{index}", f"新人{index}", NOW, 100)
        with factory.begin() as session:
            newcomer.enroll(session, user.id, NOW, group_id=group.id)
        users.append(user)
    yield repo, factory, group, users
    if schema is not None:
        with engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
    engine.dispose()


def tasks(factory, user):
    with factory() as session:
        return set(session.scalars(select(NewcomerTask.task_id).where(NewcomerTask.user_id == user.id)))


@pytest.mark.parametrize(("context", "solo_task", "host_task"), [
    (1, "2-3", "4-1"), (2, "v2:2-1", "v2:4-5"),
], indirect=["context"])
def test_real_hide_result_credits_one_slot_and_replays_do_not_advance(context, solo_task, host_task):
    repo, factory, group, (user, _, _) = context
    assert repo.start_hide_and_seek(user.platform_id, NOW, group.id).status == "started"
    result = repo.choose_hide_and_seek(user.platform_id, 1, NOW + timedelta(seconds=1), group.id)
    assert result.status in {"won", "found"}
    assert solo_task in tasks(factory, user)
    with factory() as session:
        notices = list(session.scalars(select(OutboundRecord).where(
            OutboundRecord.text.contains("新手任务"),
        )))
        assert len(notices) == 1
        assert notices[0].delivery_kind == "group"
        assert notices[0].group_chat_id == group.id
        assert user.display_name in notices[0].text
        assert "下一步（" in notices[0].text
        if solo_task.startswith("v2:"):
            assert "对应阶段解锁后到账" in notices[0].text
    with repo.transaction(), repo._session() as session:
        game = session.scalar(select(HideAndSeekGameRecord).where(HideAndSeekGameRecord.user_id == user.id))
        session.info.setdefault("newcomer_game_changes", []).append(("finish", game, None))
        process(repo, session)
    assert host_task not in tasks(factory, user)
    repo.start_hide_and_seek(user.platform_id, NOW + timedelta(seconds=2), group.id)
    repo.choose_hide_and_seek(user.platform_id, 1, NOW + timedelta(seconds=3), group.id)
    assert host_task in tasks(factory, user)


def test_unanswered_memory_timeout_does_not_complete_experience(context):
    repo, factory, group, (user, _, _) = context
    result = repo.start_memory_assessment_single(user.platform_id, NOW, group.id)
    with repo.transaction(), repo._session() as session:
        game = session.get(MemoryAssessmentGameRecord, result.game_id)
        game.state, game.active_key, game.finished_at = "failed", None, NOW + timedelta(minutes=1)
        rnd = session.scalar(select(MemoryAssessmentRoundRecord).where(MemoryAssessmentRoundRecord.game_id == game.id))
        rnd.state = "timed_out"
    assert "2-3" not in tasks(factory, user)


@pytest.mark.parametrize(("context", "task"), [(1, "2-3"), (2, None)], indirect=["context"])
def test_wrong_memory_answer_is_a_completed_experience(context, task):
    repo, factory, group, (user, _, _) = context
    result = repo.start_memory_assessment_single(user.platform_id, NOW, group.id)
    # Simulate the worker having acknowledged the question recall.
    with factory.begin() as session:
        game = session.get(MemoryAssessmentGameRecord, result.game_id)
        game.state, game.answer_deadline = "awaiting_answer", NOW + timedelta(minutes=1)
        rnd = session.scalar(select(MemoryAssessmentRoundRecord).where(MemoryAssessmentRoundRecord.game_id == game.id))
        rnd.state = "awaiting_answer"
    answer = repo.answer_memory_assessment(user.platform_id, "definitely-wrong", NOW + timedelta(seconds=1), group.id)
    assert answer.status == "failed"
    if task:
        assert task in tasks(factory, user)
    else:
        assert tasks(factory, user) == {"v2:1-1"}
    assert "v2:2-2" not in tasks(factory, user)


@pytest.mark.parametrize(("context", "participation", "host_task", "texas_task"), [
    (1, "2-4", "4-1", "2-5"), (2, "v2:4-1", "v2:4-5", "v2:4-2"),
], indirect=["context"])
def test_king_round_requires_participation_and_host_can_credit_both_goals(context, participation, host_task, texas_task):
    repo, factory, group, users = context
    host = users[0]
    repo.start_king_game(host.platform_id, NOW, group.id)
    for user in users[1:]:
        repo.join_king_game(user.platform_id, NOW, group.id)
    repo.begin_king_game(host.platform_id, NOW, group.id)
    with factory() as session:
        game = session.scalar(select(KingGameRecord).where(KingGameRecord.active_key.is_not(None)))
        king = session.get(UserRecord, game.current_king_user_id)
    repo.reveal_king_game_numbers(king.platform_id, "1", NOW + timedelta(seconds=1), group.id)
    with repo.transaction(), repo._session() as session:
        session.info["newcomer_inbound"] = InboundMessage("continue", host.platform_id, "/继续", NOW + timedelta(seconds=2))
        repo.continue_king_game(host.platform_id, NOW + timedelta(seconds=2), group.id)
    repo.end_king_game(host.platform_id, NOW + timedelta(seconds=3), group.id)
    assert {participation, host_task} <= tasks(factory, host)
    assert texas_task not in tasks(factory, host)
    idle = next(user for user in users if user.id not in {host.id, king.id})
    assert (participation in tasks(factory, idle)) == (participation == "v2:4-1")


def test_forced_king_end_does_not_complete_tasks(context):
    repo, factory, group, users = context
    repo.start_king_game(users[0].platform_id, NOW, group.id)
    for user in users[1:]:
        repo.join_king_game(user.platform_id, NOW, group.id)
    repo.begin_king_game(users[0].platform_id, NOW, group.id)
    with factory() as session:
        game = session.scalar(select(KingGameRecord).where(KingGameRecord.active_key.is_not(None)))
        king = session.get(UserRecord, game.current_king_user_id)
    repo.reveal_king_game_numbers(king.platform_id, "1", NOW + timedelta(seconds=1), group.id)
    with repo.transaction(), repo._session() as session:
        game = session.get(KingGameRecord, game.id)
        repo._finish_king_game_locked(session, game, "forced_ended", "admin_forced", NOW + timedelta(seconds=2))
    assert "2-4" not in tasks(factory, king)


def test_liar_dice_call_and_open_qualify_but_idle_seat_does_not(context):
    repo, factory, group, users = context
    rooms = [(user.platform_id, "dice-" + user.platform_id) for user in users]
    repo.upsert_direct_chats(rooms, NOW)
    repo.start_liar_dice(users[0].platform_id, NOW, group.id)
    for user in users[1:]:
        repo.join_liar_dice(user.platform_id, NOW, group.id)
    repo.begin_liar_dice(users[0].platform_id, NOW, group.id)
    for _, room in rooms:
        claimed = repo.claim_outbound("dice-worker", NOW, 30, required_delivery_key=room)
        assert claimed is not None
        repo.confirm_sent(claimed.id, "dice-worker", claimed.lease_token, "sent-" + room, NOW)
    with factory() as session:
        game = session.scalar(select(LiarDiceGameRecord).where(LiarDiceGameRecord.active_key.is_not(None)))
        caller = session.scalar(select(LiarDicePlayerRecord).where(
            LiarDicePlayerRecord.game_id == game.id, LiarDicePlayerRecord.seat_number == game.current_seat))
        caller_user = session.get(UserRecord, caller.user_id)
    assert repo.liar_dice_call(caller_user.platform_id, (3, 2), NOW + timedelta(seconds=1), group.id).status == "called"
    with factory() as session:
        game = session.get(LiarDiceGameRecord, game.id)
        opener = session.scalar(select(LiarDicePlayerRecord).where(
            LiarDicePlayerRecord.game_id == game.id, LiarDicePlayerRecord.seat_number == game.current_seat))
        opener_user = session.get(UserRecord, opener.user_id)
    repo.liar_dice_open(opener_user.platform_id, NOW + timedelta(seconds=2), group.id)
    repo.liar_dice_end(caller_user.platform_id, NOW + timedelta(seconds=3), group.id)
    assert "2-4" in tasks(factory, caller_user)
    assert "2-4" in tasks(factory, opener_user)
    idle = next(user for user in users if user.id not in {caller_user.id, opener_user.id})
    assert "2-4" not in tasks(factory, idle)


@pytest.mark.parametrize(
    ("context", "texas_task", "host_task"),
    [(1, "2-5", "4-1"), (2, "v2:4-2", "v2:4-5")],
    indirect=["context"],
)
def test_texas_organizer_still_needs_to_act_and_v2_credits_every_signup(context, texas_task, host_task):
    repo, factory, group, (host, idle, _) = context
    repo.upsert_direct_chats([(host.platform_id, "direct-host"), (idle.platform_id, "direct-idle")], NOW)
    signup = repo.start_texas_holdem_signup(host.platform_id, 20, NOW, group.id)
    assert signup.status == "created"
    repo.join_texas_holdem(idle.platform_id, NOW, group.id)
    repo.start_texas_holdem_hand(host.platform_id, NOW, group.id)
    for room in ("direct-host", "direct-idle"):
        claimed = repo.claim_outbound("new-worker", NOW, 30, required_delivery_key=room)
        assert claimed is not None
        repo.confirm_sent(claimed.id, "new-worker", claimed.lease_token, "sent-" + room, NOW)
    summary = repo.texas_holdem_summary(NOW, group.id)
    actor = next(player for player in summary.players if player.seat_number == summary.current_seat)
    actor_user = host if actor.platform_id == host.platform_id else idle
    other = idle if actor_user.id == host.id else host
    inbound = InboundMessage(str(uuid4()), actor.platform_id, "/弃牌", NOW + timedelta(seconds=1), chatroom_id=group.chatroom_id)
    received = CoreService(repo, GroupCommandHandler(repo)).receive_inbound(inbound)
    with factory() as session:
        action = session.scalar(select(TexasHoldemActionRecord).where(
            TexasHoldemActionRecord.inbound_message_id == received.message_id
        ))
        assert action is not None
    assert texas_task in tasks(factory, actor_user)
    assert "2-4" not in tasks(factory, actor_user)
    assert (texas_task in tasks(factory, other)) == (texas_task == "v2:4-2")
    assert (host_task in tasks(factory, actor_user)) == (actor_user.id == host.id)


@pytest.mark.parametrize("context", [2], indirect=True)
def test_texas_signup_announces_both_newcomers_in_the_game_group(context):
    repo, factory, group, (host, guest, _) = context
    repo.upsert_direct_chats([(host.platform_id, "host-cards"), (guest.platform_id, "guest-cards")], NOW)
    repo.start_texas_holdem_signup(host.platform_id, 20, NOW, group.id)
    repo.join_texas_holdem(guest.platform_id, NOW, group.id)
    repo.start_texas_holdem_hand(host.platform_id, NOW, group.id)
    for room in ("host-cards", "guest-cards"):
        claim = repo.claim_outbound("cards", NOW, 30, required_delivery_key=room)
        assert repo.confirm_sent(claim.id, "cards", claim.lease_token, "sent-" + room, NOW)
    service = CoreService(repo, GroupCommandHandler(repo))
    for index, command in enumerate(("/跟注", "/退出")):
        summary = repo.texas_holdem_summary(NOW, group.id)
        actor = next(player for player in summary.players if player.seat_number == summary.current_seat)
        service.receive_inbound(InboundMessage(
            f"real-action-{index}", actor.platform_id, command, NOW + timedelta(seconds=index + 1),
            chatroom_id=group.chatroom_id,
        ))
    assert "v2:4-2" in tasks(factory, host)
    assert "v2:4-2" in tasks(factory, guest)
    with factory() as session:
        notices = list(session.scalars(select(OutboundRecord).where(
            OutboundRecord.text.contains("一起读博"),
        )))
        assert len(notices) == 2
        assert all(notice.delivery_kind == "group" and notice.group_chat_id == group.id for notice in notices)
        assert all("对应阶段解锁后到账" in notice.text for notice in notices)
        assert all("下一步（" in notice.text for notice in notices)
        messages = session.scalars(select(OutboundRecord).where(
            OutboundRecord.delivery_kind == "group",
            OutboundRecord.destination_chatroom_id == group.chatroom_id,
        ).order_by(OutboundRecord.created_at, OutboundRecord.reply_index, OutboundRecord.id)).all()
        combined = "\n".join(message.text for message in messages)
        settlement_end = combined.index("流水校验：")
        assert combined.index("一起读博") < settlement_end
        assert all(notice.inbound_message_id is None for notice in notices)


def test_number_bomb_keeps_creator_after_leaving_and_rejoining_roster(context):
    repo, factory, group, users = context
    repo.upsert_direct_chats([(u.platform_id, "bomb-" + u.platform_id) for u in users], NOW)
    started = repo.start_number_bomb_game(users[0].platform_id, NOW, group.id)
    assert started.status == "signup_started"
    repo.join_number_bomb_game(users[1].platform_id, NOW, group.id)
    repo.leave_number_bomb_game(users[0].platform_id, NOW + timedelta(seconds=1), group.id)
    repo.join_number_bomb_game(users[0].platform_id, NOW + timedelta(seconds=2), group.id)
    repo.join_number_bomb_game(users[2].platform_id, NOW + timedelta(seconds=3), group.id)
    repo.start_number_bomb_round(users[1].platform_id, NOW + timedelta(seconds=4), group.id)
    # These guesses produce three distinct deviations at every allowed multiplier.
    for user, number in zip(users, (10, 20, 40), strict=True):
        repo.submit_number_bomb(user.platform_id, number, NOW + timedelta(seconds=5), group.id)
    repo.end_number_bomb_game(users[1].platform_id, NOW + timedelta(seconds=6), group.id)
    for user in users:
        assert "2-4" in tasks(factory, user)
        assert ("4-1" in tasks(factory, user)) == (user.id == users[0].id)
    with factory() as session:
        game = session.get(NumberBombGameRecord, started.game_id)
        assert game.state == "ended" and game.finish_reason == "participant_ended"


def test_undercover_creator_is_frozen_even_when_signup_times_are_equal(context):
    repo, factory, group, users = context
    fourth, _ = repo.create_user("fourth", "新人四", NOW, 100)
    with factory.begin() as session:
        newcomer.enroll(session, fourth.id, NOW, group_id=group.id)
        session.add(UndercoverWordSetRecord(category="测试", civilian_word="咖啡", undercover_word="奶茶",
                                            enabled=True, created_at=NOW))
    users = [*users, fourth]
    repo.upsert_direct_chats([(u.platform_id, "under-" + u.platform_id) for u in users], NOW)
    assert repo.start_undercover_signup(users[0].platform_id, 4, NOW, group.id).status == "signup_started"
    for user in users[1:]:
        repo.join_undercover(user.platform_id, NOW, group.id)
    with factory() as session:
        game = session.scalar(select(UndercoverGameRecord))
        players = list(session.scalars(select(UndercoverGamePlayerRecord).where(UndercoverGamePlayerRecord.game_id == game.id)))
        target = next(p for p in players if p.role == "undercover")
        other = next(p for p in players if p.user_id != target.user_id)
    for user in users:
        repo.record_undercover_card_delivery(game.id, user.platform_id, True, NOW)
    repo.start_undercover_vote(users[0].platform_id, NOW + timedelta(seconds=1), group.id)
    for user in users:
        repo.cast_undercover_vote(user.platform_id, other.seat_number if user.id == target.user_id else target.seat_number,
                                 NOW + timedelta(seconds=2), group.id)
    for user in users:
        assert "2-4" in tasks(factory, user)
        assert ("4-1" in tasks(factory, user)) == (user.id == users[0].id)


@pytest.mark.parametrize("context", [(2, "sqlite"), (2, "postgres")], indirect=True)
def test_blackjack_manual_participants_and_host_get_newcomer_credit(context, monkeypatch):
    from dzmm_bot.core import blackjack_repository
    from dzmm_bot.core.texas_holdem import Card, build_deck
    from tests.core.test_blackjack import LegacyBlackjackHandler

    repo, factory, group, (host, guest, idle) = context
    drawn = [Card("spades", 10), Card("hearts", 10), Card("clubs", 8),
             Card("hearts", 14), Card("clubs", 13), Card("diamonds", 2), Card("diamonds", 10)]
    class FixedShuffle:
        def shuffle(self, deck):
            deck[:] = [*[card for card in build_deck() if card not in drawn], *reversed(drawn)]
    repo.open_blackjack = blackjack_repository.BlackjackRepositoryMixin.open_blackjack.__get__(repo)
    monkeypatch.setattr(blackjack_repository, "SystemRandom", FixedShuffle)
    service = CoreService(repo, LegacyBlackjackHandler(repo))
    def send(user, content, seconds):
        return service.receive_inbound(InboundMessage(
            str(uuid4()), user.platform_id, content, NOW + timedelta(seconds=seconds),
            chatroom_id=group.chatroom_id))
    send(host, "/21点 10 50", 0)
    send(guest, "/加入", 1)
    send(idle, "/加入", 2)
    send(host, "/开始", 3)
    repo.run_blackjack_jobs(NOW + timedelta(seconds=49), group.id)
    send(guest, "/要牌", 49)
    repo.run_blackjack_jobs(NOW + timedelta(seconds=169), group.id)
    send(host, "/要牌", 170)
    send(host, "/停牌", 171)
    assert {"v2:4-1", "v2:4-5"} <= tasks(factory, host)
    assert "v2:4-1" in tasks(factory, guest)
    assert "v2:4-1" in tasks(factory, idle)


@pytest.mark.parametrize("context", [2], indirect=True)
def test_blackjack_void_preserves_signup_credit_without_organizer_credit(context):
    repo, factory, group, (host, guest, _) = context
    repo.open_blackjack(host.platform_id, 50, NOW, group.id)
    repo.blackjack_command("/加入", guest.platform_id, NOW, group.id, amount=10)
    with factory() as session:
        from dzmm_bot.core.schema import BlackjackGameRecord
        game_id = session.scalar(select(BlackjackGameRecord.id))
    assert repo.force_end_gameplay("blackjack", game_id, NOW, group.id)
    assert "v2:4-1" in tasks(factory, host)
    assert "v2:4-5" not in tasks(factory, host)
    assert "v2:4-1" in tasks(factory, guest)


@pytest.mark.parametrize("context", [2], indirect=True)
def test_blackjack_seated_player_gets_credit_but_side_bettor_does_not(context, monkeypatch):
    from dzmm_bot.core import blackjack_repository
    from dzmm_bot.core.texas_holdem import Card, build_deck
    from tests.core.test_blackjack import LegacyBlackjackHandler

    repo, factory, group, (host, guest, spectator) = context
    drawn = [Card("spades", 10), Card("hearts", 10), Card("clubs", 8), Card("diamonds", 10)]
    class FixedShuffle:
        def shuffle(self, deck):
            deck[:] = [*[card for card in build_deck() if card not in drawn], *reversed(drawn)]
    repo.open_blackjack = blackjack_repository.BlackjackRepositoryMixin.open_blackjack.__get__(repo)
    monkeypatch.setattr(blackjack_repository, "SystemRandom", FixedShuffle)
    service = CoreService(repo, LegacyBlackjackHandler(repo))
    def send(user, content, seconds):
        return service.receive_inbound(InboundMessage(
            str(uuid4()), user.platform_id, content, NOW + timedelta(seconds=seconds),
            chatroom_id=group.chatroom_id))
    send(host, "/21点 10 50", 0)
    send(guest, "/加入", 1)
    send(host, "/开始", 2)
    send(spectator, "/边注 闲家1 10", 3)
    repo.run_blackjack_jobs(NOW + timedelta(seconds=48), group.id)
    repo.run_blackjack_jobs(NOW + timedelta(seconds=168), group.id)
    send(host, "/要牌", 169)
    send(host, "/停牌", 170)
    assert {"v2:4-1", "v2:4-5"} <= tasks(factory, host)
    assert "v2:4-1" in tasks(factory, guest)
    assert "v2:4-1" not in tasks(factory, spectator)


def unlock_stage_four(factory, user):
    with factory.begin() as session:
        for _, stage in task_groups(newcomer.settings(session))[:3]:
            for key in stage:
                newcomer.record_task(session, user.id, key, NOW, f"fixture:{key}")


@pytest.mark.parametrize("context", [(2, "sqlite"), (2, "postgres")], indirect=True)
def test_v2_group_signup_pays_once_before_start_and_rejects_unsuccessful_join(context):
    repo, factory, group, (host, guest, rejected) = context
    unlock_stage_four(factory, guest)
    service = CoreService(repo, GroupCommandHandler(repo))

    def send(key, user, command, seconds):
        return service.receive_inbound(InboundMessage(
            key, user.platform_id, command, NOW + timedelta(seconds=seconds),
            chatroom_id=group.chatroom_id,
        ))

    send("join-without-game", rejected, "/加入", 1)
    assert "v2:4-1" not in tasks(factory, rejected)
    send("open-king", host, "/国王游戏", 2)
    send("join-king", guest, "/加入", 3)
    send("join-king", guest, "/加入", 3)
    send("rejoin-king", guest, "/加入", 4)
    assert "v2:4-1" in tasks(factory, guest)
    with factory() as session:
        game_id = session.scalar(select(KingGameRecord.id))
    assert repo.force_end_gameplay("king_game", game_id, NOW + timedelta(seconds=5), group.id)

    repo.upsert_direct_chats([(host.platform_id, "join-host"), (guest.platform_id, "join-guest")], NOW)
    send("open-texas", host, "/德州扑克 20", 6)
    send("rejected-texas", rejected, "/加入", 7)
    send("join-texas", guest, "/加入", 8)
    send("join-texas", guest, "/加入", 8)
    assert "v2:4-2" not in tasks(factory, rejected)
    assert "v2:4-2" in tasks(factory, guest)
    with factory() as session:
        for slot, seconds in (("v2:4-1", 3), ("v2:4-2", 8)):
            task = session.get(NewcomerTask, (guest.id, slot))
            assert task.occurred_at == NOW + timedelta(seconds=seconds)
            reward = session.get(NewcomerReward, (guest.id, f"task:{slot}"))
            assert reward.amount == 5
            assert session.get(BalanceTransactionRecord, reward.transaction_id).amount == 5


@pytest.mark.parametrize("context", [(2, "sqlite"), (2, "postgres")], indirect=True)
def test_signup_rolled_back_to_savepoint_cannot_credit_task(context):
    repo, factory, group, (host, guest, _) = context
    repo.start_king_game(host.platform_id, NOW, group.id)
    with repo.transaction(), repo._session() as session:
        with pytest.raises(RuntimeError), session.begin_nested():
            repo.join_king_game(guest.platform_id, NOW + timedelta(seconds=1), group.id)
            session.flush()
            raise RuntimeError("withdraw savepoint")
    assert "v2:4-1" not in tasks(factory, guest)
    repo.join_king_game(guest.platform_id, NOW + timedelta(seconds=2), group.id)
    assert "v2:4-1" in tasks(factory, guest)


@pytest.mark.parametrize("context", [(2, "sqlite"), (2, "postgres")], indirect=True)
def test_status_recovers_historical_signup_and_preserves_original_evidence_time(context):
    repo, factory, group, (host, guest, too_early) = context
    unlock_stage_four(factory, guest)
    repo.start_king_game(host.platform_id, NOW, group.id)
    joined_at = NOW + timedelta(minutes=1)
    checked_at = NOW + timedelta(minutes=15)
    with factory.begin() as session:
        game_id = session.scalar(select(KingGameRecord.id))
        session.add_all([
            KingGamePlayerRecord(game_id=game_id, user_id=guest.id, roster_order=2, state="signup", joined_at=joined_at),
            KingGamePlayerRecord(game_id=game_id, user_id=too_early.id, roster_order=3, state="signup",
                                 joined_at=NOW - timedelta(seconds=1)),
        ])
    service = CoreService(repo, GroupCommandHandler(repo))
    for user in (guest, guest, too_early):
        service.receive_inbound(InboundMessage(
            str(uuid4()), user.platform_id, "/新手 全部", checked_at, chatroom_id=group.chatroom_id,
        ))
    with factory() as session:
        task = session.get(NewcomerTask, (guest.id, "v2:4-1"))
        assert task.occurred_at == joined_at
        assert task.evidence == f"game:king_game:{game_id}"
        reward = session.get(NewcomerReward, (guest.id, "task:v2:4-1"))
        assert reward.paid_at == checked_at
        ledger = session.get(BalanceTransactionRecord, reward.transaction_id)
        assert (ledger.occurred_at, ledger.amount) == (checked_at, 5)
        assert session.get(NewcomerTask, (too_early.id, "v2:4-1")) is None
