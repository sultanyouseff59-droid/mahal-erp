"""Phase 2D sales: sales_invoices + sales_invoice_lines.

ADDITIVE ONLY: creates the two sales tables; touches nothing existing. Hand-written to
mirror app/models/sales.py exactly (constraint names follow app/models/base.py).

Revision ID: 0007_sales
Revises: 0006_transfers_stocktake
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007_sales"
down_revision: Union[str, None] = "0006_transfers_stocktake"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def _id():
    return sa.Column("id", PK, autoincrement=True, nullable=False)


def _timestamps():
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def _fk_cols(table, fks):
    cols = [sa.Column(f"{name}_id", PK, nullable=False) for name, _ in fks]
    cons = [sa.ForeignKeyConstraint([f"{name}_id"], [f"{ref}.id"],
                                    name=op.f(f"fk_{table}_{name}_id_{ref}")) for name, ref in fks]
    return cols, cons


def upgrade() -> None:
    cols, cons = _fk_cols("sales_invoices", [("company", "companies"), ("warehouse", "warehouses"),
                                             ("created_by", "users")])
    op.create_table(
        "sales_invoices", _id(), *cols,
        sa.Column("number", sa.String(20), nullable=False),
        sa.Column("customer_name", sa.String(200), nullable=True),
        sa.Column("status", sa.String(20), server_default="posted", nullable=False),
        sa.Column("discount", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("total", sa.Numeric(12, 2), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("status IN ('posted')", name="sales_invoice_status_valid"),
        sa.CheckConstraint("discount >= 0", name="sales_invoice_discount_nonneg"),
        sa.CheckConstraint("total >= 0", name="sales_invoice_total_nonneg"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sales_invoices")),
        sa.UniqueConstraint("company_id", "number", name=op.f("uq_sales_invoices_company_id_number")),
        *cons,
    )
    op.create_index(op.f("ix_sales_invoices_company_id"), "sales_invoices", ["company_id"])
    op.create_index(op.f("ix_sales_invoices_warehouse_id"), "sales_invoices", ["warehouse_id"])

    cols, cons = _fk_cols("sales_invoice_lines", [("invoice", "sales_invoices"),
                                                  ("variant", "product_variants"),
                                                  ("move", "stock_moves")])
    op.create_table(
        "sales_invoice_lines", _id(), *cols,
        sa.Column("qty", sa.Numeric(12, 2), nullable=False),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("line_total", sa.Numeric(12, 2), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("qty > 0", name="sales_invoice_line_qty_positive"),
        sa.CheckConstraint("unit_price >= 0", name="sales_invoice_line_price_nonneg"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sales_invoice_lines")),
        *cons,
    )
    op.create_index(op.f("ix_sales_invoice_lines_invoice_id"), "sales_invoice_lines", ["invoice_id"])
    op.create_index(op.f("ix_sales_invoice_lines_variant_id"), "sales_invoice_lines", ["variant_id"])


def downgrade() -> None:
    op.drop_table("sales_invoice_lines")
    op.drop_table("sales_invoices")
