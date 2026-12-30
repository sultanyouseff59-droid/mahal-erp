"""حجز → إلغاء → كشف = قايمة العملاء، وبيع العربية المحجوزة لصاحب الحجز.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_reservation_sale.py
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

path = os.path.join(tempfile.mkdtemp(prefix="r377-"), "t.db")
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


def car(i, price, asking):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"RS-{i}",
        plate_no=f"ر س {i}", car_kind="used", purchase_price=price, asking_price=asking,
        paid_from="2000", seller_name="معرض النور", status="available"), headers=H)
    assert r.status_code < 400, r.text
    pid = r.json()["product_id"]
    cl.post(f"/api/v1/cars/vehicles/{pid}/inspection",
            json={"items": {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")},
                  "score": 9}, headers=H)
    return pid


# ١) حجز ثم إلغاء بالزرار (مش رد أموال)
p1 = car(1, 200000, 250000)
r = cl.post(f"/api/v1/cars/vehicles/{p1}/reserve", json={"customer_name": "كريم عادل", "amount": 200000,
                                                         "customer_phone": "01000005555"}, headers=H)
ok("١) الحجز اتعمل", r.status_code < 400, f"HTTP {r.status_code}")
r = cl.post(f"/api/v1/cars/vehicles/{p1}/release", headers=H)
ok("١) الإلغاء اتنفذ", r.status_code < 400, f"HTTP {r.status_code}")
with engine.connect() as cn:
    cid = cn.execute(text("select customer_id from car_reservations order by id desc limit 1")).scalar()
st = cl.get(f"/api/v1/statements/party/customer/{cid}", headers=H).json()
txt = " | ".join(x["memo"] for x in st["rows"])
ok("١) الكشف فيه سطر إلغاء الحجز", "إلغاء حجز" in txt, txt[:150])
ok("١) الكشف بيقفل العربون (الباقي صفر)", abs(float(st["totals"]["balance"])) < 0.01, st["totals"]["balance"])
ok("١) الكشف = الدفاتر: مدفوع 200,000", abs(float(st["totals"]["paid"]) - 200000) < 0.01, st["totals"]["paid"])
people = cl.get("/api/v1/cars/customers", headers=H).json()
rows = people.get("customers", people if isinstance(people, list) else [])
mine = [p for p in rows if "كريم" in (p.get("name") or "")]
ok("١) عميل الحجز ظاهر في قايمة العملاء", bool(mine), f"عدد={len(rows)}")
ok("١) القايمة بتقول مدفوع 200,000", bool(mine) and abs(float(mine[0].get("paid") or 0) - 200000) < 0.01,
   f"paid={mine[0].get('paid') if mine else '-'}")

# ٢) حجز نشط: مشتري تاني يترفض باسم صاحب الحجز، وصاحب الحجز يشتري والعربون يتخصم
p2 = car(2, 200000, 400000)
r = cl.post(f"/api/v1/cars/vehicles/{p2}/reserve", json={"customer_name": "هشام صابر", "amount": 100000,
                                                         "customer_phone": "01000006666"}, headers=H)
ok("٢) حجز جديد اتعمل", r.status_code < 400, f"HTTP {r.status_code}")
r = cl.post(f"/api/v1/cars/vehicles/{p2}/sell", json={"sale_price": 400000, "method_code": "cash",
    "customer_name": "مشتري تاني", "customer_phone": "01000007777",
    "payments": [{"method_code": "cash", "amount": 400000}], "rest_on_credit": False}, headers=H)
ok("٢) مشتري تاني مرفوض", r.status_code == 422, f"HTTP {r.status_code}")
ok("٢) الرسالة بتسمّي صاحب الحجز", "هشام صابر" in r.text, r.text[:140])
r = cl.post(f"/api/v1/cars/vehicles/{p2}/sell", json={"sale_price": 400000, "method_code": "cash",
    "customer_name": "هشام صابر", "customer_phone": "01000006666", "apply_deposit": True,
    "payments": [{"method_code": "cash", "amount": 300000}], "rest_on_credit": False}, headers=H)
ok("٢) صاحب الحجز يقدر يشتري", r.status_code < 400, f"HTTP {r.status_code} {r.text[:140]}")
body = r.json() if r.status_code < 400 else {}
ok("٢) العربون اتخصم كدفعة 100,000", abs(float(body.get("deposit_used") or 0) - 100000) < 0.01,
   f"deposit_used={body.get('deposit_used')}")
with engine.connect() as cn:
    stt = cn.execute(text("select status from car_reservations order by id desc limit 1")).scalar()
    carst = cn.execute(text("select status from car_details where product_id=:p"), {"p": p2}).scalar()
    dep = cn.execute(text("select coalesce(sum(coalesce(credit,0)-coalesce(debit,0)),0) from journal_lines l "
                          "join accounts a on a.id=l.account_id where a.code='2200'")).scalar()
ok("٢) الحجز بقى متمم والعربية مباعة", str(stt) == "done" and str(carst) == "sold", f"{stt}/{carst}")
ok("٢) التزام العربون اتقفل (2200 = 0)", abs(float(dep or 0)) < 0.01, f"2200={dep}")
cust2 = cl.post("/api/v1/cars/customers", json={"name": "هشام صابر"}, headers=H).json()["id"]
st2 = cl.get(f"/api/v1/statements/party/customer/{cust2}", headers=H).json()
ok("٢) الكشف: 400,000 مدفوعة والباقي صفر", abs(float(st2["totals"]["paid"]) - 400000) < 0.01
   and abs(float(st2["totals"]["balance"])) < 0.01, st2["totals"])

print("\nالنتيجة:", f"{len(fails)} فشل" if fails else "كله سليم")
