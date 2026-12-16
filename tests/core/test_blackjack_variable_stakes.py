"""Behavioral coverage for the public table's variable stakes and guarantee."""
from datetime import timedelta

from sqlalchemy import select

from dzmm_bot.core.schema import OutboundRecord

import pytest

from tests.core.test_blackjack_v3 import NOW, balances, conserved, game, rig, send, table, postgres_database


def test_eight_seats_high_seat_side_bets_and_settlement(table, monkeypatch):
    repo = table[0]
    for name in ("p7", "p8", "p9"):
        repo.create_user(name, name, NOW, 5000)
    rig(monkeypatch, *(("spades", rank) for rank in range(2, 11)))
    send(table, "dealer", "/21点 200")
    for seat in range(1, 9):
        assert f"入座闲家{seat}" in send(table, f"p{seat}", "/加入 10", seat)
    before = balances(table)
    assert "最多8位" in send(table, "p9", "/加入 10", 9)
    assert balances(table) == before
    assert len(game(table).runtime["seats"]) == 8
    send(table, "dealer", "/开始", 10)
    for seat in range(6, 9):
        assert f"闲家{seat} +1" in send(table, "p9", f"/外围 闲家{seat} 1", seat + 10)
    assert "1～8" in send(table, "p9", "/边注 闲家9 1", 19)
    repo.run_blackjack_jobs(NOW + timedelta(seconds=70), table[2].id)
    for seat in range(1, 9):
        assert f"轮到闲家{seat} " in send(table, f"p{seat}", "/当前游戏", 70 + seat * 2)
        send(table, f"p{seat}", "/停牌", 71 + seat * 2)
    assert "流水校验" in send(table, "dealer", "/停牌", 89)
    conserved(table)


@pytest.mark.parametrize("remaining", [0, 30])
def test_join_shortfall_never_reserves_or_debits_and_can_retry_after_topup(table, remaining):
    send(table, "dealer", f"/21点 {20 + remaining}")
    send(table, "p1", "/加入 20", 1)
    before = balances(table)
    runtime = game(table).runtime
    text = send(table, "p2", "/加入 50", 2)
    assert "本次未加入，不占座" in text and "未扣款" in text
    assert f"/补充保证金 {50 - remaining}" in text
    if remaining:
        assert "/加入 30 或更低金额" in text
    else:
        assert "当前无剩余承保额度" in text
        assert "/加入 0" not in text
    assert balances(table) == before
    assert game(table).runtime == runtime
    assert "追加保证金" in send(table, "dealer", f"/补充保证金 {50 - remaining}", 3)
    assert len(game(table).runtime["seats"]) == 1
    assert balances(table)["p2"] == before["p2"]
    assert "入座闲家2，锁定 50" in send(table, "p2", "/加入 50", 4, "retry-join")
    send(table, "p2", "/加入 50", 4, "retry-join")
    assert balances(table)["p2"] == before["p2"] - 50
    assert len(game(table).runtime["seats"]) == 2
    send(table, "dealer", "/退出", 5)
    assert all(value == 5000 for value in balances(table).values())
    conserved(table)


def test_join_can_lower_stake_to_remaining_capacity(table):
    send(table, "dealer", "/21点 50")
    send(table, "p1", "/加入 20", 1)
    before = balances(table)
    assert "/加入 30 或更低金额" in send(table, "p2", "/加入 50", 2)
    assert balances(table) == before
    assert "入座闲家2，锁定 30" in send(table, "p2", "/加入 30", 3)
    assert balances(table)["p2"] == before["p2"] - 30
    assert game(table).guarantee == 50
    send(table, "dealer", "/退出", 4)
    conserved(table)


def test_saved_seat_limit_is_preserved_and_open_games_keep_their_snapshot(table):
    repo = table[0]
    settings = repo.get_blackjack_settings()
    assert settings["maximum_players"] == 8
    repo.set_blackjack_settings({**settings, "maximum_players": 5})
    assert repo.get_blackjack_settings()["maximum_players"] == 5
    send(table, "dealer", "/21点 200")
    repo.set_blackjack_settings({**settings, "maximum_players": 8})
    for seat in range(1, 6):
        assert "入座" in send(table, f"p{seat}", "/加入 10", seat)
    before = balances(table)
    assert "最多5位" in send(table, "p6", "/加入 10", 6)
    assert game(table).runtime["rules"]["maximum_players"] == 5
    assert balances(table) == before
    send(table, "dealer", "/退出", 7)
    conserved(table)
    send(table, "dealer", "/21点 200", 8)
    assert game(table).runtime["rules"]["maximum_players"] == 8


def test_help_uses_requested_guide(table):
    text = send(table, "p1", "/帮助 21点")
    for line in (
        "【真人坐庄 21 点】", "/21点 保证金：开桌坐庄", "/加入 金额：报名锁底注",
        "/边注 闲家1 20：首张明牌后押注闲家获胜", "/加倍：追加底注，只补一张后停牌",
        "/分牌：可追加底注拆分", "/要牌 /停牌：首张明牌后的外围封盘后行动",
    ):
        assert line in text


def test_variable_stakes_guarantee_and_public_hands(table, monkeypatch):
    rig(monkeypatch, ("spades", 10), ("hearts", 8), ("clubs", 7),
        ("diamonds", 2), ("clubs", 6))
    assert "保证金 50" in send(table, "dealer", "/21点 50")
    joined = send(table, "p1", "/加入 20", 1)
    assert "锁定 20" in joined and "剩余承保额度 30" in joined
    joined = send(table, "p2", "/加入 30", 2)
    assert "锁定 30" in joined and "剩余承保额度 0" in joined
    before = balances(table)
    assert "尚未开放" in send(table, "p4", "/边注 闲家1 10", 3)
    assert balances(table) == before
    assert "补充保证金" in send(table, "p3", "/加入 10", 3)
    assert "仅本局庄家" in send(table, "p1", "/补充保证金 100", 4)
    assert "追加保证金 100" in send(table, "dealer", "/补充保证金 100", 5, "topup")
    send(table, "dealer", "/补充保证金 100", 5, "topup")
    assert game(table).guarantee == 150
    opened = send(table, "dealer", "/开始", 10, "start-once")
    assert "首张明牌" in opened and "外围开放" in opened
    assert game(table).runtime["phase"] == "betting"
    first_cards = game(table).runtime["hands"][0]["cards"]
    assert len(first_cards) == 1 and len(game(table).deck) == 49
    assert game(table).deadline == NOW + timedelta(seconds=70)
    send(table, "dealer", "/开始", 10, "start-once")
    assert "仅庄家可在报名时" in send(table, "dealer", "/开始", 11)
    assert "下注中" in send(table, "p1", "/要牌", 12)
    assert game(table).runtime["hands"][0]["cards"] == first_cards
    assert "+10" in send(table, "p3", "/外围 闲家1 10", 20)
    repo = table[0]
    repo.run_blackjack_jobs(NOW + timedelta(seconds=60), table[2].id)
    repo.run_blackjack_jobs(NOW + timedelta(seconds=61), table[2].id)
    assert game(table).runtime["phase"] == "betting"
    assert len(game(table).dealer_cards) == 1
    assert "+10" in send(table, "p3", "/外围 闲家1 10", 69)
    before = balances(table)
    # This command reaches the deadline before the scheduler does.
    assert "已封盘" in send(table, "p3", "/外围 闲家1 10", 70, "deadline-bet")
    send(table, "p3", "/外围 闲家1 10", 70, "deadline-bet")
    repo.run_blackjack_jobs(NOW + timedelta(seconds=70), table[2].id)
    assert "已封盘" in send(table, "p3", "/边注 闲家1 10", 71)
    assert balances(table) == before
    dealt = game(table)
    assert dealt.runtime["phase"] == "players" and dealt.current_seat == 1
    assert dealt.deadline == NOW + timedelta(seconds=190)
    assert len(dealt.deck) == 49 and len(dealt.dealer_cards) == 1
    assert all(len(hand["cards"]) == 1 for hand in dealt.runtime["hands"])
    assert len(dealt.runtime["bets"]) == 2
    with table[1]() as session:
        texts = list(session.scalars(select(OutboundRecord.text)))
    assert sum(text.startswith("【外围最后10秒】") for text in texts) == 1
    assert sum(text.startswith("【21点·首张明牌】") for text in texts) == 1
    assert "闲家1A" not in send(table, "p1", "/当前游戏", 71)
    send(table, "p1", "/要牌", 72)
    split = send(table, "p1", "/分牌", 73)
    assert "分牌 +20，已分 1/2 次" in split
    assert "闲家1A：牌型：" in split and "\n\n闲家1B：牌型：" in split
    assert "闲家1A" in send(table, "p1", "/停牌", 74)
    send(table, "p1", "/停牌", 75)
    result = send(table, "p2", "/停牌", 76)
    assert "【所有闲家牌型】" in result and "闲家1A" in result and "闲家1B" in result and "闲家2" in result
    result = send(table, "dealer", "/停牌", 77)
    assert "金额单位：" not in result and "流水校验" in result
    conserved(table)


def test_variable_join_refund_and_void_restores_topup(table):
    before = balances(table)
    send(table, "dealer", "/21点 50")
    send(table, "p1", "/加入 15", 1)
    assert "退回 15" in send(table, "p1", "/退出", 2)
    send(table, "dealer", "/补充保证金 30", 3)
    assert "作废" in send(table, "dealer", "/退出", 4)
    assert balances(table) == before
    conserved(table)


def test_dealer_quits_distributes_guarantee_and_refunds_bets(table):
    send(table, "dealer", "/21点 101")
    send(table, "p1", "/加入 20", 1)
    send(table, "p2", "/加入 30", 2)
    send(table, "dealer", "/开始", 3)
    send(table, "p3", "/外围 闲家1 10", 4)
    result = send(table, "dealer", "/退出", 5, "dealer-leaves")
    assert "保证金按有效下注比例分配" in result
    g = game(table)
    assert sorted(g.runtime["dealer_forfeit_shares"].values()) == [16, 34, 51]
    assert balances(table)["dealer"] == 4899
    before = balances(table)
    send(table, "dealer", "/退出", 6, "dealer-leaves")
    assert balances(table) == before
    conserved(table)


def test_player_quits_forfeits_hand_and_following_side_bet(table, monkeypatch):
    rig(monkeypatch, ("spades", 10), ("hearts", 8), ("clubs", 7))
    send(table, "dealer", "/21点 200")
    send(table, "p1", "/加入 20", 1)
    send(table, "p2", "/加入 30", 2)
    send(table, "dealer", "/开始", 3)
    send(table, "p3", "/边注 闲家1 10", 4)
    assert "判负" in send(table, "p1", "/退出", 5)
    table[0].run_blackjack_jobs(NOW + timedelta(seconds=63), table[2].id)
    assert game(table).runtime["current"] == 1
    send(table, "p2", "/停牌", 64)
    send(table, "dealer", "/停牌", 65)
    g = game(table)
    assert g.runtime["hands"][0]["result"] == "loss"
    assert g.runtime["bets"][0]["result"] == "loss"
    conserved(table)


def test_dealer_quits_after_every_player_forfeits(table):
    send(table, "dealer", "/21点 101")
    send(table, "p1", "/加入 20", 1)
    send(table, "dealer", "/开始", 2)
    send(table, "p2", "/外围 闲家1 10", 3)
    send(table, "p1", "/退出", 4)
    result = send(table, "dealer", "/退出", 5)
    assert "流水校验" in result
    assert balances(table)["dealer"] == 5027
    assert game(table).runtime["bets"][0]["result"] == "loss"
    conserved(table)



def test_split_and_double_remain_visible_until_two_splits_are_used(table, monkeypatch):
    rig(monkeypatch, ("spades", 5), ("hearts", 5), ("diamonds", 5),
        ("clubs", 5), ("hearts", 6), ("hearts", 12))
    send(table, "dealer", "/21点 20")
    send(table, "p1", "/加入 20", 1)
    send(table, "dealer", "/开始", 2)
    table[0].run_blackjack_jobs(NOW + timedelta(seconds=62), table[2].id)
    reply = send(table, "p1", "/要牌", 63)
    assert reply.count("牌型：") == 1 and "轮到闲家" not in reply
    assert "\n\n操作：\n/要牌 /停牌 /加倍 /分牌，截止" in reply
    current = send(table, "p1", "/当前游戏", 64)
    assert "/加倍 /分牌" in current
    before = balances(table)
    for at, action in enumerate(("/分牌", "/加倍"), 65):
        reply = send(table, "p1", action, at)
        assert "未扣款" in reply and "/补充保证金" in reply
    assert balances(table) == before
    assert len(game(table).runtime["hands"]) == 1
    send(table, "dealer", "/补充保证金 40", 67)
    assert "已分 1/2 次" in send(table, "p1", "/分牌", 68)
    send(table, "p1", "/要牌", 69)
    assert "已分 2/2 次" in send(table, "p1", "/分牌", 70)
    reply = send(table, "p1", "/要牌", 71)
    assert "/加倍" in reply and "/分牌" not in reply
    before = balances(table)
    assert "已分牌2次" in send(table, "p1", "/分牌", 72)
    assert balances(table) == before
    assert len(game(table).runtime["hands"]) == 3
    for at in (73, 74, 75):
        send(table, "p1", "/停牌", at)
    reply = send(table, "dealer", "/要牌", 76)
    assert reply.count("牌型：") == 1 and "轮到庄家" not in reply
    assert "\n\n操作：\n/要牌 /停牌，截止" in reply
    send(table, "dealer", "/停牌", 77)
    conserved(table)
