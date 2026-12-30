"""تذكير القسط: عمود واحد اختياري على خطة الأقساط الموجودة (كام يوم قبل الاستحقاق).

زيادة بس: مفيش صف بيتغيّر، والخطط القديمة تفضل شغالة بـ3 أيام افتراضي.

Revision ID: 0068_installment_reminder
Revises: 0066_activity_repick
"""
import sqlalchemy as sa
from alembic import op

revision = "0068_installment_reminder"
down_revision = "0066_activity_repick"
branch_labels = None
depends_on = None


def _cols(table: str) -> set:
    from sqlalchemy import inspect
    insp = inspect(op.get_bind())
    if table not in insp.get_table_names():
        return set()
    return {c["name"] for c in insp.get_columns(table)}


def upgrade() -> None:
    if "reminder_days" not in _cols("car_installment_plans"):
        op.add_column("car_installment_plans", sa.Column("reminder_days", sa.Integer, nullable=True))


def downgrade() -> None:
    pass
