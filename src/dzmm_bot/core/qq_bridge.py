"""Bind QQ users to employees and deliver chat through a separate QQ queue."""

from base64 import b32encode
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from hashlib import sha256
import hmac
import re
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import and_, delete, func, select, text as sql_text, update
from sqlalchemy.exc import IntegrityError

from dzmm_bot.runtime.contracts import InboundMessage
from dzmm_bot.runtime.outbound import BOT_GROUP_MAX_CHARS, BOT_GROUP_MAX_NEWLINES

from .bot_accounts import BOT_PLATFORM_IDS
from .chinese_input import canonicalize_command_content, traditional_to_simplified
from .repository import CoreRepository
from .schema import (
    BEIJING,
    GroupChatRecord,
    InboundRecord,
    PRIMARY_GROUP_CHAT_ID,
    QQBindingRecord,
    QQBindingRequestRecord,
    QQBridgeConfigRecord,
    QQRelayBatchRecord,
    QQRelayLineRecord,
    RankRecord,
    UserRecord,
)

BIND_COMMANDS = {"/绑定qq", "/解绑qq"}
RELAY_COMMAND = "/互通"
SWITCH_GROUP_COMMAND = "/切换群聊"
QQ_COMMAND_SECTIONS = {
    "员工": ("/我", "/余额", "/打卡", "/我的津贴", "/我的档案", "/编辑档案", "/修改名称"),
    "部门与职位": ("/部门", "/部门人数", "/我的部门人数", "/加入部门", "/切换部门", "/职位", "/晋升", "/推荐昵称"),
    "称号与生日": ("/我的称号", "/佩戴称号", "/荣誉榜", "/荣誉历史", "/我的生日", "/设置生日", "/本月生日"),
    "商店与工位": ("/商店", "/我的物品", "/购买", "/我的工位", "/工位背包", "/工位收益表", "/升级装备", "/升级工位", "/装备", "/卸下", "/切换工位"),
    "公演查询": ("/公演日程", "/我的公演预约"),
}
QQ_COMMANDS = {command for commands in QQ_COMMAND_SECTIONS.values() for command in commands} | {
    "/me", "/装备称号", "/编辑称号", "/升级", "/切换工位环境",
}
QQ_GAME_COMMANDS = {
    "/发红包", "/抢红包", "/蹦蹦数字炸弹", "/谁是卧底", "/开始投票", "/投票", "/退出谁是卧底",
}
QQ_GAME_ACTIONS = {"/加入", "/退出", "/开始", "/继续", "/跳过", "/结束游戏"}
BIND_TTL = timedelta(minutes=5)
RELAY_TTL = timedelta(minutes=5)
LEASE_TTL = timedelta(seconds=30)
MAX_TEXT = 1500
CHAT_PREFIX = "【DZ】"
QQ_CHAT_PREFIX = "【次元之力】"
LEGACY_QQ_CHAT_PREFIX = "【QQ】"
DZ_MEDIA_LABELS = {"image": "[图片]", "sticker": "[表情]"}
QQ_MENTION = re.compile(r"<@!?([a-zA-Z0-9_-]+)>")


def _qq_content(text: str, limit: int = MAX_TEXT) -> str:
    content = text.replace("<", "＜")
    encoded = content.encode()
    return content if len(encoded) <= limit else encoded[:limit - 3].decode(errors="ignore") + "…"


def _reply_suffix(quoted: str, source: str, *, author: str | None = None) -> str:
    quoted = " ".join(quoted.split())
    header = quoted.partition(" ")[0]
    if header == CHAT_PREFIX:
        return "（回复 DZ 合并消息）"
    if header in {QQ_CHAT_PREFIX, LEGACY_QQ_CHAT_PREFIX}:
        return "（回复 QQ 合并消息）"
    if not quoted:
        return f"（回复 {source} 消息）"
    excerpt = f"{quoted[:48]}…" if len(quoted) > 48 else quoted
    if author:
        excerpt = f"{author}：{excerpt}"
    return f"（回复「{excerpt}」）"


class BridgeSettings(BaseModel):
    enabled: bool = False
    relay_enabled: bool = False
    group_chat_id: UUID = PRIMARY_GROUP_CHAT_ID
    qq_group: str = Field(default="", max_length=128, pattern=r"^[a-zA-Z0-9_-]*$")
    batch_seconds: int = Field(default=10, ge=1, le=60)
    batch_size: int = Field(default=8, ge=1, le=20)
    minute_limit: int = Field(default=12, ge=1, le=20)
    daily_limit: int = Field(default=800, ge=1, le=1000)
    minute_reserve: int = Field(default=2, ge=0, le=19)
    daily_reserve: int = Field(default=80, ge=0, le=999)

    @model_validator(mode="after")
    def check_limits(self):
        if self.enabled and not self.qq_group:
            raise ValueError("启用时必须填写 QQ 群 OpenID")
        if self.relay_enabled and not self.enabled:
            raise ValueError("请先启用 QQ 绑定和指令")
        if self.minute_reserve >= self.minute_limit or self.daily_reserve >= self.daily_limit:
            raise ValueError("公告预留额度需要小于总额度")
        return self


class QQMention(BaseModel):
    openid: str = Field(min_length=1, max_length=128)
    display_name: str = Field(default="", max_length=128)


class QQEvent(BaseModel):
    message_id: str = Field(min_length=1, max_length=255)
    openid: str = Field(min_length=1, max_length=128)
    room: str | None = Field(default=None, max_length=128)
    display_name: str = Field(default="", max_length=128)
    text: str = Field(max_length=4000)
    quoted_text: str | None = Field(default=None, max_length=4000)
    mentions: dict[str, QQMention] = Field(default_factory=dict)


class RelayResult(BaseModel):
    status: Literal["sent", "failed", "unknown"]


class QQBridge:
    def __init__(
        self, repository: CoreRepository, app_id: str, signing_key: str,
        clock: Callable[[], datetime],
        command_handler: Callable[[InboundMessage], str],
    ):
        self.repository = repository
        self.app_id = app_id
        self.key = signing_key.encode()
        self.clock = clock
        self.command_handler = command_handler

    @staticmethod
    def _config(session, *, lock=False):
        query = select(QQBridgeConfigRecord).where(QQBridgeConfigRecord.id == 1)
        if lock and session.get_bind().dialect.name == "sqlite":
            session.execute(update(QQBridgeConfigRecord).where(QQBridgeConfigRecord.id == 1).values(id=1))
        return session.scalar(query.with_for_update() if lock else query)

    def settings(self, replacement: BridgeSettings | None = None) -> dict:
        with self.repository._session() as session:
            row = self._config(session, lock=replacement is not None)
            if replacement is not None:
                group = session.get(GroupChatRecord, replacement.group_chat_id)
                if group is None or group.deleted_at or (
                    replacement.enabled and (not group.chatroom_id or not group.listening_enabled)
                ):
                    raise HTTPException(422, "请选择已配置的 DZ 群聊")
                values = replacement.model_dump()
                if row is None:
                    row = QQBridgeConfigRecord(id=1, **values)
                    session.add(row)
                else:
                    if (row.group_chat_id, row.qq_group, row.relay_enabled) != (
                        replacement.group_chat_id, replacement.qq_group, replacement.relay_enabled,
                    ):
                        row.relay_scope = uuid4()
                    for name, value in values.items():
                        setattr(row, name, value)
                session.flush()
            config = BridgeSettings() if row is None else BridgeSettings.model_validate(row, from_attributes=True)
            now = self.clock()
            minute, day = self._usage(session, config.qq_group, now)
            dz_minute, dz_day = self._usage(session, config.qq_group, now, "dz")
            pending = expired = 0
            if row is not None:
                pending_query = select(func.count()).select_from(QQRelayLineRecord).where(
                    QQRelayLineRecord.relay_scope == row.relay_scope, QQRelayLineRecord.batch_id.is_(None),
                )
                pending = session.scalar(pending_query.where(QQRelayLineRecord.created_at >= now - RELAY_TTL))
                expired = session.scalar(pending_query.where(
                    QQRelayLineRecord.created_at >= now - timedelta(days=1),
                    QQRelayLineRecord.created_at < now - RELAY_TTL,
                ))
            return {
                **config.model_dump(), "available": True, "pending": pending,
                "minute_used": minute, "daily_used": day, "expired": expired,
                "dz_minute_used": dz_minute, "dz_daily_used": dz_day,
            }

    def _digest(self, message: str) -> bytes:
        return hmac.digest(self.key, message.encode(), "sha256")

    def _code(self, event: QQEvent) -> str:
        return b32encode(self._digest(
            f"qq-code\0{self.app_id}\0{event.openid}\0{event.message_id}"
        )).decode()[:10]

    def _binding_reply(self, session, event, code_text, now):
        value = code_text.strip().removeprefix("#")
        if not re.fullmatch(r"[0-9]{1,9}", value):
            return {"reply": "请发送 /绑定 #员工编号。"}
        user = session.scalar(select(UserRecord).where(UserRecord.employee_number == int(value)))
        current = session.get(QQBindingRecord, (self.app_id, event.openid))
        if current is not None:
            return {"reply": "这个 QQ 已绑定员工，请由原员工在 DZ 主群解除绑定。"}
        if user is None or user.platform_id in BOT_PLATFORM_IDS:
            return {"reply": "未找到可绑定的员工编号。"}
        if session.scalar(select(QQBindingRecord.user_id).where(QQBindingRecord.user_id == user.id)):
            return {"reply": "这个员工已绑定 QQ，请本人在 DZ 主群解除绑定。"}
        request = session.get(QQBindingRequestRecord, (self.app_id, event.message_id))
        code = self._code(event)
        if request is not None:
            if (request.openid != event.openid or request.user_id != user.id
                    or request.used_at is not None or request.created_at + BIND_TTL <= now):
                return {"reply": "这次绑定请求已结束，请重新发起。"}
        else:
            session.execute(delete(QQBindingRequestRecord).where(
                QQBindingRequestRecord.created_at < now - timedelta(days=1),
            ))
            recent = session.scalar(select(func.count()).select_from(QQBindingRequestRecord).where(
                QQBindingRequestRecord.app_id == self.app_id, QQBindingRequestRecord.openid == event.openid,
                QQBindingRequestRecord.created_at > now - BIND_TTL,
            ))
            if recent >= 5:
                return {"reply": "绑定请求过多，请稍后再试。"}
            session.add(QQBindingRequestRecord(
                app_id=self.app_id, message_id=event.message_id, openid=event.openid, user_id=user.id,
                digest=self._digest(f"qq-confirm\0{code}").hex(), created_at=now,
            ))
        return {
            "reply": (
                f"员工 #{user.employee_number:04d} 的 QQ 绑定申请。"
                f"如果这条申请是你本人发起的，请用本人 DZ 账号在主群发 /绑定QQ {code}，5 分钟内有效。"
            ),
            "code": code,
        }

    def confirm(self, platform_id: str, group_id: UUID | None, command: str, code: str) -> str | None:
        if group_id != PRIMARY_GROUP_CHAT_ID:
            return None
        with self.repository._session() as session:
            config = self._config(session, lock=True)
            if config is None or not config.enabled:
                return "QQ 互通尚未启用。"
            user = session.scalar(select(UserRecord).where(UserRecord.platform_id == platform_id))
            if user is None or platform_id in BOT_PLATFORM_IDS:
                return "请使用已入职的 DZ 账号。"
            if command == "/解绑qq":
                result = session.execute(delete(QQBindingRecord).where(QQBindingRecord.user_id == user.id))
                if result.rowcount:
                    session.execute(update(QQBindingRequestRecord).where(
                        QQBindingRequestRecord.user_id == user.id, QQBindingRequestRecord.used_at.is_(None),
                    ).values(used_at=self.clock()))
                return "已解除 QQ 绑定。" if result.rowcount else "当前员工没有 QQ 绑定。"
            failure = "验证码无效、已过期或不属于这个 DZ 账号。"
            if not re.fullmatch(r"[A-Z2-7]{10}", code):
                return failure
            now = self.clock()
            request = session.scalar(select(QQBindingRequestRecord).where(
                QQBindingRequestRecord.app_id == self.app_id,
                QQBindingRequestRecord.digest == self._digest(f"qq-confirm\0{code}").hex(),
                QQBindingRequestRecord.user_id == user.id,
                QQBindingRequestRecord.used_at.is_(None),
                QQBindingRequestRecord.created_at > now - BIND_TTL,
            ).with_for_update())
            if request is None:
                return failure
            try:
                with session.begin_nested():
                    session.add(QQBindingRecord(app_id=self.app_id, openid=request.openid, user_id=user.id))
                    session.execute(update(QQBindingRequestRecord).where(
                        QQBindingRequestRecord.app_id == self.app_id,
                        QQBindingRequestRecord.used_at.is_(None),
                        (QQBindingRequestRecord.user_id == user.id) | (QQBindingRequestRecord.openid == request.openid),
                    ).values(used_at=now))
            except IntegrityError:
                return "员工或 QQ 已有绑定，请检查后重新发起。"
            return f"QQ 绑定成功。员工 #{user.employee_number:04d}。"

    def is_shared_game_command(self, command, platform_id, group_id, now) -> bool:
        if command in QQ_GAME_COMMANDS:
            return True
        if command not in QQ_GAME_ACTIONS:
            return False
        summary = self.repository.active_gameplay_summary(platform_id, now, group_id)
        return summary.game_type in {"number_bomb", "undercover"}

    def _bound_employee(self, session, openid: str) -> UserRecord | None:
        return session.scalar(
            select(UserRecord)
            .join(QQBindingRecord, QQBindingRecord.user_id == UserRecord.id)
            .where(QQBindingRecord.app_id == self.app_id, QQBindingRecord.openid == openid)
        )

    @staticmethod
    def _can_manage_relay(session, user: UserRecord | None) -> bool:
        if user is None or user.platform_id in BOT_PLATFORM_IDS or user.rank_id is None:
            return False
        rank = session.get(RankRecord, user.rank_id)
        return rank is not None and rank.is_board

    def _set_relay(self, session, config, argument: str) -> str:
        action = traditional_to_simplified(argument)
        if action not in {"", "状态", "开", "开启", "关", "关闭"}:
            return "发送 /互通 查看状态，/互通 开 或 /互通 关 修改状态。"
        group = session.get(GroupChatRecord, config.group_chat_id)
        if action not in {"", "状态"}:
            enabled = action in {"开", "开启"}
            if enabled and (group is None or group.deleted_at or not group.listening_enabled or not group.chatroom_id):
                return "当前 DZ 群聊未开启监听，请先配置可用群聊。"
            if enabled != config.relay_enabled:
                config.relay_enabled = enabled
                config.relay_scope = uuid4()
        state = "开启" if config.relay_enabled else "关闭"
        return f"消息互通已{state}。当前 DZ 群聊：{group.name}。" if group else f"消息互通已{state}。"

    def manage_relay_from_dz(self, platform_id: str, group_id: UUID, argument: str) -> str:
        with self.repository._session() as session:
            config = self._config(session, lock=True)
            if config is None or not config.enabled:
                return "QQ 互通尚未配置。"
            user = session.scalar(select(UserRecord).where(UserRecord.platform_id == platform_id))
            if not self._can_manage_relay(session, user):
                return "仅核心董事会成员可以管理消息互通。"
            if config.group_chat_id != group_id:
                return "请在当前配置的 DZ 互通群使用 /互通。"
            return self._set_relay(session, config, argument)

    def _switch_dz_group(self, session, config, name: str) -> str:
        groups = session.scalars(select(GroupChatRecord).where(
            GroupChatRecord.deleted_at.is_(None), GroupChatRecord.listening_enabled.is_(True),
            GroupChatRecord.chatroom_id.is_not(None), GroupChatRecord.chatroom_id != "",
        ).order_by(GroupChatRecord.created_at, GroupChatRecord.id)).all()
        header = "请选择已开启监听的 DZ 群聊。"
        if name:
            header = f"找不到可切换的 DZ 群聊「{name}」。"
            target = next((group for group in groups if group.name == name), None)
            if target is None:
                normalized_name = traditional_to_simplified(name)
                normalized_groups = [(group, traditional_to_simplified(group.name)) for group in groups]
                matches = [group for group, label in normalized_groups if label == normalized_name]
                if not matches:
                    matches = [group for group, label in normalized_groups if label.endswith(normalized_name)]
                if len(matches) == 1:
                    target = matches[0]
                elif matches:
                    header = f"有多个 DZ 群聊匹配「{name}」，请使用完整群名。"
            if target is not None:
                if config.group_chat_id != target.id:
                    config.group_chat_id = target.id
                    config.relay_scope = uuid4()
                state = "开启" if config.relay_enabled else "关闭"
                return f"当前 DZ 群聊已设为「{target.name}」。消息互通已{state}。"
        if not groups:
            return "没有已开启监听的 DZ 群聊。"
        lines = [header, "发送 /切群名 切换，例如 /切茶水间。"]
        lines.extend(f"{group.name}{'（当前）' if group.id == config.group_chat_id else ''}" for group in groups)
        return "\n".join(lines)

    def _mention_names(self, session, event: QQEvent, text: str) -> dict[str, str]:
        aliases = set(QQ_MENTION.findall(text)) | set(QQ_MENTION.findall(event.quoted_text or ""))
        if not aliases:
            return {}
        targets = {
            alias: event.mentions[alias].openid if alias in event.mentions else alias
            for alias in aliases
        }
        employees = dict(session.execute(
            select(QQBindingRecord.openid, UserRecord.display_name)
            .join(UserRecord, UserRecord.id == QQBindingRecord.user_id)
            .where(QQBindingRecord.app_id == self.app_id, QQBindingRecord.openid.in_(targets.values()))
        ).all())
        names = {}
        for alias, openid in targets.items():
            fallback = event.mentions[alias].display_name if alias in event.mentions else ""
            names[alias] = employees.get(openid) or fallback or "QQ 群友"
        return names

    def _legacy_event_exists(self, session, event: QQEvent, message_id: str) -> bool:
        """Find pre-upgrade receipts using the existing per-group and per-chat indexes."""
        inbound = InboundRecord
        direct_chat = f"qq:{self.app_id}:{event.openid}"
        if event.room is not None:
            direct_chat = f"qq:{self.app_id}:relay:{event.room}"
        if session.scalar(select(inbound.id).where(
            sql_text("source_type = 'direct'"), inbound.chatroom_id == direct_chat,
            inbound.platform_message_id == message_id,
        ).limit(1)) is not None:
            return True
        if event.room is None:
            return False
        in_group = select(inbound.id).where(
            sql_text("source_type = 'group'"), inbound.group_chat_id == GroupChatRecord.id,
            inbound.platform_message_id == message_id,
        ).exists()
        return session.scalar(select(GroupChatRecord.id).where(in_group).limit(1)) is not None

    def receive_qq(self, event: QQEvent, shared_game_handler) -> dict:
        text = event.text.strip()
        if text.startswith("／"):
            text = "/" + text[1:]
        raw_text = text
        text = canonicalize_command_content(text)
        if not text and event.quoted_text is None:
            return {}
        command, *arguments = text.split(maxsplit=1) or [""]
        argument = arguments[0] if arguments else ""
        switch = command.startswith("/切") and command not in QQ_COMMANDS
        relay_control = command == RELAY_COMMAND or switch
        now = self.clock()
        with self.repository.transaction(), self.repository._session() as session:
            config = self._config(session, lock=(command == "/绑定" or relay_control))
            if config is None or not config.enabled or (event.room is not None and event.room != config.qq_group):
                return {}
            if command == "/绑定":
                return self._binding_reply(session, event, argument, now)
            if command == "/帮助":
                lines = ["发送 /绑定 #员工编号，再由本人在 DZ 主群确认。"]
                lines.extend(f"{section}｜{' '.join(commands)}" for section, commands in QQ_COMMAND_SECTIONS.items())
                if config.relay_enabled:
                    lines.append("同局玩法｜/发红包 /抢红包 /蹦蹦数字炸弹 /谁是卧底 /加入 /当前游戏")
                if event.room is not None and self._can_manage_relay(session, self._bound_employee(session, event.openid)):
                    lines.append("互通管理｜/互通 开 /互通 关 /切换群聊 /切群名")
                return {"reply": "\n".join(lines)}
            digest = sha256(event.message_id.encode()).hexdigest()
            message_id = f"qq:{self.app_id}:{digest}"
            # The target DZ group and employee binding may change between
            # deliveries. Claim the event in a stable scope before any wallet,
            # game or relay effect; the receipt rolls back with those effects.
            _, received = self.repository.accept_inbound(InboundMessage(
                f"qq-event:{self.app_id}:{digest}",
                f"qq:{self.app_id}:{event.openid}", "[QQ事件回执]", now,
                source_type="direct", chatroom_id=f"qq:{self.app_id}:events",
                content_type="system",
            ))
            if not received or self._legacy_event_exists(session, event, message_id):
                return {}
            if relay_control:
                if event.room is None:
                    return {"reply": "请在已配置的 QQ 互通群使用此指令。"}
                user = self._bound_employee(session, event.openid)
                if not self._can_manage_relay(session, user):
                    return {"reply": "仅已绑定 QQ 的核心董事会成员可以管理消息互通。"}
                # A stable QQ scope deduplicates commands even after the DZ group changes.
                _, inserted = self.repository.accept_inbound(InboundMessage(
                    message_id, user.platform_id, SWITCH_GROUP_COMMAND if switch else RELAY_COMMAND,
                    now, source_type="direct", chatroom_id=f"qq:{self.app_id}:relay:{event.room}", content_type="system",
                ))
                if not inserted:
                    return {}
                if switch:
                    name = argument if command == SWITCH_GROUP_COMMAND else raw_text[len("/切"):].strip()
                    reply = self._switch_dz_group(session, config, name)
                else:
                    reply = self._set_relay(session, config, argument)
                return {"reply": _qq_content(reply)}
            shared_game = command in QQ_GAME_COMMANDS or command in QQ_GAME_ACTIONS
            if command in QQ_COMMANDS or shared_game or command == "/当前游戏":
                user = self._bound_employee(session, event.openid)
                if user is None:
                    return {"reply": "请先发送 /绑定 #员工编号，并在 DZ 主群确认。"}
                group = None if event.room is None else session.get(GroupChatRecord, config.group_chat_id)
                if event.room is not None and (
                    group is None or group.deleted_at or not group.listening_enabled or not group.chatroom_id
                ):
                    return {"reply": "对应的 DZ 群聊暂未启用。"}
                if command == "/当前游戏":
                    summary = self.repository.active_gameplay_summary(
                        user.platform_id, now, None if group is None else group.id,
                    )
                    if summary.game_type == "random_event":
                        return {"reply": "当前没有可从 QQ 操作的同局游戏。"}
                message = InboundMessage(
                    message_id, user.platform_id, text, now,
                    source_type="direct" if group is None else "group",
                    chatroom_id=f"qq:{self.app_id}:{event.openid}" if group is None else group.chatroom_id,
                )
                if shared_game:
                    if group is None or not config.relay_enabled:
                        return {"reply": "请在已开启互通的 QQ 群使用同局指令。"}
                    self.repository.lock_gameplay_order()
                    if not self.is_shared_game_command(command, user.platform_id, group.id, now):
                        return {"reply": "当前没有可从 QQ 操作的同局游戏。发 /当前游戏 查看进度。"}
                    if self.repository.active_random_event_state(group.id) is None:
                        shared_game_handler(message, from_qq_game=True)
                        return {}
                    message = replace(message, metadata={"qq_reply_only": True})
                _, inserted = self.repository.accept_inbound(
                    replace(message, content=command, content_type="system"),
                    None if group is None else group.id,
                )
                if not inserted:
                    return {}
                reply = self.command_handler(message)
                return {"reply": _qq_content(reply)} if reply else {}
            if not config.relay_enabled or event.room is None or text.startswith(("/", "!", "！", f"{CHAT_PREFIX}\n")):
                return {}
            group = session.get(GroupChatRecord, config.group_chat_id)
            if group is None or group.deleted_at or not group.listening_enabled or not group.chatroom_id:
                return {}
            if self.repository.active_random_event_state(group.id) is not None:
                return {}
            user = self._bound_employee(session, event.openid)
            sender = " ".join((user.display_name if user else event.display_name).split()) or "QQ 群友"
            mention_names = self._mention_names(session, event, text)

            def display_mention(match):
                return "@" + mention_names[match[1]]

            text = QQ_MENTION.sub(display_mention, text)
            if event.quoted_text is not None:
                quoted = QQ_MENTION.sub(display_mention, event.quoted_text)
                text += _reply_suffix(quoted, "QQ")
            line = _qq_content(
                f"{sender}：{' '.join(text.split())}",
                BOT_GROUP_MAX_CHARS - len(QQ_CHAT_PREFIX.encode()) - 1,
            )
            inbound, inserted = self.repository.accept_inbound(InboundMessage(
                message_id, f"qq:{self.app_id}:{event.openid}", line,
                now, chatroom_id=group.chatroom_id,
            ), group.id)
            if inserted:
                session.add(QQRelayLineRecord(
                    source_id=inbound.id, relay_scope=config.relay_scope, destination="dz",
                    text=line, priority=False, created_at=now,
                ))
            return {}

    def queue_dz(self, source_id: UUID, group_id: UUID | None, message: InboundMessage) -> None:
        if group_id is None or message.source_type != "group" or message.sender_platform_id in BOT_PLATFORM_IDS:
            return
        if message.content_type == "text":
            text = message.content.lstrip()
            if not text or text.startswith(("/", "／", "!", "！", f"{QQ_CHAT_PREFIX}\n", f"{LEGACY_QQ_CHAT_PREFIX}\n")):
                return
            text = " ".join(text.split())
        else:
            text = DZ_MEDIA_LABELS.get(message.content_type)
            if text is None:
                return
        now = self.clock()
        if message.received_at < now - RELAY_TTL:
            return
        with self.repository._session() as session:
            config = self._config(session)
            if config is None or not config.relay_enabled or config.group_chat_id != group_id:
                return
            if self.repository.active_random_event_state(group_id) is not None:
                return
            reference = message.reference
            sender_ids = {message.sender_platform_id}
            if reference is not None:
                sender_ids.add(reference.sender_platform_id)
            identities = session.execute(
                select(UserRecord, QQBindingRecord.user_id)
                .outerjoin(
                    QQBindingRecord,
                    and_(QQBindingRecord.user_id == UserRecord.id, QQBindingRecord.app_id == self.app_id),
                )
                .where(UserRecord.platform_id.in_(sender_ids))
            )
            names = {}
            for user, bound in identities:
                nickname = user.display_name if bound else user.platform_nickname or user.display_name
                names[user.platform_id] = " ".join(nickname.split()) or "DZ 群友"
            name = names.get(message.sender_platform_id, "DZ 群友")
            if reference is not None:
                quoted = DZ_MEDIA_LABELS.get(reference.content_type, "")
                if reference.content_type == "text":
                    quoted = reference.text or ""
                    first = quoted.lstrip().split(maxsplit=1)
                    command = canonicalize_command_content(first[0].replace("／", "/", 1)).casefold() if first else ""
                    if command in BIND_COMMANDS:
                        quoted = ""
                author = names.get(reference.sender_platform_id, "DZ 群友")
                text += _reply_suffix(quoted, "DZ", author=author)
            line = f"{name}：{text}"
            session.add(QQRelayLineRecord(
                source_id=source_id, relay_scope=config.relay_scope,
                text=_qq_content(line, MAX_TEXT - len(CHAT_PREFIX.encode()) - 1),
                priority=False, created_at=now,
            ))
            session.flush()

    def queue_notice(self, source_id: UUID, group_id: UUID | None, text: str) -> None:
        with self.repository._session() as session:
            config = self._config(session)
            if config is not None and config.relay_enabled and config.group_chat_id == group_id:
                if self.repository.active_random_event_state(config.group_chat_id) is not None:
                    return
                session.add(QQRelayLineRecord(
                    source_id=source_id, relay_scope=config.relay_scope,
                    text=_qq_content(text), priority=True, created_at=self.clock(),
                ))
                session.flush()

    @staticmethod
    def _usage(session, qq_group, now, destination="qq"):
        day_start = now.astimezone(BEIJING).replace(hour=0, minute=0, second=0, microsecond=0)
        batch = QQRelayBatchRecord
        return tuple(session.scalar(select(func.count()).select_from(batch).where(
            batch.qq_group == qq_group, batch.destination == destination, batch.created_at > cutoff,
        )) for cutoff in (now - timedelta(minutes=1), day_start - timedelta(microseconds=1)))

    def _chat_batch(self, session, config, now, destination, minute, day):
        minute_budget = config.minute_limit - config.minute_reserve
        daily_budget = config.daily_limit - config.daily_reserve
        if minute >= minute_budget or day >= daily_budget:
            return None
        limit = min(config.batch_size, BOT_GROUP_MAX_NEWLINES) if destination == "dz" else config.batch_size
        size = BOT_GROUP_MAX_CHARS if destination == "dz" else MAX_TEXT
        body = QQ_CHAT_PREFIX if destination == "dz" else CHAT_PREFIX
        line = QQRelayLineRecord
        candidates = session.scalars(select(line).where(
            line.relay_scope == config.relay_scope, line.destination == destination,
            line.batch_id.is_(None), line.created_at >= now - RELAY_TTL, line.priority.is_(False),
        ).order_by(line.created_at, line.ordering).limit(limit)).all()
        if not candidates:
            return None
        lines = []
        for item in candidates:
            if len(body.encode()) + len(item.text.encode()) + 1 > size:
                break
            body += "\n" + item.text
            lines.append(item)
        room_busy = minute >= minute_budget * 0.8 or day >= daily_budget * 0.8
        wait = timedelta(seconds=config.batch_seconds * (2 if room_busy else 1))
        if len(lines) < limit and len(lines) == len(candidates) and candidates[0].created_at + wait > now:
            return None
        return lines, body

    def _record_batch(self, session, config, now, lines, *, destination, status):
        batch = QQRelayBatchRecord(qq_group=config.qq_group, created_at=now, destination=destination, status=status)
        session.add(batch)
        session.flush()
        for item in lines:
            item.batch_id = batch.id
        return batch

    def _queue_dz_batch(self, session, config, now):
        minute, day = self._usage(session, config.qq_group, now, "dz")
        pending = self._chat_batch(session, config, now, "dz", minute, day)
        if pending is None:
            return
        lines, body = pending
        group = session.get(GroupChatRecord, config.group_chat_id)
        if group is None or group.deleted_at or not group.listening_enabled or not group.chatroom_id:
            return
        self.repository.enqueue_outbound(
            lines[0].source_id, body, group_chat_id=group.id,
            destination_chatroom_id=group.chatroom_id, reference_inbound=False,
        )
        self._record_batch(session, config, now, lines, destination="dz", status="queued")

    def claim(self) -> dict | None:
        now = self.clock()
        with self.repository.transaction(), self.repository._session() as session:
            row = self._config(session, lock=True)
            if row is None or not row.relay_enabled:
                return None
            if self.repository.active_random_event_state(row.group_chat_id) is not None:
                return None
            line = QQRelayLineRecord
            batch = QQRelayBatchRecord
            session.execute(delete(line).where(line.created_at < now - timedelta(days=1)))
            session.execute(delete(batch).where(batch.created_at < now - timedelta(days=2)))
            self._queue_dz_batch(session, row, now)
            session.execute(update(batch).where(batch.status == "leased", batch.created_at < now - LEASE_TTL)
                            .values(status="unknown"))
            if session.scalar(select(batch.id).where(
                batch.qq_group == row.qq_group, batch.status == "leased",
            ).limit(1)) is not None:
                return None
            minute, day = self._usage(session, row.qq_group, now)
            if minute >= row.minute_limit or day >= row.daily_limit:
                return None
            available = (
                line.relay_scope == row.relay_scope,
                line.destination == "qq",
                line.batch_id.is_(None),
                line.created_at >= now - RELAY_TTL,
            )
            priority = session.scalar(select(line).where(*available, line.priority.is_(True))
                                      .order_by(line.created_at, line.source_id).limit(1))
            if priority is not None:
                lines = [priority]
                body = priority.text
            else:
                pending = self._chat_batch(session, row, now, "qq", minute, day)
                if pending is None:
                    return None
                lines, body = pending
            lease = self._record_batch(session, row, now, lines, destination="qq", status="leased")
            return {"id": lease.id, "room": lease.qq_group, "text": body}

    def finish(self, batch_id: UUID, status: str) -> None:
        with self.repository._session() as session:
            session.execute(update(QQRelayBatchRecord).where(
                QQRelayBatchRecord.id == batch_id, QQRelayBatchRecord.status == "leased",
            ).values(status=status))

    def router(self, authorize, shared_game_handler) -> APIRouter:
        router = APIRouter(prefix="/internal/qq", dependencies=[Depends(authorize)])

        @router.get("/settings")
        def settings():
            return self.settings()

        @router.put("/settings")
        def save(payload: BridgeSettings):
            return self.settings(payload)

        @router.post("/events")
        def event(payload: QQEvent):
            return self.receive_qq(payload, shared_game_handler)

        @router.post("/relay/claim")
        def claim():
            return self.claim()

        @router.post("/relay/{batch_id}/finish")
        def finish(batch_id: UUID, payload: RelayResult):
            self.finish(batch_id, payload.status)
            return {"ok": True}

        return router
