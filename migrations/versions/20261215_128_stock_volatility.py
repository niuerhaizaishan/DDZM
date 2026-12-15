"""Apply the requested threefold stock return multiplier once."""
from alembic import op
import sqlalchemy as sa

revision = "20261215_128_stock_volatility"
down_revision = "20261215_127_potion_slots"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    stocks = sa.Table("stock_exchange", sa.MetaData(), autoload_with=bind)
    for row in bind.execute(sa.select(stocks.c.id, stocks.c.settings)).mappings():
        settings = dict(row["settings"] or {})
        settings["volatility_multiplier"] = 3
        bind.execute(stocks.update().where(stocks.c.id == row["id"]).values(settings=settings))


def downgrade():
    # Operator-owned settings and completed settlements must survive rollback.
    # The previous application already accepts this multiplier.
    pass
