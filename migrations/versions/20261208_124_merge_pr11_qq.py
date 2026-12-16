"""Join the PR #11 migrations with the production QQ migration chain."""

revision = "20261208_124_merge_pr11_qq"
down_revision = ("20261125_120_qq_packet_notice", "20261208_123_blackjack_rake")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
