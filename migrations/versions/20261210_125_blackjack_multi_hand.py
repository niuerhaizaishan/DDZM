"""Version blackjack rules without changing running legacy tables or wagers."""
import sqlalchemy as sa
from alembic import op

revision = "20261210_125_blackjack_multi_hand"
down_revision = "20261210_124_game_stock_polish"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("blackjack_games", sa.Column("rules_version", sa.Integer(), server_default="1", nullable=False))
    op.add_column("blackjack_games", sa.Column("runtime", sa.JSON(), server_default="{}", nullable=False))
    op.create_table("blackjack_settings", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("rules", sa.JSON(), nullable=False))
    op.create_table("blackjack_hands",
        sa.Column("game_id", sa.Uuid(), sa.ForeignKey("blackjack_games.id"), primary_key=True),
        sa.Column("number", sa.Integer(), primary_key=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("private_outbound_id", sa.Uuid(), sa.ForeignKey("outbound_messages.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True)))
    op.create_index("ix_blackjack_hands_private_outbound_id", "blackjack_hands", ["private_outbound_id"])


def downgrade():
    # V2 sessions and audit history cannot safely be interpreted by the old app.
    if op.get_bind().scalar(sa.text("SELECT COUNT(*) FROM blackjack_games WHERE rules_version = 2")):
        raise RuntimeError("Retain blackjack v2 history; restore application compatibility before downgrade")
    op.drop_table("blackjack_hands")
    op.drop_table("blackjack_settings")
    op.drop_column("blackjack_games", "runtime")
    op.drop_column("blackjack_games", "rules_version")
