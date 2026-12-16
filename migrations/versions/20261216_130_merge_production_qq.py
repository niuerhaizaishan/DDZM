"""Join production QQ history with the complete development baseline.

Both parents are deployed histories. Preserve their revision identifiers and
data; Alembic applies only the missing branch before recording this merge.
"""

revision = "20261216_130_merge_production_qq"
down_revision = ("20261208_124_merge_pr11_qq", "20261215_129_game_rules")
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
