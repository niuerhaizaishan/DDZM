"""Restart active challenges with the twenty-task newcomer plan."""

from alembic import op
from sqlalchemy import text
from sqlalchemy.orm import Session

revision = "20261124_124_newcomer_tasks"
down_revision = "20261123_123_newcomer_honor"
branch_labels = None
depends_on = None


def upgrade():
    from dzmm_bot.core.newcomer import switch_active_challenges
    from dzmm_bot.core.schema import beijing_now

    with Session(bind=op.get_bind()) as session:
        switch_active_challenges(session, beijing_now())
        session.commit()


def downgrade():
    if op.get_bind().scalar(text("SELECT 1 FROM newcomer_tasks WHERE task_id LIKE 'v2:%' LIMIT 1")):
        raise RuntimeError("Version 2 newcomer progress exists and cannot be removed by this downgrade")
