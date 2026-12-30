"""ضمان العربية بعد البيع.

Revision ID: 0078_car_warranties
Revises: 0077_broker_commission_payments
"""
import sqlalchemy as sa
from alembic import op

revision = "0078_car_warranties"
down_revision = "0077_broker_commission_payments"
branch_labels = None
depends_on = None


def _tables() -> set:
    from sqlalchemy import inspect
    return set(inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    if "car_warranties" not in _tables():
        op.create_table(
            "car_warranties",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False, index=True),
            sa.Column("deal_id", sa.Integer(), sa.ForeignKey("car_deals.id"), nullable=True, index=True),
            sa.Column("customer_name", sa.String(160), nullable=True),
            sa.Column("starts_on", sa.Date(), nullable=False),
            sa.Column("months", sa.Integer(), nullable=False, server_default="12"),
            sa.Column("km_limit", sa.Numeric(14, 2), nullable=True),
            sa.Column("provider", sa.String(160), nullable=True),
            sa.Column("note", sa.String(300), nullable=True),
            sa.Column("status", sa.String(20), nullable=False, server_default="active"),
            sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )


def downgrade() -> None:
    if "car_warranties" in _tables():
        op.drop_table("car_warranties")
