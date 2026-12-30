"""configurable customer branding

Adds companies.display_name (nullable): the name shown on the login page, top bar and browser tab.
Empty means "show the company name". Existing installs that already have an 'otto' brand keep
showing 'otto' (they saw it before; nothing visible changes). No data is deleted.

Revision ID: 0016_company_branding
Revises: 0015_finance_admin_only
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0016_company_branding'
down_revision: Union[str, None] = '0015_finance_admin_only'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("companies") as b:
        b.add_column(sa.Column("display_name", sa.String(80), nullable=True))
    op.get_bind().execute(sa.text(
        "UPDATE companies SET display_name = 'otto' WHERE EXISTS "
        "(SELECT 1 FROM brands WHERE brands.company_id = companies.id AND lower(brands.code) = 'otto')"))


def downgrade() -> None:
    with op.batch_alter_table("companies") as b:
        b.drop_column("display_name")
