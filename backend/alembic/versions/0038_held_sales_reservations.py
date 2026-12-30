"""Held sales reserve stock: a sale held for a customer owns a reservation until it posts.

Adds stock_balances.reserved (the running total), sales_invoices.held_at and the status 'held',
and the stock_reservations table that records each promise against its sales line.
"""
import sqlalchemy as sa
from alembic import op

revision = "0038_held_sales_reservations"
down_revision = "0037_r82_fixes"
branch_labels = None
depends_on = None


def _insp():
    from sqlalchemy import inspect
    return inspect(op.get_bind())


def _has_col(table: str, col: str) -> bool:
    try:
        return any(c["name"] == col for c in _insp().get_columns(table))
    except Exception:
        return False


def upgrade() -> None:
    dialect = op.get_bind().dialect.name
    if not _has_col("stock_balances", "reserved"):
        _add_reserved(dialect)
    with op.batch_alter_table("sales_invoice_lines") as b:
        b.alter_column("move_id", existing_type=sa.Integer(), nullable=True)
    if not _has_col("sales_invoices", "held_at"):
        with op.batch_alter_table("sales_invoices") as b:
            b.add_column(sa.Column("held_at", sa.DateTime(timezone=True)))
            if dialect == "postgresql":
                b.drop_constraint("sales_invoice_status_valid", type_="check")
            b.create_check_constraint("sales_invoice_status_valid", "status IN ('held','posted','voided')")
    if "stock_reservations" not in _insp().get_table_names():
        _add_reservations()


def _add_reserved(dialect: str) -> None:
    with op.batch_alter_table("stock_balances") as b:
        b.add_column(sa.Column("reserved", sa.Numeric(12, 2), nullable=False, server_default="0"))
        # SQLite rebuilds the table from reflection, which does not carry the old CHECK over, so
        # both guards are written explicitly; PostgreSQL keeps the existing one and adds the new.
        if dialect != "postgresql":
            b.create_check_constraint("stock_balance_on_hand_nonneg", "on_hand >= 0")
        b.create_check_constraint("stock_balance_reserved_nonneg", "reserved >= 0")


def _add_reservations() -> None:
    op.create_table(
        "stock_reservations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), nullable=False, index=True),
        sa.Column("warehouse_id", sa.Integer(), sa.ForeignKey("warehouses.id"), nullable=False, index=True),
        sa.Column("variant_id", sa.Integer(), sa.ForeignKey("product_variants.id"), nullable=False, index=True),
        sa.Column("sales_invoice_id", sa.Integer(), sa.ForeignKey("sales_invoices.id"), nullable=False, index=True),
        sa.Column("sales_line_id", sa.Integer(), sa.ForeignKey("sales_invoice_lines.id"), nullable=False, index=True),
        sa.Column("qty", sa.Numeric(12, 2), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="held"),
        sa.Column("released_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("sales_line_id", name="uq_stock_reservation_line"),
        sa.CheckConstraint("qty > 0", name="stock_reservation_qty_positive"),
        sa.CheckConstraint("status IN ('held','consumed','released')", name="stock_reservation_status_valid"),
    )


def downgrade() -> None:
    op.drop_table("stock_reservations")
    with op.batch_alter_table("sales_invoices") as b:
        b.drop_column("held_at")
    with op.batch_alter_table("stock_balances") as b:
        b.drop_column("reserved")
