"""قاعدة عرض لـr348: فاتورة عربية مرتجعة بالكامل + قيود اليومية اللي بتتقاس."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
DB = "/tmp/db348.db"
if os.path.exists(DB):
    os.remove(DB)
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule
from app.services.seed import run_seed
from app.main import app
from fastapi.testclient import TestClient

engine = create_engine("sqlite+pysqlite:///" + DB)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}

def car(i, price=300000):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"R8-{i}",
        plate_no=f"ر ف {i}", car_kind="used", purchase_price=price, paid_from="2000", seller_name="معرض النور",
        fuel="بنزين", gearbox="أوتوماتيك", status="available"), headers=H)
    pid = r.json()["product_id"]
    cl.post(f"/api/v1/cars/vehicles/{pid}/inspection", json={"items": {"motor": "ok"}, "score": 90}, headers=H)
    return pid

def sell(pid, price, payments, credit, customer):
    r = cl.post(f"/api/v1/cars/vehicles/{pid}/sell", json={"sale_price": price, "method_code": "cash",
        "customer_name": customer, "customer_phone": "0100333", "payments": payments, "rest_on_credit": credit}, headers=H)
    return r.json()

# ١) عربية اتباعت كاش واترجرعت كلها — دي اللي صفحة الطباعة بتتقاس عليها
p1 = car(1); inv1 = sell(p1, 500000, [{"method_code": "cash", "amount": 500000}], False, "عميل مرتجع كامل")
print("SELL_KEYS", sorted(inv1.keys()))
r = cl.post("/api/v1/cars/refunds", json={"invoice_number": inv1["number"], "amount": 500000, "reason": "العميل رجّع العربية"}, headers=H)
rid = r.json()["id"]
cl.post(f"/api/v1/cars/refunds/{rid}/review", json={"approve": True}, headers=H)
ex = cl.post(f"/api/v1/cars/refunds/{rid}/execute", json={"method_code": "cash"}, headers=H)
print("refund exec", ex.status_code, {k: ex.json().get(k) for k in ("cash_amount", "credit_amount")})

# ٢) عربية جزء كاش وجزء آجل — مرتجع مختلط (الطباعة برضه بتعرض مرتجع جزئي)
p2 = car(2); inv2 = sell(p2, 450000, [{"method_code": "cash", "amount": 150000}], True, "عميل مرتجع جزئي")
r2 = cl.post("/api/v1/cars/refunds", json={"invoice_number": inv2["number"], "amount": 200000, "reason": "خصم على السعر"}, headers=H)
rid2 = r2.json()["id"]
cl.post(f"/api/v1/cars/refunds/{rid2}/review", json={"approve": True}, headers=H)
cl.post(f"/api/v1/cars/refunds/{rid2}/execute", json={"method_code": "cash"}, headers=H)

# ٣) قيود يدوية ببيانات طويلة عشان نختبر عرض الأعمدة في اليومية
for ENTRY_DATE, memo, lines in [
    ("2026-12-28", "تسوية إيجار المعرض لشهر ديسمبر ٢٠٢٦ — المستحق على المحل بالكامل مع فرق قراءة العداد",
     [("6900", "1500", "0"), ("1000", "0", "1500")]),
    ("2026-12-15", "خصم مسموح به لعميل الجملة على دفعة تحت الحساب — موافقة الإدارة على الفرق",
     [("5210", "750", "0"), ("1200", "0", "750")]),
    ("2026-12-03", "مصروف صيانة أجهزة المعرض (لابتوب الكاشير + طابعة الفواتير) مدفوع من الخزينة",
     [("6200", "2200", "0"), ("1000", "0", "2200")]),
]:
    rr = cl.post("/api/v1/accounting/entries", json={"entry_date": ENTRY_DATE, "memo": memo,
        "lines": [{"account": a, "debit": d, "credit": c} for a, d, c in lines]}, headers=H)
    print("entry", rr.status_code, (rr.json().get("number") if rr.status_code < 400 else rr.text[:200]))

print("RETURNED_INVOICE=" + inv1["number"])
print("PARTIAL_INVOICE=" + inv2["number"])
iid1 = inv1.get("id") or inv1.get("invoice_id")
iid2 = inv2.get("id") or inv2.get("invoice_id")
d1 = cl.get(f"/api/v1/sales/invoices/{iid1}", headers=H).json()
doc1 = cl.get(f"/api/v1/sales/invoices/{iid1}/document", headers=H).json()
print("INVOICE1 id", iid1, "total", d1["total"], "paid", d1["amount_paid"], "due", d1["balance_due"], "refunded", d1["refunded"])
print("DOC1 total", doc1["total"], "returns_total", doc1["returns_total"], "net", doc1["net_total"],
      "paid", doc1["amount_paid"], "due", doc1["balance_due"], "cash_back", doc1.get("cash_refunded"))
print("DOC2 returns_total", cl.get(f"/api/v1/sales/invoices/{iid2}/document", headers=H).json()["returns_total"])
