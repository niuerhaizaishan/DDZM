"""Allow newcomer graduation honors with an expiry date."""

from alembic import op
import sqlalchemy as sa

revision = "20261123_123_newcomer_honor"
down_revision = "20261122_122_star_disk_notice"
branch_labels = None
depends_on = None

PREVIOUS_SOURCE_CHECK = (
    "(source = 'weekly' AND period_id IS NOT NULL AND expires_at IS NOT NULL "
    "AND season_code IS NULL AND revoked_at IS NULL) OR "
    "(source IN ('season', 'manual') AND period_id IS NULL AND expires_at IS NULL "
    "AND user_id IS NOT NULL AND ((source = 'season' AND season_code IS NOT NULL) "
    "OR (source = 'manual' AND season_code IS NULL)))"
)
NEWCOMER_SOURCE_CHECK = (
    "(source = 'newcomer' AND period_id IS NULL AND season_code IS NULL "
    "AND user_id IS NOT NULL AND expires_at IS NOT NULL AND expires_at > valid_from)"
)


def replace_source_check(condition):
    with op.batch_alter_table("honor_awards") as batch:
        batch.drop_constraint("ck_honor_award_source", type_="check")
        batch.create_check_constraint("ck_honor_award_source", condition)


def upgrade():
    replace_source_check(f"{PREVIOUS_SOURCE_CHECK} OR {NEWCOMER_SOURCE_CHECK}")


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT 1 FROM honor_awards WHERE source = 'newcomer' LIMIT 1")):
        raise RuntimeError("Expiring newcomer honor history exists and cannot be removed by this downgrade")
    replace_source_check(PREVIOUS_SOURCE_CHECK)
