"""Cross-group intimacy and consensual relationships, settled with wallet escrow."""
from datetime import timedelta
from uuid import UUID
import random
import unicodedata

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from sqlalchemy import select, or_, and_, func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .schema import (BEIJING, beijing_now, UserRecord, IntimacyRecord,
    RelationshipControlRecord, RelationshipRecord, RelationshipApplicationRecord,
    RelationshipAuditRecord, RelationshipConfirmationRecord,
    RelationshipIntimacyEventRecord, ItemRecord)

RELATIONSHIP_COMMANDS = {
    '/亲密度', '/我的亲密度', '/绑定关系', '/同意绑定', '/拒绝绑定', '/撤回绑定',
    '/我的关系', '/关系详情', '/关系申请', '/修改关系', '/解除关系', '/确认解除关系',
}
RELATIONSHIP_END_FEE = 100
RELATIONSHIP_CHANGE_FEE = 100


class RelationshipSettings(BaseModel):
    model_config = ConfigDict(extra='forbid')
    growth_enabled: StrictBool = True
    applications_enabled: StrictBool = True
    # growth_percent/growth_amount are retained for old admin clients.
    growth_percent: int = Field(default=100, ge=0, le=100, strict=True)
    growth_amount: int = Field(default=1, ge=0, le=100, strict=True)
    chop_intimacy_gain: int = Field(default=1, ge=0, le=100, strict=True)
    critical_intimacy_gain: int = Field(default=2, ge=0, le=100, strict=True)
    climax_intimacy_gain: int = Field(default=5, ge=0, le=100, strict=True)
    game_intimacy_gain: int = Field(default=1, ge=0, le=100, strict=True)
    random_event_intimacy_gain: int = Field(default=20, ge=0, le=100, strict=True)
    daily_decay: int = Field(default=10, ge=0, le=100, strict=True)
    bound_daily_decay: int = Field(default=5, ge=0, le=100, strict=True)
    break_decay_step: int = Field(default=5, ge=0, le=100, strict=True)
    auto_end_threshold: int = Field(default=60, ge=0, le=100, strict=True)
    daily_restock_quantity: int = Field(default=20, ge=0, le=999999, strict=True)
    spring_daily_restock_quantity: int = Field(default=10, ge=0, le=999999, strict=True)
    viagra_daily_restock_quantity: int = Field(default=10, ge=0, le=999999, strict=True)
    stock_naming_daily_restock_quantity: int = Field(default=20, ge=0, le=999999, strict=True)
    restock_time: str = Field(default='09:00', pattern=r'^([01]\d|2[0-3]):[0-5]\d$')
    restock_times: list[str] = Field(default_factory=lambda: ['09:00', '14:00'], min_length=1, max_length=24)
    stock_naming_restock_time: str = Field(default='08:00', pattern=r'^([01]\d|2[0-3]):[0-5]\d$')
    threshold: int = Field(default=100, ge=1, le=100, strict=True)
    fee: int = Field(default=500, ge=0, le=999999, strict=True)
    expiry_hours: int = Field(default=24, ge=1, le=720, strict=True)
    relationship_limit: int | None = Field(default=None, ge=1, le=10000, strict=True)
    pending_limit: int = Field(default=10, ge=1, le=100, strict=True)
    rebind_cooldown_hours: int = Field(default=24, ge=0, le=720, strict=True)

    @field_validator('restock_times')
    @classmethod
    def validate_restock_times(cls, values):
        import re
        if any(not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', value) for value in values):
            raise ValueError('补货时间须为 HH:MM')
        if len(values) != len(set(values)):
            raise ValueError('补货时间不能重复')
        return sorted(values)


def pair_key(a, b):
    return ':'.join(sorted((str(a), str(b))))


def pair_filter(model, a, b):
    return or_(and_(model.user_a == a, model.user_b == b),
               and_(model.user_a == b, model.user_b == a))


def number(value):
    return int(value.lstrip('Rr#'))


class RelationshipsMixin:
    @staticmethod
    def _personal_number(row, user_id):
        return row.personal_number_a if row.user_a == user_id else row.personal_number_b

    @staticmethod
    def _relationship_for_personal_number(session, user_id, value):
        return session.scalar(select(RelationshipRecord).where(
            RelationshipRecord.ended_at.is_(None),
            or_(and_(RelationshipRecord.user_a == user_id, RelationshipRecord.personal_number_a == value),
                and_(RelationshipRecord.user_b == user_id, RelationshipRecord.personal_number_b == value)),
        ))

    def _next_personal_number(self, session, user_id):
        values = []
        for row in session.scalars(select(RelationshipRecord).where(or_(RelationshipRecord.user_a == user_id, RelationshipRecord.user_b == user_id))).all():
            values.append(self._personal_number(row, user_id))
        return max(values, default=0) + 1

    def _relationship_control(self, session, *, lock=False):
        if lock:
            self._lock_gameplay_gate(session)
        insert = pg_insert if session.bind.dialect.name == 'postgresql' else sqlite_insert
        session.execute(insert(RelationshipControlRecord).values(
            id=1, settings=RelationshipSettings().model_dump()
        ).on_conflict_do_nothing(index_elements=['id']))
        existing = session.get(RelationshipControlRecord, 1)
        saved = dict(existing.settings or {})
        # Remove retired price settings; the shop owns all product prices.
        saved.pop('spring_price', None)
        saved.pop('viagra_price', None)
        for key in ('spring_daily_restock_quantity', 'viagra_daily_restock_quantity'):
            saved.setdefault(key, saved.get('daily_restock_quantity', 20))
        saved.setdefault('stock_naming_restock_time', saved.get('restock_time', '08:00'))
        saved.setdefault('restock_times', [saved['restock_time']] if 'restock_time' in saved else ['09:00', '14:00'])
        normalized = RelationshipSettings(**saved).model_dump()
        if existing.settings != normalized:
            existing.settings = normalized
        query = select(RelationshipControlRecord).where(RelationshipControlRecord.id == 1)
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        return session.scalar(query)

    def _relationship_audit(self, session, actor, action, detail, now):
        session.add(RelationshipAuditRecord(actor=str(actor), action=action, detail=detail, created_at=now))

    def get_relationship_settings(self):
        with self.transaction(), self._session() as session:
            return dict(self._relationship_control(session).settings)

    def set_relationship_settings(self, changes, actor='admin'):
        with self.transaction(), self._session() as session:
            row = self._relationship_control(session, lock=True)
            before = dict(row.settings)
            changes = dict(changes)
            if 'restock_times' in changes:
                validated = RelationshipSettings(**{**before, **changes})
                changes['restock_times'] = validated.restock_times
                changes['restock_time'] = validated.restock_times[0]
            elif 'restock_time' in changes and changes['restock_time'] != before['restock_time']:
                # Compatibility for the original single-time admin clients.
                changes['restock_times'] = [changes['restock_time']]
            if 'daily_restock_quantity' in changes and changes['daily_restock_quantity'] != before['daily_restock_quantity']:
                for key in ('spring_daily_restock_quantity', 'viagra_daily_restock_quantity'):
                    changes.setdefault(key, changes['daily_restock_quantity'])
            row.settings = RelationshipSettings(**{**before, **changes}).model_dump()
            self._relationship_audit(session, actor, 'settings', {'before': before, 'after': row.settings}, beijing_now())
            return dict(row.settings)

    def _relationship_intimacy(self, session, a, b):
        key = pair_key(a, b)
        a, b = sorted((a, b), key=str)
        insert = pg_insert if session.bind.dialect.name == 'postgresql' else sqlite_insert
        session.execute(insert(IntimacyRecord).values(
            pair=key, user_a=a, user_b=b, value=0,
        ).on_conflict_do_nothing(index_elements=['pair']))
        return session.scalar(select(IntimacyRecord).where(IntimacyRecord.pair == key)
                              .with_for_update().execution_options(populate_existing=True))

    def _relationship_growth(self, session, a, b, *, amount=None, source='chop', source_key=None, now=None):
        """Apply one idempotent intimacy event and return (applied, current)."""
        settings = self._relationship_control(session).settings
        row = self._relationship_intimacy(session, a, b)
        if not settings.get('growth_enabled', True):
            return 0, row.value
        # Preserve the legacy probability knob for administrators who still
        # use it; the new default is 100%, making the configured per-source
        # growth deterministic.
        probability = int(settings.get('growth_percent', 100))
        if probability < 100 and random.random() * 100 >= probability:
            return 0, row.value
        now = now or beijing_now()
        key = source_key or f'{now.isoformat()}:{a}:{b}'
        pair = row.pair
        existing = session.scalar(select(RelationshipIntimacyEventRecord).where(
            RelationshipIntimacyEventRecord.source == source,
            RelationshipIntimacyEventRecord.source_key == key,
            RelationshipIntimacyEventRecord.pair == pair,
        ))
        if existing is not None:
            return 0, row.value
        gain = int(settings.get('growth_amount', 1) if amount is None else amount)
        gain = max(0, min(gain, 100 - int(row.value)))
        session.add(RelationshipIntimacyEventRecord(pair=pair, source=source, source_key=key, gain=gain, created_at=now))
        if gain:
            row.value += gain
            row.last_growth_at = now
        return gain, row.value

    def apply_relationship_intimacy(self, session, user_ids, amount, source, source_key, now):
        """Increase every sorted pair among participants exactly once."""
        ids = sorted({UUID(str(uid)) for uid in user_ids}, key=str)
        total = 0
        current = {}
        for index, left in enumerate(ids):
            for right in ids[index + 1:]:
                gain, value = self._relationship_growth(
                    session, left, right, amount=amount, source=source,
                    source_key=source_key, now=now,
                )
                total += gain
                current[pair_key(left, right)] = value
        return total, current

    def _relationship_notify(self, session, user_id, text):
        from .schema import DirectChatRecord, EstrusChopRecord, GroupChatRecord
        user = session.get(UserRecord, user_id)
        destination = session.scalar(select(DirectChatRecord.chatroom_id).where(DirectChatRecord.platform_user_id == user.platform_id))
        if destination:
            self.enqueue_system_outbound(text, delivery_kind='direct', destination_chatroom_id=destination)
            return
        group = session.scalar(select(GroupChatRecord).join(EstrusChopRecord, EstrusChopRecord.group_chat_id == GroupChatRecord.id).where(
            or_(EstrusChopRecord.chopper_user_id == user_id, EstrusChopRecord.target_user_id == user_id),
            GroupChatRecord.deleted_at.is_(None), GroupChatRecord.listening_enabled.is_(True),
        ).order_by(EstrusChopRecord.created_at.desc()).limit(1))
        if group and group.chatroom_id:
            self.enqueue_system_outbound(f'{user.display_name}：{text}', group_chat_id=group.id, destination_chatroom_id=group.chatroom_id)

    def _relationship_close(self, session, application, status, now):
        if application.status != 'pending':
            return
        if application.fee:
            user = session.scalar(select(UserRecord).where(UserRecord.id == application.sender_id).with_for_update())
            self._apply_balance_change(user, application.fee, 'relationship_unfreeze', now,
                                       memo=f'关系申请 #{application.id} {status}')
        application.status = status
        application.processed_at = now
        for uid in (application.sender_id, application.target_id):
            self._relationship_notify(session, uid, f'关系申请 #{application.id} 已关闭（{status}），申请费用 {application.fee} 币已退回申请人。')

    def expire_relationship_applications(self, now):
        with self.transaction(), self._session() as session:
            self._relationship_control(session, lock=True)
            for app in session.scalars(select(RelationshipApplicationRecord).where(
                RelationshipApplicationRecord.status == 'pending',
                RelationshipApplicationRecord.expires_at <= now,
            ).order_by(RelationshipApplicationRecord.id)).all():
                self._relationship_close(session, app, 'expired', now)

    def _relationship_capacity(self, session, user_id, settings):
        limit = settings['relationship_limit']
        count = session.scalar(select(func.count()).select_from(RelationshipRecord).where(
            or_(RelationshipRecord.user_a == user_id, RelationshipRecord.user_b == user_id),
            RelationshipRecord.ended_at.is_(None)))
        return limit is None or count < limit

    def _relationship_end(self, session, row, reason, now, group_chat_id=None):
        row.ended_at, row.reason = now, reason
        for uid in (row.user_a, row.user_b):
            self._relationship_notify(session, uid, f'关系 R{row.id} 已解除，原因：{reason}。剩余亲密度仍按日衰减，费用不退。')
        self._relationship_announce_ended(session, row, reason, group_chat_id)
        for app in session.scalars(select(RelationshipApplicationRecord).where(
            RelationshipApplicationRecord.relationship_id == row.id,
            RelationshipApplicationRecord.status == 'pending')).all():
            self._relationship_close(session, app, 'relationship_ended', now)

    def _relationship_reset_intimacy(self, session, user, target, inbound_id, now, group_chat_id):
        pair = pair_key(user.id, target.id)
        intimacy = session.get(IntimacyRecord, pair, with_for_update=True)
        active = session.scalar(select(RelationshipRecord).where(
            pair_filter(RelationshipRecord, user.id, target.id), RelationshipRecord.ended_at.is_(None),
        ))
        before = intimacy.value if intimacy else 0
        if before == 0 and active is None:
            return None
        if intimacy is not None:
            intimacy.value = 0
        session.add(RelationshipIntimacyEventRecord(
            pair=pair, source='intimacy_reset', source_key=str(inbound_id), gain=-before, created_at=now,
        ))
        if active is not None:
            self._relationship_end(session, active, '使用了亲密度清零卡', now, group_chat_id)
        else:
            for app in session.scalars(select(RelationshipApplicationRecord).where(
                or_(and_(RelationshipApplicationRecord.sender_id == user.id, RelationshipApplicationRecord.target_id == target.id),
                    and_(RelationshipApplicationRecord.sender_id == target.id, RelationshipApplicationRecord.target_id == user.id)),
                RelationshipApplicationRecord.status == 'pending',
            )):
                self._relationship_close(session, app, 'intimacy_reset', now)
        self._relationship_audit(session, user.platform_id, 'intimacy_reset', {
            'pair': pair, 'before': before, 'after': 0, 'relationship': active.id if active else None,
        }, now)
        return f'已使用亲密度清零卡，你与{target.display_name}的亲密度已清零。' + (
            '双方关系已解除。' if active else ''
        )

    @staticmethod
    def _relationship_target(session, token, reference):
        if reference:
            target = session.scalar(select(UserRecord).where(UserRecord.platform_id == reference))
            if target is None:
                raise ValueError('引用的用户尚未入职。')
            return target
        token = token.lstrip('@')
        employee_token = token.lstrip('#')
        candidates = list(session.scalars(select(UserRecord).where(or_(
            UserRecord.display_name == token, UserRecord.platform_nickname == token,
            UserRecord.employee_number == int(employee_token) if employee_token.isdecimal() else False,
        ))).all())
        if len(candidates) != 1:
            raise ValueError('未找到唯一员工，请使用工号或引用对方消息。')
        return candidates[0]

    def relationship_command(self, platform_id, content, now, reference=None, group_chat_id=None):
        try:
            with self.transaction(), self._session() as session:
                # All application writers take the control lock before wallet locks.
                control = self._relationship_control(session, lock=True)
                self.expire_relationship_applications(now)
                settings = control.settings
                user = session.scalar(select(UserRecord).where(UserRecord.platform_id == platform_id).with_for_update())
                if user is None:
                    return '请先入职。'
                parts = content.split()
                command, args = parts[0], parts[1:]
                if command in {'/亲密度', '/绑定关系'}:
                    expected = 2 if command == '/绑定关系' else 0
                    if len(args) == expected and reference:
                        target = self._relationship_target(session, '', reference)
                    elif len(args) == expected + 1:
                        target = self._relationship_target(session, args.pop(0), None)
                    else:
                        return '用法：/绑定关系 对方 我的称谓 对方称谓；/亲密度 对方。也可引用对方消息省略目标。'
                    if target.id == user.id:
                        return '不能与自己建立关系。'
                    from .repository import _CHOP_BOT_PLATFORM_IDS, _CHOP_BOT_ACCOUNT_NAMES
                    if target.platform_id in _CHOP_BOT_PLATFORM_IDS or target.display_name in _CHOP_BOT_ACCOUNT_NAMES:
                        return '不能与机器人建立关系。'
                    # Stable ordering matches the chop writer.
                    list(session.scalars(select(UserRecord).where(UserRecord.id.in_([user.id, target.id])).order_by(UserRecord.id).with_for_update()))
                    intimacy = self._relationship_intimacy(session, user.id, target.id)
                    active = session.scalar(select(RelationshipRecord).where(pair_filter(RelationshipRecord, user.id, target.id), RelationshipRecord.ended_at.is_(None)))
                    if command == '/亲密度':
                        pending = session.scalar(select(RelationshipApplicationRecord).where(
                            or_(and_(RelationshipApplicationRecord.sender_id == user.id, RelationshipApplicationRecord.target_id == target.id), and_(RelationshipApplicationRecord.sender_id == target.id, RelationshipApplicationRecord.target_id == user.id)), RelationshipApplicationRecord.status == 'pending'))
                        return f'你与{target.display_name}的亲密度：{intimacy.value}/100\n' + (f'已绑定：R{active.id}' if active else '尚未绑定') + (f'\n待处理申请：#{pending.id}' if pending else '')
                    if not settings['applications_enabled']:
                        return '关系新申请已关闭。'
                    if intimacy.value < settings['threshold']:
                        return f"亲密度不足，需要 {settings['threshold']}，当前 {intimacy.value}。"
                    if active:
                        return f'你们已经绑定，请使用 /修改关系 {self._personal_number(active, user.id)} 我的称谓 对方称谓。'
                    for uid in (user.id, target.id):
                        if not self._relationship_capacity(session, uid, settings):
                            return '有一方的关系数量已达后台上限。'
                    ended = session.scalar(select(RelationshipRecord).where(pair_filter(RelationshipRecord, user.id, target.id), RelationshipRecord.ended_at.is_not(None)).order_by(RelationshipRecord.ended_at.desc()))
                    if ended and now < ended.ended_at + timedelta(hours=settings['rebind_cooldown_hours']):
                        return '你们仍在解除关系后的重新绑定冷却中。'
                    return self._relationship_create_application(session, user, target, args, None, settings, now)
                if command == '/我的亲密度':
                    own_pairs = or_(IntimacyRecord.user_a == user.id, IntimacyRecord.user_b == user.id)
                    total = session.scalar(select(func.count()).select_from(IntimacyRecord).where(own_pairs))
                    rows = session.scalars(select(IntimacyRecord).where(own_pairs).order_by(IntimacyRecord.value.desc(), IntimacyRecord.pair).limit(5)).all()
                    lines = [f'No.{rank} {session.get(UserRecord, r.user_b if r.user_a == user.id else r.user_a).display_name}：{r.value}/100' for rank, r in enumerate(rows, 1)]
                    return '【我的亲密度】\n' + ('\n'.join(lines) or '暂无记录。') + f'\n共{total}人，只展示前5名'
                if command == '/关系申请':
                    page = max(1, int(args[0])) if args else 1
                    rows = session.scalars(select(RelationshipApplicationRecord).where(or_(RelationshipApplicationRecord.sender_id == user.id, RelationshipApplicationRecord.target_id == user.id), RelationshipApplicationRecord.status == 'pending').order_by(RelationshipApplicationRecord.id.desc()).offset((page-1)*10).limit(10)).all()
                    return f'【关系申请】第 {page} 页\n' + ('\n'.join(self._relationship_application_text(session, a, user.id) for a in rows) or '暂无待处理申请。')
                if command in {'/同意绑定', '/拒绝绑定', '/撤回绑定'}:
                    if len(args) != 1:
                        return f'用法：{command} 申请编号'
                    app = session.get(RelationshipApplicationRecord, number(args[0]))
                    if app is None or user.id != (app.sender_id if command == '/撤回绑定' else app.target_id):
                        return '申请不存在或你无权处理。'
                    if app.status != 'pending':
                        return f'该申请已处理：{app.status}。'
                    if command != '/同意绑定':
                        self._relationship_close(session, app, 'withdrawn' if command == '/撤回绑定' else 'rejected', now)
                        return '申请已关闭，冻结费用已退回。'
                    sender = session.scalar(select(UserRecord).where(UserRecord.id == app.sender_id).with_for_update())
                    if app.relationship_id:
                        row = session.get(RelationshipRecord, app.relationship_id)
                        if row is None or row.ended_at:
                            self._relationship_close(session, app, 'invalid', now)
                            return '原关系已解除，申请失效。'
                        if row.user_a == app.sender_id:
                            row.title_a, row.title_b = app.title_sender, app.title_target
                        else:
                            row.title_b, row.title_a = app.title_sender, app.title_target
                    else:
                        value = self._relationship_intimacy(session, sender.id, user.id).value
                        existing = session.scalar(select(RelationshipRecord).where(pair_filter(RelationshipRecord, sender.id, user.id), RelationshipRecord.ended_at.is_(None)))
                        if value < app.threshold or existing or any(not self._relationship_capacity(session, uid, settings) for uid in (sender.id, user.id)):
                            self._relationship_close(session, app, 'invalid', now)
                            return '当前亲密度或关系数量不满足条件，申请关闭，费用已退回。'
                        row = RelationshipRecord(user_a=sender.id, user_b=user.id, title_a=app.title_sender, title_b=app.title_target,
                                                 personal_number_a=self._next_personal_number(session, sender.id),
                                                 personal_number_b=self._next_personal_number(session, user.id), created_at=now)
                        session.add(row)
                        session.flush()
                    app.status, app.processed_at = 'accepted', now
                    self._relationship_audit(session, platform_id, 'accepted', {'application': app.id, 'relationship': row.id, 'settled_fee': app.fee}, now)
                    action = '关系变更' if app.relationship_id else '关系确认'
                    self._relationship_notify(session, sender.id, f'{action}成功！R{row.id}\n{self._relationship_line(session, row, sender.id)}')
                    self._relationship_announce_accepted(session, row, group_chat_id, changed=bool(app.relationship_id))
                    return f'{action}成功！R{row.id}\n{self._relationship_line(session, row, user.id)}\n申请费用 {app.fee} 摸鱼币已结算。'
                if command == '/我的关系':
                    page = max(1, int(args[0])) if args else 1
                    rows = session.scalars(select(RelationshipRecord).where(or_(RelationshipRecord.user_a == user.id, RelationshipRecord.user_b == user.id), RelationshipRecord.ended_at.is_(None)).order_by(RelationshipRecord.id.desc()).offset((page-1)*10).limit(10)).all()
                    count = session.scalar(select(func.count()).select_from(RelationshipApplicationRecord).where(or_(RelationshipApplicationRecord.sender_id == user.id, RelationshipApplicationRecord.target_id == user.id), RelationshipApplicationRecord.status == 'pending'))
                    return f'【我的关系】第 {page} 页\n' + ('\n'.join(f'{self._personal_number(r, user.id)}. {self._relationship_line(session, r, user.id)}' for r in rows) or '暂无关系。') + f'\n待处理申请：{count} 份，使用 /关系申请 查看。'
                if not args:
                    return f'用法：{command} 关系编号' + (' 我的称谓 对方称谓' if command == '/修改关系' else '')
                try:
                    personal_number = number(args[0])
                except (TypeError, ValueError):
                    return '关系序号格式错误，请使用 /我的关系 中显示的个人序号。'
                row = self._relationship_for_personal_number(session, user.id, personal_number)
                if row is None:
                    return '关系不存在或你无权操作。'
                if command == '/关系详情':
                    value = self._relationship_intimacy(session, row.user_a, row.user_b).value
                    return f'【关系 {self._personal_number(row, user.id)}（R{row.id}）】\n{self._relationship_line(session, row, user.id)}\n亲密度：{value}/100\n绑定时间：{row.created_at:%Y-%m-%d %H:%M}\n已绑定：{max(0, ((row.ended_at or now)-row.created_at).days)} 天\n状态：' + ('已解除' if row.ended_at else '生效中')
                if row.ended_at:
                    return '该关系已解除。'
                if command == '/修改关系':
                    if len(args) != 3:
                        return '用法：/修改关系 关系编号 我的新称谓 对方新称谓'
                    target = session.get(UserRecord, row.user_b if row.user_a == user.id else row.user_a)
                    return self._relationship_create_application(session, user, target, args[1:], row.id, settings, now)
                if command == '/解除关系':
                    confirmation = session.get(RelationshipConfirmationRecord, user.id)
                    if confirmation is None:
                        confirmation = RelationshipConfirmationRecord(user_id=user.id, relationship_id=row.id, expires_at=now+timedelta(minutes=5))
                        session.add(confirmation)
                    confirmation.relationship_id, confirmation.expires_at = row.id, now + timedelta(minutes=5)
                    return (f'{self._relationship_line(session, row, user.id)}\n'
                            f'确认解除需支付 {RELATIONSHIP_END_FEE} 摸鱼币，剩余亲密度仍按日衰减。'
                            f'5 分钟内发送 /确认解除关系 {personal_number}')
                if command == '/确认解除关系':
                    confirmation = session.get(RelationshipConfirmationRecord, user.id)
                    if not confirmation or confirmation.relationship_id != row.id or confirmation.expires_at <= now:
                        return '请先发送 /解除关系 关系编号，确认有效期为 5 分钟。'
                    if user.balance < RELATIONSHIP_END_FEE:
                        return f'摸鱼币不足，解除关系需要 {RELATIONSHIP_END_FEE} 摸鱼币。'
                    self._apply_balance_change(user, -RELATIONSHIP_END_FEE, 'relationship_end', now,
                                               memo=f'主动解除关系 R{row.id}')
                    self._relationship_end(session, row, '用户主动解除', now, group_chat_id)
                    session.delete(confirmation)
                    self._relationship_audit(session, platform_id, 'ended', {'relationship': row.id, 'fee': RELATIONSHIP_END_FEE}, now)
                    return f'关系 R{row.id} 已解除，已扣除 {RELATIONSHIP_END_FEE} 摸鱼币。剩余亲密度仍按日衰减。'
        except (ValueError, IndexError) as exc:
            return str(exc) if isinstance(exc, ValueError) and not str(exc).startswith('invalid literal') else '参数格式错误，请检查编号、页码和称谓。'

    def _relationship_create_application(self, session, user, target, titles, relationship_id, settings, now):
        if any(not 1 <= len(t) <= 12 or any(c.isspace() or unicodedata.category(c).startswith('C') for c in t) for t in titles):
            return '双方称谓须为 1～12 个字，不能含空格、换行或控制字符。'
        pending = session.scalar(select(RelationshipApplicationRecord).where(
            or_(and_(RelationshipApplicationRecord.sender_id == user.id, RelationshipApplicationRecord.target_id == target.id), and_(RelationshipApplicationRecord.sender_id == target.id, RelationshipApplicationRecord.target_id == user.id)), RelationshipApplicationRecord.status == 'pending'))
        if pending:
            return f'你们已有待处理申请 #{pending.id}。'
        count = session.scalar(select(func.count()).select_from(RelationshipApplicationRecord).where(RelationshipApplicationRecord.sender_id == user.id, RelationshipApplicationRecord.status == 'pending'))
        if count >= settings['pending_limit']:
            return '发出的待处理申请数量已达上限。'
        fee = RELATIONSHIP_CHANGE_FEE if relationship_id else settings['fee']
        if user.balance < fee:
            return f'摸鱼币不足，需要 {fee} 币。'
        app = RelationshipApplicationRecord(sender_id=user.id, target_id=target.id, relationship_id=relationship_id, title_sender=titles[0], title_target=titles[1], fee=fee, threshold=settings['threshold'], status='pending', created_at=now, expires_at=now+timedelta(hours=settings['expiry_hours']))
        session.add(app)
        session.flush()
        if fee:
            # Escrow is physically removed from spendable balance; every existing
            # consumer already reads that balance. Refund exactly once on close.
            self._apply_balance_change(user, -fee, 'relationship_freeze', now, memo=f'关系申请 #{app.id} 冻结')
        self._relationship_audit(session, user.platform_id, 'application', {'application': app.id, 'fee': fee}, now)
        text = self._relationship_application_text(session, app, target.id)
        self._relationship_notify(session, target.id, text)
        return text

    @staticmethod
    def _relationship_application_text(session, app, viewer):
        sender, target = session.get(UserRecord, app.sender_id), session.get(UserRecord, app.target_id)
        return (f'【{"称谓变更" if app.relationship_id else "关系绑定"}申请 #{app.id}】'
                f'（{"发出" if viewer == app.sender_id else "收到"}）\n'
                f'{sender.display_name}将成为：{target.display_name}的{app.title_sender}\n'
                f'{target.display_name}将成为：{sender.display_name}的{app.title_target}\n'
                f'费用：{sender.display_name}支付 {app.fee} 币，已冻结；拒绝、撤回或超时退回\n'
                f'截止：{app.expires_at:%Y-%m-%d %H:%M}\n'
                f'/同意绑定 {app.id} 或 /拒绝绑定 {app.id}；申请人可 /撤回绑定 {app.id}')

    @staticmethod
    def _relationship_line(session, row, viewer):
        other = session.get(UserRecord, row.user_b if row.user_a == viewer else row.user_a)
        mine, theirs = (row.title_a, row.title_b) if row.user_a == viewer else (row.title_b, row.title_a)
        return f'你是{other.display_name}的{mine}；{other.display_name}是你的{theirs}'

    def _relationship_announce_accepted(self, session, row, group_chat_id=None, *, changed=False):
        """Announce an accepted relationship in a group, including private approvals."""
        from .schema import GroupChatRecord

        group = session.get(GroupChatRecord, group_chat_id) if group_chat_id else None
        if group is None or group.deleted_at is not None or not group.listening_enabled or not group.chatroom_id:
            group = session.scalar(select(GroupChatRecord).where(
                GroupChatRecord.deleted_at.is_(None),
                GroupChatRecord.listening_enabled.is_(True),
                GroupChatRecord.chatroom_id.is_not(None),
            ).order_by(GroupChatRecord.created_at, GroupChatRecord.id).limit(1))
        if group is None or not group.chatroom_id:
            return
        first = session.get(UserRecord, row.user_a)
        second = session.get(UserRecord, row.user_b)
        if first is None or second is None:
            return
        title = '关系变更成功' if changed else '关系绑定成功'
        action = '已更新关系称谓' if changed else '已建立关系'
        text = (
            f'【{title}】{first.display_name}与{second.display_name}{action}！\n'
            f'{first.display_name}是{second.display_name}的{row.title_a}；'
            f'{second.display_name}是{first.display_name}的{row.title_b}。'
        )
        self.enqueue_system_outbound(
            text,
            group_chat_id=group.id,
            destination_chatroom_id=group.chatroom_id,
        )

    def _relationship_announce_ended(self, session, row, reason, group_chat_id=None):
        """Announce a relationship ending in a listening group."""
        from .schema import GroupChatRecord

        group = session.get(GroupChatRecord, group_chat_id) if group_chat_id else None
        if group is None or group.deleted_at is not None or not group.listening_enabled or not group.chatroom_id:
            group = session.scalar(select(GroupChatRecord).where(
                GroupChatRecord.deleted_at.is_(None),
                GroupChatRecord.listening_enabled.is_(True),
                GroupChatRecord.chatroom_id.is_not(None),
            ).order_by(GroupChatRecord.created_at, GroupChatRecord.id).limit(1))
        if group is None or not group.chatroom_id:
            return
        first = session.get(UserRecord, row.user_a)
        second = session.get(UserRecord, row.user_b)
        if first is None or second is None:
            return
        self.enqueue_system_outbound(
            f'【关系解除】{first.display_name}与{second.display_name}的关系已解除。原因：{reason}。',
            group_chat_id=group.id,
            destination_chatroom_id=group.chatroom_id,
        )

    def relationship_dashboard(self):
        with self.transaction(), self._session() as session:
            self.expire_relationship_applications(beijing_now())
            def dump(row):
                return {c.name: (v.isoformat() if hasattr(v, 'isoformat') else str(v) if isinstance(v, UUID) else v) for c in row.__table__.columns for v in [getattr(row, c.name)]}
            return {'settings': self.get_relationship_settings(),
                'users': [{'id': str(u.id), 'name': u.display_name, 'number': u.employee_number} for u in session.scalars(select(UserRecord).order_by(UserRecord.employee_number))],
                'relationships': [dump(r) for r in session.scalars(select(RelationshipRecord).order_by(RelationshipRecord.id.desc()))],
                'applications': [dump(r) for r in session.scalars(select(RelationshipApplicationRecord).order_by(RelationshipApplicationRecord.id.desc()))],
                'intimacy': [dump(r) for r in session.scalars(select(IntimacyRecord).order_by(IntimacyRecord.value.desc()))],
                'audit': [dump(r) for r in session.scalars(select(RelationshipAuditRecord).order_by(RelationshipAuditRecord.id.desc()).limit(200))]}

    def relationship_admin_action(self, request, actor):
        reason = request.get('reason', '').strip()
        if not reason or len(reason) > 500:
            raise ValueError('请填写 1～500 字的操作原因。')
        now = beijing_now()
        with self.transaction(), self._session() as session:
            self._relationship_control(session, lock=True)
            action = request.get('action')
            if action == 'intimacy':
                ids = sorted((UUID(request['user_a']), UUID(request['user_b'])), key=str)
                users = list(session.scalars(select(UserRecord).where(UserRecord.id.in_(ids)).order_by(UserRecord.id).with_for_update()))
                value = request.get('value')
                if len(users) != 2 or type(value) is not int or not 0 <= value <= 100:
                    raise ValueError('请选择两个不同的有效员工，亲密度为 0～100 整数。')
                row = self._relationship_intimacy(session, *ids)
                request = {**request, 'before': row.value}
                row.value = value
            elif action == 'end':
                row = session.get(RelationshipRecord, int(request['id']))
                if not row or row.ended_at:
                    raise ValueError('关系不存在或已解除。')
                self._relationship_end(session, row, reason, now)
            elif action == 'close':
                row = session.get(RelationshipApplicationRecord, int(request['id']))
                if not row or row.status != 'pending':
                    raise ValueError('申请不存在或已处理。')
                self._relationship_close(session, row, 'admin_closed', now)
            else:
                raise ValueError('不支持的操作。')
            self._relationship_audit(session, actor, action, request, now)
            return {'ok': True}

    def run_relationship_daily_jobs(self, now):
        """Apply daily decay and reset three products to their daily stock caps."""
        now = now.astimezone(BEIJING)
        with self.transaction(), self._session() as session:
            control = self._relationship_control(session, lock=True)
            settings = control.settings
            from .schema import EstrusChopRecord
            decay_date = now.date()
            decay_day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            active_rows = {
                pair_key(row.user_a, row.user_b): row
                for row in session.scalars(select(RelationshipRecord).where(
                    RelationshipRecord.ended_at.is_(None),
                ).with_for_update())
            }
            bound_today = select(RelationshipRecord.id).where(
                pair_filter(RelationshipRecord, IntimacyRecord.user_a, IntimacyRecord.user_b),
                RelationshipRecord.created_at >= decay_day_start,
            ).exists()
            intimacies = {
                row.pair: row
                for row in session.scalars(select(IntimacyRecord).where(
                    IntimacyRecord.value > 0, ~bound_today,
                ).order_by(IntimacyRecord.pair).with_for_update()
                  .execution_options(populate_existing=True))
            }
            for pair, row in active_rows.items():
                if pair not in intimacies:
                    intimacies[pair] = self._relationship_intimacy(session, row.user_a, row.user_b)

            for pair, intimacy in intimacies.items():
                active = active_rows.get(pair)
                if active is not None and active.created_at.astimezone(BEIJING).date() >= decay_date:
                    continue
                marker = f'{decay_date.isoformat()}:{pair}'
                if session.scalar(select(RelationshipIntimacyEventRecord.id).where(
                    RelationshipIntimacyEventRecord.source == 'daily_decay',
                    RelationshipIntimacyEventRecord.source_key == marker,
                    RelationshipIntimacyEventRecord.pair == pair,
                )) is not None:
                    continue
                # The first missed day is the current day when the daily job
                # runs. Previous days with a chop reset the stair-step.
                streak = 1
                previous = decay_date - timedelta(days=1)
                while True:
                    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=(decay_date - previous).days)
                    day_end = day_start + timedelta(days=1)
                    had_chop = session.scalar(select(EstrusChopRecord.id).where(
                        EstrusChopRecord.created_at >= day_start,
                        EstrusChopRecord.created_at < day_end,
                        or_(and_(EstrusChopRecord.chopper_user_id == intimacy.user_a, EstrusChopRecord.target_user_id == intimacy.user_b),
                            and_(EstrusChopRecord.chopper_user_id == intimacy.user_b, EstrusChopRecord.target_user_id == intimacy.user_a)),
                    ).limit(1))
                    if had_chop is not None:
                        break
                    prior_decay = session.scalar(select(RelationshipIntimacyEventRecord.id).where(
                        RelationshipIntimacyEventRecord.source == 'daily_decay',
                        RelationshipIntimacyEventRecord.source_key == f'{previous.isoformat()}:{pair}',
                        RelationshipIntimacyEventRecord.pair == pair,
                    ))
                    if prior_decay is None:
                        break
                    streak += 1
                    previous -= timedelta(days=1)
                base_decay = int(settings.get('bound_daily_decay', 5)) if active is not None else int(settings.get('daily_decay', 10))
                amount = base_decay + max(0, streak - 1) * int(settings.get('break_decay_step', 5))
                actual = min(amount, int(intimacy.value))
                intimacy.value -= actual
                session.add(RelationshipIntimacyEventRecord(pair=pair, source='daily_decay', source_key=marker, gain=-actual, created_at=now))
                self._relationship_audit(session, 'system', 'daily_decay', {'pair': pair, 'amount': actual, 'streak': streak}, now)
                active = active_rows.get(pair)
                if active is not None and intimacy.value < int(settings.get('auto_end_threshold', 60)):
                    self._relationship_end(session, active, '亲密度衰减低于自动解除阈值', now)
            # A receipt belongs to an exact local date and schedule slot.
            # After downtime only the latest due slot restores stock.
            restock_key = decay_date.isoformat()
            legacy_restock = session.scalar(select(RelationshipIntimacyEventRecord).where(
                RelationshipIntimacyEventRecord.source == 'shop_restock',
                RelationshipIntimacyEventRecord.source_key == restock_key,
                RelationshipIntimacyEventRecord.pair == 'shop',
            ))
            schedules = (
                ('relationship_potions', settings['restock_times'], (
                    ('relationship_spring', 'spring_daily_restock_quantity'),
                    ('relationship_viagra', 'viagra_daily_restock_quantity'),
                )),
                ('stock_naming', [settings['stock_naming_restock_time']], (
                    ('stock_naming', 'stock_naming_daily_restock_quantity'),
                )),
            )
            for marker, times, products in schedules:
                due = [value for value in times if value <= now.strftime('%H:%M')]
                if not due:
                    continue
                slot = max(due)
                hour, minute = map(int, slot.split(':'))
                scheduled_at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                old_receipt = session.scalar(select(RelationshipIntimacyEventRecord).where(
                    RelationshipIntimacyEventRecord.source == 'shop_restock',
                    RelationshipIntimacyEventRecord.source_key == restock_key,
                    RelationshipIntimacyEventRecord.pair == marker,
                ))
                if legacy_restock is not None or any(receipt is not None and (marker == 'stock_naming' or receipt.created_at.astimezone(BEIJING) >= scheduled_at)
                       for receipt in (legacy_restock, old_receipt)):
                    continue
                receipt_key = restock_key if marker == 'stock_naming' else f'{restock_key}:{slot}'
                if session.scalar(select(RelationshipIntimacyEventRecord.id).where(
                    RelationshipIntimacyEventRecord.source == 'shop_restock',
                    RelationshipIntimacyEventRecord.source_key == receipt_key,
                    RelationshipIntimacyEventRecord.pair == marker,
                )) is None:
                    self._ensure_shop_catalog(session)
                    for system_key, quantity_key in products:
                        item = session.scalar(select(ItemRecord).where(ItemRecord.system_key == system_key).with_for_update())
                        if item is not None:
                            item.stock = int(settings.get(quantity_key, 20))
                            item.unlimited_stock = False
                    session.add(RelationshipIntimacyEventRecord(pair=marker, source='shop_restock', source_key=receipt_key, gain=0, created_at=now))


    def _chop_bonus_remaining(self, session, user, now):
        from .schema import ShopItemUseRecord
        start = now.astimezone(BEIJING).replace(hour=0, minute=0, second=0, microsecond=0)
        uses = session.scalars(select(ShopItemUseRecord).where(
            ShopItemUseRecord.user_id == user.id, ShopItemUseRecord.state == 'completed',
            ShopItemUseRecord.created_at >= start, ShopItemUseRecord.created_at < start + timedelta(days=1))).all()
        total = sum(1 for use in uses if (use.item_snapshot or {}).get('effect_type') == 'chop_quota')
        spent = session.scalars(select(RelationshipAuditRecord).where(
            RelationshipAuditRecord.actor == user.platform_id, RelationshipAuditRecord.action == 'chop_credit_used',
            RelationshipAuditRecord.created_at >= start, RelationshipAuditRecord.created_at < start + timedelta(days=1))).all()
        return max(0, total - sum(row.detail['quantity'] for row in spent))

    def _spend_chop_bonus(self, session, user, count, now):
        if count:
            self._relationship_audit(session, user.platform_id, 'chop_credit_used', {'quantity': count}, now)
            session.flush()

    def _critical_chop_available(self, session, user, now):
        """Whether a used 春药 is waiting to force the next actual chop."""
        from .schema import ShopItemUseRecord
        uses = session.scalars(select(ShopItemUseRecord).where(
            ShopItemUseRecord.user_id == user.id,
            ShopItemUseRecord.state == 'completed',
        )).all()
        activated = sum(1 for use in uses if (use.item_snapshot or {}).get('effect_type') == 'chop_critical')
        consumed = session.scalars(select(RelationshipAuditRecord).where(
            RelationshipAuditRecord.actor == user.platform_id,
            RelationshipAuditRecord.action == 'chop_critical_used',
        )).all()
        return activated > len(consumed)

    def _spend_critical_chop(self, session, user, now):
        self._relationship_audit(session, user.platform_id, 'chop_critical_used', {'quantity': 1}, now)
        session.flush()

    def consume_chop_attempt_potion(self, platform_id, now):
        """Spend an activated daily attempt, never consume backpack inventory here."""
        from .schema import EstrusChopRecord
        with self.transaction(), self._session() as session:
            self._relationship_control(session, lock=True)
            settings = self._estrus_settings_row(session)
            if not settings.enabled:
                return False
            user = session.scalar(select(UserRecord).where(UserRecord.platform_id == platform_id).with_for_update())
            if user is None:
                return False
            quota = self._estrus_chopper_daily_quota(session, user, settings)
            if quota is None:
                return False
            start = now.astimezone(BEIJING).replace(hour=0, minute=0, second=0, microsecond=0)
            free_used = session.scalar(select(func.count()).select_from(EstrusChopRecord).where(
                EstrusChopRecord.chopper_user_id == user.id,
                EstrusChopRecord.created_at >= start,
                EstrusChopRecord.created_at < start + timedelta(days=1),
                EstrusChopRecord.potion_used.is_(False))) or 0
            if free_used < quota or self._chop_bonus_remaining(session, user, now) < 1:
                return False
            self._spend_chop_bonus(session, user, 1, now)
            return True

    def execute_estrus_chop(self, chopper_platform_id, *, prepaid_potion=None, **kwargs):
        from dataclasses import replace
        from .stock_shareholders import stock_for_chop
        with self.transaction(), self._session() as session:
            self._lock_gameplay_gate(session)
            stock = stock_for_chop(session)
            self._relationship_control(session, lock=True)
            if prepaid_potion is None:
                prepaid_potion = self.consume_chop_attempt_potion(chopper_platform_id, kwargs["now"])
            result = self._execute_estrus_chop(
                chopper_platform_id, prepaid_potion=prepaid_potion, stock=stock, **kwargs
            )
            if prepaid_potion and result.status != 'ok':
                result = replace(result, potion_consumed=1)
            return result


    def latest_relationship_label(self, user_id):
        with self._session() as session:
            row = session.scalar(select(RelationshipRecord).where(
                or_(RelationshipRecord.user_a == user_id, RelationshipRecord.user_b == user_id),
                RelationshipRecord.ended_at.is_(None),
            ).order_by(RelationshipRecord.created_at.desc(), RelationshipRecord.id.desc()).limit(1))
            if row is None:
                return '暂无'
            other_id, title = (row.user_b, row.title_a) if row.user_a == user_id else (row.user_a, row.title_b)
            other = session.get(UserRecord, other_id)
            return f'{other.display_name}的{title}'
