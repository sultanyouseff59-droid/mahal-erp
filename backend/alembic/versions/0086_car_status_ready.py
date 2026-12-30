"""توحيد حالة العربية: «available» القديمة بقت «ready» (جاهزة للبيع).

الشاشة بتعرض شرايح الحالات من القايمة الجديدة (ready)، والصفوف القديمة كانت مكتوب فيها
available، فالفلتر كان بيرجع فاضي. الترحيل ده بيوحّد المخزّن، والكود بيقبل الاتنين على أي حال.

Revision ID: 0086_car_status_ready
Revises: 0085_car_type
"""
import sqlalchemy as sa
from alembic import op

revision = "0086_car_status_ready"
down_revision = "0085_car_type"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(sa.text("UPDATE car_details SET status = 'ready' WHERE status = 'available'"))


def downgrade() -> None:
    """الرجوع مش بيرجّع الاسم القديم: الحالتين نفس المعنى، والكود بيقبل الاتنين."""
    pass
