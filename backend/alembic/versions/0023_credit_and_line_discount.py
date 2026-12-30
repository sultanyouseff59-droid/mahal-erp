"""Credit (آجل) terms, per-invoice instalments and per-line discount record

Adds due date / remind period to sales and purchase invoices, links party payments to an invoice
(instalments), and stores the per-line and invoice-level discount that was applied so it can be shown
and printed. Existing rows are untouched (all new columns are nullable or default 0).

Revision ID: 0023_credit_and_line_discount
Revises: 0022_document_voids
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0023_credit_and_line_discount'
down_revision: Union[str, None] = '0022_document_voids'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for t in ('sales_invoices', 'purchase_invoices'):
        with op.batch_alter_table(t) as b:
            b.add_column(sa.Column('due_date', sa.Date()))
            b.add_column(sa.Column('remind_every_days', sa.Integer()))
            b.add_column(sa.Column('last_reminded_on', sa.Date()))
    with op.batch_alter_table('sales_invoices') as b:
        b.add_column(sa.Column('discount_pct', sa.Numeric(5, 2)))
    with op.batch_alter_table('sales_invoice_lines') as b:
        b.add_column(sa.Column('list_price', sa.Numeric(12, 2)))
        b.add_column(sa.Column('discount_amount', sa.Numeric(12, 2), nullable=False, server_default='0'))
        b.add_column(sa.Column('discount_pct', sa.Numeric(5, 2)))
    with op.batch_alter_table('party_payments') as b:
        b.add_column(sa.Column('sales_invoice_id', sa.Integer(), sa.ForeignKey('sales_invoices.id')))
        b.add_column(sa.Column('purchase_invoice_id', sa.Integer(), sa.ForeignKey('purchase_invoices.id')))
        b.create_index('ix_party_payments_sales_invoice_id', ['sales_invoice_id'])
        b.create_index('ix_party_payments_purchase_invoice_id', ['purchase_invoice_id'])


def downgrade() -> None:
    with op.batch_alter_table('party_payments') as b:
        b.drop_index('ix_party_payments_purchase_invoice_id')
        b.drop_index('ix_party_payments_sales_invoice_id')
        b.drop_column('purchase_invoice_id')
        b.drop_column('sales_invoice_id')
    with op.batch_alter_table('sales_invoice_lines') as b:
        for c in ('discount_pct', 'discount_amount', 'list_price'):
            b.drop_column(c)
    with op.batch_alter_table('sales_invoices') as b:
        b.drop_column('discount_pct')
    for t in ('purchase_invoices', 'sales_invoices'):
        with op.batch_alter_table(t) as b:
            for c in ('last_reminded_on', 'remind_every_days', 'due_date'):
                b.drop_column(c)
