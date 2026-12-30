"""Phase 2C inventory hardening + transfers and stocktakes.

- Widens the stock_moves kind check for transfer/sale/purchase (batch rebuild on SQLite,
  plain ALTER on PostgreSQL).
- Adds the on_hand >= 0 check on stock_balances: the concurrency guard that makes
  overselling impossible even when two requests race.
- Adds stock_transfers/stock_transfer_lines (paired moves) and stocktakes/stocktake_lines.

Existing rows are preserved; no data migration needed (all current kinds stay valid).

Revision ID: 0006_transfers_stocktake
Revises: 0005_inventory
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006_transfers_stocktake"
down_revision: Union[str, None] = "0005_inventory"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")

OLD_KINDS = "kind IN ('receive','issue','adjust')"
NEW_KINDS = "kind IN ('receive','issue','adjust','transfer','sale','purchase')"


def _id():
    return sa.Column("id", PK, autoincrement=True, nullable=False)


def _timestamps():
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def _fk_cols(table, fks, *, nullable=()):
    cols = [sa.Column(f"{name}_id", PK, nullable=name in nullable) for name, _ in fks]
    cons = [sa.ForeignKeyConstraint([f"{name}_id"], [f"{ref}.id"],
                                    name=op.f(f"fk_{table}_{name}_id_{ref}")) for name, ref in fks]
    return cols, cons


def upgrade() -> None:
    with op.batch_alter_table("stock_moves") as batch:
        batch.drop_constraint("stock_move_kind_valid", type_="check")
        batch.create_check_constraint("stock_move_kind_valid", sa.text(NEW_KINDS))
    with op.batch_alter_table("stock_balances") as batch:
        batch.create_check_constraint("stock_balance_on_hand_nonneg", sa.text("on_hand >= 0"))

    cols, cons = _fk_cols("stock_transfers", [("company", "companies"),
                                              ("from_warehouse", "warehouses"),
                                              ("to_warehouse", "warehouses"),
                                              ("created_by", "users")])
    op.create_table(
        "stock_transfers", _id(), *cols,
        sa.Column("note", sa.String(500), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("from_warehouse_id <> to_warehouse_id",
                           name="stock_transfer_distinct_warehouses"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_transfers")),
        *cons,
    )
    for col in ("company_id", "from_warehouse_id", "to_warehouse_id"):
        op.create_index(op.f(f"ix_stock_transfers_{col}"), "stock_transfers", [col])

    cols, cons = _fk_cols("stock_transfer_lines", [("transfer", "stock_transfers"),
                                                   ("variant", "product_variants"),
                                                   ("out_move", "stock_moves"),
                                                   ("in_move", "stock_moves")])
    op.create_table(
        "stock_transfer_lines", _id(), *cols,
        sa.Column("qty", sa.Numeric(12, 2), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("qty > 0", name="stock_transfer_line_qty_positive"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_transfer_lines")),
        *cons,
    )
    op.create_index(op.f("ix_stock_transfer_lines_transfer_id"), "stock_transfer_lines", ["transfer_id"])
    op.create_index(op.f("ix_stock_transfer_lines_variant_id"), "stock_transfer_lines", ["variant_id"])

    cols, cons = _fk_cols("stocktakes", [("company", "companies"), ("warehouse", "warehouses"),
                                         ("created_by", "users")])
    op.create_table(
        "stocktakes", _id(), *cols,
        sa.Column("note", sa.String(500), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stocktakes")),
        *cons,
    )
    op.create_index(op.f("ix_stocktakes_company_id"), "stocktakes", ["company_id"])
    op.create_index(op.f("ix_stocktakes_warehouse_id"), "stocktakes", ["warehouse_id"])

    cols, cons = _fk_cols("stocktake_lines", [("stocktake", "stocktakes"),
                                              ("variant", "product_variants"),
                                              ("move", "stock_moves")], nullable={"move"})
    op.create_table(
        "stocktake_lines", _id(), *cols,
        sa.Column("counted_qty", sa.Numeric(12, 2), nullable=False),
        sa.Column("system_qty", sa.Numeric(12, 2), nullable=False),
        sa.Column("delta", sa.Numeric(12, 2), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("counted_qty >= 0", name="stocktake_line_counted_nonneg"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stocktake_lines")),
        *cons,
    )
    op.create_index(op.f("ix_stocktake_lines_stocktake_id"), "stocktake_lines", ["stocktake_id"])
    op.create_index(op.f("ix_stocktake_lines_variant_id"), "stocktake_lines", ["variant_id"])


def downgrade() -> None:
    op.drop_table("stocktake_lines")
    op.drop_table("stocktakes")
    op.drop_table("stock_transfer_lines")
    op.drop_table("stock_transfers")
    with op.batch_alter_table("stock_balances") as batch:
        batch.drop_constraint("stock_balance_on_hand_nonneg", type_="check")
    with op.batch_alter_table("stock_moves") as batch:
        batch.drop_constraint("stock_move_kind_valid", type_="check")
        batch.create_check_constraint("stock_move_kind_valid", sa.text(OLD_KINDS))
