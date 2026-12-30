"""العربيات اللي في المعرض قبل قاعدة «الفحص قبل البيع» بتتعلّم كفحص قديم.

من غير الترحيل ده، كل عربية موجودة بتترفض في البيع لحد ما يتسجل فحصها — والقاعدة الجديدة
المفروض تحكم العربيات اللي بتتسجل من شاشة الشراء الجديدة بس.

Revision ID: 0081_car_legacy_inspection
Revises: 0080_car_acquisition
"""
import sqlalchemy as sa
from alembic import op

revision = "0081_car_legacy_inspection"
down_revision = "0080_car_acquisition"
branch_labels = None
depends_on = None

LEGACY = '{"legacy": true}'


def upgrade() -> None:
    op.execute(sa.text(
        "UPDATE car_details SET inspected_on = COALESCE(purchase_date, DATE(created_at), CURRENT_DATE), "
        f"inspection_json = '{LEGACY}' "
        "WHERE inspected_on IS NULL AND (inspection_json IS NULL OR inspection_json = '')"))


def downgrade() -> None:
    op.execute(sa.text("UPDATE car_details SET inspected_on = NULL, inspection_json = NULL "
                       f"WHERE inspection_json = '{LEGACY}'"))
