#!/usr/bin/env python3
"""قياس غلطة «شراء العربية بيسحب كاش من الخزينة» — قبل/بعد.

بيشتغل على قاعدة تجريبية جديدة كل مرة (في /tmp) ومش بيلمس قاعدة المعرض.
لو DATABASE_URL متظبط على حاجة تانية، السكربت بيرفض يشتغل.

طريقة التشغيل من فولدر backend:
    PYTHONPATH=. python3 check_car_purchase_cash.py

اللي بيقيسه:
  ١) خزينة تبدأ من صفر → شراء عربية من غير أي مدفوعات:
       - الخزينة اتغيرت ولا لأ؟
       - كام سطر اتعمل على حساب 1000؟
       - كشف حساب المورد (البائع) اتغير ولا لأ؟
  ٢) شراء عربية تانية باختيار «كاش» صريح:
       - الخزينة نقصت قد إيه؟

المتوقع بعد الإصلاح: الحالة الأولى = صفر سطر على 1000 + الخزينة زي ما هي (والآجل على المورد)،
والحالة التانية = الخزينة تنقص بقيمة العربية بالظبط. ساعتها السكربت بيطبع PASS.
على r331 / r332 الحالة الأولى بتطلع FAIL — وده الدليل على الغلطة.
"""
import os
import sys
import tempfile

# حماية: ممنوع يشتغل على قاعدة حقيقية
existing = os.environ.get("DATABASE_URL", "")
if existing and "sqlite+pysqlite:////tmp" not in existing:
    print("مرفوض: DATABASE_URL مش قاعدة تجريبية في /tmp — السكربت مش بيلمس قاعدة المعرض.")
    sys.exit(2)

DB = os.path.join(tempfile.gettempdir(), "check_car_cash.db")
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
PRICE = 400000
SELLER = "بائع تجربة القياس"
fails = []


def money(x):
    return f"{x:,.0f}"


def cash():
    for a in c.get("/api/v1/treasury/accounts", headers=H).json()["accounts"]:
        if a["code"] == CASH:
            return float(a["balance"])
    return 0.0


def cash_lines():
    """كل السطور اللي على حساب الخزينة في قيود شراء العربية."""
    out = []
    for e in c.get("/api/v1/accounting/journal", headers=H).json():
        if not str(e.get("memo", "")).startswith("شراء عربية"):
            continue
        for ln in e.get("lines") or []:
            if str(ln.get("account") or "") == CASH:
                out.append(ln)
    return out


def supplier_row(name):
    for s in c.get("/api/v1/suppliers", headers=H).json():
        if s.get("name") == name:
            return s
    return None


def supplier_balance(name):
    row = supplier_row(name)
    return float(row.get("balance") or 0) if row else 0.0


def statement_balance(name):
    """رصيد كشف الحساب التفصيلي (النسخة اللي بتتبني من المستندات)."""
    row = supplier_row(name)
    if not row:
        return None
    st = c.get(f"/api/v1/statements/party/supplier/{row['id']}", headers=H).json()
    return float((st.get("totals") or {}).get("balance") or 0)


def buy_car(vin, **kw):
    body = {"brand": "تويوتا", "model": "كورولا", "model_year": 2020, "color": "ابيض",
            "vin": vin, "engine_no": "E-" + vin, "purchase_price": PRICE,
            "asking_price": 450000, "car_kind": "new", "seller_name": SELLER}
    body.update(kw)
    return c.post("/api/v1/cars/vehicles", headers=H, json=body)


def line(k, v):
    print(f"  {k:<34} {v}")


print("=" * 64)
print("١) شراء عربية من غير أي مدفوعات")
print("=" * 64)
before = cash()
sup_before = supplier_balance(SELLER) or 0.0
r = buy_car("VIN-NOPAY-1")
after = cash()
sup_after = supplier_balance(SELLER) or 0.0
lines1000 = cash_lines()
credited = sum(float(ln.get("credit") or 0) for ln in lines1000)

print(f"  رد السيرفر: {r.status_code}")
line("الخزينة قبل", money(before))
line("الخزينة بعد", money(after))
line("التغير في الخزينة", money(after - before))
line("سطور على حساب 1000", str(len(lines1000)))
line("إجمالي الدائن على 1000", money(credited))
line("رصيد المورد قبل", money(sup_before))
line("رصيد المورد بعد", money(sup_after))

refused = r.status_code >= 400
if refused:
    print("\n  >> اترفض — المستخدم مطالب يختار طريقة الدفع. ده سلوك مقبول بعد الإصلاح.")
else:
    ok1 = len(lines1000) == 0 and abs(after - before) < 0.01
    if not ok1:
        fails.append("١) الخزينة اتخصم منها في شراء من غير مدفوعات")
    line("الحكم", "سليم" if ok1 else "غلط — الخزينة اتخصم منها من غير ما هو يختار")
    if ok1:
        ok_credit = sup_after - sup_before >= PRICE - 1
        line("الآجل على المورد", "سليم" if ok_credit else "مش مسجل على المورد")
        if not ok_credit:
            fails.append("١ب) الشراء ما اتسجلش آجل على المورد")

print()
print("=" * 64)
print("٢) شراء عربية تانية باختيار «كاش» صريح")
print("=" * 64)
before = cash()
r2 = buy_car("VIN-CASH-2", paid_from=CASH,
             payments=[{"method_code": "cash", "amount": PRICE}])
after = cash()
print(f"  رد السيرفر: {r2.status_code}")
line("الخزينة قبل", money(before))
line("الخزينة بعد", money(after))
line("التغير في الخزينة", money(after - before))
ok2 = r2.status_code < 400 and abs((before - after) - PRICE) < 1
if not ok2:
    fails.append("٢) الكاش الصريح ما اخصمش من الخزينة بالمبلغ الصح")
line("الحكم", "سليم" if ok2 else "غلط")

# ---- معلومة إضافية: اتساق كشف الحساب (مش شرط للنجاح)
print()
print("=" * 64)
print("معلومة إضافية: نفس المورد في التلات شاشات")
print("=" * 64)
row = supplier_row(SELLER)
if row:
    st_bal = statement_balance(SELLER)
    line("قايمة الموردين", money(supplier_balance(SELLER)))
    line("كشف الحساب التفصيلي", money(st_bal if st_bal is not None else 0))
    credit_rows = c.get("/api/v1/credit/purchases", headers=H).json()
    line("شاشة الآجل (مشتريات)", f"{len(credit_rows)} صف")
    if st_bal is not None and abs(st_bal - supplier_balance(SELLER)) > 1:
        print("  >> تنبيه: كشف الحساب مش شايف شراء العربية (بيتبني من المستندات، وشراء العربية")
        print("     بيعمل قيد من غير فاتورة شراء). ده مش عيب الخزينة — بس رقم مهم للمراجعة.")
else:
    print("  مفيش مورد اتسجل في الحالة دي (الشراء اترفض) — مفيش حاجة نقارنها.")

print()
print("=" * 64)
if fails:
    print("النتيجة: FAIL")
    for f in fails:
        print("  - " + f)
    print("\nده هو عيب «الافتراضي كاش» — لسه موجود في البيلد ده.")
    sys.exit(1)
print("النتيجة: PASS — مفيش خصم تلقائي من الخزينة، والكاش الصريح بيتخصم بالظبط.")
sys.exit(0)
