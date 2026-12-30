"""employee custody: money handed over (an advance on 1400) and the returns that settle it

Revision ID: 0034_employee_custody
Revises: 0033_expense_approvals
"""
from alembic import op
import sqlalchemy as sa

revision = "0034_employee_custody"
down_revision = "0033_expense_approvals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "employee_custodies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("custody_date", sa.Date(), nullable=False),
        sa.Column("payment_method_id", sa.Integer(), sa.ForeignKey("payment_methods.id"), nullable=True),
        sa.Column("wallet_id", sa.Integer(), sa.ForeignKey("wallets.id"), nullable=True),
        sa.Column("description", sa.String(300), nullable=True),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("attachment_filename", sa.String(255), nullable=True),
        sa.Column("attachment_mime", sa.String(100), nullable=True),
        sa.Column("attachment_size", sa.Integer(), nullable=True),
        sa.Column("attachment_stored_name", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount > 0", name="custody_amount_positive"),
    )
    op.create_index("ix_employee_custodies_company_id", "employee_custodies", ["company_id"])
    op.create_index("ix_employee_custodies_user_id", "employee_custodies", ["user_id"])
    op.create_index("ix_employee_custodies_wallet_id", "employee_custodies", ["wallet_id"])
    op.create_table(
        "custody_settlements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("custody_id", sa.Integer(), sa.ForeignKey("employee_custodies.id"), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("settled_on", sa.Date(), nullable=False),
        sa.Column("note", sa.String(300), nullable=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount > 0", name="settlement_amount_positive"),
    )
    op.create_index("ix_custody_settlements_company_id", "custody_settlements", ["company_id"])
    op.create_index("ix_custody_settlements_custody_id", "custody_settlements", ["custody_id"])


def downgrade() -> None:
    op.drop_table("custody_settlements")
    op.drop_table("employee_custodies")
