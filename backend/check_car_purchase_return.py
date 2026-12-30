"""شراء عربية ← مستند شراء حقيقي ← مرتجع مورد من الشاشة.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_car_purchase_return.py

الباج اللي التستر لقطه: شراء عربية كان بيترحّل قيده ومخزنه من غير أي أمر شراء/استلام، فشاشة
مرتجع المشتريات كانت فاضية دايمًا في نشاط السيارات ومستحيل يتعمل منها مرتجع. الاختبار ده بيمشي
من نفس نداءات الشاشات: شراء عربية من `/cars/vehicles` ← `GET /purchases/invoices` ←
`POST /purchases/invoices/{id}/returns` ← `GET /purchases/returns`.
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

path = os.path.join(tempfile.mkdtemp(prefix="carpr-"), "t.db")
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


def ok(name, cond, detail):
    results.append(bool(cond))
    print(("PASS  " if cond else "FAIL  ") + name + " — " + detail)


def need(name, cond, detail):
    ok(name, cond, detail)
    if not cond:
        print("النتيجة: وقفت — الأساس اللي بعده مش موجود")
        sys.exit(1)


SUP = "معرض الأمانة للسيارات"
sup = cl.post("/api/v1/suppliers", json={"name": SUP, "phone": "01099887766"}, headers=H)
need("١) المورد اتضاف", sup.status_code < 400, f"HTTP {sup.status_code}")
sup_id = sup.json()["id"]

# ---------- شراء عربية آجل من الشاشة ----------
car = cl.post("/api/v1/cars/vehicles", headers=H, json={
    "brand": "تويوتا", "model": "كورولا شراء", "vin": "CPR-386-1", "car_kind": "used", "plate_no": "س ر ق 386",
    "purchase_price": 500000, "paid_from": "2000",
    "seller_kind": "dealer", "seller_name": SUP, "seller_phone": "01099887766",
    "inspection": {"motor": "ok"}, "inspected_on": "2026-12-20"})
need("٢) شراء العربية اتسجل", car.status_code < 400, f"HTTP {car.status_code} {car.text[:160]}")
pid = car.json()["product_id"]

need("٢) رصيد المورد 500,000 بعد الشراء الآجل", abs(q(
    "select coalesce(sum(l.credit-l.debit),0) from journal_lines l join accounts a on a.id=l.account_id "
    "where a.code='2000' and l.supplier_id=:s", s=sup_id) - 500000) < 0.01,
    f"مورد={q('select coalesce(sum(l.credit-l.debit),0) from journal_lines l join accounts a on a.id=l.account_id where a.code=%s and l.supplier_id=%s' % (chr(39)+'2000'+chr(39), sup_id))}")

# ---------- مستند الشراء اللي الشاشة بتقراه ----------
invs = cl.get("/api/v1/purchases/invoices?limit=500", headers=H)
mine = [i for i in invs.json() if i.get("supplier_id") == sup_id] if invs.status_code == 200 else []
need("٣) شراء العربية عمل أمر شراء للمورد", len(mine) == 1, f"عدد={len(mine)}")
if not mine:
    print("النتيجة: فشل")
    sys.exit(1)
inv = mine[0]
need("٣) قيمة المستند 500,000", abs(float(inv["total"]) - 500000) < 0.01, f"total={inv['total']}")
need("٣) المستند آجل (مدفوع 0 · متبقي 500,000)",
     abs(float(inv.get("amount_paid") or 0)) < 0.01 and abs(float(inv.get("balance_due") or 0) - 500000) < 0.01,
     f"paid={inv.get('amount_paid')} due={inv.get('balance_due')}")
line = (inv.get("lines") or [{}])[0]
need("٣) سطر المستند فيه اسم العربية مش رقم", (line.get("product_name") or "").startswith("تويوتا"),
     f"name={line.get('product_name')}")

# ---------- المرتجع من نفس مسار الشاشة ----------
over = cl.post(f"/api/v1/purchases/invoices/{inv['id']}/returns", headers=H,
               json={"lines": [{"invoice_line_id": line["id"], "qty": 2}]})
need("٤) كمية أكبر من المستلم مرفوضة", over.status_code == 409, f"HTTP {over.status_code} {over.text[:120]}")

stock_before = q("select coalesce(sum(on_hand),0) from stock_balances where variant_id=:v", v=line["variant_id"])
ret = cl.post(f"/api/v1/purchases/invoices/{inv['id']}/returns", headers=H,
              json={"lines": [{"invoice_line_id": line["id"], "qty": 1}]})
need("٥) مرتجع المورد على شراء العربية اتحفظ", ret.status_code < 400, f"HTTP {ret.status_code} {ret.text[:200]}")
if ret.status_code >= 400:
    print("النتيجة: فشل")
    sys.exit(1)
ret = ret.json()

need("٦) المخزون نقص 1", abs(q("select coalesce(sum(on_hand),0) from stock_balances where variant_id=:v",
                              v=line["variant_id"]) - (stock_before - 1)) < 0.01,
     f"قبل={stock_before} بعد={q('select coalesce(sum(on_hand),0) from stock_balances where variant_id=:v', v=line['variant_id'])}")
need("٦) رصيد المورد نقص 500,000 (بقى صفر)", abs(q(
    "select coalesce(sum(l.credit-l.debit),0) from journal_lines l join accounts a on a.id=l.account_id "
    "where a.code='2000' and l.supplier_id=:s", s=sup_id)) < 0.01,
    f"مورد={q('select coalesce(sum(l.credit-l.debit),0) from journal_lines l join accounts a on a.id=l.account_id where a.code=%s and l.supplier_id=%s' % (chr(39)+'2000'+chr(39), sup_id))}")
je = q("select count(*) from journal_entries where source_type='purchase_return' and source_id=:i", i=ret["id"])
need("٦) قيد المرتجع اترحّل", je == 1, f"عدد={je}")
dr = q("select coalesce(sum(l.debit),0) from journal_lines l join journal_entries e on e.id=l.entry_id "
       "where e.source_type='purchase_return' and e.source_id=:i", i=ret["id"])
cr = q("select coalesce(sum(l.credit),0) from journal_lines l join journal_entries e on e.id=l.entry_id "
       "where e.source_type='purchase_return' and e.source_id=:i", i=ret["id"])
need("٦) القيد متوازن وبقيمة 500,000", abs(dr - cr) < 0.01 and abs(dr - 500000) < 0.01, f"debit={dr} credit={cr}")

lst = cl.get("/api/v1/purchases/returns", headers=H)
row = next((r for r in lst.json()["returns"] if r["number"] == ret["number"]), None) if lst.status_code == 200 else None
need("٧) السطر ظاهر في الشاشة بحالة «مرحّل»", row is not None and row.get("status_ar") == "مرحّل",
     f"row={row and (row['number'], row['supplier_name'], row['status_ar'])}")

print("النتيجة: " + ("كله سليم" if all(results) else f"{results.count(False)} فشل"))
sys.exit(0 if all(results) else 1)
