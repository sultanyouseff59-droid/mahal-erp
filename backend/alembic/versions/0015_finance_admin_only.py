"""financial permissions are administration-only

The owner decided that financial detail (accounting, financial statements, profit, cost of goods,
payroll/salaries, advances, expenses) is for administration only. This removes those permission codes
from the built-in read-only 'viewer' role. Custom roles are NOT changed here (an owner-made role may be
legitimate administration); the updater lists them so the owner can decide. The admin role keeps
everything. No users and no data are touched. The updater writes the removed grants to the backup
folder before this runs.

Revision ID: 0015_finance_admin_only
Revises: 0014_ledger
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0015_finance_admin_only'
down_revision: Union[str, None] = '0014_ledger'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FINANCE_MODULES = ("accounting", "financial_statements", "pnl", "cogs", "payroll", "loans", "expenses")


def upgrade() -> None:
    bind = op.get_bind()
    marks = ", ".join(f":m{i}" for i in range(len(FINANCE_MODULES)))
    params = {f"m{i}": m for i, m in enumerate(FINANCE_MODULES)}
    bind.execute(sa.text(
        "DELETE FROM role_permissions WHERE "
        "role_id IN (SELECT id FROM roles WHERE code = 'viewer') AND "
        f"permission_id IN (SELECT id FROM permissions WHERE module IN ({marks}))"), params)


def downgrade() -> None:
    # The removed grants are not restored automatically (the updater saves the list in the backup folder).
    pass
