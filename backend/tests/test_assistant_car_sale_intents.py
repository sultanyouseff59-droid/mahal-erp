"""«ليه آخر عربية اتبيعت» لازم يروح لسبب البيع، والفرع الفاضي يقول «مفيش سبب مسجل».

الخلل اللي الملف ده بيمنعه: على داتا من غير عقد بيع ولا ملاحظات، السؤال كان بيقع على
الرد العام («مش عندي إجابة للسؤال ده») بدل ما يقول مفيش سبب مسجل.
"""
import os
import tempfile

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.core.sqlite_compat  # noqa: F401
from app.api.assistant import _forced_tool, _norm, a_car_sale_reason, a_last_car_sold, ask
from app.models import (Base, Brand, CarDetail, Company, Product, ProductVariant, SalesInvoice,
                        SalesInvoiceLine, User, Warehouse)
from app.services.seed import run_seed


@pytest.fixture()
def world():
    path = os.path.join(tempfile.mkdtemp(prefix="assist-"), "t.db")
    engine = create_engine("sqlite+pysqlite:///" + path)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    run_seed(db)
    u = db.scalar(select(User).order_by(User.id))
    if u is None:
        u = User(username="admin", email="a@x.y", full_name="Admin", hashed_password="x", is_superuser=True)
        db.add(u)
    u.is_superuser = True
    db.commit()
    return db, u


def _sell_a_car(db, u, with_contract_note: bool = False):
    c = db.scalar(select(Company))
    brand = db.scalar(select(Brand).where(Brand.company_id == c.id))
    if brand is None:
        brand = Brand(company_id=c.id, code="MHL", name="Mahal")
        db.add(brand); db.flush()
    wh = db.scalar(select(Warehouse).where(Warehouse.company_id == c.id))
    prod = Product(company_id=c.id, brand_id=brand.id, name="فيات تيبو 2020", code="CAR-T1")
    db.add(prod); db.flush()
    var = ProductVariant(product_id=prod.id, sku="CAR-T1-V1", retail_price=520000)
    db.add(var); db.flush()
    db.add(CarDetail(product_id=prod.id, chassis_no="CH-T1", plate_no="PL-T1", status="sold",
                     purchase_price=415000, asking_price=520000, car_kind="used"))
    inv = SalesInvoice(company_id=c.id, number="INV-T1", warehouse_id=(wh.id if wh else 1), status="posted",
                       total=520000, created_by_id=u.id, customer_name="نور الدين")
    db.add(inv); db.flush()
    db.add(SalesInvoiceLine(invoice_id=inv.id, variant_id=var.id, qty=1, unit_price=520000,
                            line_total=520000, unit_cost=415000))
    db.commit()
    return prod, inv


def test_reason_question_routes_to_reason_even_with_typos():
    for q in ("ليه اخر عربية اتبيعت", "لييه اخر عربيه اتبيعت", "ليه اتباعت العربية دي", "سبب بيع آخر عربية"):
        assert _forced_tool(_norm(q)) == "car_sale_reason", q


def test_last_sold_and_stock_are_different_intents():
    assert _forced_tool(_norm("إيه آخر عربية اتباعت؟")) == "last_car_sold"
    assert _forced_tool(_norm("كام عربية متاحة في المعرض؟")) == "cars_available"
    assert _forced_tool(_norm("إيه آخر عملية بيع؟")) == "last_sale"


def test_reason_branch_says_not_recorded_when_sale_has_no_contract_or_notes(world):
    db, u = world
    _sell_a_car(db, u)
    out = a_car_sale_reason({"db": db, "user": u, "cid": db.scalar(select(Company)).id, "p": {}, "q": "", "tz": 0})
    assert "مفيش سبب مسجل" in out["answer"]
    assert "مش عندي إجابة" not in out["answer"]


def test_reason_question_never_falls_back_to_the_generic_reply(world):
    db, u = world
    _sell_a_car(db, u)
    res = ask(db, u, "ليه اخر عربية اتبيعت", [], 0)
    assert res["kind"] == "answer", res
    assert res["id"] == "car_sale_reason"
    assert "مفيش سبب مسجل" in res["answer"]


def test_last_sold_reports_the_car_not_the_stock_card(world):
    db, u = world
    _sell_a_car(db, u)
    out = a_last_car_sold({"db": db, "user": u, "cid": db.scalar(select(Company)).id, "p": {}, "q": "", "tz": 0})
    assert "فيات تيبو 2020" in out["answer"] and "INV-T1" in out["answer"]
    assert "متاحة في المعرض" not in out["answer"]
