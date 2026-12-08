"""Add intimacy, relationship lifecycle and chop consumable accounting."""
from alembic import op
import sqlalchemy as sa

revision = '20261114_108'
down_revision = '20261111_107'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('relationship_control',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('settings', sa.JSON(), nullable=False))
    op.create_table('relationship_intimacy',
        sa.Column('pair', sa.String(73), primary_key=True),
        sa.Column('user_a', sa.Uuid(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('user_b', sa.Uuid(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('value', sa.Integer(), nullable=False))
    op.create_table('relationships',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('user_a', sa.Uuid(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('user_b', sa.Uuid(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('title_a', sa.String(12), nullable=False),
        sa.Column('title_b', sa.String(12), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ended_at', sa.DateTime(timezone=True)),
        sa.Column('reason', sa.Text()))
    op.create_table('relationship_applications',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('sender_id', sa.Uuid(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('target_id', sa.Uuid(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('relationship_id', sa.Integer(), sa.ForeignKey('relationships.id')),
        sa.Column('title_sender', sa.String(12), nullable=False),
        sa.Column('title_target', sa.String(12), nullable=False),
        sa.Column('fee', sa.Integer(), nullable=False),
        sa.Column('threshold', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(32), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('processed_at', sa.DateTime(timezone=True)))
    op.create_table('relationship_audit',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('actor', sa.String(128), nullable=False),
        sa.Column('action', sa.String(64), nullable=False),
        sa.Column('detail', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False))
    op.create_table('relationship_confirmations',
        sa.Column('user_id', sa.Uuid(), sa.ForeignKey('users.id'), primary_key=True),
        sa.Column('relationship_id', sa.Integer(), sa.ForeignKey('relationships.id'), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False))
    for table, columns in {
        'relationship_intimacy': ['user_a', 'user_b'],
        'relationships': ['user_a', 'user_b'],
        'relationship_applications': ['sender_id', 'target_id'],
    }.items():
        for column in columns:
            op.create_index(f'ix_{table}_{column}', table, [column])
    op.add_column('estrus_chops', sa.Column('potion_used', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('estrus_chops', sa.Column('intimacy_gain', sa.Integer(), nullable=False, server_default='0'))


def downgrade():
    op.drop_column('estrus_chops', 'intimacy_gain')
    op.drop_column('estrus_chops', 'potion_used')
    for name in ('relationship_confirmations', 'relationship_audit', 'relationship_applications',
                 'relationships', 'relationship_intimacy', 'relationship_control'):
        op.drop_table(name)
