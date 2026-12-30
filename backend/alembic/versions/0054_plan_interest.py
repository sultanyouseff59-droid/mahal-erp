"""Optional interest on a car installment plan (percentage or flat, on the balance or per year).

Existing plans keep interest_mode='none' and their parts keep principal=amount, interest=0, so
nothing that already exists changes value.
"""
import sqlalchemy as sa
from alembic import op

revision = "0054_plan_interest"
down_revision = "0053_car_installments"
branch_labels = None
depends_on = None


def _cols(t: str) -> set[str]:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns(t)}


def upgrade() -> None:
    have = _cols("car_installment_plans")
    add = [("interest_mode", sa.String(8), "none"), ("interest_value", sa.Numeric(14, 2), "0"),
           ("interest_basis", sa.String(8), "total"), ("interest_amount", sa.Numeric(14, 2), "0"),
           ("financed_total", sa.Numeric(14, 2), "0"), ("total_payable", sa.Numeric(14, 2), "0"),
           ("journal_id", sa.Integer, None)]
    for name, kind, default in add:
        if name not in have:
            op.add_column("car_installment_plans",
                          sa.Column(name, kind, nullable=True, server_default=default))
    hp = _cols("car_installment_parts")
    if "principal" not in hp:
        op.add_column("car_installment_parts", sa.Column("principal", sa.Numeric(14, 2), nullable=True))
    if "interest" not in hp:
        op.add_column("car_installment_parts", sa.Column("interest", sa.Numeric(14, 2), nullable=True))


def downgrade() -> None:
    pass
