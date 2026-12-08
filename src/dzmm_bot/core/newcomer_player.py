"""Player commands and single-use practical/teaching routes for the newcomer challenge."""

from datetime import datetime

from sqlalchemy import select

from . import newcomer
from .newcomer_availability import Availability
from .newcomer_config import (
    ACKNOWLEDGEMENT_COMMAND, ACKNOWLEDGEMENT_PROMPT, ACKNOWLEDGEMENT_TASK,
    TASK_IDS_BY_NUMBER, TASK_NUMBERS, current_plan, task_groups,
)
from .schema import BEIJING, UserRecord


COMMANDS = frozenset({
    "/新手", "/新手替换", "/新手选择", "/新手方向", "/新手教学", "/新手模拟",
    ACKNOWLEDGEMENT_COMMAND,
})
DIRECTIONS = {
    "游戏": "发送 /帮助 游戏 查看玩法，/当前游戏 查看正在进行的游戏。",
    "社交": "发送 /我的凿 查看互动状态，/部门 认识同事。",
    "工位": "发送 /我的工位 查看设备，/工位收益表 查看升级费用。",
    "剧情": "发送 /事件投票情况 查看候选剧情，按活动公告发送 /加入 身份 报名。",
    "暗网": "到吸烟室发送 /暗网。私聊奈宝总监事发送 /上架暗网 或 /报价 商品编号 金额。",
}
OPTIONS = {
    "2-2": "完成一局新的躲猫猫或单人记忆考核",
    "2-4": "完成一局新的躲猫猫或单人记忆考核",
    "2-5": "先查看 /帮助 德州扑克，再完成一局新的单人游戏",
    "4-2": "免费导览：查看 /工位收益表 和 /职位",
    "4-3": "部门导览：查看 /部门 和 /部门人数",
}
LOOKUPS = {
    "2-5": ("/帮助 德州扑克",),
    "4-2": ("/工位收益表", "/职位"),
    "4-3": ("/部门", "/部门人数"),
}
QUIZZES = {
    "2-1": ("每名员工都可以自行设置是否接受互动。", "对方可以自行关闭接受被凿吗？", "可以"),
    "2-2": ("只与接受互动的同事进行这项玩法。", "对方拒绝被凿时，是否应继续尝试？", "否"),
    "2-3": ("记住题目，等题目撤回后发送 /答案 内容。", "用什么指令作答？", "/答案"),
    "2-4": ("任务按有效参与和正常结算记录。", "仅报名后立即退出，是否算完成一局？", "否"),
    "2-5": ("有效参与并正常结算就算体验，输赢都计。", "输牌是否仍算完成体验？", "是"),
    "4-1": ("组织者要实际开局、参与并让游戏正常结束。", "创建空桌后取消，是否完成组织任务？", "否"),
}
MARKET_FIELDS = ("商品名称", "用途", "详细信息", "匿名性别（男／女／保密）", "起拍价（1～99999）")
SIMULATED_LISTING_COMMAND = f"/新手模拟 {TASK_NUMBERS['3-3']}"


def is_player_command(text):
    parts = text.strip().split(maxsplit=1)
    return bool(parts and parts[0] in COMMANDS)


def _routes(view, slot):
    return view["rules"]["routes"].get(slot, ())


def _save(session, user, **choices):
    newcomer.update_preferences(session, user, choices=choices)


def _join(lines):
    return "\n".join(filter(None, lines))


def _evidence(message):
    return f"message:{message.source_type}:{message.chatroom_id or '-'}:{message.platform_message_id}"


def credit_single(session, user_id, at, evidence, kind=None):
    """Consume one finished game once, including when a settlement is replayed."""
    view = newcomer.view(session, user_id, at, for_update=True)
    if not view:
        return []
    if current_plan(view["rules"]):
        task = {"hide_and_seek": "v2:2-1"}.get(kind)
        if task is None:
            return []
        slot = "v2:4-5" if task in view["completed"] else task
        return newcomer.record_task(session, user_id, slot, at, evidence, exclusive_key=evidence)
    choices = view["choices"]
    # A selected replacement takes priority. Without one, single games naturally
    # progress the single-game task, then the host task.
    selected = choices.get("single_slot")
    for slot in dict.fromkeys((selected, "2-3", "4-1")):
        if slot not in {"2-2", "2-3", "2-4", "2-5", "4-1"} or slot in view["completed"]:
            continue
        method = "primary" if slot in {"2-3", "4-1"} else "alternative"
        if method not in _routes(view, slot):
            continue
        if slot == "2-5":
            seen = choices.get("lookups", {}).get("/帮助 德州扑克")
            if not seen or datetime.fromisoformat(seen["at"]) > at:
                continue
        return newcomer.record_task(session, user_id, slot, at, evidence, method=method,
                                    exclusive_key=evidence)
    return []


def record_lookup(session, user_or_id, at, lookup, evidence):
    """Call only after a successful canonical lookup. Query error replies do not qualify."""
    slots = [slot for slot, required in LOOKUPS.items() if lookup in required]
    if not slots:
        return []
    view = newcomer.view(session, user_or_id, at, for_update=True)
    if (not view or current_plan(view["rules"]) or at < view["started_at"]
            or newcomer.user_is_blocked(session, user_or_id)):
        return []
    seen = dict(view["choices"].get("lookups", {}))
    if lookup not in seen or at < datetime.fromisoformat(seen[lookup]["at"]):
        seen[lookup] = {"at": at.isoformat(), "evidence": str(evidence)}
        _save(session, user_or_id, lookups=seen)
    notices = []
    for slot in slots:
        if (slot == "2-5" or slot in view["completed"] or
                view["choices"].get("route:" + slot) != "alternative" or
                "alternative" not in _routes(view, slot)):
            continue
        if all(key in seen for key in LOOKUPS[slot]):
            latest = max((seen[key] for key in LOOKUPS[slot]),
                         key=lambda item: datetime.fromisoformat(item["at"]))
            notices.extend(newcomer.record_task(session, user_or_id, slot,
                           datetime.fromisoformat(latest["at"]), latest["evidence"], method="alternative"))
    return notices


def _pending(view):
    stage = view["stage"]
    groups = task_groups(view["rules"])
    if stage > len(groups):
        return None
    _, slots = groups[stage - 1]
    return next((slot for slot in slots if slot not in view["completed"]), None)


def _primary_instruction(view, slot):
    instruction = view["instructions"][slot]
    if slot in {ACKNOWLEDGEMENT_TASK, "v2:1-5"} and ACKNOWLEDGEMENT_COMMAND not in instruction:
        return f"{instruction.rstrip('。！？ ')}，{ACKNOWLEDGEMENT_PROMPT}"
    return instruction


def _instruction(view, slot):
    choices = view["choices"]
    if choices.get("route:" + slot) == "alternative" and slot in OPTIONS:
        return OPTIONS[slot]
    if choices.get("route:" + slot) == "teaching":
        return f"发送 /新手教学 {view['task_numbers'][slot]} 继续教学"
    return _primary_instruction(view, slot)


def next_hint(session, user_or_id, at, available=None, *, force=False):
    view = newcomer.view(session, user_or_id, at)
    if not view or newcomer.user_is_blocked(session, user_or_id) or (
        not force and (not view["reminders"] or not newcomer.settings(session)["guide_enabled"])
    ):
        return ""
    slot = _pending(view)
    if slot is None:
        return "新手任务已全部完成！发送 /帮助 探索更多玩法。" if force else ""
    number = view["task_numbers"][slot]
    if available and available.lesson_available(slot, _routes(view, slot)):
        return f"下一步（{number}）：发送 /新手教学 {number} 完成教学。"
    return f"下一步（{number}）：{_instruction(view, slot)}"


def _options(view, slot, available):
    routes = _routes(view, slot)
    number = view["task_numbers"][slot]
    lines = [f"{number} · {view['task_labels'][slot]}"]
    if "primary" in routes:
        label = "完成条件" if current_plan(view["rules"]) else "原任务"
        lines.append(f"{label}：{_primary_instruction(view, slot)}")
    if slot in OPTIONS and "alternative" in routes:
        lines.append(f"实操：{OPTIONS[slot]}。选择：/新手选择 {number} 实操")
    if slot in {"2-3", "4-1"} and "primary" in routes:
        lines.append(f"下一局单人游戏优先计入本项：/新手选择 {number} 单人")
    if available.lesson_available(slot, routes):
        lines.append(f"教学已开放：/新手教学 {number}")
    return _join(lines)


def _status(view, at, available, *, all_tasks=False):
    rules = view["rules"]
    remaining = max(0, int((view["deadline"] - at).total_seconds()))
    time_label = f"{remaining // 3600}小时{remaining % 3600 // 60}分"
    lines = [f"【{rules['hours']}小时新手毕业挑战】",
             f"进度 {len(view['completed'])}/{len(view['task_labels'])} · 已获 {view['earned']} 摸鱼币",
             f"截止（北京时间）{view['deadline'].astimezone(BEIJING):%m月%d日 %H:%M}"]
    if view["graduated"]:
        expires_at = view["graduation_title_expires_at"]
        if view["graduation_title_revoked"]:
            validity = "已撤回"
        elif expires_at is None:
            validity = "永久"
        elif at >= expires_at:
            validity = f"已于 {expires_at:%Y-%m-%d %H:%M} 到期"
        else:
            validity = f"有效至 {expires_at:%Y-%m-%d %H:%M}"
        lines.append(f"已毕业 · 称号「{rules['title']}」（{validity}）")
    elif at > view["deadline"]:
        lines.append("限时毕业挑战已结束，仍可继续完成入门任务。")
    else:
        lines.append(f"剩余 {time_label}。限时毕业另得 {rules['graduation_reward']} 币和「{rules['title']}」（有效期一个月）。")
    if view["extension_seconds"]:
        lines.append(f"本轮停机顺延 {view['extension_seconds']} 秒。")
    next_slot = _pending(view)
    for stage, (label, slots) in enumerate(task_groups(rules), 1):
        if all_tasks or stage == view["stage"]:
            lines.append(f"第{stage}阶段 · {label}（完成奖励 {rules['stage_reward']} 币）")
            for slot in slots:
                mark = "✓" if slot in view["completed"] else "□"
                lines.append(f"{mark} {view['task_numbers'][slot]} {view['task_labels'][slot]} · {rules['task_reward']}币")
    if any(f"task:{slot}" not in view["paid"] for slot in view["completed"]):
        lines.append("已完成的任务奖励会在对应阶段解锁后到账。")
    if slot := next_slot:
        number = view["task_numbers"][slot]
        instruction = (f"发送 /新手教学 {number} 完成教学"
                       if available.lesson_available(slot, _routes(view, slot))
                       else _instruction(view, slot))
        lines.append("下一步：" + instruction)
        if slot in {"3-2", "v2:2-4"}:
            lines.append("入口：" + available.market_location())
        if slot in {"2-4", "4-1", "v2:4-1", "v2:4-5"}:
            games = available.social_games(host=slot in {"4-1", "v2:4-5"})
            if games:
                lines.append("开放的多人游戏：" + "、".join(games))
        if slot in {"2-5", "4-1", "v2:4-2", "v2:4-5"} and available.texas(host=slot in {"4-1", "v2:4-5"}):
            settings = available.repo.get_texas_holdem_settings()
            lines.append(f"德州带入 {settings.minimum_buy_in}～{settings.maximum_buy_in} 币；"
                         "先私聊奈宝总监事，再在牌桌报名时 /加入。")
        if slot == "4-2" and (offer := available.growth_offers()):
            lines.append(offer)
        if slot in OPTIONS or "teaching" in _routes(view, slot):
            lines.append(f"任务做法与替代选项：/新手替换 {number}")
    lines.append("查看全部：/新手 全部　提醒：" + ("开启" if view["reminders"] else "关闭"))
    return _join(lines)


def _selection(session, user, view, slot, kind, available):
    if not kind or current_plan(view["rules"]):
        return _options(view, slot, available)
    number = view["task_numbers"][slot]
    if kind == "教学":
        return f"发送 /新手教学 {number} 查看可用教学。"
    if kind in {"原任务", "单人"} and "primary" in _routes(view, slot):
        if kind == "单人" and slot not in {"2-3", "4-1"}:
            return _options(view, slot, available)
        changes = {"route:" + slot: "primary"}
        if slot in {"2-3", "4-1"}:
            changes["single_slot"] = slot
        elif view["choices"].get("single_slot") == slot:
            changes["single_slot"] = None
        _save(session, user, **changes)
        return f"已选择 {number}：{_primary_instruction(view, slot)}"
    if kind not in {"实操", "替代"} or slot not in OPTIONS or "alternative" not in _routes(view, slot):
        return _options(view, slot, available)
    changes = {"route:" + slot: "alternative"}
    if slot in {"2-2", "2-4", "2-5"}:
        changes["single_slot"] = slot
    _save(session, user, **changes)
    notices = []
    if slot in {"4-2", "4-3"}:
        seen = view["choices"].get("lookups", {})
        if all(key in seen for key in LOOKUPS[slot]):
            latest = max((seen[key] for key in LOOKUPS[slot]),
                         key=lambda item: datetime.fromisoformat(item["at"]))
            notices = newcomer.record_task(session, user, slot,
                datetime.fromisoformat(latest["at"]), latest["evidence"], method="alternative")
    return _join([f"已选择 {number} 的实操替代：{OPTIONS[slot]}。", *notices])


def _lesson(session, user, view, available, slot, answer, at, evidence):
    number = view["task_numbers"][slot]
    command = f"/新手教学 {number}"
    if not available.lesson_available(slot, _routes(view, slot)):
        return f"{number} 的实操路线仍可用或未配置教学。发送 /新手替换 {number} 查看做法。"
    if slot == "3-3":
        return f"模拟上架请私聊奈宝总监事发送 {SIMULATED_LISTING_COMMAND} 开始。"
    if slot == "3-1":
        lesson = "暗网练习先填草稿，预览后可取消。正式上架后无法自行撤回。报价会冻结摸鱼币，被超价时退回；收货后结算，默认匿名。"
        expected, prompt = "确认", "阅读后确认"
    elif slot == "3-2":
        if not answer or answer == "详情":
            text = "示例市场 · #1 帮你想三个昵称，起拍1币。"
            if answer == "详情":
                _save(session, user, lesson_read=slot, **{"route:" + slot: "teaching"})
                return f"{text} 详情：按你喜欢的风格提供三个昵称，匿名性别保密。读完发送 {command} 确认。"
            _save(session, user, **{"route:" + slot: "teaching"})
            return f"{text} 发送 {command} 详情 查看商品。"
        lesson, expected, prompt = "请先查看示例商品详情。", "确认", f"详见 {command} 详情"
    elif slot in QUIZZES:
        lesson, prompt, expected = QUIZZES[slot]
    else:
        return "该任务没有教学替代。"
    if not answer:
        _save(session, user, lesson_read=slot, **{"route:" + slot: "teaching"})
        example = "确认" if expected == "确认" else "你的答案"
        return f"{number} 教学：{lesson}\n{prompt}。发送 {command} {example}"
    if view["choices"].get("lesson_read") != slot:
        return f"先发送 {command} 阅读本项说明。"
    if answer != expected:
        return f"可以再答一次。{lesson} {prompt}"
    return _join([f"已完成教学 {number}。", *newcomer.record_task(
        session, user, slot, at, evidence, method="teaching")])


def _simulation(session, user, view, available, text, at, evidence):
    if not available.lesson_available("3-3", _routes(view, "3-3")):
        return "当前可在私聊使用 /上架暗网 完成真实草稿练习。"
    values = view["choices"].get("simulated_listing")
    if text == "开始":
        _save(session, user, simulated_listing=[], **{"route:3-3": "teaching"})
        return f"{TASK_NUMBERS['3-3']} 模拟上架。内容仅用于练习。请发送 {SIMULATED_LISTING_COMMAND} 填写 商品名称"
    if text == "取消":
        _save(session, user, simulated_listing=None)
        return "已取消模拟草稿。"
    if not isinstance(values, list):
        return f"先发送 {SIMULATED_LISTING_COMMAND} 开始。"
    if text == "结束练习" and len(values) == 5:
        _save(session, user, simulated_listing=None)
        return _join(["模拟上架练习已完成。", *newcomer.record_task(
            session, user, "3-3", at, evidence, method="teaching")])
    if len(values) == 5:
        return f"预览完成，请发送 {SIMULATED_LISTING_COMMAND} 结束练习。"
    prefix, _, value = text.partition(" ")
    value = value.strip()
    if prefix != "填写" or not value:
        return f"请发送 {SIMULATED_LISTING_COMMAND} 填写 {MARKET_FIELDS[len(values)]}"
    idx = len(values)
    if ((idx < 3 and len(value) > (30, 100, 500)[idx])
            or (idx == 3 and value not in {"男", "女", "保密"})
            or (idx == 4 and not (value.isascii() and value.isdecimal() and len(value) <= 5
                                  and 1 <= int(value) <= 99999))):
        return f"{MARKET_FIELDS[idx]} 格式无效，请按要求重新填写。"
    values = [*values, value]
    _save(session, user, simulated_listing=values)
    if len(values) == 5:
        return "模拟预览（仅自己可见）\n" + "\n".join(
            f"{label}：{v}" for label, v in zip(MARKET_FIELDS, values)
        ) + f"\n发送 {SIMULATED_LISTING_COMMAND} 结束练习 完成本项。"
    return f"已保存。下一步：{SIMULATED_LISTING_COMMAND} 填写 {MARKET_FIELDS[len(values)]}"


def _handle(repo, message, group_chat_id):
    content = message.content.strip()
    if not is_player_command(content):
        return None
    parts = content.split(maxsplit=2)
    command, arg, extra = (parts + ["", ""])[:3]
    if command == ACKNOWLEDGEMENT_COMMAND:
        if message.content_type != "text":
            return None
        if message.source_type != "group" or not group_chat_id or arg:
            return ACKNOWLEDGEMENT_PROMPT
    at = message.received_at
    with repo.transaction(), repo._session() as session:
        user = session.scalar(select(UserRecord).where(UserRecord.platform_id == message.sender_platform_id))
        if user is None:
            return "先在摸鱼公司群发送 /入职 名字 领取工号。"
        if newcomer.user_is_blocked(session, user):
            return "当前名字匹配新手任务屏蔽词，暂不参与新手挑战。"
        view = newcomer.view(session, user, at, for_update=True)
        if not view:
            return "本账号没有进行中的新手挑战；挑战从功能开启后首次入职时开始。"
        newcomer.reconcile(session, user, at)
        view = newcomer.view(session, user, at, for_update=True)
        evidence = _evidence(message)
        available = Availability(repo, session, user, at, group_chat_id)
        if command == ACKNOWLEDGEMENT_COMMAND:
            if at < view["started_at"]:
                return "请在入职后回复 /已知悉。"
            slot = "v2:1-5" if current_plan(view["rules"]) else ACKNOWLEDGEMENT_TASK
            notices = newcomer.record_task(session, user, slot, at, evidence)
            if slot in view["completed"]:
                return "你已完成新手提醒确认。发送 /新手 查看进度。"
            return _join(["已确认收到新手提醒。", *notices,
                          next_hint(session, user, at, available=available)])
        if command == "/新手":
            if not extra and arg in {"", "全部"}:
                return _status(view, at, available, all_tasks=arg == "全部")
            if not extra and arg in {"提醒关闭", "提醒开启"}:
                newcomer.update_preferences(session, user, reminders=arg == "提醒开启")
                return f"新手任务{arg}。可随时发送 /新手 查看进度。"
            return "发送 /新手、/新手 全部、/新手 提醒关闭 或 /新手 提醒开启。"
        if command == "/新手方向":
            if current_plan(view["rules"]):
                return "发送 /新手 查看当前阶段和下一项任务。"
            if arg not in DIRECTIONS or extra:
                return "发送 /新手方向 方向名。可选：" + "、".join(DIRECTIONS)
            newcomer.update_preferences(session, user, direction=arg)
            notices = newcomer.record_task(session, user, "4-4", at, evidence)
            location = available.market_location() if arg == "暗网" else ""
            return _join([f"已选择「{arg}」方向。{DIRECTIONS[arg]}", location, *notices])
        if current_plan(view["rules"]):
            slot = f"v2:{arg}"
        else:
            slot = arg.removeprefix("旧") if arg.startswith("旧") else TASK_IDS_BY_NUMBER.get(arg, arg)
        if slot not in view["task_numbers"]:
            return "请指定有效的任务编号，例如 /新手替换 1-4。发送 /新手 全部 查看任务。"
        if slot in view["completed"]:
            return f"{view['task_numbers'][slot]} 已完成。发送 /新手 查看下一项。"
        if command in {"/新手替换", "/新手选择"}:
            return _selection(session, user, view, slot, extra, available)
        if command == "/新手教学":
            return _lesson(session, user, view, available, slot, extra, at, evidence)
        if command == "/新手模拟" and slot == "3-3" and message.source_type == "direct":
            return _simulation(session, user, view, available, extra, at, evidence)
        if current_plan(view["rules"]):
            return _options(view, slot, available)
        return f"模拟上架请私聊奈宝总监事发送 {SIMULATED_LISTING_COMMAND} 开始。"


def handle(repo, message, group_chat_id):
    """Keep group receipts together and defer private-command receipts to a group."""
    with repo.transaction(), repo._session() as session:
        result = _handle(repo, message, group_chat_id)
        if result is None:
            return None
        uid = session.scalar(select(UserRecord.id).where(
            UserRecord.platform_id == message.sender_platform_id))
        pending = session.info.get("newcomer_notices", {}).get(uid, [])
        if message.source_type == "direct":
            return _join(line for line in result.splitlines() if line not in pending)
        from .newcomer_integration import take_notices
        notice = take_notices(repo, message.sender_platform_id, message.received_at, group_id=group_chat_id)
        existing = set(result.splitlines())
        return _join([result, *(line for line in notice.splitlines() if line not in existing)])
