"""تنصيب نضيف زي اللي المراجع بيعمله: قاعدة فاضية + النشاط cars، وبعدها أول دخول."""
import os, sys, time, json, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
DB = "/tmp/clean351.db"
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
import app.core.sqlite_compat  # noqa
import app.core.database as dbmod
from app.models import Base, Company, CompanyModule
from app.services.seed import run_seed
from app.main import app
from fastapi.testclient import TestClient
engine = create_engine("sqlite+pysqlite:///" + DB)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); dbmod.SessionLocal = SL
print("company_modules before:", db.scalars(select(CompanyModule)).all())
cl = TestClient(app)
t0 = time.time()
r = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"})
tok = r.json()["access_token"]
print("login", r.status_code, f"{time.time()-t0:.2f}s")
H = {"Authorization": "Bearer " + tok}
print("business-type:", cl.get("/api/v1/modules/business-type", headers=H).json())
print("cars state:", cl.get("/api/v1/modules/cars/state", headers=H).json())
print("profile nav:", len(cl.get("/api/v1/modules/profile", headers=H).json().get("nav", [])), "screens")
db2 = SL()
print("company_modules after:", [(m.module_key, m.enabled) for m in db2.scalars(select(CompanyModule)).all()])
t1 = time.time(); v = cl.get("/api/v1/cars/vehicles", headers=H, params={"limit": 50}); print("cars/vehicles", v.status_code, f"{time.time()-t1:.2f}s")
t2 = time.time(); b = cl.get("/api/v1/modules/bundle", headers=H) if True else None; print("bundle", getattr(b, "status_code", "-"), f"{time.time()-t2:.2f}s")
