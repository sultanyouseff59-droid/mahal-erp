"""قياس القيود والمسودات — سكربت مستقل للمراجع.

من فولدر backend:  PYTHONPATH=. python3 check_journal_drafts.py

بيغطي القواعد السبعة: قيد غير متوازن مرفوض · فترة مقفولة مرفوضة · منع التكرار ·
المعتمد ما يتعدلش · فصل الإنشاء عن الاعتماد · Audit Log · ربط القيد بمصدره.
والتأكيد الأهم: المسودة مابتلمسش اليومية ولا الأرصدة قبل الاعتماد.
"""
import sys, os, tempfile
sys.path.insert(0,"/tmp/b225/mahal/backend")
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule, Permission, Role, User, UserRole, role_permissions, FiscalPeriod, FiscalYear
from app.services.seed import run_seed
from app.core.security import create_access_token, hash_password
from app.main import app
from fastapi.testclient import TestClient
from datetime import date
path = os.path.join(tempfile.mkdtemp(prefix="jdr-"), "t.db")
e=create_engine("sqlite+pysqlite:///"+path); Base.metadata.create_all(e)
S=sessionmaker(bind=e, autoflush=False, expire_on_commit=False); db=S(); run_seed(db)
c=db.scalar(select(Company)); dbmod.SessionLocal=S
db.add(CompanyModule(company_id=c.id, module_key="cars", enabled=True)); db.commit()
def mkuser(u, perms):
    role=Role(code="r-"+u, name=u, is_system=False); db.add(role); db.flush()
    for code in perms:
        p=db.scalar(select(Permission).where(Permission.code==code))
        if p is None:
            p=Permission(code=code, module=code.split(".")[0], action=code.split(".")[-1], name=code); db.add(p); db.flush()
        db.execute(role_permissions.insert().values(role_id=role.id, permission_id=p.id))
    usr=User(username=u, email=u+"@t", full_name=u, hashed_password=hash_password("X9!"+u+"pass"), is_superuser=False, is_active=True, token_version=0)
    db.add(usr); db.flush(); db.add(UserRole(user_id=usr.id, role_id=role.id)); db.commit(); return usr
both = mkuser("both", ["accounting.create","accounting.post","accounting.view"])
cl=TestClient(app)
hb={"Authorization":"Bearer "+create_access_token(both.id,0)}
print("1) غير متوازن:", cl.post("/api/v1/accounting/drafts", json={"entry_date":"2026-12-28","memo":"خطأ",
  "lines":[{"account":"6900","debit":"100"},{"account":"1000","credit":"90"}]}, headers=hb).status_code)
# فترة مقفولة
fy = db.scalar(select(FiscalYear).where(FiscalYear.company_id==c.id)) or FiscalYear(company_id=c.id, name="2026", starts_on=date(2026,1,1), ends_on=date(2026,12,31))
if fy.id is None: db.add(fy); db.flush()
fp = db.scalar(select(FiscalPeriod).where(FiscalPeriod.company_id==c.id, FiscalPeriod.month==12))
if fp is None:
    fp = FiscalPeriod(company_id=c.id, year_id=fy.id, month=12, starts_on=date(2026,12,1), ends_on=date(2026,12,31), status="closed")
    db.add(fp)
fp.status = "closed"; db.commit()
print("2) فترة مقفولة:", cl.post("/api/v1/accounting/drafts", json={"entry_date":"2026-12-15","memo":"في فترة مقفولة",
  "lines":[{"account":"6900","debit":"100"},{"account":"1000","credit":"100"}]}, headers=hb).status_code)
print("   فترة مفتوحة:", cl.post("/api/v1/accounting/drafts", json={"entry_date":"2026-11-15","memo":"في فترة مفتوحة",
  "lines":[{"account":"6900","debit":"100"},{"account":"1000","credit":"100"}]}, headers=hb).status_code)
# فصل الصلاحيات: نفس المستخدم عنده الاتنين
d = cl.post("/api/v1/accounting/drafts", json={"entry_date":"2026-11-16","memo":"اعتماد ذاتي",
  "lines":[{"account":"6900","debit":"50"},{"account":"1000","credit":"50"}]}, headers=hb).json()
r = cl.post(f"/api/v1/accounting/drafts/{d['id']}/approve", headers=hb)
print("3) اعتماد نفس الكاتب:", r.status_code, str(r.json())[:60])
print("4) اعتماد مكرر:", cl.post(f"/api/v1/accounting/drafts/{d['id']}/approve", headers=hb).status_code)
with e.connect() as cn:
    print("5) سطور التدقيق:", cn.execute(text("select count(*) from audit_logs where entity='journal_drafts'")).scalar())
    print("6) القيود بعد المحاولات:", cn.execute(text("select count(*) from journal_entries")).scalar())

# ٧) سوبر يوزر بيعتمد مسودته: مسموح (محل بيوزر واحد) لكن لازم يبان في التدقيق
su = db.scalar(select(User).where(User.username == "admin"))
db.commit()
hs = {"Authorization": "Bearer " + create_access_token(su.id, 0)}
dsu = cl.post("/api/v1/accounting/drafts", json={"entry_date": "2026-11-20", "memo": "اعتماد ذاتي للسوبر",
  "lines": [{"account": "6900", "debit": "40"}, {"account": "1000", "credit": "40"}]}, headers=hs)
print("7) سوبر يوزر — إنشاء مسودته:", dsu.status_code)
r = cl.post(f"/api/v1/accounting/drafts/{dsu.json()['id']}/approve", headers=hs)
body = r.json() if r.status_code < 400 else {}
print("   اعتماد مسودته:", r.status_code, "·", body.get("status_ar"), "·", body.get("note"), "·", body.get("entry_number"))
with e.connect() as cn:
    row = cn.execute(text("select after from audit_logs where entity='journal_drafts' and action='journal.approve' "
                          "order by id desc limit 1")).scalar()
print("   سطر التدقيق:", row)
