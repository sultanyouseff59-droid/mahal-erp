"""شاشة بيع العربية بمراحلها: car_deals + car_deal_payments + car_deliveries، وخانات العميل.

زيادة صافية: مفيش أي تغيير في جدول موجود غير أعمدة جديدة nullable على customers.
الفلوس والقيود لسه بترحّل من مسار البيع الموجود (sell_car / make_contract).

Revision ID: 0072_car_deals
Revises: 0071_company_owned_tables
"""
import sqlalchemy as sa
from alembic import op

revision = "0072_car_deals"
down_revision = "0071_company_owned_tables"
branch_labels = None
depends_on = None


def _has(t: str) -> bool:
    from sqlalchemy import inspect
    return t in inspect(op.get_bind()).get_table_names()


def _cols(t: str) -> set[str]:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns(t)}


def upgrade() -> None:
    if not _has("car_deals"):
        op.create_table(
            "car_deals",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False, index=True),
            sa.Column("customer_id", sa.Integer, sa.ForeignKey("customers.id"), index=True),
            sa.Column("customer_name", sa.String(200)),
            sa.Column("customer_phone", sa.String(50)),
            sa.Column("customer_phone2", sa.String(50)),
            sa.Column("customer_national_id", sa.String(40)),
            sa.Column("customer_address", sa.String(300)),
            sa.Column("customer_email", sa.String(120)),
            sa.Column("customer_kind", sa.String(20)),
            sa.Column("customer_source", sa.String(60)),
            sa.Column("salesperson", sa.String(120)),
            sa.Column("car_kind", sa.String(10), nullable=False, server_default="used"),
            sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
            sa.Column("payment_status", sa.String(20), nullable=False, server_default="unpaid"),
            sa.Column("delivery_status", sa.String(20), nullable=False, server_default="pending"),
            sa.Column("asking_price", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("agreed_price", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("discount", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("discount_reason", sa.String(200)),
            sa.Column("extra_fees", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("broker_commission", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("salesperson_commission", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("min_price", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("price_before", sa.Numeric(14, 2)),
            sa.Column("price_after", sa.Numeric(14, 2)),
            sa.Column("below_min", sa.Boolean, nullable=False, server_default="0"),
            sa.Column("approved_by_id", sa.Integer),
            sa.Column("approved_at", sa.DateTime),
            sa.Column("tradein_value", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("tradein_fair", sa.Numeric(14, 2)),
            sa.Column("tradein_approved_by_id", sa.Integer),
            sa.Column("tradein_approved_at", sa.DateTime),
            sa.Column("tradein_json", sa.Text),
            sa.Column("invoice_id", sa.Integer, sa.ForeignKey("sales_invoices.id"), index=True),
            sa.Column("plan_id", sa.Integer),
            sa.Column("sale_contract_id", sa.Integer),
            sa.Column("note", sa.String(500)),
            sa.Column("created_by_id", sa.Integer),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
    if not _has("car_deal_payments"):
        op.create_table(
            "car_deal_payments",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("deal_id", sa.Integer, sa.ForeignKey("car_deals.id"), nullable=False, index=True),
            sa.Column("kind", sa.String(20), nullable=False, server_default="cash"),
            sa.Column("method_code", sa.String(30)),
            sa.Column("amount", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("bank_name", sa.String(120)),
            sa.Column("reference", sa.String(120)),
            sa.Column("cheque_no", sa.String(60)),
            sa.Column("cheque_bank", sa.String(120)),
            sa.Column("cheque_due_on", sa.Date),
            sa.Column("card_ref", sa.String(120)),
            sa.Column("finance_entity", sa.String(120)),
            sa.Column("finance_ref", sa.String(120)),
            sa.Column("instalment_months", sa.Integer),
            sa.Column("instalment_first_due", sa.Date),
            sa.Column("collected", sa.Boolean, nullable=False, server_default="0"),
            sa.Column("collected_on", sa.Date),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
    if not _has("car_deliveries"):
        op.create_table(
            "car_deliveries",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("deal_id", sa.Integer, sa.ForeignKey("car_deals.id"), nullable=False, unique=True, index=True),
            sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False, index=True),
            sa.Column("receiver_name", sa.String(200)),
            sa.Column("delivered_at", sa.DateTime),
            sa.Column("odometer_km", sa.Numeric(12, 1)),
            sa.Column("car_condition", sa.String(300)),
            sa.Column("keys_count", sa.Integer),
            sa.Column("documents", sa.Text),
            sa.Column("accessories", sa.Text),
            sa.Column("photos", sa.Text),
            sa.Column("customer_signature", sa.String(200)),
            sa.Column("staff_signature", sa.String(200)),
            sa.Column("note", sa.String(500)),
            sa.Column("created_by_id", sa.Integer),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
    if _has("customers"):
        have = _cols("customers")
        for name, col in (
            ("phone2", sa.Column("phone2", sa.String(50))),
            ("national_id", sa.Column("national_id", sa.String(40))),
            ("email", sa.Column("email", sa.String(120))),
            ("address", sa.Column("address", sa.String(300))),
            ("kind", sa.Column("kind", sa.String(20))),
            ("source", sa.Column("source", sa.String(60))),
            ("owner_employee", sa.Column("owner_employee", sa.String(120))),
        ):
            if name not in have:
                op.add_column("customers", col)


def downgrade() -> None:
    for t in ("car_deliveries", "car_deal_payments", "car_deals"):
        if _has(t):
            op.drop_table(t)
