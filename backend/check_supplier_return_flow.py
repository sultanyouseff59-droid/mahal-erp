"""دورة مرتجع المورد كاملة من الشاشة: مورد ← أمر شراء ← كمية مرتجعة ← حفظ ← مخزون ورصيد وقيد.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_supplier_return_flow.py

الباج اللي التستر لقطه: تاب «مرتجعات الموردين» كان بيقول «مفيش» ومفيش شاشة إنشاء ولا بند في
القايمة الجانبية، فالمرتجع ماكانش ليه طريق من الشاشة خالص. الاختبار ده بيمشي نفس النداءات اللي
الشاشة بتعملها (نفس المسارات ونفس الترتيب) وبيقيس المخزون ورصيد المورد والقيد بعدها.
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

path = os.path.join(tempfile.mkdtemp(prefix="suppret-"), "t.db")
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}
results = []


def q(sql, **p):
    with engine.connect() as cn:
        return float(cn.execute(text(sql), p).scalar() or 0)


def ok(name, cond, detail):
    results.append(bool(cond))
    print(("PASS  " if cond else "FAIL  ") + name + " — " + detail)


def need(name, cond, detail):
    ok(name, cond, detail)
    if not cond:
        print("النتيجة: وقفت — الأساس اللي بعده مش موجود")
        sys.exit(1)


# ---------- أساس: مورد + صنف + أمر شراء (استلام) ----------
sup = cl.post("/api/v1/suppliers", json={"name": "مورد الاختبار", "phone": "01000000001"}, headers=H)
need("١) المورد اتضاف", sup.status_code < 400, f"HTTP {sup.status_code} {sup.text[:120]}")
sup_id = sup.json()["id"]

wh = cl.get("/api/v1/warehouses", headers=H)
wh_id = wh.json()[0]["id"] if wh.status_code == 200 and wh.json() else 1
brl = cl.get("/api/v1/organization/brands", headers=H)
brand_id = brl.json()[0]["id"] if brl.status_code == 200 and brl.json() else None
if brand_id is None:
    br = cl.post("/api/v1/organization/brands", json={"code": "TST", "name": "ماركة الاختبار"}, headers=H)
    brand_id = br.json().get("id") if br.status_code < 400 else None
need("٢) فيه ماركة نستخدمها", bool(brand_id), f"brand_id={brand_id} · HTTP {brl.status_code}")
prod = cl.post("/api/v1/products", json={"brand_id": brand_id, "name": "صنف مرتجع"}, headers=H)
need("٢) الصنف اتضاف", prod.status_code < 400, f"HTTP {prod.status_code} {prod.text[:120]}")
_p = prod.json()
_vr = cl.post(f"/api/v1/products/{_p['id']}/variants", json={"size_name": "-", "color_name": "-"}, headers=H)
var_id = _vr.json().get("id") if _vr.status_code < 400 else None
if var_id is None:
    _vl = cl.get(f"/api/v1/products/{_p['id']}/variants", headers=H)
    var_id = (_vl.json() or [{}])[0].get("id") if _vl.status_code == 200 else None
need("٢) الصنف ليه متغير", bool(var_id), f"variant_id={var_id}")

buy = cl.post("/api/v1/purchases/invoices", headers=H, json={
    "supplier_id": sup_id, "warehouse_id": wh_id, "payments": [],
    "lines": [{"variant_id": var_id, "qty": 10, "unit_cost": 500}]})
need("٣) أمر شراء ١٠ وحدات اتسجل", buy.status_code < 400, f"HTTP {buy.status_code} {buy.text[:160]}")
inv = buy.json()
inv_id = inv["id"]
inv_number = inv["number"]
stock_after_buy = q("select coalesce(sum(on_hand),0) from stock_balances where variant_id=:v", v=var_id)
sup_after_buy = q("select coalesce(sum(l.credit-l.debit),0) from journal_lines l join accounts a on a.id=l.account_id where a.code='2000' and l.supplier_id=:s", s=sup_id)
need("٣) المخزون ١٠ ورصيد المورد ٥٠٠٠", stock_after_buy == 10 and abs(sup_after_buy - 5000) < 0.01,
     f"stock={stock_after_buy} supplier_balance={sup_after_buy}")

# ---------- نفس اللي الشاشة بتعمله ----------
sups = cl.get("/api/v1/suppliers", headers=H)
need("٤) الشاشة بتقرا الموردين", sups.status_code == 200 and any(s["id"] == sup_id for s in sups.json()),
     f"HTTP {sups.status_code} · عدد={len(sups.json() if sups.status_code == 200 else [])}")

invs = cl.get("/api/v1/purchases/invoices?limit=500", headers=H)
mine = [i for i in invs.json() if i.get("supplier_id") == sup_id] if invs.status_code == 200 else []
need("٥) أوامر الشراء بتاعة المورد ظاهرة في الشاشة", len(mine) == 1, f"عدد={len(mine)}")

detail = cl.get(f"/api/v1/purchases/invoices/{inv_id}", headers=H)
line = (detail.json().get("lines") or [{}])[0]
need("٦) تفاصيل الأمر فيها المستلم والتكلفة", float(line.get("qty") or 0) == 10 and float(line.get("unit_cost") or 0) == 500,
     f"qty={line.get('qty')} cost={line.get('unit_cost')}")

prior = cl.get(f"/api/v1/purchases/invoices/{inv_id}/returns", headers=H)
need("٦) المرتجعات السابقة للأمر بتقرا (صفر)", prior.status_code == 200 and prior.json() == [], f"HTTP {prior.status_code} {prior.text[:80]}")

# كمية أكبر من المتاح لازم تترفض — الشاشة بتمنعها، والسيرفر بيمنعها كمان
over = cl.post(f"/api/v1/purchases/invoices/{inv_id}/returns", headers=H,
               json={"lines": [{"invoice_line_id": line["id"], "qty": 11}]})
need("٧) كمية أكبر من المستلم مرفوضة", over.status_code == 409, f"HTTP {over.status_code} {over.text[:120]}")

ret = cl.post(f"/api/v1/purchases/invoices/{inv_id}/returns", headers=H,
              json={"lines": [{"invoice_line_id": line["id"], "qty": 4}]})
need("٨) مرتجع ٤ وحدات اتحفظ", ret.status_code < 400, f"HTTP {ret.status_code} {ret.text[:160]}")
ret = ret.json()
need("٨) رقم المستند PRT ورقم الفاتورة جواه", str(ret["number"]).startswith("PRT-") and ret["invoice_id"] == inv_id,
     f"number={ret['number']}")

stock_after = q("select coalesce(sum(on_hand),0) from stock_balances where variant_id=:v", v=var_id)
need("٩) المخزون نقص ٤ (١٠ ← ٦)", stock_after == 6, f"stock={stock_after}")

sup_after = q("select coalesce(sum(l.credit-l.debit),0) from journal_lines l join accounts a on a.id=l.account_id where a.code='2000' and l.supplier_id=:s", s=sup_id)
need("١٠) رصيد المورد نقص ٢٠٠٠ (٥٠٠٠ ← ٣٠٠٠)", abs(sup_after - 3000) < 0.01, f"supplier_balance={sup_after}")

je = cl.get("/api/v1/accounting/journal?limit=200", headers=H)
rows = je.json() if je.status_code == 200 else []
rows = rows.get("entries", rows) if isinstance(rows, dict) else rows
mine_je = [e for e in rows if e.get("source_type") == "purchase_return"]
need("١١) القيد اترحّل على المستند", len(mine_je) == 1, f"عدد القيود={len(mine_je)}")
if mine_je:
    dr = sum(float(l.get("debit") or 0) for l in mine_je[0].get("lines", []))
    cr = sum(float(l.get("credit") or 0) for l in mine_je[0].get("lines", []))
    need("١١) القيد متوازن وبقيمة ٢٠٠٠", abs(dr - cr) < 0.01 and abs(dr - 2000) < 0.01, f"debit={dr} credit={cr}")

# ---------- تاب «مرتجعات الموردين» ----------
lst = cl.get("/api/v1/purchases/returns", headers=H)
need("١٢) قايمة المرتجعات فيها المستند", lst.status_code == 200 and any(r["number"] == ret["number"] for r in lst.json()["returns"]),
     f"HTTP {lst.status_code} · عدد={lst.json().get('count') if lst.status_code == 200 else '-'}")
if lst.status_code == 200:
    row = [r for r in lst.json()["returns"] if r["number"] == ret["number"]][0]
    need("١٢) السطر فيه المورد وأمر الشراء والقيمة والحالة",
         row["supplier_name"] == "مورد الاختبار" and row["invoice_number"] == inv_number
         and abs(row["total"] - 2000) < 0.01 and row["status_ar"] == "مرحّل",
         f"{row['supplier_name']} · {row['invoice_number']} · {row['total']} · {row['status_ar']}")

tab = cl.get("/api/v1/cars/refunds/supplier-returns", headers=H)
need("١٣) تاب موديول رد الأموال بيعرض نفس المستند",
     tab.status_code == 200 and any(r["number"] == ret["number"] and r.get("status_ar") == "مرحّل" for r in tab.json()["returns"]),
     f"HTTP {tab.status_code} · عدد={tab.json().get('count') if tab.status_code == 200 else '-'}")

# المتاح بعد المرتجع = ٦، ومرتجع تاني بـ٧ مرفوض
again = cl.post(f"/api/v1/purchases/invoices/{inv_id}/returns", headers=H,
                json={"lines": [{"invoice_line_id": line["id"], "qty": 7}]})
need("١٤) المتاح بعد المرتجع ٦ — طلب ٧ مرفوض", again.status_code == 409, f"HTTP {again.status_code} {again.text[:120]}")

print("النتيجة: " + ("كله سليم" if all(results) else f"{results.count(False)} فشل"))
sys.exit(0 if all(results) else 1)
