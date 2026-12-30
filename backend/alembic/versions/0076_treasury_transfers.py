"""خزائن: تحويل بين الخزائن + نوع الخزينة.

- جدول treasury_transfers: سجل كل تحويل (من/إلى/المبلغ/السبب/التاريخ/القيد).
- عمود accounts.cash_kind: نوع الخزينة (cash / bank / wallet) عشان شاشة الإدارة تعرضه.

Revision ID: 0076_treasury_transfers
Revises: 0075_contract_terms
"""
import sqlalchemy as sa
from alembic import op

revision = "0076_treasury_transfers"
down_revision = "0075_contract_terms"
branch_labels = None
depends_on = None


def _cols(t: str) -> set:
    from sqlalchemy import inspect
    return {c["name"] for c in inspect(op.get_bind()).get_columns(t)}


def _tables() -> set:
    from sqlalchemy import inspect
    return set(inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    if "cash_kind" not in _cols("accounts"):
        op.add_column("accounts", sa.Column("cash_kind", sa.String(10), nullable=True))
    if "treasury_transfers" not in _tables():
        op.create_table(
            "treasury_transfers",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("from_account_id", sa.Integer(), sa.ForeignKey("accounts.id"), nullable=False, index=True),
            sa.Column("to_account_id", sa.Integer(), sa.ForeignKey("accounts.id"), nullable=False, index=True),
            sa.Column("amount", sa.Numeric(12, 2), nullable=False),
            sa.Column("moved_on", sa.Date(), nullable=False),
            sa.Column("reason", sa.String(300), nullable=True),
            sa.Column("status", sa.String(20), nullable=False, server_default="posted"),
            sa.Column("entry_id", sa.Integer(), sa.ForeignKey("journal_entries.id"), nullable=True),
            sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )


def downgrade() -> None:
    if "treasury_transfers" in _tables():
        op.drop_table("treasury_transfers")
    if "cash_kind" in _cols("accounts"):
        op.drop_column("accounts", "cash_kind")
