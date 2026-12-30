"""Commission on a car + the aging threshold setting.

commission_amount is deducted from the car's profit; commission_to is free text (broker name or
salesperson). Aging days live in app_settings so a shop can set its own threshold.
"""
import sqlalchemy as sa
from alembic import op

revision = "0052_car_commission_aging"
down_revision = "0051_car_landed_cost"
branch_labels = None
depends_on = None


def _cols() -> set[str]:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns("car_details")}


def upgrade() -> None:
    have = _cols()
    if "commission_amount" not in have:
        op.add_column("car_details", sa.Column("commission_amount", sa.Numeric(14, 2), nullable=True))
    if "commission_to" not in have:
        op.add_column("car_details", sa.Column("commission_to", sa.String(120), nullable=True))


def downgrade() -> None:
    pass
