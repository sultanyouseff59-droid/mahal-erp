"""فايدة التقسيط وقيمة القسط على سطر الدفع في صفقة العربية.

Revision ID: 0073_car_deal_interest
Revises: 0072_car_deals
"""
import sqlalchemy as sa
from alembic import op

revision = "0073_car_deal_interest"
down_revision = "0072_car_deals"
branch_labels = None
depends_on = None


def _cols(t: str) -> set[str]:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns(t)}


def upgrade() -> None:
    have = _cols("car_deal_payments")
    if "interest" not in have:
        op.add_column("car_deal_payments", sa.Column("interest", sa.Numeric(14, 2), nullable=False, server_default="0"))
    if "instalment_amount" not in have:
        op.add_column("car_deal_payments", sa.Column("instalment_amount", sa.Numeric(14, 2)))


def downgrade() -> None:
    pass
