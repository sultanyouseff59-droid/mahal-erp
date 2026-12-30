"""Phase 2E purchases: purchase_invoices + purchase_invoice_lines.

ADDITIVE ONLY: creates the two purchase tables; touches nothing existing. Hand-written to
mirror app/models/purchases.py exactly (constraint names follow app/models/base.py).

Revision ID: 0008_purchases
Revises: 0007_sales
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008_purchases"
down_revision: Union[str, None] = "0007_sales"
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
    cols, cons = _fk_cols("purchase_invoices", [("company", "companies"), ("warehouse", "warehouses"),
                                                ("created_by", "users")])
    op.create_table(
        "purchase_invoices", _id(), *cols,
        sa.Column("number", sa.String(20), nullable=False),
        sa.Column("supplier_name", sa.String(200), nullable=True),
        sa.Column("status", sa.String(20), server_default="posted", nullable=False),
        sa.Column("total", sa.Numeric(12, 2), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("status IN ('posted')", name="purchase_invoice_status_valid"),
        sa.CheckConstraint("total >= 0", name="purchase_invoice_total_nonneg"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_invoices")),
        sa.UniqueConstraint("company_id", "number", name=op.f("uq_purchase_invoices_company_id_number")),
        *cons,
    )
    op.create_index(op.f("ix_purchase_invoices_company_id"), "purchase_invoices", ["company_id"])
    op.create_index(op.f("ix_purchase_invoices_warehouse_id"), "purchase_invoices", ["warehouse_id"])

    cols, cons = _fk_cols("purchase_invoice_lines", [("invoice", "purchase_invoices"),
                                                     ("variant", "product_variants"),
                                                     ("move", "stock_moves")])
    op.create_table(
        "purchase_invoice_lines", _id(), *cols,
        sa.Column("qty", sa.Numeric(12, 2), nullable=False),
        sa.Column("unit_cost", sa.Numeric(12, 2), nullable=False),
        sa.Column("line_total", sa.Numeric(12, 2), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("qty > 0", name="purchase_invoice_line_qty_positive"),
        sa.CheckConstraint("unit_cost >= 0", name="purchase_invoice_line_cost_nonneg"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_invoice_lines")),
        *cons,
    )
    op.create_index(op.f("ix_purchase_invoice_lines_invoice_id"), "purchase_invoice_lines", ["invoice_id"])
    op.create_index(op.f("ix_purchase_invoice_lines_variant_id"), "purchase_invoice_lines", ["variant_id"])


def downgrade() -> None:
    op.drop_table("purchase_invoice_lines")
    op.drop_table("purchase_invoices")
