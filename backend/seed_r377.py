"""حجز → إلغاء → كشف = قايمة العملاء، وبيع العربية المحجوزة لصاحب الحجز.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_reservation_sale.py
"""
import os, sys, tempfile
if os.path.exists("/tmp/r377.db"):
    os.remove("/tmp/r377.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule
from app.services.seed import run_seed
from app.main import app
from fastapi.testclient import TestClient

path = "/tmp/r377.db"
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}

def car(i, price, asking):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"RS-{i}",
        plate_no=f"ر س {i}", car_kind="used", purchase_price=price, asking_price=asking,
        paid_from="2000", seller_name="معرض النور", status="available"), headers=H)
    assert r.status_code < 400, r.text
    pid = r.json()["product_id"]
    cl.post(f"/api/v1/cars/vehicles/{pid}/inspection",
            json={"items": {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")},
                  "score": 9}, headers=H)
    return pid


p1 = car(1, 200000, 250000)
r = cl.post(f"/api/v1/cars/vehicles/{p1}/reserve", json={"customer_name": "كريم عادل", "amount": 200000,
                                                         "customer_phone": "01000005555"}, headers=H)
cl.post(f"/api/v1/cars/vehicles/{p1}/release", headers=H)
p2 = car(2, 200000, 400000)
cl.post(f"/api/v1/cars/vehicles/{p2}/reserve", json={"customer_name": "هشام صابر", "amount": 100000,
                                                     "customer_phone": "01000006666"}, headers=H)
print("seeded", p1, p2)
