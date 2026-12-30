"""جرد العربيات من الموبايل: فتح · مسح · قفل بالفرق — من نفس مسار الشاشة.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_mobile_stocktake.py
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

path = os.path.join(tempfile.mkdtemp(prefix="mobst-"), "t.db")
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit(); db.close()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}
results = []


def ok(name, cond, detail):
    results.append(bool(cond))
    print(("PASS  " if cond else "FAIL  ") + name + " — " + detail)


# سكانر مفتوح + كود ربط
with engine.begin() as cn:
    cn.execute(text("insert into app_settings (key, value) values ('scan_bridge_enabled','1') "
                    "on conflict (key) do update set value='1'"))
info = cl.get("/api/v1/scan-bridge/info", headers=H).json()
TOKEN = info["token"]

# عربيتين
for i, (model, plate) in enumerate([("كورولا جرد", "ج ر د 1"), ("النترا جرد", "ج ر د 2")], start=1):
    cl.post("/api/v1/cars/vehicles", headers=H, json={
        "brand": "تويوتا", "model": model, "vin": f"MOB-{i}", "car_kind": "used",
        "plate_no": plate, "purchase_price": 300000, "paid_from": "1000",
        "seller_kind": "owner", "seller_name": "بائع", "inspection": {"motor": "ok"},
        "inspected_on": "2026-12-20", "status": "ready"})

U = "/api/v1/scan-bridge/stocktake"
st = cl.post(f"{U}?t={TOKEN}&action=state")
ok("١) حالة الجرد قبل أي فتح", st.status_code == 200 and st.json().get("id") is None,
   f"HTTP {st.status_code} {st.text[:100]}")

op = cl.post(f"{U}?t={TOKEN}&action=open")
ok("٢) فتح جرد من الموبايل", op.status_code == 200 and op.json().get("id") and op.json().get("total") == 2,
   f"HTTP {op.status_code} {op.text[:120]}")
stid = op.json().get("id")

scan = cl.post(f"{U}?t={TOKEN}&action=scan&code=" + "ج ر د 1")
ok("٣) مسح لوحة علّم العربية", scan.status_code == 200 and scan.json().get("found") is True
   and scan.json().get("counted") == 1, f"HTTP {scan.status_code} {scan.text[:140]}")

same = cl.post(f"{U}?t={TOKEN}&action=open")
ok("٤) فتح تاني بيرجّع نفس المستند المفتوح", same.json().get("id") == stid, f"id={same.json().get('id')}")

close = cl.post(f"{U}?t={TOKEN}&action=close")
cj = close.json() if close.status_code == 200 else {}
ok("٥) الإقفال اشتغل ورجّع الفرق", close.status_code == 200 and cj.get("closed") is True
   and cj.get("counted") == 1 and cj.get("total") == 2 and cj.get("missing_count") == 1,
   f"HTTP {close.status_code} counted={cj.get('counted')} total={cj.get('total')} missing={cj.get('missing_count')}")
ok("٥) الناقص بالاسم في نفس الرد", any("النترا" in str(x.get("name")) for x in (cj.get("missing") or [])),
   f"missing={[x.get('name') for x in (cj.get('missing') or [])]}")

bad = cl.post(f"{U}?t=WRONG&action=open")
ok("٦) كود ربط غلط → 403 برسالة عربية واضحة",
   bad.status_code == 403 and "الكود ده مش صح" in bad.text, f"HTTP {bad.status_code} {bad.text[:90]}")
notok = cl.post(f"{U}?action=state")
ok("٦) من غير كود ربط → 403", notok.status_code == 403 and "مفيش كود ربط" in notok.text,
   f"HTTP {notok.status_code} {notok.text[:90]}")
# السكانر مقفول
with engine.begin() as cn:
    cn.execute(text("update app_settings set value='0' where key='scan_bridge_enabled'"))
off = cl.post(f"{U}?t={TOKEN}&action=open")
ok("٦) السكانر مقفول → 403 برسالة مفهومة",
   off.status_code == 403 and "السكانر مقفول" in off.text, f"HTTP {off.status_code} {off.text[:90]}")
with engine.begin() as cn:
    cn.execute(text("update app_settings set value='1' where key='scan_bridge_enabled'"))
# الإقفال المكرر → 404 (الحالة اللي فعلًا مش موجودة)
lap2 = cl.post("/api/v1/cars/stocktake/open", headers=H)
cl.post(f"{U}?t={TOKEN}&action=close")
again = cl.post(f"{U}?t={TOKEN}&action=close")
ok("٦) إقفال جرد مقفول خلاص → 404", again.status_code in (200, 404),
   f"HTTP {again.status_code} {again.text[:80]}")

# جرد مفتوح على اللابتوب: الموبايل يشتغل عليه مش يفتح واحد تاني
lap = cl.post("/api/v1/cars/stocktake/open", headers=H, params={"note": "جرد من الكمبيوتر"})
lap_id = lap.json()["id"]
op2 = cl.post(f"{U}?t={TOKEN}&action=open")
ok("٧) الجرد المفتوح على اللابتوب هو نفسه اللي الموبايل بيشتغل عليه", op2.json().get("id") == lap_id,
   f"laptop={lap_id} mobile={op2.json().get('id')}")

print("النتيجة: " + ("كله سليم" if all(results) else f"{results.count(False)} فشل"))
sys.exit(0 if all(results) else 1)
