"""قاعدة تجربة r389: شراء كاش · آجل · دفع جزئي — حالات المستند."""
import os, sys
path = "/tmp/r389.db"
if os.path.exists(path):
    os.remove(path)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule
from app.services.seed import run_seed
from app.main import app
from fastapi.testclient import TestClient

engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit(); db.close()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}
SUP = "معرض الشرق للسيارات"
sup = cl.post("/api/v1/suppliers", json={"name": SUP, "phone": "01012345678"}, headers=H).json()
cases = [("كاش", 500000, "1000", None), ("آجل", 620000, "2000", None),
         ("جزئي", 400000, "2000", [{"method_code": "cash", "amount": 150000}])]
for i, (name, price, pay, payments) in enumerate(cases, start=1):
    body = {"brand": "تويوتا", "model": name, "vin": f"R389-{i}", "car_kind": "used",
            "plate_no": f"س ر 38{i}", "purchase_price": price, "paid_from": pay,
            "seller_kind": "dealer", "seller_name": SUP, "seller_phone": "01012345678",
            "inspection": {"motor": "ok"}, "inspected_on": "2026-12-20", "status": "ready"}
    if payments:
        body["payments"] = payments
    r = cl.post("/api/v1/cars/vehicles", headers=H, json=body)
    print(name, r.status_code)
print([(x["number"], x["total"], x["amount_paid"], x["balance_due"]) for x in cl.get("/api/v1/purchases/invoices?limit=50", headers=H).json()])
