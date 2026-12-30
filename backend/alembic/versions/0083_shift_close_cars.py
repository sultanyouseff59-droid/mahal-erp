"""إقفال الوردية يبقى مفعّل لنشاط معرض العربيات في التركيبات الموجودة.

قرار الإدارة (٢٤ ديسمبر ٢٠٢٦): المعرض بيتعامل كاش، والكاشير مسؤول عن درج من الفتح للتقفيل،
فالميزة تبقى مفعّلة مش مقفولة. البروفايل بقى فيه shift_close، والترحيل ده بيمشي على الشركة
اللي نشاطها «cars» ويشغّل المفتاح عندها — من غير ما يلمس أي مفتاح تاني ولا أي بيانات.

Revision ID: 0083_shift_close_cars
Revises: 0082_car_kind
"""
import sqlalchemy as sa
from alembic import op

revision = "0083_shift_close_cars"
down_revision = "0082_car_kind"
branch_labels = None
depends_on = None

TYPE_KEY = "business_type"
FEATURE = "shift_close"


def _company_ids_on_cars(bind) -> list[int]:
    """نوع النشاط بيتخزن في app_settings (مش في tenant_settings) — والبرنامج شركة واحدة."""
    row = bind.execute(sa.text("SELECT value FROM app_settings WHERE key = :k"),
                       {"k": TYPE_KEY}).fetchone()
    activity = (row[0] or "").strip() if row else ""
    if activity != "cars":
        return []
    return [r[0] for r in bind.execute(sa.text("SELECT id FROM companies")).fetchall()]


def upgrade() -> None:
    bind = op.get_bind()
    for cid in _company_ids_on_cars(bind):
        row = bind.execute(sa.text(
            "SELECT id FROM tenant_settings WHERE company_id = :c AND scope = 'feature' AND key = :k"
        ), {"c": cid, "k": FEATURE}).fetchone()
        if row:
            bind.execute(sa.text(
                "UPDATE tenant_settings SET value = '1', source = 'profile' WHERE id = :i"
            ), {"i": row[0]})
        else:
            bind.execute(sa.text(
                "INSERT INTO tenant_settings (company_id, branch_id, scope, key, value, source, locked, created_at, updated_at)"
                " VALUES (:c, NULL, 'feature', :k, '1', 'profile', 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ), {"c": cid, "k": FEATURE})


def downgrade() -> None:
    """الرجوع: المفتاح يقفل تاني لنفس الشركات (البروفايل القديم كان مقفوله)."""
    bind = op.get_bind()
    for cid in _company_ids_on_cars(bind):
        bind.execute(sa.text(
            "UPDATE tenant_settings SET value = '0' WHERE company_id = :c AND scope = 'feature' AND key = :k"
        ), {"c": cid, "k": FEATURE})
