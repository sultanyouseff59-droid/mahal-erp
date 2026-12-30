"""ضمان حسابات قوالب الأنشطة على أي قاعدة: التقسيط (١٢١٠/١٢١٥) ما يقفش لو النشاط اتسجل من غير تطبيق البروفايل.

Revision ID: 0091_profile_accounts_guard
Revises: 0090_reservation_customer
"""
import sqlalchemy as sa
from alembic import op

revision = "0091_profile_accounts_guard"
down_revision = "0090_reservation_customer"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "accounts" not in insp.get_table_names() or "companies" not in insp.get_table_names():
        return
    from app.services.profile_defs import CARS
    from app.services.ledger import DEFAULT_ACCOUNTS
    spec = {}
    for code, ar, en, typ, _cash in DEFAULT_ACCOUNTS:
        spec.setdefault(str(code), {"name_ar": ar, "name_en": en, "type": typ, "normal_side": None})
    for row in CARS.get("coa") or []:
        if isinstance(row, dict) and row.get("code"):
            spec[str(row["code"])] = row
    companies = [r[0] for r in bind.execute(sa.text("select id from companies")).fetchall()]
    for cid in companies:
        have = {r[0] for r in bind.execute(sa.text("select code from accounts where company_id = :c"),
                                           {"c": cid}).fetchall()}
        for code, row in spec.items():
            if code in have:
                continue
            typ = row.get("type") or "asset"
            side = row.get("normal_side") or ("credit" if typ in ("liability", "equity", "revenue") else "debit")
            bind.execute(sa.text(
                "insert into accounts (company_id, code, name_ar, name_en, type, normal_side, is_system) "
                "values (:c, :code, :ar, :en, :typ, :side, 1)"),
                {"c": cid, "code": code, "ar": row.get("name_ar") or code,
                 "en": row.get("name_en"), "typ": typ, "side": side})


def downgrade() -> None:
    """الحسابات المضافة ما بتتشالش — قيود ممكن تكون اتسجلت عليها."""
    pass
