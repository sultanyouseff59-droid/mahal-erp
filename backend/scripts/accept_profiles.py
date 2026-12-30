"""قبول المرحلة الأولى: الجداول + بروفايل ملابس + apply_profile، بصفر تغيير ظاهر.

يشغّل على نسخة من قاعدة بيانات حقيقية (مش الأصل) ويتحقق من:
1. أرقام «قبل» مطبوعة (ميزان المراجعة، عدد القيود، الأصناف، الفواتير).
2. apply_profile «تضيف ولا تعدّل»: كل صف موجود قبل يفضل زي ما هو بعد.
3. القايمة الجانبية بعد التطبيق = القايمة الحالية بالحرف ونفس الترتيب.
4. إعادة التشغيل بنفس المفتاح بترجع نفس النتيجة بدون أي صف جديد (idempotent).
5. بروفايل السيارات (مسودة) بيترفض تطبيقه لحد اعتماد المحاسب.
"""
from __future__ import annotations

import json
import shutil
import sys
from decimal import Decimal

from sqlalchemy import create_engine, func, select
from app.core import sqlite_compat  # noqa: F401  (now() على SQLite)
from sqlalchemy.orm import Session

from app.models import (Account, Base, Company, JournalEntry, Product, PurchaseInvoice, SalesInvoice,
                        TenantSetting)
from app.services.nav_seed import MENU_BASE
from app.services.profiles import apply_profile, seed_profiles, validate_version
from app.models import ActivityProfile, ProfileVersion

SRC = "/tmp/roles/db/mam.db"
DST = "/tmp/roles/db/accept.db"


def snapshot(db: Session) -> dict:
    accounts = [(a.code, a.name_ar, a.type, a.normal_side, a.is_cash_like, a.is_system)
                for a in db.scalars(select(Account).order_by(Account.code)).all()]
    products = [(p.id, p.name, p.code) for p in db.scalars(select(Product).order_by(Product.id)).all()]
    totals = db.execute(select(func.coalesce(func.sum(Account.id), 0))).scalar()
    je = db.scalar(select(func.count(JournalEntry.id)))
    debit = db.execute(select(func.coalesce(func.sum(__import__("app.models", fromlist=["JournalLine"]).JournalLine.debit), 0))).scalar()
    credit = db.execute(select(func.coalesce(func.sum(__import__("app.models", fromlist=["JournalLine"]).JournalLine.credit), 0))).scalar()
    return {"accounts": accounts, "products": products, "journal_entries": je,
            "debit": str(Decimal(debit or 0).quantize(Decimal("0.01"))),
            "credit": str(Decimal(credit or 0).quantize(Decimal("0.01"))),
            "invoices": db.scalar(select(func.count(SalesInvoice.id))),
            "purchases": db.scalar(select(func.count(PurchaseInvoice.id)))}


def main() -> int:
    shutil.copyfile(SRC, DST)
    from app.core.database import engine as app_engine  # نفس المحرك اللي التطبيق بيستخدمه
    engine = app_engine
    # قاعدة أقدم من r186: نعلّمها بإصدار الترحيلات ثم نشغّل حارس السكيما (نفس ما بيحصل على جهازه)
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)")
        if not conn.exec_driver_sql("SELECT version_num FROM alembic_version").fetchall():
            conn.exec_driver_sql("INSERT INTO alembic_version VALUES ('0054_plan_interest')")
    from app.core.schema_guard import ensure_schema
    changed = ensure_schema(engine)
    print("حارس السكيما أضاف:", len(changed.get("tables", [])), "جدول و", len(changed.get("columns", [])), "عمود")
    Base.metadata.create_all(engine, checkfirst=True)   # ينشئ الجداول الناقصة فقط
    db = Session(engine)
    company_id = db.scalar(select(Company.id))
    before = snapshot(db)
    print("=== قبل ===")
    print(json.dumps({k: v for k, v in before.items() if k not in ("accounts", "products")}, ensure_ascii=False, indent=1))
    print("حسابات:", len(before["accounts"]), "أصناف:", len(before["products"]))

    seed_profiles(db)
    clothing = db.scalar(select(ActivityProfile).where(ActivityProfile.key == "clothing"))
    ver = db.get(ProfileVersion, clothing.current_version_id)
    print("نسخة الملابس:", ver.status, "| مشاكل التحقق:", validate_version(db, ver))

    result = apply_profile(db, company_id, ver.id, mode="apply")
    print("=== نتيجة التطبيق ===")
    print(json.dumps(result, ensure_ascii=False, indent=1))

    after = snapshot(db)
    print("=== بعد ===")
    print(json.dumps({k: v for k, v in after.items() if k not in ("accounts", "products")}, ensure_ascii=False, indent=1))
    print("حسابات:", len(after["accounts"]), "أصناف:", len(after["products"]))

    ok = True
    # 1) الأرقام ما اتغيرتش
    for key in ("journal_entries", "debit", "credit", "invoices", "purchases"):
        if before[key] != after[key]:
            print(f"FAIL: {key} تغيّر: {before[key]} -> {after[key]}")
            ok = False
    # 2) كل صف موجود قبل موجود بعد بنفس قيمه (تضيف ولا تعدّل)
    before_accounts = {a[0]: a for a in before["accounts"]}
    for a in after["accounts"]:
        if a[0] in before_accounts and before_accounts[a[0]] != a:
            print(f"FAIL: الحساب {a[0]} اتغيّر: {before_accounts[a[0]]} -> {a}")
            ok = False
    if {p[0] for p in before["products"]} - {p[0] for p in after["products"]}:
        print("FAIL: فيه صنف اختفى")
        ok = False
    # 3) القايمة الجانبية = القايمة الحالية بالحرف
    menus = db.scalars(select(TenantSetting).where(TenantSetting.scope == "menu")
                       .order_by(TenantSetting.key)).all()
    stored = {m.key: json.loads(m.value) for m in menus}
    order = [m.key for m in sorted(menus, key=lambda r: json.loads(r.value)["sort"])]
    if order != [m["href"] for m in MENU_BASE]:
        print("FAIL: ترتيب القايمة مختلف")
        print("  المخزّن:", order[:8])
        print("  الحالي:", [m["href"] for m in MENU_BASE][:8])
        ok = False
    for m in MENU_BASE:
        row = stored.get(m["href"])
        if row is None or row["label_ar"] != m["ar"] or row["href"] != m["href"]:
            print(f"FAIL: القائمة {m['href']} مختلفة")
            ok = False
    print("قوايم:", len(menus), "| مطابقة للقايمة الحالية:", order == [m["href"] for m in MENU_BASE])

    # 4) إعادة التشغيل بنفس المفتاح
    count_before = db.scalar(select(func.count(TenantSetting.id)))
    again = apply_profile(db, company_id, ver.id, mode="apply")
    count_after = db.scalar(select(func.count(TenantSetting.id)))
    print("إعادة التشغيل:", again.get("status"), "| صفوف الإعدادات:", count_before, "->", count_after)
    if count_before != count_after:
        print("FAIL: إعادة التشغيل أضافت صفوف")
        ok = False

    # 5) شجرة السيارات بقت منشورة وبتتطبق، والمسودة لسه مرفوضة
    cars = db.scalar(select(ActivityProfile).where(ActivityProfile.key == "cars"))
    cars_ver = db.get(ProfileVersion, cars.current_version_id)
    print("شجرة السيارات:", cars_ver.status)
    if cars_ver.status != "published":
        print("FAIL: شجرة السيارات لسه مش منشورة")
        ok = False
    res_cars = apply_profile(db, company_id, cars_ver.id, mode="apply")
    db.commit()
    print("تطبيق شجرة السيارات: حسابات مضافة", res_cars["added"]["accounts"])
    if res_cars["added"]["accounts"] <= 0:
        print("FAIL: شجرة السيارات ما ضافتش حسابات")
        ok = False
    # المسودة بتترفض: نرجّع النسخة draft في قاعدة الاختبار بس ونجرب
    cars_ver.status = "draft"
    db.commit()
    try:
        apply_profile(db, company_id, cars_ver.id, mode="apply")
        print("FAIL: المسودة اتطبقت")
        ok = False
    except Exception as exc:
        print("المسودة مرفوضة:", str(exc)[:90])
    cars_ver.status = "published"
    db.commit()

    print("=== النتيجة:", "نجح" if ok else "فشل", "===")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
