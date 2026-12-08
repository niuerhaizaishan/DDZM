from pathlib import Path

from alembic import command
from alembic.config import Config
import sqlalchemy as sa


def test_upgrade_changes_only_texas_configuration_and_preserves_snapshots(tmp_path, monkeypatch):
    url = f"sqlite+pysqlite:///{tmp_path / 'rake.db'}"
    engine = sa.create_engine(url)
    root = Path(__file__).resolve().parents[2]
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE club_game_economy_settings (game VARCHAR(16) PRIMARY KEY, rake_percent INTEGER NOT NULL)"))
        conn.execute(sa.text("INSERT INTO club_game_economy_settings VALUES ('texas', 37), ('chess', 20)"))
        conn.execute(sa.text("CREATE TABLE command_reply_templates (command TEXT, scenario TEXT, template TEXT)"))
        conn.execute(sa.text("INSERT INTO command_reply_templates VALUES (:command, 'created_brawl', :template)"), {"command": "/德州扑克", "template": "自定义报名文案"})
        conn.execute(sa.text("CREATE TABLE texas_holdem_games (rake_percent_snapshot INTEGER)"))
        conn.execute(sa.text("INSERT INTO texas_holdem_games VALUES (37)"))
    monkeypatch.setenv("DZMM_DATABASE_URL", url)
    root = Path(__file__).resolve().parents[2]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "migrations"))
    command.stamp(config, "20261208_121_merge_bot_features")
    command.upgrade(config, "20261208_122_texas_rake")
    with engine.connect() as conn:
        assert dict(conn.execute(sa.text("SELECT game, rake_percent FROM club_game_economy_settings")).all()) == {"texas": 13, "chess": 20}
        assert conn.scalar(sa.text("SELECT rake_percent_snapshot FROM texas_holdem_games")) == 37
        assert conn.scalar(sa.text("SELECT template FROM command_reply_templates")) == "自定义报名文案"
    engine.dispose()
