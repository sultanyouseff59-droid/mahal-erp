"""قياس رد الأموال — سكربت مستقل للمراجع.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_car_refunds.py
بيعمل قاعدة نضيفة في /tmp، وبيغطي:
١) عربية كاش بالكامل → الرد كله نقدي.
٢) عربية جزء كاش وجزء آجل → النقدي محدود بالمدفوع، والباقي يقفل المديونية.
٣) عربية آجل بالكامل → الرد النقدي صفر، والمديونية تتقفل.
٤) طلب تاني على نفس الفاتورة → يترفض.
+ التنفيذ قبل الاعتماد → يترفض.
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

path = os.path.join(tempfile.mkdtemp(prefix="refund-check-"), "t.db")
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}
results = []

def q(sql, **p):
    with engine.connect() as cn:
        return float(cn.execute(text(sql), p).scalar() or 0)

def cash():
    return q("select coalesce(sum(coalesce(l.debit,0)-coalesce(l.credit,0)),0) from journal_lines l join accounts a on a.id=l.account_id where a.code='1000'")

def cust_bal(name):
    """رصيد العميل (1200) بالاسم — الفاتورة بتعمل العميل بالاسم، مش بالـid في الرد."""
    return q("select coalesce(sum(coalesce(l.debit,0)-coalesce(l.credit,0)),0) from journal_lines l "
             "join accounts a on a.id=l.account_id join customers c on c.id=l.customer_id "
             "where a.code='1200' and c.name=:n", n=name)

def ok(name, cond, detail):
    results.append(bool(cond))
    print(("PASS  " if cond else "FAIL  ") + name + " — " + detail)

def new_car(i, price=300000):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"RF-{i}",
        plate_no=f"ر ف {i}", car_kind="used", purchase_price=price, paid_from="2000", seller_name="معرض النور",
        fuel="بنزين", gearbox="أوتوماتيك", status="available"), headers=H)
    pid = r.json()["product_id"]
    cl.post(f"/api/v1/cars/vehicles/{pid}/inspection", json={"items": {"motor": "ok"}, "score": 9}, headers=H)
    return pid

def sell(pid, price, payments, credit, customer):
    r = cl.post(f"/api/v1/cars/vehicles/{pid}/sell", json={"sale_price": price, "method_code": "cash",
        "customer_name": customer, "customer_phone": "0100333", "payments": payments, "rest_on_credit": credit}, headers=H)
    return r.json()

def refund(inv_no, amount, method="cash", approve=True):
    r = cl.post("/api/v1/cars/refunds", json={"invoice_number": inv_no, "amount": amount, "reason": "استرجاع"}, headers=H)
    if r.status_code >= 400: return r, None
    rid = r.json()["id"]
    if approve:
        cl.post(f"/api/v1/cars/refunds/{rid}/review", json={"approve": True}, headers=H)
    return r, rid

print("=" * 66); print("١) عربية كاش بالكامل — الرد كله نقدي"); print("=" * 66)
pid = new_car(1); inv = sell(pid, 500000, [{"method_code": "cash", "amount": 500000}], False, "عميل كاش")
c0 = cash()
r, rid = refund(inv["number"], 500000)
ex = cl.post(f"/api/v1/cars/refunds/{rid}/execute", json={"method_code": "cash"}, headers=H)
body = ex.json() if ex.status_code < 400 else {}
ok("طلب استرجاع كاش", r.status_code == 201, f"{r.status_code} · {r.json().get('number') if r.status_code==201 else r.text[:80]}")
ok("تنفيذ كاش بالكامل", ex.status_code == 200 and abs(body.get("cash_amount", 0) - 500000) < 1,
   f"{ex.status_code} · نقدي {body.get('cash_amount')} · آجل {body.get('credit_amount')}")
ok("الخزينة نقصت ٥٠٠,٠٠٠", abs((cash() - c0) + 500000) < 1, f"{c0:,.0f} → {cash():,.0f}")

print("=" * 66); print("٢) جزء كاش وجزء آجل — النقدي محدود بالمدفوع"); print("=" * 66)
pid = new_car(2); inv = sell(pid, 500000, [{"method_code": "cash", "amount": 100000}], True, "عميل مختلط")
c0 = cash(); cb = cust_bal("عميل مختلط")
r, rid = refund(inv["number"], 500000)
ex = cl.post(f"/api/v1/cars/refunds/{rid}/execute", json={"method_code": "cash"}, headers=H)
body = ex.json() if ex.status_code < 400 else {}
ok("تنفيذ مختلط", ex.status_code == 200 and abs(body.get("cash_amount", 0) - 100000) < 1
   and abs(body.get("credit_amount", 0) - 400000) < 1,
   f"{ex.status_code} · نقدي {body.get('cash_amount')} · آجل {body.get('credit_amount')}")
ok("الخزينة نقصت ١٠٠,٠٠٠ بس", abs((cash() - c0) + 100000) < 1, f"{c0:,.0f} → {cash():,.0f}")
ok("مديونية العميل اتقفلت ٤٠٠,٠٠٠", abs(cust_bal("عميل مختلط") - cb + 400000) < 1,
   f"{cb:,.0f} → {cust_bal('عميل مختلط'):,.0f}")
_rows = [r for r in cl.get("/api/v1/credit/sales", headers=H).json() if str(r.get("party_name") or "") == "عميل مختلط"]
_remaining = sum(float(r.get("remaining") or 0) for r in _rows)
ok("شاشة الآجل بقت صفر", _remaining < 1, f"متبقي {_remaining:,.2f} في {len(_rows)} صف")
_cid = q("select id from customers where name='عميل مختلط'")
_st = cl.get(f"/api/v1/statements/party/customer/{int(_cid)}", headers=H).json()
ok("كشف العميل بقي صفر", abs(float(_st["totals"]["balance"])) < 1, f"رصيد الكشف {float(_st['totals']['balance']):,.2f}")

print("=" * 66); print("٣) آجل بالكامل — الرد النقدي صفر"); print("=" * 66)
pid = new_car(3); inv = sell(pid, 500000, [], True, "عميل آجل")
c0 = cash()
r, rid = refund(inv["number"], 500000)
ex = cl.post(f"/api/v1/cars/refunds/{rid}/execute", json={"method_code": "cash"}, headers=H)
body = ex.json() if ex.status_code < 400 else {}
ok("تنفيذ آجل بالكامل", ex.status_code == 200 and abs(body.get("cash_amount", 0)) < 1
   and abs(body.get("credit_amount", 0) - 500000) < 1,
   f"{ex.status_code} · نقدي {body.get('cash_amount')} · آجل {body.get('credit_amount')}")
ok("الخزينة ما اتلمستش", abs(cash() - c0) < 1, f"{c0:,.0f} → {cash():,.0f}")

print("=" * 66); print("٤) طلب تاني على نفس الفاتورة + تنفيذ قبل الاعتماد"); print("=" * 66)
r2 = cl.post("/api/v1/cars/refunds", json={"invoice_number": inv["number"], "amount": 1000}, headers=H)
ok("طلب تاني مرفوض", r2.status_code in (409, 422), f"{r2.status_code} · {str(r2.json())[:80]}")
pid = new_car(4); inv2 = sell(pid, 400000, [{"method_code": "cash", "amount": 400000}], False, "عميل تنفيذ")
r3, rid3 = refund(inv2["number"], 400000, approve=False)
ex3 = cl.post(f"/api/v1/cars/refunds/{rid3}/execute", json={"method_code": "cash"}, headers=H)
ok("تنفيذ قبل الاعتماد مرفوض", ex3.status_code == 409, f"{ex3.status_code} · {str(ex3.json())[:70]}")

print("=" * 66)
print(f"النتيجة: {sum(results)}/{len(results)} PASS" + (" — كله سليم" if all(results) else " — فيه فشل"))
sys.exit(0 if all(results) else 1)
