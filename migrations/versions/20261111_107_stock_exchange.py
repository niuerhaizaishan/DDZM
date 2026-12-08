"""Add the serialized stock pilot state."""

from alembic import op
import sqlalchemy as sa

revision = "20261111_107"
down_revision = "20261016_105"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "stock_exchange",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("settings", sa.JSON(), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("stock_exchange")
