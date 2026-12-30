"""البياع: عمود الموظف على فاتورة البيع وعلى صفقة العربية — الاختيار الصريح أو اللي داخل.

كل بيعة بتتسجل على موظف: اللي اختاره المستخدم بنفسه، ولو مفيش اختيار فالمستخدم اللي داخل.
الصفوف القديمة بتتحسب على created_by_id في التقارير والفلتر (مفيش صف بيتكتب فيه حاجة).

Revision ID: 0094_salesperson
Revises: 0093_purchase_return_cancel
"""
import sqlalchemy as sa
from alembic import op

revision = "0094_salesperson"
down_revision = "0093_purchase_return_cancel"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())
    for table, cols in (("sales_invoices", ("salesperson_id", "salesperson_name")),
                        ("car_deals", ("salesperson_id",))):
        if table not in tables:
            continue
        have = {c["name"] for c in insp.get_columns(table)}
        for col in cols:
            if col in have:
                continue
            if col.endswith("_id"):
                op.add_column(table, sa.Column(col, sa.Integer(), nullable=True))
                op.create_index(f"ix_{table}_{col}", table, [col])
            else:
                op.add_column(table, sa.Column(col, sa.String(length=200), nullable=True))


def downgrade() -> None:
    # ما بنشيلش أعمدة فيها بيانات موظفين — الرجوع مش بيضيّع سجل
    pass
