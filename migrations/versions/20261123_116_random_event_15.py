"""Set the random event completion threshold to 15 rounds."""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20261123_116_random_event_15"
down_revision: str | None = "20261117_115_random_event_30_20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    _set_target_rounds(15)


def downgrade() -> None:
    _set_target_rounds(20)


def _set_target_rounds(rounds: int) -> None:
    op.execute(
        f"UPDATE random_event_settings SET submission_default_target_rounds = {rounds}"
    )
    with op.batch_alter_table("random_event_settings") as batch_op:
        batch_op.alter_column(
            "submission_default_target_rounds",
            existing_type=sa.Integer(),
            existing_nullable=False,
            server_default=sa.text(str(rounds)),
        )
    op.execute(f"UPDATE random_event_scenes SET target_rounds = {rounds}")
    op.execute(f"""
        UPDATE random_event_submissions SET target_rounds = {rounds}
        WHERE submitted_at IS NOT NULL OR target_rounds IS NOT NULL
    """)
    op.execute(f"""
        UPDATE random_event_schedules SET target_rounds = {rounds}
        WHERE status IN ('pending', 'signup', 'in_progress') AND scene_name IS NOT NULL
    """)
    op.execute(f"""
        UPDATE random_events SET target_rounds = {rounds}
        WHERE state IN ('signup', 'in_progress')
    """)
    op.execute(f"""
        UPDATE random_event_poll_candidates SET target_rounds = {rounds}
        WHERE scene_id IS NOT NULL AND poll_id IN (
            SELECT p.id FROM random_event_polls p
            JOIN random_event_schedules s ON s.id = p.target_schedule_id
            WHERE p.status IN ('open', 'closed') AND s.status = 'pending'
        )
    """)
