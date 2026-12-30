"""Accounting module: normal side on accounts, entry status/period/attachments, branch and cost
centre on lines, fiscal years and periods, cost centres, cheques and their events, account
mappings. Additive only: every new column has a safe default, and nothing existing changes value.
"""
import sqlalchemy as sa
from alembic import op

revision = "0055_accounting_module"
down_revision = "0054_plan_interest"
branch_labels = None
depends_on = None


def _tables() -> set[str]:
    from sqlalchemy import inspect
    return set(inspect(op.get_bind()).get_table_names())


def _cols(t: str) -> set[str]:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns(t)}


def upgrade() -> None:
    have = _cols("accounts")
    if "normal_side" not in have:
        op.add_column("accounts", sa.Column("normal_side", sa.String(6), nullable=True, server_default="debit"))
    have = _cols("journal_entries")
    for name, kind, default in [("status", sa.String(10), "posted"), ("period_id", sa.Integer, None),
                                ("attachment_count", sa.Integer, "0")]:
        if name not in have:
            op.add_column("journal_entries", sa.Column(name, kind, nullable=True, server_default=default))
    have = _cols("journal_lines")
    for name in ("branch_id", "cost_center_id"):
        if name not in have:
            op.add_column("journal_lines", sa.Column(name, sa.Integer, nullable=True))

    tables = _tables()
    if "fiscal_years" not in tables:
        op.create_table("fiscal_years",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("name", sa.String(40), nullable=False),
            sa.Column("starts_on", sa.Date, nullable=False),
            sa.Column("ends_on", sa.Date, nullable=False),
            sa.Column("status", sa.String(10), server_default="open"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)),
            sa.UniqueConstraint("company_id", "name", name="uq_fiscal_year_name"))
    if "fiscal_periods" not in tables:
        op.create_table("fiscal_periods",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("year_id", sa.Integer, sa.ForeignKey("fiscal_years.id"), nullable=False, index=True),
            sa.Column("month", sa.Integer, nullable=False),
            sa.Column("starts_on", sa.Date, nullable=False),
            sa.Column("ends_on", sa.Date, nullable=False),
            sa.Column("status", sa.String(10), server_default="open", index=True),
            sa.Column("closed_by_id", sa.Integer, sa.ForeignKey("users.id")),
            sa.Column("closed_at", sa.DateTime(timezone=True)),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)),
            sa.UniqueConstraint("company_id", "year_id", "month", name="uq_fiscal_period_month"))
    if "cost_centers" not in tables:
        op.create_table("cost_centers",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("code", sa.String(20), nullable=False),
            sa.Column("name", sa.String(120), nullable=False),
            sa.Column("branch_id", sa.Integer, sa.ForeignKey("branches.id"), index=True),
            sa.Column("is_active", sa.Boolean, server_default="1"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)),
            sa.UniqueConstraint("company_id", "code", name="uq_cost_center_code"))
    if "cheques" not in tables:
        op.create_table("cheques",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("direction", sa.String(4), nullable=False, index=True),
            sa.Column("number", sa.String(60)),
            sa.Column("bank", sa.String(120)),
            sa.Column("drawer", sa.String(150), nullable=False),
            sa.Column("customer_id", sa.Integer, sa.ForeignKey("customers.id"), index=True),
            sa.Column("supplier_id", sa.Integer, sa.ForeignKey("suppliers.id"), index=True),
            sa.Column("amount", sa.Numeric(14, 2), nullable=False),
            sa.Column("due_on", sa.Date, nullable=False, index=True),
            sa.Column("status", sa.String(20), server_default="postdated", index=True),
            sa.Column("method_id", sa.Integer, sa.ForeignKey("payment_methods.id")),
            sa.Column("note", sa.String(500)),
            sa.Column("settled_on", sa.Date),
            sa.Column("journal_id", sa.Integer, sa.ForeignKey("journal_entries.id")),
            sa.Column("created_by_id", sa.Integer, sa.ForeignKey("users.id")),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)),
            sa.CheckConstraint("direction IN ('in','out')", name="cheque_direction_valid"),
            sa.CheckConstraint("amount > 0", name="cheque_amount_positive"))
    if "cheque_events" not in tables:
        op.create_table("cheque_events",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("cheque_id", sa.Integer, sa.ForeignKey("cheques.id"), nullable=False, index=True),
            sa.Column("status", sa.String(20), nullable=False),
            sa.Column("happened_on", sa.Date, nullable=False),
            sa.Column("note", sa.String(300)),
            sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id")),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)))
    if "account_mappings" not in tables:
        op.create_table("account_mappings",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("key", sa.String(40), nullable=False),
            sa.Column("account_id", sa.Integer, sa.ForeignKey("accounts.id"), nullable=False),
            sa.Column("label_ar", sa.String(120), nullable=False),
            sa.Column("label_en", sa.String(120), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True)),
            sa.UniqueConstraint("company_id", "key", name="uq_account_mapping_key"))

    # Normal side for the accounts that already exist: debit for assets and expenses, credit for
    # liabilities, equity and revenue, except the two contra accounts that run the other way.
    op.execute("UPDATE accounts SET normal_side = CASE "
               "WHEN code IN ('1590','4100') THEN 'credit' "
               "WHEN type IN ('asset','expense') THEN 'debit' ELSE 'credit' END "
               "WHERE normal_side IS NULL OR normal_side = ''")
    op.execute("UPDATE accounts SET normal_side = 'debit' WHERE code = '4100'")
    op.execute("UPDATE accounts SET normal_side = 'credit' WHERE code = '1590'")
    # Existing entries are posted; their period is resolved on read.
    op.execute("UPDATE journal_entries SET status = 'posted' WHERE status IS NULL")


def downgrade() -> None:
    pass
