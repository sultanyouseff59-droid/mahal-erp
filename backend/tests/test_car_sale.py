"""بيع العربية: فاتورة حقيقية، مخزون بيخرج، حالة مباعة، وممنوع تتباع مرتين.

الربح الفعلي بيتقاس على التكلفة اللي الفاتورة سحبتها من المخزون — يعني شاملة المصاريف
اللي اتحطت على العربية قبل البيع (نقل/فحص/صيانة/تخليص)، مش سعر الشراء بس.
"""
import os
import tempfile
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

import app.core.sqlite_compat  # noqa: F401
from app.api.deps import get_current_user
from app.core.database import get_db
from app.main import app
from app.models import (Base, Brand, CarDetail, Company, CompanyModule, ProductVariant,
                        SalesInvoice, SalesInvoiceLine, StockBalance, User, Warehouse)
from app.services.seed import run_seed


@pytest.fixture()
def world():
    path = os.path.join(tempfile.mkdtemp(prefix="car-sale-"), "t.db")
    engine = create_engine("sqlite+pysqlite:///" + path)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    run_seed(db)
    c = db.scalar(select(Company))
    # حرّاس الوحدات بيقرأوا من الـSession العام: نوجّهه لنفس الداتابيز المؤقتة
    import app.core.database as dbmod
    dbmod.SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db.add(CompanyModule(company_id=c.id, module_key="cars", enabled=True))
    db.commit()
    u = db.scalar(select(User).order_by(User.id))
    if u is None:
        u = User(username="admin", email="a@x.y", full_name="Admin", hashed_password="x", is_superuser=True)
        db.add(u)
    u.is_superuser = True
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: u
    yield TestClient(app), db, c
    app.dependency_overrides.clear()


def _register(client, db, vin="VIN-TEST-1", plate=None):
    # اللوحة بقت مطلوبة زي الشاسيه: بنشتق لوحة من الشاسيه عشان كل عربية تبقى مختلفة
    car = {"brand": "كيا", "model": "سيراتو", "model_year": 2021, "vin": vin,
           "plate_no": plate or ("PL-" + str(vin).replace("VIN-", "")),
           "status": "ready", "purchase_price": 300000, "asking_price": 360000}
    res = client.post("/api/v1/cars/vehicles", json=car)
    assert res.status_code == 201, res.text
    pid = res.json()["product_id"]
    # البيع بقى بيتطلب فحص مسجّل للعربية المستعملة. الاختبارات دي عن الحسابات والتسعير،
    # فبنسجّل الفحص هنا (زي ما صاحب المعرض بيعمله من ملف العربية) عشان تختبر موضوعها.
    detail = db.scalar(select(CarDetail).where(CarDetail.product_id == pid))
    if detail is not None and detail.inspected_on is None:
        detail.inspected_on = date.today()
        detail.inspection_score = 90
        db.commit()
    return pid


def test_sell_posts_invoice_moves_stock_and_marks_sold(world):
    client, db, c = world
    pid = _register(client, db)
    assert client.post(f"/api/v1/cars/vehicles/{pid}/expenses",
                       json={"kind": "maintenance", "amount": 5000, "capitalised": True}).status_code == 200

    res = client.post(f"/api/v1/cars/vehicles/{pid}/sell",
                      json={"sale_price": 360000, "method_code": "cash", "customer_name": "أحمد"})
    assert res.status_code == 201, res.text
    out = res.json()
    # التكلفة = شراء 300,000 + صيانة 5,000، والربح = 360,000 − 305,000
    assert out["cost"] == pytest.approx(305000.0)
    assert out["profit"] == pytest.approx(55000.0)
    assert out["number"].startswith("INV-")

    detail = db.scalar(select(CarDetail).where(CarDetail.product_id == pid))
    assert detail.status == "sold"
    variant = db.scalar(select(ProductVariant).where(ProductVariant.product_id == pid))
    on_hand = db.scalar(select(func.coalesce(func.sum(StockBalance.on_hand), 0))
                        .where(StockBalance.variant_id == variant.id))
    assert Decimal(on_hand) == 0, "البيع لازم يخرج العربية من المخزون"
    assert db.scalar(select(func.count(SalesInvoice.id))) == 1


def test_a_car_cannot_be_sold_twice(world):
    client, db, c = world
    pid = _register(client, db, vin="VIN-TEST-2")
    assert client.post(f"/api/v1/cars/vehicles/{pid}/sell",
                       json={"sale_price": 350000}).status_code == 201
    again = client.post(f"/api/v1/cars/vehicles/{pid}/sell", json={"sale_price": 350000})
    assert again.status_code == 409
    assert db.scalar(select(func.count(SalesInvoiceLine.id))) == 1


def test_the_deposit_is_applied_not_taken_twice(world):
    client, db, c = world
    pid = _register(client, db, vin="VIN-TEST-3")
    assert client.post(f"/api/v1/cars/vehicles/{pid}/reserve",
                       json={"customer_name": "منى", "amount": 20000}).status_code == 200
    res = client.post(f"/api/v1/cars/vehicles/{pid}/sell",
                      json={"sale_price": 340000, "method_code": "cash", "apply_deposit": True})
    assert res.status_code == 201, res.text
    assert res.json()["deposit_used"] == pytest.approx(20000.0)
    # العربون اللي دخل قبل كده مايتحسبش كاش تاني: إجمالي المدفوعات على الفاتورة = سعر البيع
    from app.models import SalesPayment
    paid = db.scalar(select(func.coalesce(func.sum(SalesPayment.amount), 0)))
    assert Decimal(paid) == Decimal("340000.00")


def test_trade_in_car_enters_stock_at_its_value_and_the_difference_is_what_the_customer_pays(world):
    """الاستبدال: عربية العميل تدخل المخزن بتقييمها، والفرق بس هو اللي بيتحصّل كاش،
    والمديونية اللي الفاتورة سابتها بتتقفل بعربية العميل — مش بيع نقدي كامل."""
    client, db, c = world
    pid = _register(client, db, vin="VIN-TRADE-SOLD")
    res = client.post(f"/api/v1/cars/vehicles/{pid}/sell", json={
        "sale_price": 400000, "method_code": "cash", "customer_name": "سامي",
        "tradein": {"brand": "فيات", "model": "تيبو", "model_year": 2017, "value": 120000,
                    "plate_no": "ط ي ر 111", "vin": "VIN-TRADE-IN-1"}})
    assert res.status_code == 201, res.text
    out = res.json()
    assert out["tradein"]["value"] == pytest.approx(120000.0)
    assert out["cash_received"] == pytest.approx(280000.0)     # 400,000 − 120,000

    # عربية العميل بقت عربية في المعرض، في المخزن، وبتكلفة = تقييمها
    from app.models import CarTradeIn
    link = db.scalar(select(CarTradeIn))
    assert link is not None and Decimal(link.amount) == Decimal("120000.00")
    traded = db.scalar(select(CarDetail).where(CarDetail.product_id == link.tradein_product_id))
    assert traded is not None and traded.status == "ready"
    assert Decimal(traded.purchase_price) == Decimal("120000.00")
    variant = db.scalar(select(ProductVariant).where(ProductVariant.product_id == link.tradein_product_id))
    on_hand = db.scalar(select(func.coalesce(func.sum(StockBalance.on_hand), 0))
                        .where(StockBalance.variant_id == variant.id))
    assert Decimal(on_hand) == 1, "عربية العميل لازم تدخل المخزن مرة واحدة"


def test_the_same_trade_in_car_is_never_stocked_twice(world):
    client, db, c = world
    # عربية العميل مسجلة عندنا أصلاً
    other = _register(client, db, vin="VIN-CUSTOMER-CAR")
    pid = _register(client, db, vin="VIN-SOLD-2")
    res = client.post(f"/api/v1/cars/vehicles/{pid}/sell", json={
        "sale_price": 300000, "customer_name": "هشام",
        "tradein": {"product_id": other, "value": 90000}})
    assert res.status_code == 201, res.text
    variant = db.scalar(select(ProductVariant).where(ProductVariant.product_id == other))
    on_hand = db.scalar(select(func.coalesce(func.sum(StockBalance.on_hand), 0))
                        .where(StockBalance.variant_id == variant.id))
    assert Decimal(on_hand) <= 1, "مفيش عربية تتسجل في المخزن مرتين"


def test_a_sold_car_cannot_be_reserved_and_release_puts_it_back_on_sale(world):
    client, db, c = world
    pid = _register(client, db, vin="VIN-RES-1")
    assert client.post(f"/api/v1/cars/vehicles/{pid}/reserve",
                       json={"customer_name": "علي", "amount": 5000}).status_code == 200
    detail = db.scalar(select(CarDetail).where(CarDetail.product_id == pid))
    assert detail.status == "reserved"
    assert client.post(f"/api/v1/cars/vehicles/{pid}/release").status_code == 200
    db.refresh(detail)
    assert detail.status == "ready", "إلغاء الحجز بيرجّع العربية جاهزة للبيع"


def test_a_work_order_costs_land_on_the_car_and_closing_puts_it_back_on_sale(world):
    """فحص/أمر شغل: بنوده بتتضاف على التكلفة الحقيقية، والإقفال بيرجّع العربية جاهزة للبيع."""
    client, db, c = world
    pid = _register(client, db, vin="VIN-JOB-1")
    res = client.post(f"/api/v1/cars/vehicles/{pid}/jobs",
                      json={"kind": "work", "title": "سمكرة ودهان", "vendor": "ورشة الحاج سيد"})
    assert res.status_code == 201, res.text
    job_id = res.json()["id"]
    detail = db.scalar(select(CarDetail).where(CarDetail.product_id == pid))
    assert detail.status == "service", "فتح أمر شغل بيحوّل حالة العربية للصيانة"

    assert client.post(f"/api/v1/cars/jobs/{job_id}/lines",
                       json={"description": "دهان كامل", "amount": 4000}).status_code == 201
    assert client.post(f"/api/v1/cars/jobs/{job_id}/lines",
                       json={"description": "فوانيس", "amount": 1500}).status_code == 201
    jobs = client.get(f"/api/v1/cars/vehicles/{pid}/jobs").json()
    assert jobs["total"] == pytest.approx(5500.0)

    car = client.get(f"/api/v1/cars/vehicles/{pid}").json()
    assert car["real_cost"] == pytest.approx(305500.0)
    maintenance = next(l for l in car["cost_lines"] if l["kind"] == "maintenance")
    assert maintenance["amount"] == pytest.approx(5500.0)

    assert client.post(f"/api/v1/cars/jobs/{job_id}/close").status_code == 200
    db.refresh(detail)
    assert detail.status == "ready", "إقفال أمر الشغل بيرجّع العربية جاهزة للبيع"
    assert client.post(f"/api/v1/cars/jobs/{job_id}/lines",
                       json={"description": "بند بعد الإقفال", "amount": 100}).status_code == 400


def _balance(db, code):
    from app.models import Account, JournalLine
    acc = db.scalar(select(Account).where(Account.code == code))
    if acc is None:
        return Decimal("0")
    return db.scalar(select(func.coalesce(func.sum(JournalLine.debit - JournalLine.credit), 0))
                     .where(JournalLine.account_id == acc.id)) or Decimal("0")


def test_installment_plan_moves_the_financed_part_out_of_cash(world):
    """الفاتورة بتحصّل الثمن كله كاش، والخطة هي اللي بتحصّل الباقي: الممول بيتحول من الخزينة
    لأقساط مستحقة، والفايدة تتحجز غير مكتسبة — فالفلوس مش بتتعدّ مرتين."""
    client, db, c = world
    pid = _register(client, db, vin="VIN-PLAN-1")
    assert client.post(f"/api/v1/cars/vehicles/{pid}/sell",
                       json={"sale_price": 360000, "method_code": "cash",
                             "customer_name": "أحمد سمير", "customer_phone": "01000000001"}).status_code == 201
    cash_after_sale = _balance(db, "1000")
    plan = client.post(f"/api/v1/cars/vehicles/{pid}/installments",
                       json={"customer_name": "أحمد سمير", "total": 360000, "down_payment": 60000,
                             "months": 6, "interest_mode": "pct", "interest_value": 10,
                             "interest_basis": "yearly"})
    assert plan.status_code == 200, plan.text
    body = plan.json()
    assert body["total_payable"] == 330000.0
    # الخزينة نزلت بالمبلغ الممول (300,000) بس، والباقي في الأقساط
    assert _balance(db, "1000") == cash_after_sale - Decimal("300000")
    assert _balance(db, "1200") == Decimal("330000")
    assert _balance(db, "1215") == Decimal("-30000")
    # العميل: دفع المقدم بس، والباقي عليه = المطلوب كامل
    rows = client.get("/api/v1/cars/customers").json()
    row = next(r for r in rows["customers"] if r["name"] == "أحمد سمير")
    assert row["bought"] == 360000.0
    assert row["paid"] == 60000.0
    assert row["outstanding"] == 330000.0
    assert row["due_total"] == 390000.0
    # تحصيل قسط: النقد بيرجع للخزينة، والباقي بيقل بنفس المبلغ، والفايدة بتتحقق إيراد
    part = db.execute(select(__import__("app.models", fromlist=["CarInstallmentPart"]).CarInstallmentPart)
                      .order_by(__import__("app.models", fromlist=["CarInstallmentPart"]).CarInstallmentPart.due_on)).scalars().first()
    assert client.post(f"/api/v1/cars/installments/{part.id}/pay").status_code == 200
    assert _balance(db, "1000") == cash_after_sale - Decimal("245000")
    assert _balance(db, "1200") == Decimal("275000")
    row = next(r for r in client.get("/api/v1/cars/customers").json()["customers"] if r["name"] == "أحمد سمير")
    assert row["paid"] == 115000.0 and row["outstanding"] == 275000.0 and row["due_total"] == 390000.0
