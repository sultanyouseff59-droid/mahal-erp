"""عمود الحالة السابقة للعربية: مرتجع المورد بيسحبها من المخزن، ولازم الحالة ترجع لو اترجّع.

Revision ID: 0092_car_status_before_return
Revises: 0091_profile_accounts_guard
"""
import sqlalchemy as sa
from alembic import op

revision = "0092_car_status_before_return"
down_revision = "0091_profile_accounts_guard"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "car_details" not in insp.get_table_names():
        return
    have = {c["name"] for c in insp.get_columns("car_details")}
    if "status_before_return" not in have:
        op.add_column("car_details", sa.Column("status_before_return", sa.String(60), nullable=True))


def downgrade() -> None:
    pass
