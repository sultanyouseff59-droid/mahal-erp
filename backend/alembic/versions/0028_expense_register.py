"""Expenses become a register: payment status, beneficiary, kind, branch/brand, tax, due date and a code.

The three headline numbers on the expenses dashboard (approved / pending / paid) are real
states of a posted expense, not decoration: an expense paid straight from the treasury is
'paid', one recorded as owed to a beneficiary is 'pending' until it is paid.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0028_expense_register'
down_revision: Union[str, None] = '0027_purchase_tax'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('expenses', sa.Column('code', sa.String(30), nullable=True))
    op.add_column('expenses', sa.Column('beneficiary', sa.String(150), nullable=True))
    op.add_column('expenses', sa.Column('kind', sa.String(20), nullable=False, server_default='operational'))
    op.add_column('expenses', sa.Column('pay_status', sa.String(20), nullable=False, server_default='paid'))
    op.add_column('expenses', sa.Column('branch_id', sa.Integer(), nullable=True))
    op.add_column('expenses', sa.Column('brand_id', sa.Integer(), nullable=True))
    op.add_column('expenses', sa.Column('tax_rate', sa.Numeric(5, 2), nullable=False, server_default='0'))
    op.add_column('expenses', sa.Column('due_date', sa.Date(), nullable=True))
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, created_at FROM expenses")).fetchall()
    for rid, created in rows:
        year = (created or '2025')[:4] if isinstance(created, str) else (created.year if created else 2025)
        bind.execute(sa.text("UPDATE expenses SET code = :c WHERE id = :i"), {"c": f"EXP-{year}-{rid}", "i": rid})
    op.create_index('ix_expenses_pay_status', 'expenses', ['pay_status'])


def downgrade() -> None:
    op.drop_index('ix_expenses_pay_status', table_name='expenses')
    for col in ('due_date', 'tax_rate', 'brand_id', 'branch_id', 'pay_status', 'kind', 'beneficiary', 'code'):
        op.drop_column('expenses', col)
