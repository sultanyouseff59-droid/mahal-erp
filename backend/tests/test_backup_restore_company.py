"""النسخ الاحتياطي والاسترجاع: تصفير شركة واحدة، استرجاع آخر نسخة، والنسخة التانية بره الجهاز.

كل تست بيبني قاعدة SQLite مؤقتة فيها شركتين وعميل وصنف وفاتورة وخزينة — يعني بيانات شغل حقيقية
الشكل، مش قاعدة فاضية. مفيش تست بيلمس بيانات المحل.
"""
import json
import os
import tempfile
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.api import admin_reset as ar
from app.models import (Base, Branch, Brand, Company, Customer, Product, ProductVariant, SalesInvoice,
                        SalesInvoiceLine, User, Warehouse)
from app.services import offsite


def _rows(db, table):
    return db.scalar(select(func.count()).select_from(Base.metadata.tables[table]))


@pytest.fixture()
def shop(monkeypatch, tmp_path):
    """قاعدة فيها شركتين: كل واحدة ليها صنف وفاتورة وعميل وخزينة."""
    db_path = tmp_path / "shop.db"
    engine = create_engine(f"sqlite+pysqlite:///{db_path}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    # النسخة الاحتياطية بتسجل نسخة الشكل (alembic) والاسترجاع بيقارنها، فبنعمل الجدول زي التنصيب الحقيقي
    from sqlalchemy import text as _sql
    db.execute(_sql("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) PRIMARY KEY)"))
    db.execute(_sql("INSERT INTO alembic_version (version_num) VALUES ('test')"))
    admin = User(username="admin", email="a@b.c", full_name="Admin", hashed_password="x", is_superuser=True)
    db.add(admin)
    db.flush()
    for code, name in (("MAM", "محل"), ("OTH", "شركة تانية")):
        c = Company(code=code, name=name, currency_code="EGP")
        db.add(c)
        db.flush()
        b = Brand(company_id=c.id, code="B1", name="ماركة")
        br = Branch(company_id=c.id, code="HQ", name="الفرع", is_headquarters=True)
        wh = Warehouse(company_id=c.id, code="WH", name="المخزن")
        db.add_all([b, br, wh])
        db.flush()
        p = Product(company_id=c.id, brand_id=b.id, code=f"P-{code}", name=f"صنف {code}")
        db.add(p)
        db.flush()
        v = ProductVariant(product_id=p.id, sku=f"SKU-{code}", barcode=f"200{code}",
                           retail_price=Decimal("100"), min_price=Decimal("80"))
        db.add(v)
        db.flush()
        cust = Customer(company_id=c.id, code=f"C-{code}", name=f"عميل {code}")
        db.add(cust)
        db.flush()
        inv = SalesInvoice(company_id=c.id, warehouse_id=wh.id, customer_id=cust.id,
                           number=f"INV-{code}-1", total=Decimal("100"), discount=Decimal("0"),
                           created_by_id=admin.id)
        db.add(inv)
        db.flush()
        db.add(SalesInvoiceLine(invoice_id=inv.id, variant_id=v.id, qty=Decimal("1"),
                                unit_price=Decimal("100"), line_total=Decimal("100")))
    db.commit()

    monkeypatch.setenv("MAM_BACKUP_DIR", str(tmp_path / "backups"))
    # الحالة والطابور بيتحفظوا جنب قاعدة البيانات: في التست ده جنب القاعدة المؤقتة
    monkeypatch.setattr(ar, "_db_dir", lambda: str(tmp_path))
    yield {"db": db, "admin": admin, "path": db_path, "tmp": tmp_path}
    db.close()
    engine.dispose()


def test_backup_covers_every_row_and_has_a_fingerprint(shop):
    db = shop["db"]
    path = ar.write_backup(db, "manual")
    assert os.path.isfile(path) and os.path.isfile(path + ".sha256")
    data = json.load(open(path, encoding="utf-8"))
    for table in ("sales_invoices", "sales_invoice_lines", "products", "customers"):
        assert len(data["tables"][table]) == _rows(db, table)
    assert ar.verify_fingerprint(path)["sha256"] == ar.fingerprint(path)["sha256"]


def test_a_tampered_backup_is_refused(shop):
    db = shop["db"]
    path = ar.write_backup(db, "manual")
    raw = open(path, encoding="utf-8").read().replace("صنف MAM", "صنف مسروق")
    open(path, "w", encoding="utf-8").write(raw)
    with pytest.raises(Exception) as exc:
        ar.verify_fingerprint(path)
    assert "409" in str(exc.value) or "اتغيرت" in str(exc.value)


def test_company_reset_clears_one_company_and_keeps_the_other(shop):
    db = shop["db"]
    mam = db.scalar(select(Company).where(Company.code == "MAM"))
    before_other = {t: _rows(db, t) for t in ("products", "sales_invoices", "customers", "sales_invoice_lines")}
    preview = ar._company_preview(db, mam.id)
    assert preview["will_clear"]["sales"] >= 1
    assert preview["will_keep"]["other_companies"][0]["name"] == "شركة تانية"

    backup = ar.write_backup(db, "pre-company-reset")
    assert os.path.isfile(backup)
    out = ar.apply_company_reset(db, mam, shop["admin"], None, backup=backup, preview=preview)
    assert out["status"] == "company_reset"

    # الشركة اللي اتصفرت: مفيش ولا صف شغل
    assert db.scalar(select(func.count()).select_from(Product).where(Product.company_id == mam.id)) == 0
    assert db.scalar(select(func.count()).select_from(SalesInvoice).where(SalesInvoice.company_id == mam.id)) == 0
    assert db.scalar(select(func.count()).select_from(Customer).where(Customer.company_id == mam.id)) == 0
    assert db.scalar(select(func.count()).select_from(SalesInvoiceLine)) == 1     # سطر الشركة التانية بس
    # الشركة التانية زي ما هي بالظبط
    other = db.scalar(select(Company).where(Company.code == "OTH"))
    for t in ("products", "sales_invoices", "customers"):
        table = Base.metadata.tables[t]
        kept = db.scalar(select(func.count()).select_from(table).where(table.c.company_id == other.id))
        assert kept == 1, f"{t} of the other company changed"
    assert _rows(db, "sales_invoice_lines") == 1     # سطر الشركة التانية لسه مكانه
    # حساب المدير باقي، والنسخة الأمان مكتوبة
    assert db.scalar(select(func.count()).select_from(User).where(User.is_superuser.is_(True))) == 1


def test_company_reset_refuses_when_a_table_has_no_owner(shop, monkeypatch):
    db = shop["db"]
    mam = db.scalar(select(Company).where(Company.code == "MAM"))
    from app.models import RestTable
    db.add(RestTable(name="طاولة ١"))      # من غير company_id = ملكية مش معروفة
    db.commit()
    with pytest.raises(Exception) as exc:
        ar._company_preview(db, mam.id)
    assert "متوقف" in str(exc.value) or "409" in str(exc.value)


def test_restore_latest_brings_the_numbers_back(shop, monkeypatch):
    db = shop["db"]
    mam = db.scalar(select(Company).where(Company.code == "MAM"))
    path = ar.write_backup(db, "manual")                      # النسخة اللي هنرجعها
    sales_before = _rows(db, "sales_invoices")
    products_before = _rows(db, "products")

    # شغل جديد بعد النسخة: صنف وفاتورة
    brand = db.scalar(select(Brand).where(Brand.company_id == mam.id))
    p = Product(company_id=mam.id, brand_id=brand.id, code="NEW", name="صنف جديد")
    db.add(p)
    db.commit()
    assert _rows(db, "products") == products_before + 1

    latest = ar._latest_backup()
    assert latest["name"] == os.path.basename(path)
    assert latest["bytes"] > 0 and latest["created_at"]
    assert latest["inside"]["products"] == products_before
    data = json.load(open(path, encoding="utf-8"))
    started = datetime.now(timezone.utc)
    ar._apply_backup(db, shop["admin"], data, latest["name"])
    elapsed = (datetime.now(timezone.utc) - started).total_seconds()
    assert elapsed < 60, f"restore took {elapsed:.1f}s"
    assert _rows(db, "products") == products_before
    assert _rows(db, "sales_invoices") == sales_before
    assert db.scalar(select(func.count()).select_from(Product).where(Product.code == "NEW")) == 0


def test_two_backups_in_the_same_second_do_not_overwrite_each_other(shop):
    db = shop["db"]
    a = ar.write_backup(db, "manual")
    b = ar.write_backup(db, "manual")          # في نفس الثانية
    assert a != b
    assert os.path.isfile(a) and os.path.isfile(b)
    assert ar.BACKUP_NAME.match(os.path.basename(a)) and ar.BACKUP_NAME.match(os.path.basename(b))


def test_restore_says_whether_the_backup_was_verified(shop):
    db = shop["db"]
    path = ar.write_backup(db, "manual")
    data = json.load(open(path, encoding="utf-8"))
    out = ar._apply_backup(db, shop["admin"], data, os.path.basename(path), verified=True)
    assert out["verified"] is True
    # نسخة قديمة من غير ملف بصمة: بترجع، بس بتقول إنها مش متحقق منها
    os.remove(path + ".sha256")
    assert ar.verify_fingerprint(path) is None
    out2 = ar._apply_backup(db, shop["admin"], data, os.path.basename(path), verified=False)
    assert out2["verified"] is False


def test_offsite_copy_lands_in_the_folder_and_matches(shop, monkeypatch):
    db = shop["db"]
    target = shop["tmp"] / "My Drive" / "Mahal"
    offsite.save_settings(folder=str(target), enabled=True)
    path = ar.write_backup(db, "manual")          # بينضاف للطابور لوحده
    assert os.path.basename(path) in [i["name"] for i in offsite._read_queue()]
    res = offsite.run_pending()
    assert res["done"] == 1
    copy = target / os.path.basename(path)
    assert copy.is_file()
    assert ar.fingerprint(str(copy))["sha256"] == ar.fingerprint(path)["sha256"]
    assert (target / (os.path.basename(path) + ".sha256")).is_file()


def test_offline_keeps_the_copy_queued_and_never_raises(shop, monkeypatch):
    db = shop["db"]
    blocker = shop["tmp"] / "not-a-folder"
    blocker.write_text("x")                        # مسار مش مجلد = زي الشبكة اللي وقعت
    offsite.save_settings(folder=str(blocker), enabled=True)
    path = ar.write_backup(db, "manual")
    res = offsite.run_pending()                    # ما بترفعش خطأ
    assert res["done"] == 0 and res["failed"] == 1
    q = offsite._read_queue()
    assert [i["name"] for i in q] == [os.path.basename(path)]     # لسه في الطابور
    assert q[0]["tries"] == 1 and q[0]["next_try_at"] > q[0]["added_at"]
    st = offsite.status()
    assert st["pending"] == 1 and st["last_error"]
    # والنسخة المحلية موجودة وسليمة برغم فشل النسخة التانية
    assert os.path.isfile(path) and ar.fingerprint(path)["bytes"] > 0


def test_offsite_is_off_until_he_picks_a_folder(shop):
    offsite.save_settings(enabled=True, folder="")
    assert offsite.settings()["enabled"] is False
    offsite.save_settings(folder="/tmp/does-not-matter", enabled=False)
    assert offsite.settings()["enabled"] is False
