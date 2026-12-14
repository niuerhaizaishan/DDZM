"""Behavioral coverage for the public table's variable stakes and guarantee."""
from datetime import timedelta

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
    repo.run_blackjack_jobs(NOW + timedelta(seconds=130), table[2].id)
    for seat in range(1, 9):
        assert f"轮到闲家{seat} " in send(table, f"p{seat}", "/当前游戏", 130 + seat * 2)
        send(table, f"p{seat}", "/停牌", 131 + seat * 2)
    assert "流水校验" in send(table, "dealer", "/停牌", 149)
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
        "/边注 闲家1 20：押注闲家获胜", "/加倍：追加底注，只补一张后停牌",
        "/分牌：可追加底注拆分", "/要牌 /停牌：首张后的外围封盘后行动",
    ):
        assert line in text


def test_variable_stakes_guarantee_and_public_hands(table, monkeypatch):
    rig(monkeypatch, ("spades", 10), ("hearts", 8), ("clubs", 7),
        ("diamonds", 2), ("clubs", 6))
    assert "保证金 50" in send(table, "dealer", "/21点 50")
    assert "锁定 20" in send(table, "p1", "/加入 20", 1)
    assert "锁定 30" in send(table, "p2", "/加入 30", 2)
    assert "补充保证金" in send(table, "p3", "/加入 10", 3)
    assert "仅本局庄家" in send(table, "p1", "/补充保证金 100", 4)
    assert "追加保证金 100" in send(table, "dealer", "/补充保证金 100", 5, "topup")
    send(table, "dealer", "/补充保证金 100", 5, "topup")
    assert game(table).guarantee == 150
    assert "外围开放" in send(table, "dealer", "/开始", 10)
    assert "+10" in send(table, "p3", "/外围 闲家1 10", 20)
    table[0].run_blackjack_jobs(NOW + timedelta(seconds=69), table[2].id)
    assert game(table).runtime["phase"] == "predeal"
    table[0].run_blackjack_jobs(NOW + timedelta(seconds=70), table[2].id)
    assert game(table).runtime["phase"] == "betting"
    table[0].run_blackjack_jobs(NOW + timedelta(seconds=129), table[2].id)
    assert game(table).runtime["phase"] == "betting"
    table[0].run_blackjack_jobs(NOW + timedelta(seconds=130), table[2].id)
    assert "闲家1A" not in send(table, "p1", "/当前游戏", 131)
    send(table, "p1", "/要牌", 132)
    assert "分牌 +20" in send(table, "p1", "/分牌", 133)
    assert "闲家1A" in send(table, "p1", "/停牌", 134)
    send(table, "p1", "/停牌", 135)
    result = send(table, "p2", "/停牌", 136)
    assert "【所有闲家牌型】" in result and "闲家1A" in result and "闲家1B" in result and "闲家2" in result
    result = send(table, "dealer", "/停牌", 137)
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
    table[0].run_blackjack_jobs(NOW + timedelta(seconds=123), table[2].id)
    assert game(table).runtime["current"] == 1
    send(table, "p2", "/停牌", 124)
    send(table, "dealer", "/停牌", 125)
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
