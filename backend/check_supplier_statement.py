"""قياس كشف حساب المورد: شراء عربية · دفعة · مرتجع · رصيد جاري — والمجموع = رصيد ٢٠٠٠.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_supplier_statement.py

الباج اللي التستر لقاه: شراء العربية كان بيتحسب مرتين (بلوك القيود الآلية + بلوك شراء العربيات
القديم) فيطلع كشف المورد صفر وهو مديون. الاختبار ده بيقفل الباب ده وبيقارن بالميزان.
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

path = os.path.join(tempfile.mkdtemp(prefix="sup-check-"), "t.db")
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


def ok(name, cond, detail):
    results.append(bool(cond))
    print(("PASS  " if cond else "FAIL  ") + name + " — " + detail)


SELLER = "معرض النور للسيارات"


def car(i, price, paid_from):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"SP-{i}",
        plate_no=f"ص ر {i}", car_kind="used", purchase_price=price, asking_price=price,
        paid_from=paid_from, seller_name=SELLER, status="available"), headers=H)
    assert r.status_code < 400, r.text
    return r.json()["product_id"]


def stmt(sid):
    return cl.get(f"/api/v1/statements/party/supplier/{sid}", headers=H).json()


def ledger_2000(sid):
    return q("select coalesce(sum(coalesce(l.credit,0)-coalesce(l.debit,0)),0) from journal_lines l "
             "join accounts a on a.id=l.account_id where a.code='2000' and l.supplier_id=:s", s=sid)


sid = cl.post("/api/v1/suppliers", json={"name": SELLER, "phone": "01000000123"}, headers=H).json()["id"]

# ١) شراء عربية آجل 300,000 — الكشف لازم يقول 300,000 مش صفر
car(1, 300000, "2000")
s1 = stmt(sid)
ok("آجل: كشف المورد = 300,000", abs(float(s1["totals"]["balance"]) - 300000) < 0.01,
   f"balance={s1['totals']['balance']} rows={[(r['type_ar'], r['debit'], r['credit']) for r in s1['rows']]}")
ok("آجل: الكشف = رصيد ٢٠٠٠ في الدفاتر", abs(float(s1["totals"]["balance"]) - ledger_2000(sid)) < 0.01,
   f"كشف={s1['totals']['balance']} دفتر={ledger_2000(sid)}")

# ٢) شراء كاش 200,000 — بيتقفل لوحده ومش بيأثر على اللي عليه
car(2, 200000, "1000")
s2 = stmt(sid)
ok("كاش: اللي عليه لسه 300,000 (الشراء الكاش ما زوّدش مديونية)", abs(float(s2["totals"]["balance"]) - 300000) < 0.01,
   f"balance={s2['totals']['balance']}")
ok("كاش: الكشف = رصيد ٢٠٠٠", abs(float(s2["totals"]["balance"]) - ledger_2000(sid)) < 0.01,
   f"كشف={s2['totals']['balance']} دفتر={ledger_2000(sid)}")

# ٣) دفعة 100,000 للمورد
r = cl.post(f"/api/v1/suppliers/{sid}/payments", json={"method_code": "cash", "amount": "100000.00"}, headers=H)
ok("الدفعة اتسجلت", r.status_code < 400, f"HTTP {r.status_code} {r.text[:120]}")
s3 = stmt(sid)
ok("بعد الدفعة: 200,000", abs(float(s3["totals"]["balance"]) - 200000) < 0.01, f"balance={s3['totals']['balance']}")
ok("بعد الدفعة: الكشف = الدفاتر", abs(float(s3["totals"]["balance"]) - ledger_2000(sid)) < 0.01,
   f"كشف={s3['totals']['balance']} دفتر={ledger_2000(sid)}")
ok("الترتيب زمني: الشراء الأول وبعده الدفعة", s3["rows"] and s3["rows"][0]["type_ar"].startswith("شراء")
   and "صرف" in s3["rows"][1]["type_ar"], f"الترتيب={[r['type_ar'] for r in s3['rows']]}")
ok("الرصيد الجاري ما بيبدأش بسالب", all(float(r["balance"]) >= -0.005 for r in s3["rows"]),
   f"الأرصدة={[r['balance'] for r in s3['rows']]}")
kinds = {r["type_ar"] for r in s3["rows"]}
ok("الكشف فيه شراء ودفعة", any("شراء" in k for k in kinds) and any("صرف" in k or "دفعة" in k for k in kinds), f"أنواع={kinds}")

# ٤) نفس رقم قايمة الموردين وشاشة الآجل
sup_row = next((s for s in cl.get("/api/v1/suppliers", headers=H).json() if s.get("id") == sid), None)
ok("قايمة الموردين بنفس الرقم", sup_row is not None and abs(float(sup_row.get("balance") or 0) - 200000) < 0.01,
   f"list={sup_row and sup_row.get('balance')}")
credit = cl.get("/api/v1/credit/purchases", params={"page": 1, "page_size": 50}, headers=H).json()
ok("الآجل (علينا للموردين) بنفس الرقم", abs(float(credit["totals"]["owed"]) - 200000) < 0.01,
   f"owed={credit['totals']['owed']}")

print()
print(f"{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
