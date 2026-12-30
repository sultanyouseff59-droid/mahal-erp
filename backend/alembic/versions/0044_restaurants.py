"""Tables, table orders and recipes for the restaurants module.

Three new tables. The sales invoice is untouched: an order points at the invoice the till
already created, so stock and revenue keep following the core rules.
"""
import sqlalchemy as sa
from alembic import op

revision = "0044_restaurants"
down_revision = "0043_electronics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from sqlalchemy import inspect
    tables = set(inspect(op.get_bind()).get_table_names())
    if "rest_tables" not in tables:
        op.create_table(
            "rest_tables",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(40), nullable=False, unique=True),
            sa.Column("area", sa.String(60), nullable=True),
            sa.Column("seats", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(10), nullable=False, server_default="free"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.CheckConstraint("status IN ('free', 'busy', 'reserved')", name="rest_table_status_valid"),
        )
    if "rest_orders" not in tables:
        op.create_table(
            "rest_orders",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("table_id", sa.Integer(), sa.ForeignKey("rest_tables.id"), nullable=False, index=True),
            sa.Column("invoice_id", sa.Integer(), sa.ForeignKey("sales_invoices.id"), nullable=True, index=True),
            sa.Column("guests", sa.Integer(), nullable=True),
            sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
    if "rest_recipes" not in tables:
        op.create_table(
            "rest_recipes",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False, index=True),
            sa.Column("component_variant_id", sa.Integer(), sa.ForeignKey("product_variants.id"), nullable=False, index=True),
            sa.Column("qty", sa.Numeric(12, 3), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    op.drop_table("rest_recipes")
    op.drop_table("rest_orders")
    op.drop_table("rest_tables")
