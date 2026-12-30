"""دفعات عمولات السماسرة: سجل كل دفعة بقيدها.

Revision ID: 0077_broker_commission_payments
Revises: 0076_treasury_transfers
"""
import sqlalchemy as sa
from alembic import op

revision = "0077_broker_commission_payments"
down_revision = "0076_treasury_transfers"
branch_labels = None
depends_on = None


def _tables() -> set:
    from sqlalchemy import inspect
    return set(inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    if "broker_commission_payments" not in _tables():
        op.create_table(
            "broker_commission_payments",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), nullable=False, index=True),
            sa.Column("broker_id", sa.Integer(), sa.ForeignKey("car_brokers.id"), nullable=False, index=True),
            sa.Column("deal_id", sa.Integer(), sa.ForeignKey("car_deals.id"), nullable=True, index=True),
            sa.Column("amount", sa.Numeric(14, 2), nullable=False),
            sa.Column("paid_on", sa.Date(), nullable=False),
            sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id"), nullable=False),
            sa.Column("note", sa.String(300), nullable=True),
            sa.Column("status", sa.String(20), nullable=False, server_default="posted"),
            sa.Column("entry_id", sa.Integer(), sa.ForeignKey("journal_entries.id"), nullable=True),
            sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )


def downgrade() -> None:
    if "broker_commission_payments" in _tables():
        op.drop_table("broker_commission_payments")
