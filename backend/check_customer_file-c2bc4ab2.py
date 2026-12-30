"""قياس ملف العميل: قايمة العملاء = شاشة الآجل = كشف العميل = تبويب المبيعات = قايمة الحسابات.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_customer_file.py
قاعدة نضيفة في /tmp — مش بيلمس قاعدة المعرض.

الحالة: عميل عنده ٣ عربيات
  أ) ٥٠٠,٠٠٠ كاش بالكامل
  ب) ٤٠٠,٠٠٠ دفع ١٥٠,٠٠٠ والباقي آجل
  ج) ٣٠٠,٠٠٠ كاش بالكامل ثم مرتجع كامل
المتوقع: اشترى ١,٢٠٠,٠٠٠ · دفع ٦٥٠,٠٠٠ · عليه ٢٥٠,٠٠٠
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

path = os.path.join(tempfile.mkdtemp(prefix="cust-file-"), "t.db")
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}
NAME = "عميل ملف الاتنين"
results = []


def m(x):
    return f"{float(x or 0):,.0f}"


def ok(name, cond, detail):
    results.append((name, bool(cond), detail))
    print(("PASS  " if cond else "FAIL  ") + name + " — " + detail)


def new_car(i, price=300000):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"CF-{i}",
        plate_no=f"م ف {i}", car_kind="used", purchase_price=price, paid_from="2000", seller_name="معرض النور",
        fuel="بنزين", gearbox="أوتوماتيك", status="available"), headers=H)
    pid = r.json()["product_id"]
    cl.post(f"/api/v1/cars/vehicles/{pid}/inspection", json={"items": {"motor": "ok"}, "score": 9}, headers=H)
    return pid


def sell(pid, price, payments, credit, customer=NAME):
    r = cl.post(f"/api/v1/cars/vehicles/{pid}/sell", json={"sale_price": price, "method_code": "cash",
        "customer_name": customer, "customer_phone": "0100777", "payments": payments,
        "rest_on_credit": credit}, headers=H)
    if r.status_code >= 400:
        print("  !! البيع فشل", r.status_code, r.text[:200])
    return r.json()


print("=" * 70)
print("الإعداد: ٣ عربيات للعميل " + NAME)
print("=" * 70)
p1, p2, p3 = new_car(1), new_car(2), new_car(3)
i1 = sell(p1, 500000, [{"method_code": "cash", "amount": 500000}], False)     # مدفوعة
i2 = sell(p2, 400000, [{"method_code": "cash", "amount": 150000}], True)      # جزئية
i3 = sell(p3, 300000, [{"method_code": "cash", "amount": 300000}], False)     # عليها مرتجع
r = cl.post("/api/v1/cars/refunds", json={"invoice_number": i3["number"], "amount": 300000,
                                          "reason": "استرجاع كامل"}, headers=H)
rid = r.json().get("id") if r.status_code < 400 else None
if rid:
    cl.post(f"/api/v1/cars/refunds/{rid}/review", json={"approve": True}, headers=H)
    ex = cl.post(f"/api/v1/cars/refunds/{rid}/execute", json={"method_code": "cash"}, headers=H)
    print(f"  مرتجع {i3['number']}: {ex.status_code}")
else:
    print("  !! المرتجع فشل", r.status_code, r.text[:200])

EXPECT = {"bought": 1200000.0, "paid": 650000.0, "remaining": 250000.0}
print(f"  المتوقع: اشترى {m(EXPECT['bought'])} · دفع {m(EXPECT['paid'])} · عليه {m(EXPECT['remaining'])}")

print()
print("=" * 70)
print("١) قايمة العملاء (شاشة المعرض) /api/v1/cars/customers")
print("=" * 70)
cl_row = next((x for x in cl.get("/api/v1/cars/customers", headers=H).json()["customers"]
               if x["name"] == NAME), None)
print(f"  {cl_row}")
if cl_row:
    ok("قايمة العملاء: المدفوع", abs(cl_row["paid"] - EXPECT["paid"]) < 1, m(cl_row["paid"]))
    ok("قايمة العملاء: الباقي", abs(cl_row["outstanding"] - EXPECT["remaining"]) < 1, m(cl_row["outstanding"]))
    ok("قايمة العملاء: المشتريات", abs(cl_row["bought"] - EXPECT["bought"]) < 1, m(cl_row["bought"]))

print()
print("=" * 70)
print("٢) ملف العميل /api/v1/cars/customer?name=")
print("=" * 70)
f = cl.get("/api/v1/cars/customer", params={"name": NAME}, headers=H).json()
ft = f.get("totals", {})
print(f"  {ft}")
ok("ملف العميل: المدفوع", abs(float(ft.get("paid") or 0) - EXPECT["paid"]) < 1, m(ft.get("paid")))
ok("ملف العميل: الباقي", abs(float(ft.get("outstanding") or 0) - EXPECT["remaining"]) < 1, m(ft.get("outstanding")))
ok("ملف العميل: المشتريات", abs(float(ft.get("bought") or 0) - EXPECT["bought"]) < 1, m(ft.get("bought")))

print()
print("=" * 70)
print("٣) شاشة الآجل /api/v1/credit/sales")
print("=" * 70)
cr = [x for x in cl.get("/api/v1/credit/sales", headers=H).json() if str(x.get("party_name") or "") == NAME]
cr_rem = round(sum(float(x["remaining"]) for x in cr), 2)
cr_paid = round(sum(float(x.get("paid") or 0) for x in cr), 2) if cr and "paid" in cr[0] else None
print(f"  صفوف {len(cr)} · الباقي {m(cr_rem)} · المدفوع {m(cr_paid) if cr_paid is not None else '-'}")
for x in cr:
    print(f"    {x.get('number')} · إجمالي {m(x.get('total'))} · مدفوع {m(x.get('paid'))} · باقي {m(x.get('remaining'))}")
ok("الآجل: الباقي", abs(cr_rem - EXPECT["remaining"]) < 1, m(cr_rem))

print()
print("=" * 70)
print("٤) كشف العميل /api/v1/statements/party/customer/{id}")
print("=" * 70)
custs = cl.get("/api/v1/customers", headers=H).json()
me = next((x for x in custs if x.get("name") == NAME), None)
if me is None:
    print("  !! العميل مش موجود في قايمة الحسابات")
else:
    st = cl.get(f"/api/v1/statements/party/customer/{me['id']}", headers=H).json()
    stt = st.get("totals", {})
    print(f"  كشف: مدين {stt.get('charged')} · مدفوع {stt.get('paid')} · الباقي {stt.get('balance')}")
    print(f"  رصيد قايمة الحسابات: {me.get('balance')}")
    ok("الكشف: الباقي", abs(float(stt.get("balance") or 0) - EXPECT["remaining"]) < 1, stt.get("balance"))
    ok("الكشف: المدفوع", abs(float(stt.get("paid") or 0) - EXPECT["paid"]) < 1, stt.get("paid"))
    ok("قايمة الحسابات: الرصيد = الباقي",
       abs(float(me.get("balance") or 0) - EXPECT["remaining"]) < 1, me.get("balance"))

print()
print("=" * 70)
print("٥) تبويب المبيعات /api/v1/sales/invoices")
print("=" * 70)
invs = [x for x in cl.get("/api/v1/sales/invoices", headers=H).json() if x.get("customer_name") == NAME]
paid_sum = round(sum(float(x.get("amount_paid") or 0) for x in invs), 2)
due_sum = round(sum(float(x.get("balance_due") or 0) for x in invs), 2)
print(f"  فواتير {len(invs)} · مدفوع {m(paid_sum)} · متبقي {m(due_sum)}")
ok("تبويب المبيعات: المتبقي", abs(due_sum - EXPECT["remaining"]) < 1, m(due_sum))

print()
print("=" * 70)
print("٦) عميل مش متسجل في الحسابات")
print("=" * 70)
lead = "عميل متابعة بس"
cl.post("/api/v1/cars/followups", json={"customer_name": lead, "phone": "0100999", "kind": "call",
                                        "due_on": "2027-01-05", "note": "متابعة سعر"}, headers=H)
lf = cl.get("/api/v1/cars/customer", params={"name": lead}, headers=H)
print(f"  متابعة بس: {lf.status_code} · {lf.json().get('totals') if lf.status_code < 400 else lf.text[:120]}")
ghost = cl.get("/api/v1/cars/customer", params={"name": "عميل مش موجود خالص"}, headers=H)
print(f"  اسم مش موجود: {ghost.status_code} · {ghost.json().get('totals') if ghost.status_code < 400 else ghost.text[:120]}")
try:
    ghost2 = cl.get("/api/v1/statements/party/customer/0", headers=H)
    g2 = f"{ghost2.status_code} · {ghost2.text[:120]}"
    g2_code = ghost2.status_code
except Exception as ex:  # noqa: BLE001
    g2 = "استثناء غير معالج: " + type(ex).__name__ + " — " + str(ex)[:120]
    g2_code = 500
print(f"  كشف برقم 0: {g2}")
ok("كشف عميل مش موجود: رسالة واضحة مش 500", g2_code == 404, g2[:110])
ok("عميل مش مسجل: مفيش أرقام وهمية",
   ghost.status_code == 404 or bool(ghost.json().get("not_registered")),
   f"اسم مش موجود رجّع {ghost.status_code} بتوتال {ghost.json().get('totals') if ghost.status_code < 400 else '-'}")

print()
bad = [r for r in results if not r[1]]
if bad:
    print(f"النتيجة: FAIL ({len(bad)} من {len(results)})")
    for n, _, d in bad:
        print("  - " + n + " :: " + d)
    sys.exit(1)
print(f"النتيجة: PASS — {len(results)} فحص كلهم سليمين.")
