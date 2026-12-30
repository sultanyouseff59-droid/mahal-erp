"""قرارات r376: مبلغ الاسترجاع مقفول · رسالة الاسترجاع التاني · الحجز بيتوصل بعميل · العربية ترجع للبيع.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_car_return_flow.py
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

path = os.path.join(tempfile.mkdtemp(prefix="r376-"), "t.db")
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
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"CF-{i}",
        plate_no=f"ق ف {i}", car_kind="used", purchase_price=price, asking_price=asking,
        paid_from="2000", seller_name="معرض النور", status="available"), headers=H)
    assert r.status_code < 400, r.text
    pid = r.json()["product_id"]
    cl.post(f"/api/v1/cars/vehicles/{pid}/inspection",
            json={"items": {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")},
                  "score": 9}, headers=H)
    return pid


def sell(pid, price, paid, name="سامي فؤاد", phone="01000002222"):
    r = cl.post(f"/api/v1/cars/vehicles/{pid}/sell", json={"sale_price": price, "method_code": "cash",
        "customer_name": name, "customer_phone": phone,
        "payments": [{"method_code": "cash", "amount": paid}] if paid else [],
        "rest_on_credit": paid < price}, headers=H)
    assert r.status_code < 400, r.text
    return r.json()


# ---------- أ) المبلغ مقفول على إجمالي الفاتورة
pid = car(1, 300000, 400000)
inv = sell(pid, 400000, 400000)
r = cl.post("/api/v1/cars/refunds", json={"invoice_number": inv["number"], "amount": 100000,
                                          "reason": "استرجاع"}, headers=H)
ok("أ) المبلغ الجزئي مرفوض (مش بيتصلح بصمت)", r.status_code == 422, f"HTTP {r.status_code}")
ok("أ) الرسالة بتقول لازم يساوي إجمالي الفاتورة", "لازم يساوي إجمالي الفاتورة" in r.text, r.text[:130])
r = cl.post("/api/v1/cars/refunds", json={"invoice_number": inv["number"], "amount": 500000}, headers=H)
ok("أ) المبلغ الأكبر من الفاتورة مرفوض", r.status_code == 422, f"HTTP {r.status_code}")
r = cl.post("/api/v1/cars/refunds", json={"invoice_number": inv["number"], "amount": 400000,
                                          "reason": "استرجاع"}, headers=H)
ok("أ) استرجاع بإجمالي الفاتورة اتفتح", r.status_code == 201, f"HTTP {r.status_code}")
rid = r.json()["id"] if r.status_code == 201 else None
ok("أ) المبلغ = إجمالي الفاتورة 400,000", rid is not None and abs(float(r.json()["amount"]) - 400000) < 0.01,
   f"amount={r.json().get('amount') if rid else '-'}")
pv = cl.get(f"/api/v1/cars/refunds/preview?invoice_number={inv['number']}", headers=H).json()
ok("أ) شاشة الاسترجاع بتجيب إجمالي الفاتورة", pv.get("found") and abs(float(pv.get("total", 0)) - 400000) < 0.01,
   f"total={pv.get('total')}")
cl.post(f"/api/v1/cars/refunds/{rid}/review", json={"approve": True}, headers=H)
r = cl.post(f"/api/v1/cars/refunds/{rid}/execute", json={"method_code": "cash"}, headers=H)
ok("أ) التنفيذ رجّع البيع كله", r.status_code < 400, f"HTTP {r.status_code} {r.text[:120]}")

# ---------- ب) استرجاع تاني على نفس العربية
r = cl.post("/api/v1/cars/refunds", json={"invoice_number": inv["number"], "amount": 400000}, headers=H)
ok("ب) الاسترجاع التاني مرفوض", r.status_code in (409, 422), f"HTTP {r.status_code}")
ok("ب) الرسالة واضحة: اترجعت بالكامل قبل كده", "اترجعت بالكامل قبل كده" in r.text, r.text[:140])
pv2 = cl.get(f"/api/v1/cars/refunds/preview?invoice_number={inv['number']}", headers=H).json()
ok("ب) الشاشة عارفة إنها اترجعت", bool(pv2.get("already_returned")), str(pv2))

# ---------- د) العربية رجعت جاهزة للبيع
with engine.connect() as cn:
    st = cn.execute(text("select status from car_details where product_id=:p"), {"p": pid}).scalar()
ok("د) حالة العربية جاهزة للبيع", str(st) in ("ready", "available"), f"status={st}")
sellable = cl.get("/api/v1/cars/sellable", headers=H).json().get("vehicles", [])
mine = [v for v in sellable if v.get("product_id") == pid]
ok("د) العربية ظاهرة في قايمة البيع", bool(mine) and mine[0].get("eligible") is True,
   f"found={bool(mine)} eligible={mine[0].get('eligible') if mine else '-'} block={mine[0].get('block_reason') if mine else '-'}")
r = cl.post(f"/api/v1/cars/vehicles/{pid}/sell", json={"sale_price": 380000, "method_code": "cash",
    "customer_name": "عميل تاني", "customer_phone": "01000003333",
    "payments": [{"method_code": "cash", "amount": 380000}], "rest_on_credit": False}, headers=H)
ok("د) ينفع تتباع تاني فعلاً", r.status_code < 400, f"HTTP {r.status_code} {r.text[:120]}")

# ---------- ج) الحجز بيتوصل بعميل، والعربون ورسوم الإلغاء في كشفه
pid3 = car(3, 200000, 250000)
r = cl.post(f"/api/v1/cars/vehicles/{pid3}/reserve", json={"customer_name": "هالة منير", "amount": 200000,
                                                           "customer_phone": "01000004444"}, headers=H)
res_id = r.json()["id"]
with engine.connect() as cn:
    cid_new = cn.execute(text("select customer_id from car_reservations where id=:i"), {"i": res_id}).scalar()
ok("ج) الحجز اتربط بعميل متعمل من الاسم والرقم", cid_new is not None, f"customer_id={cid_new}")
st = cl.get(f"/api/v1/statements/party/customer/{cid_new}", headers=H).json()
txt = " | ".join(x["memo"] for x in st["rows"])
ok("ج) العربون باين في كشف العميل", "عربون حجز" in txt, txt[:120])
ok("ج) الباقي عليه سالب بقيمة العربون (فلوس عندنا)", abs(float(st["totals"]["balance"]) + 200000) < 0.01,
   f"balance={st['totals']['balance']}")
r = cl.post("/api/v1/cars/refunds", json={"kind": "reservation", "reservation_id": res_id, "amount": 120000,
                                          "reason": "العميل لغى الحجز"}, headers=H)
rid3 = r.json()["id"]
cl.post(f"/api/v1/cars/refunds/{rid3}/review", json={"approve": True}, headers=H)
cl.post(f"/api/v1/cars/refunds/{rid3}/execute", json={"method_code": "cash"}, headers=H)
st = cl.get(f"/api/v1/statements/party/customer/{cid_new}", headers=H).json()
txt = " | ".join(x["memo"] for x in st["rows"])
ok("ج) سطر إلغاء الحجز بالتلات أرقام", "العربون" in txt and "المردود" in txt and "رسوم إلغاء" in txt, txt[-160:])
ok("ج) الرصيد رجع صفر بعد الإلغاء", abs(float(st["totals"]["balance"])) < 0.01, st["totals"]["balance"])

print("\nالنتيجة:", f"{len(fails)} فشل" if fails else "كله سليم")
