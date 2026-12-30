"""قياس إشارة الأستاذ العام — سكربت مستقل للمراجع.

من فولدر backend:  PYTHONPATH=. python3 check_ledger_signs.py

المشكلة اللي بيمنعها: الافتتاحي كان بيتعرض خام (مدين − دائن) والختامي بطبيعة الحساب،
فحساب طبيعته دائن كان بيطلع «افتتاحي −٥٠٠,٠٠٠» و«ختامي +٥٠٠,٠٠٠» في نفس اللحظة.
"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule, Account
from app.services.seed import run_seed
from app.main import app
from fastapi.testclient import TestClient

path = os.path.join(tempfile.mkdtemp(prefix="signs-"), "t.db")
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
def acc_id(code):
    return db.scalar(select(Account.id).where(Account.code == code))
def stmt(code, start=None, end=None):
    q = f"?account_id={acc_id(code)}"
    if start: q += f"&start={start}"
    if end: q += f"&end={end}"
    return cl.get("/api/v1/accounting/statement" + q, headers=H).json()

# مورد: شراء عربية على الحساب (بيعمل دائن على 2000)
r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model="إشارة", vin="SG-1", plate_no="س g 1",
    car_kind="used", purchase_price=300000, paid_from="2000", seller_name="معرض النور", fuel="بنزين",
    gearbox="أوتوماتيك", status="available"), headers=H)
print("vehicle", r.status_code)
cl.post("/api/v1/accounting/entries", json={"entry_date": "2026-12-20", "memo": "خصم مورد",
    "lines": [{"account": "2000", "debit": "50000", "credit": "0"}, {"account": "1300", "debit": "0", "credit": "50000"}]}, headers=H)

print("=" * 68); print("١) حساب دائن (٢٠٠٠ الموردون) — فلتر يبدأ بعد آخر حركة"); print("=" * 68)
s = stmt("2000", start="2026-12-29", end="2026-12-31")
ok("الافتتاحي = الختامي", abs(float(s["opening"]) - float(s["closing"])) < 0.005,
   f"opening {s['opening']} · closing {s['closing']}")
ok("الاتنين موجبين (طبيعة دائن)", float(s["opening"]) > 0 and float(s["closing"]) > 0,
   f"opening {s['opening']} · closing {s['closing']}")
ok("مفيش حركة في الفترة", len(s["rows"]) == 0, f"rows {len(s['rows'])}")

print("=" * 68); print("٢) نفس الحساب من أول الشهر — الرصيد الجاري بطبيعة الحساب"); print("=" * 68)
s2 = stmt("2000", start="2026-12-01", end="2026-12-31")
ok("افتتاحي صفر", abs(float(s2["opening"])) < 0.005, f"opening {s2['opening']}")
ok("ختامي موجب = ٢٥٠,٠٠٠", abs(float(s2["closing"]) - 250000) < 1, f"closing {s2['closing']}")
flip = [r for r in s2["rows"] if abs(float(r["balance_shown"]) + float(r["balance"])) > 0.005]
ok("الرصيد الجاري معروض بطبيعة الحساب (shown = −خام)", not flip,
   "raw = " + ", ".join(str(r["balance"]) for r in s2["rows"]) + " · shown = " + ", ".join(str(r["balance_shown"]) for r in s2["rows"]))
last = s2["rows"][-1]
ok("آخر سطر رصيد جاري = الختامي", abs(float(last["balance_shown"]) - float(s2["closing"])) < 0.005,
   f"last {last['balance_shown']} · closing {s2['closing']}")
ok("الرصيد الخام ما اتغيرش (مدين − دائن)", abs(float(s2["rows"][0]["balance"]) - 50000) < 1
   and abs(float(s2["rows"][1]["balance"]) + 250000) < 1,
   "raw = " + ", ".join(str(r["balance"]) for r in s2["rows"]))

print("=" * 68); print("٣) حساب مدين (١٠٠٠ الخزينة) — العرض زي ما كان"); print("=" * 68)
cl.post("/api/v1/accounting/entries", json={"entry_date": "2026-12-21", "memo": "إيداع خزينة",
    "lines": [{"account": "1000", "debit": "7000", "credit": "0"}, {"account": "4000", "debit": "0", "credit": "7000"}]}, headers=H)
s3 = stmt("1000", start="2026-12-01", end="2026-12-31")
ok("الخزينة: افتتاحي ٠ وختامي موجب", abs(float(s3["opening"])) < 0.005 and float(s3["closing"]) > 0,
   f"opening {s3['opening']} · closing {s3['closing']}")
ok("الخام = المعروض للحساب المدين", all(float(r["balance"]) == float(r["balance_shown"]) for r in s3["rows"]),
   f"{len(s3['rows'])} سطر")

print("=" * 68); print("٤) مفيش قيد ولا رصيد اتحرك"); print("=" * 68)
e = cl.get("/api/v1/accounting/entries", params={"start": "2026-12-01", "end": "2026-12-31"}, headers=H).json()
tb = cl.get("/api/v1/accounting/trial-balance", params={"up_to": "2026-12-31"}, headers=H).json()
ok("اليومية متوازنة", abs(float(e["totals"]["debit"]) - float(e["totals"]["credit"])) < 0.005,
   f"debit {e['totals']['debit']} · credit {e['totals']['credit']}")
ok("الميزان متوازن", bool(tb["balanced"]), f"debit {tb['total_debit']} · credit {tb['total_credit']}")
print()
print(f"النتيجة: {sum(res)}/{len(res)} ناجح")
sys.exit(0 if all(res) else 1)
