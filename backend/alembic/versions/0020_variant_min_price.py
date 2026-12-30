"""Lowest sale price and last wholesale price per variant

Adds two NULLABLE columns to product_variants. No existing row is changed.

Revision ID: 0020_variant_min_price
Revises: 0019_purchase_orders
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0020_variant_min_price'
down_revision: Union[str, None] = '0019_purchase_orders'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("product_variants", sa.Column("min_price", sa.Numeric(12, 2), nullable=True))
    op.add_column("product_variants", sa.Column("wholesale_price", sa.Numeric(12, 2), nullable=True))


def downgrade() -> None:
    op.drop_column("product_variants", "wholesale_price")
    op.drop_column("product_variants", "min_price")
