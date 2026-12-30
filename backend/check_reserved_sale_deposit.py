"""بيع عربية عليها حجز نشط من أي مسار: العربون بيتخصم، 2200 يتقفل، والعميل يدفع سعر العربية بس.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_reserved_sale_deposit.py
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

path = os.path.join(tempfile.mkdtemp(prefix="r381-"), "t.db")
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}
fails = []


def ok(name, cond, detail=""):
    if not cond:
        fails.append(name)
    print(("PASS  " if cond else "FAIL  ") + name + ((" — " + str(detail)) if detail else ""))


def q(sql, **p):
    with engine.connect() as cn:
        return float(cn.execute(text(sql), p).scalar() or 0)


def car(i, price, asking):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"RD-{i}",
        plate_no=f"ر د {i}", car_kind="used", purchase_price=price, asking_price=asking,
        paid_from="2000", seller_name="معرض النور", status="available"), headers=H)
    assert r.status_code < 400, r.text
    pid = r.json()["product_id"]
    cl.post(f"/api/v1/cars/vehicles/{pid}/inspection",
            json={"items": {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")},
                  "score": 9}, headers=H)
    return pid


DEP = ("select coalesce(sum(coalesce(l.credit,0)-coalesce(l.debit,0)),0) from journal_lines l "
       "join accounts a on a.id=l.account_id where a.code='2200'")

# ---------- ١) البيع من شاشة «بيع عربية» (مسار الصفقة)
pid = car(1, 400000, 700000)
r = cl.post(f"/api/v1/cars/vehicles/{pid}/reserve", json={"customer_name": "سامح راضي", "amount": 50000,
                                                          "customer_phone": "01000007777"}, headers=H)
ok("١) الحجز اتعمل والعربون اتحصّل", abs(q(DEP) - 50000) < 0.01, f"2200={q(DEP)}")
r = cl.post("/api/v1/cars/deals", json={"product_id": pid, "car_kind": "used",
    "customer_name": "سامح راضي", "customer_phone": "01000007777", "agreed_price": 650000,
    "payments": [{"kind": "cash", "method_code": "cash", "amount": 650000}]}, headers=H)
did = r.json()["id"]
cl.post(f"/api/v1/cars/deals/{did}/approve", json={"price": True}, headers=H)
r = cl.post(f"/api/v1/cars/deals/{did}/invoice", headers=H)
ok("١) الفاتورة اتعملت من الشاشة", r.status_code < 400, f"HTTP {r.status_code} {r.text[:140]}")
res = r.json().get("result", {}) if r.status_code < 400 else {}
ok("١) العربون اتخصم تلقائيًا", abs(float(res.get("deposit_used") or 0) - 50000) < 0.01,
   f"deposit_used={res.get('deposit_used')}")
ok("١) 2200 اتقفل بعد البيع", abs(q(DEP)) < 0.01, f"2200={q(DEP)}")
with engine.connect() as cn:
    cash_row = cn.execute(text("select coalesce(sum(p.amount),0) from sales_payments p "
                               "join payment_methods m on m.id=p.method_id where m.code='cash'")).scalar()
    dep_row = cn.execute(text("select coalesce(sum(p.amount),0) from sales_payments p "
                              "join payment_methods m on m.id=p.method_id where m.code='deposit'")).scalar()
ok("١) الكاش اللي اتحصّل = السعر − العربون", abs(float(cash_row or 0) - 600000) < 0.01, f"cash={cash_row}")
ok("١) العربون اتسجل كدفعة على الفاتورة", abs(float(dep_row or 0) - 50000) < 0.01, f"deposit={dep_row}")
with engine.connect() as cn:
    st = cn.execute(text("select status from car_reservations order by id desc limit 1")).scalar()
ok("١) الحجز بقى متمم", str(st) == "done", str(st))
cust = cl.post("/api/v1/cars/customers", json={"name": "سامح راضي"}, headers=H).json()["id"]
stmt = cl.get(f"/api/v1/statements/party/customer/{cust}", headers=H).json()
ok("١) العميل دفع سعر العربية بس (مش السعر + العربون)",
   abs(float(stmt["totals"]["paid"]) - 650000) < 0.01 and abs(float(stmt["totals"]["balance"])) < 0.01,
   stmt["totals"])
memo = " | ".join(x["memo"] for x in stmt["rows"])
types1 = " | ".join(x["type_ar"] for x in stmt["rows"])
ok("١) كشف العميل بيكتب سطر «عربون حجز»", "عربون حجز" in types1, types1[:120])

# ---------- ٢) البيع من ملف العربية (المسار القديم) لسه صح
pid2 = car(2, 300000, 500000)
cl.post(f"/api/v1/cars/vehicles/{pid2}/reserve", json={"customer_name": "منال صبري", "amount": 80000,
                                                       "customer_phone": "01000008888"}, headers=H)
r = cl.post(f"/api/v1/cars/vehicles/{pid2}/sell", json={"sale_price": 500000, "method_code": "cash",
    "customer_name": "منال صبري", "customer_phone": "01000008888", "apply_deposit": True,
    "payments": [{"method_code": "cash", "amount": 500000}], "rest_on_credit": False}, headers=H)
ok("٢) البيع من ملف العربية اتعمل", r.status_code < 400, f"HTTP {r.status_code} {r.text[:120]}")
ok("٢) العربون اتخصم برضه", abs(float(r.json().get("deposit_used") or 0) - 80000) < 0.01,
   f"deposit_used={r.json().get('deposit_used')}")
ok("٢) 2200 صفر بعد البيع التاني", abs(q(DEP)) < 0.01, f"2200={q(DEP)}")

# ---------- ٣) البيع بالتقسيط لعربية محجوزة: العربون بيتخصم من المقدم
pid3 = car(3, 400000, 700000)
cl.post(f"/api/v1/cars/vehicles/{pid3}/reserve", json={"customer_name": "وليد شاكر", "amount": 50000,
                                                       "customer_phone": "01000009999"}, headers=H)
cash_before = q("select coalesce(sum(coalesce(l.debit,0)-coalesce(l.credit,0)),0) from journal_lines l "
                "join accounts a on a.id=l.account_id where a.code='1000'")
r = cl.post("/api/v1/cars/deals", json={"product_id": pid3, "car_kind": "used",
    "customer_name": "وليد شاكر", "customer_phone": "01000009999", "agreed_price": 650000,
    "payments": [{"kind": "cash", "method_code": "cash", "amount": 150000},
                 {"kind": "instalment", "amount": 500000, "instalment_months": 10, "interest": 0}]}, headers=H)
did3 = r.json()["id"]
cl.post(f"/api/v1/cars/deals/{did3}/approve", json={"price": True}, headers=H)
r = cl.post(f"/api/v1/cars/deals/{did3}/invoice", headers=H)
ok("٣) بيع بالتقسيط اتعمل", r.status_code < 400, f"HTTP {r.status_code} {r.text[:140]}")
ok("٣) 2200 اتقفل في التقسيط", abs(q(DEP)) < 0.01, f"2200={q(DEP)}")
cash_after = q("select coalesce(sum(coalesce(l.debit,0)-coalesce(l.credit,0)),0) from journal_lines l "
               "join accounts a on a.id=l.account_id where a.code='1000'")
ok("٣) الخزينة حصّلت المقدم − العربون (100,000)", abs((cash_after - cash_before) - 100000) < 0.01,
   f"فرق الخزينة={cash_after - cash_before}")
with engine.connect() as cn:
    dp = cn.execute(text("select down_payment from car_installment_plans order by id desc limit 1")).scalar()
    fin = cn.execute(text("select financed_total from car_installment_plans order by id desc limit 1")).scalar()
ok("٣) المقدم في العقد 100,000 والمقسط 500,000",
   abs(float(dp or 0) - 100000) < 0.01 and abs(float(fin or 0) - 500000) < 0.01, f"down={dp} financed={fin}")
with engine.connect() as cn:
    st3 = cn.execute(text("select status from car_reservations order by id desc limit 1")).scalar()
ok("٣) الحجز بقى متمم", str(st3) == "done", str(st3))
cust3 = cl.post("/api/v1/cars/customers", json={"name": "وليد شاكر"}, headers=H).json()["id"]
stm = cl.get(f"/api/v1/statements/party/customer/{cust3}", headers=H).json()
memo3 = " | ".join(x["memo"] for x in stm["rows"])
ok("٣) عقد التقسيط ظاهر في كشف العميل", "عقد تقسيط" in memo3, memo3[:140])
ok("٣) الكشف: مستحق 650,000 · مدفوع 150,000 · الباقي 500,000",
   abs(float(stm["totals"]["charged"]) - 650000) < 0.01 and abs(float(stm["totals"]["paid"]) - 150000) < 0.01
   and abs(float(stm["totals"]["balance"]) - 500000) < 0.01, stm["totals"])

# ---------- ٤) قايمة العملاء بتقرا عقد التقسيط
people = cl.get("/api/v1/cars/customers", headers=H).json()
prow = [x for x in people.get("customers", []) if "وليد" in (x.get("name") or "")]
ok("٤) عميل العقد ظاهر في القايمة", bool(prow), f"عدد={len(people.get('customers', []))}")
if prow:
    p0 = prow[0]
    ok("٤) القايمة: عربيات 1 · شراء 650,000 · دفع 150,000 · باقي 500,000",
       int(p0.get("cars") or 0) == 1 and abs(float(p0.get("bought") or 0) - 650000) < 0.01
       and abs(float(p0.get("paid") or 0) - 150000) < 0.01
       and abs(float(p0.get("outstanding") or 0) - 500000) < 0.01,
       f"cars={p0.get('cars')} bought={p0.get('bought')} paid={p0.get('paid')} out={p0.get('outstanding')}")
    ok("٤) آخر شراء = تاريخ العقد", bool(p0.get("last_buy")), p0.get("last_buy"))

# ---------- ٥) ملف العميل (نظرة عامة) بيقرا العقد زي القايمة
f = cl.get("/api/v1/cars/customer", params={"name": "وليد شاكر"}, headers=H).json()
t5 = f.get("totals") or {}
ok("٥) ملف العميل: عربيات 1 · مشتريات 650,000 · مدفوع 150,000 · باقي 500,000",
   int(t5.get("cars") or 0) == 1 and abs(float(t5.get("bought") or 0) - 650000) < 0.01
   and abs(float(t5.get("paid") or 0) - 150000) < 0.01
   and abs(float(t5.get("outstanding") or 0) - 500000) < 0.01, t5)
ok("٥) ملف العميل: آخر شراء = تاريخ العقد", bool(f.get("last_buy")), f.get("last_buy"))
ok("٥) ملف العميل والقايمة نفس الأرقام",
   abs(float((prow[0] if prow else {}).get("bought") or 0) - float(t5.get("bought") or 0)) < 0.01
   and abs(float((prow[0] if prow else {}).get("paid") or 0) - float(t5.get("paid") or 0)) < 0.01,
   f"file={t5.get('bought')}/{t5.get('paid')} list={(prow[0] if prow else {}).get('bought')}/{(prow[0] if prow else {}).get('paid')}")

print("\nالنتيجة:", f"{len(fails)} فشل" if fails else "كله سليم")

# ---------- ٤) ملف العميل لازم يعدّ الأقساط المحصّلة في «المدفوع» (تستر r385)
with engine.connect() as cn:
    _part = cn.execute(text("select id from car_installment_parts where paid_on is null order by due_on limit 1")).scalar()
_pay = cl.post(f"/api/v1/cars/installments/{_part}/pay", json={}, headers=H)
ok("٤) قسط واحد اتحصّل", _pay.status_code < 400, f"HTTP {_pay.status_code} {_pay.text[:140]}")
with engine.connect() as cn:
    _amt = float(cn.execute(text("select amount from car_installment_parts where id=:i"), {"i": _part}).scalar() or 0)
_file = cl.get("/api/v1/cars/customer", params={"name": "وليد شاكر"}, headers=H).json()
_cl = cl.get("/api/v1/cars/customers", headers=H).json()
_cl = _cl.get("customers", []) if isinstance(_cl, dict) else _cl
_lst = [c for c in _cl if c.get("name") == "وليد شاكر"]
_lst = _lst[0] if _lst else {}
_stm2 = cl.get(f"/api/v1/statements/party/customer/{cust3}", headers=H).json()
_exp_paid = round(150000 + _amt, 2)
ok("٤) ملف العميل: المدفوع = 150,000 + القسط المحصّل",
   abs(float(_file["totals"]["paid"]) - _exp_paid) < 0.01,
   f"ملف={_file['totals']['paid']} · متوقع={_exp_paid} · قسط={_amt}")
ok("٤) الملف = القايمة = الكشف في المدفوع",
   abs(float(_file["totals"]["paid"]) - float(_lst.get("paid") or 0)) < 0.01
   and abs(float(_file["totals"]["paid"]) - float(_stm2["totals"]["paid"])) < 0.01,
   f"ملف={_file['totals']['paid']} · قايمة={_lst.get('paid')} · كشف={_stm2['totals']['paid']}")
ok("٤) الملف = القايمة = الكشف في الباقي",
   abs(float(_file["totals"]["outstanding"]) - float(_lst.get("outstanding") or 0)) < 0.01,
   f"ملف={_file['totals']['outstanding']} · قايمة={_lst.get('outstanding')}")

