"""ربط الحجز بعميل مسجل: عشان العربون ورسوم الإلغاء يبانوا في ملفه وكشف حسابه.

Revision ID: 0090_reservation_customer
Revises: 0089_refund_forfeited
"""
import sqlalchemy as sa
from alembic import op

revision = "0090_reservation_customer"
down_revision = "0089_refund_forfeited"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "car_reservations" not in insp.get_table_names():
        from app.models import CarReservation
        CarReservation.__table__.create(bind=bind, checkfirst=True)
        insp = sa.inspect(bind)
    have = {c["name"] for c in insp.get_columns("car_reservations")}
    if "customer_id" not in have:
        op.add_column("car_reservations", sa.Column("customer_id", sa.Integer(), nullable=True))
        op.create_index("ix_car_reservations_customer_id", "car_reservations", ["customer_id"])


def downgrade() -> None:
    """الرجوع بيسيب العمود — الربط مش بيتشال لو حد رجع النسخة."""
    pass
