"""إلغاء مرتجع مورد: عمود وقت الإلغاء ومين لغاه والسبب — المرتجع بيفضل في السجل.

Revision ID: 0093_purchase_return_cancel
Revises: 0092_car_status_before_return
"""
import sqlalchemy as sa
from alembic import op

revision = "0093_purchase_return_cancel"
down_revision = "0092_car_status_before_return"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "purchase_returns" not in insp.get_table_names():
        return
    have = {c["name"] for c in insp.get_columns("purchase_returns")}
    if "canceled_at" not in have:
        op.add_column("purchase_returns", sa.Column("canceled_at", sa.DateTime(), nullable=True))
    if "canceled_by_id" not in have:
        op.add_column("purchase_returns", sa.Column("canceled_by_id", sa.Integer(), nullable=True))
    if "cancel_reason" not in have:
        op.add_column("purchase_returns", sa.Column("cancel_reason", sa.String(300), nullable=True))


def downgrade() -> None:
    pass
