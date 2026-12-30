"""Estimated budgets per expense category and month."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0030_expense_budgets'
down_revision: Union[str, None] = '0029_expense_categories'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'expense_budgets',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('company_id', sa.Integer(), sa.ForeignKey('companies.id'), nullable=False, index=True),
        sa.Column('category', sa.String(100), nullable=False),
        sa.Column('month', sa.String(7), nullable=False, index=True),
        sa.Column('amount', sa.Numeric(12, 2), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint('company_id', 'category', 'month', name='expense_budget_unique'),
        sa.CheckConstraint('amount >= 0', name='expense_budget_amount_nonneg'),
    )


def downgrade() -> None:
    op.drop_table('expense_budgets')
