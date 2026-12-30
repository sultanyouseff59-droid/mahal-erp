"""قياس تسوية الاستبدال — سكربت مستقل للمراجع.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_exchange_settle.py

العيب اللي التستر لقاه: فاتورة الاستبدال كانت بتوري العميل مديون بقيمة عربيته هو.
القيود كانت صح (١٢٠٠ = صفر) بس الشاشات كانت بتقرا من المدفوعات بس، مش من التسوية.

بيعمل قاعدتين نضيفين وبيغطي:
أ) عربية المعرض 620,000 وعربية العميل 550,000 + 70,000 كاش → الفاتورة والمتبقي والعميل كلهم صفر.
ب) عربية المعرض 300,000 وعربية العميل 400,000 («لاحقًا») → الفاتورة صفر والـ100,000 رصيد ليه مش دين عليه.
ج) بيع عادي (مش استبدال) لسه بيطلع آجل صح — مفيش رقم اتلغى بالغلط.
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

path = os.path.join(tempfile.mkdtemp(prefix="settle-check-"), "t.db")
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


def bal(code):
    """رصيد حساب بالكود (مدين − دائن) — الأرقام تراكمية على القاعدة كلها، فالمقارنة بالفرق."""
    return q("select coalesce(sum(coalesce(l.debit,0)-coalesce(l.credit,0)),0) from journal_lines l "
             "join accounts a on a.id=l.account_id where a.code=:c", c=code)


def ok(name, cond, detail):
    results.append(bool(cond))
    print(("PASS  " if cond else "FAIL  ") + name + " — " + detail)


def car(i, price):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"EX-{i}",
        plate_no=f"س ت {i}", car_kind="used", purchase_price=price, asking_price=price, paid_from="2000",
        seller_name="معرض النور", fuel="بنزين", gearbox="أوتوماتيك", status="available"), headers=H)
    assert r.status_code < 400, r.text
    pid = r.json()["product_id"]
    r = cl.post(f"/api/v1/cars/vehicles/{pid}/inspection",
                json={"items": {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")},
                      "score": 9}, headers=H)
    assert r.status_code < 400, r.text
    return pid


ITEMS = {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")}


def exchange(name, phone, showroom_pid, car_value, approved=None, pay_method="cash"):
    r = cl.post("/api/v1/cars/exchanges", json=dict(customer_name=name, customer_phone=phone), headers=H)
    assert r.status_code < 400, r.text
    did = r.json()["id"]
    r = cl.put(f"/api/v1/cars/exchanges/{did}", json=dict(customer_name=name, customer_phone=phone,
        car_brand="سكودا", car_model="فابيا", car_year=2018, chassis_no=f"CH-{phone}",
        plate_no=f"س ك و {phone[-2:]}", odometer_km=90000), headers=H)
    assert r.status_code < 400, r.text
    r = cl.patch(f"/api/v1/cars/exchanges/{did}/valuation", json={"items": ITEMS, "valuation_price": car_value}, headers=H)
    assert r.status_code < 400, r.text
    r = cl.patch(f"/api/v1/cars/exchanges/{did}/showroom-car", json={"product_id": showroom_pid}, headers=H)
    assert r.status_code < 400, r.text
    r = cl.post(f"/api/v1/cars/exchanges/{did}/approve", json={"approved_price": approved or car_value}, headers=H)
    assert r.status_code < 400, r.text
    r = cl.post(f"/api/v1/cars/exchanges/{did}/complete", json={"pay_method": pay_method, "confirm_loss": True}, headers=H)
    return did, r


def inv_row(inv_id=None, number=None):
    rows = cl.get("/api/v1/sales/invoices", params={"limit": 500}, headers=H).json()
    for r in rows:
        if (inv_id and r["id"] == inv_id) or (number and r["number"] == number):
            return r
    return None


def credit_row(inv_id):
    data = cl.get("/api/v1/credit/sales", params={"page": 1, "page_size": 200}, headers=H).json()
    for r in data["rows"]:
        if r["id"] == inv_id:
            return r, data
    return None, data


# ================= أ) الصفقة اللي التستر لقاها: 620,000 مقابل 550,000 + 70,000 كاش
pid_a = car(1, 620000)
did, r = exchange("عميل استبدال كامل", "01000000201", pid_a, 550000)
ok("أ) الإتمام نجح", r.status_code < 400, f"HTTP {r.status_code} {r.text[:200] if r.status_code >= 400 else ''}")
body = r.json() if r.status_code < 400 else {}
inv_id = (body.get("sale") or {}).get("invoice_id") or (body.get("sale") or {}).get("id")
if inv_id is None:
    inv_id = q("select id from sales_invoices order by id desc limit 1")
    inv_id = int(inv_id)
row = inv_row(inv_id=inv_id)
ok("أ) الفاتورة: balance_due = 0", row and abs(float(row["balance_due"])) < 0.01,
   f"balance_due={row and row['balance_due']} amount_paid={row and row['amount_paid']} tradein={row and row.get('tradein_settled')}")
ok("أ) الفاتورة: الاستبدال اتسجل كسداد 550,000", row and abs(float(row.get("tradein_settled") or 0) - 550000) < 0.01,
   f"tradein_settled={row and row.get('tradein_settled')}")
det = cl.get(f"/api/v1/sales/invoices/{inv_id}", headers=H).json()
ok("أ) شاشة الفاتورة: المتبقي صفر", abs(float(det["balance_due"])) < 0.01, f"balance_due={det['balance_due']}")
doc = cl.get(f"/api/v1/sales/invoices/{inv_id}/document", headers=H).json()
ok("أ) الطباعة: balance_due = 0", abs(float(doc["balance_due"])) < 0.01, f"balance_due={doc['balance_due']}")
ok("أ) الطباعة: سطر «استبدال عربية» بالفلوس", any(p.get("method") == "tradein" and abs(float(p["amount"]) - 550000) < 0.01
                                                for p in doc["payments"]), f"payments={[(p.get('method'), p.get('amount')) for p in doc['payments']]}")
c_row, c_data = credit_row(inv_id)
ok("أ) الآجل: الفاتورة موجودة والمتبقي صفر", c_row is not None and abs(float(c_row["remaining"])) < 0.01,
   f"row={c_row and (c_row['remaining'], c_row['status'], c_row.get('settled_by_tradein'))}")
ok("أ) الآجل: الحالة «مسدد» مش مديون", c_row is not None and c_row["status"] == "paid", f"status={c_row and c_row['status']}")
ok("أ) الآجل: إجمالي المطلوب من العملاء صفر", abs(float(c_data["totals"]["owed"])) < 0.01, f"owed={c_data['totals']['owed']}")
cust = cl.get("/api/v1/cars/customers", headers=H).json()
me = [c for c in cust["customers"] if c["name"] == "عميل استبدال كامل"]
ok("أ) عملاء المعرض: الباقي عليه صفر", me and abs(me[0]["outstanding"]) < 0.01, f"outstanding={me and me[0]['outstanding']}")
ok("أ) عملاء المعرض: مفيش رصيد له بالغلط", me and abs(me[0].get("credit") or 0) < 0.01, f"credit={me and me[0].get('credit')}")
f = cl.get("/api/v1/cars/customer", params={"name": "عميل استبدال كامل"}, headers=H).json()
ok("أ) ملف العميل: الباقي عليه صفر", abs(float(f["totals"]["outstanding"])) < 0.01, f"outstanding={f['totals']['outstanding']}")
ok("أ) ملف العميل: الفاتورة «مسددة باستبدال»", f["sales"] and f["sales"][0]["status"] == "tradein",
   f"sales={[(s['number'], s['paid'], s['remaining'], s['status']) for s in f['sales']]}")
bal1200 = q("select coalesce(sum(coalesce(l.debit,0)-coalesce(l.credit,0)),0) from journal_lines l "
            "join accounts a on a.id=l.account_id where a.code='1200'")
ok("أ) دفتر ١٢٠٠ متوازن (صفر)", abs(bal1200) < 0.01, f"1200={bal1200}")

# ================= ب) عربية العميل أغلى: المعرض 600,000 وعربية العميل 700,000 — كاش
_b1320, _b1300, _b5000 = bal("1320"), bal("1300"), bal("5000")
pid_b = car(2, 600000)
did_b, rb = exchange("عميل استبدال أغلى", "01000000202", pid_b, 700000, pay_method="cash")
ok("ب) الإتمام نجح", rb.status_code < 400, f"HTTP {rb.status_code} {rb.text[:200] if rb.status_code >= 400 else ''}")
inv_b = int(q("select id from sales_invoices order by id desc limit 1"))
row_b = inv_row(inv_id=inv_b)
ok("ب) فاتورة الاستبدال: المتبقي صفر", row_b and abs(float(row_b["balance_due"])) < 0.01,
   f"balance_due={row_b and row_b['balance_due']} total={row_b and row_b['total']} tradein={row_b and row_b.get('tradein_settled')}")
car_b = q("select coalesce(purchase_price,0) from car_details d join products p on p.id=d.product_id "
          "where p.name like '%فابيا%' order by d.id desc limit 1")
ok("ب) عربية العميل دخلت المخزن بـ700,000 مش 600,000", abs(car_b - 700000) < 0.01, f"purchase_price={car_b}")
ok("ب) ١٣٢٠ زاد بقيمة العربية الكاملة 700,000", abs((bal("1320") - _b1320) - 700000) < 0.01,
   f"delta 1320={bal('1320') - _b1320}")
ok("ب) ١٣٠٠ المخزون مش سالب", abs((bal("1300") - _b1300) - 0) < 0.01, f"delta 1300={bal('1300') - _b1300}")
b1200 = q("select coalesce(sum(coalesce(l.debit,0)-coalesce(l.credit,0)),0) from journal_lines l "
          "join accounts a on a.id=l.account_id where a.code='1200'")
ok("ب) ١٢٠٠ العميل اتقفل بصفر", abs(b1200) < 0.01, f"1200={b1200}")
cust_b = cl.get("/api/v1/cars/customers", headers=H).json()
mb = [c for c in cust_b["customers"] if c["name"] == "عميل استبدال أغلى"]
ok("ب) عملاء المعرض: مش مديون", mb and abs(mb[0]["outstanding"]) < 0.01, f"outstanding={mb and mb[0]['outstanding']}")
ok("ب) عملاء المعرض: مفيش رصيد له بعد ما اتصرف له", mb and abs(mb[0].get("credit") or 0) < 0.01, f"credit={mb and mb[0].get('credit')}")

# التكلفة الحقيقية اللي الربح بيتحسب عليها = القيمة المعتمدة، مش الجزء اللي قفل الفاتورة
_used_id = int(q("select d.product_id from car_details d join products p on p.id=d.product_id "
                 "where p.name like '%فابيا%' order by d.id desc limit 1"))
used_file = cl.get(f"/api/v1/cars/vehicles/{_used_id}", headers=H).json()
ok("ب) ملف العربية: التكلفة الحقيقية 700,000 (الربح عليها)",
   abs(float(used_file.get("real_cost") or 0) - 700000) < 0.01,
   f"real_cost={used_file.get('real_cost')} purchase={used_file.get('purchase_price')}")

# ================= ج) بيع عربية العميل بعد كده: التكلفة تخرج من ١٣٢٠ مش ١٣٠٠
used_pid = int(q("select d.product_id from car_details d join products p on p.id=d.product_id "
                 "where p.name like '%فابيا%' order by d.id desc limit 1"))
r = cl.post(f"/api/v1/cars/vehicles/{used_pid}/inspection",
            json={"items": {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")},
                  "score": 9}, headers=H)
assert r.status_code < 400, r.text
r = cl.post(f"/api/v1/cars/vehicles/{used_pid}/sell", json={"sale_price": 750000, "method_code": "cash",
    "customer_name": "مشتري المستعملة", "customer_phone": "01000000209",
    "payments": [{"method_code": "cash", "amount": 750000}], "rest_on_credit": False}, headers=H)
ok("ج) بيع عربية العميل نجح", r.status_code < 400, f"HTTP {r.status_code} {r.text[:160]}")
ok("ج) تكلفة المستعملة خرجت من ١٣٢٠ (نقص 700,000)", abs((bal("1320") - (_b1320 + 700000)) + 700000) < 0.01,
   f"1320 دلوقتي={bal('1320')} (كان {_b1320 + 700000} بعد الاستبدال)")
ok("ج) ١٣٠٠ ما اتلمسش من بيع المستعملة", abs(bal("1300")) < 0.01, f"1300={bal('1300')}")
ok("ج) تكلفة المبيعات اتسجلت بقيمة العربية الحقيقية (700,000)", abs((bal("5000") - _b5000) - 700000 - 600000) < 0.01,
   f"delta 5000={bal('5000') - _b5000}")

# ================= د) عربية العميل أغلى والاختيار «لاحقًا»: رصيد ليه مش دين عليه
pid_d = car(4, 300000)
did_d, rd = exchange("عميل استبدال دائن", "01000000204", pid_d, 400000, pay_method="credit")
ok("د) الإتمام نجح", rd.status_code < 400, f"HTTP {rd.status_code} {rd.text[:200] if rd.status_code >= 400 else ''}")
inv_d = int(q("select id from sales_invoices order by id desc limit 1"))
row_d = inv_row(inv_id=inv_d)
ok("د) فاتورة الاستبدال: المتبقي صفر", row_d and abs(float(row_d["balance_due"])) < 0.01,
   f"balance_due={row_d and row_d['balance_due']} tradein={row_d and row_d.get('tradein_settled')}")
cust_d = cl.get("/api/v1/cars/customers", headers=H).json()
md = [c for c in cust_d["customers"] if c["name"] == "عميل استبدال دائن"]
ok("د) عملاء المعرض: مش مديون", md and abs(md[0]["outstanding"]) < 0.01, f"outstanding={md and md[0]['outstanding']}")
ok("د) عملاء المعرض: 100,000 رصيد له", md and abs((md[0].get("credit") or 0) - 100000) < 0.01, f"credit={md and md[0].get('credit')}")
cr, cdata = credit_row(inv_d)
ok("د) الآجل: رصيد العميل الدائن بيبان (100,000 له)", cr is not None and abs(float(cr.get("party_credit") or 0) - 100000) < 0.01,
   f"party_credit={cr and cr.get('party_credit')} remaining={cr and cr['remaining']}")
ok("د) الآجل: إجمالي «مستحق للعملاء» 100,000", abs(float(cdata["totals"].get("credit") or 0) - 100000) < 0.01,
   f"totals.credit={cdata['totals'].get('credit')} owed={cdata['totals']['owed']}")
ok("د) الآجل: مفيش متبقي يتحصل منه", cr is not None and abs(float(cr["remaining"])) < 0.01, f"remaining={cr and cr['remaining']}")
fd = cl.get("/api/v1/cars/customer", params={"name": "عميل استبدال دائن"}, headers=H).json()
ok("د) ملف العميل: 100,000 رصيد له", abs(float(fd["totals"].get("credit") or 0) - 100000) < 0.01,
   f"credit={fd['totals'].get('credit')} outstanding={fd['totals']['outstanding']}")

# ================= هـ) بيع عادي لسه بيطلع آجل صح
pid_e = car(5, 200000)
s5 = cl.post(f"/api/v1/cars/vehicles/{pid_e}/sell", json={"sale_price": 250000, "method_code": "cash",
    "customer_name": "عميل عادي", "customer_phone": "01000000205",
    "payments": [{"method_code": "cash", "amount": 50000}], "rest_on_credit": True}, headers=H)
ok("هـ) البيع العادي نجح", s5.status_code < 400, f"HTTP {s5.status_code} {s5.text[:160]}")
inv_e = int(q("select id from sales_invoices order by id desc limit 1"))
row_e = inv_row(inv_id=inv_e)
ok("هـ) بيع عادي: المتبقي 200,000 زي ما هو", row_e and abs(float(row_e["balance_due"]) - 200000) < 0.01,
   f"balance_due={row_e and row_e['balance_due']} tradein={row_e and row_e.get('tradein_settled')}")
ce_row, _ = credit_row(inv_e)
ok("هـ) الآجل: بيع عادي لسه آجل", ce_row is not None and abs(float(ce_row["remaining"]) - 200000) < 0.01,
   f"remaining={ce_row and ce_row['remaining']} status={ce_row and ce_row['status']}")

# ================= و) تعديل بعد الاعتماد + منع البيع قبل الإتمام + قايمة المعرض
# عربية من غير فحص: سبب المنع لازم يبان في الصفقة قبل زرار الإتمام
r = cl.post("/api/v1/cars/vehicles", json=dict(brand="هيونداي", model="إلنترا نو-فحص", vin="EX-NOINSP",
    plate_no="ن ف 1", car_kind="used", purchase_price=500000, asking_price=500000, paid_from="2000",
    seller_name="معرض النور", status="available"), headers=H)
assert r.status_code < 400, r.text
pid_n = r.json()["product_id"]
r = cl.post("/api/v1/cars/exchanges", json=dict(customer_name="عميل تعديل", customer_phone="01000000207"), headers=H)
did_n = r.json()["id"]
cl.put(f"/api/v1/cars/exchanges/{did_n}", json=dict(car_brand="سكودا", car_model="أوكتافيا", car_year=2019,
    chassis_no="CH-EDIT-1", plate_no="ع د 1"), headers=H)
cl.patch(f"/api/v1/cars/exchanges/{did_n}/valuation", json={"items": ITEMS, "valuation_price": 450000}, headers=H)
cl.patch(f"/api/v1/cars/exchanges/{did_n}/showroom-car", json={"product_id": pid_n}, headers=H)
cl.post(f"/api/v1/cars/exchanges/{did_n}/approve", json={"approved_price": 450000}, headers=H)
deal_n = cl.get(f"/api/v1/cars/exchanges/{did_n}", headers=H).json()
ok("و) سبب منع البيع بيبان في الصفقة قبل الإتمام", bool((deal_n.get("showroom") or {}).get("sale_block")),
   f"sale_block={(deal_n.get('showroom') or {}).get('sale_block')}")
r = cl.put(f"/api/v1/cars/exchanges/{did_n}", json=dict(car_brand="سكودا", car_model="أوكتافيا", car_year=2020,
    chassis_no="CH-EDIT-2", plate_no="ع د 2"), headers=H)
after = cl.get(f"/api/v1/cars/exchanges/{did_n}", headers=H).json()
ok("و) تعديل بيانات عربية العميل بعد الاعتماد بيتحفظ فعلاً", r.status_code < 400 and after.get("chassis_no") == "CH-EDIT-2",
   f"HTTP {r.status_code} chassis={after.get('chassis_no')}")
r = cl.put(f"/api/v1/cars/exchanges/{did_n}", json=dict(customer_name="عميل تاني خالص"), headers=H)
ok("و) تغيير العميل بعد الاعتماد مرفوض برسالة واضحة", r.status_code == 409 and "مسودة" in r.text, f"HTTP {r.status_code} {r.text[:90]}")
r = cl.patch(f"/api/v1/cars/exchanges/{did_n}/valuation", json={"valuation_price": 470000}, headers=H)
ok("و) تعديل التقييم بعد الاعتماد مرفوض برسالة واضحة", r.status_code == 409 and "مسودة" in r.text, f"HTTP {r.status_code} {r.text[:90]}")
sell = cl.get("/api/v1/cars/sellable", headers=H).json()["vehicles"]
sold_row = next((v for v in sell if v["product_id"] == pid_a), None)
ok("و) العربية المتباعة مش في قايمة البيع", sold_row is not None and sold_row.get("eligible") is False,
   f"eligible={sold_row and sold_row.get('eligible')} block={sold_row and sold_row.get('sale_block')}")

print()
print(f"{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
