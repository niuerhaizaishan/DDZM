"""Destinations for public, player-requested information messages."""
from uuid import UUID

from sqlalchemy import select

from .schema import CommandDefinitionRecord, GroupChatRecord


QUERY_PUSH_LABELS = {
    "/工位收益表": "工位收益表",
    "/部门": "部门信息",
    "/部门人数": "部门人数信息",
    "/股市": "股市信息",
}


def _available(group):
    return (group.deleted_at is None and group.listening_enabled
            and group.announcements_enabled and bool(group.chatroom_id))


def set_query_push_groups(repo, command: str, group_ids: list[UUID]):
    if command not in QUERY_PUSH_LABELS:
        raise ValueError("该指令不支持配置推送群")
    identifiers = list(dict.fromkeys(group_ids))
    repo.ensure_command_definitions()
    with repo.transaction(), repo._session() as session:
        groups = [session.get(GroupChatRecord, group_id) for group_id in identifiers]
        if any(group is None or not _available(group) for group in groups):
            raise ValueError("接收群须已配置群ID，并启用监听和接收公告")
        record = session.get(CommandDefinitionRecord, command)
        record.push_group_ids = [str(group_id) for group_id in identifiers]
        session.flush()
        return {"command": command, "push_group_ids": record.push_group_ids}


def route_query_reply(repo, message, command: str, text: str):
    """Keep personal/error replies at their caller; call only for public results."""
    if message.source_type != "group" or not message.chatroom_id:
        return text
    from .service import CommandReply

    with repo._session() as session:
        record = session.get(CommandDefinitionRecord, command)
        identifiers = record.push_group_ids if record else []
        if not identifiers:
            return text
        rows = session.scalars(select(GroupChatRecord).where(
            GroupChatRecord.id.in_([UUID(value) for value in identifiers])
        ))
        available = {str(group.id): group for group in rows if _available(group)}
        groups = [available[key] for key in dict.fromkeys(identifiers) if key in available]
        if not groups:
            return "配置的推送群暂不可用，查询结果如下：\n" + text
        replies = [CommandReply(
            text, destination_chatroom_id=group.chatroom_id, group_chat_id=group.id,
            force_group_destination=True,
            reference_inbound=group.chatroom_id == message.chatroom_id,
        ) for group in groups]
        remote = [group.name for group in groups if group.chatroom_id != message.chatroom_id]
        if remote:
            names = "、".join(f"「{name}」" for name in remote)
            receipt = f"{QUERY_PUSH_LABELS[command]}已推送至{names}，请前往查看。"
            if len(available) < len(set(identifiers)):
                receipt += "部分接收群暂不可用，未推送。"
            replies.append(CommandReply(receipt))
        elif len(available) < len(set(identifiers)):
            replies.append(CommandReply("部分接收群暂不可用，查询结果已在本群显示。"))
        return replies
