"""Add stable per-user relationship numbers."""
from alembic import op
import sqlalchemy as sa

revision = "20261115_109"
down_revision = "20261114_108"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("relationships", sa.Column("personal_number_a", sa.Integer(), nullable=True))
    op.add_column("relationships", sa.Column("personal_number_b", sa.Integer(), nullable=True))
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, user_a, user_b FROM relationships ORDER BY id")).mappings().all()
    counters = {}
    for row in rows:
        a_key, b_key = str(row["user_a"]), str(row["user_b"])
        counters[a_key] = counters.get(a_key, 0) + 1
        counters[b_key] = counters.get(b_key, 0) + 1
        conn.execute(
            sa.text("UPDATE relationships SET personal_number_a=:a, personal_number_b=:b WHERE id=:id"),
            {"a": counters[a_key], "b": counters[b_key], "id": row["id"]},
        )
    with op.batch_alter_table("relationships") as batch:
        batch.alter_column("personal_number_a", existing_type=sa.Integer(), nullable=False)
        batch.alter_column("personal_number_b", existing_type=sa.Integer(), nullable=False)


def downgrade():
    op.drop_column("relationships", "personal_number_b")
    op.drop_column("relationships", "personal_number_a")
