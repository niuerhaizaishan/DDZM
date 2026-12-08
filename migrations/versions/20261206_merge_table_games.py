"""Join the deployed Texas and blackjack migrations."""

revision = "20261206_merge_table_games"
down_revision = (
    "20261202_merge_texas_brawl",
    "20261205_120_texas_brawl_deathmatch",
    "20261205_118_blackjack",
)
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
