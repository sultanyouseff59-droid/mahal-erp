"""Phase 2F accounting: expenses table.

ADDITIVE ONLY: creates the expenses table; touches nothing existing. Hand-written to
mirror app/models/accounting.py exactly (constraint names follow app/models/base.py).

Revision ID: 0009_accounting
Revises: 0008_purchases
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009_accounting"
down_revision: Union[str, None] = "0008_purchases"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "expenses",
        sa.Column("id", PK, autoincrement=True, nullable=False),
        sa.Column("company_id", PK, nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("category", sa.String(100), nullable=True),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("created_by_id", PK, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount > 0", name="expense_amount_positive"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_expenses")),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_expenses_company_id_companies")),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], name=op.f("fk_expenses_created_by_id_users")),
    )
    op.create_index(op.f("ix_expenses_company_id"), "expenses", ["company_id"])


def downgrade() -> None:
    op.drop_table("expenses")
