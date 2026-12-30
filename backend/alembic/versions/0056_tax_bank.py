"""Sales tax on invoices, and bank reconciliation tables.

Tax is off by default: existing invoices keep tax_total = 0 and post exactly as before.
"""
import sqlalchemy as sa
from alembic import op

revision = "0056_tax_bank"
down_revision = "0055_accounting_module"
branch_labels = None
depends_on = None


def _cols(t: str) -> set[str]:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns(t)}


def _tables() -> set[str]:
    from sqlalchemy import inspect
    return set(inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    if "tax_total" not in _cols("sales_invoices"):
        op.add_column("sales_invoices", sa.Column("tax_total", sa.Numeric(12, 2), nullable=True, server_default="0"))
    tables = _tables()
    if "bank_statement_lines" not in tables:
        op.create_table("bank_statement_lines",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("account_id", sa.Integer, sa.ForeignKey("accounts.id"), nullable=False, index=True),
            sa.Column("statement_date", sa.Date, nullable=False, index=True),
            sa.Column("description", sa.String(300)),
            sa.Column("money_in", sa.Numeric(14, 2), server_default="0"),
            sa.Column("money_out", sa.Numeric(14, 2), server_default="0"),
            sa.Column("journal_line_id", sa.Integer, sa.ForeignKey("journal_lines.id"), index=True),
            sa.Column("ignored", sa.Boolean, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)))
    if "bank_reconciliations" not in tables:
        op.create_table("bank_reconciliations",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("account_id", sa.Integer, sa.ForeignKey("accounts.id"), nullable=False, index=True),
            sa.Column("starts_on", sa.Date, nullable=False),
            sa.Column("ends_on", sa.Date, nullable=False),
            sa.Column("book_balance", sa.Numeric(14, 2), server_default="0"),
            sa.Column("statement_balance", sa.Numeric(14, 2), server_default="0"),
            sa.Column("difference", sa.Numeric(14, 2), server_default="0"),
            sa.Column("closed_by_id", sa.Integer, sa.ForeignKey("users.id")),
            sa.Column("closed_at", sa.DateTime(timezone=True)),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    pass
