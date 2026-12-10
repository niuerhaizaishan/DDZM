from datetime import datetime, timedelta
from random import Random
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from dzmm_bot.core import star_disk_game
from dzmm_bot.core.commands import GroupCommandHandler
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import Base, OutboundRecord, PRIMARY_GROUP_CHAT_ID
from dzmm_bot.core.service import CoreService
from dzmm_bot.core.star_disk_content import config, confirm, preview, save_settings
from dzmm_bot.core.star_disk_models import StarDiskGame, StarDiskPlayer, StarDiskRound
from dzmm_bot.runtime.contracts import InboundMessage


NOW = datetime(2026, 11, 21, 12, tzinfo=ZoneInfo("Asia/Shanghai"))


class GameContext:
    def __init__(self, engine):
        self.engine = engine
        self.factory = sessionmaker(engine, expire_on_commit=False)
        self.repository = CoreRepository(self.factory)
        self.repository.bootstrap_primary_group("https://www.aikda.com/chat?c=star-main", NOW)
        for seat in range(1, 10):
            self.repository.create_user(f"user-{seat}", f"玩家{seat}", NOW, 0)
        self.service = CoreService(self.repository, GroupCommandHandler(self.repository))
        self.sequence = 0

    def send(self, content, seat=1, at=NOW, room="star-main", message_id=None):
        self.sequence += 1
        result = self.service.receive_inbound(InboundMessage(
            message_id or f"star-test-{self.sequence}", f"user-{seat}", content, at,
            chatroom_id=room))
        with self.factory() as session:
            replies = session.scalars(select(OutboundRecord.text).where(
                OutboundRecord.inbound_message_id == result.message_id).order_by(OutboundRecord.reply_index)).all()
        return result, "\n".join(replies)

    def start(self, player_count=4):
        self.send("/色色星盘")
        for seat in range(2, player_count + 1):
            self.send("/加入", seat)
        if player_count < 8:
            self.send("/开始")
        return self.game()

    def game(self):
        with self.factory() as session:
            return session.scalar(select(StarDiskGame).order_by(StarDiskGame.created_at.desc()))

    def turn(self, sequence=1):
        with self.factory() as session:
            return session.scalar(select(StarDiskRound).where(StarDiskRound.sequence == sequence))


@pytest.fixture
def context():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    yield GameContext(engine)
    engine.dispose()


def fixed_draw(monkeypatch, aspect="BAIHU", star="N01", light="BLUE"):
    calls = []

    def draw(sequence, *, first_circle_size=4):
        calls.append(sequence)
        return aspect, star, light

    monkeypatch.setattr(star_disk_game, "draw", draw)
    return calls


@pytest.mark.parametrize("aspect,numbers,involved", [
    ("XUANWU", "2", [1, 2]), ("BAIHU", "2", [1, 2]),
    ("QINGLONG", "2 4", [2, 4]), ("ZHUQUE", "2 4", [1, 2, 4]),
])
def test_group_flow_records_choices_without_execution_receipts(context, monkeypatch, aspect, numbers, involved):
    calls = fixed_draw(monkeypatch, aspect)
    game = context.start()
    assert game.state == "awaiting_spin"
    assert game.round_number == 1
    _, reply = context.send("/当前游戏", 5)
    assert all(f"{seat}号" in reply for seat in range(1, 5))
    context.send("/转", 2)
    assert calls == []
    _, reply = context.send("/转", message_id="one-spin")
    assert "/选" in reply and calls == [1]
    context.send("/转", message_id="one-spin")
    context.send("/转", message_id="second-spin")
    assert calls == [1]
    context.send("选 " + numbers)
    assert context.turn().selected is None
    context.send("/选 " + numbers, 2)
    assert context.turn().selected is None
    _, picked = context.send("/选 " + numbers)
    if aspect == "QINGLONG":
        assert "2号 玩家2 执行，4号 玩家4 接受。" in picked
    context.send("/选 " + numbers)
    assert context.turn().selected == [int(n) for n in numbers.split()]
    assert context.game().deadline == game.deadline
    _, reply = context.send("/继续", 4)
    assert context.game().round_number == 2
    assert "2号" in reply
    context.send("/继续", 3)
    assert context.game().round_number == 2
    _, ended = context.send("/结束游戏", 3)
    game = context.game()
    assert game.active_key is None and game.state == "ended"
    assert "转盘1次" in ended
    stats = game.statistics
    assert (stats["rounds"], stats["spins"], stats["picks"]) == (2, 1, 1)
    assert [p["seat"] for p in stats["players"] if p["involved"]] == involved
    assert sum(p["targeted"] for p in stats["players"]) == len(numbers.split())
    assert context.repository.active_gameplay_summary("user-1", NOW, PRIMARY_GROUP_CHAT_ID).game_type is None


def test_illegal_selections_and_outsider_cannot_drive_game(context, monkeypatch):
    fixed_draw(monkeypatch, "QINGLONG")
    context.start()
    context.send("/转")
    for text in ("/选 1 2", "/选 2 2", "/选 2", "/选 2 5", "/选 2 3 4"):
        context.send(text)
        assert context.turn().selected is None
    context.send("/选 2 3", 5)
    context.send("/继续", 5)
    context.send("/结束游戏", 5)
    assert context.game().state == "awaiting_pick"
    context.send("/选 2 3")
    context.send("/选 3 4")
    assert context.turn().selected == [2, 3]


def test_legacy_timed_out_round_waits_for_continue(context):
    game = context.start()
    with context.factory.begin() as session:
        session.get(StarDiskGame, game.id).state = "timed_out"
        session.get(StarDiskRound, (game.id, 1)).timeout_stage = "awaiting_spin"
    context.send("/继续", 2)
    assert context.game().round_number == 2
    assert context.game().deadline is None
    context.send("/结束游戏")
    assert context.game().statistics["timeouts"] == {"awaiting_spin": 1}


@pytest.mark.parametrize("player_count", [4, 6, 8])
def test_penalty_vote_requires_strict_majority_and_manual_continue(context, monkeypatch, player_count):
    fixed_draw(monkeypatch, "QINGLONG")
    context.start(player_count=player_count)
    with context.factory.begin() as session:
        settings = config(session)
        save_settings(session, actor="test", enabled=True, penalty_notice="review",
                      settings_version=settings["settings_version"], at=NOW)
    context.send("/发起惩罚 2", 1)
    assert context.turn().penalty_vote is None
    context.send("/转")
    context.send("/发起惩罚 2", 1)
    assert context.turn().penalty_vote["voters"] == []
    context.send("/确认惩罚", seat=2)
    context.send("/确认惩罚", seat=9)
    assert context.turn().penalty_vote["voters"] == []
    eligible = [1, *range(3, player_count + 1)]
    for seat in eligible[:player_count // 2]:
        context.send("/确认惩罚", seat)
    context.send("/确认惩罚", eligible[0])
    context.send("/发起惩罚 3", 1)
    assert len(context.turn().penalty_vote["voters"]) == player_count // 2
    assert context.turn().penalty_vote["target"] == 2
    assert not context.turn().penalty_vote["approved"]
    context.send("/继续", 3)
    assert context.game().round_number == 1

    _, announcement = context.send("/确认惩罚", eligible[player_count // 2])
    assert "2号 玩家2" in announcement
    assert "本轮投票结果已公示。" in announcement
    assert context.turn().penalty_vote["approved"]
    assert context.game().round_number == 1
    assert context.game().state == "awaiting_pick"
    assert context.turn().penalty_vote["resume_state"] == "awaiting_pick"
    summary = context.repository.active_gameplay_summary("user-1", NOW, PRIMARY_GROUP_CHAT_ID)
    assert summary.state == "penalty_paused"
    assert "/选 X Y" not in summary.available_commands
    context.send("/选 2 4")
    assert context.turn().selected is None
    _, repeated = context.send("/确认惩罚", 1)
    assert "本轮投票结果已公示。" not in repeated
    context.send("/继续", 3)
    assert context.game().round_number == 1 and context.game().state == "awaiting_pick"
    assert context.turn().penalty_vote["resumed"]
    context.send("/继续", 3)
    assert context.game().round_number == 1
    context.send("/选 2 4")
    context.send("/继续", 3)
    assert context.game().round_number == 2
    assert context.turn(2).penalty_vote is None


def test_other_games_and_groups_keep_their_command_routing(context, monkeypatch):
    fixed_draw(monkeypatch)
    second = context.repository.create_group_chat(
        "第二群", "https://www.aikda.com/chat?c=star-other", True, True, False, False, NOW)
    context.send("/国王游戏")
    assert context.repository.active_gameplay_summary("user-1", NOW, PRIMARY_GROUP_CHAT_ID).game_type == "king_game"
    context.send("/色色星盘", 2)
    with context.factory() as session:
        assert session.scalar(select(func.count()).select_from(StarDiskGame)) == 0
    context.send("/加入", 2)
    context.send("/加入", 3)
    summary = context.repository.active_gameplay_summary("user-2", NOW, PRIMARY_GROUP_CHAT_ID)
    assert summary.game_type == "king_game" and len(summary.participant_names) == 3
    context.send("/色色星盘", room="star-other")
    context.send("/加入", 2, room="star-other")
    assert context.repository.active_gameplay_summary("user-1", NOW, second.id).game_type == "star_disk"
    context.send("/结束游戏", 2, room="star-other")
    assert context.repository.active_gameplay_summary("user-1", NOW, second.id).game_type is None
    assert context.repository.active_gameplay_summary("user-1", NOW, PRIMARY_GROUP_CHAT_ID).game_type == "king_game"


def test_vote_after_selection_preserves_roles_and_requires_explicit_continue(context, monkeypatch):
    fixed_draw(monkeypatch, "QINGLONG")
    context.start()
    context.send("/转")
    context.send("/选 2 4")
    context.send("/发起惩罚 2", 4)
    for seat in (1, 3, 4):
        context.send("/确认惩罚", seat)
    original = context.turn()
    assert (context.game().round_number, context.game().state) == (1, "awaiting_continue")
    assert (original.aspect, original.star, original.light, original.selected) == ("QINGLONG", "N01", "BLUE", [2, 4])
    _, status = context.send("/当前游戏")
    assert "2号 玩家2 执行，4号 玩家4 接受。" in status and "/继续" in status
    context.send("/继续", 4, message_id="continue-approved-vote")
    context.send("/继续", 4, message_id="continue-approved-vote")
    assert context.game().round_number == 1 and context.turn().selected == [2, 4]
    context.send("/继续", 4)
    assert context.game().round_number == 2 and context.turn(2).penalty_vote is None
    assert context.turn().selected == [2, 4]


@pytest.mark.parametrize("player_count", [4, 8])
def test_editable_vote_announcement_uses_actual_round_players_and_counts(context, monkeypatch, player_count):
    from dzmm_bot.core.star_disk_notices import PENALTY_NOTICE_VARIABLES

    fixed_draw(monkeypatch, "QINGLONG")
    context.start(player_count)
    context.send("/转")
    context.send("/选 2 4")
    context.send("/发起惩罚 2", 4)
    # Changing the announcement during a round takes effect at vote approval.
    template = "\n".join(key + "={" + key + "}" for key in PENALTY_NOTICE_VARIABLES)
    with context.factory.begin() as session:
        current = config(session)
        save_settings(session, actor="test", enabled=True, settings_version=current["settings_version"],
            penalty_notice_template=template, at=NOW)
    eligible = [1, *range(3, player_count + 1)]
    required = player_count // 2 + 1
    for seat in eligible[:required - 1]:
        context.send("/确认惩罚", seat)
    _, announcement = context.send("/确认惩罚", eligible[required - 1])
    values = {"玩家编号": "2", "玩家名字": "玩家2", "玩家": "2号 玩家2",
        "发起者编号": "4", "发起者名字": "玩家4", "发起者": "4号 玩家4",
        "确认人数": str(required), "总人数": str(player_count), "通过票数": str(required), "轮次": "1"}
    assert all(key + "=" + value in announcement for key, value in values.items())
    assert "本局玩家以" not in announcement  # No fixed prefix is appended to custom text.
    assert (context.game().round_number, context.turn().selected) == (1, [2, 4])
    context.send("/继续")
    assert context.game().round_number == 1 and context.turn().penalty_vote["resumed"]
    context.send("/继续")
    assert context.game().round_number == 2


def test_notice_variables_are_replaced_once_and_plain_braces_can_be_escaped():
    from dzmm_bot.core.star_disk_notices import render_notice_template

    assert render_notice_template("{玩家名字}：{确认人数}票 {{备注}}", {
        "玩家名字": "{确认人数}", "确认人数": 3}) == "{确认人数}：3票 {备注}"


def test_second_player_resumes_unfinished_selection_after_vote_and_restart(context, monkeypatch):
    fixed_draw(monkeypatch, "ZHUQUE", light="YELLOW")
    context.start()
    context.send("/转")
    context.send("/选 2 4")
    context.send("/继续")
    context.send("/转", 2)
    original = context.turn(2)
    context.send("/发起惩罚 3", 4)
    for seat in (1, 2, 4):
        context.send("/确认惩罚", seat)
    _, paused = context.send("/当前游戏")
    assert "发送 /继续 恢复原进度" in paused and "发送 /选 X Y" not in paused
    context.send("/选 1 4", 2)
    assert context.turn(2).selected is None
    context.send("/继续", 9)
    assert not context.turn(2).penalty_vote["resumed"]
    # A fresh service loads the persisted pause; no in-memory resume state is needed.
    context.service = CoreService(context.repository, GroupCommandHandler(context.repository))
    _, restored = context.send("/继续", 4, message_id="restore-round-two")
    context.send("/继续", 4, message_id="restore-round-two")
    assert "发送 /选 X Y" in restored and "恢复本轮原进度" in restored
    assert context.game().round_number == 2 and context.game().state == "awaiting_pick"
    turn = context.turn(2)
    assert (turn.actor_seat, turn.aspect, turn.star, turn.light) == (original.actor_seat, original.aspect, original.star, original.light)
    assert turn.penalty_vote["resumed"] and turn.selected is None
    context.send("/继续", 4)
    context.send("/选 1 4", 1)
    assert context.game().round_number == 2 and context.turn(2).selected is None
    context.send("/选 1 4", 2)
    context.send("/继续", 4)
    assert context.game().round_number == 3 and context.turn(3).actor_seat == 3


def test_already_approved_legacy_vote_resumes_in_place(context, monkeypatch):
    fixed_draw(monkeypatch)
    game = context.start()
    context.send("/转")
    with context.factory.begin() as session:
        session.get(StarDiskRound, (game.id, 1)).penalty_vote = {
            "target": 2, "proposer": 1, "voters": [1, 3, 4], "approved": True}
    context.send("/继续", 4)
    assert context.game().round_number == 1 and context.game().state == "awaiting_pick"
    assert context.turn().penalty_vote["resumed"]


def test_no_spin_in_direct_chat_or_unrelated_plain_chat(context):
    result = context.service.receive_inbound(InboundMessage("direct-spin", "user-1", "/转", NOW,
        source_type="direct", chatroom_id="dm-one"))
    assert result.inserted
    context.send("/选 2")
    with context.factory() as session:
        assert session.scalar(select(func.count()).select_from(StarDiskGame)) == 0


def test_signup_exit_compacts_and_started_exit_ends(context):
    context.send("/色色星盘")
    context.send("/加入", 2)
    context.send("/加入", 3)
    context.send("/退出", 2)
    with context.factory() as session:
        assert [(p.seat, p.display_name) for p in session.scalars(select(StarDiskPlayer).order_by(StarDiskPlayer.seat))] == [(1, "玩家1"), (2, "玩家3")]
    context.send("/加入", 4)
    context.send("/加入", 5)
    context.send("/开始")
    context.send("/退出", 3)
    assert context.game().finish_reason is None and context.game().active_key is not None
    context.send("/退出", 4)
    assert context.game().finish_reason == "insufficient" and context.game().active_key is None


def test_six_players_manual_start_number_selection_and_first_circle(context, monkeypatch):
    from dzmm_bot.core.star_disk_content import save_settings

    with context.factory.begin() as session:
        settings = config(session)
        save_settings(session, actor="test", enabled=True, turn_timeout_seconds=30,
                      settings_version=settings["settings_version"], at=NOW)
    context.send("/色色星盘")
    context.send("/加入", 2)
    context.send("/加入", 3)
    context.send("/开始")
    assert context.game().state == "signup"
    for seat in range(4, 7):
        context.send("/加入", seat)
    context.send("/开始", 6)
    assert context.game().state == "signup"
    context.send("/开始")
    assert context.game().state == "awaiting_spin"
    context.send("/加入", 7)
    assert len(context.repository.current_gameplay_admin_summary(NOW).participants) == 6

    circles = []

    def draw(sequence, *, first_circle_size):
        circles.append((sequence, first_circle_size))
        return "BAIHU", "N01", "BLUE"

    monkeypatch.setattr(star_disk_game, "draw", draw)
    context.send("/转")
    context.send("/选 7")
    assert context.turn().selected is None
    context.send("/选 6")
    assert context.turn().selected == [6]
    context.send("/继续")
    for seat in range(2, 7):
        assert context.turn(seat).actor_seat == seat
        assert context.repository.current_gameplay_admin_summary(NOW).current_seat == seat
        context.send("/转", seat)
        context.send(f"/选 {1 if seat != 1 else 2}", seat)
        context.send("/继续")
    assert context.turn(7).actor_seat == 1
    _, reply = context.send("/转", at=NOW + timedelta(seconds=150))
    assert "第2圈" in reply
    assert circles == [(n, 6) for n in range(1, 8)]


def test_eight_players_start_automatically_with_no_ninth_seat(context):
    context.start(player_count=8)
    assert context.game().state == "awaiting_spin"
    context.send("/加入", 9)
    with context.factory() as session:
        seats = session.scalars(select(StarDiskPlayer.seat).order_by(StarDiskPlayer.seat))
        assert list(seats) == list(range(1, 9))


def test_first_circle_draw_uses_full_eight_player_rotation():
    class LastChoice:
        def choice(self, values):
            return values[-1]

        def randint(self, start, end):
            return end

        def choices(self, values, *, weights, k):
            assert weights == (3, 4, 3)
            return [values[-1]]

    assert star_disk_game.draw(8, LastChoice(), first_circle_size=8)[1:] == ("E07", "YELLOW")
    assert star_disk_game.draw(9, LastChoice(), first_circle_size=8)[1:] == ("S07", "RED")


def test_game_keeps_content_snapshot(context, monkeypatch):
    fixed_draw(monkeypatch)
    original_game = context.start()
    with context.factory.begin() as session:
        settings = config(session)
        rows = settings["rows"]
        rows[0]["name"] = "新版显示名"
        change = preview(session, actor="test", base_version=settings["version"], rows=rows, at=NOW)
        confirm(session, batch_id=UUID(change["batch_id"]), actor="test", at=NOW)
        save_settings(session, actor="test", enabled=False, turn_timeout_seconds=30,
                      settings_version=settings["settings_version"], at=NOW)
    _, text = context.send("/转")
    assert "新版显示名" not in text
    assert context.game().content_version == original_game.content_version
    context.send("/选 2")
    context.send("/继续", 2)
    assert context.game().deadline is None
    context.send("/结束游戏", 4)
    context.send("/色色星盘")
    assert context.game().active_key is None


def test_skipped_content_can_continue_without_choosing_players(context, monkeypatch):
    fixed_draw(monkeypatch, star="N06")
    context.start()
    _, reply = context.send("/转")
    assert "本签略过" in reply
    assert context.game().state == "awaiting_continue"
    context.send("/选 2")
    assert context.turn().selected is None
    context.send("/继续", 4)
    assert context.game().round_number == 2
    context.send("/结束游戏")
    assert context.game().statistics["picks"] == 0
    assert context.game().statistics["spins"] == 1


def test_admin_force_end_is_group_and_game_scoped(context):
    original = context.start()
    second = context.repository.create_group_chat(
        "第二群", "https://www.aikda.com/chat?c=star-other", True, True, False, False, NOW)
    assert not context.repository.force_end_gameplay("star_disk", original.id, NOW, second.id)
    assert context.game().active_key == "global"
    assert context.repository.force_end_gameplay("star_disk", original.id, NOW, PRIMARY_GROUP_CHAT_ID)
    ended = context.game()
    assert ended.finish_reason == "forced" and ended.active_key is None
    assert not context.repository.force_end_gameplay("star_disk", original.id, NOW, PRIMARY_GROUP_CHAT_ID)
    with context.factory() as session:
        notices = list(session.scalars(select(OutboundRecord.text).where(OutboundRecord.inbound_message_id.is_(None))))
    assert sum("后台结束" in text for text in notices) == 1


def test_probabilities_obey_first_circle_legal_sets_and_later_weights():
    class RecordingRandom(Random):
        def __init__(self):
            super().__init__(7)
            self.weights = []

        def choices(self, population, weights=None, *, cum_weights=None, k=1):
            self.weights.append(tuple(weights))
            return super().choices(population, weights, cum_weights=cum_weights, k=k)

    rng = RecordingRandom()
    first = [star_disk_game.draw(n, rng) for _ in range(80) for n in range(1, 5)]
    assert all(star[0] in "NWE" and light in ("BLUE", "YELLOW") for _, star, light in first)
    assert {a for a, _, _ in first} == set(star_disk_game.ASPECTS)
    assert not rng.weights
    later = [star_disk_game.draw(5, rng) for _ in range(200)]
    assert {star[0] for _, star, _ in later} == set("NWES")
    assert {light for _, _, light in later} == set(star_disk_game.LIGHTS)
    assert set(rng.weights) == {(3, 4, 3)}



def test_departure_keeps_seats_rounds_admin_state_and_active_context(context,monkeypatch):
    fixed_draw(monkeypatch,aspect="QINGLONG")
    context.start()
    context.send("/退出",2)
    assert not context.repository.user_has_active_game_context("user-2")
    context.send("/转")
    assert context.turn().light == "BLUE"
    _,invalid=context.send("/选 2 3")
    assert "有效编号" in invalid
    context.send("/选 3 4")
    context.send("/继续")
    assert context.turn(2).actor_seat==3
    admin=context.repository.current_gameplay_admin_summary(NOW)
    assert admin.current_seat==3 and "已离席" in admin.participants[1].display_name
    context.send("/转",3)
    context.send("/选 1 4",3)
    context.send("/继续",3)
    context.send("/转",4)
    context.send("/选 1 3",4)
    context.send("/继续",4)
    assert context.turn(4).actor_seat==1 and context.turn(4).circle==2
    _,reply=context.send("/转")
    assert "星宿【" in reply and "灯色【🔵" in reply


@pytest.mark.parametrize("phase",["awaiting_spin","awaiting_pick","awaiting_continue","paused"])
def test_current_actor_exit_cancels_arrangement_and_can_continue(context,monkeypatch,phase):
    fixed_draw(monkeypatch)
    context.start()
    if phase!="awaiting_spin":
        context.send("/转")
    if phase in {"awaiting_continue","paused"}:
        context.send("/选 2")
    if phase=="paused":
        context.send("/发起惩罚 2")
        for seat in (1,3,4): context.send("/确认惩罚",seat)
    context.send("/退出")
    assert context.game().state=="awaiting_continue"
    context.send("/发起惩罚 3",2)
    context.send("/确认惩罚",4)
    assert not star_disk_game._vote_paused(context.turn())
    # Simulate a fresh service instance reading the same persistent game.
    context.service=CoreService(context.repository,GroupCommandHandler(context.repository))
    context.send("/继续",2)
    assert context.turn(2).actor_seat==2
    assert context.turn(1).cancelled_reason
