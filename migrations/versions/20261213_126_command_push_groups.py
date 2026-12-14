"""Configure destinations for public query replies without changing command state."""
import sqlalchemy as sa
from alembic import op

revision = "20261213_126_command_push_groups"
down_revision = "20261210_125_blackjack_multi_hand"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("command_definitions", sa.Column(
        "push_group_ids", sa.JSON(), nullable=False, server_default="[]"))


def downgrade():
    op.drop_column("command_definitions", "push_group_ids")
