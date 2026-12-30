"""Rename the default card payment method to its exact name "بطاقة بنكية"

Only the display name of the built-in "card" method changes, and only if it still has the old
default name. Codes, ids and every payment already recorded are untouched.

Revision ID: 0021_card_method_name
Revises: 0020_variant_min_price
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0021_card_method_name'
down_revision: Union[str, None] = '0020_variant_min_price'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(sa.text("UPDATE payment_methods SET name_ar = 'بطاقة بنكية', name_en = 'Bank card' WHERE code = 'card' AND name_ar = 'بطاقة'"))


def downgrade() -> None:
    op.execute(sa.text("UPDATE payment_methods SET name_ar = 'بطاقة', name_en = 'Card' WHERE code = 'card' AND name_ar = 'بطاقة بنكية'"))
