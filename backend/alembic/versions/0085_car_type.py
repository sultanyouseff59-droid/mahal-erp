"""نوع العربية في ملف العربية (ملاكي، نصف نقل، ميكروباص…) — نص حر.

سلطان طلب (٢٥ ديسمبر ٢٠٢٦) إن أول حاجة في شاشة شراء عربية تكون نوع العربية، وقاعدة البرنامج
إن مفيش قوائم مقفولة: العمود نص حر، والشاشة بتقترح قيم والباقي بيتكتب ويتحفظ زي ما هو.

Revision ID: 0085_car_type
Revises: 0084_party_opening_postings
"""
import sqlalchemy as sa
from alembic import op

revision = "0085_car_type"
down_revision = "0084_party_opening_postings"
branch_labels = None
depends_on = None


def _has_column(bind) -> bool:
    cols = [r[1] for r in bind.execute(sa.text("PRAGMA table_info(car_details)")).fetchall()]
    if cols:
        return "car_type" in cols
    row = bind.execute(sa.text(
        "SELECT 1 FROM information_schema.columns WHERE table_name='car_details' AND column_name='car_type'"
    )).fetchone()
    return row is not None


def upgrade() -> None:
    bind = op.get_bind()
    if not _has_column(bind):
        op.add_column("car_details", sa.Column("car_type", sa.String(60), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    if _has_column(bind):
        try:
            op.drop_column("car_details", "car_type")
        except Exception:
            pass
