"""عقد بيع العربية: جدول جديد بس (car_sale_contracts).

زيادة صافية: مفيش أي تغيير في جدول موجود، والفاتورة والقيد زي ما هما. العقد بيحمل بيانات
المشتري والعربية والشروط والخانات الحرة اللي بيكتبها صاحب المعرض.

Revision ID: 0069_car_sale_contracts
Revises: 0068_installment_reminder
"""
import sqlalchemy as sa
from alembic import op

revision = "0069_car_sale_contracts"
down_revision = "0068_installment_reminder"
branch_labels = None
depends_on = None


def _has(t: str) -> bool:
    from sqlalchemy import inspect
    return t in inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    if _has("car_sale_contracts"):
        return
    op.create_table(
        "car_sale_contracts",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("number", sa.String(40), index=True),
        sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False, index=True),
        sa.Column("sale_invoice_id", sa.Integer, sa.ForeignKey("sales_invoices.id"), index=True),
        sa.Column("plan_id", sa.Integer),
        sa.Column("issued_on", sa.Date),
        sa.Column("buyer_name", sa.String(120)),
        sa.Column("buyer_national_id", sa.String(40)),
        sa.Column("buyer_address", sa.String(300)),
        sa.Column("buyer_phone", sa.String(40)),
        sa.Column("car_make", sa.String(80)),
        sa.Column("car_model", sa.String(80)),
        sa.Column("car_year", sa.Integer),
        sa.Column("car_color", sa.String(60)),
        sa.Column("car_chassis", sa.String(60)),
        sa.Column("car_engine", sa.String(60)),
        sa.Column("car_plate", sa.String(40)),
        sa.Column("car_code", sa.String(60)),
        sa.Column("price", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("deposit", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("tradein_value", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("method_code", sa.String(30)),
        sa.Column("months", sa.Integer),
        sa.Column("interest_amount", sa.Numeric(14, 2)),
        sa.Column("total_payable", sa.Numeric(14, 2)),
        sa.Column("extras", sa.Text),
        sa.Column("note", sa.String(500)),
        sa.Column("created_by_id", sa.Integer),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    pass
