"""Installment sales for a car: a plan (total, down payment, months) and its parts (monthly
installments and post-dated cheques). Additive only."""
import sqlalchemy as sa
from alembic import op

revision = "0053_car_installments"
down_revision = "0052_car_commission_aging"
branch_labels = None
depends_on = None


def _has(t: str) -> bool:
    from sqlalchemy import inspect
    return t in inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    if not _has("car_installment_plans"):
        op.create_table(
            "car_installment_plans",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False, index=True),
            sa.Column("customer_name", sa.String(120), nullable=False),
            sa.Column("customer_phone", sa.String(40)),
            sa.Column("total", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("down_payment", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("months", sa.Integer, nullable=False, server_default="1"),
            sa.Column("starts_on", sa.Date),
            sa.Column("note", sa.String(300)),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
    if not _has("car_installment_parts"):
        op.create_table(
            "car_installment_parts",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("plan_id", sa.Integer, sa.ForeignKey("car_installment_plans.id"), nullable=False, index=True),
            sa.Column("due_on", sa.Date, nullable=False),
            sa.Column("amount", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("kind", sa.String(12), nullable=False, server_default="installment"),
            sa.Column("cheque_no", sa.String(40)),
            sa.Column("bank", sa.String(80)),
            sa.Column("paid_on", sa.Date),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )


def downgrade() -> None:
    pass
