#!/usr/bin/env python3
"""قياس رد الأموال في العربيات — حالات مش موجودة في سكربت الباني.

قاعدة تجريبية جديدة كل مرة في /tmp. مش بيلمس قاعدة المعرض.

طريقة التشغيل من فولدر backend:
    PYTHONPATH=. python3 check_car_refunds_extra.py

اللي بيقيسه:
  أ) فاتورة عربية مدفوعة بتحويل بنكي → الرد يخرج من البنك، والخزينة النقدية ما تتلمسش.
  ب) فاتورة مدفوعة ببطاقة → الرد يخرج من حساب البطاقات، والخزينة ما تتلمسش.
  ج) عميل عنده فاتورتين: الرد النقدي على فاتورة محدود بالمدفوع عليها هي، مش بإجمالي اللي دفعه.
  د) طلب رد أكبر من المستحق → مرفوض.
  هـ) بعد الرد: مديونية العميل على الفاتورة دي بتتقفل، ومفيش رصيد مفتوح.
"""
import os
import sys
import tempfile

existing = os.environ.get("DATABASE_URL", "")
if existing and "sqlite+pysqlite:////tmp" not in existing:
    print("مرفوض: DATABASE_URL مش قاعدة تجريبية في /tmp.")
    sys.exit(2)

DB = os.path.join(tempfile.gettempdir(), "refund_extra.db")
if os.path.exists(DB):
    os.remove(DB)
os.environ["DATABASE_URL"] = f"sqlite+pysqlite:///{DB}"
sys.path.insert(0, os.getcwd())

from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.core.database import engine  # noqa: E402
from app.models import Base  # noqa: E402
from app.services.seed import run_seed  # noqa: E402

Base.metadata.create_all(engine)
S = sessionmaker(bind=engine, autoflush=True, expire_on_commit=False)
with S() as db:
    run_seed(db)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

c = TestClient(app)
tok = c.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()
H = {"Authorization": "Bearer " + tok["access_token"]}
c.post("/api/v1/modules/business-type", headers=H, json={"key": "cars"})

fails = []


def money(x):
    return f"{float(x or 0):,.2f}"


def ok(name, cond, detail):
    print(("PASS  " if cond else "FAIL  ") + name + " — " + detail)
    if not cond:
        fails.append(name)


def bal(code):
    for a in c.get("/api/v1/treasury/accounts", headers=H).json()["accounts"]:
        if a["code"] == code:
            return float(a["balance"])
    return 0.0


def new_car(vin, price=400000):
    r = c.post("/api/v1/cars/vehicles", headers=H, json={
        "brand": "تويوتا", "model": "كورولا", "model_year": 2026, "vin": vin,
        "engine_no": "E" + vin, "purchase_price": price, "asking_price": price + 60000,
        "car_kind": "new", "paid_from": "2000", "seller_name": "مورد الرد"})
    return r.json().get("product_id")


def sell(pid, price, method, paid, customer, phone):
    return c.post(f"/api/v1/cars/vehicles/{pid}/sell", headers=H, json={
        "sale_price": price, "method_code": method, "customer_name": customer,
        "customer_phone": phone, "payments": [{"method_code": method, "amount": paid}],
        "rest_on_credit": paid < price})


def refund(inv_no, amount):
    r = c.post("/api/v1/cars/refunds", headers=H, json={"invoice_number": inv_no, "amount": amount,
                                                       "reason": "قياس"})
    return r


def approve_and_execute(rid, method):
    a = c.post(f"/api/v1/cars/refunds/{rid}/review", headers=H, json={"approve": True})
    e = c.post(f"/api/v1/cars/refunds/{rid}/execute", headers=H, json={"method_code": method})
    return a, e


print("=" * 72)
print("أ) فاتورة مدفوعة بتحويل بنكي → الرد من البنك مش من الخزينة")
print("=" * 72)
pid = new_car("RF-BANK")
s = sell(pid, 450000, "bank_transfer", 450000, "عميل بنك", "01000000001")
inv = s.json().get("number")
cash0, bank0 = bal("1000"), bal("1100")
r = refund(inv, 450000)
rid = r.json().get("id")
a, e = approve_and_execute(rid, "bank_transfer")
cash1, bank1 = bal("1000"), bal("1100")
ok("بيع بتحويل بنكي", s.status_code == 201 and bank0 == 450000, f"{s.status_code} · البنك {money(bank0)}")
ok("طلب الرد", r.status_code == 201, f"{r.status_code} · طلب {rid}")
ok("اعتماد وتنفيذ", a.status_code == 200 and e.status_code == 200, f"{a.status_code}/{e.status_code}")
ok("البنك هو اللي نقص", abs((bank0 - bank1) - 450000) < 1, f"البنك {money(bank0)} → {money(bank1)}")
ok("الخزينة النقدية ما اتلمستش", abs(cash1 - cash0) < 1, f"{money(cash0)} → {money(cash1)}")

print()
print("=" * 72)
print("ب) فاتورة مدفوعة ببطاقة → الرد من حساب البطاقات")
print("=" * 72)
pid = new_car("RF-CARD")
s = sell(pid, 420000, "card", 420000, "عميل بطاقة", "01000000002")
inv = s.json().get("number")
cash0, card0 = bal("1000"), bal("1110")
r = refund(inv, 420000)
a, e = approve_and_execute(r.json().get("id"), "card")
cash1, card1 = bal("1000"), bal("1110")
ok("بيع ببطاقة", s.status_code == 201 and abs(card0 - 420000) < 1, f"{s.status_code} · البطاقات {money(card0)}")
ok("الرد من البطاقات", e.status_code == 200 and abs((card0 - card1) - 420000) < 1,
   f"{e.status_code} · {money(card0)} → {money(card1)}")
ok("الخزينة ما اتلمستش", abs(cash1 - cash0) < 1, f"{money(cash0)} → {money(cash1)}")

print()
print("=" * 72)
print("ج) عميل بفاتورتين — الرد النقدي محدود بالمدفوع على الفاتورة نفسها")
print("=" * 72)
pid1 = new_car("RF-CUST1")
pid2 = new_car("RF-CUST2")
s1 = sell(pid1, 500000, "cash", 100000, "عميل فاتورتين", "01000000003")
s2 = sell(pid2, 300000, "cash", 300000, "عميل فاتورتين", "01000000004")
inv1 = s1.json().get("number")
print(f"  فاتورة ١: {inv1} (مدفوع ١٠٠,٠٠٠ من ٥٠٠,٠٠٠) · فاتورة ٢: {s2.json().get('number')} (مدفوع ٣٠٠,٠٠٠)")
r = refund(inv1, 500000)
a, e = approve_and_execute(r.json().get("id"), "cash")
body = c.get(f"/api/v1/cars/refunds/{r.json().get('id')}", headers=H).json()
ok("الرد النقدي محدود بالمدفوع على الفاتورة", abs(float(body.get("cash_amount") or 0) - 100000) < 1,
   f"نقدي {money(body.get('cash_amount'))} · آجل {money(body.get('credit_amount'))}")
ok("حقل paid_on_invoice بيقول المدفوع فعلًا", abs(float(body.get("paid_on_invoice") or 0) - 100000) < 1,
   f"paid_on_invoice {money(body.get('paid_on_invoice'))} (المدفوع الفعلي ١٠٠,٠٠٠)")
credit = c.get("/api/v1/credit/sales", headers=H).json()
mine = [x for x in credit if x.get("number") == inv1]
ok("شاشة الآجل بتقول إن الفاتورة اتقفلت", bool(mine) and abs(float(mine[0].get("remaining") or 0)) < 1,
   f"المتبقي في شاشة الآجل {money(mine[0].get('remaining') if mine else '—')}")
st = c.get("/api/v1/statements/party/customer/1", headers=H).json()
ok("كشف العميل بيقول صفر", abs(float((st.get("totals") or {}).get("balance") or 0)) < 1,
   f"رصيد الكشف {money((st.get('totals') or {}).get('balance'))}")
print(f"  (فاتورة تانية للعميل نفسه: {s2.status_code} — مش جزء من الفحص)")

print("=" * 72)
print("د) طلب أكبر من المستحق + طلب تاني على نفس الفاتورة")
print("=" * 72)
pid3 = new_car("RF-OVER")
s3 = sell(pid3, 400000, "cash", 400000, "عميل زيادة", "01000000004")
inv3 = s3.json().get("number")
over = refund(inv3, 500000)
ok("طلب أكبر من المستحق مرفوض", over.status_code >= 400, f"{over.status_code}")
first = refund(inv3, 400000)
a, e = approve_and_execute(first.json().get("id"), "cash")
second = refund(inv3, 400000)
ok("طلب تاني على نفس الفاتورة مرفوض", second.status_code >= 400, f"{second.status_code}")

print()
print("=" * 72)
if fails:
    print(f"النتيجة: FAIL ({len(fails)})")
    for f in fails:
        print("  - " + f)
    sys.exit(1)
print("النتيجة: PASS — الرد بيخرج من نفس وسيلة الدفع، ومحدود بالمدفوع على الفاتورة، ومفيش مديونية بتفضل مفتوحة.")
sys.exit(0)
