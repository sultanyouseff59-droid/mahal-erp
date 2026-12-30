"""r82: the fourteen fixes from the shop owner's report

- customers.opening_balance (the model always had it; no migration ever created it, so adding a
  customer failed on a brand new install);
- sales_invoices.client_key: one key per cart, so a double click on «إتمام البيع» returns the
  invoice that was already saved instead of a second sale or an English error;
- stock_transfers states: a transfer is dispatched first and received later, so the books never
  say goods arrived before they did. Existing transfers stay 'received' (they already moved stock).

Revision ID: 0037_r82_fixes
Revises: 0036_user_ui_layouts
"""
from alembic import op
import sqlalchemy as sa

revision = "0037_r82_fixes"
down_revision = "0036_user_ui_layouts"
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
    if not _has_col("customers", "opening_balance"):
        with op.batch_alter_table("customers") as b:
            b.add_column(sa.Column("opening_balance", sa.Numeric(12, 2), nullable=False, server_default="0"))
    if not _has_col("sales_invoices", "client_key"):
        with op.batch_alter_table("sales_invoices") as b:
            b.add_column(sa.Column("client_key", sa.String(64)))
    try:
        idx = {i["name"] for i in _insp().get_indexes("sales_invoices")}
    except Exception:
        idx = set()
    if "ix_sales_invoices_client_key" not in idx:
        op.create_index("ix_sales_invoices_client_key", "sales_invoices", ["company_id", "client_key"], unique=True)
    if not _has_col("stock_transfers", "status"):
        with op.batch_alter_table("stock_transfers") as b:
            b.add_column(sa.Column("status", sa.String(20), nullable=False, server_default="received"))
            b.add_column(sa.Column("received_at", sa.DateTime(timezone=True)))
            b.add_column(sa.Column("received_by_id", sa.Integer()))
            b.add_column(sa.Column("cancelled_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    with op.batch_alter_table("stock_transfers") as b:
        b.drop_column("cancelled_at")
        b.drop_column("received_by_id")
        b.drop_column("received_at")
        b.drop_column("status")
    op.drop_index("ix_sales_invoices_client_key", table_name="sales_invoices")
    with op.batch_alter_table("sales_invoices") as b:
        b.drop_column("client_key")
    with op.batch_alter_table("customers") as b:
        b.drop_column("opening_balance")
