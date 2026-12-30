"""Landed cost per car: an expense on a car can be capitalised into its cost.

Existing rows default to capitalised=0 so nothing that was already recorded changes meaning or
gets counted twice. Additive only.
"""
import sqlalchemy as sa
from alembic import op

revision = "0051_car_landed_cost"
down_revision = "0050_free_car_status"
branch_labels = None
depends_on = None


def _cols() -> set[str]:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns("car_expenses")}


def upgrade() -> None:
    have = _cols()
    if "capitalised" not in have:
        op.add_column("car_expenses", sa.Column("capitalised", sa.Boolean, nullable=False, server_default="0"))
    if "paid_from" not in have:
        op.add_column("car_expenses", sa.Column("paid_from", sa.String(20), nullable=False, server_default="1000"))
    if "journal_id" not in have:
        op.add_column("car_expenses", sa.Column("journal_id", sa.Integer, nullable=True))


def downgrade() -> None:
    pass
