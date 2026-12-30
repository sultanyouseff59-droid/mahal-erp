"""شاشة نوع النشاط تظهر مرة واحدة بعد التحديث، حتى لو النوع متسجل من قبل.

القرار: البرنامج بيفتح على شاشة اختيار النشاط مرة واحدة بعد التحديث عشان صاحب المحل يشوف
الواجهة اللي بتخص نشاطه. الشاشة بتظهر، والبيانات سايبة مكانها — مفيش حذف ولا تصفير.
العلامة هنا بتتشال بعد ما يختار (services/industry.choose_type).

Revision ID: 0066_activity_repick
Revises: 0065_car_stocktake_extras
"""
from alembic import op

revision = "0066_activity_repick"
down_revision = "0065_car_stocktake_extras"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO app_settings (key, value) "
        "SELECT 'activity_repick', '1' "
        "WHERE NOT EXISTS (SELECT 1 FROM app_settings WHERE key = 'activity_repick')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM app_settings WHERE key = 'activity_repick'")
