"""متابعة العملاء: مكالمة بعد البيع، تجديد رخصة، صيانة، وعد بدفعة.

إضافي بالكامل: جدول واحد جديد بس. الاسم والتليفون نص حر، والربط بالعميل المسجل أو بالعربية اختياري.

Revision ID: 0064_car_followups
Revises: 0063_car_jobs
"""
import sqlalchemy as sa
from alembic import op

revision = "0064_car_followups"
down_revision = "0063_car_jobs"
branch_labels = None
depends_on = None

PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def _tables() -> set[str]:
    from sqlalchemy import inspect
    return set(inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    if "car_followups" in _tables():
        return
    op.create_table(
        "car_followups",
        sa.Column("id", PK, primary_key=True),
        sa.Column("customer_id", PK, sa.ForeignKey("customers.id"), nullable=True, index=True),
        sa.Column("product_id", PK, sa.ForeignKey("products.id"), nullable=True, index=True),
        sa.Column("customer_name", sa.String(200), nullable=False, index=True),
        sa.Column("phone", sa.String(50), nullable=True),
        sa.Column("kind", sa.String(40), nullable=False, server_default="call"),
        sa.Column("due_on", sa.Date(), nullable=True),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("done_on", sa.Date(), nullable=True),
        sa.Column("done_note", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    if "car_followups" in _tables():
        op.drop_table("car_followups")
