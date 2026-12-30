"""Key/value app settings (developer name for About / login / print footer)

New table only. Nothing existing is touched.

Revision ID: 0024_app_settings
Revises: 0023_credit_and_line_discount
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0024_app_settings'
down_revision: Union[str, None] = '0023_credit_and_line_discount'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('app_settings', sa.Column('key', sa.String(60), primary_key=True), sa.Column('value', sa.Text(), nullable=False, server_default=''))


def downgrade() -> None:
    op.drop_table('app_settings')
