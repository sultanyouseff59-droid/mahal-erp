"""تجهيز بيانات السكرين لـ r374: إلغاء حجز جزئي + رد مبلغ على فاتورة مدفوعة.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 seed_r374.py
"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule
from app.services.seed import run_seed
from app.main import app
from fastapi.testclient import TestClient

DB = "/tmp/r374.db"
if os.path.exists(DB):
    os.remove(DB)
engine = create_engine("sqlite+pysqlite:///" + DB)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}


def car(i, price, asking):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"SEED-{i}",
        plate_no=f"س ي {i}", car_kind="used", purchase_price=price, asking_price=asking,
        paid_from="2000", seller_name="معرض النور", status="available"), headers=H)
    assert r.status_code < 400, r.text
    pid = r.json()["product_id"]
    cl.post(f"/api/v1/cars/vehicles/{pid}/inspection",
            json={"items": {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")},
                  "score": 9}, headers=H)
    return pid


# ١) إلغاء حجز جزئي: عربون 200,000 — رد 120,000 — محتجز 80,000
cl.post("/api/v1/cars/customers", json={"name": "سيد كمال"}, headers=H)
p1 = car(1, 200000, 250000)
r = cl.post(f"/api/v1/cars/vehicles/{p1}/reserve", json={"customer_name": "سيد كمال", "amount": 200000,
                                                        "customer_phone": "01000000777",
                                                        "until_date": "2027-01-15"}, headers=H)
res_id = r.json()["id"]
r = cl.post("/api/v1/cars/refunds", json={"kind": "reservation", "reservation_id": res_id, "amount": 120000,
                                          "reason": "العميل لغى الحجز"}, headers=H)
rid = r.json()["id"]
cl.post(f"/api/v1/cars/refunds/{rid}/review", json={"approve": True}, headers=H)
r = cl.post(f"/api/v1/cars/refunds/{rid}/execute", json={"method_code": "cash"}, headers=H)
print("cancel:", r.status_code, {k: r.json().get(k) for k in ("deposit", "refunded", "forfeited")})

# ٢) رد مبلغ على فاتورة مدفوعة بالكامل
p2 = car(2, 300000, 400000)
r = cl.post(f"/api/v1/cars/vehicles/{p2}/sell", json={"sale_price": 400000, "method_code": "cash",
    "customer_name": "منى عبد الله", "customer_phone": "01000000999",
    "payments": [{"method_code": "cash", "amount": 400000}], "rest_on_credit": False}, headers=H)
assert r.status_code < 400, r.text
inv = r.json()
r = cl.post("/api/v1/cars/refunds", json={"kind": "other", "invoice_number": inv["number"], "amount": 50000,
                                          "reason": "خصم اتفاق عليه بعد البيع"}, headers=H)
rid2 = r.json()["id"]
cl.post(f"/api/v1/cars/refunds/{rid2}/review", json={"approve": True}, headers=H)
r = cl.post(f"/api/v1/cars/refunds/{rid2}/execute", json={"method_code": "cash"}, headers=H)
print("other refund:", r.status_code)

with engine.connect() as cn:
    for code, name in (("2200", "عربون"), ("4295", "إيراد إلغاء"), ("4100", "مرتجع"), ("1200", "عملاء")):
        v = cn.execute(text("select coalesce(sum(coalesce(l.credit,0)-coalesce(l.debit,0)),0) from journal_lines l "
                            "join accounts a on a.id=l.account_id where a.code=:c"), {"c": code}).scalar()
        print(f"{code} {name} = {v}")
    cust = cn.execute(text("select id from customers where name='منى عبد الله'")).scalar()
print("customer_id منى:", cust)
