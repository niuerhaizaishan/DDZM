from .relationships import RELATIONSHIP_COMMANDS
from dataclasses import dataclass, replace
from datetime import datetime
import logging
from typing import Protocol
from uuid import UUID, uuid4

import httpx

from dzmm_bot.runtime.contracts import InboundMessage

from .ai_mentions import ai_mention_content
from .chinese_input import canonicalize_command_content
from .repository import CoreRepository
from .equipment import EQUIPMENT_COMMANDS
from .newcomer_player import COMMANDS as NEWCOMER_COMMANDS, handle as handle_newcomer, is_player_command
from .newcomer_integration import welcome as newcomer_welcome, take_notices
from .schema import PRIMARY_GROUP_CHAT_ID
from .random_event_submissions import (
    RandomEventSubmissionHandler,
    SUBMISSION_COMMANDS,
    SubmissionReply,
)


_DIRECT_COMMANDS = {
    *EQUIPMENT_COMMANDS, "/装备商店", "/工位商店",
    "/我的称号", "/佩戴称号", "/装备称号", "/编辑称号", "/荣誉榜", "/荣誉历史", "/定义赛季称号",
    "/报数", "/发红包", "/抢红包", "/余额", "/我的物品", "/我",
    "/帮助", "/当前游戏", "/我的档案", "/我的部门人数", "/打卡", "/推荐昵称",
    "/编辑档案", "/编辑档案形象", "/商店", "/购买",
    "/股市", "/我的持仓", "/我的持股",
    "/使用", "/邀请参与", "/取消使用", "/同意使用", "/拒绝使用",
    "/加入", "/退出", "/开始",
    "/答案", "/继续", "/收手", "/投降", "/跳过", "/结束游戏", "/看牌", "/上场",
    "/上架暗网", "/取消上架", "/确认", "/报价", "/公开", "/不公开",
    "/查看暗网", "/登陆暗网", "/登录暗网", "/暗网", "/确认收货", "/投诉",
    "/我的公演预约", "/取消公演预约", "/延期", "/公司的故事集",
    # 投票是全公司对"下一场演什么"的表决，私聊也要给一句「回群里投」
    "/事件投票", "/事件投票情况",
    "/删除黑历史",
    "/ban", "/是",
    "/下一页",
    "/看骰", "/跳开", "/我的罚款",
    "/设置性别", "/修改性别",
}
_DIRECT_COMMANDS.update(RELATIONSHIP_COMMANDS)
_DIRECT_COMMANDS.update(NEWCOMER_COMMANDS)
_DIRECT_COMMANDS.update({"/色色星盘", "/转", "/选", "/发起惩罚", "/确认惩罚", "/股票冠名", "/定义股东收藏品"})

_RANDOM_EVENT_INDEPENDENT_COMMANDS = {
    "/象棋",
    "/斗地主",
    "/我的称号", "/佩戴称号", "/装备称号", "/编辑称号", "/荣誉榜", "/荣誉历史", "/定义赛季称号",
    "/发红包", "/抢红包", "/打赏", "/余额", "/当前游戏", "/随礼",
    "/随机事件时间表", "/使用", "/选择", "/下一页", "/确认优选投稿",
    "/确认广告位", "/取消使用",
}

_LOGGER = logging.getLogger(__name__)


class CommandHandler(Protocol):
    def handle(self, message: InboundMessage) -> str | list[str] | None: ...


class NoopCommandHandler:
    def handle(self, message: InboundMessage) -> None:
        return None


@dataclass(frozen=True)
class CommandReply:
    text: str
    recall_after_seconds: int | None = None
    memory_round_id: UUID | None = None
    memory_guild_round_id: UUID | None = None
    destination_chatroom_id: str | None = None
    delivery_kind: str = "group"
    content_type: str = "text"
    image_url: str | None = None
    image_alt: str | None = None
    force_group_destination: bool = False
    group_chat_id: UUID | None = None
    reference_inbound: bool = True


@dataclass(frozen=True)
class ReceiveResult:
    message_id: UUID
    inserted: bool


@dataclass(frozen=True)
class GroupMessageContext:
    group_chat_id: UUID
    chatroom_id: str


class CoreService:
    def __init__(
        self,
        repository: CoreRepository,
        command_handler: CommandHandler | None = None,
        *,
        cover_image_validator=None,
    ) -> None:
        self._repository = repository
        self._command_handler = command_handler or NoopCommandHandler()
        self._submission_handler = RandomEventSubmissionHandler(repository)
        self._cover_image_validator = cover_image_validator
        self._chat_drop_last_judged: dict[str, datetime] = {}

    def receive_inbound(self, message: InboundMessage) -> ReceiveResult:
        with self._repository.transaction():
            if (
                message.source_type == "direct"
                and message.chatroom_id is not None
                and self._repository.is_registered_group_room(message.chatroom_id)
            ):
                _LOGGER.warning("Rejected private inbound from registered group room %s", message.chatroom_id)
                return ReceiveResult(uuid4(), False)
            group_context: GroupMessageContext | None = None
            if (
                message.source_type == "group"
                and self._repository.group_chat_bootstrap_ready()
            ):
                if message.chatroom_id is None:
                    return ReceiveResult(uuid4(), False)
                group = self._repository.resolve_enabled_group_chat(
                    message.chatroom_id
                )
                if group is None or group.chatroom_id is None:
                    return ReceiveResult(uuid4(), False)
                group_context = GroupMessageContext(group.id, group.chatroom_id)
            dispatch_content = canonicalize_command_content(message.content)
            command_parts = dispatch_content.strip().split(maxsplit=1)
            if command_parts and command_parts[0] == "/甩锅":
                self._repository.lock_gameplay_order()
            stored, inserted = self._repository.accept_inbound(
                message,
                None if group_context is None else group_context.group_chat_id,
            )
            if not inserted:
                return ReceiveResult(stored.id, False)
            with self._repository._session() as session:
                session.info["newcomer_inbound"] = message
                session.info["inbound_message_id"] = stored.id
            if group_context is not None:
                welcome_text = newcomer_welcome(self._repository, message, stored.id, group_context.group_chat_id)
                if welcome_text:
                    self._repository.enqueue_system_outbound(
                        welcome_text, group_chat_id=group_context.group_chat_id,
                        destination_chatroom_id=group_context.chatroom_id,
                    )
            if message.content_type == "system":
                # 平台入群系统消息同时供拉新归因和新手欢迎使用。
                try:
                    self._repository.record_referral_from_system(
                        message, message.received_at
                    )
                except Exception:
                    _LOGGER.exception("referral attribution failed")
                return ReceiveResult(stored.id, True)
            message = replace(message, content=dispatch_content)
            command = command_parts[0] if command_parts else ""
            if command in {"/ban", "/是"} and message.source_type == "group":
                management_reply = self._command_handler.handle(message)
                self._enqueue_replies(
                    stored.id, management_reply, group_context=group_context
                )
                return ReceiveResult(stored.id, True)
            if command in SUBMISSION_COMMANDS:
                self._repository.ensure_command_definitions()
                if not self._repository.is_command_enabled(command):
                    return ReceiveResult(stored.id, True)
                submission_reply = self._submission_handler.handle(message)
                self._enqueue_replies(
                    stored.id, submission_reply, group_context=group_context
                )
                return ReceiveResult(stored.id, True)
            if message.source_type == "direct":
                if message.content_type == "text" and is_player_command(message.content):
                    self._repository.ensure_command_definitions()
                    if self._repository.is_command_enabled("/新手"):
                        if message.chatroom_id:
                            self._repository.upsert_direct_chats([(message.sender_platform_id, message.chatroom_id)], message.received_at)
                        direct_reply = handle_newcomer(self._repository, message, None)
                        self._enqueue_replies(
                            stored.id, direct_reply,
                            default_destination_chatroom_id=message.chatroom_id,
                        )
                    return ReceiveResult(stored.id, True)
                parts = message.content.strip().split(maxsplit=1)
                command = parts[0] if parts else ""
                draft_step = self._repository.performance_draft_step(
                    message.sender_platform_id, message.received_at
                )
                draft_control_command = (
                    command == "/确认" and draft_step == "confirm"
                ) or (
                    command == "/跳过" and draft_step == "cover"
                )
                ad_slot_step = self._repository.random_event_ad_slot_draft_step(
                    message.sender_platform_id, message.received_at
                )
                if ad_slot_step is not None and command in {
                    "/选择",
                    "/下一页",
                    "/确认优选投稿",
                    "/确认广告位",
                    "/取消使用",
                }:
                    direct_reply = self._random_event_ad_slot_reply(
                        self._repository.consume_random_event_ad_slot_draft(
                            message.sender_platform_id,
                            message.content,
                            message.received_at,
                            guided_by_schedule=False,
                        )
                    )
                elif draft_step is not None and (
                    draft_control_command
                    or not message.content.lstrip().startswith("/")
                ):
                    if message.content_type == "image" and draft_step == "cover":
                        if self._cover_image_validator is None or message.image_url is None:
                            direct_reply = "公演封面读取失败，请重新发送图片。"
                        else:
                            try:
                                cover = self._cover_image_validator.validate(
                                    message.image_url
                                )
                            except ValueError as error:
                                direct_reply = str(error)
                            except httpx.HTTPError:
                                direct_reply = "公演封面读取失败，请重新发送图片。"
                            else:
                                result = self._repository.consume_performance_draft_input(
                                    message.sender_platform_id,
                                    stored.id,
                                    message.received_at,
                                    text=message.content,
                                    image_url=cover.url,
                                    image_alt=message.image_alt,
                                )
                                direct_reply = self._performance_draft_reply(result)
                    else:
                        result = self._repository.consume_performance_draft_input(
                            message.sender_platform_id,
                            stored.id,
                            message.received_at,
                            text=message.content,
                        )
                        direct_reply = self._performance_draft_reply(result)
                elif parts and command in _DIRECT_COMMANDS:
                    direct_reply = self._command_handler.handle(message)
                elif not message.content.lstrip().startswith("/"):
                    direct_reply = self._submission_handler.handle(message)
                    if direct_reply is None:
                        adult_result = self._repository.consume_adult_card_scene(
                            message.sender_platform_id,
                            message.content,
                            message.received_at,
                        )
                        direct_reply = self._adult_card_scene_reply(adult_result)
                        if direct_reply is None:
                            draft_reply = self._repository.consume_dark_market_draft_text(
                                message.sender_platform_id,
                                message.content,
                                message.received_at,
                            )
                            direct_reply = self._dark_market_draft_reply(draft_reply)
                else:
                    return ReceiveResult(stored.id, True)
                direct_reply = self._with_newcomer_notices(message, direct_reply)
                self._enqueue_replies(
                    stored.id,
                    direct_reply,
                    default_destination_chatroom_id=message.chatroom_id,
                )
                return ReceiveResult(stored.id, True)
            if group_context is not None:
                performance_state = self._repository.active_performance_state(
                    group_context.group_chat_id
                )
                if performance_state is not None:
                    allowed_command = (
                        performance_state == "performing" and command == "/end"
                    ) or (
                        performance_state == "tipping" and command == "/打赏"
                    ) or command in {"/我的称号", "/佩戴称号", "/装备称号", "/编辑称号", "/荣誉榜", "/荣誉历史", "/定义赛季称号"}
                    if allowed_command:
                        performance_reply = self._command_handler.handle(message)
                        self._enqueue_replies(
                            stored.id,
                            performance_reply,
                            group_context=group_context,
                        )
                        self._repository.record_ai_memory_message(
                            stored.id,
                            message.sender_platform_id,
                            False,
                            message.received_at,
                        )
                        return ReceiveResult(stored.id, True)
                    if message.content.lstrip().startswith("/"):
                        blocked = (
                            "公演正在进行，仅参演人员可使用 /end。"
                            if performance_state == "performing"
                            else "公演打赏阶段仅开放 /打赏 指令。"
                        )
                        self._repository.enqueue_outbound(
                            stored.id,
                            blocked,
                            group_chat_id=group_context.group_chat_id,
                            destination_chatroom_id=group_context.chatroom_id,
                        )
                        self._repository.record_ai_memory_message(
                            stored.id,
                            message.sender_platform_id,
                            False,
                            message.received_at,
                        )
                        return ReceiveResult(stored.id, True)
                    stage = self._repository.classify_performance_message(
                        message.sender_platform_id,
                        stored.id,
                        message.content,
                        group_context.group_chat_id,
                    )
                    self._repository.record_ai_memory_message(
                        stored.id,
                        message.sender_platform_id,
                        False,
                        message.received_at,
                    )
                    if stage in {"participant", "observer_valid"}:
                        return ReceiveResult(stored.id, True)
                    if stage == "observer_invalid":
                        self._repository.enqueue_outbound(
                            stored.id,
                            "公演正在进行，请使用括号进行场外交流。",
                            group_chat_id=group_context.group_chat_id,
                            destination_chatroom_id=group_context.chatroom_id,
                        )
                        return ReceiveResult(stored.id, True)
            # Workstation rule locks precede user activity writes, matching web
            # actions/admin/settlement lock order under PostgreSQL.
            if group_context is not None and command_parts and command_parts[0] in {
                "/升级", "/升级装备", "/升级工位", "/装备", "/卸下",
                "/切换工位环境", "/切换工位", "/精修工位",
            }:
                with self._repository._session() as session:
                    self._repository.lock_workstation_rules(session)
            self._repository.record_activity(
                message.sender_platform_id, message.received_at, message.content
            )
            event_message_status = self._repository.record_random_event_round(
                message.sender_platform_id,
                message.received_at,
                message.content,
                (
                    PRIMARY_GROUP_CHAT_ID
                    if group_context is None
                    else group_context.group_chat_id
                ),
            )
            independent_command = bool(
                command_parts
                and command_parts[0] in _RANDOM_EVENT_INDEPENDENT_COMMANDS
            )
            replies: list[CommandReply] = []
            event_state = self._repository.active_random_event_state(
                PRIMARY_GROUP_CHAT_ID
                if group_context is None
                else group_context.group_chat_id
            )
            profile = (
                self._repository.get_user_profile(message.sender_platform_id)
                if message.content.strip() == "/结束游戏"
                else None
            )
            board_force_end = profile is not None and profile.rank.is_board
            if event_state is not None:
                ordinary_tipping_message = (
                    event_state == "tipping"
                    and not message.content.lstrip().startswith("/")
                )
                if (
                    not independent_command
                    and event_message_status in {"participant", "observer_valid"}
                ):
                    self._repository.record_ai_memory_message(
                        stored.id,
                        message.sender_platform_id,
                        False,
                        message.received_at,
                    )
                    return ReceiveResult(stored.id, True)
                settings = self._repository.get_random_event_settings()
                if (
                    not board_force_end
                    and not independent_command
                    and not ordinary_tipping_message
                    and not _allows_random_event_command(
                        message.content, event_state, settings
                    )
                ):
                    self._repository.record_ai_memory_message(
                        stored.id,
                        message.sender_platform_id,
                        False,
                        message.received_at,
                    )
                    self._repository.enqueue_outbound(
                        stored.id,
                        settings.blocked_message,
                        0,
                        group_chat_id=(
                            None
                            if group_context is None
                            else group_context.group_chat_id
                        ),
                        destination_chatroom_id=(
                            None
                            if group_context is None
                            else group_context.chatroom_id
                        ),
                    )
                    return ReceiveResult(stored.id, True)
            ad_slot_step = self._repository.random_event_ad_slot_draft_step(
                message.sender_platform_id, message.received_at
            )
            if ad_slot_step is not None and command in {
                "/选择", "/下一页", "/确认优选投稿", "/确认广告位", "/取消使用",
            }:
                reply = self._random_event_ad_slot_reply(
                    self._repository.consume_random_event_ad_slot_draft(
                        message.sender_platform_id,
                        message.content,
                        message.received_at,
                        guided_by_schedule=True,
                    )
                )
            else:
                reply = None
            had_active_game_context = self._repository.user_has_active_game_context(
                message.sender_platform_id,
                None if group_context is None else group_context.group_chat_id,
            )
            if (
                group_context is not None
                and event_message_status == "none"
                and not had_active_game_context
                and not message.content.lstrip().startswith("/")
                and self._chat_drop_due(message)
            ):
                self._repository.grant_chat_drop_allowance(
                    message.sender_platform_id,
                    message.received_at,
                    chatroom_id=group_context.chatroom_id,
                )
            if reply is None:
                reply = self._command_handler.handle(message)
            if is_player_command(message.content):
                self._discard_newcomer_notices(message)
            else:
                reply = self._with_newcomer_notices(message, reply)
            if isinstance(reply, list):
                replies.extend(
                    item if isinstance(item, CommandReply) else CommandReply(item)
                    for item in reply
                )
            elif reply is not None:
                replies.append(
                    reply if isinstance(reply, CommandReply) else CommandReply(reply)
                )
            if not replies:
                settings = self._repository.get_ai_assistant_settings()
                mention_content = ai_mention_content(
                    message.content, settings.trigger_prefixes
                )
                if mention_content is not None:
                    result = self._repository.try_enqueue_ai_request(
                        stored.id,
                        message.sender_platform_id,
                        mention_content,
                        message.received_at,
                    )
                    if result.state == "not_joined":
                        replies.append(CommandReply("请先用 /入职 名字 加入摸鱼公司。"))
                    elif result.state == "over_limit":
                        replies.append(
                            CommandReply(
                                self._repository.get_ai_assistant_settings().over_limit_reply
                            )
                        )
            eligible = (
                bool(message.content.strip())
                and not message.content.lstrip().startswith(("/", "(", "（"))
                and event_message_status == "none"
                and not had_active_game_context
                and not self._repository.user_has_active_game_context(
                    message.sender_platform_id,
                    None if group_context is None else group_context.group_chat_id,
                )
            )
            self._repository.record_ai_memory_message(
                stored.id,
                message.sender_platform_id,
                eligible,
                message.received_at,
            )
            for reply_index, reply in enumerate(replies):
                reference_options = {} if reply.reference_inbound else {"reference_inbound": False}
                destination_chatroom_id = reply.destination_chatroom_id
                group_chat_id = reply.group_chat_id
                if reply.delivery_kind == "group" and group_context is not None:
                    group_chat_id = group_chat_id or group_context.group_chat_id
                    destination_chatroom_id = (
                        destination_chatroom_id or group_context.chatroom_id
                    )
                if reply.content_type == "image":
                    if reply.image_url is None:
                        raise RuntimeError("图片回复缺少图片地址")
                    self._repository.enqueue_image_outbound(
                        stored.id,
                        reply.image_url,
                        reply_index,
                        image_alt=reply.image_alt or "image",
                        group_chat_id=group_chat_id,
                        destination_chatroom_id=destination_chatroom_id,
                        delivery_kind=reply.delivery_kind,
                    )
                    continue
                if (
                    reply.recall_after_seconds is None
                    and reply.memory_round_id is None
                    and reply.memory_guild_round_id is None
                ):
                    if (
                        reply.destination_chatroom_id is None
                        and reply.delivery_kind == "group"
                    ):
                        self._repository.enqueue_outbound(
                            stored.id,
                            reply.text,
                            reply_index,
                            group_chat_id=group_chat_id,
                            destination_chatroom_id=destination_chatroom_id,
                            content_type=reply.content_type,
                            **reference_options,
                        )
                    else:
                        self._repository.enqueue_outbound(
                            stored.id,
                            reply.text,
                            reply_index,
                            group_chat_id=group_chat_id,
                            destination_chatroom_id=destination_chatroom_id,
                            delivery_kind=reply.delivery_kind,
                            content_type=reply.content_type,
                            **reference_options,
                        )
                    continue
                self._repository.enqueue_outbound(
                    stored.id,
                    reply.text,
                    reply_index,
                    recall_after_seconds=reply.recall_after_seconds,
                    memory_round_id=reply.memory_round_id,
                    memory_guild_round_id=reply.memory_guild_round_id,
                    group_chat_id=group_chat_id,
                    destination_chatroom_id=destination_chatroom_id,
                    delivery_kind=reply.delivery_kind,
                    content_type=reply.content_type,
                    **reference_options,
                )
            return ReceiveResult(stored.id, True)

    def _chat_drop_due(self, message: InboundMessage) -> bool:
        """摸鱼吃瓜部水群掉落判定：同人冷却秒数后台可设，0 为不冷却。"""
        sender = message.sender_platform_id
        received_at = message.received_at
        cooldown = self._repository.chat_drop_cooldown_seconds()
        if cooldown > 0:
            last = self._chat_drop_last_judged.get(sender)
            if (
                last is not None
                and (received_at - last).total_seconds() < cooldown
            ):
                return False
            self._chat_drop_last_judged[sender] = received_at
        return self._repository.roll_chat_drop()

    @staticmethod
    def _adult_card_scene_reply(result):
        if result is None:
            return None
        messages = {
            "invalid_scene": "场景要求必须是 1–200 字，请重新发送。",
            "invalid_m_count": "期望人数必须是 1–99 的整数，请重新发送。",
            "expired": "卡片局填写已超时，预留卡片已经退回。",
            "m_count_required": (
                f"场景已保存。请继续发送卡片局 #{result.session_number} 的期望人数（1–99）。"
            ),
            "m_completed": f"M卡片局 #{result.session_number} 已发布到来源群。",
            "participants_required": (
                f"场景已保存。请回到来源群回复其他目标发送 "
                f"/邀请参与 {result.session_number}。"
            ),
            "awaiting_consent": (
                f"场景已保存，卡片局 #{result.session_number} 的授权通知已发出。"
            ),
        }
        return messages.get(result.status)

    @staticmethod
    def _dark_market_draft_reply(result):
        if result is None:
            return None
        if result.status == "preview":
            return result.preview_text
        if result.status == "invalid":
            return "填写内容不符合要求，请按当前提示重新发送。"
        if result.status == "expired":
            return "暗网上架草稿已超时，请重新发送 /上架暗网。"
        prompts = {
            "name": "请发送商品名称（1–30 字）。",
            "purpose": "请发送商品用途（1–100 字）。",
            "details": "请发送商品详细信息（1–500 字）。",
            "gender": "请选择匿名性别并发送：男、女或保密。",
            "starting_price": "请发送起拍价（1–99999 的整数）。",
        }
        return prompts.get(result.step)

    @staticmethod
    def _random_event_ad_slot_reply(result) -> str:
        """优选投稿卡群内向导的回执；每条拒绝都要说清楚原因。"""
        def works_page() -> str:
            start = (result.work_page - 1) * 5
            page = result.works[start:start + 5]
            return "\n".join(
                f"{work.position}. 《{work.scene_name}》" for work in page
            )

        def schedule_label(schedule) -> str:
            if schedule is None:
                return "该场"
            return schedule.scheduled_at.strftime("%H:%M")

        def schedule_group_suffix(schedule) -> str:
            if schedule is None or not schedule.group_name:
                return ""
            return f"（{schedule.group_name}）"

        if result.status in {"schedule_picked", "page"}:
            schedule = result.selected_schedule
            time_label = schedule_label(schedule)
            suffix = "\n回复 /下一页 查看更多。" if result.work_page * 5 < len(result.works) else ""
            return (
                f"已选择 {time_label} 场{schedule_group_suffix(schedule)}。"
                "请选择要投放的已审核投稿：\n"
                f"{works_page()}\n回复 /选择 投稿序号。{suffix}"
            )
        if result.status == "picked":
            work = result.selected
            name = "这件作品" if work is None else f"《{work.scene_name}》"
            schedule = result.selected_schedule
            time_label = schedule_label(schedule)
            return (
                f"已选中{name}，将锁定到 {time_label} 场"
                f"{schedule_group_suffix(schedule)}。"
                "回复 /确认优选投稿 提交，提交后才会消耗这张卡。"
            )
        if result.status == "consumed":
            work = result.selected
            name = "这件作品" if work is None else f"《{work.scene_name}》"
            schedule = result.selected_schedule
            time_label = schedule_label(schedule)
            return (
                f"✅ {name}已锁定 {time_label} 场的优选投稿位"
                f"{schedule_group_suffix(schedule)}。"
            )
        if result.status == "cancelled":
            return "已取消优选投稿卡向导，这张卡未消耗。"
        return {
            "pick_usage": "请用 /选择 序号 继续。",
            "pick_missing": "没有这个序号，看看上面的列表。",
            "pick_required": "请先选择场次和投稿。",
            "schedule_missing": "没有这个场次序号，看看上面的时间表。",
            "schedule_required": "请先用 /选择 场次序号。",
            "last_page": "已经是最后一页了。",
            "no_draft": "优选投稿卡向导已经结束了，请重新发送 /使用 商品编号。",
            "not_joined": "请先用 /入职 名字 加入摸鱼公司。",
            "poll_closed": "本期投票已经截止了，这张卡留着下次用。",
            "schedule_closed": "这个场次已经不能锁定了，这张卡留着下次用。",
            "slot_taken": "这个场次的优选投稿位已经满了，这张卡留着下次用。",
            "already_reserved": "你已经锁定过这场的优选投稿位了，这张卡留着下次用。",
            "scene_taken": "这件作品已经在候选列表里了，换一件吧。",
            "scene_unavailable": "这件作品暂时不能使用，换一件吧。",
            "slot_disabled": "本期没有开放优选投稿位，这张卡留着下次用。",
            "item_missing": "这张优选投稿卡当前不可用。",
            "disabled": "随机事件投票当前没有开启。",
        }.get(result.status, "这条消息没看懂，回复 /选择 序号 或 /确认优选投稿。")

    @staticmethod
    def _performance_draft_reply(result):
        if result is None:
            return None
        if result.status == "expired":
            return "公演预约草稿已超时，请回群重新发送 /预约公演。"
        if result.status == "submitted":
            return "公演预约已提交审核。"
        if result.status == "date_taken":
            return "该日期已有公演预约，请修改时间后重新提交。"
        if result.status == "owner_busy":
            return "你已有一个未结束的公演预约。"
        if result.status == "schedule_invalid":
            return "公演时间已不在未来 30 分钟至 30 天内，请重新发送时间。"
        if result.status == "image_required":
            return "请发送公演封面图片，或发送 /跳过。"
        if result.status == "confirmation_required":
            return "预约信息已填写完成，发送 /确认 提交审核。"
        if result.status == "invalid":
            return {
                "title": "标题需为 1–50 字，请重新发送。",
                "introduction": "简介需为 1–500 字，请重新发送。",
                "scheduled_at": "时间格式或范围无效，请按 YYYY/MM/DD-HH:MM:SS 重新发送。",
                "participants": "请填写 1–30 名不重复的已入职员工名称。",
            }.get(result.current_step, "填写内容无效，请重新发送。")
        return {
            "introduction": "请发送公演简介（1–500字）。",
            "scheduled_at": "请发送公演时间，格式：2026/12/01-12:00:00。",
            "participants": "请发送参演人员名称，多人请用顿号分隔（1–30人）。",
            "cover": "请发送公演封面图片，或发送 /跳过。",
            "confirm": "预约信息已填写完成，发送 /确认 提交审核。",
        }.get(result.current_step)

    def _discard_newcomer_notices(self, message):
        with self._repository._session() as session:
            from sqlalchemy import select
            from .schema import UserRecord
            uid = session.scalar(select(UserRecord.id).where(UserRecord.platform_id == message.sender_platform_id))
            session.info.get("newcomer_notices", {}).pop(uid, None)

    def _with_newcomer_notices(self, message, reply):
        with self._repository._session() as session:
            from .newcomer_games import process
            process(self._repository, session, deliver_notices=False)
            if message.source_type == "direct":
                return reply
            if isinstance(reply, CommandReply) and reply.delivery_kind == "direct":
                return reply
            contexts = session.info.get("newcomer_notice_contexts", {})
            if contexts:
                from sqlalchemy import select
                from .schema import UserRecord
                uid = session.scalar(select(UserRecord.id).where(
                    UserRecord.platform_id == message.sender_platform_id
                ))
                if uid in contexts:
                    return reply
        notice = take_notices(self._repository, message.sender_platform_id, message.received_at)
        if not notice:
            return reply
        if isinstance(reply, str):
            return reply + "\n" + notice
        if isinstance(reply, CommandReply) and reply.content_type == "text" and reply.recall_after_seconds is None:
            return replace(reply, text=reply.text + "\n" + notice)
        if isinstance(reply, list):
            return [*reply, CommandReply(notice)]
        return [reply, CommandReply(notice)] if reply else notice

    def _enqueue_replies(
        self,
        inbound_message_id: UUID,
        response,
        *,
        default_destination_chatroom_id: str | None = None,
        group_context: GroupMessageContext | None = None,
    ) -> None:
        items = response if isinstance(response, list) else [response]
        for reply_index, item in enumerate(item for item in items if item is not None):
            if isinstance(item, SubmissionReply):
                reply = CommandReply(
                    item.text,
                    destination_chatroom_id=item.destination_chatroom_id,
                    delivery_kind=item.delivery_kind,
                )
            elif isinstance(item, CommandReply):
                reply = item
            else:
                reply = CommandReply(item)
            reference_options = {} if reply.reference_inbound else {"reference_inbound": False}
            destination = reply.destination_chatroom_id
            delivery_kind = reply.delivery_kind
            group_chat_id = reply.group_chat_id
            if (
                destination is None
                and default_destination_chatroom_id is not None
                and not reply.force_group_destination
            ):
                destination = default_destination_chatroom_id
                delivery_kind = "direct"
            elif delivery_kind == "group" and group_context is not None:
                destination = destination or group_context.chatroom_id
                group_chat_id = group_chat_id or group_context.group_chat_id
            if reply.content_type == "image":
                if reply.image_url is None:
                    raise RuntimeError("图片回复缺少图片地址")
                self._repository.enqueue_image_outbound(
                    inbound_message_id,
                    reply.image_url,
                    reply_index,
                    image_alt=reply.image_alt or "image",
                    group_chat_id=group_chat_id,
                    destination_chatroom_id=destination,
                    delivery_kind=delivery_kind,
                )
            else:
                self._repository.enqueue_outbound(
                    inbound_message_id,
                    reply.text,
                    reply_index,
                    recall_after_seconds=reply.recall_after_seconds,
                    memory_round_id=reply.memory_round_id,
                    memory_guild_round_id=reply.memory_guild_round_id,
                    group_chat_id=group_chat_id,
                    destination_chatroom_id=destination,
                    delivery_kind=delivery_kind,
                    content_type=reply.content_type,
                    **reference_options,
                )


def _allows_random_event_command(content: str, event_state: str, settings) -> bool:
    parts = content.strip().split(maxsplit=1)
    if not parts:
        return False
    command = {
        "/me": "/我",
        "/开始摸鱼躲藏": "/摸鱼躲猫猫",
        "/躲": "/摸鱼躲猫猫",
    }.get(parts[0], parts[0])
    allowed = (
        settings.signup_allowed_commands
        if event_state == "signup"
        else settings.in_progress_allowed_commands
    )
    return command in allowed
