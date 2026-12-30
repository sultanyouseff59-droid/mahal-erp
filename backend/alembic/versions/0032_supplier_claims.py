"""Suppliers get an opening balance; payment claims against them become real records."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0032_supplier_claims'
down_revision: Union[str, None] = '0031_expense_recurring'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('suppliers') as b:
        b.add_column(sa.Column('opening_balance', sa.Numeric(12, 2), nullable=False, server_default='0'))
    op.create_table(
        'supplier_claims',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('company_id', sa.Integer(), sa.ForeignKey('companies.id'), nullable=False, index=True),
        sa.Column('supplier_id', sa.Integer(), sa.ForeignKey('suppliers.id'), nullable=False, index=True),
        sa.Column('amount', sa.Numeric(12, 2), nullable=False),
        sa.Column('claim_date', sa.Date(), nullable=False, index=True),
        sa.Column('due_date', sa.Date(), nullable=True),
        sa.Column('description', sa.String(300), nullable=True),
        sa.Column('category', sa.String(100), nullable=True),
        sa.Column('status', sa.String(20), nullable=False, server_default='open'),
        sa.Column('paid_expense_id', sa.Integer(), sa.ForeignKey('expenses.id'), nullable=True),
        sa.Column('paid_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_by_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('attachment_filename', sa.String(255), nullable=True),
        sa.Column('attachment_mime', sa.String(100), nullable=True),
        sa.Column('attachment_size', sa.Integer(), nullable=True),
        sa.Column('attachment_stored_name', sa.String(120), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint('amount > 0', name='supplier_claim_amount_positive'),
        sa.CheckConstraint("status IN ('open','paid')", name='supplier_claim_status_valid'),
    )


def downgrade() -> None:
    op.drop_table('supplier_claims')
    with op.batch_alter_table('suppliers') as b:
        b.drop_column('opening_balance')
