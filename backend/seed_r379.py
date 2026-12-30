import os, sys, tempfile
if os.path.exists("/tmp/r379.db"):
    os.remove("/tmp/r379.db"), traceback
sys.path.insert(0, os.getcwd())
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule
from app.services.seed import run_seed
from app.main import app
from fastapi.testclient import TestClient

path = "/tmp/r379.db"
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit()   # النشاط مفعّل بس الحسابات مش متزرعة
cl = TestClient(app, raise_server_exceptions=True)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}


r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model="كورولا", vin="X9", plate_no="س ص 9",
    car_kind="used", purchase_price=200000, asking_price=700000, paid_from="2000", seller_name="معرض",
    status="available"), headers=H)
pid = r.json()["product_id"]
cl.post(f"/api/v1/cars/vehicles/{pid}/inspection",
        json={"items": {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")},
              "score": 9}, headers=H)
r = cl.post("/api/v1/cars/deals", json={"product_id": pid, "car_kind": "used", "customer_name": "عميل تقسيط",
    "customer_phone": "01000009999", "agreed_price": 628000,
    "payments": [{"kind": "cash", "method_code": "cash", "amount": 100000},
                 {"kind": "instalment", "amount": 528000, "instalment_months": 12, "interest": 0}]}, headers=H)
did = r.json()["id"]
cl.post(f"/api/v1/cars/deals/{did}/approve", json={"price": True}, headers=H)
r = cl.post(f"/api/v1/cars/deals/{did}/invoice", headers=H)
print("invoice", r.status_code, r.json().get("result", {}).get("plan_id") if r.status_code < 400 else r.text[:120])
