"""رقم القطع لازم يبقى واحد في «المنتجات» و«المخزون».

هو شاف 152 في المنتجات و151 في المخزون. الاتنين بيقروا من نفس دالة الحساب
(app/services/quantities.variant_stock)، لكن شاشة المخزون كانت بتعدّ كمان المقاسات المؤرشفة
(صنف أو مقاس مش متفعّل) اللي لسه ليها رصيد، والمنتجات بتستبعدها — فالفرق كان بيطلع قطعة.
الاختبارات دي بتقفل الباب: نفس القطع من الاتنين، ونفس الرقم حتى مع مقاس مؤرشف ومقاس محجوز.
"""
import os
import tempfile
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.api import inventory as inv_api
from app.api import products as prod_api
from app.models import (Base, Brand, Color, Company, Product, ProductVariant, Size, StockBalance,
                        User, Warehouse)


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


def _shop(db, warehouses=1):
    company = Company(code="S1", name="Shop", currency_code="EGP")
    db.add(company)
    db.flush()
    brand = Brand(company_id=company.id, code="B1", name="Brand")
    user = User(username="owner", email="o@x.y", full_name="Owner", hashed_password="x", is_superuser=True)
    db.add_all([brand, user])
    whs = []
    for i in range(warehouses):
        wh = Warehouse(company_id=company.id, code=f"W{i + 1}", name=f"مخزن {i + 1}")
        db.add(wh)
        whs.append(wh)
    size = Size(company_id=company.id, code="L", name="L")
    color = Color(company_id=company.id, code="BK", name="أسود")
    db.add_all([size, color])
    db.commit()
    return company, brand, user, whs, size, color


def _product(db, company, brand, name, code):
    p = Product(company_id=company.id, brand_id=brand.id, code=code, name=name)
    db.add(p)
    db.flush()
    return p


def _variant(db, product, size, color, sku, active=True):
    v = ProductVariant(product_id=product.id, size_id=size.id, color_id=color.id, sku=sku,
                       retail_price=Decimal("400"), is_active=active)
    db.add(v)
    db.flush()
    return v


def _stock(db, company, warehouse, variant, qty):
    db.add(StockBalance(company_id=company.id, warehouse_id=warehouse.id, variant_id=variant.id,
                        on_hand=Decimal(qty), reserved=Decimal("0")))
    db.commit()


def _pieces_from_products(db, user):
    rows = prod_api.overview(None, 300, db, user)
    return sum(Decimal(str(v["on_hand"])) for p in rows for v in p["variants"])


def _pieces_from_inventory(db, user, warehouse):
    rows = inv_api.list_stock(warehouse.id, include_zero=True, db=db, user=user)
    return sum(Decimal(str(r.on_hand)) for r in rows)


def test_products_and_inventory_count_the_same_pieces(db):
    company, brand, user, whs, size, color = _shop(db)
    tee = _product(db, company, brand, "تيشيرت", "P1")
    jeans = _product(db, company, brand, "جينز", "P2")
    v1 = _variant(db, tee, size, color, "P1-L")
    v2 = _variant(db, jeans, size, color, "P2-L")
    _stock(db, company, whs[0], v1, 5)
    _stock(db, company, whs[0], v2, 3)

    assert _pieces_from_products(db, user) == _pieces_from_inventory(db, user, whs[0]) == Decimal("8")


def test_an_archived_variant_does_not_make_the_two_screens_disagree(db):
    """المقاس المؤرشف مالوش لازمة في عدّاد المعروض — الشاشتين بيعدّوا نفس الحاجة."""
    company, brand, user, whs, size, color = _shop(db)
    tee = _product(db, company, brand, "تيشيرت", "P1")
    v1 = _variant(db, tee, size, color, "P1-L")
    size_xl = Size(company_id=company.id, code="XL", name="XL")
    db.add(size_xl)
    db.flush()
    v_old = _variant(db, tee, size_xl, color, "P1-XL-old", active=False)
    _stock(db, company, whs[0], v1, 5)
    _stock(db, company, whs[0], v_old, 1)

    products = _pieces_from_products(db, user)
    inventory = _pieces_from_inventory(db, user, whs[0])
    assert products == inventory == Decimal("5")


def test_an_archived_product_does_not_make_them_disagree(db):
    company, brand, user, whs, size, color = _shop(db)
    live = _product(db, company, brand, "تيشيرت", "P1")
    gone = _product(db, company, brand, "صنف قديم", "P9")
    gone.is_active = False
    v1 = _variant(db, live, size, color, "P1-L")
    v2 = _variant(db, gone, size, color, "P9-L")
    _stock(db, company, whs[0], v1, 4)
    _stock(db, company, whs[0], v2, 2)

    assert _pieces_from_products(db, user) == _pieces_from_inventory(db, user, whs[0]) == Decimal("4")


def test_the_header_number_equals_the_rows_under_it(db):
    """رقم «قطعة» في الهيدر (inventory/totals) = مجموع الصفوف اللي تحته (inventory/stock) = المنتجات."""
    from app.services.quantities import stock_totals
    company, brand, user, whs, size, color = _shop(db)
    tee = _product(db, company, brand, "تيشيرت", "P1")
    v1 = _variant(db, tee, size, color, "P1-L")
    size_xl = Size(company_id=company.id, code="XL", name="XL")
    db.add(size_xl)
    db.flush()
    v_old = _variant(db, tee, size_xl, color, "P1-XL2", active=False)
    _stock(db, company, whs[0], v1, 6)
    _stock(db, company, whs[0], v_old, 2)

    header = Decimal(stock_totals(db)["pieces"])
    rows = _pieces_from_inventory(db, user, whs[0])
    products = _pieces_from_products(db, user)
    assert header == rows == products == Decimal("6")


def test_a_reserved_piece_counts_once_on_both_screens(db):
    """المحجوز لسه على الرف: بيتعدّ في الاتنين بنفس الرقم، والفرق بس في «المتاح»."""
    company, brand, user, whs, size, color = _shop(db)
    tee = _product(db, company, brand, "تيشيرت", "P1")
    v1 = _variant(db, tee, size, color, "P1-L")
    db.add(StockBalance(company_id=company.id, warehouse_id=whs[0].id, variant_id=v1.id,
                        on_hand=Decimal("3"), reserved=Decimal("2")))
    db.commit()

    rows = prod_api.overview(None, 300, db, user)
    available = sum(Decimal(str(v["available"])) for p in rows for v in p["variants"])
    assert _pieces_from_products(db, user) == _pieces_from_inventory(db, user, whs[0]) == Decimal("3")
    assert available == Decimal("1")
