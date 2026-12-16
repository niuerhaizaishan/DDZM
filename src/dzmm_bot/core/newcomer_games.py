"""Credit newcomer tasks from persisted game actions and normal settlements."""

from sqlalchemy import event, inspect, select
from uuid import UUID

from . import newcomer
from .newcomer_config import conflict_insert, current_plan
from .newcomer_models import NewcomerGameActor, NewcomerPlayer, NewcomerTask
from .newcomer_player import credit_single
from .schema import (
    BalanceTransactionRecord, BlackjackGameRecord, BlackjackHandRecord, BlackjackWagerRecord, BlameGamePlayerRecord, BlameGameRecord, BlameGameTransferRecord, HideAndSeekGameRecord,
    KingGamePlayerRecord, KingGameRecord, KingGameRoundRecord, LiarDiceGameRecord, LiarDicePlayerRecord, LiarDiceRoundRecord,
    MemoryAssessmentGameRecord, MemoryAssessmentParticipantRecord, MemoryAssessmentRoundRecord,
    NeverHaveIEverGameRecord, NeverHaveIEverPlayerRecord, NeverHaveIEverResponseRecord, NeverHaveIEverRoundRecord,
    NumberBombGameRecord, NumberBombMemberRecord, NumberBombRoundPlayerRecord, NumberBombRoundRecord,
    TexasHoldemActionRecord, TexasHoldemGameRecord, TexasHoldemPlayerRecord, TruthTradeAnswerRecord,
    TruthTradeGameRecord, TruthTradeQuestionRecord, TruthTradePlayerRecord,
    UndercoverGameRecord, UndercoverSessionMemberRecord, UndercoverSessionRecord, UndercoverVoteRecord,
    UserRecord, beijing_now,
)


GAMES = {
    HideAndSeekGameRecord: "hide_and_seek",
    MemoryAssessmentGameRecord: "memory_assessment",
    TexasHoldemGameRecord: "texas_holdem",
    BlackjackGameRecord: "blackjack",
    KingGameRecord: "king_game",
    LiarDiceGameRecord: "liar_dice",
    TruthTradeGameRecord: "truth_trade",
    NeverHaveIEverGameRecord: "never_have_i_ever",
    NumberBombGameRecord: "number_bomb",
    BlameGameRecord: "blame_bomb",
    UndercoverGameRecord: "undercover",
}


# Membership models carry the accepted registration time. Undercover signs up
# for a session spanning rounds, and Number Bomb also accepts queued joins.
REGISTRATIONS = {
    KingGamePlayerRecord: ("king_game", KingGameRecord, "game_id", "joined_at"),
    LiarDicePlayerRecord: ("liar_dice", LiarDiceGameRecord, "game_id", "joined_at"),
    TruthTradePlayerRecord: ("truth_trade", TruthTradeGameRecord, "game_id", "joined_at"),
    NeverHaveIEverPlayerRecord: ("never_have_i_ever", NeverHaveIEverGameRecord, "game_id", "joined_at"),
    BlameGamePlayerRecord: ("blame_bomb", BlameGameRecord, "game_id", "joined_at"),
    NumberBombMemberRecord: ("number_bomb", NumberBombGameRecord, "game_id", "queued_at"),
    UndercoverSessionMemberRecord: ("undercover", UndercoverSessionRecord, "session_id", "joined_at"),
    TexasHoldemPlayerRecord: ("texas_holdem", TexasHoldemGameRecord, "game_id", "joined_at"),
}
PENDING_JOINS = "newcomer_game_joins"


def queue_join(session, kind, game_model, game_id, user_id, at):
    tx = session.get_nested_transaction() or session.get_transaction()
    session.info.setdefault(PENDING_JOINS, []).append((tx, kind, game_model, game_id, user_id, at))


def _join_slot(kind):
    return "v2:4-2" if kind == "texas_holdem" else "v2:4-1"


def _credit_join(session, kind, game_id, group_id, uid, at, *, awarded_at=None):
    player = session.get(NewcomerPlayer, uid)
    if player is None or not current_plan(player.rules):
        return []
    slot = _join_slot(kind)
    previous = session.get(NewcomerTask, (uid, slot))
    if previous is not None and previous.occurred_at <= at:
        return []
    session.info.setdefault("newcomer_notice_contexts", {})[uid] = (group_id, awarded_at or at)
    return newcomer.record_task(
        session, uid, slot, at, f"game:{kind}:{game_id}", awarded_at=awarded_at,
    )


def _blackjack_join_evidence(session, uid, start, stop):
    dealer = session.execute(select(BlackjackGameRecord.id, BlackjackGameRecord.group_chat_id, BlackjackGameRecord.created_at)
        .where(BlackjackGameRecord.dealer_user_id == uid, BlackjackGameRecord.created_at.between(start, stop))
        .order_by(BlackjackGameRecord.created_at, BlackjackGameRecord.id).limit(1)).first()
    if dealer:
        yield dealer
    # Seat stakes carry their actual payment time. Old free queues and seats
    # without a timestamp cannot be reconstructed from the wallet.
    stakes = session.execute(select(BalanceTransactionRecord.memo, BalanceTransactionRecord.occurred_at)
        .where(BalanceTransactionRecord.user_id == uid, BalanceTransactionRecord.source == "blackjack_stake",
               BalanceTransactionRecord.amount < 0, BalanceTransactionRecord.occurred_at.between(start, stop))
        .order_by(BalanceTransactionRecord.occurred_at, BalanceTransactionRecord.id))
    for memo, at in stakes:
        if not memo:
            continue
        is_public_table = memo.startswith("bj3:")
        identity = memo.split(":", 2)[1] if is_public_table else memo.partition(" ")[0]
        try:
            game_id = UUID(identity)
        except ValueError:
            continue
        if is_public_table:
            game = session.get(BlackjackGameRecord, game_id)
            role = (game.runtime or {}).get("people", {}).get(str(uid), {}).get("role", "") if game else ""
            if not role.startswith("闲家"):
                continue
            first_stake = session.scalar(select(BalanceTransactionRecord.occurred_at)
                .where(BalanceTransactionRecord.user_id == uid, BalanceTransactionRecord.source == "blackjack_stake",
                       BalanceTransactionRecord.amount < 0, BalanceTransactionRecord.memo.like(f"bj3:{game_id}:%"))
                .order_by(BalanceTransactionRecord.occurred_at).limit(1))
            if first_stake == at:
                yield game_id, game.group_chat_id, at
                break
        else:
            _, _, label = memo.partition(" ")
            if label == "首手底注" or (label.startswith("闲家") and label.endswith(" 底注")):
                game = session.get(BlackjackGameRecord, game_id)
                if game:
                    yield game_id, game.group_chat_id, at
                    break


def reconcile_joins(session, player, at):
    if not current_plan(player.rules) or newcomer.user_is_blocked(session, player.user_id):
        return []
    uid = player.user_id
    missing = {slot for slot in ("v2:4-1", "v2:4-2") if session.get(NewcomerTask, (uid, slot)) is None}
    candidates = {slot: [] for slot in missing}
    for member, (kind, game, fk, timestamp) in REGISTRATIONS.items():
        slot = _join_slot(kind)
        if slot not in missing:
            continue
        joined_at = getattr(member, timestamp)
        first = session.execute(select(game.id, game.group_chat_id, joined_at)
            .join(member, getattr(member, fk) == game.id)
            .where(member.user_id == uid, joined_at.between(player.started_at, at))
            .order_by(joined_at, game.id).limit(1)).first()
        if first:
            game_id, group_id, joined = first
            candidates[slot].append((joined, kind, game_id, group_id))
    if "v2:4-1" in missing:
        for game_id, group_id, joined in _blackjack_join_evidence(session, uid, player.started_at, at):
            candidates["v2:4-1"].append((joined, "blackjack", game_id, group_id))
    notices = []
    for slot in sorted(candidates):
        if candidates[slot]:
            joined, kind, game_id, group_id = min(candidates[slot])
            notices.extend(_credit_join(session, kind, game_id, group_id, uid, joined, awarded_at=at))
    return notices


def observe(repo, session):
    """Install once on repository sessions, including scheduled job sessions."""
    if session.info.get("newcomer_games_observed"):
        return
    session.info["newcomer_games_observed"] = True

    @event.listens_for(session, "before_flush")
    def collect(current, context, instances):
        changes = current.info.setdefault("newcomer_game_changes", [])
        message = current.info.get("newcomer_inbound")
        for row in current.new | current.dirty:
            model = type(row)
            attrs = {attr.key for attr in inspect(row).attrs if attr.history.has_changes()}
            if registration := REGISTRATIONS.get(model):
                kind, game, fk, timestamp = registration
                if row in current.new or timestamp in attrs:
                    queue_join(current, kind, game, getattr(row, fk), row.user_id, getattr(row, timestamp))
            if isinstance(row, BlackjackGameRecord) and row.rules_version == 1 and message and message.content.strip() in {"/要牌", "/停牌"}:
                state_history = inspect(row).attrs.state.history
                seat_history = inspect(row).attrs.current_seat.history
                deadline_history = inspect(row).attrs.deadline.history
                previous_state = state_history.deleted[0] if state_history.deleted else row.state
                previous_seat = seat_history.deleted[0] if seat_history.deleted else row.current_seat
                previous_deadline = deadline_history.deleted[0] if deadline_history.deleted else row.deadline
                if (attrs and previous_state == "playing" and previous_seat is not None
                        and previous_deadline is not None and message.received_at < previous_deadline):
                    changes.append(("blackjack_action", row, (message.sender_platform_id, previous_seat)))
            if model in GAMES and getattr(row, "finished_at", None) is not None:
                if "state" in attrs or "finished_at" in attrs:
                    changes.append(("finish", row, None))
            elif isinstance(row, KingGameRoundRecord) and "state" in attrs and row.state == "revealed":
                changes.append(("actor:king_game", row, row.king_user_id))
            elif isinstance(row, KingGameRecord) and message and message.content.strip() == "/继续":
                if "round_number" in attrs and row.round_number > 1:
                    changes.append(("king_continue", row, message.sender_platform_id))
            elif isinstance(row, LiarDiceRoundRecord):
                if "calls" in attrs and row.last_caller_user_id:
                    changes.append(("actor:liar_dice", row, row.last_caller_user_id))
                if "opener_user_id" in attrs and row.opener_user_id:
                    changes.append(("actor:liar_dice", row, row.opener_user_id))
            elif isinstance(row, TruthTradeAnswerRecord) and row.state in {"answered", "declined"}:
                if "state" in attrs or row in current.new:
                    changes.append(("truth_answer", row, row.user_id))
            elif isinstance(row, TruthTradeQuestionRecord):
                if row.content and "content" in attrs:
                    changes.append(("truth_question", row, None))
                elif message:
                    parts = message.content.strip().split(maxsplit=1)
                    command = parts[0] if parts else ""
                    if command in {"/问", "/问吧", "/问题"} and "state" in attrs:
                        changes.append(("truth_question", row, message.sender_platform_id))

    @event.listens_for(session, "after_soft_rollback")
    def discard_joins(current, rolled_back):
        pending = current.info.get(PENDING_JOINS, [])
        def survived(item):
            tx = item[0]
            while tx is not None:
                if tx is rolled_back:
                    return False
                tx = tx.parent
            return True
        pending[:] = [item for item in pending if survived(item)]

    @event.listens_for(session, "before_commit")
    def finish(current):
        process(repo, current)


def _actor(session, kind, game_id, uid):
    if session.get(NewcomerPlayer, uid) is None:
        return
    session.execute(conflict_insert(session, NewcomerGameActor).values(
        game_type=kind, game_id=game_id, user_id=uid, creator=False, played=True,
    ).on_conflict_do_update(
        index_elements=["game_type", "game_id", "user_id"], set_={"played": True},
    ))


def _manual_users(session, kind, game_id):
    return set(session.scalars(select(NewcomerGameActor.user_id).where(
        NewcomerGameActor.game_type == kind, NewcomerGameActor.game_id == game_id,
        NewcomerGameActor.played.is_(True),
    )))


def record_creator(session, kind, game_id, uid):
    """Freeze host identity at successful creation before rosters can change."""
    if session.get(NewcomerPlayer, uid) is None:
        return
    session.execute(conflict_insert(session, NewcomerGameActor).values(
        game_type=kind, game_id=game_id, user_id=uid, creator=True, played=False,
    ).on_conflict_do_nothing(index_elements=["game_type", "game_id", "user_id"]))


def _qualified_users(session, kind, game):
    gid = game.id
    if kind == "texas_holdem":
        return set(session.scalars(select(TexasHoldemActionRecord.user_id).where(
            TexasHoldemActionRecord.game_id == gid,
            TexasHoldemActionRecord.inbound_message_id.is_not(None),
            TexasHoldemActionRecord.action.in_(("check", "call", "raise", "all_in", "fold")),
        )))
    if kind == "blackjack" and game.rules_version in {2, 3}:
        return {UUID(uid) for payload in session.scalars(select(BlackjackHandRecord.payload).where(
            BlackjackHandRecord.game_id == gid, BlackjackHandRecord.settled_at.is_not(None),
        )) if not payload.get("void") for uid in payload.get("manual_users", [])}
    if kind in {"king_game", "liar_dice", "truth_trade", "blackjack"}:
        return _manual_users(session, kind, gid)
    if kind == "number_bomb":
        return set(session.scalars(select(NumberBombRoundPlayerRecord.user_id).join(
            NumberBombRoundRecord, NumberBombRoundPlayerRecord.round_id == NumberBombRoundRecord.id,
        ).where(NumberBombRoundRecord.game_id == gid, NumberBombRoundRecord.state == "settled",
                NumberBombRoundPlayerRecord.submitted_number.is_not(None))))
    if kind == "blame_bomb":
        return set(session.scalars(select(BlameGameTransferRecord.from_user_id).where(
            BlameGameTransferRecord.game_id == gid)))
    if kind == "undercover":
        return set(session.scalars(select(UndercoverVoteRecord.voter_user_id).where(
            UndercoverVoteRecord.game_id == gid)))
    if kind == "never_have_i_ever":
        users = set(session.scalars(select(NeverHaveIEverRoundRecord.speaker_user_id).where(
            NeverHaveIEverRoundRecord.game_id == gid,
            NeverHaveIEverRoundRecord.state == "settled",
            NeverHaveIEverRoundRecord.statement.is_not(None),
        )))
        users.update(session.scalars(select(NeverHaveIEverResponseRecord.user_id).join(
            NeverHaveIEverRoundRecord, NeverHaveIEverResponseRecord.round_id == NeverHaveIEverRoundRecord.id,
        ).where(NeverHaveIEverRoundRecord.game_id == gid,
                NeverHaveIEverRoundRecord.state == "settled",
                NeverHaveIEverResponseRecord.choice.in_(("deduct", "keep")))))
        return users
    return set()


def _creator(session, kind, game):
    if kind == "blackjack":
        return game.dealer_user_id
    if hasattr(game, "creator_user_id"):
        return game.creator_user_id
    if hasattr(game, "host_user_id"):
        return game.host_user_id
    if kind in {"number_bomb", "undercover"}:
        return session.scalar(select(NewcomerGameActor.user_id).where(
            NewcomerGameActor.game_type == ("undercover_session" if kind == "undercover" else kind),
            NewcomerGameActor.game_id == (game.session_id if kind == "undercover" else game.id),
            NewcomerGameActor.creator.is_(True),
        ).limit(1))
    return None


def _normal(kind, game):
    if kind == "blackjack":
        return game.state == "finished"
    if kind == "hide_and_seek":
        return game.state in {"won", "found"} and game.selected_number is not None
    if kind == "memory_assessment":
        return game.mode == "single" and game.state in {"settled", "failed", "collected"}
    if kind in {"texas_holdem", "blame_bomb"}:
        return game.state == "settled" and game.settlement_complete
    if kind in {"king_game", "liar_dice", "never_have_i_ever"}:
        return game.state == "completed"
    if kind == "truth_trade":
        return game.state == "finished" and game.settled_rounds > 0 and game.finish_reason not in {
            "forced_ended", "admin_forced", "admin_abort",
        }
    if kind == "number_bomb":
        return game.state == "ended" and game.finish_reason not in {
            "empty_signup", "forced_ended", "admin_abort", "board_force_end", "forced", "admin_forced",
        }
    return kind == "undercover" and game.state == "settled"


def _credit_finished(session, kind, game):
    if not _normal(kind, game):
        return
    if kind in {"hide_and_seek", "memory_assessment"}:
        if kind == "hide_and_seek":
            uid = game.user_id
        else:
            answered = session.scalar(select(MemoryAssessmentRoundRecord.id).where(
                MemoryAssessmentRoundRecord.game_id == game.id,
                MemoryAssessmentRoundRecord.state.in_(("answered", "failed")),
            ).limit(1))
            if answered is None:
                return
            uid = session.scalar(select(MemoryAssessmentParticipantRecord.user_id).where(
                MemoryAssessmentParticipantRecord.game_id == game.id))
        if uid:
            session.info.setdefault("newcomer_notice_contexts", {})[uid] = (game.group_chat_id, game.finished_at)
            credit_single(session, uid, game.finished_at, f"solo:{kind}:{game.id}", kind)
        return
    slot = "2-5" if kind == "texas_holdem" else "2-4"
    current_task = "v2:4-2" if kind == "texas_holdem" else "v2:4-1"
    creator = _creator(session, kind, game)
    group_id = (
        session.get(UndercoverSessionRecord, game.session_id).group_chat_id
        if kind == "undercover" else game.group_chat_id
    )
    for uid in sorted(_qualified_users(session, kind, game), key=str):
        session.info.setdefault("newcomer_notice_contexts", {})[uid] = (group_id, game.finished_at)
        evidence = f"game:{kind}:{game.id}"
        newcomer.record_task(session, uid, slot, game.finished_at, evidence, current_task=current_task)
        if uid == creator:
            newcomer.record_task(session, uid, "4-1", game.finished_at, evidence, current_task="v2:4-5")


def process(repo, session, *, deliver_notices=True):
    """Flush gameplay changes and settle queued facts before outgoing replies."""
    if session.info.get("newcomer_games_processing"):
        return
    session.info["newcomer_games_processing"] = True
    token = repo._active_session.set(session)
    try:
        session.flush()
        if not session.in_nested_transaction():
            joins = session.info.pop(PENDING_JOINS, ())
            for _, kind, model, game_id, uid, at in sorted(joins, key=lambda item: (str(item[4]), item[5])):
                game = session.get(model, game_id)
                if game:
                    _credit_join(session, kind, game_id, game.group_chat_id, uid, at)
        changes = session.info.pop("newcomer_game_changes", [])
        finals = {}
        for action, row, actor in changes:
            if action == "finish":
                finals[(type(row), row.id)] = row
            elif action.startswith("actor:"):
                _actor(session, action.partition(":")[2], row.game_id, actor)
            elif action == "truth_answer":
                question = session.get(TruthTradeQuestionRecord, row.question_id)
                if question:
                    _actor(session, "truth_trade", question.game_id, actor)
            elif action == "truth_question":
                player = session.get(TruthTradePlayerRecord, row.asker_player_id)
                if player and (actor is None or session.scalar(select(UserRecord.platform_id).where(UserRecord.id == player.user_id)) == actor):
                    _actor(session, "truth_trade", row.game_id, player.user_id)
            elif action == "blackjack_action":
                platform_id, seat = actor
                uid = session.scalar(select(UserRecord.id).where(UserRecord.platform_id == platform_id))
                wager = session.get(BlackjackWagerRecord, (row.id, uid)) if uid else None
                if uid and ((seat == 0 and uid == row.dealer_user_id)
                            or (wager is not None and not wager.is_side and wager.seat == seat)):
                    _actor(session, "blackjack", row.id, uid)
            elif action == "king_continue":
                uid = session.scalar(select(UserRecord.id).where(UserRecord.platform_id == actor))
                if uid:
                    _actor(session, "king_game", row.id, uid)
        session.flush()
        for row in finals.values():
            _credit_finished(session, GAMES[type(row)], row)
        if not deliver_notices or not session.info.get("newcomer_notices"):
            return
        current = session.info.get("newcomer_inbound")
        pending = session.info.get("newcomer_notices", {})
        for uid in list(pending):
            group_id, finished_at = session.info.get("newcomer_notice_contexts", {}).get(uid, (None, None))
            at = (session.info.get("newcomer_notice_times", {}).get(uid) or finished_at
                  or (current.received_at if current else beijing_now()))
            from .newcomer_integration import notice_group, take_notices
            group = notice_group(repo, session, uid, at, preferred_group_id=group_id)
            user = session.get(UserRecord, uid)
            if group and user:
                notice = take_notices(repo, user.platform_id, at, group_id=group.id)
                if not notice:
                    continue
                repo.enqueue_system_outbound(
                    f"{user.display_name}\n" + notice,
                    group_chat_id=group.id,
                    destination_chatroom_id=group.chatroom_id,
                )
    finally:
        repo._active_session.reset(token)
        session.info["newcomer_games_processing"] = False
