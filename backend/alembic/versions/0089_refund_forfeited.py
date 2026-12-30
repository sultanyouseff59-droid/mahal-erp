"""رد الأموال — الجزء المحتجز من العربون عند إلغاء الحجز (رسوم إلغاء).

العمود nullable/افتراضي صفر: الطلبات الموجودة ما بتتغيرش، وإلغاء الحجز الجزئي بقى بيسجل
الفرق بين العربون والمبلغ المردود كإيراد إلغاء حجوزات. ولو الجدول مش موجود (قاعدة نضيفة)
بيتعمل من الموديل الأول.

Revision ID: 0089_refund_forfeited
Revises: 0088_refund_reservation
"""
import sqlalchemy as sa
from alembic import op

revision = "0089_refund_forfeited"
down_revision = "0088_refund_reservation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "car_refunds" not in insp.get_table_names():
        from app.models import CarRefund
        CarRefund.__table__.create(bind=bind, checkfirst=True)
        insp = sa.inspect(bind)
    have = {c["name"] for c in insp.get_columns("car_refunds")}
    if "forfeited_amount" not in have:
        op.add_column("car_refunds", sa.Column("forfeited_amount", sa.Numeric(14, 2),
                                               nullable=False, server_default="0"))


def downgrade() -> None:
    """الرجوع بيسيب العمود: المبلغ المحتجز مش بيتمسح لو حد رجع النسخة."""
    pass
