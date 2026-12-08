"""Bridge confirmed command outcomes and one-time welcomes to the challenge ledger."""

from uuid import UUID

from sqlalchemy import select

from . import newcomer
from .chinese_input import canonicalize_command_content
from .schema import GroupChatRecord, InboundRecord, PRIMARY_GROUP_CHAT_ID, ReferralRecord, UserRecord
from .newcomer_config import conflict_insert, name_is_blocked, task_groups
from .newcomer_models import NewcomerPendingWelcome, NewcomerPlayer, NewcomerWelcome


def command_fact(repo, platform_id, at, key, evidence=None, *, current_task=None, notice_group_id=None):
    with repo._session() as session:
        uid = session.scalar(select(UserRecord.id).where(UserRecord.platform_id == platform_id))
        if uid is None:
            return
        if notice_group_id is not None:
            session.info.setdefault("newcomer_notice_contexts", {})[uid] = (notice_group_id, at)
        evidence = str(evidence or f"{key}:{at.isoformat()}")
        if key.startswith("/"):
            from .newcomer_player import record_lookup
            record_lookup(session, uid, at, key, evidence)
            if current_task:
                newcomer.record_task(session, uid, current_task, at, evidence)
        else:
            newcomer.record_task(session, uid, key, at, evidence, current_task=current_task)


def _welcome_message(rules, name):
    total = (
        rules["task_reward"] * len(rules["task_labels"])
        + rules["stage_reward"] * len(task_groups(rules))
        + rules["graduation_reward"]
    )
    return rules["welcome_text"].format(hours=rules["hours"], total=total, title=rules["title"], name=name)


def _busy(repo, group_id):
    return (repo.active_random_event_state(group_id) in {"signup", "in_progress"}
            or repo.active_performance_state(group_id) is not None)


def flush_welcomes(repo, now):
    with repo.transaction(), repo._session() as session:
        rules = newcomer.settings(session)
        if not rules["enabled"] or not rules["welcome_enabled"]:
            return
        repo.lock_gameplay_order()
        rows = list(session.scalars(select(NewcomerPendingWelcome)
                    .order_by(NewcomerPendingWelcome.seen_at).with_for_update()))
        for row in rows:
            group = session.get(GroupChatRecord, row.group_id)
            joined = session.scalar(select(UserRecord.id).where(UserRecord.platform_id == row.platform_id))
            if (joined or name_is_blocked(rules, row.name)
                    or not group or group.deleted_at is not None or not group.listening_enabled
                    or not group.chatroom_id or (rules["group_ids"] and str(group.id) not in rules["group_ids"])):
                session.delete(row)
                continue
            if _busy(repo, group.id):
                continue
            if newcomer.claim_welcome(session, row.platform_id, now):
                text = _welcome_message(rules, row.name)
                repo.enqueue_system_outbound(text, group_chat_id=group.id,
                                             destination_chatroom_id=group.chatroom_id)
            session.delete(row)


def welcome(repo, message, stored_id, group_id):
    system = message.content_type == "system"
    metadata = message.metadata if isinstance(message.metadata, dict) else {}
    referral = metadata.get("referral")
    referral = referral if isinstance(referral, dict) else {}
    platform_id = referral.get("newcomer_id") if system else message.sender_platform_id
    if not isinstance(platform_id, str) or not platform_id.strip() or len(platform_id) > 255 or not group_id:
        return None
    platform_id = platform_id.strip()
    with repo._session() as session:
        rules = newcomer.settings(session)
        if not rules["enabled"] or not rules["welcome_enabled"]:
            return None
        if rules["group_ids"] and str(group_id) not in rules["group_ids"]:
            return None
        start = rules.get("starts_at")
        if start:
            from datetime import datetime
            if message.received_at < datetime.fromisoformat(start):
                return None
        if session.get(NewcomerWelcome, platform_id) is not None:
            return None
        known = session.scalar(select(UserRecord.id).where(UserRecord.platform_id == platform_id))
        if known is not None:
            return None
        name = referral.get("newcomer") if system else session.scalar(
            select(ReferralRecord.newcomer_name).where(ReferralRecord.newcomer_platform_id == platform_id))
        content = canonicalize_command_content(message.content).strip().split(maxsplit=1)
        join_name = content[1] if not system and len(content) == 2 and content[0] == "/入职" else None
        pending = session.get(NewcomerPendingWelcome, platform_id)
        if name_is_blocked(rules, name, join_name, pending.name if pending else None):
            if pending:
                session.delete(pending)
            return None
        if not system and start:
            seen = session.scalar(select(InboundRecord.id).where(
                InboundRecord.sender_platform_id == platform_id,
                InboundRecord.source_type == "group",
                InboundRecord.content_type != "system",
                InboundRecord.id != stored_id,
                InboundRecord.received_at < datetime.fromisoformat(start),
            ).limit(1))
            if seen:
                return None
        name = str(name or "新同事")[:80]
        repo.lock_gameplay_order()
        if _busy(repo, group_id):
            session.execute(conflict_insert(session, NewcomerPendingWelcome).values(
                platform_id=platform_id, group_id=group_id, name=name, seen_at=message.received_at,
            ).on_conflict_do_nothing(index_elements=["platform_id"]))
            return None
        pending = session.get(NewcomerPendingWelcome, platform_id)
        if pending:
            name = pending.name
            session.delete(pending)
        if not newcomer.claim_welcome(session, platform_id, message.received_at):
            return None
        return _welcome_message(rules, name)


def notice_group(repo, session, uid, at, *, preferred_group_id=None):
    """Resolve a usable group without sending task receipts into private chats."""
    def usable(group_id):
        try:
            group = session.get(GroupChatRecord, UUID(str(group_id))) if group_id else None
        except ValueError:
            return None
        return group if (group and group.deleted_at is None and group.listening_enabled
                         and group.chatroom_id) else None

    group = usable(preferred_group_id)
    if group:
        return group
    inbound = session.info.get("newcomer_inbound")
    user = session.get(UserRecord, uid)
    if inbound and user and inbound.sender_platform_id == user.platform_id and inbound.source_type == "group":
        group = repo.resolve_enabled_group_chat(inbound.chatroom_id) if inbound.chatroom_id else None
        if group:
            return group
    player = session.get(NewcomerPlayer, uid)
    group = usable(player.choices.get("notice_group_id")) if player else None
    if group:
        return group
    # Older challenges did not save their enrollment group. Recover from
    # actual group messages, including players migrated from the old plan.
    if user:
        group = session.scalar(select(GroupChatRecord).join(
            InboundRecord, InboundRecord.group_chat_id == GroupChatRecord.id,
        ).where(InboundRecord.sender_platform_id == user.platform_id,
                InboundRecord.source_type == "group", InboundRecord.received_at <= at,
                GroupChatRecord.deleted_at.is_(None), GroupChatRecord.listening_enabled.is_(True),
                GroupChatRecord.chatroom_id.is_not(None))
            .order_by(InboundRecord.received_at.desc(), InboundRecord.id.desc()).limit(1))
        if group:
            return group
    return usable(PRIMARY_GROUP_CHAT_ID)


def take_notices(repo, platform_id, at, *, group_id=None):
    from .newcomer_player import next_hint
    with repo._session() as session:
        pending = session.info.get("newcomer_notices", {})
        if not pending:
            return ""
        uid = session.scalar(select(UserRecord.id).where(UserRecord.platform_id == platform_id))
        lines = pending.pop(uid, [])
        if not lines:
            return ""
        from .newcomer_availability import Availability
        inbound = session.info.get("newcomer_inbound")
        if group_id is None:
            group = repo.resolve_enabled_group_chat(inbound.chatroom_id) if inbound and inbound.source_type == "group" and inbound.chatroom_id else None
            group_id = group.id if group else None
        employee = session.get(UserRecord, uid)
        available = Availability(repo, session, employee, at, group_id)
        hint = next_hint(session, uid, at, available=available, force=True)
        if hint:
            lines = [*lines, hint]
        return "\n".join(lines)
