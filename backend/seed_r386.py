"""قاعدة تجربة r386: مورد + صنف + أمر شراء آجل + مرتجع مورد واحد (عشان الشاشة تتعرض ببيانات)."""
import os, sys
path = "/tmp/r386.db"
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
sup = cl.post("/api/v1/suppliers", json={"name": "معرض الشرق للموردين", "phone": "01011112222"}, headers=H).json()
_b = cl.get("/api/v1/organization/brands", headers=H).json()
brand = _b[0] if _b else cl.post("/api/v1/organization/brands", json={"code": "TST", "name": "ماركة الاختبار"}, headers=H).json()
prod = cl.post("/api/v1/products", json={"brand_id": brand["id"], "name": "زيت موتور 5W-30"}, headers=H).json()
var = cl.post(f"/api/v1/products/{prod['id']}/variants", json={"size_name": "4 لتر", "color_name": "-"}, headers=H).json()
_w = cl.get("/api/v1/organization/warehouses", headers=H).json()
_w = _w.get("warehouses", _w) if isinstance(_w, dict) else _w
wh = _w[0]
inv = cl.post("/api/v1/purchases/invoices", headers=H, json={
    "supplier_id": sup["id"], "warehouse_id": wh["id"], "payments": [],
    "lines": [{"variant_id": var["id"], "qty": 12, "unit_cost": 750}]}).json()
line = inv["lines"][0]
ret = cl.post(f"/api/v1/purchases/invoices/{inv['id']}/returns", headers=H,
              json={"lines": [{"invoice_line_id": line["id"], "qty": 3}], "note": "بضاعة تالفة"})
print("purchase", inv["number"], "return", ret.status_code, ret.json().get("number"), ret.json().get("total"))
