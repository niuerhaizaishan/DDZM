from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import (
    Column,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    Uuid,
    create_engine,
    text,
)


ROOT = Path(__file__).resolve().parents[2]
REVISION = "20261117_115_random_event_30_20"
PREVIOUS_REVISION = "20261113_114_club_niuniu"


def _create_previous_revision_tables(database_url: str) -> dict[str, str]:
    engine = create_engine(database_url)
    metadata = MetaData()
    Table(
        "random_event_settings",
        metadata,
        Column("id", Integer, primary_key=True),
        Column(
            "submission_default_target_rounds",
            Integer,
            nullable=False,
            server_default="10",
        ),
        Column(
            "submission_default_event_reward",
            Integer,
            nullable=False,
            server_default="6",
        ),
        Column(
            "global_completion_reward",
            Integer,
            nullable=False,
            server_default="6",
        ),
    )
    Table(
        "random_event_scenes",
        metadata,
        Column("id", Uuid, primary_key=True),
        Column("reward", Integer, nullable=False),
        Column("target_rounds", Integer, nullable=False),
    )
    Table(
        "random_event_submissions",
        metadata,
        Column("id", Uuid, primary_key=True),
        Column("target_rounds", Integer),
        Column("event_reward", Integer),
        Column("submitted_at", DateTime(timezone=True)),
    )
    Table(
        "random_event_schedules",
        metadata,
        Column("id", Uuid, primary_key=True),
        Column("status", String(16), nullable=False),
        Column("scene_name", String(64)),
        Column("reward", Integer),
        Column("target_rounds", Integer),
    )
    Table(
        "random_events",
        metadata,
        Column("id", Uuid, primary_key=True),
        Column("state", String(16), nullable=False),
        Column("reward", Integer, nullable=False),
        Column("target_rounds", Integer, nullable=False),
    )
    Table(
        "random_event_polls",
        metadata,
        Column("id", Uuid, primary_key=True),
        Column("target_schedule_id", Uuid, nullable=False),
        Column("status", String(16), nullable=False),
    )
    Table(
        "random_event_poll_candidates",
        metadata,
        Column("id", Uuid, primary_key=True),
        Column("poll_id", Uuid, nullable=False),
        Column("scene_id", Uuid),
        Column("reward", Integer),
        Column("target_rounds", Integer),
    )
    metadata.create_all(engine)

    ids = {
        name: uuid4().hex
        for name in (
            "scene_old",
            "scene_custom",
            "submission_complete",
            "submission_rounds_only",
            "submission_reward_only",
            "submission_submitted_without_snapshot",
            "submission_empty",
            "schedule_pending_snapshot",
            "schedule_pending_empty",
            "schedule_pending_cancelled_poll",
            "schedule_ended",
            "schedule_dissolved",
            "schedule_cancelled",
            "schedule_skipped",
            "active_event",
            "ended_event",
            "poll_pending_snapshot",
            "poll_pending_empty",
            "poll_ended",
            "poll_cancelled",
            "candidate_pending_snapshot",
            "candidate_pending_empty",
            "candidate_vacant",
            "candidate_ended",
            "candidate_cancelled",
        )
    }
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO random_event_settings "
                "(id, submission_default_target_rounds, "
                "submission_default_event_reward, global_completion_reward) "
                "VALUES (1, 10, 6, 6)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO random_event_scenes (id, reward, target_rounds) VALUES "
                "(:old, 6, 10), (:custom, 99, 12)"
            ),
            {"old": ids["scene_old"], "custom": ids["scene_custom"]},
        )
        connection.execute(
            text(
                "INSERT INTO random_event_submissions "
                "(id, target_rounds, event_reward, submitted_at) VALUES "
                "(:complete, 10, 6, '2026-11-01 10:00:00'), "
                "(:rounds_only, 10, NULL, '2026-11-01 10:00:00'), "
                "(:reward_only, NULL, 6, '2026-11-01 10:00:00'), "
                "(:submitted_without_snapshot, NULL, NULL, '2026-11-01 10:00:00'), "
                "(:empty, NULL, NULL, NULL)"
            ),
            {
                "complete": ids["submission_complete"],
                "rounds_only": ids["submission_rounds_only"],
                "reward_only": ids["submission_reward_only"],
                "submitted_without_snapshot": ids[
                    "submission_submitted_without_snapshot"
                ],
                "empty": ids["submission_empty"],
            },
        )
        connection.execute(
            text(
                "INSERT INTO random_event_schedules "
                "(id, status, scene_name, reward, target_rounds) VALUES "
                "(:pending_snapshot, 'pending', '茶水间', 6, 10), "
                "(:pending_empty, 'pending', NULL, NULL, NULL), "
                "(:pending_cancelled_poll, 'pending', '茶水间', 7, 11), "
                "(:ended, 'ended', '会议室', 6, 10), "
                "(:dissolved, 'dissolved', '天台', 7, 11), "
                "(:cancelled, 'cancelled', '食堂', 8, 12), "
                "(:skipped, 'skipped', '走廊', 9, 13)"
            ),
            {
                "pending_snapshot": ids["schedule_pending_snapshot"],
                "pending_empty": ids["schedule_pending_empty"],
                "pending_cancelled_poll": ids["schedule_pending_cancelled_poll"],
                "ended": ids["schedule_ended"],
                "dissolved": ids["schedule_dissolved"],
                "cancelled": ids["schedule_cancelled"],
                "skipped": ids["schedule_skipped"],
            },
        )
        connection.execute(
            text(
                "INSERT INTO random_events "
                "(id, state, reward, target_rounds) VALUES "
                "(:active, 'in_progress', 6, 10), "
                "(:ended, 'ended', 7, 11)"
            ),
            {
                "active": ids["active_event"],
                "ended": ids["ended_event"],
            },
        )
        connection.execute(
            text(
                "INSERT INTO random_event_polls (id, target_schedule_id, status) VALUES "
                "(:pending_snapshot, :pending_snapshot_schedule, 'open'), "
                "(:pending_empty, :pending_empty_schedule, 'closed'), "
                "(:ended, :ended_schedule, 'closed'), "
                "(:cancelled, :cancelled_schedule, 'cancelled')"
            ),
            {
                "pending_snapshot": ids["poll_pending_snapshot"],
                "pending_snapshot_schedule": ids["schedule_pending_snapshot"],
                "pending_empty": ids["poll_pending_empty"],
                "pending_empty_schedule": ids["schedule_pending_empty"],
                "ended": ids["poll_ended"],
                "ended_schedule": ids["schedule_ended"],
                "cancelled": ids["poll_cancelled"],
                "cancelled_schedule": ids["schedule_pending_cancelled_poll"],
            },
        )
        connection.execute(
            text(
                "INSERT INTO random_event_poll_candidates "
                "(id, poll_id, scene_id, reward, target_rounds) VALUES "
                "(:pending_snapshot, :pending_snapshot_poll, :scene, 6, 10), "
                "(:pending_empty, :pending_empty_poll, :scene, 7, 11), "
                "(:vacant, :pending_snapshot_poll, NULL, NULL, NULL), "
                "(:ended, :ended_poll, :scene, 8, 12), "
                "(:cancelled, :cancelled_poll, :scene, 9, 13)"
            ),
            {
                "pending_snapshot": ids["candidate_pending_snapshot"],
                "pending_snapshot_poll": ids["poll_pending_snapshot"],
                "pending_empty": ids["candidate_pending_empty"],
                "pending_empty_poll": ids["poll_pending_empty"],
                "vacant": ids["candidate_vacant"],
                "ended": ids["candidate_ended"],
                "ended_poll": ids["poll_ended"],
                "cancelled": ids["candidate_cancelled"],
                "cancelled_poll": ids["poll_cancelled"],
                "scene": ids["scene_old"],
            },
        )
    return ids


def test_random_event_30_20_migration_updates_only_future_snapshots(
    tmp_path, monkeypatch
) -> None:
    database_url = f"sqlite+pysqlite:///{tmp_path / 'random-event-30-20.db'}"
    monkeypatch.setenv("DZMM_DATABASE_URL", database_url)
    ids = _create_previous_revision_tables(database_url)
    config = Config(str(ROOT / "alembic.ini"))
    command.stamp(config, PREVIOUS_REVISION)

    command.upgrade(config, REVISION)

    engine = create_engine(database_url)
    with engine.begin() as connection:
        assert connection.execute(
            text(
                "SELECT submission_default_target_rounds, "
                "submission_default_event_reward, global_completion_reward "
                "FROM random_event_settings WHERE id = 1"
            )
        ).one() == (20, 30, 30)
        connection.execute(text("INSERT INTO random_event_settings (id) VALUES (2)"))
        assert connection.execute(
            text(
                "SELECT submission_default_target_rounds, "
                "submission_default_event_reward, global_completion_reward "
                "FROM random_event_settings WHERE id = 2"
            )
        ).one() == (20, 30, 30)

        assert connection.execute(
            text(
                "SELECT reward, target_rounds FROM random_event_scenes "
                "ORDER BY id"
            )
        ).all() == [(30, 20), (30, 20)]
        submission_rows = {
            row.id: (row.target_rounds, row.event_reward)
            for row in connection.execute(
                text(
                    "SELECT id, target_rounds, event_reward "
                    "FROM random_event_submissions"
                )
            )
        }
        assert submission_rows[ids["submission_complete"]] == (20, 30)
        assert submission_rows[ids["submission_rounds_only"]] == (20, 30)
        assert submission_rows[ids["submission_reward_only"]] == (20, 30)
        assert submission_rows[ids["submission_submitted_without_snapshot"]] == (
            20,
            30,
        )
        assert submission_rows[ids["submission_empty"]] == (None, None)

        schedule_rows = {
            row.id: (row.reward, row.target_rounds)
            for row in connection.execute(
                text(
                    "SELECT id, reward, target_rounds FROM random_event_schedules"
                )
            )
        }
        assert schedule_rows[ids["schedule_pending_snapshot"]] == (30, 20)
        assert schedule_rows[ids["schedule_pending_empty"]] == (None, None)
        assert schedule_rows[ids["schedule_pending_cancelled_poll"]] == (30, 20)
        assert schedule_rows[ids["schedule_ended"]] == (6, 10)
        assert schedule_rows[ids["schedule_dissolved"]] == (7, 11)
        assert schedule_rows[ids["schedule_cancelled"]] == (8, 12)
        assert schedule_rows[ids["schedule_skipped"]] == (9, 13)

        event_rows = {
            row.id: (row.reward, row.target_rounds)
            for row in connection.execute(
                text("SELECT id, reward, target_rounds FROM random_events")
            )
        }
        assert event_rows[ids["active_event"]] == (6, 10)
        assert event_rows[ids["ended_event"]] == (7, 11)
        candidate_rows = {
            row.id: (row.reward, row.target_rounds)
            for row in connection.execute(
                text(
                    "SELECT id, reward, target_rounds "
                    "FROM random_event_poll_candidates"
                )
            )
        }
        assert candidate_rows[ids["candidate_pending_snapshot"]] == (30, 20)
        assert candidate_rows[ids["candidate_pending_empty"]] == (30, 20)
        assert candidate_rows[ids["candidate_vacant"]] == (None, None)
        assert candidate_rows[ids["candidate_ended"]] == (8, 12)
        assert candidate_rows[ids["candidate_cancelled"]] == (9, 13)


def test_random_event_15_round_migration_updates_live_rules(tmp_path, monkeypatch):
    database_url = f"sqlite+pysqlite:///{tmp_path / 'random-event-15.db'}"
    monkeypatch.setenv("DZMM_DATABASE_URL", database_url)
    ids = _create_previous_revision_tables(database_url)
    config = Config(str(ROOT / "alembic.ini"))
    command.stamp(config, PREVIOUS_REVISION)
    command.upgrade(config, REVISION)

    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO random_events (id, state, reward, target_rounds) "
                "VALUES (:signup, 'signup', 30, 20), (:tipping, 'tipping', 30, 20)"
            ),
            {"signup": uuid4().hex, "tipping": uuid4().hex},
        )
        connection.execute(
            text(
                "INSERT INTO random_event_schedules "
                "(id, status, scene_name, reward, target_rounds) "
                "VALUES (:active, 'in_progress', '茶水间', 30, 20)"
            ),
            {"active": uuid4().hex},
        )

    command.upgrade(config, "20261123_116_random_event_15")

    with engine.begin() as connection:
        connection.execute(text("INSERT INTO random_event_settings (id) VALUES (2)"))
        assert connection.execute(text(
            "SELECT submission_default_target_rounds, global_completion_reward "
            "FROM random_event_settings ORDER BY id"
        )).all() == [(15, 30), (15, 30)]
        assert connection.execute(text(
            "SELECT DISTINCT target_rounds, reward FROM random_event_scenes"
        )).all() == [(15, 30)]
        assert connection.execute(text(
            "SELECT DISTINCT target_rounds, event_reward FROM random_event_submissions "
            "WHERE target_rounds IS NOT NULL"
        )).all() == [(15, 30)]
        assert connection.execute(text(
            "SELECT target_rounds FROM random_event_submissions WHERE id = :id"
        ), {"id": ids["submission_empty"]}).scalar_one() is None
        assert dict(connection.execute(text(
            "SELECT state, target_rounds FROM random_events"
        )).tuples().all()) == {
            "signup": 15, "in_progress": 15, "tipping": 20, "ended": 11,
        }
        assert connection.execute(text(
            "SELECT DISTINCT target_rounds FROM random_event_schedules "
            "WHERE status IN ('pending', 'in_progress') AND scene_name IS NOT NULL"
        )).scalars().all() == [15]
        assert connection.execute(text(
            "SELECT target_rounds FROM random_event_schedules WHERE status = 'ended'"
        )).scalar_one() == 10
        assert connection.execute(text(
            "SELECT target_rounds FROM random_event_poll_candidates WHERE id = :id"
        ), {"id": ids["candidate_pending_snapshot"]}).scalar_one() == 15
        assert connection.execute(text(
            "SELECT target_rounds FROM random_event_poll_candidates WHERE id = :id"
        ), {"id": ids["candidate_ended"]}).scalar_one() == 12
