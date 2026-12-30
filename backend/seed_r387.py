"""قاعدة تجربة r387: شراء عربية آجل من مورد ← مستند شراء حقيقي (عشان شاشة المرتجع تتعرض ببيانات)."""
import os, sys
path = "/tmp/r387.db"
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
SUP = "معرض الأمانة للسيارات"
cl.post("/api/v1/suppliers", json={"name": SUP, "phone": "01099887766"}, headers=H)
for i, (model, price) in enumerate([("كورولا", 500000), ("النترا", 620000)], start=1):
    r = cl.post("/api/v1/cars/vehicles", headers=H, json={
        "brand": "تويوتا" if i == 1 else "هيونداي", "model": model, "vin": f"R387-{i}",
        "car_kind": "used", "plate_no": f"س ر ق 38{i}", "purchase_price": price, "paid_from": "2000",
        "seller_kind": "dealer", "seller_name": SUP, "seller_phone": "01099887766",
        "inspection": {"motor": "ok"}, "inspected_on": "2026-12-20"})
    print("car", i, r.status_code)
print("invoices", [(x["number"], x["supplier_name"], x["total"]) for x in cl.get("/api/v1/purchases/invoices", headers=H).json()])
