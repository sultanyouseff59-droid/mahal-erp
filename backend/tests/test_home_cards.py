"""كروت الرئيسية: النوع بيحدد الكروت، والأرقام جاية من القاعدة مش من الشاشة.

الاختبارات على قاعدة مؤقتة: بندخل فاتورة وحركة مخزون وعربيات، ونتأكد إن كل كارت بيرجّع
الرقم الصح، وإن الأنواع المختلفة بتطلع كروت مختلفة، وإن قاعدة فاضية مابتوقعش الصفحة.
"""
import os
import tempfile
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.api import industry as api
from app.models import (Account, Base, Brand, CarDetail, CarDocument, CarExpense, CarReservation,
                        Color, Company, JournalEntry, JournalLine, Product, ProductVariant, SalesInvoice,
                        SalesInvoiceLine, Size, StockBalance, User, Warehouse)
from app.services import industry as ind


def _set_type(payload, _req, db, user):
    """تبديل النشاط في التستات من الخدمة مباشرة.

    نقطة الـAPI (`api.set_type`) بقت ترفض أي تغيير بعد أول اختيار (409) — ده قرار المنتج:
    النوع بيتحدد مرة واحدة. اللي التستات بتتحقق منه هو إن التبديل ما بيضيّعش بيانات،
    وده سلوك الخدمة نفسها، فالنداء بقى عليها.
    """
    ind.choose_type(db, payload["key"], user)
    db.commit()



@pytest.fixture()
def db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite+pysqlite:///{path}")
    Base.metadata.create_all(engine)
    S = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    s = S()
    yield s
    s.close()
    # ويندوز: SQLite لسه ماسك الملف بعد إغلاق الجلسة، فالحذف بيفشل بـWinError 32.
    # dispose() بيقفل الاتصال فعلاً، والـtry/except بيمنع فشل التنضيف من إسقاط التست.
    engine.dispose()
    try:
        os.unlink(path)
    except OSError:
        pass


def _shop(db):
    company = Company(code="S1", name="Shop", currency_code="EGP")
    db.add(company)
    db.flush()
    brand = Brand(company_id=company.id, code="B1", name="Brand")
    warehouse = Warehouse(company_id=company.id, code="W1", name="المخزن الرئيسي")
    user = User(username="owner", email="o@x.y", full_name="Owner", hashed_password="x", is_superuser=True)
    db.add_all([brand, warehouse, user])
    db.commit()
    return company, brand, warehouse, user


def _variant(db, product, size, color, on_hand, min_stock=None, sku="S1"):
    v = ProductVariant(product_id=product.id, size_id=size.id if size else None,
                       color_id=color.id if color else None, sku=sku, retail_price=Decimal("400"),
                       wholesale_price=Decimal("200"), min_stock=min_stock)
    db.add(v)
    db.flush()
    return v


def _stock(db, company, warehouse, variant, qty):
    db.add(StockBalance(company_id=company.id, warehouse_id=warehouse.id, variant_id=variant.id,
                        on_hand=Decimal(qty), reserved=Decimal("0")))


def _invoice(db, company, warehouse, user, number, total, lines):
    inv = SalesInvoice(company_id=company.id, number=number, warehouse_id=warehouse.id,
                       total=Decimal(total), created_by_id=user.id, status="posted")
    db.add(inv)
    db.flush()
    for variant, qty, price, cost in lines:
        db.add(SalesInvoiceLine(invoice_id=inv.id, variant_id=variant.id, qty=Decimal(qty),
                                unit_price=Decimal(price), line_total=Decimal(price) * Decimal(qty),
                                unit_cost=Decimal(cost), costed_qty=Decimal(qty)))
    db.commit()
    return inv


UTC_TODAY = datetime.utcnow().date()


def _ledger(db, company, revenue, cogs, day=None):
    day = day or UTC_TODAY
    accs = {}
    for code, typ in (("4000", "revenue"), ("4100", "revenue"), ("5000", "expense")):
        acc = Account(company_id=company.id, code=code, name_ar=code, name_en=code, type=typ)
        db.add(acc)
        db.flush()
        accs[code] = acc
    entry = JournalEntry(company_id=company.id, number="JE-1", entry_date=day,
                         source_type="test", source_id=1)
    db.add(entry)
    db.flush()
    db.add_all([JournalLine(entry_id=entry.id, account_id=accs["4000"].id, debit=0, credit=revenue),
                JournalLine(entry_id=entry.id, account_id=accs["5000"].id, debit=cogs, credit=0)])
    db.commit()


def _seed_clothing(db):
    company, brand, warehouse, user = _shop(db)
    size_l = Size(company_id=company.id, code="L", name="L")
    size_m = Size(company_id=company.id, code="M", name="M")
    black = Color(company_id=company.id, code="BK", name="أسود")
    blue = Color(company_id=company.id, code="BL", name="أزرق")
    db.add_all([size_l, size_m, black, blue])
    db.flush()

    tee = Product(company_id=company.id, brand_id=brand.id, code="P1", name="تيشيرت أوفرسايز")
    jeans = Product(company_id=company.id, brand_id=brand.id, code="P2", name="جينز سليم")
    db.add_all([tee, jeans])
    db.flush()

    v_low = _variant(db, tee, size_l, black, 2, min_stock=4, sku="P1-BK-L")
    v_out = _variant(db, tee, size_m, blue, 0, min_stock=3, sku="P1-BL-M")
    v_ok = _variant(db, jeans, size_m, blue, 12, min_stock=5, sku="P2-BL-M")
    _stock(db, company, warehouse, v_low, 2)
    _stock(db, company, warehouse, v_ok, 12)
    db.commit()

    _invoice(db, company, warehouse, user, "INV-000001", "18450", [(v_ok, 3, 100, 60)])
    _invoice(db, company, warehouse, user, "INV-000002", "2300", [(v_low, 1, 400, 200)])
    _ledger(db, company, revenue=Decimal("20750"), cogs=Decimal("12000"))
    return company


def _seed_cars(db):
    company, brand, warehouse, user = _shop(db)
    today = UTC_TODAY
    cars = []
    for code, name, status, inspection in (
            ("C1", "تويوتا كورولا 2021", "available", today + timedelta(days=3)),
            ("C2", "كيا سيراتو 2022", "available", today + timedelta(days=40)),
            ("C3", "هيونداي إلنترا 2020", "reserved", None),
            ("C4", "نيسان صني 2019", "sold", None)):
        p = Product(company_id=company.id, brand_id=brand.id, code=code, name=name)
        db.add(p)
        db.flush()
        db.add(CarDetail(product_id=p.id, status=status, inspection_due=inspection, plate_no=f"ط م ب {code}"))
        cars.append(p)
    db.flush()
    db.add(CarDocument(product_id=cars[0].id, kind="licence", expires_on=today + timedelta(days=10)))
    db.add(CarReservation(product_id=cars[2].id, customer_name="أ. محمود", amount=Decimal("50000"),
                          status="active"))
    db.add(CarExpense(product_id=cars[0].id, amount=Decimal("15000"), capitalised=True))
    db.commit()

    sold_variant = _variant(db, cars[3], None, None, 0, sku="C4-1")
    _invoice(db, company, warehouse, user, "INV-000010", "415000", [(sold_variant, 1, 415000, 415000)])
    for p in cars[:3]:
        v = _variant(db, p, None, None, 1, sku=f"{p.code}-1")
        _stock(db, company, warehouse, v, 1)
    db.commit()
    return company


def _cards(db, key):
    _set_type({"key": key}, None, db, db.scalar(select(User).limit(1)))
    return {c["key"]: c for c in ind.bundle(db)["cards"]}


def test_clothing_cards_read_real_figures(db):
    _seed_clothing(db)
    cards = _cards(db, "clothing")

    assert cards["sales_today"]["data"]["value"] == "20,750"     # 18,450 + 2,300
    assert cards["sales_today"]["kind"] == "stat"
    assert cards["profit_today"]["data"]["value"] == "8,750"      # 20,750 إيراد - 12,000 تكلفة
    assert cards["pieces_today"]["data"]["value"] == "4"

    low = cards["low_stock"]["data"]
    assert low["rows"] and low["rows"][0]["title"] == "تيشيرت أوفرسايز"
    assert low["rows"][0]["value"] == "باقي 2"
    assert "أسود" in low["rows"][0]["sub"]

    missing = [i["label"] for i in cards["missing_sizes"]["data"]["items"]]
    assert any("تيشيرت أوفرسايز" in label and "M" in label for label in missing)

    movers = cards["best_movers"]["data"]["rows"]
    assert movers and movers[0]["pct"] == 75                     # 3 من 4 قطع على الجينز

    recent = cards["recent_invoices"]["data"]
    assert [r["title"] for r in recent["rows"]][0] == "INV-000002"
    assert "20,750" in recent["footer"]


def test_car_cards_read_real_figures(db):
    _seed_cars(db)
    cards = _cards(db, "cars")

    assert cards["cars_available"]["data"]["value"] == "2"
    assert cards["cars_reserved"]["data"]["value"] == "1"
    assert cards["cars_reserved"]["data"]["hint"].startswith("عربون 50,000")
    assert cards["cars_sold"]["data"]["value"] == "1"

    inspection = cards["inspection_due"]["data"]["rows"]
    assert inspection and inspection[0]["value"] == "بعد 3 يوم"

    docs = [i["label"] for i in cards["documents_expiring"]["data"]["items"]]
    assert docs and "رخصة" in docs[0]

    capital = cards["capital"]["data"]
    assert capital["value"] != "0" and capital["rows"]
    assert "15,000" in capital["rows"][1]["value"]              # المصاريف المرسملة

    profit = cards["profit_per_car"]["data"]["rows"]
    assert profit and profit[0]["title"] == "نيسان صني 2019"


def test_each_industry_gets_its_own_cards(db):
    _seed_clothing(db)
    clothing = _cards(db, "clothing")
    cars = _cards(db, "cars")

    assert "sales_today" in clothing and "sales_today" not in cars
    assert "cars_available" in cars and "cars_available" not in clothing
    assert set(clothing) & set(cars) == {"shortcuts"}
    # الاختصارات نفسها مختلفة
    assert clothing["shortcuts"]["href"] != cars["shortcuts"]["href"]


def test_cards_survive_an_empty_database(db):
    """قاعدة جديدة من غير أي بيانات: الكروت بتظهر بأصفار، مش بخطأ."""
    company, brand, warehouse, user = _shop(db)
    _set_type({"key": "cars"}, None, db, user)
    cards = {c["key"]: c for c in ind.bundle(db)["cards"]}
    assert cards["cars_available"]["data"]["value"] == "0"
    assert cards["capital"]["data"]["value"] == "0"
    assert cards["profit_per_car"]["data"]["rows"] == []
