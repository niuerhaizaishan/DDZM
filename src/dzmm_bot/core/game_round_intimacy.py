"""Atomic intimacy receipts for completed gameplay rounds, never historical scans."""
from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import event, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from .schema import IntimacyRecord, RelationshipControlRecord, RelationshipIntimacyEventRecord

ROUND_GAME_TYPES = frozenset({"king_game", "liar_dice", "truth_trade", "never_have_i_ever", "number_bomb", "texas_holdem"})
_PENDING = "game_round_intimacy_pending"


def _award_pending(session: Session, pending) -> None:
    control = session.scalar(select(RelationshipControlRecord).where(
        RelationshipControlRecord.id == 1,
    ).execution_options(populate_existing=True))
    settings = control.settings if control else {}
    amount = int(settings.get("game_intimacy_gain", 1)) if settings.get("growth_enabled", True) else 0
    dialect = session.get_bind().dialect.name
    if dialect not in {"sqlite", "postgresql"}:
        raise ValueError(f"unsupported database dialect: {dialect}")
    insert = pg_insert if dialect == "postgresql" else sqlite_insert
    work = []
    for order, (transaction, ids, source_key, at) in enumerate(pending):
        for index, left in enumerate(ids):
            for right in ids[index + 1:]:
                pair = f"{left}:{right}"
                work.append((pair, order, left, right, source_key, at))
    # Pair locks always follow the same global order, including multi-round jobs.
    for pair, order, left, right, source_key, at in sorted(work, key=lambda row: (row[0], row[1])):
        claimed = session.scalar(insert(RelationshipIntimacyEventRecord).values(
            pair=pair, source="game", source_key=source_key, gain=0, created_at=at,
        ).on_conflict_do_nothing(index_elements=["source", "source_key", "pair"]).returning(RelationshipIntimacyEventRecord.id))
        if claimed is None or amount <= 0:
            continue
        session.execute(insert(IntimacyRecord).values(
            pair=pair, user_a=left, user_b=right, value=0,
        ).on_conflict_do_nothing(index_elements=["pair"]))
        row = session.scalar(select(IntimacyRecord).where(IntimacyRecord.pair == pair).with_for_update().execution_options(populate_existing=True))
        gain = min(amount, max(0, 100 - int(row.value)))
        if gain:
            row.value += gain
            row.last_growth_at = at
        session.execute(update(RelationshipIntimacyEventRecord).where(
            RelationshipIntimacyEventRecord.id == claimed,
        ).values(gain=gain))


def record_round_intimacy(session: Session, game_type: str, game_id: UUID, round_id,
                          user_ids: Sequence[UUID], completed_at: datetime) -> None:
    """Queue one completed unit in its settlement transaction.

    Award last, after game wallets, participation FKs and newcomer rewards flush.
    Rollback removes both the round and its receipts. A zero receipt records
    disabled/capped rounds so enabling growth later cannot replay them.
    """
    if game_type not in ROUND_GAME_TYPES or round_id is None:
        raise ValueError("a known game and stable round identity are required")
    ids = sorted(set(user_ids), key=str)
    if len(ids) < 2:
        return
    source_key = f"{game_type}:{game_id}:round:{round_id}"
    if len(source_key) > 128:
        raise ValueError("round receipt identity is too long")
    transaction = session.get_nested_transaction() or session.get_transaction()
    if transaction is None:
        raise ValueError("round intimacy requires a settlement transaction")
    session.info.setdefault(_PENDING, {}).setdefault(source_key, (transaction, ids, source_key, completed_at))
    if session.info.get("game_round_intimacy_observed"):
        return
    session.info["game_round_intimacy_observed"] = True

    @event.listens_for(session, "before_commit")
    def award(current):
        if current.in_nested_transaction():
            return
        current.flush()
        pending = current.info.pop(_PENDING, {})
        if pending:
            _award_pending(current, list(pending.values()))

    @event.listens_for(session, "after_soft_rollback")
    def discard(current, previous_transaction):
        pending = current.info.get(_PENDING, {})
        for key, item in list(pending.items()):
            transaction = item[0]
            while transaction is not None:
                if transaction is previous_transaction:
                    pending.pop(key, None)
                    break
                transaction = transaction.parent
