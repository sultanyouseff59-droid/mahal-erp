"""قرارات r376: مبلغ الاسترجاع مقفول · رسالة الاسترجاع التاني · الحجز بيتوصل بعميل · العربية ترجع للبيع.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_car_return_flow.py
"""
import os, sys, tempfile
if os.path.exists("/tmp/r376.db"):
    os.remove("/tmp/r376.db")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule
from app.services.seed import run_seed
from app.main import app
from fastapi.testclient import TestClient

path = "/tmp/r376.db"
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}

def car(i, price, asking):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"CF-{i}",
        plate_no=f"ق ف {i}", car_kind="used", purchase_price=price, asking_price=asking,
        paid_from="2000", seller_name="معرض النور", status="available"), headers=H)
    assert r.status_code < 400, r.text
    pid = r.json()["product_id"]
    cl.post(f"/api/v1/cars/vehicles/{pid}/inspection",
            json={"items": {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")},
                  "score": 9}, headers=H)
    return pid


p1 = car(1, 300000, 400000)
r = cl.post(f"/api/v1/cars/vehicles/{p1}/sell", json={"sale_price": 400000, "method_code": "cash",
    "customer_name": "سامي فؤاد", "customer_phone": "01000002222",
    "payments": [{"method_code": "cash", "amount": 400000}], "rest_on_credit": False}, headers=H)
print("invoice:", r.json()["number"])

p2 = car(2, 200000, 250000)
r = cl.post(f"/api/v1/cars/vehicles/{p2}/reserve", json={"customer_name": "هالة منير", "amount": 200000,
                                                          "customer_phone": "01000004444",
                                                          "until_date": "2027-02-01"}, headers=H)
res_id = r.json()["id"]
r = cl.post("/api/v1/cars/refunds", json={"kind": "reservation", "reservation_id": res_id, "amount": 120000,
                                          "reason": "العميل لغى الحجز"}, headers=H)
rid = r.json()["id"]
cl.post(f"/api/v1/cars/refunds/{rid}/review", json={"approve": True}, headers=H)
cl.post(f"/api/v1/cars/refunds/{rid}/execute", json={"method_code": "cash"}, headers=H)
with engine.connect() as cn:
    cid = cn.execute(text("select customer_id from car_reservations where id=:i"), {"i": res_id}).scalar()
st = cl.get(f"/api/v1/statements/party/customer/{cid}", headers=H).json()
print("customer:", cid, st["totals"])
for row in st["rows"]:
    print("  ROW", row["type_ar"], "|", row["memo"][:90], "|", row["debit"], row["credit"], row["balance"])
