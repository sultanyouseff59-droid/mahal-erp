"""إلغاء مرتجع المورد + حالة المستند (مرتجعة / مرتجع جزء) + المساعد يكمل السؤال.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_return_cancel.py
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

path = os.path.join(tempfile.mkdtemp(prefix="retcancel-"), "t.db")
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit(); db.close()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}
results = []


def q(sql, **p):
    with engine.connect() as cn:
        return float(cn.execute(text(sql), p).scalar() or 0)


def qs(sql, **p):
    with engine.connect() as cn:
        v = cn.execute(text(sql), p).scalar()
        return None if v is None else str(v)


def ok(name, cond, detail):
    results.append(bool(cond))
    print(("PASS  " if cond else "FAIL  ") + name + " — " + detail)


SUP = "مورد الإلغاء"
sup = cl.post("/api/v1/suppliers", json={"name": SUP, "phone": "01077778888"}, headers=H).json()
car = cl.post("/api/v1/cars/vehicles", headers=H, json={
    "brand": "تويوتا", "model": "كورولا إلغاء", "vin": "CNL-390-1", "car_kind": "used",
    "plate_no": "ن ل غ 390", "purchase_price": 500000, "paid_from": "2000",
    "seller_kind": "dealer", "seller_name": SUP, "seller_phone": "01077778888",
    "inspection": {"motor": "ok"}, "inspected_on": "2026-12-20", "status": "ready"})
pid = car.json()["product_id"]
inv = [i for i in cl.get("/api/v1/purchases/invoices?limit=100", headers=H).json() if i.get("supplier_id") == sup["id"]][0]
line = inv["lines"][0]

# ١) مرتجع كامل ⇒ المستند «مرتجعة» مش «مدفوعة»
ret = cl.post(f"/api/v1/purchases/invoices/{inv['id']}/returns", headers=H,
              json={"lines": [{"invoice_line_id": line["id"], "qty": 1}]}).json()
doc = [i for i in cl.get("/api/v1/purchases/invoices?limit=100", headers=H).json() if i["id"] == inv["id"]][0]
ok("١) مستند اتردّ بالكامل حالته «مرتجعة»", doc.get("payment_status") == "returned",
   f"status={doc.get('payment_status')} · مدفوع={doc.get('amount_paid')} · متبقي={doc.get('balance_due')}")
ok("١) المتبقي صفر من غير ما يتلبّس على «مدفوعة»", abs(float(doc["balance_due"])) < 0.01, f"due={doc['balance_due']}")

# ٢) الإلغاء: تأكيد مطلوب
no = cl.post(f"/api/v1/purchases/returns/{ret['id']}/cancel", headers=H, json={"confirm": False})
ok("٢) الإلغاء من غير تأكيد مرفوض", no.status_code == 422, f"HTTP {no.status_code}")
noreason = cl.post(f"/api/v1/purchases/returns/{ret['id']}/cancel", headers=H,
                   json={"confirm": True, "reason": ""})
ok("٢) الإلغاء من غير سبب مرفوض", noreason.status_code == 422, f"HTTP {noreason.status_code} {noreason.text[:90]}")
short = cl.post(f"/api/v1/purchases/returns/{ret['id']}/cancel", headers=H,
                json={"confirm": True, "reason": "غل"})
ok("٢) سبب قصير مرفوض", short.status_code == 422, f"HTTP {short.status_code}")
stock_before = q("select coalesce(sum(on_hand),0) from stock_balances where variant_id=:v", v=line["variant_id"])
cancel = cl.post(f"/api/v1/purchases/returns/{ret['id']}/cancel", headers=H,
                 json={"confirm": True, "reason": "غلط في الكمية"})
ok("٢) الإلغاء اتنفذ", cancel.status_code < 400, f"HTTP {cancel.status_code} {cancel.text[:140]}")

stock_after = q("select coalesce(sum(on_hand),0) from stock_balances where variant_id=:v", v=line["variant_id"])
ok("٣) الكمية رجعت للمخزن", abs(stock_after - (stock_before + 1)) < 0.01, f"قبل={stock_before} بعد={stock_after}")
ok("٣) حالة العربية رجعت «جاهزة للبيع»", qs("select status from car_details where product_id=:p", p=pid) == "ready",
   f"status={qs('select status from car_details where product_id=:p', p=pid)}")
rev = q("select count(*) from journal_entries where source_type='purchase_return_cancel' and source_id=:i", i=ret["id"])
ok("٣) القيد اتعكس بقيد عكسي", rev == 1, f"عدد={rev}")
memo = qs("select memo from journal_entries where source_type='purchase_return_cancel' order by id desc limit 1")
ok("٣) بيان القيد العكسي فيه سبب الإلغاء", memo and "غلط في الكمية" in memo, f"memo={memo}")
ok("٣) رصيد المورد رجع 500,000", abs(q(
    "select coalesce(sum(l.credit-l.debit),0) from journal_lines l join accounts a on a.id=l.account_id "
    "where a.code='2000' and l.supplier_id=:s", s=sup["id"]) - 500000) < 0.01,
   f"مورد={q('select coalesce(sum(l.credit-l.debit),0) from journal_lines l join accounts a on a.id=l.account_id where a.code=%s and l.supplier_id=%s' % (chr(39)+'2000'+chr(39), sup['id']))}")

lst = cl.get("/api/v1/purchases/returns", headers=H).json()["returns"]
row = next((r for r in lst if r["number"] == ret["number"]), None)
ok("٤) المرتجع فاضل في السجل بحالة «ملغي»", row is not None and row["status_ar"] == "ملغي",
   f"row={row and (row['number'], row['status_ar'], row.get('cancel_reason'))}")

doc2 = [i for i in cl.get("/api/v1/purchases/invoices?limit=100", headers=H).json() if i["id"] == inv["id"]][0]
ok("٥) المستند رجع «غير مدفوعة» بعد الإلغاء", doc2.get("payment_status") == "unpaid" and abs(float(doc2["balance_due"]) - 500000) < 0.01,
   f"status={doc2.get('payment_status')} due={doc2['balance_due']}")
ok("٥) العربية رجعت تظهر في القايمة",
   any(v["product_id"] == pid for v in cl.get("/api/v1/cars/vehicles", headers=H).json()["vehicles"]), "قايمة")

# ٦) المساعد يكمل السؤال
a1 = cl.post("/api/v1/assistant/chat", headers=H, json={"q": "كارت عربية تويوتا كورولا", "tz": 0}).json()
hist = [{"q": "كارت عربية تويوتا كورولا", "metric": (a1.get("intent") or {}).get("metric"),
         "period_key": (a1.get("intent") or {}).get("period_key")}] if a1.get("intent") else []
a2 = cl.post("/api/v1/assistant/chat", headers=H,
             json={"q": "كام سعره؟", "tz": 0, "history": hist}).json()
ok("٦) المساعد كمّل السؤال ورد بسعر العربية", a2.get("kind") == "answer" and "500" in (a2.get("answer") or ""),
   f"kind={a2.get('kind')} · {str(a2.get('answer'))[:120]}")

print("النتيجة: " + ("كله سليم" if all(results) else f"{results.count(False)} فشل"))
sys.exit(0 if all(results) else 1)
