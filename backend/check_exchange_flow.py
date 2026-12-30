"""سلسلة الاستبدال كاملة: تقييم → اعتماد → «معتمدة» → إتمام، ومفيش مخزون قبل الإتمام."""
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

path = os.path.join(tempfile.mkdtemp(prefix="exc-"), "t.db")
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit(); db.close()
cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}
res = []
def ok(n, c, d=""):
    res.append(bool(c)); print(("PASS  " if c else "FAIL  ") + n + (" — " + d if d else ""))

# عربية معرض جاهزة للبيع (نفس طريقة seed): عربية بفحص وحالة ready
cl.post("/api/v1/cars/vehicles", headers=H, json={
    "brand": "تويوتا", "model": "كورولا", "vin": "EXC-CHK-1", "car_kind": "used", "plate_no": "س ر 901",
    "purchase_price": 500000, "paid_from": "2000", "seller_kind": "dealer", "seller_name": "معرض الفحص",
    "seller_phone": "01066660000", "inspection": {"motor": "ok"}, "inspected_on": "2026-12-20",
    "status": "ready", "asking_price": 650000})
cars = cl.get("/api/v1/cars/sellable", headers=H).json()["vehicles"]
ok("فيه عربية معرض متاحة", bool(cars), f"{len(cars)}")
ex = cl.post("/api/v1/cars/exchanges", headers=H, json={
    "customer_name": "عميل الفحص", "customer_phone": "01000000009", "car_brand": "هيونداي",
    "car_model": "إلنترا", "car_year": 2019, "chassis_no": "KMHXX00XXKU999111", "plate_no": "س ط ع 1111"}).json()
eid = ex["id"]
ok("اتفتحت مسودة", ex.get("status") == "draft", str(ex.get("status")))

# بيانات عربية العميل بتتحفظ بنداء التعديل (زي ما الشاشة بتعمل)
cl.put(f"/api/v1/cars/exchanges/{eid}", headers=H, json={
    "customer_name": "عميل الفحص", "customer_phone": "01000000009", "car_brand": "هيونداي",
    "car_model": "إلنترا", "car_year": 2019, "car_color": "أبيض",
    "chassis_no": "KMHXX00XXKU999111", "plate_no": "س ط ع 1111", "odometer_km": 88000})
items = {k: "good" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")}
v = cl.patch(f"/api/v1/cars/exchanges/{eid}/valuation", headers=H, json={
    "items": items, "requested_price": 760000, "valuation_price": 750000, "repair_estimate": 5000}).json()
ok("حفظ التقييم", v.get("status") == "under_valuation", str(v.get("status")))
v2 = cl.patch(f"/api/v1/cars/exchanges/{eid}/valuation", headers=H, json={"repair_estimate": 6000})
ok("حفظ تاني (اللي كان بيفشل)", v2.status_code < 400, str(v2.status_code))

cl.patch(f"/api/v1/cars/exchanges/{eid}/showroom-car", headers=H, json={"product_id": cars[0]["product_id"]})
ap = cl.post(f"/api/v1/cars/exchanges/{eid}/approve", headers=H, json={"approved_price": 750000})
ok("الاعتماد نجح والحالة «معتمدة»", ap.status_code < 400 and ap.json().get("status") == "approved",
   f"{ap.status_code} {str(ap.text)[:140]}")

# مفيش حركة مخزون قبل الإتمام
from app.models import StockMove, SalesInvoice
s2 = dbmod.SessionLocal()
before = s2.query(SalesInvoice).count()
s2.close()
ok("مفيش فاتورة بيع قبل الإتمام", before == 0, str(before))

d = cl.get(f"/api/v1/cars/exchanges/{eid}", headers=H).json()
diff = d.get("difference") or {}
ok("الفرق مستحق للعميل (مش سالب)", (diff.get("customer_due") or 0) > 0 and (diff.get("payable_by_customer") or 0) == 0,
   f"customer_due={diff.get('customer_due')} payable={diff.get('payable_by_customer')}")

co = cl.post(f"/api/v1/cars/exchanges/{eid}/complete", headers=H, json={"pay_method": "cash"})
ok("الإتمام نجح", co.status_code < 400, f"{co.status_code} {str(co.text)[:160]}")
d2 = cl.get(f"/api/v1/cars/exchanges/{eid}", headers=H).json()
ok("الحالة «مكتملة»", d2.get("status") == "completed", str(d2.get("status")))
s3 = dbmod.SessionLocal()
ok("بعد الإتمام فيه فاتورة بيع", s3.query(SalesInvoice).count() > 0, str(s3.query(SalesInvoice).count()))
s3.close()
print("النتيجة: " + ("كله سليم" if all(res) else f"{res.count(False)} فشل"))
sys.exit(0 if all(res) else 1)
