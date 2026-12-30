"""Cancel/edit trail for sales invoices, purchase invoices and expenses

Adds a 'voided' status plus who/when/why and the replacement document. Nothing is deleted:
a cancelled document keeps its row, lines and original journal entry, and a mirror (reversal)
entry and opposite stock moves are appended. Existing rows stay 'posted'.

Revision ID: 0022_document_voids
Revises: 0021_card_method_name
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0022_document_voids'
down_revision: Union[str, None] = '0021_card_method_name'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _cols():
    return [sa.Column('void_reason', sa.String(300)), sa.Column('voided_at', sa.DateTime(timezone=True)),
            sa.Column('voided_by_id', sa.Integer(), sa.ForeignKey('users.id')), sa.Column('replaced_by_id', sa.Integer())]


def upgrade() -> None:
    for table, cname in (('sales_invoices', 'sales_invoice_status_valid'), ('purchase_invoices', 'purchase_invoice_status_valid')):
        with op.batch_alter_table(table) as b:
            for c in _cols():
                b.add_column(c)
            b.drop_constraint(cname, type_='check')
            b.create_check_constraint(cname, "status IN ('posted','voided')")
    with op.batch_alter_table('expenses') as b:
        b.add_column(sa.Column('status', sa.String(20), nullable=False, server_default='posted'))
        for c in _cols():
            b.add_column(c)
        b.create_check_constraint('expense_status_valid', "status IN ('posted','voided')")


def downgrade() -> None:
    with op.batch_alter_table('expenses') as b:
        b.drop_constraint('expense_status_valid', type_='check')
        for n in ('replaced_by_id', 'voided_by_id', 'voided_at', 'void_reason', 'status'):
            b.drop_column(n)
    for table, cname in (('sales_invoices', 'sales_invoice_status_valid'), ('purchase_invoices', 'purchase_invoice_status_valid')):
        with op.batch_alter_table(table) as b:
            b.drop_constraint(cname, type_='check')
            b.create_check_constraint(cname, "status IN ('posted')")
            for n in ('replaced_by_id', 'voided_by_id', 'voided_at', 'void_reason'):
                b.drop_column(n)
