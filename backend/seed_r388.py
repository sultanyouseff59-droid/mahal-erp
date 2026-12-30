"""قاعدة تجربة r388: عربيتين من مورد — واحدة اتسترجع للمورد وواحدة لسه في المعرض."""
import os, sys
path = "/tmp/r388.db"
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
SUP = "معرض الوفاء للسيارات"
SUP2 = "تاجر سيارات كاش"
cl.post("/api/v1/suppliers", json={"name": SUP, "phone": "01055556666"}, headers=H)
s2 = cl.post("/api/v1/suppliers", json={"name": SUP2, "phone": "01055557777"}, headers=H).json()
cars = [("تويوتا", "كورولا", 500000, SUP, "01055556666", "2000"),
        ("هيونداي", "النترا", 620000, SUP, "01055556666", "2000"),
        ("كيا", "سيراتو", 400000, SUP2, "01055557777", "1000")]
for i, (brand, model, price, seller, phone, pay) in enumerate(cars, start=1):
    cl.post("/api/v1/cars/vehicles", headers=H, json={
        "brand": brand, "model": model, "vin": f"R388-{i}", "car_kind": "used",
        "plate_no": f"س ر 38{i}", "purchase_price": price, "paid_from": pay,
        "seller_kind": "dealer", "seller_name": seller, "seller_phone": phone,
        "inspection": {"motor": "ok"}, "inspected_on": "2026-12-20", "status": "ready"})
invs = cl.get("/api/v1/purchases/invoices?limit=100", headers=H).json()
first = [i for i in invs if i["supplier_name"] == SUP][-1]
line = first["lines"][0]
r = cl.post(f"/api/v1/purchases/invoices/{first['id']}/returns", headers=H,
            json={"lines": [{"invoice_line_id": line["id"], "qty": 1}], "note": "العربية رجعت للمورد"})
print("return", r.status_code, r.json().get("number"))
print("vehicles", len(cl.get("/api/v1/cars/vehicles", headers=H).json()["vehicles"]))
print("suppliers", [(x["name"], x["purchases_total"], x["purchases_count"]) for x in cl.get("/api/v1/suppliers", headers=H).json()])
