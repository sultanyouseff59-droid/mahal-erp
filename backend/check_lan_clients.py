"""أكتر من كمبيوتر على نفس الشبكة: دور الجهاز، تحذير الرئيسيين، وترقيم متزامن.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_lan_clients.py
"""
import os, sys, tempfile, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule
from app.services.seed import run_seed
from app.main import app
from fastapi.testclient import TestClient

path = os.path.join(tempfile.mkdtemp(prefix="lan-"), "t.db")
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit(); db.close()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}
results = []


def ok(name, cond, detail):
    results.append(bool(cond))
    print(("PASS  " if cond else "FAIL  ") + name + " — " + detail)


# ١) دور الجهاز على الشبكة
lan = cl.get("/api/v1/system/lan", headers=H)
lj = lan.json() if lan.status_code == 200 else {}
ok("١) الجهاز بيعرّف نفسه (اسم/عنوان/بورت)", lan.status_code == 200 and bool(lj.get("name") or lj.get("url")),
   f"HTTP {lan.status_code} name={lj.get('name')} url={lj.get('url')} port={lj.get('port')}")
ok("١) مفيش تحذير رئيسي تاني في الوضع العادي", lj.get("peer_count") == 0 and lj.get("warning") is None,
   f"peers={lj.get('peer_count')} warning={lj.get('warning')}")

# ٢) لو ظهر رئيسي تاني: التحذير بيطلع
from app.services import discovery
discovery._STATE["peers"] = [{"ip": "192.168.1.77", "host": "PC-SHOWROOM-2", "url": "http://192.168.1.77:3041", "port": 3041}]
lan2 = cl.get("/api/v1/system/lan", headers=H).json()
ok("٢) تحذير جهازين رئيسيين بيطلع بالاسم والعنوان",
   lan2.get("peer_count") == 1 and "رئيسي تاني" in (lan2.get("warning") or "")
   and lan2["peers"][0]["host"] == "PC-SHOWROOM-2", f"{lan2.get('warning')} · {lan2.get('peers')}")
discovery._STATE["peers"] = []

# ٣) نفس اللحظة من جهازين: أرقام مختلفة (مش بس اتسجلوا)
sup = cl.post("/api/v1/suppliers", json={"name": "مورد الشبكة", "phone": "01099990000"}, headers=H).json()
_b = cl.get("/api/v1/organization/brands", headers=H).json()
brand = _b[0] if _b else cl.post("/api/v1/organization/brands", json={"code": "NET", "name": "ماركة الشبكة"}, headers=H).json()
prod = cl.post("/api/v1/products", json={"brand_id": brand["id"], "name": "صنف شبكة"}, headers=H).json()
var = cl.post(f"/api/v1/products/{prod['id']}/variants", json={"size_name": "-", "color_name": "-"}, headers=H).json()
wh = cl.get("/api/v1/organization/warehouses", headers=H).json()[0]
numbers, errors = [], []


def buy():
    try:
        r = cl.post("/api/v1/purchases/invoices", headers=H, json={
            "supplier_id": sup["id"], "warehouse_id": wh["id"], "payments": [],
            "lines": [{"variant_id": var["id"], "qty": 1, "unit_cost": 100}]})
        if r.status_code < 400:
            numbers.append(r.json()["number"])
        else:
            errors.append(f"{r.status_code} {r.text[:80]}")
    except Exception as exc:
        errors.append(str(exc)[:80])


threads = [threading.Thread(target=buy) for _ in range(6)]
[t.start() for t in threads]
[t.join() for t in threads]
ok("٣) ٦ فواتير في نفس اللحظة اتسجلوا", len(numbers) == 6, f"نجح={len(numbers)} أخطاء={errors[:2]}")
ok("٣) كل فاتورة خدت رقم مختلف (مفيش تكرار)", len(set(numbers)) == len(numbers),
   f"أرقام={sorted(numbers)}")

print("النتيجة: " + ("كله سليم" if all(results) else f"{results.count(False)} فشل"))
sys.exit(0 if all(results) else 1)
