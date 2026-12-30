"""بيع عربية عليها حجز نشط من أي مسار: العربون بيتخصم، 2200 يتقفل، والعميل يدفع سعر العربية بس.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_reserved_sale_deposit.py
"""
import os, sys, tempfile
if os.path.exists("/tmp/r381.db"):
    os.remove("/tmp/r381.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule
from app.services.seed import run_seed
from app.main import app
from fastapi.testclient import TestClient

path = "/tmp/r381.db"
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}

def car(i, price, asking):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"RD-{i}",
        plate_no=f"ر د {i}", car_kind="used", purchase_price=price, asking_price=asking,
        paid_from="2000", seller_name="معرض النور", status="available"), headers=H)
    assert r.status_code < 400, r.text
    pid = r.json()["product_id"]
    cl.post(f"/api/v1/cars/vehicles/{pid}/inspection",
            json={"items": {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")},
                  "score": 9}, headers=H)
    return pid


pid = car(1, 400000, 700000)
cl.post(f"/api/v1/cars/vehicles/{pid}/reserve", json={"customer_name": "سامح راضي", "amount": 50000,
                                                     "customer_phone": "01000007777"}, headers=H)
r = cl.post("/api/v1/cars/deals", json={"product_id": pid, "car_kind": "used",
    "customer_name": "سامح راضي", "customer_phone": "01000007777", "agreed_price": 650000,
    "payments": [{"kind": "cash", "method_code": "cash", "amount": 650000}]}, headers=H)
did = r.json()["id"]
cl.post(f"/api/v1/cars/deals/{did}/approve", json={"price": True}, headers=H)
r = cl.post(f"/api/v1/cars/deals/{did}/invoice", headers=H)
print("invoice", r.status_code)
cust = cl.post("/api/v1/cars/customers", json={"name": "سامح راضي"}, headers=H).json()["id"]
st = cl.get(f"/api/v1/statements/party/customer/{cust}", headers=H).json()
print("totals", st["totals"])
for row in st["rows"]:
    print("  ROW", row["type_ar"], "|", row["memo"][:70], "|", row["debit"], row["credit"], row["balance"])
