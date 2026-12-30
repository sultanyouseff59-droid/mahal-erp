"""Purchase VAT: the invoice carries a rate the user types, the tax posts to Input VAT (1250),
and the supplier payable grows by the tax. Default 0 changes nothing."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0027_purchase_tax'
down_revision: Union[str, None] = '0026_purchase_attachments'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('purchase_invoices', sa.Column('tax_rate', sa.Numeric(5, 2), nullable=False, server_default='0'))
    op.add_column('purchase_invoices', sa.Column('tax_amount', sa.Numeric(12, 2), nullable=False, server_default='0'))
    # The input-VAT account for installs that already have a chart of accounts (seed is idempotent).
    bind = op.get_bind()
    companies = [r[0] for r in bind.execute(sa.text("SELECT id FROM companies"))]
    for cid in companies:
        have = bind.execute(sa.text("SELECT id FROM accounts WHERE company_id = :c AND code = '1250'"),
                            {"c": cid}).first()
        if have is None:
            bind.execute(sa.text(
                "INSERT INTO accounts (company_id, code, name_ar, name_en, type, is_system, is_cash_like, is_active, created_at, updated_at) "
                "VALUES (:c, '1250', 'ضريبة قيمة مضافة مدخلات', 'Input VAT', 'asset', 1, 0, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"),
                {"c": cid})


def downgrade() -> None:
    op.drop_column('purchase_invoices', 'tax_amount')
    op.drop_column('purchase_invoices', 'tax_rate')
