#!/usr/bin/env python3
"""اختبار انحدار لمسارات العربيات — بيتشغّل بعد أي إصلاح عشان نعرف إنه ما كسرش حاجة.

بيشتغل على قاعدة تجريبية جديدة كل مرة (في /tmp) ومش بيلمس قاعدة المعرض.
لو DATABASE_URL متظبط على حاجة تانية، بيرفض يشتغل.

طريقة التشغيل من فولدر backend:
    PYTHONPATH=. python3 regression_car_flows.py

بيغطي: استلام دفعة · الجرد · التقسيط (وتحصيل الزيادة) · البيع بجزء كاش والباقي آجل ·
الاسترجاع · عمولات السماسرة · منع بيع عربية مش متاحة · وتطابق أرقام المورد في التلات شاشات.
"""
import os
import sys
import tempfile

existing = os.environ.get("DATABASE_URL", "")
if existing and "sqlite+pysqlite:////tmp" not in existing:
    print("مرفوض: DATABASE_URL مش قاعدة تجريبية في /tmp — السكربت مش بيلمس قاعدة المعرض.")
    sys.exit(2)

DB = os.path.join(tempfile.gettempdir(), "regress_cars.db")
if os.path.exists(DB):
    os.remove(DB)
os.environ["DATABASE_URL"] = f"sqlite+pysqlite:///{DB}"
sys.path.insert(0, os.getcwd())

from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.core.database import engine  # noqa: E402
from app.models import Base  # noqa: E402
from app.services.seed import run_seed  # noqa: E402

Base.metadata.create_all(engine)
S = sessionmaker(bind=engine, autoflush=True, expire_on_commit=False)
with S() as db:
    run_seed(db)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

c = TestClient(app)
tok = c.post("/api/v1/auth/login", data={"username": "admin", "password": "ChangeMe123!"}).json()
H = {"Authorization": "Bearer " + tok["access_token"]}
c.post("/api/v1/modules/business-type", headers=H, json={"key": "cars"})

CASH = "1000"
PRICE = 450000
SELLER = "مورد الانحدار"
results = []


def money(x):
    return f"{float(x):,.2f}"


def ok(name, cond, detail):
    results.append((name, bool(cond), detail))
    print(("PASS  " if cond else "FAIL  ") + name + " — " + detail)


def cash():
    for a in c.get("/api/v1/treasury/accounts", headers=H).json()["accounts"]:
        if a["code"] == CASH:
            return float(a["balance"])
    return 0.0


def supplier_id(name):
    for s in c.get("/api/v1/suppliers", headers=H).json():
        if s.get("name") == name:
            return s["id"]
    return None


def supplier_numbers(name):
    row = next((s for s in c.get("/api/v1/suppliers", headers=H).json() if s.get("name") == name), None)
    if row is None:
        return None
    sid = row["id"]
    st = c.get(f"/api/v1/statements/party/supplier/{sid}", headers=H).json()
    credit = c.get("/api/v1/credit/purchases", headers=H).json()
    mine = [r for r in credit if str(r.get("party_name") or "") == name]
    return {
        "list": float(row.get("balance") or 0),
        "statement": float((st.get("totals") or {}).get("balance") or 0),
        "credit_rows": len(mine),
        "credit_total": sum(float(r.get("remaining") or 0) for r in mine),
    }


print("=" * 66)
print("١) استلام دفعة (عربيتين) — الخزينة ما تتلمسش، والآجل على المورد")
print("=" * 66)
sup = c.post("/api/v1/suppliers", headers=H, json={"name": SELLER, "phone": "0100"}).json()["id"]
before = cash()
r = c.post("/api/v1/cars/batches", headers=H, json={
    "kind": "new", "supplier_id": sup, "total_cost": 2 * PRICE,
    "rows": [{"brand": "كيا", "model": "سيراتو", "model_year": 2026, "color": "ابيض",
              "chassis_no": "REG-1", "engine_no": "RGE-1", "unit_price": PRICE},
             {"brand": "كيا", "model": "سيراتو", "model_year": 2026, "color": "اسود",
              "chassis_no": "REG-2", "engine_no": "RGE-2", "unit_price": PRICE}]})
after = cash()
j = r.json() if r.status_code < 400 else {}
ok("دفعة عربيتين", r.status_code == 201 and j.get("cars_count") == 2,
   f"{r.status_code} · {j.get('number')} · عربيات {j.get('cars_count')} · أمر شراء {(j.get('purchase_order') or {}).get('number')}")
ok("الخزينة ما اتلمستش", abs(after - before) < 0.01, f"{money(before)} → {money(after)}")
dup = c.post("/api/v1/cars/batches", headers=H, json={
    "kind": "new", "supplier_id": sup, "total_cost": 1,
    "rows": [{"brand": "كيا", "model": "سيراتو", "chassis_no": "REG-1", "engine_no": "X"}]})
ok("تكرار الشاسيه ممنوع", dup.status_code == 409, f"{dup.status_code}")

print()
print("=" * 66)
print("٢) أرقام المورد في التلات شاشات (بعد شراء آجل)")
print("=" * 66)
EXPECTED = 2 * PRICE
nums = supplier_numbers(SELLER)
print(f"  المتوقع على المورد: {money(EXPECTED)}")
print(f"  قايمة الموردين: {money(nums['list'])} · الكشف: {money(nums['statement'])} · "
      f"الآجل: {nums['credit_rows']} صف / {money(nums['credit_total'])}")
ok("المورد شايف قيمة الدفعة", abs(nums["list"] - EXPECTED) < 1,
   f"قايمة الموردين {money(nums['list'])} والمتوقع {money(EXPECTED)}")
ok("كشف الحساب شايفها", abs(nums["statement"] - EXPECTED) < 1,
   f"الكشف {money(nums['statement'])} والمتوقع {money(EXPECTED)}")
ok("شاشة الآجل شايفاها", abs(nums["credit_total"] - EXPECTED) < 1,
   f"الآجل {money(nums['credit_total'])} والمتوقع {money(EXPECTED)}")

print()
print("=" * 66)
print("٣) الجرد: فتح → مسح → إغلاق")
print("=" * 66)
st = c.post("/api/v1/cars/stocktake/open", headers=H).json()
sid = st["id"]
scan = c.post(f"/api/v1/cars/stocktake/{sid}/scan", headers=H, json={"code": "REG-1"})
closed = c.post(f"/api/v1/cars/stocktake/{sid}/close", headers=H, json={"confirm": True}).json()
ok("الجرد", scan.status_code == 200 and closed.get("counted") == 1,
   f"مسح {scan.status_code} · counted {closed.get('counted')} من {closed.get('total')} · عجز {closed.get('shortage_value')}")

print()
print("=" * 66)
print("٤) التقسيط: خطة + تحصيل + زيادة")
print("=" * 66)
cars = c.get("/api/v1/cars/vehicles", headers=H).json()["vehicles"]
pid = [v["product_id"] for v in cars if v.get("status") in ("ready", "available")][0]
plan = c.post(f"/api/v1/cars/vehicles/{pid}/installments", headers=H, json={
    "customer_name": "عميل الانحدار", "total": PRICE, "down_payment": 50000,
    "months": 12, "starts_on": "2027-01-27"})
ok("خطة تقسيط", plan.status_code == 200 and plan.json().get("parts") == 12,
   f"{plan.status_code} · أقساط {plan.json().get('parts')} · إجمالي {money(plan.json().get('total_payable', 0))}")
pl = c.get(f"/api/v1/cars/vehicles/{pid}/installments", headers=H).json()
parts = pl.get("parts") or []
first = parts[0]["amount"] if parts else 0
before = cash()
pay = c.post(f"/api/v1/cars/installments/{parts[0]['id']}/pay", headers=H,
             json={"amount": first}) if parts else None
after = cash()
ok("تحصيل قسط", pay is not None and pay.status_code == 200 and abs(after - before - first) < 1,
   f"{pay.status_code if pay else '-'} · الخزينة {money(before)} → {money(after)} · القسط {money(first)}")
over = c.post(f"/api/v1/cars/installments/{parts[1]['id']}/pay", headers=H,
              json={"amount": first + 1000}) if len(parts) > 1 else None
ok("الزيادة بتتحفظ", over is not None and over.status_code == 200 and float(over.json().get("prepaid") or 0) > 0,
   f"{over.status_code if over else '-'} · مقدمًا {money((over.json().get('prepaid') if over else 0) or 0)}")

print()
print("=" * 66)
print("٥) بيع بجزء كاش والباقي آجل")
print("=" * 66)
sell = c.post(f"/api/v1/cars/vehicles/{pid}/sell", headers=H, json={
    "sale_price": 500000, "method_code": "cash", "customer_name": "عميل بيع الانحدار",
    "customer_phone": "0100111", "payments": [{"method_code": "cash", "amount": 100000}],
    "rest_on_credit": True})
sj = sell.json() if sell.status_code < 400 else {}
ok("بيع بالآجل", sell.status_code == 201 and abs(float(sj.get("cash_received") or 0) - 100000) < 1,
   f"{sell.status_code} · {sj.get('number')} · كاش {money(sj.get('cash_received') or 0)} · ربح {money(sj.get('profit') or 0)}")
credit = [r for r in c.get("/api/v1/credit/sales", headers=H).json()
          if str(r.get("party_name") or "") == "عميل بيع الانحدار"]
ok("الآجل على العميل", bool(credit) and abs(float(credit[0]["remaining"]) - 400000) < 1,
   f"{money(credit[0]['remaining']) if credit else 'مفيش صف'}")

print()
print("=" * 66)
print("٦) منع بيع عربية مش متاحة")
print("=" * 66)
again = c.post(f"/api/v1/cars/vehicles/{pid}/sell", headers=H,
               json={"sale_price": 500000, "method_code": "cash", "customer_name": "تاني"})
ok("المتباعة مش بتتباع تاني", again.status_code >= 400, f"{again.status_code}")

print()
print("=" * 66)
print("٧) عمولة سمسار + استرجاع")
print("=" * 66)
broker = c.post("/api/v1/cars/brokers", headers=H, json={"name": "سمسار الانحدار", "phone": "0122"}).json()
cars = c.get("/api/v1/cars/vehicles", headers=H).json()["vehicles"]
free = [v["product_id"] for v in cars if v.get("status") in ("ready", "available")]
deal = c.post("/api/v1/cars/deals", headers=H, json={
    "product_id": free[0], "customer_name": "عميل صفقة الانحدار", "customer_phone": "0105",
    "broker_id": broker["id"], "broker_commission": 5000, "asking_price": 520000,
    "agreed_price": 500000, "payments": [{"method_code": "cash", "amount": 500000}]})
dj = deal.json() if deal.status_code < 400 else {}
did = dj.get("id")
ok("صفقة بسمسار", deal.status_code == 201, f"{deal.status_code} · صفقة {did}")
if did:
    inv = c.post(f"/api/v1/cars/deals/{did}/invoice", headers=H, json={})
    com = c.get("/api/v1/commissions", headers=H).json()
    mine = [r for r in com.get("rows") or [] if r.get("deal_id") == did]
    ok("العمولة اتحسبت", inv.status_code == 200 and bool(mine),
       f"فاتورة {inv.status_code} · عمولة {money(mine[0]['due']) if mine else 'مفيش'}")
    accs = c.get("/api/v1/treasury/accounts", headers=H).json()["accounts"]
    acc_id = next(a["id"] for a in accs if a["code"] == CASH)
    if mine:
        payc = c.post("/api/v1/commissions/pay", headers=H,
                      json={"broker_id": broker["id"], "amount": 5000, "account_id": acc_id})
        ok("دفع العمولة", payc.status_code == 201, f"{payc.status_code}")
    before = cash()
    bb = c.post(f"/api/v1/cars/deals/{did}/buyback", headers=H,
                json={"price": 150000, "account_id": acc_id})
    after = cash()
    ok("استرجاع", bb.status_code == 201 and abs(before - after - 150000) < 1,
       f"{bb.status_code} · الخزينة {money(before)} → {money(after)}")

print()
print("=" * 66)
print("٨) شراء عربية مفردة على الآجل — الخزينة ما تتلمسش والمورد يشوفها")
print("=" * 66)
before = cash()
one = c.post("/api/v1/cars/vehicles", headers=H, json={
    "brand": "تويوتا", "model": "ياريس", "model_year": 2026, "color": "ابيض",
    "vin": "REG-ONE-1", "engine_no": "ROE-1", "purchase_price": 300000,
    "asking_price": 340000, "car_kind": "new", "paid_from": "2000",
    "seller_name": "مورد المفرد"})
after = cash()
ok("شراء مفرد آجل — الخزينة زي ما هي", one.status_code < 400 and abs(after - before) < 0.01,
   f"{one.status_code} · {money(before)} → {money(after)}")
n2 = supplier_numbers("مورد المفرد") or {"list": 0, "statement": 0, "credit_total": 0}
ok("المفرد: قايمة الموردين", abs(n2["list"] - 300000) < 1, money(n2["list"]))
ok("المفرد: كشف الحساب", abs(n2["statement"] - 300000) < 1, money(n2["statement"]))
ok("المفرد: شاشة الآجل", abs(n2["credit_total"] - 300000) < 1, money(n2["credit_total"]))

print()
print("=" * 66)
bad = [r for r in results if not r[1]]
if bad:
    print(f"النتيجة: FAIL ({len(bad)} من {len(results)})")
    for n, _, d in bad:
        print("  - " + n + " :: " + d)
    sys.exit(1)
print(f"النتيجة: PASS — {len(results)} فحص كلهم سليمين.")
sys.exit(0)
