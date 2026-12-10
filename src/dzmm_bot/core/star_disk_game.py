"""Group star disk. All state changes use the shared gameplay gate and caller transaction."""
from collections import Counter
from datetime import datetime, timedelta
from math import ceil
from random import SystemRandom
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from .schema import BEIJING, GroupChatRecord, UserRecord
from .star_disk_content_models import StarDiskSettings, StarDiskVersion
from .star_disk_defaults import SKIP_TEXT
from .star_disk_models import StarDiskGame, StarDiskPlayer, StarDiskRound
from .star_disk_notices import DEFAULT_PENALTY_NOTICE, legacy_notice_template, render_notice_template

STATES = {
    "signup": "报名中", "awaiting_spin": "等待转盘", "awaiting_pick": "等待选人",
    "awaiting_continue": "等待继续", "timed_out": "超时待继续", "ended": "已结束",
    "penalty_paused": "投票暂停中",
}
TIMEOUTS = {"awaiting_spin": "未转盘", "awaiting_pick": "未选人", "awaiting_continue": "等待继续"}
ASPECTS = ("XUANWU", "BAIHU", "QINGLONG", "ZHUQUE")
LIGHTS = ("BLUE", "YELLOW", "RED")
LIGHT_ICONS = {"BLUE": "🔵", "YELLOW": "🟡", "RED": "🔴"}
SINGLE = ASPECTS[:2]
SIGNUP_SECONDS = 300
MIN_PLAYERS = 4
MAX_PLAYERS = 8


def draw(sequence, rng=None, *, first_circle_size=MIN_PLAYERS):
    rng = rng or SystemRandom()
    aspect = rng.choice(ASPECTS)
    first_circle = sequence <= first_circle_size
    region = rng.choice(("N", "W", "E") if first_circle else ("N", "W", "E", "S"))
    star = f"{region}{rng.randint(1, 7):02d}"
    light = rng.choice(LIGHTS[:2]) if first_circle else rng.choices(LIGHTS, weights=(3, 4, 3), k=1)[0]
    return aspect, star, light


def _notice(event, body, progress):
    return f"【系统广播】{event}\n【当前游戏】{body}\n【当前游戏进度】{progress}"


def _roster(session, game):
    return list(session.scalars(select(StarDiskPlayer).where(
        StarDiskPlayer.game_id == game.id).order_by(StarDiskPlayer.seat)))


def _cards(session, game):
    return {row["id"]: {**row, "skip": row["kind"] == "star" and row["content"] == SKIP_TEXT}
            for row in session.get(StarDiskVersion, game.content_version).rows}


def _round(session, game):
    return session.get(StarDiskRound, (game.id, game.round_number)) if game.round_number else None


def _new_round(session, game, now, player_count):
    players = _roster(session, game)
    active = [p for p in players if p.left_at is None]
    previous = _round(session, game)
    last_seat = previous.actor_seat if previous else 0
    actor = next((p for p in active if p.seat > last_seat), active[0])
    circle = ((previous.circle or ((previous.sequence - 1) // player_count + 1))
              + (actor.seat <= last_seat)) if previous else 1
    game.round_number += 1
    game.state = "awaiting_spin"
    game.deadline = None
    if game.started_at is None:
        game.started_at = now
    turn = StarDiskRound(game_id=game.id, sequence=game.round_number,
                         actor_seat=actor.seat, circle=circle, started_at=now)
    session.add(turn)
    return turn


def _progress(game, turn, player_count):
    circle = turn.circle or (turn.sequence - 1) // player_count + 1
    position = f"第{turn.sequence}轮／第{circle}圈 · {turn.actor_seat}号"
    if _vote_paused(turn):
        return position + " · 本轮已暂停。发送 /继续 恢复原进度。"
    if game.state == "timed_out":
        return position + f" · {TIMEOUTS[turn.timeout_stage]}超时。发送 /继续 或 /结束游戏。"
    hint = {"awaiting_spin": "发送 /转", "awaiting_pick": (
        "发送 /选 X" if turn.aspect in SINGLE else "发送 /选 X Y"),
        "awaiting_continue": "本局玩家可发送 /继续"}[game.state]
    return f"{position} · {hint}。"


def _names(players):
    return "｜".join(f"{p.seat}号 {p.display_name}" + ("（已离席）" if p.left_at else "") for p in players) or "暂无报名"


def _player_label(players, seat):
    player = next(p for p in players if p.seat == seat)
    return f"{player.seat}号 {player.display_name}"


def _roles(turn, players):
    a = _player_label(players, turn.actor_seat)
    selected = turn.selected
    if not selected:
        return ""
    b = _player_label(players, selected[0])
    if turn.aspect == "XUANWU":
        return f"{b} 执行，{a} 接受。"
    if turn.aspect == "BAIHU":
        return f"{a} 执行，{b} 接受。"
    c = _player_label(players, selected[1])
    if turn.aspect == "QINGLONG":
        return f"{b} 执行，{c} 接受。"
    return f"{a} 与 {b}、{c} 共同参与，由 {a} 安排。"


def _vote_status(turn, players):
    vote = turn.penalty_vote
    if not vote:
        return ""
    target = _player_label(players, vote["target"])
    if vote.get("cancelled"):
        return f"针对 {target} 的投票因玩家离席已取消。"
    if vote["approved"]:
        if _vote_paused(turn):
            return f"针对 {target} 的本轮投票已通过。本轮暂停中，发送 /继续 恢复原进度。"
        return f"针对 {target} 的本轮投票已通过，已恢复原进度。"
    return f"针对 {target} 的投票：{len(vote['voters'])}/{vote.get('required_votes', len(players) // 2 + 1)} 票。其他本局玩家可发 /确认惩罚。"


def _status(session, game, turn, players, now, event=None):
    if game.state == "signup":
        deadline = game.deadline or game.created_at + timedelta(seconds=SIGNUP_SECONDS)
        remaining = max(0, ceil((deadline - now).total_seconds()))
        return _notice(event or "色色星盘报名中", _names(players),
                       f"已报名 {len(players)}/{MAX_PLAYERS} 人，发送 /加入。满{MIN_PLAYERS}人后1号可发 /开始，满{MAX_PLAYERS}人自动开始。报名剩余{remaining}秒。")
    content = _names(players)
    if turn.aspect:
        cards = _cards(session, game)
        labels = "｜".join((LIGHT_ICONS.get(key, "") + cards[key]["name"]) for key in (turn.aspect, turn.star, turn.light))
        content += f"\n本轮组合：{labels}。"
        if turn.cancelled_reason:
            content += "\n" + turn.cancelled_reason + "，本轮安排已取消，发送 /继续。"
        elif turn.selected:
            content += "\n" + _roles(turn, players)
        elif game.state == "awaiting_continue" or turn.timeout_stage == "awaiting_continue":
            content += "本签略过。"
    vote_status = _vote_status(turn, players)
    if vote_status:
        content += "\n" + vote_status
    display_state = "penalty_paused" if _vote_paused(turn) else game.state
    return _notice(event or ("色色星盘 · " + STATES[display_state]), content,
                   _progress(game, turn, len(players)))


def _spin(session, game, turn, players):
    cards = _cards(session, game)
    if turn.aspect is None:
        turn.aspect, turn.star, turn.light = draw(turn.sequence, first_circle_size=(len(players) if turn.circle is None or all(p.left_at is None for p in players) else turn.sequence if turn.circle == 1 else 0))
        game.state = ("awaiting_continue" if any(cards[x].get("skip", False)
                      for x in (turn.aspect, turn.star, turn.light)) else "awaiting_pick")
    rows = [cards[x] for x in (turn.aspect, turn.star, turn.light)]
    event = f"{turn.actor_seat}号转盘 · " + "｜".join(row["name"] for row in rows)
    body = "\n".join(f"{label}【{LIGHT_ICONS.get(row['id'], '')}{row['name']}】：{row['content']}" for label, row in zip(("四象", "星宿", "灯色"), rows))
    if turn.selected:
        body += "\n" + _roles(turn, players)
    elif game.state == "awaiting_continue":
        body += "\n本签略过，直接发送 /继续。"
    elif game.state == "awaiting_pick":
        body += "\n" + {
            "XUANWU": "选一位其他玩家执行。", "BAIHU": "选一位其他玩家接受。",
            "QINGLONG": "选两位其他玩家，第一位执行，第二位接受。",
            "ZHUQUE": "选两位其他玩家共同参与，分工由你安排。",
        }[turn.aspect]
    return _notice(event, body, _progress(game, turn, len(players)))


def _pick(session, game, turn, players, numbers, now):
    if turn.selected:
        event = "本轮选人已登记。" if list(numbers) == turn.selected else "本轮名单已经锁定。"
    elif game.state != "awaiting_pick":
        event = "当前阶段不能选人。"
    elif (len(numbers) != (1 if turn.aspect in SINGLE else 2)
          or len(set(numbers)) != len(numbers)
          or any(n not in {p.seat for p in players if p.left_at is None} or n == turn.actor_seat for n in numbers)):
        event = "请按四象要求选择其他玩家的有效编号，每人只能选一次。"
    else:
        turn.selected = list(numbers)
        game.state = "awaiting_continue"
        event = "选人结果已登记。"
    return _status(session, game, turn, players, now, event)


def _penalty_vote(session, game, turn, players, member, action, numbers, now):
    if not turn.aspect or turn.cancelled_reason or game.state not in ("awaiting_pick", "awaiting_continue"):
        return _status(session, game, turn, players, now, "请在本轮转盘公布结果后操作。")
    vote = turn.penalty_vote
    if action == "propose_penalty":
        if vote:
            return _status(session, game, turn, players, now, "本轮已有违规投票。")
        if len(numbers) != 1 or numbers[0] not in {p.seat for p in players if p.left_at is None} or numbers[0] == member.seat:
            return _status(session, game, turn, players, now, "请指定另一位本局玩家，例如 /发起惩罚 2。")
        turn.penalty_vote = {"target": numbers[0], "proposer": member.seat, "voters": [], "approved": False,
                             "required_votes": sum(p.left_at is None for p in players) // 2 + 1}
        return _status(session, game, turn, players, now,
                       f"{_player_label(players, member.seat)} 发起本轮违规投票。")
    if not vote:
        return _status(session, game, turn, players, now, "本轮没有待确认的违规投票。")
    if vote.get("cancelled"):
        return _status(session, game, turn, players, now, "本轮违规投票因离席已取消。")
    if vote["approved"]:
        return _status(session, game, turn, players, now, "本轮违规投票已通过。")
    if member.seat == vote["target"]:
        return _status(session, game, turn, players, now, "被提名玩家不参与此项投票。")
    if member.seat in vote["voters"]:
        return _status(session, game, turn, players, now, "你已为本轮投票。")
    voters = [*vote["voters"], member.seat]
    approved = len(voters) >= vote.get("required_votes", len(players) // 2 + 1)
    turn.penalty_vote = {**vote, "voters": voters, "approved": approved,
                        **({"resume_state": game.state, "resumed": False} if approved else {})}
    if not approved:
        return _status(session, game, turn, players, now, "已确认一票。")
    settings = session.get(StarDiskSettings, 1)
    notice_key = settings.penalty_notice if settings else DEFAULT_PENALTY_NOTICE
    template = (settings.penalty_notice_template if settings else None) or legacy_notice_template(notice_key)
    target = next(p for p in players if p.seat == vote["target"])
    proposer = next(p for p in players if p.seat == vote["proposer"])
    notice = render_notice_template(template, {
        "玩家编号": target.seat, "玩家名字": target.display_name,
        "玩家": _player_label(players, target.seat),
        "发起者编号": proposer.seat, "发起者名字": proposer.display_name,
        "发起者": _player_label(players, proposer.seat),
        "确认人数": len(voters), "总人数": sum(p.left_at is None for p in players),
        "通过票数": vote.get("required_votes", len(players) // 2 + 1), "轮次": turn.sequence,
    })
    return _status(session, game, turn, players, now, notice)


def _vote_paused(turn):
    # Existing approved votes also pause until explicitly resumed after upgrading.
    return bool(turn and turn.penalty_vote and not turn.penalty_vote.get("cancelled") and turn.penalty_vote["approved"]
                and not turn.penalty_vote.get("resumed", False))


def _can_continue(game, turn):
    return game.state in ("timed_out", "awaiting_continue") or _vote_paused(turn)


def _statistics(session, game, players):
    aspects, lights, stars, timeouts = (Counter() for _ in range(4))
    people = {p.seat: dict(seat=p.seat, name=p.display_name, opportunities=0, spins=0,
              picks=0, targeted=0, involved=0, aspects=Counter(), lights=Counter()) for p in players}
    for turn in session.scalars(select(StarDiskRound).where(StarDiskRound.game_id == game.id)):
        actor = people[turn.actor_seat]
        actor["opportunities"] += 1
        if turn.timeout_stage in TIMEOUTS:
            timeouts[turn.timeout_stage] += 1
        if turn.aspect:
            aspects[turn.aspect] += 1
            stars[turn.star] += 1
            lights[turn.light] += 1
            actor["spins"] += 1
            actor["aspects"][turn.aspect] += 1
            actor["lights"][turn.light] += 1
        if turn.selected:
            actor["picks"] += 1
            if turn.aspect != "QINGLONG":
                actor["involved"] += 1
            for seat in turn.selected:
                people[seat]["targeted"] += 1
                people[seat]["involved"] += 1
    return dict(players=list(people.values()), rounds=game.round_number, spins=sum(aspects.values()),
                picks=sum(p["picks"] for p in people.values()), aspects=dict(aspects), lights=dict(lights),
                stars=dict(stars), timeouts=dict(timeouts))


def _end(session, game, players, now, reason):
    game.state, game.finish_reason, game.finished_at = "ended", reason, now
    game.active_key, game.deadline = None, None
    totals = _statistics(session, game, players)
    game.statistics = totals
    reason_label = {"manual": "玩家结束", "left": "有玩家退出", "empty": "报名已取消",
                    "signup_timeout": "报名5分钟未开始，已自动取消",
                    "forced": "后台结束", "insufficient": "剩余不足3人"}[reason]
    if not game.started_at:
        return _notice("色色星盘已结束", _names(players), f"{reason_label}，尚未正式开始。转盘0次。")
    cards = _cards(session, game)
    def distribution(kind, keys):
        return "、".join(f"{cards[k]['name'][:8]} {totals[kind].get(k, 0)}" for k in keys)
    counts = totals["timeouts"]
    most = max((p["targeted"] for p in totals["players"]), default=0)
    leaders = "、".join(f"{p['seat']}号" for p in totals["players"] if p["targeted"] == most) if most else "暂无"
    stars = totals["stars"]
    top = [cards[k]["name"][:8] for k, cnt in sorted(stars.items()) if cnt == max(stars.values())]
    top_label = ("、".join(top[:3]) + (f"等{len(top)}宿并列" if len(top) > 3 else "")) if top else "暂无"
    lines = [f"转盘{totals['spins']}次，选人{totals['picks']}轮。", "号码 姓名｜转盘／选人／被点名"]
    lines.extend(f"{p['seat']}号 {p['name'][:20]}｜{p['spins']}／{p['picks']}／{p['targeted']}" for p in totals["players"])
    lines.extend(("四象：" + distribution("aspects", ASPECTS), "灯色：" + distribution("lights", LIGHTS),
                  f"最常抽到：{top_label}。被点名最多：{leaders}" + (f"（各{most}次）。" if most else "。"),
                  "超时" + str(sum(counts.values())) + "轮：" +
                  "、".join(f"{name} {counts.get(state,0)}" for state,name in TIMEOUTS.items())))
    duration = int((now-game.started_at).total_seconds())
    return _notice("色色星盘已结束 · " + reason_label, "\n".join(lines),
                   f"共 {totals['rounds']} 轮，游戏时长 {duration//60} 分 {duration%60} 秒。")


def force_star_disk_end(repo, session, game, now):
    return _end(session, game, _roster(session, game), now, "forced")


def _create(repo, session, group_id, user, now):
    from .star_disk_content import game_config_snapshot

    group = session.get(GroupChatRecord, group_id)
    if (not group or group.deleted_at is not None or not group.listening_enabled
            or not group.games_enabled or "star_disk" not in group.enabled_game_types):
        return "本群尚未开启色色星盘。"
    config = game_config_snapshot(session)
    if not config["enabled"]:
        return "色色星盘已关闭。"
    if repo._group_has_active_gameplay(session, group_id):
        return "本群已有其他小游戏或随机事件正在进行。"
    game = StarDiskGame(group_chat_id=group_id, active_key="global", state="signup",
                        content_version=config["version"], turn_seconds=config["turn_timeout_seconds"],
                        created_at=now, deadline=now + timedelta(seconds=SIGNUP_SECONDS), round_number=0)
    session.add(game)
    session.flush()
    player = StarDiskPlayer(game_id=game.id, user_id=user.id, seat=1, display_name=user.display_name)
    session.add(player)
    return _status(session, game, None, [player], now, "色色星盘报名已开启。")


def _join(session, game, players, member, user, now):
    if member or game.state != "signup":
        event = "你已经在本局中。" if member else "席位已锁定，请等待下一局。"
        return _status(session, game, _round(session, game), players, now, event)
    player = StarDiskPlayer(game_id=game.id, user_id=user.id, seat=len(players)+1, display_name=user.display_name)
    session.add(player)
    players.append(player)
    if len(players) == MAX_PLAYERS:
        turn = _new_round(session, game, now, len(players))
        return _status(session, game, turn, players, now, "八人到齐，色色星盘开始。")
    return _status(session, game, None, players, now, "报名成功。")


def _leave(session, game, players, member, now):
    if game.state != "signup":
        member.left_at = now
        if sum(p.left_at is None for p in players) < 3:
            return _end(session, game, players, now, "insufficient")
        turn = _round(session, game)
        if turn.penalty_vote and not turn.penalty_vote.get("cancelled"):
            if _vote_paused(turn):
                game.state = turn.penalty_vote.get("resume_state", game.state)
            turn.penalty_vote = {**turn.penalty_vote, "cancelled": True}
        if turn.actor_seat == member.seat or member.seat in (turn.selected or []):
            turn.cancelled_reason = f"{member.seat}号玩家离席"
            game.state = "awaiting_continue"
        return _status(session, game, turn, players, now, f"{member.seat}号已离席，其他玩家继续，编号保持不变。")
    seat = member.seat
    session.delete(member)
    players.remove(member)
    session.flush()
    # Compact in ascending order so every target seat is vacant even on SQLite.
    for player in players:
        if player.seat > seat:
            player.seat -= 1
            session.flush()
    if not players:
        return _end(session, game, players, now, "empty")
    return _status(session, game, None, players, now, "已退出报名，编号已更新。")


def star_disk_action(repo, action: str, platform_id: str, now: datetime,
                     group_chat_id: UUID, numbers=()) -> str:
    now = now.astimezone(BEIJING)
    with repo.transaction(), repo._session() as session:
        repo._lock_gameplay_gate(session)
        game = session.scalar(select(StarDiskGame).where(StarDiskGame.group_chat_id == group_chat_id,
                              StarDiskGame.active_key == "global").with_for_update())
        user = session.scalar(select(UserRecord).where(UserRecord.platform_id == platform_id))
        if game is None:
            if action == "start":
                if not user:
                    return "请先 /入职 再发起色色星盘。"
                return _create(repo, session, group_chat_id, user, now)
            return "本群当前没有进行中的色色星盘。"
        players = _roster(session, game)
        member = next((p for p in players if user and user.id == p.user_id), None)
        turn = _round(session, game)
        if game.state == "signup" and now >= (game.deadline or game.created_at + timedelta(seconds=SIGNUP_SECONDS)):
            return _end(session, game, players, now, "signup_timeout")
        if action == "status" or action == "start":
            return _status(session, game, turn, players, now)
        if action == "join":
            if not user:
                return "请先 /入职 再报名。"
            return _join(session, game, players, member, user, now)
        if not member or member.left_at is not None:
            return "只有本局仍在场玩家可以操作。"
        if action == "begin":
            if game.state != "signup":
                return _status(session, game, turn, players, now, "本局已经开始。")
            if member.seat != 1:
                return _status(session, game, turn, players, now, "请由1号玩家发送 /开始。")
            if len(players) < MIN_PLAYERS:
                return _status(session, game, turn, players, now, "至少4人报名才能开始。")
            turn = _new_round(session, game, now, len(players))
            return _status(session, game, turn, players, now, "色色星盘开始。")
        if action == "leave":
            return _leave(session, game, players, member, now)
        if action == "end":
            return _end(session, game, players, now, "manual")
        if _vote_paused(turn):
            if action == "continue":
                game.state = turn.penalty_vote.get("resume_state", game.state)
                turn.penalty_vote = {**turn.penalty_vote, "resumed": True, "resumed_at": now.isoformat()}
                return _status(session, game, turn, players, now, "已恢复本轮原进度，轮次和转盘结果保持不变。")
            return _status(session, game, turn, players, now, "本轮暂停中，请先发送 /继续 恢复原进度。")
        if action in ("propose_penalty", "confirm_penalty"):
            return _penalty_vote(session, game, turn, players, member, action, numbers, now)
        if action == "continue" and _can_continue(game, turn):
            next_turn = _new_round(session, game, now, len(players))
            return _status(session, game, next_turn, players, now, "进入下一轮。")
        if not turn or game.state == "timed_out" or action == "continue":
            return _status(session, game, turn, players, now)
        if turn.cancelled_reason:
            return _status(session, game, turn, players, now)
        if turn.actor_seat != member.seat:
            return _status(session, game, turn, players, now, f"本轮轮到{turn.actor_seat}号。")
        if action == "spin":
            return _spin(session, game, turn, players)
        if action == "pick":
            return _pick(session, game, turn, players, numbers, now)
        raise ValueError(f"Unknown star disk action: {action}")


def run_star_disk_jobs(repo, now: datetime) -> int:
    now = now.astimezone(BEIJING)
    with repo.transaction(), repo._session() as session:
        repo._lock_gameplay_gate(session)
        due = session.scalars(select(StarDiskGame).where(
            StarDiskGame.active_key == "global", StarDiskGame.state == "signup",
            StarDiskGame.deadline <= now).with_for_update()).all()
        for game in due:
            message = _end(session, game, _roster(session, game), now, "signup_timeout")
            repo.enqueue_system_outbound(message, group_chat_id=game.group_chat_id,
                                         destination_chatroom_id=repo.group_chat_destination(game.group_chat_id))
        return len(due)


def star_disk_summary(session: Session, game, platform_id, now):
    from .repository import ActiveGameplaySummary

    players = _roster(session, game)
    user_id = session.scalar(select(UserRecord.id).where(UserRecord.platform_id == platform_id))
    member = next((p for p in players if p.user_id == user_id and p.left_at is None), None)
    turn = _round(session, game)
    actor = next((p for p in players if turn and p.seat == turn.actor_seat), None)
    state = "penalty_paused" if _vote_paused(turn) else game.state
    commands = ["/当前游戏"]
    if state == "signup" and not member:
        commands.append("/加入")
    if member:
        commands += ["/退出", "/结束游戏"]
        if state == "signup" and member.seat == 1 and len(players) >= MIN_PLAYERS:
            commands.append("/开始")
        if member == actor and state == "awaiting_spin":
            commands.append("/转")
        if member == actor and state == "awaiting_pick":
            commands.append("/选 X" if turn.aspect in SINGLE else "/选 X Y")
        if _can_continue(game, turn):
            commands.append("/继续")
        if state in ("awaiting_pick", "awaiting_continue"):
            vote = turn.penalty_vote
            if not vote:
                commands.append("/发起惩罚 X")
            elif not vote.get("cancelled") and not vote["approved"] and member.seat != vote["target"] and member.seat not in vote["voters"]:
                commands.append("/确认惩罚")
    return ActiveGameplaySummary(game_type="star_disk", game_id=game.id, state=state,
        participant_names=tuple(p.display_name + ("（已离席）" if p.left_at else "") for p in players), available_commands=tuple(commands),
        actor_role="participant" if member else "nonparticipant", actor_number=member.seat if member else None,
        current_speaker_name=actor.display_name if actor else None, round_number=game.round_number,
        phase_deadline=game.deadline if state == "signup" else None)
