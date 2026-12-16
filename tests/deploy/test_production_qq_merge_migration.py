"""Both deployed histories upgrade without resetting wallets or QQ receipts."""
from datetime import datetime, timezone
import os
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
import pytest
import sqlalchemy as sa

from dzmm_bot.core.schema import (
    DepartmentRecord, GroupChatRecord, QQBindingRecord, QQBridgeConfigRecord, QQRelayBatchRecord, RankRecord, UserRecord,
)


@pytest.mark.parametrize("previous", ["20261208_124_merge_pr11_qq", "20261215_129_game_rules"])
def test_upgrade_both_histories_preserves_wallets_and_qq_data(previous, monkeypatch):
    url = os.environ.get("MISTREALM_TEST_DATABASE_URL")
    if not url:
        pytest.skip("isolated PostgreSQL is required")
    admin = sa.create_engine(url)
    schema = "qq_upgrade_" + uuid4().hex
    with admin.begin() as db:
        db.execute(sa.text(f'CREATE SCHEMA "{schema}"'))
    url = admin.url.update_query_dict({"options": f"-csearch_path={schema}"})
    monkeypatch.setenv("DZMM_DATABASE_URL", url.render_as_string(hide_password=False))
    engine = sa.create_engine(url)
    try:
        config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
        scripts = ScriptDirectory.from_config(config)
        assert scripts.get_heads() == ["20261216_130_merge_production_qq"]
        command.upgrade(config, previous)
        user_id, batch_id, relay_scope = uuid4(), uuid4(), uuid4()
        now = datetime(2026, 12, 16, tzinfo=timezone.utc)
        production = previous == "20261208_124_merge_pr11_qq"
        with engine.begin() as db:
            rank_id = db.scalar(sa.select(RankRecord.id).limit(1))
            department_id = db.scalar(sa.select(DepartmentRecord.id).limit(1))
            assert rank_id is not None and department_id is not None
            db.execute(UserRecord.__table__.insert().values(
                id=user_id, platform_id="migration-synthetic", display_name="迁移测试员工",
                employee_number=9910110, balance=777, joined_at=now, rank_id=rank_id,
                department_id=department_id,
            ))
            if production:
                group_id = db.scalar(sa.select(GroupChatRecord.id))
                assert group_id is not None
                db.execute(QQBindingRecord.__table__.insert().values(
                    app_id="synthetic-app", openid="synthetic-qq", user_id=user_id,
                ))
                db.execute(QQBridgeConfigRecord.__table__.insert().values(
                    id=1, enabled=True, relay_enabled=True, group_chat_id=group_id,
                    qq_group="synthetic-room", relay_scope=relay_scope,
                    batch_seconds=15, batch_size=7, minute_limit=8, daily_limit=500,
                    minute_reserve=2, daily_reserve=40,
                ))
                db.execute(QQRelayBatchRecord.__table__.insert().values(
                    id=batch_id, qq_group="synthetic-room", destination="qq", created_at=now, status="sent",
                ))
        command.upgrade(config, "head")
        command.upgrade(config, "head")
        with engine.connect() as db:
            assert db.scalar(sa.text("SELECT version_num FROM alembic_version")) == scripts.get_current_head()
            assert db.scalar(sa.select(UserRecord.balance).where(UserRecord.id == user_id)) == 777
            if production:
                assert db.scalar(sa.select(QQBindingRecord.user_id)) == user_id
                row = db.execute(sa.select(QQBridgeConfigRecord.__table__)).mappings().one()
                assert row["enabled"] and row["relay_enabled"] and row["relay_scope"] == relay_scope
                assert (row["batch_seconds"], row["batch_size"], row["daily_limit"]) == (15, 7, 500)
                assert db.scalar(sa.select(QQRelayBatchRecord.status).where(QQRelayBatchRecord.id == batch_id)) == "sent"
            else:
                assert db.scalar(sa.select(sa.func.count()).select_from(QQBindingRecord)) == 0
        assert {"qq_bridge_config", "qq_bindings", "qq_relay_batches"} <= set(sa.inspect(engine).get_table_names())
    finally:
        engine.dispose()
        with admin.begin() as db:
            db.execute(sa.text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()
