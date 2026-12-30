"""قياس رسالة الآجل في شراء عربية — سكربت مستقل للمراجع.

من فولدر backend:  PYTHONPATH=. python3 check_buy_credit_msg.py

الحالة: آجل على حساب المورد والبائع مالك فرد (مفيش مورد مسجل). الرسالة القديمة كانت
«اختار طريقة الدفع أو حدّد المورد» وهي مضللة لأن طريقة الدفع مختارة. المطلوب رسالة صريحة.
"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule
from app.services.seed import run_seed
from app.main import app
from fastapi.testclient import TestClient

path = os.path.join(tempfile.mkdtemp(prefix="buycredit-"), "t.db")
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); c = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=c.id, module_key="cars", enabled=True)); db.commit()
cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}
res = []
def ok(name, cond, detail):
    res.append(bool(cond)); print(("PASS  " if cond else "FAIL  ") + name + " — " + detail)

def buy(i, paid_from, seller_name, seller_kind="owner"):
    return cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"آجل {i}", vin=f"CR-{i}",
        plate_no=f"أ ج {i}", car_kind="used", purchase_price=200000, paid_from=paid_from,
        seller_name=seller_name, seller_kind=seller_kind, fuel="بنزين", gearbox="أوتوماتيك",
        status="available"), headers=H)

print("=" * 70); print("١) آجل + مالك فرد بدون اسم مورد"); print("=" * 70)
r = buy(1, "2000", "", "owner")
msg = (r.json() or {}).get("detail", "") if r.status_code >= 400 else ""
ok("مرفوض", r.status_code == 422, f"{r.status_code}")
ok("الرسالة صريحة عن الآجل والمورد", "الدفع الآجل لازم يكون لمورد مسجل" in msg and "طريقة الدفع" not in msg.split(".")[0], msg)
ok("الرسالة بتقول إيه يعمل", "اختار مورد" in msg and "كاش" in msg, msg)

print("=" * 70); print("٢) آجل + مالك فرد مع اسم مورد"); print("=" * 70)
r2 = buy(2, "2000", "معرض النور", "owner")
ok("اتقبل", r2.status_code in (200, 201), f"{r2.status_code}")

print("=" * 70); print("٣) كاش بدون مورد — مفيش أي رسالة عن المورد"); print("=" * 70)
r3 = buy(3, "1000", "", "owner")
ok("اتقبل كاش", r3.status_code in (200, 201), f"{r3.status_code}")

print("=" * 70); print("٤) مفيش طريقة دفع خالص — رسالة مختلفة عن رسالة الآجل"); print("=" * 70)
r4 = buy(4, "", "", "owner")
msg4 = (r4.json() or {}).get("detail", "") if r4.status_code >= 400 else ""
ok("مرفوض", r4.status_code == 422, f"{r4.status_code}")
ok("الرسالة بتطلب اختيار طريقة دفع مش مورد", "اختار طريقة الدفع" in msg4 and "الدفع الآجل لازم" not in msg4,
   msg4[:80])
print()
print(f"النتيجة: {sum(res)}/{len(res)} ناجح")
sys.exit(0 if all(res) else 1)
