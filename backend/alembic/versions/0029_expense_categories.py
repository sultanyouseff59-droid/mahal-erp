"""Expense categories the shop names itself (no seeded list)."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0029_expense_categories'
down_revision: Union[str, None] = '0028_expense_register'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'expense_categories',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('company_id', sa.Integer(), sa.ForeignKey('companies.id'), nullable=False, index=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False, server_default='operational'),
        sa.Column('parent_id', sa.Integer(), sa.ForeignKey('expense_categories.id'), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint('company_id', 'name', name='expense_category_name_unique'),
    )


def downgrade() -> None:
    op.drop_table('expense_categories')
