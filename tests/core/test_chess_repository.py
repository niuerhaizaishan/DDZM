from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import Base, InboundRecord, OutboundRecord, PRIMARY_GROUP_CHAT_ID, UserRecord


NOW = datetime(2026, 10, 13, 12, tzinfo=ZoneInfo("Asia/Shanghai"))


@pytest.fixture
def chess_repo(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'chess.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory)
    repo.bootstrap_primary_group("https://www.aikda.com/chat?c=chess", NOW)
    for pid in ("creator", "alice", "bob"):
        repo.create_user(pid, pid, NOW, 0)
    inbound_id = uuid4()
    with factory.begin() as session:
        session.add(InboundRecord(id=inbound_id, platform_message_id="chess-start", sender_platform_id="creator", content="/象棋", received_at=NOW, group_chat_id=PRIMARY_GROUP_CHAT_ID, chatroom_id="chess"))
    return repo, factory, inbound_id


def mark_sent(factory, inbound_id):
    with factory.begin() as session:
        session.add(OutboundRecord(inbound_message_id=inbound_id, group_chat_id=PRIMARY_GROUP_CHAT_ID, text="chess link", status="sent"))


def test_parallel_games_and_sent_gate(chess_repo):
    repo, factory, inbound_id = chess_repo
    one = repo.create_chess_game("creator", PRIMARY_GROUP_CHAT_ID, inbound_id, NOW)
    two = repo.create_chess_game("bob", None, None, NOW)
    assert one.id != two.id
    assert one.code.isdigit() and len(one.code) == 4
    assert repo.claim_chess_seat(one.id, "alice", one.code, NOW).status == "not_announced"
    mark_sent(factory, inbound_id)
    assert repo.claim_chess_seat(one.id, "creator", one.code, NOW).status == "same_player"
    assert repo.claim_chess_seat(one.id, "alice", "00000", NOW).status == "invalid_code"
    claimed = repo.claim_chess_seat(one.id, "alice", one.code, NOW)
    assert claimed.status == "claimed"
    assert claimed.game.status == "playing"
    assert claimed.game.red_platform_id in {"creator", "alice"}
    assert claimed.game.black_platform_id in {"creator", "alice"}
    assert repo.claim_chess_seat(one.id, "bob", one.code, NOW).status == "occupied"
    assert repo.claim_chess_seat(two.id, "alice", two.code, NOW + timedelta(minutes=10)).status == "expired"
    assert repo.create_chess_game("nobody", None, None, NOW).creator_platform_id == "nobody"


def test_concurrent_claim_has_one_winner(chess_repo):
    repo, factory, inbound_id = chess_repo
    game = repo.create_chess_game("creator", PRIMARY_GROUP_CHAT_ID, inbound_id, NOW)
    mark_sent(factory, inbound_id)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda pid: repo.claim_chess_seat(game.id, pid, game.code, NOW), ("alice", "bob")))
    assert sorted(result.status for result in results) == ["claimed", "occupied"]
    assert repo.get_chess_game(game.id).version == 1


def test_registered_players_can_chat_while_waiting(chess_repo):
    repo, factory, inbound_id = chess_repo
    game = repo.create_chess_game("creator", PRIMARY_GROUP_CHAT_ID, inbound_id, NOW)
    for pid in ("creator", "bob"):
        message = repo.chess_chat(game.id, pid, "等你来下棋", NOW)
        assert message["text"] == "等你来下棋"
    assert repo.chess_chat(game.id, "nobody", "hello", NOW)["text"] == "hello"


def test_finished_game_stays_in_room_until_both_players_ready(chess_repo):
    repo, factory, inbound_id = chess_repo
    game = repo.create_chess_game("creator", PRIMARY_GROUP_CHAT_ID, inbound_id, NOW)
    mark_sent(factory, inbound_id)
    game = repo.claim_chess_seat(game.id, "alice", game.code, NOW).game
    repo.chess_chat(game.id, "creator", "下一盘继续", NOW)
    game = repo.chess_action(game.id, "creator", "resign", NOW, game.version)

    assert game.status == "finished"
    assert game.position is not None
    game = repo.chess_action(game.id, "creator", "ready", NOW, game.version)
    with pytest.raises(ValueError, match="双方准备"):
        repo.chess_action(game.id, "creator", "start", NOW, game.version)
    game = repo.chess_action(game.id, "alice", "ready", NOW, game.version)
    game = repo.chess_action(game.id, "creator", "start", NOW, game.version)

    assert game.status == "playing"
    assert game.rematch_ready == ()
    assert [message["text"] for message in repo.chess_messages(game.id)] == ["下一盘继续"]


def test_finished_leave_dissolves_table_and_releases_players(chess_repo):
    repo, factory, inbound_id = chess_repo
    game = repo.create_chess_game("creator", PRIMARY_GROUP_CHAT_ID, inbound_id, NOW)
    mark_sent(factory, inbound_id)
    game = repo.claim_chess_seat(game.id, "alice", game.code, NOW).game
    game = repo.chess_action(game.id, "creator", "resign", NOW, game.version)
    assert repo.club_active_room("alice", NOW)["room_id"] == str(game.id)

    game = repo.chess_action(game.id, "creator", "leave", NOW, game.version)

    assert game.status == "cancelled"
    assert repo.club_active_room("alice", NOW) is None
    assert repo.list_chess_rooms(NOW) == []
    assert repo.create_chess_game("alice", now=NOW).status == "waiting"


def test_coin_game_uses_configured_stake_and_locked_rake(chess_repo, monkeypatch):
    repo, factory, _ = chess_repo
    with factory.begin() as session:
        for account in session.scalars(select(UserRecord)).all():
            account.balance = 100
    monkeypatch.setattr(
        repo,
        "get_club_game_economy_settings",
        lambda game: type("Settings", (), {"coin_stakes": (7,), "rake_percent": 25})(),
    )
    with pytest.raises(ValueError, match="7"):
        repo.create_chess_game("creator", now=NOW, room_type="coin", stake=10)

    game = repo.create_chess_game("creator", now=NOW, room_type="coin", stake=7)
    game = repo.claim_chess_seat(game.id, "alice", game.code, NOW).game
    monkeypatch.setattr(
        repo,
        "get_club_game_economy_settings",
        lambda game: type("Settings", (), {"coin_stakes": (7,), "rake_percent": 0})(),
    )
    game = repo.chess_action(game.id, "creator", "resign", NOW, game.version)

    assert sum(game.settlement["gross_payouts"].values()) == 14
    assert sum(game.settlement["payouts"].values()) == 13
    assert game.settlement["rake_percent"] == 25
    assert game.settlement["rake_amount"] == 1


def test_coin_draw_refunds_both_players_without_rake(chess_repo, monkeypatch):
    repo, factory, _ = chess_repo
    with factory.begin() as session:
        for account in session.scalars(select(UserRecord)).all():
            account.balance = 100
    monkeypatch.setattr(
        repo,
        "get_club_game_economy_settings",
        lambda game: type("Settings", (), {"coin_stakes": (10,), "rake_percent": 20})(),
    )
    game = repo.create_chess_game("creator", now=NOW, room_type="coin", stake=10)
    game = repo.claim_chess_seat(game.id, "alice", game.code, NOW).game
    game = repo.chess_action(game.id, "creator", "offer_draw", NOW, game.version)
    game = repo.chess_action(game.id, "alice", "accept_draw", NOW, game.version)

    assert game.settlement["payouts"] == {"red": 10, "black": 10}
    assert game.settlement["gross_payouts"] == {"red": 10, "black": 10}
    assert game.settlement["rake_amount"] == 0
