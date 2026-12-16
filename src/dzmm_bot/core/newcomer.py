"""The challenge is paid from business evidence inside the caller's transaction."""
from calendar import monthrange
from copy import deepcopy
from datetime import datetime, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import or_, select

from .newcomer_config import (
    CURRENT_TASKS, DIRECTIONS, TASKS, conflict_insert, current_plan, group_applies,
    locked_settings, name_is_blocked, save_settings, settings, task_groups, task_numbers, with_current_copy,
)
from .newcomer_models import (
    NewcomerExtension, NewcomerOutage, NewcomerPlayer, NewcomerReward,
    NewcomerTask, NewcomerWelcome,
)
from .schema import (
    BEIJING, AuditEventRecord, BalanceTransactionRecord, DepartmentRecord, DepartmentRequestRecord,
    HonorAwardRecord, ReferralRecord, UserRecord, beijing_now,
)


def _id(user):
    return user.id if isinstance(user, UserRecord) else UUID(str(user))


def _player(session, user, lock=False):
    uid = _id(user)
    if not lock:
        return session.get(NewcomerPlayer, uid)
    # Gameplay can lock the employee for its own balance updates first. Follow
    # that order here as well, including administrative reward reconciliation.
    if session.get(NewcomerPlayer, uid) is None:
        return None
    session.scalar(select(UserRecord).where(UserRecord.id == uid).with_for_update()
                   .execution_options(populate_existing=True))
    return session.scalar(select(NewcomerPlayer).where(NewcomerPlayer.user_id == uid)
                          .with_for_update().execution_options(populate_existing=True))


def claim_welcome(session, platform_id, at):
    if not platform_id:
        return False
    result = session.execute(conflict_insert(session, NewcomerWelcome)
        .values(platform_id=platform_id, welcomed_at=at)
        .on_conflict_do_nothing(index_elements=["platform_id"]).returning(NewcomerWelcome.platform_id))
    return result.scalar_one_or_none() is not None


def user_is_blocked(session, user, *, config=None):
    employee = session.get(UserRecord, _id(user))
    if employee is None:
        return False
    config = settings(session) if config is None else config
    if not config["blocked_name_prefixes"]:
        return False
    nickname = employee.platform_nickname
    if not nickname:
        nickname = session.scalar(select(ReferralRecord.newcomer_name).where(
            ReferralRecord.newcomer_platform_id == employee.platform_id))
    return name_is_blocked(config, employee.display_name, nickname)


def enroll(session, user, at, *, group_id=None):
    config = settings(session)
    if not group_applies(config, group_id, at):
        return []
    employee = session.get(UserRecord, _id(user))
    # The only caller is the successful new-employee branch. This guard also
    # prevents accidentally opening an account on a later command or re-join.
    if employee is None or employee.joined_at != at or user_is_blocked(session, employee, config=config):
        return []
    deadline = at + timedelta(hours=config["hours"])
    inserted = session.execute(conflict_insert(session, NewcomerPlayer).values(
        user_id=employee.id, started_at=at, deadline=deadline, base_deadline=deadline,
        rules=config, reminders=True,
        choices={"notice_group_id": str(group_id)} if group_id else {},
    ).on_conflict_do_nothing(index_elements=["user_id"]).returning(NewcomerPlayer.user_id))
    if inserted.scalar_one_or_none() is None:
        return []
    return record_task(session, employee.id, "1-1", at, f"enroll:{employee.id}", current_task="v2:1-1")


def record_task(session, user, task_id, at, evidence, *, method="primary", exclusive_key=None, current_task=None, awarded_at=None):
    if (task_id not in TASKS and task_id not in CURRENT_TASKS) or not evidence:
        raise ValueError("未知任务或缺少完成凭据")
    player = _player(session, user, lock=True)
    if player is None or at < player.started_at:
        return []
    if user_is_blocked(session, player.user_id):
        return []
    if current_task and current_plan(player.rules):
        task_id = current_task
    if method not in player.rules["routes"].get(task_id, ()):
        return []
    evidence = str(evidence)
    if exclusive_key is None and evidence.startswith("solo:"):
        exclusive_key = evidence
    existing = session.get(NewcomerTask, (player.user_id, task_id))
    if existing and at >= existing.occurred_at:
        return []
    if exclusive_key and session.scalar(select(NewcomerTask.task_id).where(
        NewcomerTask.user_id == player.user_id, NewcomerTask.exclusive_key == exclusive_key,
        NewcomerTask.task_id != task_id,
    ).limit(1)):
        return []
    if existing:
        # Recovery may deliver an earlier successful action after we saw a
        # later one. Preserve the earliest authoritative deadline evidence.
        existing.occurred_at, existing.evidence, existing.method = at, evidence, method
        existing.exclusive_key = exclusive_key
    else:
        session.add(NewcomerTask(user_id=player.user_id, task_id=task_id, occurred_at=at,
                                 evidence=evidence, method=method, exclusive_key=exclusive_key))
    session.flush()
    awarded_at = awarded_at or at
    notices = _settle(session, player, awarded_at)
    if not existing and f"task:{task_id}" not in _receipts(session, player.user_id):
        label = with_current_copy(player.rules)["task_labels"][task_id]
        notice = f"新手任务「{label}」已完成，奖励将在对应阶段解锁后到账。"
        _queue_notices(session, player.user_id, awarded_at, [notice])
        notices.append(notice)
    return notices


def _queue_notices(session, uid, at, messages):
    session.info.setdefault("newcomer_notices", {}).setdefault(uid, []).extend(messages)
    session.info.setdefault("newcomer_notice_times", {})[uid] = at


def _award_title(session, employee, title, at):
    issued_at = at.astimezone(BEIJING)
    year, month_index = divmod(issued_at.year * 12 + issued_at.month, 12)
    month = month_index + 1
    expires_at = issued_at.replace(year=year, month=month,
                                   day=min(issued_at.day, monthrange(year, month)[1]))
    award = HonorAwardRecord(
        id=uuid4(), title_key="newcomer:" + sha256(title.encode()).hexdigest()[:48],
        title_name=title, user_id=employee.id, winner_name=employee.display_name,
        valid_from=issued_at, expires_at=expires_at, sort_order=1000, public_score=False, source="newcomer",
        source_details={"actor": "新手毕业挑战", "reason": "限时完成全部新手任务"},
    )
    session.add(award)
    session.add(AuditEventRecord(event_type="honor_newcomer_grant", actor="新手毕业挑战",
        payload={"user_id": str(employee.id), "award_id": str(award.id), "title": title,
                 "reason": "限时完成全部新手任务", "expires_at": expires_at.isoformat()}, created_at=at))
    session.flush()
    return award


def _receipts(session, uid):
    return {row.reward_key: row for row in session.scalars(select(NewcomerReward).where(
        NewcomerReward.user_id == uid))}


def _tasks(session, uid):
    return {row.task_id: row for row in session.scalars(select(NewcomerTask).where(
        NewcomerTask.user_id == uid))}


def _department_credit(session, player, at, tasks, task_id):
    employee = session.get(UserRecord, player.user_id)
    department = session.get(DepartmentRecord, employee.department_id) if employee.department_id else None
    if department and not department.is_default:
        occurred = employee.last_department_changed_at or at
        evidence = f"department:{department.id}"
    else:
        request = session.scalar(select(DepartmentRequestRecord).where(
            DepartmentRequestRecord.applicant_id == employee.id,
            DepartmentRequestRecord.state == "pending", DepartmentRequestRecord.expires_at > at,
            DepartmentRequestRecord.requested_at <= at,
        ).limit(1))
        if not request:
            return
        occurred, evidence = request.requested_at, f"department-request:{request.id}"
    row = NewcomerTask(user_id=employee.id, task_id=task_id, occurred_at=max(occurred, player.started_at),
                       method="primary", evidence=evidence)
    session.add(row)
    tasks[row.task_id] = row


def _claim_key(rules, key):
    return f"v2:{key}" if current_plan(rules) else key


def _settle(session, player, at):
    if user_is_blocked(session, player.user_id):
        return []
    employee = session.get(UserRecord, player.user_id)
    task_labels = with_current_copy(player.rules)["task_labels"]
    tasks = {key: row for key, row in _tasks(session, player.user_id).items() if key in task_labels}
    receipts = _receipts(session, player.user_id)
    notices = []
    graduation_key = _claim_key(player.rules, "graduation")
    department_task = "v2:3-3" if current_plan(player.rules) else "4-3"

    def pay(key, amount, name):
        if key in receipts:
            return
        tx_id = None
        if amount:
            # The employee row is held until the surrounding transaction commits.
            employee.balance += amount
            tx_id = uuid4()
            session.add(BalanceTransactionRecord(id=tx_id, user_id=employee.id, amount=amount,
                source="newcomer_reward", memo=name, occurred_at=at))
            session.flush()
        award = _award_title(session, employee, player.rules["title"], at) if key == graduation_key else None
        receipt = NewcomerReward(user_id=employee.id, reward_key=key, amount=amount,
                                 paid_at=at, transaction_id=tx_id, award_id=award.id if award else None)
        session.add(receipt)
        receipts[key] = receipt
        message = f"{name}，奖励{amount}摸鱼币。"
        if award:
            message += (f" 获得称号「{award.title_name}」，有效期一个月（至 {award.expires_at:%Y-%m-%d %H:%M}）。"
                        "发送 /我的称号 查看。")
        notices.append(message)

    for stage, (stage_name, members) in enumerate(task_groups(player.rules), 1):
        if department_task in members and department_task not in tasks:
            _department_credit(session, player, at, tasks, department_task)
        for key in members:
            if key in tasks:
                pay(f"task:{key}", player.rules["task_reward"], f"新手任务「{task_labels[key]}」完成")
        if not all(k in tasks for k in members):
            break
        pay(_claim_key(player.rules, f"stage:{stage}"), player.rules["stage_reward"], f"新手阶段「{stage_name}」完成")
    else:
        if max(t.occurred_at for t in tasks.values()) <= player.deadline:
            pay(graduation_key, player.rules["graduation_reward"], "限时毕业成功")
    session.flush()
    if notices:
        _queue_notices(session, player.user_id, at, notices)
    return notices


def reconcile(session, user, at):
    player = _player(session, user, lock=True)
    if player is None:
        return []
    from .newcomer_games import reconcile_joins
    return reconcile_joins(session, player, at) + _settle(session, player, at)


def update_preferences(session, user, *, reminders=None, direction=None, choices=None):
    player = _player(session, user, lock=True)
    if not player:
        return
    if reminders is not None:
        player.reminders = reminders
    if direction is not None:
        if direction not in DIRECTIONS:
            raise ValueError("无效的新手方向")
        player.direction = direction
    if choices is not None:
        player.choices = {**player.choices, **deepcopy(choices)}
    session.flush()


def view(session, user, at, *, for_update=False):
    player = _player(session, user, lock=for_update)
    if not player:
        return None
    tasks = _tasks(session, player.user_id)
    receipts = _receipts(session, player.user_id)
    rules = with_current_copy(deepcopy(player.rules))
    groups = task_groups(rules)
    stages = {_claim_key(rules, f"stage:{n}"): n for n in range(1, len(groups) + 1)}
    graduation_key = _claim_key(rules, "graduation")
    graduation = receipts.get(graduation_key)
    current_receipts = {
        key: receipt for key, receipt in receipts.items()
        if key == graduation_key or key in stages
        or (key.startswith("task:") and key[5:] in rules["task_labels"])
    }
    award = session.get(HonorAwardRecord, graduation.award_id) if graduation and graduation.award_id else None
    return {
        "user_id": str(player.user_id), "started_at": player.started_at,
        "deadline": player.deadline, "base_deadline": player.base_deadline,
        "extension_seconds": int((player.deadline - player.base_deadline).total_seconds()),
        "expired": at > player.deadline and graduation is None,
        "completed": sorted(tasks.keys() & rules["task_labels"].keys()), "paid": sorted(current_receipts),
        "stage": next((n for key, n in stages.items() if key not in receipts), len(groups) + 1),
        "graduated": graduation is not None, "earned": sum(r.amount for r in current_receipts.values()),
        "graduation_title_expires_at": award.expires_at if award else None,
        "graduation_title_revoked": bool(award and award.revoked_at),
        "reminders": player.reminders, "direction": player.direction, "choices": deepcopy(player.choices),
        "task_labels": rules["task_labels"], "instructions": rules["instructions"], "rules": rules,
        "task_numbers": task_numbers(rules), "stages": [label for label, _ in groups],
    }


def switch_active_challenges(session, at):
    """Restart unexpired legacy challenges once while preserving their ledgers."""
    rules = settings(session)
    if not current_plan(rules):
        raise ValueError("需要新版新手规则才能切换挑战")
    selected = session.scalars(select(NewcomerPlayer.user_id)
        .where(NewcomerPlayer.deadline >= at)
        .order_by(NewcomerPlayer.user_id)).all()
    for uid in selected:
        player = _player(session, uid, lock=True)
        if (player is None or current_plan(player.rules) or player.deadline < at
                or session.get(NewcomerReward, (uid, "graduation")) is not None):
            continue
        session.add(AuditEventRecord(event_type="newcomer_plan_switch", actor="migration", created_at=at,
            payload={"user_id": str(uid), "started_at": player.started_at.isoformat(),
                     "deadline": player.deadline.isoformat(), "task_plan": rules["task_plan"]}))
        player.rules = {**deepcopy(rules), "hours": 72}
        player.started_at = at
        player.deadline = player.base_deadline = at + timedelta(hours=72)
        player.choices = {}
        player.direction = None
        record_task(session, uid, "v2:1-1", at, f"enroll:{uid}")


def _extended_deadline(player, periods):
    """Spend the base duration only during uptime; overlapping outages count once."""
    deadline = player.base_deadline
    previous_end = player.started_at
    for start, end in periods:
        start = max(start, previous_end)
        if start >= deadline:
            break
        if start < end:
            deadline += end - start
            previous_end = end
    return deadline


def list_outages(session, limit=50):
    outages = session.scalars(select(NewcomerOutage).order_by(NewcomerOutage.created_at.desc())
                              .limit(max(1, min(200, limit))))
    return [_outage_view(session, o) for o in outages]


def _outage_view(session, row):
    adjustments = [{"user_id": str(r.user_id), "before": r.before, "after": r.after}
                   for r in session.scalars(select(NewcomerExtension)
                                            .where(NewcomerExtension.outage_id == row.id))]
    return {"id": str(row.id), "start": row.start, "end": row.end, "reason": row.reason,
            "actor": row.actor, "created_at": row.created_at, "affected_count": len(adjustments),
            "adjustments": adjustments}


def register_outage(session, start, end, *, actor, at, reason=""):
    if not all(isinstance(t, datetime) and t.tzinfo for t in (start, end, at)) or not start < end <= at:
        raise ValueError("故障起止时间需包含时区、先后有效且故障已经结束")
    if not isinstance(reason, str) or len(reason) > 255:
        raise ValueError("故障说明最长255字")
    locked_settings(session)  # Serialize overlapping incident registrations.
    existing = session.scalar(select(NewcomerOutage).where(NewcomerOutage.start == start, NewcomerOutage.end == end))
    if existing:
        return _outage_view(session, existing)
    incident = NewcomerOutage(start=start, end=end, reason=reason, actor=actor, created_at=at)
    session.add(incident)
    session.flush()
    periods = list(session.execute(select(NewcomerOutage.start, NewcomerOutage.end)
                                   .order_by(NewcomerOutage.start, NewcomerOutage.end)))
    # Earlier incidents can make a previously recorded later incident relevant.
    # Recalculate against their union, independent of reporting order.
    candidates = list(session.scalars(select(NewcomerPlayer.user_id)
        .where(NewcomerPlayer.started_at < end)
        .order_by(NewcomerPlayer.user_id)))
    for uid in candidates:
        player = _player(session, uid, lock=True)
        receipt = session.get(NewcomerReward, (uid, _claim_key(player.rules, "graduation")))
        if receipt and receipt.paid_at <= start:
            continue
        new = _extended_deadline(player, periods)
        if new <= player.deadline:
            continue
        session.add(NewcomerExtension(outage_id=incident.id, user_id=uid,
                                      before=player.deadline, after=new))
        player.deadline = new
        _settle(session, player, at)
    session.flush()
    session.add(AuditEventRecord(event_type="newcomer_outage", actor=actor, created_at=at,
                                 payload={"outage_id": str(incident.id), "start": start.isoformat(),
                                          "end": end.isoformat(), "reason": reason}))
    return _outage_view(session, incident)


def retry_rewards(session, user, *, actor, at):
    if not _player(session, user):
        raise ValueError("员工没有新手挑战记录")
    notices = reconcile(session, user, at)
    session.add(AuditEventRecord(event_type="newcomer_reward_retry", actor=actor, created_at=at,
                                 payload={"user_id": str(_id(user)), "paid_count": len(notices)}))
    session.flush()
    return notices


def list_players(session, *, query="", limit=50, offset=0):
    stmt = select(UserRecord).join(NewcomerPlayer, NewcomerPlayer.user_id == UserRecord.id)
    if query.strip():
        value = query.strip()
        cond = UserRecord.display_name.icontains(value, autoescape=True)
        number = value.removeprefix("#")
        if number.isascii() and number.isdecimal() and len(number) <= 9:
            cond = or_(cond, UserRecord.employee_number == int(number))
        stmt = stmt.where(cond)
    rows = list(session.scalars(stmt.order_by(NewcomerPlayer.started_at.desc(), NewcomerPlayer.user_id)
                                .offset(max(0, offset)).limit(max(1, min(200, limit)))))
    return [{**view(session, u, beijing_now()), "name": u.display_name, "platform_id": u.platform_id,
             "employee_number": u.employee_number} for u in rows]


def admin_detail(session, user, at):
    info = view(session, user, at)
    if not info:
        raise ValueError("员工没有新手挑战记录")
    uid = _id(user)
    employee = session.get(UserRecord, uid)
    info.update(name=employee.display_name, platform_id=employee.platform_id, employee_number=employee.employee_number)
    info["tasks"] = [{"task_id": r.task_id, "occurred_at": r.occurred_at, "method": r.method, "evidence": r.evidence}
                     for r in sorted(_tasks(session, uid).values(), key=lambda r: r.task_id)
                     if r.task_id in info["task_labels"]]
    info["rewards"] = [{"reward_key": r.reward_key, "amount": r.amount, "paid_at": r.paid_at,
                        "transaction_id": str(r.transaction_id) if r.transaction_id else None,
                        "award_id": str(r.award_id) if r.award_id else None}
                       for r in sorted(_receipts(session, uid).values(), key=lambda r: (r.paid_at, r.reward_key))]
    return info
