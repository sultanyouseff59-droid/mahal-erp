"""قياس ورق البيع: العقد المطبوع لازم يقول نفس فلوس الفاتورة، وعقد واحد لكل بيعة.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_contract_paper.py
١) بيعة آجلة: عقد واحد بس، المدفوع 0، المتبقي كامل، طريقة الدفع «آجل» مش «نقدي».
٢) بيعة كاش: عقد واحد، المدفوع = السعر، المتبقي 0، طريقة الدفع نقدي.
٣) ملف العميل بيرجّع customer_id عشان كشف حسابه يفتح، والكشف بيرجّع حركة.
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

path = os.path.join(tempfile.mkdtemp(prefix="paper-check-"), "t.db")
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}
results = []


def ok(name, cond, detail):
    results.append(bool(cond))
    print(("PASS  " if cond else "FAIL  ") + name + " — " + detail)


def car(i, price):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"PP-{i}",
        plate_no=f"و ر {i}", car_kind="used", purchase_price=price, asking_price=price, paid_from="2000",
        seller_name="معرض النور", status="available"), headers=H)
    assert r.status_code < 400, r.text
    pid = r.json()["product_id"]
    cl.post(f"/api/v1/cars/vehicles/{pid}/inspection",
            json={"items": {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")},
                  "score": 9}, headers=H)
    return pid


def sell(pid, price, payments, credit, name):
    r = cl.post(f"/api/v1/cars/vehicles/{pid}/sell", json={"sale_price": price, "method_code": "cash",
        "customer_name": name, "customer_phone": "01000000999", "payments": payments,
        "rest_on_credit": credit}, headers=H)
    assert r.status_code < 400, r.text
    return r.json()


# ١) بيعة آجلة: عقد واحد وفلوس صح
i1 = sell(car(1, 800000), 1050000, [], True, "عميل آجل كامل")
contracts = cl.get("/api/v1/cars/sale-contracts", params={"limit": 200}, headers=H).json()["contracts"]
mine = [c for c in contracts if c.get("sale_invoice_id") == i1["invoice_id"]]
ok("آجل: عقد واحد بس للفاتورة", len(mine) == 1, f"عدد العقود={len(mine)} {[c['number'] for c in mine]}")
c1 = cl.get(f"/api/v1/cars/sale-contracts/{mine[0]['id']}", headers=H).json()
s1 = c1.get("settlement") or {}
ok("آجل: العقد بيقول مدفوع 0", abs(float(s1.get("cash_paid") or 0)) < 0.01, f"cash_paid={s1.get('cash_paid')}")
ok("آجل: العقد بيقول المتبقي 1,050,000", abs(float(s1.get("remaining") or 0) - 1050000) < 0.01, f"remaining={s1.get('remaining')}")
ok("آجل: طريقة الدفع «آجل» مش نقدي", s1.get("method_code") == "credit", f"method={s1.get('method_code')}")
ok("آجل: إجمالي العقد = الفاتورة", abs(float(s1.get("total") or 0) - 1050000) < 0.01, f"total={s1.get('total')}")

# ٢) بيعة كاش
i2 = sell(car(2, 300000), 400000, [{"method_code": "cash", "amount": 400000}], False, "عميل كاش")
contracts = cl.get("/api/v1/cars/sale-contracts", params={"limit": 200}, headers=H).json()["contracts"]
mine2 = [c for c in contracts if c.get("sale_invoice_id") == i2["invoice_id"]]
ok("كاش: عقد واحد بس للفاتورة", len(mine2) == 1, f"عدد العقود={len(mine2)}")
c2 = cl.get(f"/api/v1/cars/sale-contracts/{mine2[0]['id']}", headers=H).json()
s2 = c2.get("settlement") or {}
ok("كاش: مدفوع = السعر ومتبقي صفر", abs(float(s2.get("cash_paid") or 0) - 400000) < 0.01 and abs(float(s2.get("remaining") or 0)) < 0.01,
   f"cash_paid={s2.get('cash_paid')} remaining={s2.get('remaining')} method={s2.get('method_code')}")

# ٣) ملف العميل: customer_id موجود والكشف بيفتح
f = cl.get("/api/v1/cars/customer", params={"name": "عميل آجل كامل"}, headers=H).json()
ok("ملف العميل: بيرجّع customer_id", bool(f.get("customer_id")), f"customer_id={f.get('customer_id')}")
st = cl.get(f"/api/v1/statements/party/customer/{f['customer_id']}", headers=H)
rows = st.json().get("rows", []) if st.status_code < 400 else []
ok("كشف الحساب بيفتح وفيه حركة", st.status_code < 400 and len(rows) > 0,
   f"HTTP {st.status_code} rows={len(rows)} balance={(st.json().get('totals') or {}).get('balance') if st.status_code < 400 else '-'}")

print()
print(f"{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
