"""Exercise the real brawl migration chain with representative legacy tables."""
from contextlib import contextmanager
from datetime import date, timedelta
import importlib.util
import os
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

ROOT = Path(__file__).resolve().parents[2]
PREVIOUS_REVISION = "20261124_117_referral_rounds"
REVISION = "20261202_118_texas_brawl"
PACE_REVISION = "20261202_119_texas_brawl_pace"
V3_REVISION = "20261205_120_texas_brawl_deathmatch"
MIGRATION = ROOT / "migrations/versions/20261202_118_texas_brawl.py"
POSTGRES_URL = os.environ.get("MISTREALM_TEST_DATABASE_URL")


def _module():
    spec = importlib.util.spec_from_file_location("brawl_migration", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _legacy_database(url):
    engine = sa.create_engine(url)
    meta = sa.MetaData()
    settings = sa.Table("texas_holdem_settings", meta, sa.Column("id", sa.Integer, primary_key=True))
    games = sa.Table("texas_holdem_games", meta, sa.Column("id", sa.Uuid, primary_key=True),
                     sa.Column("active_key", sa.String(16)))
    players = sa.Table("texas_holdem_players", meta, sa.Column("id", sa.Uuid, primary_key=True),
                       sa.Column("game_id", sa.Uuid, sa.ForeignKey(games.c.id)))
    actions = sa.Table("texas_holdem_actions", meta, sa.Column("id", sa.Uuid, primary_key=True))
    pots = sa.Table("texas_holdem_pots", meta, sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("game_id", sa.Uuid, sa.ForeignKey(games.c.id)), sa.Column("pot_number", sa.Integer),
        sa.Column("amount", sa.Integer), sa.UniqueConstraint("game_id", "pot_number"))
    daily = sa.Table("texas_holdem_daily_starts", meta, sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("user_id", sa.Uuid), sa.Column("play_date", sa.Date), sa.Column("count", sa.Integer),
        sa.UniqueConstraint("user_id", "play_date"))
    meta.create_all(engine)
    game_id, user_id = uuid4(), uuid4()
    with engine.begin() as conn:
        conn.execute(settings.insert().values(id=1))
        conn.execute(games.insert().values(id=game_id))
        conn.execute(players.insert().values(id=uuid4(), game_id=game_id))
        conn.execute(actions.insert().values(id=uuid4()))
        conn.execute(pots.insert().values(id=uuid4(), game_id=game_id, pot_number=1, amount=30))
        conn.execute(daily.insert().values(id=uuid4(), user_id=user_id, play_date=date(2026, 12, 2), count=1))
    return engine, game_id, user_id


def _check_pace_migration(engine, config):
    with engine.begin() as conn:
        conn.execute(sa.text("INSERT INTO texas_holdem_settings (id, brawl_blind_increase_hands) VALUES (2, 7)"))
    command.upgrade(config, PACE_REVISION)
    with engine.begin() as conn:
        assert conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one() == PACE_REVISION
        conn.execute(sa.text("INSERT INTO texas_holdem_settings (id) VALUES (3)"))
        assert conn.execute(sa.text("SELECT brawl_blind_increase_hands FROM texas_holdem_settings ORDER BY id")).scalars().all() == [2, 7, 2]
        assert conn.execute(sa.text("SELECT brawl_blind_increase_hands_snapshot FROM texas_holdem_games")).scalar_one() == 5
        conn.execute(sa.text("INSERT INTO texas_holdem_games (id) VALUES (:id)"), {"id": uuid4().hex})
        assert conn.execute(sa.text("SELECT brawl_blind_increase_hands_snapshot FROM texas_holdem_games ORDER BY 1")).scalars().all() == [2, 5]
    _check_v3_migration(engine, config)
    command.downgrade(config, REVISION)
    with engine.begin() as conn:
        assert conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one() == REVISION
        conn.execute(sa.text("INSERT INTO texas_holdem_settings (id) VALUES (4)"))
        assert conn.execute(sa.text("SELECT brawl_blind_increase_hands FROM texas_holdem_settings ORDER BY id")).scalars().all() == [2, 7, 2, 5]


def test_brawl_migration_round_trip_defaults_history_uniques_and_checks(tmp_path, monkeypatch):
    url = f"sqlite+pysqlite:///{tmp_path / 'brawl.db'}"
    engine, game_id, user_id = _legacy_database(url)
    monkeypatch.setenv("DZMM_DATABASE_URL", url)
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    command.stamp(config, PREVIOUS_REVISION)
    assert ScriptDirectory.from_config(config).get_heads() == ["20261210_125_blackjack_multi_hand"]
    command.upgrade(config, REVISION)
    with engine.connect() as conn:
        assert conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one() == REVISION
    with engine.connect() as conn:
        assert conn.execute(sa.text("SELECT brawl_minimum_buy_in,brawl_maximum_buy_in,brawl_daily_start_limit,brawl_blind_increase_hands FROM texas_holdem_settings")).one() == (50, 200, 1, 5)
        assert conn.execute(sa.text("SELECT mode,hand_number,forfeit_pool,brawl_blind_increase_hands_snapshot,hand_seats FROM texas_holdem_games")).one() == ("cash", 1, 0, 5, None)
        assert conn.execute(sa.text("SELECT exit_refund_amount,exit_penalty_amount,eliminated_hand,finish_rank FROM texas_holdem_players")).one() == (0, 0, None, None)
        assert conn.execute(sa.text("SELECT hand_number FROM texas_holdem_actions")).scalar_one() == 1
        assert conn.execute(sa.text("SELECT hand_number FROM texas_holdem_pots")).scalar_one() == 1
        assert conn.execute(sa.text("SELECT mode FROM texas_holdem_daily_starts")).scalar_one() == "cash"
    for table, cols in [("texas_holdem_pots", {"game_id", "hand_number", "pot_number"}),
                        ("texas_holdem_daily_starts", {"user_id", "play_date", "mode"})]:
        assert any(set(u["column_names"]) == cols for u in sa.inspect(engine).get_unique_constraints(table))
    rejects = [
        ("texas_holdem_settings", "brawl_minimum_buy_in=0"),
        ("texas_holdem_settings", "brawl_maximum_buy_in=49"),
        ("texas_holdem_settings", "brawl_daily_start_limit=101"),
        ("texas_holdem_settings", "brawl_blind_increase_hands=0"),
        ("texas_holdem_games", "mode='invalid'"),
        ("texas_holdem_games", "hand_number=0"),
        ("texas_holdem_games", "forfeit_pool=-1"),
        ("texas_holdem_games", "brawl_blind_increase_hands_snapshot=101"),
        ("texas_holdem_players", "exit_refund_amount=-1"),
        ("texas_holdem_players", "exit_penalty_amount=-1"),
        ("texas_holdem_players", "eliminated_hand=0"),
        ("texas_holdem_players", "finish_rank=0"),
        ("texas_holdem_actions", "hand_number=0"),
        ("texas_holdem_pots", "hand_number=0"),
        ("texas_holdem_daily_starts", "mode='invalid'"),
    ]
    for table, assignment in rejects:
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(sa.text(f"UPDATE {table} SET {assignment}"))
    with engine.begin() as conn:
        conn.execute(sa.text("INSERT INTO texas_holdem_pots(id,game_id,pot_number,hand_number,amount) VALUES (:id,:game,1,2,40)"), {"id": uuid4().hex, "game": game_id.hex})
        conn.execute(sa.text("INSERT INTO texas_holdem_daily_starts(id,user_id,play_date,mode,count) VALUES (:id,:user,'2026-12-02','brawl',2)"), {"id": uuid4().hex, "user": user_id.hex})
    for sql in ["INSERT INTO texas_holdem_pots(id,game_id,pot_number,hand_number) SELECT 'duplicate',game_id,1,2 FROM texas_holdem_pots LIMIT 1",
                "INSERT INTO texas_holdem_daily_starts(id,user_id,play_date,mode) SELECT 'duplicate',user_id,play_date,'brawl' FROM texas_holdem_daily_starts LIMIT 1"]:
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(sa.text(sql))
    command.downgrade(config, PREVIOUS_REVISION)
    with engine.connect() as conn:
        assert conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one() == PREVIOUS_REVISION
    with engine.connect() as conn:
        assert conn.execute(sa.text("SELECT count FROM texas_holdem_daily_starts")).scalar_one() == 3
        assert conn.execute(sa.text("SELECT pot_number,amount FROM texas_holdem_pots ORDER BY pot_number")).all() == [(1, 30), (2, 40)]
    for table, additions in _module().COLUMNS.items():
        assert not {entry[0] for entry in additions} & {col["name"] for col in sa.inspect(engine).get_columns(table)}
    command.upgrade(config, REVISION)
    with engine.connect() as conn:
        assert conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one() == REVISION
    _check_pace_migration(engine, config)
    engine.dispose()


def test_brawl_migration_postgresql_discovers_external_constraint_names(monkeypatch):
    migration = _module()
    for table, (old_cols, new_cols, _) in migration.UNIQUES.items():
        for upgrading, source in [(True, old_cols), (False, new_cols)]:
            calls = []
            class Batch:
                def __getattr__(self, name):
                    return lambda *args, **kwargs: calls.append((name, args))
            class Operations:
                def get_bind(self):
                    return type("Bind", (), {"dialect": type("Dialect", (), {"name": "postgresql"})()})()
                @contextmanager
                def batch_alter_table(self, *args, **kwargs):
                    yield Batch()
            class Inspector:
                def get_unique_constraints(self, name):
                    return [{"name": "externally_renamed_constraint", "column_names": source},
                            {"name": "unrelated", "column_names": ["id"]}]
            monkeypatch.setattr(migration, "op", Operations())
            monkeypatch.setattr(migration.sa, "inspect", lambda bind: Inspector())
            migration._alter(table, upgrading=upgrading)
            assert ("drop_constraint", ("externally_renamed_constraint",)) in calls
            assert ("drop_constraint", ("unrelated",)) not in calls


def test_brawl_repository_has_required_parent_and_single_head():
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    scripts = ScriptDirectory.from_config(config)
    assert scripts.get_heads() == ["20261210_125_blackjack_multi_hand"]
    assert scripts.get_revision(V3_REVISION).down_revision == PACE_REVISION
    assert scripts.get_revision(PACE_REVISION).down_revision == REVISION
    assert scripts.get_revision(REVISION).down_revision == PREVIOUS_REVISION
    assert scripts.get_revision(PREVIOUS_REVISION) is not None


@pytest.mark.skipif(not POSTGRES_URL, reason="requires disposable PostgreSQL MISTREALM_TEST_DATABASE_URL")
def test_brawl_real_postgresql_migration_round_trip(monkeypatch):
    # Keep this test's tables and Alembic version in a fresh private schema.
    root_engine = sa.create_engine(POSTGRES_URL)
    assert root_engine.dialect.name == "postgresql"
    schema = "texas_brawl_" + uuid4().hex
    with root_engine.begin() as conn:
        conn.execute(sa.text(f'CREATE SCHEMA "{schema}"'))
    url = sa.engine.make_url(POSTGRES_URL)
    options = url.query.get("options", "")
    url = url.update_query_dict({"options": f"{options} -csearch_path={schema}".strip()})
    engine = None
    try:
        engine, game_id, user_id = _legacy_database(url)
        monkeypatch.setenv("DZMM_DATABASE_URL", url.render_as_string(hide_password=False))
        config = Config(str(ROOT / "alembic.ini"))
        config.set_main_option("script_location", str(ROOT / "migrations"))
        command.stamp(config, PREVIOUS_REVISION)
        # Exercise discovery even when PostgreSQL's generated name is replaced.
        for table, (_, _, new_name) in _module().UNIQUES.items():
            unique = sa.inspect(engine).get_unique_constraints(table)[0]
            quoted = engine.dialect.identifier_preparer.quote(unique["name"])
            with engine.begin() as conn:
                conn.execute(sa.text(f'ALTER TABLE {table} RENAME CONSTRAINT {quoted} TO "external_{new_name}"'))
        command.upgrade(config, REVISION)
        with engine.begin() as conn:
            assert conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one() == REVISION
            assert conn.execute(sa.text("SELECT mode,hand_number,forfeit_pool FROM texas_holdem_games")).one() == ("cash", 1, 0)
            assert conn.execute(sa.text("SELECT brawl_minimum_buy_in,brawl_maximum_buy_in,brawl_daily_start_limit,brawl_blind_increase_hands FROM texas_holdem_settings")).one() == (50, 200, 1, 5)
            assert conn.execute(sa.text("SELECT exit_refund_amount,exit_penalty_amount FROM texas_holdem_players")).one() == (0, 0)
            meta = sa.MetaData()
            pots = sa.Table("texas_holdem_pots", meta, autoload_with=conn)
            daily = sa.Table("texas_holdem_daily_starts", meta, autoload_with=conn)
            conn.execute(pots.insert().values(id=uuid4(), game_id=game_id, pot_number=1, hand_number=2, amount=40))
            conn.execute(daily.insert().values(id=uuid4(), user_id=user_id, play_date=date(2026, 12, 2), mode="brawl", count=2))
        for table, (_, _, name) in _module().UNIQUES.items():
            with engine.begin() as conn:
                conn.execute(sa.text(f'ALTER TABLE {table} RENAME CONSTRAINT "{name}" TO "renamed_{name}"'))
        command.downgrade(config, PREVIOUS_REVISION)
        with engine.connect() as conn:
            assert conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one() == PREVIOUS_REVISION
            assert conn.execute(sa.text("SELECT count FROM texas_holdem_daily_starts")).scalar_one() == 3
            assert conn.execute(sa.text("SELECT pot_number,amount FROM texas_holdem_pots ORDER BY pot_number")).all() == [(1, 30), (2, 40)]
        for table, additions in _module().COLUMNS.items():
            assert not {entry[0] for entry in additions} & {col["name"] for col in sa.inspect(engine).get_columns(table)}
        command.upgrade(config, REVISION)
        _check_pace_migration(engine, config)
        command.downgrade(config, PREVIOUS_REVISION)
        _check_full_v3_round_trip(engine, config)
    finally:
        if engine is not None:
            engine.dispose()
        with root_engine.begin() as conn:
            conn.execute(sa.text(f'DROP SCHEMA "{schema}" CASCADE'))
        root_engine.dispose()


def _check_v3_migration(engine, config):
    with engine.begin() as conn:
        conn.execute(sa.text("UPDATE texas_holdem_games SET mode='brawl', active_key='global'"))
    with pytest.raises(RuntimeError, match="Finish active Texas brawls"):
        command.upgrade(config, V3_REVISION)
    with engine.begin() as conn:
        conn.execute(sa.text("UPDATE texas_holdem_games SET mode='cash', active_key=NULL"))
    command.upgrade(config, V3_REVISION)
    if engine.dialect.name == "postgresql":
        version = next(c for c in sa.inspect(engine).get_columns("alembic_version") if c["name"] == "version_num")
        assert version["type"].length >= len(V3_REVISION)
    with engine.connect() as conn:
        assert conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one() == V3_REVISION
        assert conn.execute(sa.text("SELECT deathmatch_daily_start_limit,brawl_max_hands,brawl_small_blind_percent,brawl_big_blind_percent,brawl_action_timeout_seconds,brawl_timeout_kick_threshold,brawl_exit_penalty_percent FROM texas_holdem_settings ORDER BY id LIMIT 1")).one() == (1,20,5,10,60,3,50)
        assert conn.execute(sa.text("SELECT brawl_max_hands_snapshot,brawl_small_blind_percent_snapshot,brawl_big_blind_percent_snapshot,brawl_action_timeout_seconds_snapshot,brawl_timeout_kick_threshold_snapshot,brawl_exit_penalty_percent_snapshot FROM texas_holdem_games LIMIT 1")).one() == (20,5,10,60,3,50)
        assert conn.execute(sa.text("SELECT consecutive_timeouts,exit_extra_charge_amount FROM texas_holdem_players LIMIT 1")).one() == (0,0)
        assert set(conn.execute(sa.text("SELECT mode FROM texas_holdem_games")).scalars()) == {"cash"}
    violations = {
        "texas_holdem_settings": ["deathmatch_daily_start_limit=0", "deathmatch_daily_start_limit=101", "brawl_max_hands=-1", "brawl_max_hands=101", "brawl_small_blind_percent=0", "brawl_small_blind_percent=100", "brawl_big_blind_percent=brawl_small_blind_percent", "brawl_big_blind_percent=0", "brawl_big_blind_percent=101", "brawl_action_timeout_seconds=9", "brawl_action_timeout_seconds=3601", "brawl_timeout_kick_threshold=-1", "brawl_timeout_kick_threshold=11", "brawl_exit_penalty_percent=-1", "brawl_exit_penalty_percent=101"],
        "texas_holdem_games": ["mode='bad'", "brawl_max_hands_snapshot=-1", "brawl_max_hands_snapshot=101", "brawl_small_blind_percent_snapshot=0", "brawl_small_blind_percent_snapshot=100", "brawl_big_blind_percent_snapshot=brawl_small_blind_percent_snapshot", "brawl_big_blind_percent_snapshot=0", "brawl_big_blind_percent_snapshot=101", "brawl_action_timeout_seconds_snapshot=9", "brawl_action_timeout_seconds_snapshot=3601", "brawl_timeout_kick_threshold_snapshot=-1", "brawl_timeout_kick_threshold_snapshot=11", "brawl_exit_penalty_percent_snapshot=-1", "brawl_exit_penalty_percent_snapshot=101"],
        "texas_holdem_players": ["consecutive_timeouts=-1", "exit_extra_charge_amount=-1"],
        "texas_holdem_daily_starts": ["mode='bad'"],
    }
    for table, assignments in violations.items():
        for assignment in assignments:
            with pytest.raises(IntegrityError), engine.begin() as conn:
                conn.execute(sa.text(f"UPDATE {table} SET {assignment}"))
    with engine.begin() as conn:
        conn.execute(sa.text("UPDATE texas_holdem_settings SET brawl_max_hands=0,brawl_timeout_kick_threshold=0,brawl_exit_penalty_percent=0,brawl_small_blind_percent=99,brawl_big_blind_percent=100"))
        conn.execute(sa.text("UPDATE texas_holdem_games SET mode='deathmatch',brawl_small_blind_percent_snapshot=99,brawl_big_blind_percent_snapshot=100"))
        daily = sa.Table("texas_holdem_daily_starts", sa.MetaData(), autoload_with=conn)
        row = conn.execute(sa.select(daily)).mappings().first()
        merge_date = row["play_date"] + timedelta(days=1)
        solo_date = row["play_date"] + timedelta(days=2)
        for mode, play_date, count in [("brawl", merge_date, 2), ("deathmatch", merge_date, 4),
                                       ("deathmatch", solo_date, 3)]:
            conn.execute(daily.insert().values(
                id=uuid4() if engine.dialect.name == "postgresql" else uuid4().hex,
                user_id=row["user_id"], play_date=play_date, mode=mode, count=count))
        before = conn.execute(sa.select(sa.func.sum(daily.c.count))).scalar_one()
        conn.execute(sa.text("UPDATE texas_holdem_players SET exit_extra_charge_amount=30"))
    with pytest.raises(RuntimeError, match="recorded wallet penalties"):
        command.downgrade(config, PACE_REVISION)
    with engine.begin() as conn:
        conn.execute(sa.text("UPDATE texas_holdem_players SET exit_extra_charge_amount=0"))
    command.downgrade(config, PACE_REVISION)
    with engine.connect() as conn:
        assert set(conn.execute(sa.text("SELECT mode FROM texas_holdem_games")).scalars()) == {"brawl"}
        assert conn.execute(sa.text("SELECT sum(count) FROM texas_holdem_daily_starts")).scalar_one() == before
        assert not conn.execute(sa.text("SELECT id FROM texas_holdem_daily_starts WHERE mode='deathmatch'")).all()
        # Existing brawl quota is merged, while a standalone deathmatch becomes brawl.
        for play_date, count in [(merge_date, 6), (solo_date, 3)]:
            assert conn.execute(sa.select(daily.c.mode, daily.c.count).where(
                daily.c.user_id == row["user_id"], daily.c.play_date == play_date)).all() == [("brawl", count)]
    with engine.begin() as conn:
        conn.execute(daily.delete().where(daily.c.user_id == row["user_id"],
                                          daily.c.play_date.in_((merge_date, solo_date))))


def test_v3_postgresql_discovers_mode_constraint_names(monkeypatch):
    spec = importlib.util.spec_from_file_location("v3", ROOT / "migrations/versions/20261205_120_texas_brawl_deathmatch.py")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    calls = []
    class Batch:
        def __getattr__(self, name):
            return lambda *args, **kwargs: calls.append((name, args))
    class Operations:
        def get_bind(self):
            return type("Bind", (), {"dialect": type("Dialect", (), {"name": "postgresql"})()})()
        @contextmanager
        def batch_alter_table(self, *args, **kwargs):
            yield Batch()
    class Inspector:
        def get_check_constraints(self, table):
            return [{"name": "external_mode", "sqltext": "((mode)::text = ANY (ARRAY['cash'::text, 'brawl'::text]))"},
                    {"name": "unrelated", "sqltext": "hand_number > 0"}]
    monkeypatch.setattr(migration, "op", Operations())
    monkeypatch.setattr(migration.sa, "inspect", lambda bind: Inspector())
    for table in ("texas_holdem_games", "texas_holdem_daily_starts"):
        for upgrading in (True, False):
            calls.clear()
            migration._alter(table, upgrading=upgrading)
            assert ("drop_constraint", ("external_mode",)) in calls
            assert ("drop_constraint", ("unrelated",)) not in calls


def test_v3_widens_postgresql_alembic_revision_before_version_update(monkeypatch):
    spec=importlib.util.spec_from_file_location("v3", ROOT / "migrations/versions/20261205_120_texas_brawl_deathmatch.py")
    migration=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    calls=[]
    class Operations:
        def get_bind(self):
            return type("Bind",(),{"dialect":type("Dialect",(),{"name":"postgresql"})(),
                                   "execute": lambda self, statement: type("Result", (), {"first": lambda self: None})()})()
        def alter_column(self,*args,**kwargs):
            assert args == ("alembic_version","version_num")
            assert kwargs["type_"].length == 64
            calls.append("widen")
    class Inspector:
        def get_columns(self,table):
            assert table == "alembic_version"
            return [{"name":"version_num","type":sa.String(32)}]
    monkeypatch.setattr(migration,"op",Operations())
    monkeypatch.setattr(migration.sa,"inspect",lambda bind:Inspector())
    monkeypatch.setattr(migration,"_alter",lambda *args,**kwargs:calls.append("table"))
    migration.upgrade()
    assert calls == ["widen"] + ["table"]*len(migration.COLUMNS)


def _check_full_v3_round_trip(engine, config):
    with engine.connect() as conn:
        assert conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one() == PREVIOUS_REVISION
        quota = conn.execute(sa.text("SELECT sum(count) FROM texas_holdem_daily_starts")).scalar_one()
        pots = conn.execute(sa.text("SELECT pot_number,amount FROM texas_holdem_pots ORDER BY pot_number")).all()
    command.upgrade(config, V3_REVISION)
    with engine.begin() as conn:
        assert conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one() == V3_REVISION
        assert set(conn.execute(sa.text("SELECT mode FROM texas_holdem_games")).scalars()) == {"cash"}
        assert set(conn.execute(sa.text("SELECT brawl_max_hands_snapshot FROM texas_holdem_games")).scalars()) == {20}
        conn.execute(sa.text("UPDATE texas_holdem_games SET mode='deathmatch',brawl_small_blind_percent_snapshot=99,brawl_big_blind_percent_snapshot=100"))
        conn.execute(sa.text("UPDATE texas_holdem_daily_starts SET mode='deathmatch'"))
    command.downgrade(config, PREVIOUS_REVISION)
    with engine.connect() as conn:
        assert conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one() == PREVIOUS_REVISION
        assert conn.execute(sa.text("SELECT sum(count) FROM texas_holdem_daily_starts")).scalar_one() == quota
        assert conn.execute(sa.text("SELECT pot_number,amount FROM texas_holdem_pots ORDER BY pot_number")).all() == pots
    assert "mode" not in {c["name"] for c in sa.inspect(engine).get_columns("texas_holdem_games")}
    command.upgrade(config, V3_REVISION)
    with engine.connect() as conn:
        assert conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar_one() == V3_REVISION
        assert set(conn.execute(sa.text("SELECT mode FROM texas_holdem_games")).scalars()) == {"cash"}
        assert set(conn.execute(sa.text("SELECT exit_extra_charge_amount FROM texas_holdem_players")).scalars()) == {0}


def test_v3_full_117_to_120_and_back_round_trip(tmp_path, monkeypatch):
    url = f"sqlite+pysqlite:///{tmp_path / 'v3-round-trip.db'}"
    engine, _, _ = _legacy_database(url)
    monkeypatch.setenv("DZMM_DATABASE_URL", url)
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    try:
        command.stamp(config, PREVIOUS_REVISION)
        _check_full_v3_round_trip(engine, config)
    finally:
        engine.dispose()
