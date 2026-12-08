"""Use two hands per ante and blind stage by default."""

from alembic import op
import sqlalchemy as sa


revision = "20261202_119_texas_brawl_pace"
down_revision = "20261202_118_texas_brawl"
branch_labels = None
depends_on = None


def _set_interval_defaults(default: str) -> None:
    with op.batch_alter_table("texas_holdem_settings") as batch:
        batch.alter_column("brawl_blind_increase_hands", existing_type=sa.Integer(), server_default=default)
    with op.batch_alter_table("texas_holdem_games") as batch:
        batch.alter_column("brawl_blind_increase_hands_snapshot", existing_type=sa.Integer(), server_default=default)


def upgrade() -> None:
    _set_interval_defaults("2")
    settings = sa.table("texas_holdem_settings", sa.column("brawl_blind_increase_hands", sa.Integer()))
    op.execute(settings.update().where(settings.c.brawl_blind_increase_hands == 5).values(brawl_blind_increase_hands=2))


def downgrade() -> None:
    # Keep the saved interval, which administrators may have edited after upgrading.
    _set_interval_defaults("5")
