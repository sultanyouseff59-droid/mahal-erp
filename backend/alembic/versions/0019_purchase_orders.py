"""Purchase orders (before goods arrive)

Adds two NEW tables. No existing table or row is changed.

Revision ID: 0019_purchase_orders
Revises: 0018_product_image
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0019_purchase_orders'
down_revision: Union[str, None] = '0018_product_image'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    ts = lambda: [sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
                  sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)]
    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("company_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("number", sa.String(20), nullable=False),
        sa.Column("warehouse_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), sa.ForeignKey("warehouses.id"), nullable=False),
        sa.Column("supplier_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), sa.ForeignKey("suppliers.id"), nullable=True),
        sa.Column("supplier_name", sa.String(200), nullable=True),
        sa.Column("status", sa.String(20), server_default="draft", nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("created_by_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), sa.ForeignKey("users.id"), nullable=False),
        *ts(),
        sa.UniqueConstraint("company_id", "number"),
        sa.CheckConstraint("status IN ('draft','ordered','received','cancelled')", name="purchase_order_status_valid"),
    )
    op.create_index("ix_purchase_orders_company_id", "purchase_orders", ["company_id"])
    op.create_index("ix_purchase_orders_warehouse_id", "purchase_orders", ["warehouse_id"])
    op.create_index("ix_purchase_orders_supplier_id", "purchase_orders", ["supplier_id"])
    op.create_table(
        "purchase_order_lines",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True, autoincrement=True),
        sa.Column("order_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), sa.ForeignKey("purchase_orders.id"), nullable=False),
        sa.Column("variant_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), sa.ForeignKey("product_variants.id"), nullable=False),
        sa.Column("qty_ordered", sa.Numeric(12, 2), nullable=False),
        sa.Column("qty_received", sa.Numeric(12, 2), server_default="0", nullable=False),
        *ts(),
        sa.UniqueConstraint("order_id", "variant_id"),
        sa.CheckConstraint("qty_ordered > 0", name="purchase_order_line_qty_positive"),
        sa.CheckConstraint("qty_received >= 0", name="purchase_order_line_received_nonneg"),
    )
    op.create_index("ix_purchase_order_lines_order_id", "purchase_order_lines", ["order_id"])
    op.create_index("ix_purchase_order_lines_variant_id", "purchase_order_lines", ["variant_id"])


def downgrade() -> None:
    op.drop_table("purchase_order_lines")
    op.drop_table("purchase_orders")
