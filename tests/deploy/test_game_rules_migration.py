"""Upgrade existing settings without rewriting game or wallet history."""
import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
import sqlalchemy as sa

from .test_blackjack_migration import database


def test_rule_upgrade_and_compatible_downgrade_preserve_history(database):
    path=Path(__file__).resolve().parents[2]/"migrations/versions/20261215_129_game_rules.py"
    spec=importlib.util.spec_from_file_location("game_rules_migration",path);migration=importlib.util.module_from_spec(spec);spec.loader.exec_module(migration)
    meta=sa.MetaData()
    texas=sa.Table("texas_holdem_settings",meta,sa.Column("id",sa.Integer,primary_key=True),sa.Column("brawl_minimum_buy_in",sa.Integer),sa.Column("brawl_maximum_buy_in",sa.Integer),sa.Column("brawl_blind_increase_hands",sa.Integer))
    rel=sa.Table("relationship_control",meta,sa.Column("id",sa.Integer,primary_key=True),sa.Column("settings",sa.JSON))
    bj=sa.Table("blackjack_settings",meta,sa.Column("id",sa.Integer,primary_key=True),sa.Column("rules",sa.JSON))
    ev=sa.Table("random_event_settings",meta,sa.Column("id",sa.Integer,primary_key=True),*[sa.Column(k,sa.Integer) for k in ["vote_random_candidates","vote_ad_slot_limit","global_completion_reward","submission_default_event_reward"]])
    scenes=sa.Table("random_event_scenes",meta,sa.Column("id",sa.Integer,primary_key=True),sa.Column("reward",sa.Integer))
    new=sa.Table("newcomer_settings",meta,sa.Column("id",sa.Integer,primary_key=True),sa.Column("version",sa.Integer),sa.Column("config",sa.JSON))
    history=sa.Table("saved_game_history",meta,sa.Column("id",sa.Integer,primary_key=True),sa.Column("snapshot",sa.JSON))
    games=sa.Table("texas_holdem_games",meta,sa.Column("id",sa.Integer,primary_key=True),sa.Column("brawl_rules_version",sa.Integer),sa.Column("active_key",sa.String))
    meta.create_all(database)
    original={"rules_version":1,"blind_interval":2,"blackjack_max":99999,"paid_reward":30,"balance":1234}
    with database.begin() as conn:
        conn.execute(texas.insert(),dict(id=1,brawl_minimum_buy_in=50,brawl_maximum_buy_in=200,brawl_blind_increase_hands=2))
        conn.execute(rel.insert(),dict(id=1,settings={"fee":456,"break_decay_step":8,"restock_times":["09:00"]}))
        conn.execute(bj.insert(),dict(id=1,rules={"enabled":False,"public_v3":{"maximum_players":6,"maximum_opening_guarantee":2000}}))
        conn.execute(ev.insert(),dict(id=1,vote_random_candidates=2,vote_ad_slot_limit=3,global_completion_reward=30,submission_default_event_reward=30))
        conn.execute(scenes.insert(),dict(id=1,reward=9))
        conn.execute(new.insert(),[{"id":1,"version":4,"config":{"welcome_text":"欢迎来到摸鱼公司！{hours}小时","hours":72}},{"id":2,"version":8,"config":{"welcome_text":"自定义欢迎 {total}","hours":48}},{"id":3,"version":3,"config":{"welcome_text":"你好{name}","hours":48}}])
        conn.execute(history.insert(),dict(id=1,snapshot=original))
        with Operations.context(MigrationContext.configure(conn)): migration.upgrade()
        updated=sa.Table("texas_holdem_settings",sa.MetaData(),autoload_with=conn)
        row=conn.execute(sa.select(updated)).mappings().one()
        assert (row["brawl_maximum_buy_in"],row["deathmatch_maximum_buy_in"],row["brawl_blind_increase_hands"],row["deathmatch_blind_increase_hands"])==(100,100,3,3)
        settings=conn.scalar(sa.select(rel.c.settings));assert settings["daily_decay"]==10 and settings["bound_daily_decay"]==5 and settings["break_decay_step"]==8 and settings["fee"]==456
        rules=conn.scalar(sa.select(bj.c.rules));assert rules["public_v3"]["maximum_buy_in"]==100 and rules["enabled"] is False and rules["public_v3"]["maximum_opening_guarantee"]==2000
        assert conn.execute(sa.select(ev.c.vote_random_candidates,ev.c.vote_ad_slot_limit,ev.c.global_completion_reward,ev.c.submission_default_event_reward)).one()==(3,1,50,50)
        assert conn.scalar(sa.select(scenes.c.reward))==50
        welcomes=conn.execute(sa.select(new).order_by(new.c.id)).mappings().all()
        assert welcomes[0]["config"]["welcome_text"]=="欢迎{name}加入摸鱼公司！{hours}小时" and welcomes[0]["version"]==5
        assert welcomes[1]["config"]["welcome_text"].endswith("自定义欢迎 {total}") and "{name}" in welcomes[1]["config"]["welcome_text"]
        assert welcomes[2]["config"]["welcome_text"]=="你好{name}" and welcomes[2]["version"]==3
        assert conn.scalar(sa.select(history.c.snapshot))==original
        conn.execute(games.insert(),dict(id=1,brawl_rules_version=2,active_key="active"))
        import pytest
        with Operations.context(MigrationContext.configure(conn)), pytest.raises(RuntimeError,match="Finish"):
            migration.downgrade()
        conn.execute(games.update().values(active_key=None))
        with Operations.context(MigrationContext.configure(conn)): migration.downgrade()
        assert "bound_daily_decay" not in conn.scalar(sa.select(rel.c.settings))
        assert "maximum_buy_in" not in conn.scalar(sa.select(bj.c.rules))["public_v3"]
        assert conn.scalar(sa.select(ev.c.global_completion_reward))==30
        assert "deathmatch_blind_increase_hands" not in {c["name"] for c in sa.inspect(conn).get_columns("texas_holdem_settings")}
        assert conn.scalar(sa.select(history.c.snapshot))==original
