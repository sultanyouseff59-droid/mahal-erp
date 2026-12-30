import os, sys, tempfile, traceback
sys.path.insert(0, os.getcwd())
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule
from app.services.seed import run_seed
from app.main import app
from fastapi.testclient import TestClient

path = os.path.join(tempfile.mkdtemp(prefix="no1210-"), "t.db")
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit()   # النشاط مفعّل بس الحسابات مش متزرعة
cl = TestClient(app, raise_server_exceptions=True)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}

fails = []


def ok(name, cond, detail=""):
    if not cond:
        fails.append(name)
    print(("PASS  " if cond else "FAIL  ") + name + ((" — " + str(detail)) if detail else ""))


r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model="كورولا", vin="X1", plate_no="س ص 1",
    car_kind="used", purchase_price=200000, asking_price=300000, paid_from="2000", seller_name="معرض",
    status="available"), headers=H)
pid = r.json()["product_id"]
cl.post(f"/api/v1/cars/vehicles/{pid}/inspection",
        json={"items": {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")},
              "score": 9}, headers=H)
r = cl.post("/api/v1/cars/deals", json={"product_id": pid, "car_kind": "used", "customer_name": "عميل تقسيط",
    "customer_phone": "01000009999", "agreed_price": 628000,
    "payments": [{"kind": "instalment", "amount": 628000, "instalment_months": 12, "interest": 0}]}, headers=H)
did = r.json()["id"]
cl.post(f"/api/v1/cars/deals/{did}/approve", json={"price": True}, headers=H)
r = cl.post(f"/api/v1/cars/deals/{did}/invoice", headers=H)
ok("١) بيع بالتقسيط على قاعدة من غير بروفايل حسابات", r.status_code < 400, f"HTTP {r.status_code} {r.text[:160]}")
body = r.json() if r.status_code < 400 else {}
ok("١) خطة الأقساط اتعملت", bool(body.get("result", {}).get("plan_id")), str(body.get("result", {}).get("plan_id")))
with engine.connect() as cn:
    a = cn.execute(text("select count(*) from accounts where code in ('1210','1215')")).scalar()
    d = cn.execute(text("select coalesce(sum(debit-credit),0) from journal_lines l join accounts a on a.id=l.account_id "
                        "where a.code='1210'")).scalar()
ok("١) حساب الأقساط اتخلق وقت القيد", int(a) >= 1, f"عدد الحسابات={a}")
with engine.connect() as cn:
    nm, tp = cn.execute(text("select name_ar, type from accounts where code='1210'")).first() or ("", "")
ok("١) ١٢١٠ اتخلق بالاسم والنوع الصح من القالب", "أقساط" in (nm or "") and tp == "asset", f"{nm} / {tp}")
with engine.connect() as cn:
    bad = cn.execute(text("select count(*) from accounts where code='1210' and type='expense'")).scalar()
ok("١) ١٢١٠ مش مصروف (مفيش شادوينج)", int(bad) == 0, f"expense_rows={bad}")
ok("١) ١٢١٠ مدين بقيمة العقد", abs(float(d or 0) - 628000) < 0.01, f"1210={d}")
ok("١) الصفقة اتسجلت مباعة", body.get("deal", {}).get("status") == "sold", body.get("deal", {}).get("status"))
print("\nالنتيجة:", f"{len(fails)} فشل" if fails else "كله سليم")
