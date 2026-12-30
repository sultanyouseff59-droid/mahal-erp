"""كشف حساب العميل مع استرجاع عربية: مبيعات 900,000 · مدفوع 650,000 · الباقي 250,000.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_statement_returns.py
"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule
from app.services.seed import run_seed
from app.main import app
from fastapi.testclient import TestClient

path = os.path.join(tempfile.mkdtemp(prefix="stmt-ret-"), "t.db")
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}
fails = []


def ok(name, cond, detail):
    if not cond:
        fails.append(name)
    print(("PASS  " if cond else "FAIL  ") + name + " — " + detail)


def car(i, price, asking):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"SR-{i}",
        plate_no=f"ك ر {i}", car_kind="used", purchase_price=price, asking_price=asking,
        paid_from="2000", seller_name="معرض النور", status="available"), headers=H)
    assert r.status_code < 400, r.text
    pid = r.json()["product_id"]
    cl.post(f"/api/v1/cars/vehicles/{pid}/inspection",
            json={"items": {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")},
                  "score": 9}, headers=H)
    return pid


def sell(pid, price, paid, name="محمود السيد"):
    r = cl.post(f"/api/v1/cars/vehicles/{pid}/sell", json={"sale_price": price, "method_code": "cash",
        "customer_name": name, "customer_phone": "01000001111",
        "payments": [{"method_code": "cash", "amount": paid}] if paid else [],
        "rest_on_credit": paid < price}, headers=H)
    assert r.status_code < 400, r.text
    return r.json()


sell(car(1, 400000, 500000), 500000, 500000)
sell(car(2, 300000, 400000), 400000, 150000)
inv3 = sell(car(3, 250000, 300000), 300000, 300000)

# استرجاع كامل للعربية التالتة
r = cl.post("/api/v1/cars/refunds", json={"invoice_number": inv3["number"], "amount": 300000,
                                          "reason": "استرجاع كامل"}, headers=H)
rid = r.json()["id"]
cl.post(f"/api/v1/cars/refunds/{rid}/review", json={"approve": True}, headers=H)
r = cl.post(f"/api/v1/cars/refunds/{rid}/execute", json={"method_code": "cash"}, headers=H)
ok("الاسترجاع اتنفذ", r.status_code < 400, f"HTTP {r.status_code} {r.text[:120]}")

cid = cl.post("/api/v1/cars/customers", json={"name": "محمود السيد"}, headers=H).json()["id"]
st = cl.get(f"/api/v1/statements/party/customer/{cid}", headers=H).json()
for row in st["rows"]:
    print("  ROW", row["date"], row["type_ar"], "|", row["memo"][:70], "|", row["debit"], row["credit"], "|", row["balance"])
t = st["totals"]
ok("إجمالي المبيعات 900,000", abs(float(t["charged"]) - 900000) < 0.01, t["charged"])
ok("إجمالي المدفوع 650,000", abs(float(t["paid"]) - 650000) < 0.01, t["paid"])
ok("الباقي 250,000", abs(float(t["balance"]) - 250000) < 0.01, t["balance"])
returned = [r for r in st["rows"] if "مرتجع" in r["type_ar"] or "رد مبلغ" in r["type_ar"]]
ok("سطر واحد بس للاسترجاع (مش مرتجع + رد مبلغ)", len(returned) == 1,
   " | ".join(r["type_ar"] for r in returned))
ok("سطر المرتجع في ترتيبه الزمني (آخر سطر)", st["rows"] and "مرتجع" in st["rows"][-1]["type_ar"],
   f"آخر سطر: {st['rows'][-1]['type_ar'] if st['rows'] else '-'}")
print("\nالنتيجة:", f"{len(fails)} فشل" if fails else "كله سليم")
