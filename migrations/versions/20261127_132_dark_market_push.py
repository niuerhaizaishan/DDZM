"""Configure daily dark-market list announcements."""
from alembic import op
import sqlalchemy as sa

revision = '20261127_132_dark_market_push'
down_revision = '20261126_130_event_invite_urls'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('dark_market_settings', sa.Column('push_enabled', sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column('dark_market_settings', sa.Column('push_times', sa.JSON(), nullable=False,
        server_default='["00:00","08:00","12:00","16:00","20:00"]'))
    op.add_column('dark_market_settings', sa.Column('last_push_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column('dark_market_settings', 'last_push_at')
    op.drop_column('dark_market_settings', 'push_times')
    op.drop_column('dark_market_settings', 'push_enabled')
