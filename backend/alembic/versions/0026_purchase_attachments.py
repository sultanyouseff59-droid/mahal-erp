"""Attachments on a purchase invoice (scanned invoice / photo)

Revision ID: 0026_purchase_attachments
Revises: 0025_vodafone_wallets
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0026_purchase_attachments'
down_revision: Union[str, None] = '0025_vodafone_wallets'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'purchase_invoice_attachments',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('invoice_id', sa.Integer(), sa.ForeignKey('purchase_invoices.id'), nullable=False, index=True),
        sa.Column('filename', sa.String(255), nullable=False),
        sa.Column('mime', sa.String(100), nullable=False),
        sa.Column('size', sa.Integer(), nullable=False),
        sa.Column('stored_name', sa.String(120), nullable=False),
        sa.Column('uploaded_by_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
    )


def downgrade() -> None:
    op.drop_table('purchase_invoice_attachments')
