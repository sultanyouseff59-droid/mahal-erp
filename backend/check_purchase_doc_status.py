"""حالة مستند الشراء (كاش / آجل / دفع جزئي) من المدفوع على المستند نفسه.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_purchase_doc_status.py

الباج اللي التستر لقطه: شراء عربية كاش طلع في سجل المشتريات «غير مدفوعة» ومدفوع 0.00،
وبطاقة نفس المورد بتقول علينا 0.00 — يعني الحالة كانت بتتحسب من حاجة تانية مش من المستند.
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

path = os.path.join(tempfile.mkdtemp(prefix="docstat-"), "t.db")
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


def make(sup_id, name, vin, price, paid_from, payments=None):
    body = {"brand": "تويوتا", "model": name, "vin": vin, "car_kind": "used", "plate_no": f"س {vin[-3:]}",
            "purchase_price": price, "paid_from": paid_from, "seller_kind": "dealer",
            "seller_name": "مورد الاختبار", "seller_phone": "01011110000",
            "inspection": {"motor": "ok"}, "inspected_on": "2026-12-20", "status": "ready"}
    if payments is not None:
        body["payments"] = payments
    r = cl.post("/api/v1/cars/vehicles", headers=H, json=body)
    assert r.status_code < 400, r.text
    return r.json()["product_id"]


sup = cl.post("/api/v1/suppliers", json={"name": "مورد الاختبار", "phone": "01011110000"}, headers=H).json()

make(sup["id"], "كاش", "DS-001", 300000, "1000")
make(sup["id"], "آجل", "DS-002", 400000, "2000")
make(sup["id"], "جزئي", "DS-003", 500000, "2000",
     payments=[{"method_code": "cash", "amount": 200000}])

invs = [i for i in cl.get("/api/v1/purchases/invoices?limit=200", headers=H).json() if i.get("supplier_id") == sup["id"]]
by_model = {}
for i in invs:
    name = (i.get("lines") or [{}])[0].get("product_name") or ""
    by_model[name] = i
ok("١) تلات مستندات شراء اتعملوا", len(invs) == 3, f"عدد={len(invs)} · {sorted(by_model)}")

cash = next((v for k, v in by_model.items() if "كاش" in k), None)
credit = next((v for k, v in by_model.items() if "آجل" in k), None)
part = next((v for k, v in by_model.items() if "جزئي" in k), None)

ok("٢) شراء كاش: المدفوع = الإجمالي والمتبقي صفر",
   cash and abs(float(cash["amount_paid"]) - 300000) < 0.01 and abs(float(cash["balance_due"])) < 0.01,
   f"paid={cash and cash['amount_paid']} due={cash and cash['balance_due']}")
ok("٢) شراء كاش: الحالة «مدفوعة»", cash and float(cash["balance_due"]) <= 0.005, "balance_due<=0")

ok("٣) شراء آجل: المدفوع صفر والمتبقي 400,000",
   credit and abs(float(credit["amount_paid"])) < 0.01 and abs(float(credit["balance_due"]) - 400000) < 0.01,
   f"paid={credit and credit['amount_paid']} due={credit and credit['balance_due']}")

ok("٤) دفع جزئي: المدفوع 200,000 والمتبقي 300,000",
   part and abs(float(part["amount_paid"]) - 200000) < 0.01 and abs(float(part["balance_due"]) - 300000) < 0.01,
   f"paid={part and part['amount_paid']} due={part and part['balance_due']}")

# دفعة مورد بعد الشراء بتظهر على المستند
# من غير تحديد المستند: لازم تتوزّع على المستندات المفتوحة (الأقدم أولًا) — زي زر «ادفع للمورد»
pay = cl.post(f"/api/v1/suppliers/{sup['id']}/payments", headers=H, json={
    "amount": 400000, "method_code": "cash", "paid_on": "2026-12-28"})
ok("٥) دفعة المورد اتسجلت", pay.status_code < 400, f"HTTP {pay.status_code} {pay.text[:120]}")
after = [i for i in cl.get("/api/v1/purchases/invoices?limit=200", headers=H).json() if i["id"] == credit["id"]][0]
ok("٥) بعد الدفعة: المستند «مدفوعة»", abs(float(after["balance_due"])) < 0.01,
   f"paid={after['amount_paid']} due={after['balance_due']}")

# ٦) دفع جزئي من غير تحديد المستند: بيتوزّع على المستندات المفتوحة بالأقدم أولًا
make(sup["id"], "جزئي٢", "DS-004", 600000, "2000")
before = {i["id"]: float(i["balance_due"]) for i in cl.get("/api/v1/purchases/invoices?limit=200", headers=H).json()}
pay2 = cl.post(f"/api/v1/suppliers/{sup['id']}/payments", headers=H,
               json={"amount": 200000, "method_code": "cash", "paid_on": "2026-12-28"})
ok("٦) دفعة من شاشة الموردين اتسجلت", pay2.status_code < 400, f"HTTP {pay2.status_code} {pay2.text[:120]}")
after_rows = cl.get("/api/v1/purchases/invoices?limit=200", headers=H).json()
after = {i["id"]: float(i["balance_due"]) for i in after_rows}
paid_on_docs = round(sum(before[k] - after.get(k, 0) for k in before), 2)
ok("٦) الدفعة نزلت على مستندات الشراء المفتوحة", abs(paid_on_docs - 200000) < 0.01,
   f"فرق المتبقي على المستندات={paid_on_docs}")
open_docs = [i for i in after_rows if float(i["balance_due"]) > 0.005 and float(i["amount_paid"]) > 0.005]
ok("٦) فيه مستند بقى «مدفوع جزء» بمتبقي",
   any(i.get("payment_status") == "part_paid" for i in open_docs),
   f"حالات={[(i['number'], i.get('payment_status'), i['balance_due']) for i in open_docs]}")
memo = db.execute(text("select memo from journal_entries where source_type='supplier_payment' order by id desc limit 1")).scalar()
ok("٦) القيد له بيان فيه رقم المستند", memo and "PO-" in str(memo), f"memo={memo}")
card = [x for x in cl.get("/api/v1/suppliers", headers=H).json() if x["id"] == sup["id"]][0]
docs_due = round(sum(float(i["balance_due"]) for i in after_rows), 2)
ok("٦) مجموع متبقي المستندات = رصيد المورد", abs(docs_due - float(card["balance"] or 0)) < 0.01,
   f"مستندات={docs_due} · مورد={card['balance']}")

print("النتيجة: " + ("كله سليم" if all(results) else f"{results.count(False)} فشل"))
sys.exit(0 if all(results) else 1)
