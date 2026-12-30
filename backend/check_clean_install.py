"""تركيب نظيف من الصفر بالمسار القياسي: alembic upgrade head → app.cli seed → أول دخول.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_clean_install.py
"""
import os, subprocess, sys, tempfile, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(tempfile.mkdtemp(prefix="clean-install-"), "mahal.db")
ENV = {**os.environ, "DATABASE_URL": "sqlite+pysqlite:///" + DB, "MAHAL_ACTIVITY": "cars",
       "APPDATA": tempfile.mkdtemp(prefix="clean-appdata-"), "PYTHONPATH": "."}
fails = []


def ok(name, cond, detail=""):
    if not cond:
        fails.append(name)
    print(("PASS  " if cond else "FAIL  ") + name + ((" — " + str(detail)) if detail else ""))


def run(args, label):
    r = subprocess.run(args, capture_output=True, text=True, env=ENV, cwd=os.path.dirname(os.path.abspath(__file__)))
    out = (r.stdout or "") + (r.stderr or "")
    ok(label, r.returncode == 0, out.strip().splitlines()[-1][:160] if out.strip() else f"exit={r.returncode}")
    return r


from sqlalchemy import create_engine as _ce, text as _t
engine_early = _ce("sqlite+pysqlite:///" + DB)
ok("قاعدة البيانات فاضية قبل التركيب", not glob.glob(DB), DB)
run([sys.executable, "-m", "alembic", "upgrade", "head"], "١) alembic upgrade head على قاعدة فاضية")
# النشاط متسجل قبل الـseed (زي ما مسار التركيب بيعمل)، والـseed لازم يطبّق بروفايله
with engine_early.connect() as cn:
    cn.execute(_t("insert into app_settings (key, value) values ('business_type', 'cars') "
                  "on conflict (key) do update set value='cars'"))
    cn.commit()
r = run([sys.executable, "-m", "app.cli", "seed"], "٢) app.cli seed قبل أول تشغيل للسيرفر (نشاط متسجل)")
_out2 = (r.stdout or "") + (r.stderr or "")
ok("٢) الـseed طبع Seed complete", "Seed complete" in _out2, _out2.strip().splitlines()[-1][:120])
ok("٢) الـseed طبّق بروفايل النشاط", "Applied the cars profile" in _out2, _out2.strip().splitlines()[:2])

# أول دخول عبر التطبيق نفسه على نفس القاعدة
from sqlalchemy import create_engine, text, select
engine = create_engine("sqlite+pysqlite:///" + DB)
with engine.connect() as cn:
    tables = {x[0] for x in cn.execute(text("select name from sqlite_master where type='table'")).fetchall()}
    ok("٣) الجداول الأساسية موجودة", {"users", "accounts", "companies", "sales_invoices", "car_details"} <= tables,
       f"عدد الجداول={len(tables)}")
    acc = cn.execute(text("select count(*) from accounts")).scalar()
    ok("٤) شجرة الحسابات الأساسية متزرعة (>= 25 حساب)", int(acc or 0) >= 25, f"accounts={acc}")

os.environ.update(ENV)
import app.core.database as dbmod
dbmod.engine = engine
from sqlalchemy.orm import sessionmaker
dbmod.SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
from app.main import app
from fastapi.testclient import TestClient
cl = TestClient(app)
r = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"})
ok("٥) أول دخول بعد التركيب النظيف", r.status_code == 200, f"HTTP {r.status_code}")
H = {"Authorization": "Bearer " + r.json().get("access_token", "")} if r.status_code == 200 else {}
v = cl.get("/api/v1/cars/vehicles", headers=H)
ok("٦) شاشة العربيات بتفتح", v.status_code == 200, f"HTTP {v.status_code}")
m = cl.get("/api/v1/modules/business-type", headers=H)
ok("٦) نوع النشاط مضبوط", m.status_code == 200, f"HTTP {m.status_code}")
# اختيار النشاط على قاعدة نضيفة: لازم يزرع حسابات العربيات والتقسيط

with engine.connect() as cn:
    cars = {r0[0] for r0 in cn.execute(text("select code from accounts where code in ('1210','1215','2200','1320')")).fetchall()}
    n = cn.execute(text("select count(*) from accounts")).scalar()
ok("٧) حسابات التقسيط والعربيات موجودة بعد الـseed", {"1210", "1215", "2200"} <= cars,
   f"موجود={sorted(cars)} · accounts={n}")

print("\nالنتيجة:", f"{len(fails)} فشل" if fails else "كله سليم")
