"""جداول ملكيتها كانت مش واضحة بقت مربوطة بالشركة: طاولات المطعم وجرد العربيات.

قبل كده كان فيه جدولين مالهمش company_id ومالهمش أب في شجرة البيانات، فتصفير شركة واحدة
(أو أي فلترة بالشركة) كان بيتوقف عليهم أو يمسح بالغلط. العمود nullable: الصفوف القديمة بتتنسخ
عليها الشركة الوحيدة لو فيه شركة واحدة بس؛ لو فيه أكتر من شركة مش بنخمن ونسيبها NULL.

Revision ID: 0071_company_owned_tables
Revises: 0070_contract_cancel
"""
import sqlalchemy as sa
from alembic import op

revision = "0071_company_owned_tables"
down_revision = "0070_contract_cancel"
branch_labels = None
depends_on = None

PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
TABLES = ("rest_tables", "car_stocktakes")


def _insp():
    return sa.inspect(op.get_bind())


def upgrade() -> None:
    insp = _insp()
    names = set(insp.get_table_names())
    for table in TABLES:
        if table not in names:
            continue
        if "company_id" in {c["name"] for c in insp.get_columns(table)}:
            continue
        # من غير قيد FOREIGN KEY: SQLite ما بيعرفش يضيف قيد على جدول موجود (ALTER TABLE ADD COLUMN
        # بقيد مرفوض). العمود نفسه هو اللي محتاجينه للفلترة، والقيد موجود في الموديل للجداول الجديدة.
        op.add_column(table, sa.Column("company_id", PK, nullable=True))
        op.create_index(f"ix_{table}_company_id", table, ["company_id"])
    bind = op.get_bind()
    companies = bind.execute(sa.text("SELECT COUNT(*) FROM companies")).scalar() or 0
    if companies == 1:                     # شركة واحدة = مالكها معروف. أكتر من شركة = منخمنش
        cid = bind.execute(sa.text("SELECT MIN(id) FROM companies")).scalar()
        for table in TABLES:
            if table in names:
                bind.execute(sa.text(f"UPDATE {table} SET company_id = :cid WHERE company_id IS NULL"),
                             {"cid": cid})


def downgrade() -> None:
    insp = _insp()
    for table in TABLES:
        cols = {c["name"] for c in insp.get_columns(table)} if table in set(insp.get_table_names()) else set()
        if "company_id" in cols:
            op.drop_index(f"ix_{table}_company_id", table_name=table)
            op.drop_column(table, "company_id")
