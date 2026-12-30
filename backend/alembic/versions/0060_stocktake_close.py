"""car_stocktakes: مين قفل الجرد وقيمة العجز

Revision ID: 0060_stocktake_close
Revises: 0059_account_source_locked
"""
import sqlalchemy as sa
from alembic import op

revision = "0060_stocktake_close"
down_revision = "0059_account_source_locked"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("car_stocktakes", sa.Column("closed_by_id", sa.Integer(), nullable=True))
    op.add_column("car_stocktakes", sa.Column("closed_by_name", sa.String(120), nullable=True))
    op.add_column("car_stocktakes", sa.Column("shortage_value", sa.Numeric(14, 2), nullable=True))


def downgrade() -> None:
    op.drop_column("car_stocktakes", "shortage_value")
    op.drop_column("car_stocktakes", "closed_by_name")
    op.drop_column("car_stocktakes", "closed_by_id")
