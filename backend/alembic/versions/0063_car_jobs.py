"""أوامر الشغل والفحص: كل عربية ليها فحوصات وأوامر شغل بسطور وتكلفة.

إضافي بالكامل: جدولين جديدين بس، ومفيش أي تعديل على جدول قائم. تكلفة السطر بتترحّل كـCarExpense
مرسملة على العربية، فالتكلفة الحقيقية والربح بيشوفوها من غير أي مسار فلوس جديد.

Revision ID: 0063_car_jobs
Revises: 0062_car_showroom
"""
import sqlalchemy as sa
from alembic import op

revision = "0063_car_jobs"
down_revision = "0062_car_showroom"
branch_labels = None
depends_on = None

PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def _tables() -> set[str]:
    from sqlalchemy import inspect
    return set(inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    have = _tables()
    if "car_jobs" not in have:
        op.create_table(
            "car_jobs",
            sa.Column("id", PK, primary_key=True),
            sa.Column("product_id", PK, sa.ForeignKey("products.id"), nullable=False, index=True),
            sa.Column("kind", sa.String(16), nullable=False, server_default="work"),   # inspection | work
            sa.Column("title", sa.String(200), nullable=False),
            sa.Column("vendor", sa.String(120), nullable=True),      # مركز الفحص أو الورشة (نص حر)
            sa.Column("status", sa.String(12), nullable=False, server_default="open"),  # open | done | cancelled
            sa.Column("opened_on", sa.Date(), nullable=True),
            sa.Column("closed_on", sa.Date(), nullable=True),
            sa.Column("odometer_km", sa.Numeric(12, 1), nullable=True),
            sa.Column("notes", sa.String(500), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
    if "car_job_lines" not in have:
        op.create_table(
            "car_job_lines",
            sa.Column("id", PK, primary_key=True),
            sa.Column("job_id", PK, sa.ForeignKey("car_jobs.id"), nullable=False, index=True),
            sa.Column("description", sa.String(200), nullable=False),
            sa.Column("amount", sa.Numeric(14, 2), nullable=False, server_default="0"),
            sa.Column("expense_id", PK, sa.ForeignKey("car_expenses.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )


def downgrade() -> None:
    pass
