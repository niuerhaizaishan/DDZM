"""Add blackjack rake accounting to existing games."""

import sqlalchemy as sa
from alembic import op

revision = "20261208_123_blackjack_rake"
down_revision = "20261208_122_texas_rake"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "blackjack_games",
        sa.Column("rake_percent_snapshot", sa.Integer(), server_default="13", nullable=False),
    )
    op.add_column(
        "blackjack_games",
        sa.Column("rake_amount", sa.Integer(), server_default="0", nullable=False),
    )
    op.execute("UPDATE club_game_economy_settings SET rake_percent = 13 WHERE game = 'blackjack'")


def downgrade():
    op.drop_column("blackjack_games", "rake_amount")
    op.drop_column("blackjack_games", "rake_percent_snapshot")
