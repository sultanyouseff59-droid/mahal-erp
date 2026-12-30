"""Phase 2B inventory core: stock_moves (append-only ledger) and stock_balances.

ADDITIVE ONLY: creates the two inventory tables; touches nothing existing. Hand-written to
mirror app/models/inventory.py exactly (constraint names follow app/models/base.py).

Revision ID: 0005_inventory
Revises: 0004_products
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_inventory"
down_revision: Union[str, None] = "0004_products"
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
    idx = [f"ix_{table}_{name}_id" for name, _ in fks]
    return cols, cons, idx


def upgrade() -> None:
    cols, cons, _ = _fk_cols("stock_moves", [("company", "companies"), ("warehouse", "warehouses"),
                                             ("variant", "product_variants"), ("created_by", "users")])
    op.create_table(
        "stock_moves", _id(), *cols,
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("qty", sa.Numeric(12, 2), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("kind IN ('receive','issue','adjust')", name="stock_move_kind_valid"),
        sa.CheckConstraint("qty <> 0", name="stock_move_qty_nonzero"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_moves")),
        *cons,
    )
    op.create_index(op.f("ix_stock_moves_company_id"), "stock_moves", ["company_id"])
    op.create_index(op.f("ix_stock_moves_warehouse_id"), "stock_moves", ["warehouse_id"])
    op.create_index(op.f("ix_stock_moves_variant_id"), "stock_moves", ["variant_id"])

    cols, cons, _ = _fk_cols("stock_balances", [("company", "companies"), ("warehouse", "warehouses"),
                                                ("variant", "product_variants")])
    op.create_table(
        "stock_balances", _id(), *cols,
        sa.Column("on_hand", sa.Numeric(12, 2), server_default="0", nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_balances")),
        sa.UniqueConstraint("warehouse_id", "variant_id", name=op.f("uq_stock_balances_warehouse_id_variant_id")),
        *cons,
    )
    op.create_index(op.f("ix_stock_balances_company_id"), "stock_balances", ["company_id"])
    op.create_index(op.f("ix_stock_balances_warehouse_id"), "stock_balances", ["warehouse_id"])
    op.create_index(op.f("ix_stock_balances_variant_id"), "stock_balances", ["variant_id"])


def downgrade() -> None:
    op.drop_table("stock_balances")
    op.drop_table("stock_moves")
