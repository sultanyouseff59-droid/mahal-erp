"""Optional product photo

Adds one NULLABLE text column to products. Nothing is backfilled or rewritten.

Revision ID: 0018_product_image
Revises: 0017_hr_masters
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0018_product_image'
down_revision: Union[str, None] = '0017_hr_masters'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("products") as b:
        b.add_column(sa.Column("image", sa.Text(), nullable=True))
        b.add_column(sa.Column("image_original", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("products") as b:
        b.drop_column("image_original")
        b.drop_column("image")
