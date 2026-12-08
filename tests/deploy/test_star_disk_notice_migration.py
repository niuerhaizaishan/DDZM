from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine, inspect, select


def test_editable_notice_migration_preserves_previous_selection_and_content_version(tmp_path, monkeypatch):
    url = f"sqlite+pysqlite:///{tmp_path / 'notice.db'}"
    monkeypatch.setenv("DZMM_DATABASE_URL", url)
    engine = create_engine(url)
    settings = Table("star_disk_settings", MetaData(), Column("id", Integer, primary_key=True),
        Column("content_version", Integer), Column("settings_version", Integer), Column("penalty_notice", String(24)))
    settings.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(settings.insert().values(id=1, content_version=2, settings_version=7, penalty_notice="review"))
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    command.stamp(config, "20261121_121_star_disk_vote")
    command.upgrade(config, "20261122_122_star_disk_notice")
    upgraded = Table("star_disk_settings", MetaData(), autoload_with=engine)
    with engine.begin() as connection:
        row = connection.execute(select(upgraded)).one()
        assert (row.content_version, row.settings_version, row.penalty_notice, row.penalty_notice_template) == (2, 7, "review", None)
        connection.execute(upgraded.update().values(penalty_notice_template="可自由编辑：{玩家编号}号" + "文案" * 200))
        assert len(connection.scalar(select(upgraded.c.penalty_notice_template))) > 24
    command.downgrade(config, "20261121_121_star_disk_vote")
    assert "penalty_notice_template" not in {col["name"] for col in inspect(engine).get_columns("star_disk_settings")}
    with engine.connect() as connection:
        row = connection.execute(select(settings)).one()
        assert (row.content_version, row.settings_version, row.penalty_notice) == (2, 7, "review")
    engine.dispose()
