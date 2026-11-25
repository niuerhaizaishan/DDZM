from datetime import date, datetime, time, timedelta
from uuid import UUID

from sqlalchemy import case, distinct, func, literal, or_, select, union_all
from sqlalchemy.orm import Session

from .bot_accounts import BOT_PLATFORM_IDS
from .group_games import GROUP_GAME_LABELS
from .schema import (
    BEIJING,
    BalanceTransactionRecord,
    DailyCheckinRecord,
    DepartmentAllowanceRecord,
    GameParticipationRecord,
    GroupChatRecord,
    HideAndSeekGameRecord,
    InboundRecord,
    IntegrationGameRoundRecord,
    OutboundRecord,
    RandomEventDetailRecord,
    RandomEventParticipantRecord,
    RandomEventRecord,
    ReferralRecord,
    UserRecord,
    WorkerInstanceRecord,
)


SYSTEM_CREDITS = frozenset({
    "onboarding", "checkin", "checkin_backfill", "season_title_daily",
    "weekly_attendance", "activity_reward", "workstation_income", "board_bonus",
    "random_event", "random_event_submission_approval",
    "memory_assessment_single_reward", "birthday_gift", "estrus_climax_reward",
    "hide_and_seek_win", "shop_scratch", "shop_gift", "shop_compensation", "api_grant",
    "dept_checkin", "dept_event", "dept_game_host", "dept_game_play",
    "dept_chat", "dept_referral", "dept_dark_market", "dept_submission",
})
SYSTEM_DEBITS = frozenset({
    "shop", "shop_purchase", "equipment_purchase", "workstation_upgrade",
    "promotion", "profile_edit", "profile_image_edit", "black_history_record",
    "black_history_delete", "dark_market_sale_fee", "hide_and_seek_penalty", "api_deduct",
})


def build_operations_report(
    session: Session, now: datetime, days: int, group_chat_id: UUID | None
) -> dict | None:
    today = now.astimezone(BEIJING).date()
    first_day = today - timedelta(days=days - 1)
    start = datetime.combine(first_day, time.min, BEIJING)
    groups = session.scalars(select(GroupChatRecord).order_by(GroupChatRecord.name)).all()
    selected = next((group for group in groups if group.id == group_chat_id), None)
    if group_chat_id is not None and selected is None:
        return None
    company = selected is None
    scope = [group for group in groups if "测试" not in group.name] if company else [selected]
    group_ids = [group.id for group in scope]
    rooms = [group.chatroom_id for group in scope if group.chatroom_id]
    employee = UserRecord.platform_id.not_in(BOT_PLATFORM_IDS)
    postgres = session.get_bind().dialect.name == "postgresql"

    def day(column):
        return func.date(func.timezone("Asia/Shanghai", column) if postgres else column)

    def in_range(column):
        return column.between(start, now)

    daily = {}
    for offset in range(days):
        key = (first_day + timedelta(days=offset)).isoformat()
        daily[key] = {
            "date": key, "active": 0, "chat": 0, "games": 0, "events": 0,
            "checkins": 0 if company else None, "new_employees": 0 if company else None,
            "linked_joins": 0, "attributed": 0, "referral_payments": 0, "referral_coins": 0,
            "event_signups": 0, "event_qualified": 0, "event_completions": 0,
            "issued": 0 if company else None, "recovered": 0 if company else None,
            "other_in": 0 if company else None, "other_out": 0 if company else None,
        }

    def update_daily(query):
        for row in session.execute(query).mappings():
            daily[str(row["day"])].update(
                {key: int(value or 0) for key, value in row.items() if key != "day"}
            )

    inbound = InboundRecord
    content = func.ltrim(inbound.content, " \t\r\n　")
    chats = (
        select(day(inbound.received_at).label("day"), UserRecord.id.label("user_id"),
               literal("chat").label("kind"))
        .select_from(inbound).join(UserRecord, UserRecord.platform_id == inbound.sender_platform_id)
        .where(employee, in_range(inbound.received_at), inbound.source_type == "group",
               inbound.group_chat_id.in_(group_ids), inbound.status == "accepted",
               inbound.content_type.in_(("text", "image")), content != "",
               ~content.startswith("/"), ~content.startswith("／"))
        .distinct()
    )
    participation = GameParticipationRecord
    hide_and_seek = HideAndSeekGameRecord
    group_games = union_all(
        select(participation.game_type, participation.game_id, participation.user_id,
               participation.completed_at)
        .where(in_range(participation.completed_at), participation.group_chat_id.in_(group_ids)),
        select(literal("hide_and_seek"), hide_and_seek.id, hide_and_seek.user_id,
               hide_and_seek.finished_at)
        .where(in_range(hide_and_seek.finished_at), hide_and_seek.group_chat_id.in_(group_ids),
               hide_and_seek.state.in_(("won", "found")), hide_and_seek.selected_number.is_not(None)),
    ).subquery()
    game = group_games.c
    games = (
        select(day(game.completed_at), game.user_id, literal("games"))
        .select_from(group_games)
        .join(UserRecord, UserRecord.id == game.user_id)
        .where(employee)
        .distinct()
    )
    detail = RandomEventDetailRecord
    event = RandomEventRecord
    events = (
        select(day(detail.occurred_at), detail.user_id, literal("events"))
        .join(event, event.id == detail.event_id).join(UserRecord, UserRecord.id == detail.user_id)
        .where(employee, in_range(detail.occurred_at), event.group_chat_id.in_(group_ids))
        .distinct()
    )
    activities = [chats, games, events]
    external = IntegrationGameRoundRecord
    if company:
        checkin = DailyCheckinRecord
        activities.extend([
            select(day(checkin.checked_in_at), checkin.user_id, literal("checkins"))
            .join(UserRecord, UserRecord.id == checkin.user_id)
            .where(employee, in_range(checkin.checked_in_at)),
            select(day(external.completed_at), external.user_id, literal("games"))
            .join(UserRecord, UserRecord.id == external.user_id)
            .where(employee, in_range(external.completed_at)).distinct(),
        ])
    activity = union_all(*activities).subquery()
    kinds = ["chat", "games", "events"] + (["checkins"] if company else [])
    update_daily(
        select(
            activity.c.day, func.count(distinct(activity.c.user_id)).label("active"),
            *(func.count(distinct(case((activity.c.kind == kind, activity.c.user_id)))).label(kind)
              for kind in kinds),
        ).group_by(activity.c.day)
    )

    referral = ReferralRecord
    referral_day = day(referral.joined_at)
    update_daily(
        select(
            referral_day.label("day"), func.count().label("linked_joins"),
            func.count(referral.inviter_user_id).label("attributed"),
            func.count(case((referral.amount > 0, 1))).label("referral_payments"),
            func.sum(referral.amount).label("referral_coins"),
        ).where(in_range(referral.joined_at), referral.chatroom_id.in_(rooms),
                or_(referral.inviter_name.is_not(None), referral.inviter_platform_id.is_not(None)))
        .group_by(referral_day)
    )
    participant = RandomEventParticipantRecord
    event_day = day(event.started_at)
    update_daily(
        select(event_day.label("day"), func.count().label("event_signups"),
               func.count(case((participant.rounds >= event.target_rounds, 1))).label("event_qualified"),
               func.count(participant.rewarded_at).label("event_completions"))
        .select_from(event).join(participant, participant.event_id == event.id)
        .join(UserRecord, UserRecord.id == participant.user_id)
        .where(employee, in_range(event.started_at), event.group_chat_id.in_(group_ids))
        .group_by(event_day)
    )

    game_rank = [
        {"name": GROUP_GAME_LABELS.get(kind, kind), "players": players, "completed": rounds, "unit": "局"}
        for kind, players, rounds in session.execute(
            select(game.game_type, func.count(distinct(game.user_id)), func.count(distinct(game.game_id)))
            .select_from(group_games)
            .join(UserRecord, UserRecord.id == game.user_id)
            .where(employee)
            .group_by(game.game_type)
        )
    ]
    allowances = []
    if company:
        joined_day = day(UserRecord.joined_at)
        update_daily(
            select(joined_day.label("day"), func.count().label("new_employees"))
            .where(employee, in_range(UserRecord.joined_at)).group_by(joined_day)
        )
        money = BalanceTransactionRecord
        money_day = day(money.occurred_at)
        issued = (money.amount > 0) & money.source.in_(SYSTEM_CREDITS)
        recovered = (money.amount < 0) & money.source.in_(SYSTEM_DEBITS)
        update_daily(
            select(
                money_day.label("day"),
                func.sum(case((issued, money.amount), else_=0)).label("issued"),
                func.sum(case((recovered, -money.amount), else_=0)).label("recovered"),
                func.sum(case(((money.amount > 0) & ~issued, money.amount), else_=0)).label("other_in"),
                func.sum(case(((money.amount < 0) & ~recovered, -money.amount), else_=0)).label("other_out"),
            ).join(UserRecord, UserRecord.id == money.user_id)
            .where(employee, in_range(money.occurred_at)).group_by(money_day)
        )
        allowance = DepartmentAllowanceRecord
        allowances = [
            {"kind": kind, "amount": int(amount)}
            for kind, amount in session.execute(
                select(allowance.kind, func.sum(allowance.amount))
                .join(UserRecord, UserRecord.id == allowance.user_id)
                .where(employee, in_range(allowance.created_at))
                .group_by(allowance.kind).order_by(func.sum(allowance.amount).desc())
            )
        ]
        game_rank.extend(
            {"name": f"第三方 · {kind}", "players": players, "completed": rounds, "unit": "轮"}
            for kind, players, rounds in session.execute(
                select(external.game_id, func.count(distinct(external.user_id)),
                       func.count(distinct(external.round_id)))
                .join(UserRecord, UserRecord.id == external.user_id)
                .where(employee, in_range(external.completed_at)).group_by(external.game_id)
            )
        )

    outbound = OutboundRecord
    outbound_scope = outbound.group_chat_id.in_(group_ids)
    if company:
        outbound_scope = or_(outbound_scope, outbound.group_chat_id.is_(None))
    pending, in_flight, oldest = session.execute(
        select(func.count(case((outbound.status == "pending", 1))),
               func.count(case((outbound.status == "leased", 1))),
               func.min(outbound.created_at))
        .where(outbound_scope, outbound.status.in_(("pending", "leased")))
    ).one()
    failed = session.scalar(
        select(func.count()).select_from(outbound)
        .where(outbound_scope, outbound.status == "failed",
               outbound.updated_at >= now - timedelta(hours=24), outbound.updated_at <= now)
    )
    worker = session.scalar(select(WorkerInstanceRecord).order_by(
        WorkerInstanceRecord.recorded_at.desc()
    ).limit(1))

    return {
        "generated_at": now,
        "groups": [{"id": group.id, "name": group.name} for group in groups],
        "company": company,
        "days": list(daily.values()),
        "games": sorted(game_rank, key=lambda row: (-row["players"], -row["completed"], row["name"])),
        "allowances": allowances,
        "referral_coverage_gap": first_day <= date(2026, 11, 24) and today >= date(2026, 11, 20),
        "health": {
            "pending": pending, "in_flight": in_flight, "failed_24h": failed,
            "oldest_wait_seconds": None if oldest is None else max(0, int((now - oldest).total_seconds())),
            "heartbeat_age_seconds": None if worker is None else max(0, int((now - worker.recorded_at).total_seconds())),
            "worker_state": None if worker is None else worker.login_state,
            "bot_delivery_state": None if worker is None else worker.bot_delivery_state,
            "listening": None if worker is None else worker.listening,
        },
    }
