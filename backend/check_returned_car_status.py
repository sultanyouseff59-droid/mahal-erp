"""العربية اللي رجعت للمورد: تخرج من البيع والقوايم والتقارير، وترجع لو المرتجع اترجّع.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_returned_car_status.py

الباج اللي التستر لقطه: بعد مرتجع مورد مُرحّل، الكمية على الرف بقت صفر والعربية لسه «جاهزة
للبيع» وبتظهر في شاشة بيع عربية وقايمة العربيات، ومركز التقارير كان بيعدّها في العدد وفي رأس
المال. الاختبار بيمشي الدورة من الشاشات ويقيس كل مسار.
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

path = os.path.join(tempfile.mkdtemp(prefix="retcar-"), "t.db")
engine = create_engine("sqlite+pysqlite:///" + path)
Base.metadata.create_all(engine)
SL = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
db = SL(); run_seed(db); company = db.scalar(select(Company)); dbmod.SessionLocal = SL
db.add(CompanyModule(company_id=company.id, module_key="cars", enabled=True)); db.commit(); db.close()

cl = TestClient(app)
tok = cl.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()["access_token"]
H = {"Authorization": "Bearer " + tok}
results = []


def q(sql, **p):
    with engine.connect() as cn:
        return float(cn.execute(text(sql), p).scalar() or 0)


def qs(sql, **p):
    with engine.connect() as cn:
        v = cn.execute(text(sql), p).scalar()
        return None if v is None else str(v)


def ok(name, cond, detail):
    results.append(bool(cond))
    print(("PASS  " if cond else "FAIL  ") + name + " — " + detail)


def need(name, cond, detail):
    ok(name, cond, detail)
    if not cond:
        print("النتيجة: وقفت")
        sys.exit(1)


SUP = "معرض الوفاء للسيارات"
sup = cl.post("/api/v1/suppliers", json={"name": SUP, "phone": "01055556666"}, headers=H)
need("١) المورد اتضاف", sup.status_code < 400, f"HTTP {sup.status_code}")
sup_id = sup.json()["id"]

car = cl.post("/api/v1/cars/vehicles", headers=H, json={
    "brand": "تويوتا", "model": "كورولا مرتجع", "vin": "RET-388-1", "car_kind": "used",
    "plate_no": "ر ج ع 388", "purchase_price": 500000, "paid_from": "2000",
    "seller_kind": "dealer", "seller_name": SUP, "seller_phone": "01055556666",
    "inspection": {"motor": "ok"}, "inspected_on": "2026-12-20", "status": "ready"})
need("٢) العربية اتشرت", car.status_code < 400, f"HTTP {car.status_code} {car.text[:140]}")
pid = car.json()["product_id"]

_inv = [i for i in cl.get("/api/v1/purchases/invoices?limit=200", headers=H).json() if i.get("supplier_id") == sup_id]
need("٣) مستند الشراء موجود", len(_inv) == 1, f"عدد={len(_inv)}")
inv = _inv[0]
line = inv["lines"][0]

_before = cl.get("/api/v1/cars/vehicles", headers=H).json()["vehicles"]
need("٣) العربية ظاهرة في القايمة قبل المرتجع", any(v["product_id"] == pid for v in _before), f"عدد={len(_before)}")
_center0 = cl.get("/api/v1/reports/center", headers=H).json()["overview"]
need("٣) مركز التقارير: عربية واحدة في المخزون ورأس مال 500,000",
     float(_center0["cars_in_stock"]["value"] or 0) == 1 and abs(float(_center0["capital_in_stock"]["value"] or 0) - 500000) < 0.01,
     f"عدد={_center0['cars_in_stock']['value']} رأس المال={_center0['capital_in_stock']['value']}")

ret = cl.post(f"/api/v1/purchases/invoices/{inv['id']}/returns", headers=H,
              json={"lines": [{"invoice_line_id": line["id"], "qty": 1}]})
need("٤) مرتجع المورد اتحفظ", ret.status_code < 400, f"HTTP {ret.status_code} {ret.text[:140]}")

_st = qs("select status from car_details where product_id=:p", p=pid)
ok("٥) حالة العربية بقت «مرتجعة للمورد»", _st == "returned_supplier", f"status={_st}")
ok("٥) الكمية على الرف صفر", abs(q("select coalesce(sum(on_hand),0) from stock_balances where variant_id=:v",
                                 v=line["variant_id"])) < 0.01, f"on_hand={q('select coalesce(sum(on_hand),0) from stock_balances where variant_id=:v', v=line['variant_id'])}")

_after = cl.get("/api/v1/cars/vehicles", headers=H).json()["vehicles"]
ok("٦) خرجت من قايمة العربيات", not any(v["product_id"] == pid for v in _after), f"عدد={len(_after)}")

_sell = cl.get("/api/v1/cars/deals/sellable", headers=H)
_sell = _sell.json() if _sell.status_code == 200 else {}
_rows = _sell.get("cars", _sell) if isinstance(_sell, dict) else _sell
ok("٦) خرجت من شاشة بيع عربية", not any(r.get("product_id") == pid for r in _rows), f"عدد={len(_rows)}")

_res = cl.post(f"/api/v1/cars/vehicles/{pid}/reserve", headers=H,
               json={"customer_name": "عميل حجز", "amount": 50000})
ok("٦) الحجز عليها مرفوض", _res.status_code >= 400, f"HTTP {_res.status_code} {_res.text[:120]}")

_center = cl.get("/api/v1/reports/center", headers=H).json()["overview"]
ok("٧) مركز التقارير: العدد صفر", float(_center["cars_in_stock"]["value"] or 0) == 0, f"عدد={_center['cars_in_stock']['value']}")
ok("٧) مركز التقارير: رأس المال صفر (صافي 1300)",
   abs(float(_center["capital_in_stock"]["value"] or 0)) < 0.01, f"رأس المال={_center['capital_in_stock']['value']}")
_1300 = q("select coalesce(sum(l.debit-l.credit),0) from journal_lines l join accounts a on a.id=l.account_id where a.code='1300'")
ok("٧) الكارت = صافي 1300 في الدفاتر", abs(float(_center["capital_in_stock"]["value"] or 0) - _1300) < 0.01,
   f"كارت={_center['capital_in_stock']['value']} دفتر={_1300}")

# بطاقة المورد: المشتريات من المستند (الكاش والآجل)
_card = [s for s in cl.get("/api/v1/suppliers", headers=H).json() if s["id"] == sup_id]
_card = _card[0] if _card else {}
ok("٨) بطاقة المورد: مشتريات 500,000 وعدد 1",
   abs(float(_card.get("purchases_total") or 0) - 500000) < 0.01 and int(_card.get("purchases_count") or 0) == 1,
   f"total={_card.get('purchases_total')} count={_card.get('purchases_count')}")

# ---------- رجوع المرتجع (rollback): الكمية ترجع والحالة ترجع زي ما كانت
with engine.begin() as cn:
    cn.execute(text("delete from purchase_return_lines"))
    cn.execute(text("delete from purchase_returns"))
    cn.execute(text("delete from journal_entries where source_type='purchase_return'"))
    cn.execute(text("update stock_balances set on_hand=1 where variant_id=:v"), {"v": line["variant_id"]})
_back = cl.get("/api/v1/cars/vehicles", headers=H).json()["vehicles"]
_st2 = qs("select status from car_details where product_id=:p", p=pid)
ok("٩) المرتجع اترجّع: الحالة رجعت «جاهزة للبيع»", _st2 == "ready", f"status={_st2}")
ok("٩) رجعت تظهر في قايمة العربيات", any(v["product_id"] == pid for v in _back), f"عدد={len(_back)}")

print("النتيجة: " + ("كله سليم" if all(results) else f"{results.count(False)} فشل"))
sys.exit(0 if all(results) else 1)
