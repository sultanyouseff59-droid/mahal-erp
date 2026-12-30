"""Phase 2F fix: capture the cost basis on each sales line at posting time.

ADDITIVE ONLY: adds sales_invoice_lines.unit_cost (nullable). NULL = no purchase cost
existed when the sale posted (the sale stays in the uncosted bucket forever, so a later
purchase can never retroactively rewrite historical profit). Existing rows keep NULL.

Revision ID: 0010_sales_line_cost
Revises: 0009_accounting
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010_sales_line_cost"
down_revision: Union[str, None] = "0009_accounting"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("sales_invoice_lines",
                  sa.Column("unit_cost", sa.Numeric(12, 2), nullable=True))


def downgrade() -> None:
    op.drop_column("sales_invoice_lines", "unit_cost")
