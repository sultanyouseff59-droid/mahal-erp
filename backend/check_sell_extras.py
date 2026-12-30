"""r378: مصاريف إضافية على العقد بتدخل الفاتورة، و«آخر شراء» في ملف العميل.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_sell_extras.py
"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule
from app.services.seed import run_seed
from app.main import app
from fastapi.testclient import TestClient

path = os.path.join(tempfile.mkdtemp(prefix="r378-"), "t.db")
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}
fails = []


def ok(name, cond, detail=""):
    if not cond:
        fails.append(name)
    print(("PASS  " if cond else "FAIL  ") + name + ((" — " + str(detail)) if detail else ""))


def car(i, price, asking):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"EX-{i}",
        plate_no=f"ا خ {i}", car_kind="used", purchase_price=price, asking_price=asking,
        paid_from="2000", seller_name="معرض النور", status="available"), headers=H)
    assert r.status_code < 400, r.text
    pid = r.json()["product_id"]
    cl.post(f"/api/v1/cars/vehicles/{pid}/inspection",
            json={"items": {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")},
                  "score": 9}, headers=H)
    return pid


pid = car(1, 300000, 400000)
r = cl.post("/api/v1/cars/deals", json={"product_id": pid, "car_kind": "used",
    "customer_name": "نادر حسن", "customer_phone": "01000008888",
    "agreed_price": 400000, "extra_fees": 10000,
    "payments": [{"kind": "cash", "method_code": "cash", "amount": 410000}]}, headers=H)
ok("١) الصفقة اتحفظت", r.status_code < 400, f"HTTP {r.status_code} {r.text[:120]}")
deal = r.json()
ok("١) إجمالي الصفقة 410,000", abs(float(deal.get("net_total") or 0) - 410000) < 0.01, deal.get("net_total"))
r = cl.post(f"/api/v1/cars/deals/{deal['id']}/approve", json={"price": True}, headers=H)
r = cl.post(f"/api/v1/cars/deals/{deal['id']}/invoice", headers=H)
ok("١) الفاتورة اتعملت", r.status_code < 400, f"HTTP {r.status_code} {r.text[:140]}")
res = r.json().get("result", {}) if r.status_code < 400 else {}
ok("١) الفاتورة بإجمالي الصفقة 410,000 (المصاريف جواها)", abs(float(res.get("sale_price") or 0) - 410000) < 0.01,
   res.get("sale_price"))
with engine.connect() as cn:
    inv_total = cn.execute(text("select total from sales_invoices order by id desc limit 1")).scalar()
ok("١) مستند الفاتورة 410,000", abs(float(inv_total or 0) - 410000) < 0.01, inv_total)
cust = cl.post("/api/v1/cars/customers", json={"name": "نادر حسن"}, headers=H).json()["id"]
f = cl.get("/api/v1/cars/customer", params={"name": "نادر حسن"}, headers=H).json()
ok("٢) ملف العميل بيرجّع آخر شراء", bool(f.get("last_buy")), f"last_buy={f.get('last_buy')}")
st = cl.get(f"/api/v1/statements/party/customer/{cust}", headers=H).json()
ok("٢) الكشف: 410,000 والباقي صفر", abs(float(st["totals"]["charged"]) - 410000) < 0.01
   and abs(float(st["totals"]["balance"])) < 0.01, st["totals"])

# ٣) إلغاء العقد من شاشة البيع: بيحوّل لطلب استرجاع كامل
pv = cl.get("/api/v1/cars/refunds/preview", params={"invoice_number": res.get("number")}, headers=H).json()
ok("٣) معاينة الفاتورة متاحة لإلغاء العقد", pv.get("found") and abs(float(pv.get("total") or 0) - 410000) < 0.01, pv.get("total"))
r = cl.post("/api/v1/cars/refunds", json={"kind": "car_return", "invoice_number": res.get("number"),
                                          "amount": pv.get("total"), "reason": "إلغاء عقد"}, headers=H)
ok("٣) طلب إلغاء العقد اتفتح", r.status_code == 201, f"HTTP {r.status_code} {r.text[:120]}")

print("\nالنتيجة:", f"{len(fails)} فشل" if fails else "كله سليم")
