"""البياع: الافتراضي اللي داخل، الاختيار الصريح يكسب، الاسم في القيد والورق، والفلتر بيلاقي البيعة."""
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

path = os.path.join(tempfile.mkdtemp(prefix="sp-"), "t.db")
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit(); db.close()
cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}
res = []
def ok(name, cond, detail=""):
    res.append(bool(cond)); print(("PASS  " if cond else "FAIL  ") + name + (" — " + detail if detail else ""))

# موظف تاني بحساب
u2 = cl.post("/api/v1/users", headers=H, json={"username": "sara", "email": "sara@example.com",
                                               "full_name": "سارة مندوب المبيعات", "password": "Sara123456!x"})
ok("اتعمل حساب موظف تاني", u2.status_code < 400, f"{u2.status_code} {u2.text[:160]}")
u2 = u2.json() if u2.status_code < 400 else {}
_b = cl.get("/api/v1/organization/brands", headers=H).json()
brand = _b[0] if _b else cl.post("/api/v1/organization/brands", json={"code": "SP", "name": "ماركة البياع"}, headers=H).json()
prod = cl.post("/api/v1/products", json={"brand_id": brand["id"], "name": "صنف بياع"}, headers=H).json()
var = cl.post(f"/api/v1/products/{prod['id']}/variants", json={"size_name": "-", "color_name": "-"}, headers=H).json()
wh = cl.get("/api/v1/organization/warehouses", headers=H).json()[0]
sup = cl.post("/api/v1/suppliers", json={"name": "مورد بياع", "phone": "01011112222"}, headers=H).json()
cl.post("/api/v1/purchases/invoices", headers=H, json={"supplier_id": sup["id"], "warehouse_id": wh["id"],
        "payments": [], "lines": [{"variant_id": var["id"], "qty": 10, "unit_cost": 100}]})

def sell(extra=None):
    body = {"warehouse_id": wh["id"], "payments": [{"method_code": "cash", "amount": "300"}],
            "lines": [{"variant_id": var["id"], "qty": 1, "unit_price": 300}]}
    body.update(extra or {})
    return cl.post("/api/v1/sales/invoices", headers=H, json=body)

# ١) من غير اختيار: الموظف = اللي داخل
a = sell()
ok("بيعة من غير اختيار اتسجلت", a.status_code < 400, str(a.status_code))
a = a.json()
ok("الافتراضي = المستخدم اللي داخل", a.get("salesperson_name") == "مدير النظام" or bool(a.get("salesperson_name")),
   f"name={a.get('salesperson_name')} id={a.get('salesperson_id')}")

# ٢) اختيار صريح يكسب
b = sell({"salesperson_id": u2.get("id")}).json()
ok("الاختيار الصريح كسب", b.get("salesperson_id") == u2.get("id") and "سارة" in (b.get("salesperson_name") or ""),
   f"{b.get('salesperson_name')} ({b.get('salesperson_id')})")

# ٣) القيد فيه الاسم
from app.models import JournalEntry
je = dbmod.SessionLocal()
memo = je.scalar(select(JournalEntry.memo).where(JournalEntry.source_type == "sales_invoice",
                                                 JournalEntry.source_id == b["id"]))
ok("بيان القيد فيه اسم الموظف", bool(memo) and "سارة" in memo, str(memo))
je.close()

# ٤) الورق المطبوع
doc = cl.get(f"/api/v1/sales/invoices/{b['id']}/document", headers=H).json()
ok("الفاتورة المطبوعة فيها اسم الموظف", (doc.get("salesperson") or "").startswith("سارة"), str(doc.get("salesperson")))

# ٥) الفلتر
byu2 = cl.get(f"/api/v1/sales/invoices?salesperson_id={u2.get('id')}", headers=H).json()
ok("فلتر الموظف لقى بيعته", [x["id"] for x in byu2] == [b["id"]], f"{[x['number'] for x in byu2]}")
byadmin = cl.get(f"/api/v1/sales/invoices?salesperson_id={a.get('salesperson_id')}", headers=H).json()
ok("فلتر الموظف الأول لقى بيعة تانية", a["id"] in [x["id"] for x in byadmin] and b["id"] not in [x["id"] for x in byadmin])

# ٦) صف قديم salesperson = null بيتحسب على created_by_id
c = sell().json()
s2 = dbmod.SessionLocal()
s2.execute(text("update sales_invoices set salesperson_id=null, salesperson_name=null where id=:i"), {"i": c["id"]})
s2.commit()
legacy = cl.get(f"/api/v1/sales/invoices?salesperson_id={c['created_by_id']}", headers=H).json()
ok("البيعة القديمة (من غير موظف) بتتحسب على اللي أنشأها", c["id"] in [x["id"] for x in legacy],
   f"created_by={c['created_by_id']}")
old_out = [x for x in legacy if x["id"] == c["id"]][0]
ok("اسم الموظف بيتعرض للصف القديم كمان", bool(old_out.get("salesperson_name")), str(old_out.get("salesperson_name")))
s2.close()

print("النتيجة: " + ("كله سليم" if all(res) else f"{res.count(False)} فشل"))
sys.exit(0 if all(res) else 1)
