"""Unify random events at 20 rounds and 30 coins."""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20261117_115_random_event_30_20"
down_revision: str | None = "20261113_114_club_niuniu"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


TARGET_ROUNDS = 20
EVENT_REWARD = 30


def upgrade() -> None:
    settings = sa.table(
        "random_event_settings",
        sa.column("submission_default_target_rounds", sa.Integer()),
        sa.column("submission_default_event_reward", sa.Integer()),
        sa.column("global_completion_reward", sa.Integer()),
    )
    op.execute(
        settings.update().values(
            submission_default_target_rounds=TARGET_ROUNDS,
            submission_default_event_reward=EVENT_REWARD,
            global_completion_reward=EVENT_REWARD,
        )
    )
    _set_settings_server_defaults(
        target_rounds=TARGET_ROUNDS,
        event_reward=EVENT_REWARD,
        completion_reward=EVENT_REWARD,
    )

    scenes = sa.table(
        "random_event_scenes",
        sa.column("reward", sa.Integer()),
        sa.column("target_rounds", sa.Integer()),
    )
    op.execute(
        scenes.update().values(reward=EVENT_REWARD, target_rounds=TARGET_ROUNDS)
    )

    submissions = sa.table(
        "random_event_submissions",
        sa.column("target_rounds", sa.Integer()),
        sa.column("event_reward", sa.Integer()),
        sa.column("submitted_at", sa.DateTime(timezone=True)),
    )
    op.execute(
        submissions.update()
        .where(
            sa.or_(
                submissions.c.submitted_at.is_not(None),
                submissions.c.target_rounds.is_not(None),
                submissions.c.event_reward.is_not(None),
            )
        )
        .values(target_rounds=TARGET_ROUNDS, event_reward=EVENT_REWARD)
    )

    schedules = sa.table(
        "random_event_schedules",
        sa.column("id", sa.Uuid()),
        sa.column("status", sa.String()),
        sa.column("scene_name", sa.String()),
        sa.column("reward", sa.Integer()),
        sa.column("target_rounds", sa.Integer()),
    )
    op.execute(
        schedules.update()
        .where(
            schedules.c.status == "pending",
            schedules.c.scene_name.is_not(None),
        )
        .values(reward=EVENT_REWARD, target_rounds=TARGET_ROUNDS)
    )

    polls = sa.table(
        "random_event_polls",
        sa.column("id", sa.Uuid()),
        sa.column("target_schedule_id", sa.Uuid()),
        sa.column("status", sa.String()),
    )
    candidates = sa.table(
        "random_event_poll_candidates",
        sa.column("poll_id", sa.Uuid()),
        sa.column("scene_id", sa.Uuid()),
        sa.column("reward", sa.Integer()),
        sa.column("target_rounds", sa.Integer()),
    )
    pending_schedule = (
        sa.select(sa.literal(1))
        .select_from(
            polls.join(
                schedules,
                schedules.c.id == polls.c.target_schedule_id,
            )
        )
        .where(
            polls.c.id == candidates.c.poll_id,
            polls.c.status.in_(("open", "closed")),
            schedules.c.status == "pending",
        )
        .exists()
    )
    op.execute(
        candidates.update()
        .where(candidates.c.scene_id.is_not(None), pending_schedule)
        .values(reward=EVENT_REWARD, target_rounds=TARGET_ROUNDS)
    )


def downgrade() -> None:
    # Backfilled row values cannot be reconstructed; only restore old defaults.
    _set_settings_server_defaults(
        target_rounds=10,
        event_reward=6,
        completion_reward=6,
    )


def _set_settings_server_defaults(
    *, target_rounds: int, event_reward: int, completion_reward: int
) -> None:
    with op.batch_alter_table("random_event_settings") as batch_op:
        batch_op.alter_column(
            "submission_default_target_rounds",
            existing_type=sa.Integer(),
            existing_nullable=False,
            server_default=sa.text(str(target_rounds)),
        )
        batch_op.alter_column(
            "submission_default_event_reward",
            existing_type=sa.Integer(),
            existing_nullable=False,
            server_default=sa.text(str(event_reward)),
        )
        batch_op.alter_column(
            "global_completion_reward",
            existing_type=sa.Integer(),
            existing_nullable=False,
            server_default=sa.text(str(completion_reward)),
        )
