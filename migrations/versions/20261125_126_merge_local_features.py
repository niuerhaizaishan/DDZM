"""Join the local newcomer revisions with the upstream sync."""

from alembic import op
import sqlalchemy as sa

revision = "20261125_126_merge_local_features"
down_revision = ("20261124_124_newcomer_tasks", "20261125_125_merge_upstream")
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_context().dialect.name == "postgresql":
        # Alembic writes the revision after upgrade() returns. Its default
        # VARCHAR(32) cannot hold this revision on an upstream installation.
        op.alter_column("alembic_version", "version_num", type_=sa.Text())


def downgrade() -> None:
    pass
