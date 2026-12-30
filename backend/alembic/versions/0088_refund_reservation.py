"""رد الأموال — ربط طلب إلغاء الحجز بالحجز نفسه (عربون مستحق رده).

العمود nullable: طلبات الاسترجاع الموجودة (عربية مباعة) بتفضل زي ما هي، ومفيش أي تعديل
على بيانات موجودة. ولو الجدول نفسه مش موجود (قاعدة نضيفة) بيتعمل من الموديل الأول.

Revision ID: 0088_refund_reservation
Revises: 0087_exchange_valuation
"""
import sqlalchemy as sa
from alembic import op

revision = "0088_refund_reservation"
down_revision = "0087_exchange_valuation"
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
    if "reservation_id" not in have:
        op.add_column("car_refunds", sa.Column("reservation_id", sa.Integer(), nullable=True))
    idx = {i["name"] for i in insp.get_indexes("car_refunds")}
    if "ix_car_refunds_reservation_id" not in idx:
        op.create_index("ix_car_refunds_reservation_id", "car_refunds", ["reservation_id"])


def downgrade() -> None:
    """الرجوع بيسيب العمود: الربط بالحجز مش بيتمسح لو حد رجع النسخة."""
    pass
