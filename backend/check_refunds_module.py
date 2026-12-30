"""قياس موديول رد الأموال: تلات أنواع، تلات مراحل، لوحة تحكم وتقرير.

بيشتغل من فولدر backend:  PYTHONPATH=. python3 check_refunds_module.py
١) استرجاع عربية مباعة: طلب ← اعتماد ← تنفيذ (مرتجع بيع حقيقي + رد نقدي محدود بالمدفوع).
٢) إلغاء حجز ورد العربون: الالتزام ٢٢٠٠ بيتقفل، النقد بيخرج، الحجز يتلغي والعربية ترجع معروضة.
٣) رد مبلغ آخر: مربوط بفاتورة، بيدين ١٢٠٠ ويخرج من الخزينة.
٤) لوحة التحكم والتقرير: الأرقام بتجمع اللي اتنفذ واللي لسه.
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

path = os.path.join(tempfile.mkdtemp(prefix="refund-mod-"), "t.db")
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


def car(i, price, asking=None):
    r = cl.post("/api/v1/cars/vehicles", json=dict(brand="تويوتا", model=f"كورولا {i}", vin=f"RFM-{i}",
        plate_no=f"ر ف {i}", car_kind="used", purchase_price=price, asking_price=asking or price,
        paid_from="2000", seller_name="معرض النور", status="available"), headers=H)
    assert r.status_code < 400, r.text
    pid = r.json()["product_id"]
    cl.post(f"/api/v1/cars/vehicles/{pid}/inspection",
            json={"items": {k: "ok" for k in ("motor", "chassis", "paint", "suspension", "electric", "docs")},
                  "score": 9}, headers=H)
    return pid


def sell(pid, price, payments, name):
    r = cl.post(f"/api/v1/cars/vehicles/{pid}/sell", json={"sale_price": price, "method_code": "cash",
        "customer_name": name, "customer_phone": "01000000888", "payments": payments,
        "rest_on_credit": False}, headers=H)
    assert r.status_code < 400, r.text
    return r.json()


# ---------- ١) استرجاع عربية مباعة
inv = sell(car(1, 300000, 400000), 400000, [{"method_code": "cash", "amount": 400000}], "عميل استرجاع")
r = cl.post("/api/v1/cars/refunds", json={"invoice_number": inv["number"], "amount": 400000,
                                          "reason": "استرجاع كامل"}, headers=H)
ok("١) الطلب اتفتح", r.status_code == 201, f"HTTP {r.status_code} {r.text[:120]}")
rid = r.json()["id"]
ok("١) الاعتماد مش تنفيذ: التنفيذ قبل الاعتماد مرفوض",
   cl.post(f"/api/v1/cars/refunds/{rid}/execute", json={"method_code": "cash"}, headers=H).status_code == 409, "")
cl.post(f"/api/v1/cars/refunds/{rid}/review", json={"approve": True}, headers=H)
r = cl.post(f"/api/v1/cars/refunds/{rid}/execute", json={"method_code": "cash"}, headers=H)
ok("١) التنفيذ عمل مرتجع", r.status_code < 400 and (r.json().get("return_number") or r.json().get("return")),
   f"HTTP {r.status_code} {r.text[:120]}")
ok("١) الخزينة رجعت للسالب/الخروج اتسجل", q("select coalesce(sum(coalesce(l.debit,0)-coalesce(l.credit,0)),0) "
   "from journal_lines l join accounts a on a.id=l.account_id where a.code='1000'") <= 0.01, "cash")

# ---------- ٢) إلغاء حجز ورد العربون (جزئي: عربون 200,000 ورد 120,000)
cl.post("/api/v1/cars/customers", json={"name": "عميل حجز"}, headers=H)   # العميل مسجل قبل الحجز عشان يبان في كشفه
pid2 = car(2, 200000, 250000)
r = cl.post(f"/api/v1/cars/vehicles/{pid2}/reserve", json={"customer_name": "عميل حجز", "amount": 200000,
                                                           "customer_phone": "01000000777"}, headers=H)
ok("٢) الحجز اتعمل", r.status_code < 400, f"HTTP {r.status_code}")
res_id = r.json()["id"]
dep = q("select coalesce(sum(coalesce(l.credit,0)-coalesce(l.debit,0)),0) from journal_lines l "
        "join accounts a on a.id=l.account_id where a.code='2200'")
ok("٢) العربون التزام ٢٢٠٠ = 200,000", abs(dep - 200000) < 0.01, f"2200={dep}")
cash_before = q("select coalesce(sum(coalesce(l.debit,0)-coalesce(l.credit,0)),0) from journal_lines l "
                "join accounts a on a.id=l.account_id where a.code='1000'")
r = cl.post("/api/v1/cars/refunds", json={"kind": "reservation", "reservation_id": res_id, "amount": 120000,
                                          "reason": "العميل لغى الحجز"}, headers=H)
ok("٢) طلب إلغاء الحجز اتفتح", r.status_code == 201, f"HTTP {r.status_code} {r.text[:140]}")
rid2 = r.json()["id"] if r.status_code == 201 else None
if rid2:
    cl.post(f"/api/v1/cars/refunds/{rid2}/review", json={"approve": True}, headers=H)
    r = cl.post(f"/api/v1/cars/refunds/{rid2}/execute", json={"method_code": "cash"}, headers=H)
    ok("٢) التنفيذ رجّع العربون جزئي", r.status_code < 400, f"HTTP {r.status_code} {r.text[:140]}")
    body = r.json() if r.status_code < 400 else {}
    ok("٢) الشاشة بتوري التلات أرقام", abs(float(body.get("deposit", 0)) - 200000) < 0.01
       and abs(float(body.get("refunded", 0)) - 120000) < 0.01 and abs(float(body.get("forfeited", 0)) - 80000) < 0.01,
       f"عربون={body.get('deposit')} مردود={body.get('refunded')} محتجز={body.get('forfeited')}")
dep2 = q("select coalesce(sum(coalesce(l.credit,0)-coalesce(l.debit,0)),0) from journal_lines l "
         "join accounts a on a.id=l.account_id where a.code='2200'")
ok("٢) التزام العربون اتقفل بالكامل (2200 = 0)", abs(dep2) < 0.01, f"2200={dep2}")
fee = q("select coalesce(sum(coalesce(l.credit,0)-coalesce(l.debit,0)),0) from journal_lines l "
        "join accounts a on a.id=l.account_id where a.code='4295'")
ok("٢) رسوم الإلغاء المحتجزة إيراد 4295 = 80,000", abs(fee - 80000) < 0.01, f"4295={fee}")
cash_after = q("select coalesce(sum(coalesce(l.debit,0)-coalesce(l.credit,0)),0) from journal_lines l "
               "join accounts a on a.id=l.account_id where a.code='1000'")
ok("٢) الخزينة نقصت المردود بس (120,000)", abs((cash_before - cash_after) - 120000) < 0.01,
   f"فرق الخزينة={cash_before - cash_after}")
ok("٢) الميزان متوازن بعد الإلغاء",
   abs(q("select coalesce(sum(l.debit),0) from journal_lines l") - q("select coalesce(sum(l.credit),0) from journal_lines l")) < 0.01, "")
with engine.connect() as cn:
    st = cn.execute(text("select status from car_reservations order by id desc limit 1")).scalar()
ok("٢) الحجز اتلغى (released)", str(st) == "released", f"status={st}")
with engine.connect() as cn:
    dstatus = cn.execute(text("select status from car_details where product_id=:p"), {"p": pid2}).scalar()
ok("٢) العربية رجعت معروضة (ready)", str(dstatus) == "ready", f"status={dstatus}")

# ---------- ٣) رد مبلغ آخر مربوط بفاتورة مدفوعة بالكامل
inv3 = sell(car(3, 200000, 300000), 300000, [{"method_code": "cash", "amount": 300000}], "عميل رد مبلغ")
cust_1200_before = q("select coalesce(sum(coalesce(l.debit,0)-coalesce(l.credit,0)),0) from journal_lines l "
                     "join accounts a on a.id=l.account_id where a.code='1200'")
ret_4100_before = q("select coalesce(sum(coalesce(l.debit,0)-coalesce(l.credit,0)),0) from journal_lines l "
                    "join accounts a on a.id=l.account_id where a.code='4100'")
r = cl.post("/api/v1/cars/refunds", json={"kind": "other", "invoice_number": inv3["number"],
                                          "amount": 50000, "reason": "تعويض"}, headers=H)
ok("٣) طلب رد مبلغ آخر اتفتح", r.status_code == 201, f"HTTP {r.status_code} {r.text[:140]}")
rid3 = r.json()["id"] if r.status_code == 201 else None
if rid3:
    cl.post(f"/api/v1/cars/refunds/{rid3}/review", json={"approve": True}, headers=H)
    r = cl.post(f"/api/v1/cars/refunds/{rid3}/execute", json={"method_code": "cash"}, headers=H)
    ok("٣) التنفيذ خرج فلوس", r.status_code < 400, f"HTTP {r.status_code} {r.text[:140]}")
cust_1200_after = q("select coalesce(sum(coalesce(l.debit,0)-coalesce(l.credit,0)),0) from journal_lines l "
                    "join accounts a on a.id=l.account_id where a.code='1200'")
ret_4100_after = q("select coalesce(sum(coalesce(l.debit,0)-coalesce(l.credit,0)),0) from journal_lines l "
                   "join accounts a on a.id=l.account_id where a.code='4100'")
ok("٣) العميل ما بقاش مديون (1200 ما اتغيرش)", abs(cust_1200_after - cust_1200_before) < 0.01,
   f"1200 قبل={cust_1200_before} بعد={cust_1200_after}")
ok("٣) الرد اتسجل تخفيض إيراد (4100 +50,000)", abs((ret_4100_after - ret_4100_before) - 50000) < 0.01,
   f"4100 فرق={ret_4100_after - ret_4100_before}")
ok("٣) مفيش طلب من غير مستند أصلي", cl.post("/api/v1/cars/refunds", json={"kind": "other", "amount": 1000},
                                            headers=H).status_code == 422, "")

# ---------- ٥) كشف حساب العميل بعد الردود
cust = cl.post("/api/v1/cars/customers", json={"name": "عميل حجز"}, headers=H).json()
cid = cust["id"]
st = cl.get(f"/api/v1/statements/party/customer/{cid}", headers=H)
rows = (st.json().get("rows") or st.json().get("lines") or []) if st.status_code < 400 else []
txt = " | ".join(str(r.get("memo") or r.get("description") or "") for r in rows)
ok("٥) كشف العميل بيوري إلغاء الحجز بتلات أرقام",
   st.status_code < 400 and "العربون" in txt and "المردود" in txt and "رسوم إلغاء" in txt,
   f"HTTP {st.status_code} صفوف={len(rows)}")
ok("٥) الكشف فيه السبب اللي اتكتب", "العميل لغى الحجز" in txt, txt[:160])
cust3 = cl.post("/api/v1/cars/customers", json={"name": "عميل رد مبلغ"}, headers=H).json()
st3 = cl.get(f"/api/v1/statements/party/customer/{cust3['id']}", headers=H)
j3 = st3.json() if st3.status_code < 400 else {}
rows3 = j3.get("rows") or j3.get("lines") or []
txt3 = " | ".join(str(r.get("memo") or r.get("description") or "") for r in rows3)
bal3 = (j3.get("totals") or {}).get("balance")
ok("٥) كشف العميل بيوري رد المبلغ على الفاتورة", st3.status_code < 400 and "رد مبلغ" in txt3,
   f"HTTP {st3.status_code} صفوف={len(rows3)}")
ok("٥) رصيد العميل بعد الرد = صفر (مش مديون)", bal3 is not None and abs(float(bal3)) < 0.01, f"رصيد={bal3}")

# ---------- ٤) لوحة التحكم والتقرير
s = cl.get("/api/v1/cars/refunds/summary", headers=H).json()
ok("٤) اللوحة بتجمع المسترد", abs(float(s["total_paid"]) - 570000) < 1, f"total_paid={s['total_paid']}")
ok("٤) اللوحة فيها التلات أنواع", set(s["by_kind"]) == {"car_return", "reservation", "other"},
   f"أنواع={list(s['by_kind'])}")
ok("٤) عدّاد المنفذ = 3", s["counts"].get("paid") == 3, f"counts={s['counts']}")
rep = cl.get("/api/v1/cars/refunds/report", headers=H).json()
ok("٤) التقرير فيه شهر وحركات", len(rep["months"]) >= 1 and len(rep["rows"]) == 3,
   f"months={rep['months']} rows={len(rep['rows'])}")

print()
print(f"{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
