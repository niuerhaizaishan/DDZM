"""Versioned rules for the 72-hour newcomer challenge."""
from copy import deepcopy
from datetime import datetime
from string import Formatter
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .newcomer_models import NewcomerSettings
from .schema import AuditEventRecord

STAGES = ("入职报到", "互动与游戏", "暗网入门", "成长与方向")
ACKNOWLEDGEMENT_TASK = "1-5"
ACKNOWLEDGEMENT_COMMAND = "/已知悉"
ACKNOWLEDGEMENT_PROMPT = f"在群里回复 {ACKNOWLEDGEMENT_COMMAND}。"
TASKS = {
    "1-1": ("正式入职", "发送 /入职 名字 领取工号。"),
    "1-2": ("第一次打卡", "在群里发送 /打卡。"),
    "1-3": ("认识自己", "在群里发送 /我 查看员工信息。"),
    "1-4": ("逛逛公司", "发送 /商店 或 /我的工位。"),
    ACKNOWLEDGEMENT_TASK: (
        "确认新手提醒",
        "请记得私聊「奈宝总监事」发一条消息，如果无法私聊，可以求助同事提醒老板私聊你！"
        f"看到这条提醒后{ACKNOWLEDGEMENT_PROMPT}",
    ),
    "2-1": ("了解互动玩法", "发送 /我的凿 查看互动状态。"),
    "2-2": ("第一次社交互动", "引用允许被凿的员工发 /凿，或发送 /凿 员工名，也可在开放投票中发 /事件投票 序号。"),
    "2-3": ("单人游戏初体验", "发送 /开始摸鱼躲藏 后选择地点，或 /记忆考核 并作答至结算。"),
    "2-4": ("和同事玩一局", "参加一局已开放的多人小游戏，例如国王游戏、大话骰子或真心换真心。"),
    "2-5": ("一起来读博", "在德州报名时 /加入，手动行动并等牌局结算。"),
    "3-1": ("认识暗网规则", "发送 /帮助 暗网交易所。"),
    "3-2": ("第一次逛暗网", "到指定吸烟室发送 /暗网，市场为空也算。"),
    "3-3": ("体验一次暗网操作", "私聊 /上架暗网，填到完整预览后 /取消上架；真实上架或对他人商品成功报价也算。"),
    "4-1": ("当一次组织者", "自己发起并参与一局单人或多人游戏，直到产生正常结果。"),
    "4-2": ("做一次成长选择", "升级一件工位设备，或购买一张总监事对话卡。"),
    "4-3": ("找到自己的部门", "使用 /加入部门 部门名 提交申请。已有部门或有效待审申请也算。"),
    "4-4": ("选择后续方向", "用 /新手方向 游戏、社交、工位、剧情或暗网 选择一个方向。"),
}
ACTIVITY_TASKS = {"2-2", "2-4", "2-5", "4-1"}
TASK_GROUPS = tuple(
    (label, tuple(sorted(
        (slot for slot in TASKS if slot.startswith(f"{stage}-")),
        key=lambda slot: slot in ACTIVITY_TASKS,
    )))
    for stage, label in enumerate(STAGES, 1)
)
TASK_NUMBERS = {
    slot: f"{stage}-{task_number}"
    for stage, (_, slots) in enumerate(TASK_GROUPS, 1)
    for task_number, slot in enumerate(slots, 1)
}
TASK_IDS_BY_NUMBER = {number: slot for slot, number in TASK_NUMBERS.items()}
DIRECTIONS = ("游戏", "社交", "工位", "剧情", "暗网")
PRACTICAL = {"2-2", "2-4", "2-5", "4-2", "4-3"}
TEACHING = {"2-1", "2-2", "2-3", "2-4", "2-5", "3-1", "3-2", "3-3", "4-1"}
ROUTES = {key: ["primary"] + (["alternative"] if key in PRACTICAL else [])
          + (["teaching"] if key in TEACHING else []) for key in TASKS}

CURRENT_PLAN = 2
CURRENT_STAGES = ("入职报到", "了解公司", "升职加薪", "真正摸鱼")
CURRENT_TASKS = {
    "v2:1-1": TASKS["1-1"],
    "v2:1-2": ("首次打卡", "发送 /打卡 并打卡成功。"),
    "v2:1-3": TASKS["1-3"],
    "v2:1-4": ("来到工位", "在群里发送 /我的工位。"),
    "v2:1-5": ("私聊监事", TASKS[ACKNOWLEDGEMENT_TASK][1]),
    "v2:2-1": ("开始摸鱼", "发送 /开始摸鱼躲藏 并选择地点，完成一局摸鱼躲藏。"),
    "v2:2-2": ("认识股市", "在开放股市的群里发送 /股市，成功查看股票列表。"),
    "v2:2-3": ("寻求帮助", "发送 /帮助 查看公司功能。"),
    "v2:2-4": ("逛逛暗网", "到指定吸烟室发送 /暗网，市场为空也算。"),
    "v2:2-5": ("礼貌交流", "引用接受互动的员工消息发送 /凿，或发送 /凿 员工名，完成一次互动。"),
    "v2:3-1": ("首次晋升", "在群里发送 /晋升。"),
    "v2:3-2": ("升级工位", "在群里发送 /升级 电脑。"),
    "v2:3-3": ("选择部门", "发送 /加入部门 部门名 提交申请。已有部门或有效待审申请也算。"),
    "v2:3-4": ("一夜暴富", "在群里成功购买一注彩票，例如 /购买彩票 机选。"),
    "v2:3-5": ("升职规划", "在群里发送 /职位 查看职位。"),
    "v2:4-1": ("游戏时间", "成功报名加入一局支持的多人小游戏（德州扑克单独计入 4-2）。"),
    "v2:4-2": ("一起读博", "在开放德州扑克的群里成功报名入座。"),
    "v2:4-3": ("暗网交易", "私聊正式上架商品，或对他人商品成功报价。"),
    "v2:4-4": ("捧个钱场", "在随机事件开放打赏时，给参演员工成功打赏。"),
    "v2:4-5": ("组织委员", "自己发起并参与一局单人或多人游戏，直到正常结算。"),
}
CURRENT_GROUPS = tuple(
    (label, tuple(slot for slot in CURRENT_TASKS if slot.startswith(f"v2:{stage}-")))
    for stage, label in enumerate(CURRENT_STAGES, 1)
)
CURRENT_NUMBERS = {slot: slot.removeprefix("v2:") for slot in CURRENT_TASKS}


def current_plan(rules):
    return rules.get("task_plan") == CURRENT_PLAN


def task_groups(rules):
    return CURRENT_GROUPS if current_plan(rules) else TASK_GROUPS


def task_numbers(rules):
    return CURRENT_NUMBERS if current_plan(rules) else TASK_NUMBERS


def defaults(*, task_plan=CURRENT_PLAN):
    tasks = CURRENT_TASKS if task_plan == CURRENT_PLAN else TASKS
    routes = {key: ["primary"] for key in tasks} if task_plan == CURRENT_PLAN else deepcopy(ROUTES)
    return {
        "task_plan": task_plan,
        "enabled": False, "welcome_enabled": True, "guide_enabled": True, "group_ids": [],
        "blocked_name_prefixes": ["游客", "用户", "DZMM", "u26"],
        "starts_at": None, "hours": 72, "task_reward": 5, "stage_reward": 10,
        "graduation_reward": 30, "title": "潜力股新秀",
        "welcome_text": "欢迎{name}加入摸鱼公司！发送 /入职 你的名字 领取工号，开启{hours}小时新手挑战。"
                        "按时完成共获{total}摸鱼币和称号「{title}」（有效期一个月）。",
        "task_labels": {k: v[0] for k, v in tasks.items()},
        "instructions": {k: v[1] for k, v in tasks.items()},
        "routes": routes,
    }


def conflict_insert(session, model):
    dialect = session.get_bind().dialect.name
    if dialect == "postgresql":
        return pg_insert(model)
    if dialect == "sqlite":
        return sqlite_insert(model)
    raise NotImplementedError(f"unsupported database dialect {dialect}")


def locked_settings(session):
    session.execute(conflict_insert(session, NewcomerSettings).values(id=1, config={}, version=0)
                    .on_conflict_do_nothing(index_elements=["id"]))
    return session.scalar(select(NewcomerSettings).where(NewcomerSettings.id == 1)
                          .with_for_update().execution_options(populate_existing=True))


def with_current_copy(rules):
    """Refresh outdated guidance in saved settings and older player snapshots."""
    welcome_text = rules["welcome_text"].replace("永久称号", "限时称号")
    if current_plan(rules):
        instructions = dict(rules["instructions"])
        labels = dict(rules["task_labels"])
        if labels.get("v2:2-2") == "记忆考核":
            labels["v2:2-2"] = CURRENT_TASKS["v2:2-2"][0]
        if "记忆考核" in instructions.get("v2:2-2", ""):
            instructions["v2:2-2"] = CURRENT_TASKS["v2:2-2"][1]
        if instructions.get("v2:2-5") == "引用接受互动的员工消息发送 /凿，完成一次互动。":
            instructions["v2:2-5"] = CURRENT_TASKS["v2:2-5"][1]
        for key, previous in {
            "v2:4-1": "有效参与一局多人小游戏并等到正常结算。",
            "v2:4-2": "报名参加德州扑克，手动行动并等到结算。",
        }.items():
            if instructions.get(key) == previous:
                instructions[key] = CURRENT_TASKS[key][1]
        return {**rules, "welcome_text": welcome_text, "task_labels": labels, "instructions": instructions}
    key = ACKNOWLEDGEMENT_TASK
    default_label, default_instruction = TASKS[key]
    label = rules["task_labels"][key]
    instruction = rules["instructions"][key]
    if "私聊" in label or "新人报到" in label:
        label = default_label
    if instruction in (
        f"请尊重同事的互动意愿和设置，阅读后{ACKNOWLEDGEMENT_PROMPT}",
        f"请记得私聊「奈宝总监事」发一条消息，看到这条提醒后{ACKNOWLEDGEMENT_PROMPT}",
    ) or (
        ACKNOWLEDGEMENT_COMMAND not in instruction and ("私聊" in instruction or "新人报到" in instruction)
    ):
        instruction = default_instruction
    return {
        **rules,
        "welcome_text": welcome_text,
        "task_labels": {**rules["task_labels"], key: label},
        "instructions": {**rules["instructions"], key: instruction},
    }


TASK_SETTING_KEYS = {"task_labels", "instructions", "routes"}


def _settings_config(saved):
    config = defaults(task_plan=saved.get("task_plan", CURRENT_PLAN))
    if "task_plan" not in saved:
        saved = {key: value for key, value in saved.items() if key not in TASK_SETTING_KEYS}
    return with_current_copy({**config, **deepcopy(saved)})


def settings(session):
    row = session.get(NewcomerSettings, 1)
    return {**_settings_config(row.config if row else {}), "version": row.version if row else 0}


def name_is_blocked(config, *names):
    prefixes = tuple(prefix.casefold() for prefix in config["blocked_name_prefixes"])
    return any(isinstance(name, str) and name.strip().casefold().startswith(prefixes) for name in names)


def validate(config):
    prefixes = config["blocked_name_prefixes"]
    if not isinstance(prefixes, list) or len(prefixes) > 100 or not all(
        isinstance(prefix, str) and 1 <= len(prefix.strip()) <= 64
        and not any(char in prefix for char in "\r\n") for prefix in prefixes
    ):
        raise ValueError("名字屏蔽词须为最多100项、每项1–64字的前缀列表")
    unique = {}
    for prefix in prefixes:
        prefix = prefix.strip()
        unique.setdefault(prefix.casefold(), prefix)
    config["blocked_name_prefixes"] = list(unique.values())
    for key in ("enabled", "welcome_enabled", "guide_enabled"):
        if type(config[key]) is not bool:
            raise ValueError(f"{key} 需要布尔值")
    for key, lower, upper in (("hours", 1, 8760), ("task_reward", 0, 99999),
                               ("stage_reward", 0, 99999), ("graduation_reward", 0, 99999)):
        if type(config[key]) is not int or not lower <= config[key] <= upper:
            raise ValueError(f"{key} 须为 {lower}–{upper} 之间的整数")
    for key, max_len in (("title", 64), ("welcome_text", 1200)):
        v = config[key]
        if not isinstance(v, str) or not 1 <= len(v.strip()) <= max_len:
            raise ValueError(f"{key} 须为1–{max_len}个字符")
        config[key] = v.strip()
    if any(ch in config["title"] for ch in "【】\n\r"):
        raise ValueError("称号不能包含换行或【】")
    for _, name, spec, conv in Formatter().parse(config["welcome_text"]):
        if name is not None and (name not in {"hours", "total", "title", "name"} or spec or conv):
            raise ValueError("欢迎文案仅支持 {hours}、{total}、{title}、{name}")
    if config["starts_at"] is not None:
        start = datetime.fromisoformat(config["starts_at"])
        if start.tzinfo is None:
            raise ValueError("生效时间需要包含时区")
        config["starts_at"] = start.isoformat()
    if not isinstance(config["group_ids"], list):
        raise ValueError("适用群须为群ID列表")
    config["group_ids"] = sorted({str(UUID(str(v))) for v in config["group_ids"]})
    definition = defaults(task_plan=config["task_plan"])
    task_count = len(definition["task_labels"])
    for key, max_len in (("task_labels", 64), ("instructions", 500)):
        vals = config[key]
        if not isinstance(vals, dict) or set(vals) != set(definition[key]) or not all(
            isinstance(v, str) and 1 <= len(v.strip()) <= max_len for v in vals.values()
        ):
            raise ValueError(f"{key} 须为{task_count}项有效任务文案")
    if not isinstance(config["routes"], dict) or set(config["routes"]) != set(definition["routes"]):
        raise ValueError(f"须配置{task_count}项任务的完成方式")
    for key, routes in config["routes"].items():
        if not isinstance(routes, list) or not all(isinstance(v,str) for v in routes) or (
            "primary" not in routes or not set(routes).issubset(definition["routes"][key]) or len(routes) != len(set(routes))
        ):
            raise ValueError(f"任务{key}的可用完成方式不正确")


def save_settings(session, changes, *, actor, at, expected_version):
    row = locked_settings(session)
    if row.version != expected_version:
        raise ValueError("规则已更新，请刷新后再保存")
    config = _settings_config(row.config)
    unknown = set(changes) - (set(config) - {"task_plan"})
    if unknown:
        raise ValueError("未知设置：" + "、".join(sorted(unknown)))
    for k, v in changes.items():
        if k in TASK_SETTING_KEYS and isinstance(v, dict):
            config[k] = {**config[k], **deepcopy(v)}
        else:
            config[k] = deepcopy(v)
    if config["enabled"] and config["starts_at"] is None:
        config["starts_at"] = at.isoformat()
    validate(config)
    config = with_current_copy(config)
    row.config = config
    row.version += 1
    session.add(AuditEventRecord(event_type="newcomer_settings", actor=actor, created_at=at,
                                 payload={"version": row.version, "changes": changes}))
    session.flush()
    return settings(session)


def group_applies(config, group_id, at):
    start = config.get("starts_at")
    return config["enabled"] and (not start or at >= datetime.fromisoformat(start)) and (
        not config["group_ids"] or str(group_id) in config["group_ids"]
    )
