"""Join the relationship branch and upstream referral migrations."""

revision = "20261125_125_merge_upstream"
down_revision = ("20261117_117_heat_values_compat", "20261124_117_referral_rounds")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
