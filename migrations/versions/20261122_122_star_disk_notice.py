"""Add editable star disk vote announcements without changing game content."""
import sqlalchemy as sa
from alembic import op

revision = "20261122_122_star_disk_notice"
down_revision = "20261121_121_star_disk_vote"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("star_disk_settings", sa.Column("penalty_notice_template", sa.Text(), nullable=True))
    # NULL resolves to the previous chosen announcement at runtime; retain its key.


def downgrade():
    op.drop_column("star_disk_settings", "penalty_notice_template")
