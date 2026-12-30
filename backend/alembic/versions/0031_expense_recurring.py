"""Standing (recurring) expenses: a definition the shop posts by hand each month."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0031_expense_recurring'
down_revision: Union[str, None] = '0030_expense_budgets'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'expense_recurring',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('company_id', sa.Integer(), sa.ForeignKey('companies.id'), nullable=False, index=True),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('category', sa.String(100), nullable=True),
        sa.Column('amount', sa.Numeric(12, 2), nullable=False),
        sa.Column('note', sa.String(500), nullable=True),
        sa.Column('beneficiary', sa.String(150), nullable=True),
        sa.Column('kind', sa.String(20), nullable=False, server_default='operational'),
        sa.Column('pay_status', sa.String(20), nullable=False, server_default='paid'),
        sa.Column('payment_method_id', sa.Integer(), sa.ForeignKey('payment_methods.id'), nullable=True),
        sa.Column('branch_id', sa.Integer(), sa.ForeignKey('branches.id'), nullable=True),
        sa.Column('brand_id', sa.Integer(), sa.ForeignKey('brands.id'), nullable=True),
        sa.Column('day_of_month', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('last_posted_month', sa.String(7), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint('amount > 0', name='expense_recurring_amount_positive'),
        sa.CheckConstraint('day_of_month BETWEEN 1 AND 28', name='expense_recurring_day_range'),
    )


def downgrade() -> None:
    op.drop_table('expense_recurring')
