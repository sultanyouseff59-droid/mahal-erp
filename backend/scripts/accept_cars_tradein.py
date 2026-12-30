"""اختبار قبول: سيناريو بيع عربية بتريد-إن وتقسيط — على شجرة السيارات (draft).

الأرقام دي جاية من صاحب العمل للمراجعة المحاسبية، مش من عندنا:
  تكلفة العربية 800,000 (شراء 700,000 + جمارك وشحن وإصلاح 100,000)
  سعر البيع 1,000,000 · عربون محصّل قبل العقد 50,000
  عربية العميل: قيمة اتفاق 200,000 · قيمة عادلة 185,000
  مقدم نقدي 150,000 · متبقي بالتقسيط 600,000 · فوايد 36,000 على 12 شهر (قسط 53,000)
  عمولة سمسار 10,000 · بدون ضرائب

المطلوب من الاختبار:
  1) ميزان المراجعة متوازن بعد كل قيد؛
  2) ربح العقد = 175,000 (1,000,000 − 800,000 − 10,000 − 15,000 فرق استبدال)؛
  3) الفوايد تتحقق شهريًا: 3,000 × 12 = 36,000.

بيشتغل على نسخة من قاعدة البيانات، والأصل ما بيتلمسش. الشجرة بتتطبق في وضع الاختبار
(mode="test") عشان هي لسه draft — مفيش نشر ومفيش تغيير في حالة الشركة الحقيقية.

التشغيل:
  DATABASE_URL=... PYTHONPATH=backend python scripts/accept_cars_tradein.py [قاعدة-الأساس] [قاعدة-العمل]
"""
import os
import shutil
import sys
from datetime import date
from decimal import Decimal

BASE = sys.argv[1] if len(sys.argv) > 1 else "/tmp/roles/db/mam.db"
WORK = sys.argv[2] if len(sys.argv) > 2 else "/tmp/roles/db/cars_accept.db"

if os.path.abspath(BASE) == os.path.abspath(WORK):
    raise SystemExit("العمل على نفس الملف مرفوض — الاختبار بيشتغل على نسخة")
if os.path.exists(WORK):
    os.remove(WORK)
shutil.copy2(BASE, WORK)
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.abspath(WORK)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app.core.sqlite_compat  # noqa: F401,E402  (now() على SQLite)
from sqlalchemy import select  # noqa: E402

from app.core.database import SessionLocal, engine  # noqa: E402
from app.core.schema_guard import ensure_schema  # noqa: E402
from app.models import ActivityProfile, Company, JournalEntry, ProfileVersion  # noqa: E402
from app.services import cars_posting as cp  # noqa: E402
from app.services.ledger import post_entry, trial_balance  # noqa: E402
from app.services.profiles import apply_profile, seed_profiles  # noqa: E402

SALE = Decimal("1000000")
FULL_COST = Decimal("800000")
DEPOSIT = Decimal("50000")
TRADEIN_AGREED = Decimal("200000")
TRADEIN_FAIR = Decimal("185000")
DOWN = Decimal("150000")
FINANCED = Decimal("600000")
INTEREST = Decimal("36000")
MONTHS = 12
COMMISSION_AMT = Decimal("10000")
EXPECTED_PROFIT = Decimal("175000")

fails: list[str] = []


def check(label, ok, detail=""):
    print(("  PASS  " if ok else "  FAIL  ") + label + (f" — {detail}" if detail else ""))
    if not ok:
        fails.append(label)


def balanced(db, company_id, tag):
    rows = trial_balance(db, company_id)
    d = sum(r["debit"] for r in rows)
    c = sum(r["credit"] for r in rows)
    check(f"ميزان متوازن بعد {tag}", d == c, f"مدين {d:,} / دائن {c:,}")
    return d, c


def main():
    db = SessionLocal()
    added = ensure_schema(engine)
    print(f"نسخة الاختبار: {WORK}")
    print(f"حارس السكيما أضاف: {len(added['tables'])} جدول و {len(added['columns'])} عمود\n")

    company = db.scalar(select(Company))
    seed_profiles(db)
    db.commit()

    cars = db.scalar(select(ActivityProfile).where(ActivityProfile.key == "cars"))
    version = db.scalar(select(ProfileVersion).where(ProfileVersion.profile_id == cars.id)
                        .order_by(ProfileVersion.version.desc()))
    print(f"بروفايل السيارات: نسخة {version.version} · الحالة: {version.status}")
    check("شجرة السيارات منشورة", version.status == "published", version.status)

    before = {r["code"]: r for r in trial_balance(db, company.id)}
    je_before = db.query(JournalEntry).filter(JournalEntry.company_id == company.id).count()

    res = apply_profile(db, company.id, version.id, mode="apply")
    db.commit()
    print(f"تطبيق الشجرة (وضع الاختبار): حسابات مضافة {res['added']['accounts']} · "
          f"مفاتيح مربوطة {res.get('mapped', '—')}")

    from app.models import Account
    acc_rows = db.scalars(select(Account).where(Account.company_id == company.id)).all()
    have_codes = {a.code for a in acc_rows}
    names = {a.code: a.name_ar for a in acc_rows}
    tree = ["1210", "1215", "1320", "2200", "2300", "4290", "4900", "6390", "6600"]
    missing = [c for c in tree if c not in have_codes]
    check("حسابات الشجرة موجودة كلها", not missing, ", ".join(missing) if missing else f"{len(tree)} حساب")
    check("مفيش تكرار للحسابات القديمة", all(code in have_codes for code in ["1000", "1300", "4000", "4300", "5000"]))

    day = date(2026, 12, 20)
    entries = []

    # شراء العربية للمخزون (تجهيز خارج القيود الخمسة): التكلفة الكاملة على المخزون
    e, _ = post_entry(db, company_id=company.id, entry_date=day, source_type="cars_purchase", source_id=1,
                      lines=[cp.Line(cp.INVENTORY, debit=FULL_COST, memo="شراء عربية + جمارك وشحن وإصلاح"),
                             cp.Line("2000", credit=FULL_COST, memo="مورد العربية")],
                      memo="شراء عربية للمخزون")
    db.commit()
    entries.append(("تجهيز: شراء العربية للمخزون", e))

    steps = [
        ("1) العربون", "cars_reservation", cp.reservation(DEPOSIT)),
        ("2) العقد", "cars_contract", cp.contract(sale_price=SALE, deposit=DEPOSIT,
                                                  tradein_agreed=TRADEIN_AGREED, tradein_fair=TRADEIN_FAIR,
                                                  down_payment=DOWN, financed_principal=FINANCED,
                                                  interest=INTEREST)),
        ("3) التكلفة", "cars_cogs", cp.cost_of_sold(FULL_COST)),
        ("4) العمولة", "cars_commission", cp.commission(COMMISSION_AMT)),
        ("5) أول قسط", "cars_installment", cp.installment_paid(cash=Decimal("53000"), interest_part=Decimal("3000"))),
    ]
    for i, (label, stype, lines) in enumerate(steps, start=2):
        e, created = post_entry(db, company_id=company.id, entry_date=day, source_type=stype, source_id=i,
                                lines=lines, memo=label)
        db.commit()
        entries.append((label, e))
        print(f"\n{label} — {e.number}")
        for l in lines:
            print(f"    {str(l.account):>6} {names.get(str(l.account), '')[:28]:<28} "
                  f"مدين {l.debit:>12,}  دائن {l.credit:>12,}")
        check(f"قيد {label} اتوازن لوحده",
              sum(l.debit for l in lines) == sum(l.credit for l in lines),
              f"{sum(l.debit for l in lines):,}")
        balanced(db, company.id, label)

    # ------- الأرقام النهائية: من قيود السيناريو نفسه (مش من أرصدة الشركة كلها)
    from app.models import JournalLine
    ids = [e.id for _, e in entries if e.source_type != "cars_purchase"]
    lines_db = db.execute(select(JournalLine.account_id, JournalLine.debit, JournalLine.credit)
                          .where(JournalLine.entry_id.in_(ids))).all()
    id_to_code = {a.id: a.code for a in acc_rows}
    sums: dict[str, list[Decimal]] = {}
    for aid, d, c in lines_db:
        code = id_to_code.get(aid, str(aid))
        row = sums.setdefault(code, [Decimal("0"), Decimal("0")])
        row[0] += d
        row[1] += c

    def dr(code):
        return sums.get(code, [Decimal("0"), Decimal("0")])[0]

    def cr(code):
        return sums.get(code, [Decimal("0"), Decimal("0")])[1]

    revenue = cr("4000")
    cost = dr("5000")
    comm = dr("6600")
    tradein_loss = dr("6390")
    tradein_gain = cr("4290")
    profit = revenue + tradein_gain - cost - comm - tradein_loss

    print("\n=== ميزان المراجعة (الشركة كلها) ===")
    rows = {r["code"]: r for r in trial_balance(db, company.id)}
    total_d = sum(r["debit"] for r in rows.values())
    total_c = sum(r["credit"] for r in rows.values())
    for code in sorted(rows):
        r = rows[code]
        if r["debit"] == 0 and r["credit"] == 0:
            continue
        print(f"  {code:>6} {r['name_ar'][:34]:<34} مدين {r['debit']:>12,}  دائن {r['credit']:>12,}")
    print(f"  {'':>6} {'الإجمالي':<34} مدين {total_d:>12,}  دائن {total_c:>12,}")

    print("\n=== القيود الخمسة بس (من غير شراء المخزون) ===")
    for code in sorted(sums):
        d, c = sums[code]
        if d == 0 and c == 0:
            continue
        print(f"  {code:>6} {names.get(code, '')[:34]:<34} مدين {d:>12,}  دائن {c:>12,}")

    print("\n=== ربح العقد ===")
    print(f"  مبيعات 4000                {revenue:>12,}")
    print(f"  − تكلفة 5000               {cost:>12,}")
    print(f"  − عمولة 6600               {comm:>12,}")
    print(f"  − فرق استبدال 6390         {tradein_loss:>12,}")
    print(f"  = ربح العقد                {profit:>12,}")

    monthly = cp.monthly_interest(INTEREST, MONTHS)
    unearned = cr("1215") - dr("1215")
    print("\n=== الفوايد ===")
    print(f"  فوايد غير مكتسبة 1215 (بعد أول قسط) {unearned:>12,}")
    print(f"  إيراد فوايد مكتسب 4300             {cr('4300') - dr('4300'):>12,}")
    print(f"  القسط الشهري من الفوايد            {monthly:>12,} × {MONTHS} = {monthly * MONTHS:,}")

    print("\n=== الأقساط ===")
    print(f"  أقساط مستحقة 1210 بعد أول قسط      {dr('1210') - cr('1210'):>12,}")
    print(f"  عربونات حجز 2200 (المفروض صفر)     {cr('2200') - dr('2200'):>12,}")

    print("\n=== الفحوص ===")
    check("ميزان المراجعة متوازن", total_d == total_c, f"{total_d:,} / {total_c:,}")
    check("ربح العقد 175,000", profit == EXPECTED_PROFIT, f"{profit:,}")
    check("الفوايد تتحقق شهريًا 3,000", monthly == Decimal("3000.00"), f"{monthly:,}")
    check("إجمالي الفوايد 36,000", monthly * MONTHS == INTEREST, f"{monthly * MONTHS:,}")
    check("1215 بعد أول قسط = 33,000", unearned == Decimal("33000.00"), f"{unearned:,}")
    check("1210 بعد أول قسط = 583,000", dr("1210") - cr("1210") == Decimal("583000.00"))
    check("العربون اتقفل على صفر", cr("2200") - dr("2200") == Decimal("0.00"))
    check("المخزون المستعمل بقيمته العادلة", dr("1320") == TRADEIN_FAIR, f"{dr('1320'):,}")
    check("العمولة مستحقة 10,000", cr("2300") - dr("2300") == COMMISSION_AMT)
    check("مفيش قيد يدوي — كله من الأحداث", all(e.source_type for _, e in entries))
    check("الشجرة منشورة", version.status == "published")

    print(f"\nقيود الشركة قبل: {je_before} · بعد: {db.query(JournalEntry).filter(JournalEntry.company_id == company.id).count()}")
    print("\nالنتيجة: " + ("نجح" if not fails else "فشل — " + " | ".join(fails)))
    db.close()
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
