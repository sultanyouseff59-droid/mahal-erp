"""قياس أرقام الطباعة على الفواتير المرتجعة — سكربت مستقل للمراجع.

من فولدر backend:  PYTHONPATH=. python3 check_invoice_print.py

الطباعة بتقرا GET /sales/invoices/{id}/document، فلازم الورقة تشوف نفس أرقام القايمة:
المدفوع الصافي بعد النقدي اللي رجع، والمتبقي على (الإجمالي − المرتجع) − المدفوع،
والحالة تبقى «مرتجعة بالكامل» مش «مدفوعة بالكامل».
"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from decimal import Decimal
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule, SalesInvoice, SalesReturn
from app.services.seed import run_seed
from app.main import app
from fastapi.testclient import TestClient

path = os.path.join(tempfile.mkdtemp(prefix="invprint-"), "t.db")
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}
res = []

def ok(name, cond, detail):
    res.append(bool(cond)); print(("PASS  " if cond else "FAIL  ") + name + " — " + detail)

def car(i):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"طباعة {i}", vin=f"PR-{i}",
        plate_no=f"ط ب {i}", car_kind="used", purchase_price=200000, paid_from="2000", seller_name="معرض النور",
        fuel="بنزين", gearbox="أوتوماتيك", status="available"), headers=H)
    pid = r.json()["product_id"]
    cl.post(f"/api/v1/cars/vehicles/{pid}/inspection", json={"items": {"motor": "ok"}, "score": 9}, headers=H)
    return pid

def sell(pid, price, payments, credit, customer):
    return cl.post(f"/api/v1/cars/vehicles/{pid}/sell", json={"sale_price": price, "method_code": "cash",
        "customer_name": customer, "customer_phone": "0100333", "payments": payments, "rest_on_credit": credit},
        headers=H).json()

def add_return(invoice_id, total, cash, number, customer_id=None, method_id=None):
    r = SalesReturn(company_id=company.id, number=number, invoice_id=invoice_id, customer_id=customer_id,
                    method_id=method_id, refund_total=Decimal(str(total)), cash_refunded=Decimal(str(cash)),
                    created_by_id=1)
    db.add(r); db.commit(); return r

def doc(inv_id):
    return cl.get(f"/api/v1/sales/invoices/{inv_id}/document", headers=H).json()

def api(inv_id):
    return cl.get(f"/api/v1/sales/invoices/{inv_id}", headers=H).json()

print("=" * 70); print("١) فاتورة كاش اترجرعت كلها — الورقة تقول مرتجعة بالكامل مش مدفوعة"); print("=" * 70)
inv = sell(car(1), 500000, [{"method_code": "cash", "amount": 500000}], False, "عميل مرتجع كامل")
add_return(inv["invoice_id"], 500000, 500000, "T-RET-001")
d, a = doc(inv["invoice_id"]), api(inv["invoice_id"])
ok("المرتجع ظاهر على الورقة", abs(d["returns_total"] - 500000) < 1, f"returns_total {d['returns_total']:,.0f}")
ok("الصافي بعد المرتجع صفر", abs(d["net_total"]) < 1, f"net_total {d['net_total']:,.0f}")
ok("المدفوع على الورقة صفر (مش ٥٠٠,٠٠٠)", abs(d["amount_paid"]) < 1, f"amount_paid {d['amount_paid']:,.0f}")
ok("المتبقي صفر", abs(d["balance_due"]) < 1, f"balance_due {d['balance_due']:,.0f}")
ok("الورقة = القايمة", abs(float(d["amount_paid"]) - float(a["amount_paid"])) < 0.005
   and abs(float(d["balance_due"]) - float(a["balance_due"])) < 0.005,
   f"doc ({d['amount_paid']}, {d['balance_due']}) · api ({a['amount_paid']}, {a['balance_due']})")
ok("مرتجع واحد مسمّى", len(d["returns"]) == 1 and d["returns"][0]["number"] == "T-RET-001", str([r["number"] for r in d["returns"]]))

print("=" * 70); print("٢) مرتجع جزئي نقدي — المتبقي يتحسب على الصافي"); print("=" * 70)
inv2 = sell(car(2), 400000, [{"method_code": "cash", "amount": 400000}], False, "عميل مرتجع جزئي")
add_return(inv2["invoice_id"], 100000, 100000, "T-RET-002")
d2 = doc(inv2["invoice_id"])
ok("الصافي ٣٠٠,٠٠٠", abs(d2["net_total"] - 300000) < 1, f"net_total {d2['net_total']:,.0f}")
ok("المدفوع الصافي ٣٠٠,٠٠٠", abs(d2["amount_paid"] - 300000) < 1, f"amount_paid {d2['amount_paid']:,.0f}")
ok("المتبقي صفر (اتغطى بالمرتجع النقدي)", abs(d2["balance_due"]) < 1, f"balance_due {d2['balance_due']:,.0f}")

print("=" * 70); print("٣) مرتجع على الحساب (مفيش نقدي خارج) — المدفوع يفضل زي ما هو"); print("=" * 70)
inv3 = sell(car(3), 400000, [{"method_code": "cash", "amount": 400000}], False, "عميل مرتجع على الحساب")
add_return(inv3["invoice_id"], 150000, 0, "T-RET-003")
d3 = doc(inv3["invoice_id"])
ok("المرتجع ١٥٠,٠٠٠ بلا نقدي", abs(d3["returns_total"] - 150000) < 1 and abs(d3["cash_refunded"]) < 1,
   f"returns_total {d3['returns_total']:,.0f} · cash {d3['cash_refunded']:,.0f}")
ok("المدفوع فضل ٤٠٠,٠٠٠ (مفيش فلوس رجعت)", abs(d3["amount_paid"] - 400000) < 1, f"amount_paid {d3['amount_paid']:,.0f}")
ok("المتبقي صفر مش سالب", abs(d3["balance_due"]) < 1, f"balance_due {d3['balance_due']:,.0f}")

print("=" * 70); print("٤) فاتورة آجل مفيش فيها مرتجع — الورقة زي الأول"); print("=" * 70)
inv4 = sell(car(4), 300000, [{"method_code": "cash", "amount": 100000}], True, "عميل آجل")
d4 = doc(inv4["invoice_id"])
ok("المدفوع ١٠٠,٠٠٠ والمتبقي ٢٠٠,٠٠٠", abs(d4["amount_paid"] - 100000) < 1 and abs(d4["balance_due"] - 200000) < 1,
   f"paid {d4['amount_paid']:,.0f} · due {d4['balance_due']:,.0f}")
ok("مفيش مرتجع", abs(d4["returns_total"]) < 1, f"returns_total {d4['returns_total']:,.0f}")

print()
print(f"النتيجة: {sum(res)}/{len(res)} ناجح")
sys.exit(0 if all(res) else 1)
