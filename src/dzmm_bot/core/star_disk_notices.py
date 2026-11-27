"""Editable text templates for star disk votes; variables never execute code."""

from string import Formatter

PENALTY_NOTICES = {
    "recorded": "本轮违规已登记。",
    "reminder": "请按群内游戏规则继续。",
    "review": "本轮投票结果已公示。",
}
DEFAULT_PENALTY_NOTICE = "recorded"

PENALTY_NOTICE_VARIABLES = {
    "玩家编号": {"label": "被提议玩家编号，不含“号”", "example": "2"},
    "玩家名字": {"label": "被提议玩家名字", "example": "小林"},
    "玩家": {"label": "被提议玩家编号和名字", "example": "2号 小林"},
    "发起者编号": {"label": "提议发起者编号，不含“号”", "example": "1"},
    "发起者名字": {"label": "提议发起者名字", "example": "阿月"},
    "发起者": {"label": "提议发起者编号和名字", "example": "1号 阿月"},
    "确认人数": {"label": "当前确认票数", "example": "3"},
    "总人数": {"label": "本局玩家总人数", "example": "4"},
    "通过票数": {"label": "本局严格过半所需票数", "example": "3"},
    "轮次": {"label": "当前轮次", "example": "1"},
}
MAX_PENALTY_NOTICE_LENGTH = 2000


def legacy_notice_template(key):
    notice = PENALTY_NOTICES.get(key, PENALTY_NOTICES[DEFAULT_PENALTY_NOTICE])
    return "本局玩家以 {确认人数}/{总人数} 票通过针对 {玩家} 的违规提议。" + notice


def validate_notice_template(template):
    if not isinstance(template, str) or not template.strip():
        raise ValueError("投票通过公告不能为空")
    if len(template) > MAX_PENALTY_NOTICE_LENGTH:
        raise ValueError("投票通过公告不能超过 2000 个字符")
    if any(ord(char) < 32 and char not in "\t\r\n" for char in template):
        raise ValueError("投票通过公告含无效字符")
    try:
        for _, field, spec, conversion in Formatter().parse(template):
            if field is None:
                continue
            if field not in PENALTY_NOTICE_VARIABLES or spec or conversion:
                raise ValueError(f"公告变量不支持：{{{field}}}")
    except ValueError as error:
        raise ValueError("公告变量格式错误：" + str(error)) from error


def render_notice_template(template, values):
    validate_notice_template(template)
    return template.format_map(values)
