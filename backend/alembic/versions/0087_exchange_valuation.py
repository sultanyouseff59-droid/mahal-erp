"""الاستبدال — المرحلة ٣-٤: تقييم عربية العميل واختيار عربية المعرض وحساب الفرق.

كل الأعمدة nullable: صفقات الاستبدال الموجودة (مسودات) بتفضل زي ما هي، ومفيش أي
تعديل على بيانات موجودة. الصفقة لسه بيانات بس — مفيش حركة مخزون ولا قيد من الترحيل ده.

Revision ID: 0087_exchange_valuation
Revises: 0086_car_status_ready
"""
import sqlalchemy as sa
from alembic import op

revision = "0087_exchange_valuation"
down_revision = "0086_car_status_ready"
branch_labels = None
depends_on = None

COLS = [
    ("showroom_product_id", sa.Integer()),
    ("valuation_json", sa.Text()),
    ("requested_price", sa.Numeric(14, 2)),
    ("valuation_price", sa.Numeric(14, 2)),
    ("repair_estimate", sa.Numeric(14, 2)),
    ("approved_price", sa.Numeric(14, 2)),
    ("approved_by_id", sa.Integer()),
    ("approved_at", sa.DateTime(timezone=True)),
]


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "car_exchange_deals" not in insp.get_table_names():
        # قاعدة نضيفة: الجدول ده كان بيتعمل من الموديل وقت تشغيل السيرفر، فالتركيب القياسي
        # (alembic upgrade head قبل أول تشغيل) كان بيفشل هنا. بنعمله من الموديل نفسه
        # وبعدها بنضيف الأعمدة الناقصة زي أي ترقية عادية.
        from app.models import CarExchangeDeal
        CarExchangeDeal.__table__.create(bind=bind, checkfirst=True)
        insp = sa.inspect(bind)
    have = {c["name"] for c in insp.get_columns("car_exchange_deals")}
    for name, typ in COLS:
        if name not in have:
            op.add_column("car_exchange_deals", sa.Column(name, typ, nullable=True))


def downgrade() -> None:
    """الرجوع بيسيب الأعمدة: بيانات التقييم مش بتتمسح لو حد رجع النسخة."""
    pass
