from datetime import timedelta
from uuid import UUID

import pytest
from sqlalchemy import create_engine, select

from dzmm_bot.core import star_disk_game
from dzmm_bot.core.schema import Base, OutboundRecord, PRIMARY_GROUP_CHAT_ID
from dzmm_bot.core.star_disk_content import config, confirm, preview
from .test_star_disk_game import GameContext, NOW, fixed_draw


@pytest.fixture
def context():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    ctx = GameContext(engine)
    with ctx.factory.begin() as session:
        current = config(session)
        rows = [{**row, "content": "测试说明"} for row in current["rows"]]
        draft = preview(session, actor="test", base_version=current["version"], rows=rows, at=NOW)
        confirm(session, batch_id=UUID(draft["batch_id"]), actor="test", at=NOW)
    yield ctx
    engine.dispose()


def notices(context):
    with context.factory() as session:
        return list(session.scalars(select(OutboundRecord.text).where(
            OutboundRecord.inbound_message_id.is_(None))))


def test_signup_deadline_is_fixed_and_cancellation_is_automatic_once(context):
    context.send("/色色星盘")
    expected = NOW + timedelta(seconds=300)
    assert context.game().deadline == expected
    context.send("/加入", 2, NOW + timedelta(seconds=60))
    context.send("/色色星盘", 1, NOW + timedelta(seconds=240))
    assert context.game().deadline == expected
    assert star_disk_game.run_star_disk_jobs(context.repository, expected - timedelta(seconds=1)) == 0
    assert context.game().state == "signup"
    assert star_disk_game.run_star_disk_jobs(context.repository, expected) == 1
    ended = context.game()
    assert ended.state == "ended" and ended.active_key is None
    assert ended.started_at is None and ended.round_number == 0
    assert context.repository.active_gameplay_summary("user-1", expected, PRIMARY_GROUP_CHAT_ID).game_type is None
    first = notices(context)
    assert len(first) == 1
    assert star_disk_game.run_star_disk_jobs(context.repository, expected + timedelta(hours=1)) == 0
    assert notices(context) == first


def test_last_signup_before_deadline_starts_game_without_round_deadline(context):
    context.send("/色色星盘")
    context.send("/加入", 2)
    context.send("/加入", 3)
    before = NOW + timedelta(seconds=299)
    context.send("/加入", 4, before)
    context.send("/开始", at=before)
    assert context.game().state == "awaiting_spin"
    assert context.game().deadline is None
    assert star_disk_game.run_star_disk_jobs(context.repository, NOW + timedelta(seconds=300)) == 0


def test_late_signup_cannot_start_expired_game_before_scheduler(context):
    context.send("/色色星盘")
    context.send("/加入", 2)
    context.send("/加入", 3)
    context.send("/加入", 4, NOW + timedelta(seconds=300))
    game = context.game()
    assert game.state == "ended" and game.active_key is None
    assert game.started_at is None and game.round_number == 0


@pytest.mark.parametrize("stage", ["awaiting_spin", "awaiting_pick", "awaiting_continue"])
def test_round_can_stay_in_each_stage_without_time_limit(context, monkeypatch, stage):
    fixed_draw(monkeypatch)
    context.start()
    if stage != "awaiting_spin":
        context.send("/转")
    if stage == "awaiting_continue":
        context.send("/选 2")
    later = NOW + timedelta(hours=24)
    assert star_disk_game.run_star_disk_jobs(context.repository, later) == 0
    _, reply = context.send("/当前游戏", at=later)
    assert context.game().deadline is None
    assert context.game().state == stage
    assert context.turn().timeout_stage is None
    assert notices(context) == []
    assert "秒" not in reply and "/延时" not in reply
    if stage == "awaiting_spin":
        context.send("/转", at=later)
    if stage != "awaiting_continue":
        context.send("/选 2", at=later)
    context.send("/继续", 2, later)
    assert context.game().round_number == 2
    assert context.game().deadline is None
