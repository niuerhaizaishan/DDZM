"""Set requested potion prices and introduce twice-daily stock restoration."""
from alembic import op
import sqlalchemy as sa

revision = '20261215_127_potion_slots'
down_revision = '20261214_126_blackjack_public'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    metadata = sa.MetaData()
    control = sa.Table('relationship_control', metadata, autoload_with=bind)
    for row in bind.execute(sa.select(control.c.id, control.c.settings)).mappings():
        settings = dict(row['settings'] or {})
        # Preserve the independently configured stock naming card schedule.
        settings.setdefault('stock_naming_restock_time', settings.get('restock_time', '08:00'))
        settings.update(restock_times=['09:00', '14:00'], restock_time='09:00',
                        spring_daily_restock_quantity=10, viagra_daily_restock_quantity=10)
        bind.execute(control.update().where(control.c.id == row['id']).values(settings=settings))
    items = sa.Table('items', metadata, autoload_with=bind)
    bind.execute(items.update().where(sa.or_(
        items.c.system_key.in_(['relationship_spring', 'relationship_viagra']),
        sa.and_(items.c.system_key.is_(None), items.c.name.in_(['春药', '伟哥'])),
    )).values(price=10))


def downgrade():
    bind = op.get_bind()
    metadata = sa.MetaData()
    control = sa.Table('relationship_control', metadata, autoload_with=bind)
    events = sa.Table('relationship_intimacy_events', metadata, autoload_with=bind)
    if bind.scalar(sa.select(sa.func.count()).select_from(events).where(
        events.c.source == 'shop_restock', events.c.source_key.like('%:%'),
    )):
        raise RuntimeError('Retain per-slot restock receipts; restore application compatibility before downgrade')
    for row in bind.execute(sa.select(control.c.id, control.c.settings)).mappings():
        settings = dict(row['settings'] or {})
        settings.pop('restock_times', None)
        bind.execute(control.update().where(control.c.id == row['id']).values(settings=settings))
    # Prices remain operator-owned data, so do not restore obsolete prices.
