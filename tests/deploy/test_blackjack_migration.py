"""Exercise the 21-point migration against real SQLite and PostgreSQL databases."""
import importlib.util
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
import pytest
import sqlalchemy as sa

ROOT = Path(__file__).resolve().parents[2]
MIGRATION = ROOT / "migrations/versions/20261205_118_blackjack.py"


@pytest.fixture(params=["sqlite", "postgres"])
def database(request, tmp_path):
    admin = None
    if request.param == "postgres":
        url = os.getenv("MISTREALM_TEST_DATABASE_URL")
        if not url:
            pytest.skip("requires an isolated PostgreSQL test database")
        schema = "blackjack_migration_" + uuid4().hex
        admin = sa.create_engine(url)
        with admin.begin() as conn:
            conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
        engine = sa.create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    else:
        engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'blackjack.db'}")
    try:
        yield engine
    finally:
        engine.dispose()
        if admin is not None:
            with admin.begin() as conn:
                conn.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
            admin.dispose()


def test_upgrade_downgrade_and_active_game_guard(database):
    spec = importlib.util.spec_from_file_location("blackjack_migration", MIGRATION)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    metadata = sa.MetaData()
    groups = sa.Table("group_chats", metadata,
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("enabled_game_types", sa.JSON, nullable=False))
    users = sa.Table("users", metadata, sa.Column("id", sa.Uuid, primary_key=True))
    settings = sa.Table("club_game_economy_settings", metadata,
        sa.Column("game", sa.String, primary_key=True),
        sa.Column("rake_percent", sa.Integer, nullable=False))
    sa.Table("outbound_messages", metadata, sa.Column("id", sa.Uuid, primary_key=True))
    metadata.create_all(database)
    group_a, group_b, group_c, user_id = (uuid4() for _ in range(4))
    with database.begin() as conn:
        conn.execute(groups.insert(), [
            {"id": group_a, "enabled_game_types": ["texas_holdem", "star_disk"]},
            {"id": group_b, "enabled_game_types": ["texas_holdem", "blackjack"]},
            {"id": group_c, "enabled_game_types": ["star_disk"]},
        ])
        conn.execute(users.insert(), {"id": user_id})
        conn.execute(settings.insert(), [{"game": "blackjack", "rake_percent": 20},
                                         {"game": "texas", "rake_percent": 37}])
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
            rake_spec = importlib.util.spec_from_file_location(
                "blackjack_rake_migration", ROOT / "migrations/versions/20261208_123_blackjack_rake.py"
            )
            rake_migration = importlib.util.module_from_spec(rake_spec)
            rake_spec.loader.exec_module(rake_migration)
            rake_migration.upgrade()
        values = dict(conn.execute(sa.select(groups.c.id, groups.c.enabled_game_types)).all())
        assert values[group_a] == ["texas_holdem", "star_disk", "blackjack"]
        assert values[group_b] == ["texas_holdem", "blackjack"]
        assert values[group_c] == ["star_disk"]
        assert dict(conn.execute(sa.select(settings.c.game, settings.c.rake_percent)).all()) == {
            "blackjack": 13, "texas": 37}
        game_id = uuid4()
        if conn.dialect.name == "sqlite":
            game_id, group_id, dealer_id = game_id.hex, group_a.hex, user_id.hex
        else:
            group_id, dealer_id = group_a, user_id
        games = sa.Table("blackjack_games", sa.MetaData(), autoload_with=conn)
        conn.execute(games.insert(), {"id": game_id, "group_chat_id": group_id,
            "dealer_user_id": dealer_id, "state": "signup", "stake": 20,
            "guarantee": 100, "deck": [], "dealer_cards": [],
            "created_at": datetime.now(timezone.utc)})
    # Apply the multi-hand upgrade while an actual legacy signup remains live.
    multi_spec = importlib.util.spec_from_file_location(
        "blackjack_multi_hand_migration", ROOT / "migrations/versions/20261210_125_blackjack_multi_hand.py")
    multi = importlib.util.module_from_spec(multi_spec)
    multi_spec.loader.exec_module(multi)
    with database.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            multi.upgrade()
        row = conn.execute(sa.text("SELECT rules_version, stake, guarantee FROM blackjack_games")).one()
        assert tuple(row) == (1, 20, 100)
        assert sa.inspect(conn).has_table("blackjack_hands")
        conn.execute(sa.text("UPDATE blackjack_games SET rules_version=2"))
    with pytest.raises(RuntimeError, match="Retain blackjack v2 history"):
        with database.begin() as conn:
            with Operations.context(MigrationContext.configure(conn)):
                multi.downgrade()
    with database.begin() as conn:
        conn.execute(sa.text("UPDATE blackjack_games SET rules_version=1"))
        with Operations.context(MigrationContext.configure(conn)):
            multi.downgrade()
        assert not sa.inspect(conn).has_table("blackjack_hands")
    with pytest.raises(Exception, match="Settle or cancel active blackjack games before downgrade"):
        with database.begin() as conn:
            with Operations.context(MigrationContext.configure(conn)):
                migration.downgrade()
    with database.begin() as conn:
        assert sa.inspect(conn).has_table("blackjack_games")
        conn.execute(sa.text("UPDATE blackjack_games SET state = 'finished'"))
        with Operations.context(MigrationContext.configure(conn)):
            migration.downgrade()
        assert not sa.inspect(conn).has_table("blackjack_games")
        assert not sa.inspect(conn).has_table("blackjack_wagers")
        values = dict(conn.execute(sa.select(groups.c.id, groups.c.enabled_game_types)).all())
        assert values[group_a] == ["texas_holdem", "star_disk"]
        assert values[group_b] == ["texas_holdem"]
        assert values[group_c] == ["star_disk"]
