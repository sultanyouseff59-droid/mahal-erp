"""عروض الأسعار والسماسرة: car_quotes + car_brokers + broker_id على car_deals.

زيادة صافية: جدولين جديدين وعمود اختياري واحد.

Revision ID: 0074_car_quotes_brokers
Revises: 0073_car_deal_interest
"""
import sqlalchemy as sa
from alembic import op

revision = "0074_car_quotes_brokers"
down_revision = "0073_car_deal_interest"
branch_labels = None
depends_on = None


def _has(t: str) -> bool:
    from sqlalchemy import inspect
    return t in inspect(op.get_bind()).get_table_names()


def _cols(t: str) -> set[str]:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns(t)}


def upgrade() -> None:
    if not _has("car_brokers"):
        op.create_table(
            "car_brokers",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("name", sa.String(160), nullable=False),
            sa.Column("phone", sa.String(50)),
            sa.Column("phone2", sa.String(50)),
            sa.Column("national_id", sa.String(40)),
            sa.Column("address", sa.String(300)),
            sa.Column("note", sa.String(500)),
            sa.Column("commission_kind", sa.String(20), nullable=False, server_default="fixed"),
            sa.Column("commission_value", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("is_active", sa.Boolean, nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
    if not _has("car_quotes"):
        op.create_table(
            "car_quotes",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("number", sa.String(40), index=True),
            sa.Column("product_id", sa.Integer, sa.ForeignKey("products.id"), nullable=False, index=True),
            sa.Column("customer_id", sa.Integer, sa.ForeignKey("customers.id"), index=True),
            sa.Column("customer_name", sa.String(200)),
            sa.Column("customer_phone", sa.String(50)),
            sa.Column("customer_national_id", sa.String(40)),
            sa.Column("customer_address", sa.String(300)),
            sa.Column("broker_id", sa.Integer, sa.ForeignKey("car_brokers.id"), index=True),
            sa.Column("asking_price", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("agreed_price", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("discount", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("extra_fees", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("net_total", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("valid_until", sa.Date),
            sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
            sa.Column("note", sa.String(500)),
            sa.Column("converted_deal_id", sa.Integer),
            sa.Column("created_by_id", sa.Integer),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
    if "broker_id" not in _cols("car_deals"):
        op.add_column("car_deals", sa.Column("broker_id", sa.Integer, nullable=True))


def downgrade() -> None:
    pass
