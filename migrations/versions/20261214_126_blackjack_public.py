"""Retire personal blackjack bills; retain all versioned game and wallet history."""
from alembic import op
import sqlalchemy as sa

revision = "20261214_126_blackjack_public"
down_revision = "20261210_125_blackjack_multi_hand"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if sa.inspect(bind).has_table("command_definitions"):
        bind.execute(sa.text("DELETE FROM command_definitions WHERE command = :command AND is_custom = false"),
                     {"command": "/21点账单"})


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT COUNT(*) FROM blackjack_games WHERE rules_version >= 3")):
        raise RuntimeError("Retain blackjack v3 history; restore application compatibility before downgrade")
