"""قاعدة تجربة r390: فاتورة اتردّت بالكامل + واحدة آجل + عربية."""
import os, sys
path = "/tmp/r392.db"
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
SUP = "معرض النور للسيارات"
sup = cl.post("/api/v1/suppliers", json={"name": SUP, "phone": "01066667777"}, headers=H).json()
for i, (model, price) in enumerate([("كورولا", 500000), ("النترا", 620000), ("سيراتو", 400000)], start=1):
    cl.post("/api/v1/cars/vehicles", headers=H, json={
        "brand": "تويوتا", "model": model, "vin": f"R390-{i}", "car_kind": "used",
        "plate_no": f"س ر 39{i}", "purchase_price": price, "paid_from": "2000",
        "seller_kind": "dealer", "seller_name": SUP, "seller_phone": "01066667777",
        "inspection": {"motor": "ok"}, "inspected_on": "2026-12-20", "status": "ready",
        "asking_price": price + 150000})
invs = [i for i in cl.get("/api/v1/purchases/invoices?limit=100", headers=H).json() if i.get("supplier_id") == sup["id"]]
# الأولى: مرتجع كامل. الثانية: مرتجع جزئي (عربية واحدة من ١ مش ممكن) → نستخدم سطر بكمية ١ من عربية تانية
first = [i for i in invs if float(i["total"]) == 500000][0]
line = first["lines"][0]
r = cl.post(f"/api/v1/purchases/invoices/{first['id']}/returns", headers=H,
            json={"lines": [{"invoice_line_id": line["id"], "qty": 1}]})
print("full return", r.status_code, r.json().get("number"))
print("docs", [(x["number"], x["payment_status"], x["balance_due"]) for x in cl.get("/api/v1/purchases/invoices?limit=50", headers=H).json()])
