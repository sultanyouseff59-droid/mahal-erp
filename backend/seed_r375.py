"""كشف حساب العميل مع استرجاع عربية: مبيعات 900,000 · مدفوع 650,000 · الباقي 250,000.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_statement_returns.py
"""
import os, sys, tempfile
if os.path.exists("/tmp/r375.db"):
    os.remove("/tmp/r375.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule
from app.services.seed import run_seed
from app.main import app
from fastapi.testclient import TestClient

path = "/tmp/r375.db"
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}

def car(i, price, asking):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"SR-{i}",
        plate_no=f"ك ر {i}", car_kind="used", purchase_price=price, asking_price=asking,
        paid_from="2000", seller_name="معرض النور", status="available"), headers=H)
    assert r.status_code < 400, r.text
    pid = r.json()["product_id"]
    cl.post(f"/api/v1/cars/vehicles/{pid}/inspection",
            json={"items": {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")},
                  "score": 9}, headers=H)
    return pid


def sell(pid, price, paid):
    r = cl.post(f"/api/v1/cars/vehicles/{pid}/sell", json={"sale_price": price, "method_code": "cash",
        "customer_name": "محمود السيد", "customer_phone": "01000001111",
        "payments": [{"method_code": "cash", "amount": paid}] if paid else [],
        "rest_on_credit": paid < price}, headers=H)
    assert r.status_code < 400, r.text
    return r.json()


sell(car(1, 400000, 500000), 500000, 500000)
sell(car(2, 300000, 400000), 400000, 150000)
inv3 = sell(car(3, 250000, 300000), 300000, 300000)
r = cl.post("/api/v1/cars/refunds", json={"invoice_number": inv3["number"], "amount": 300000,
                                          "reason": "استرجاع كامل"}, headers=H)
rid = r.json()["id"]
cl.post(f"/api/v1/cars/refunds/{rid}/review", json={"approve": True}, headers=H)
r = cl.post(f"/api/v1/cars/refunds/{rid}/execute", json={"method_code": "cash"}, headers=H)
print("return:", r.status_code)
cid = cl.post("/api/v1/cars/customers", json={"name": "محمود السيد"}, headers=H).json()["id"]
st = cl.get(f"/api/v1/statements/party/customer/{cid}", headers=H).json()
print("totals:", st["totals"])
print("customer_id:", cid)
