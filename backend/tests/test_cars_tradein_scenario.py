"""اختبار قبول سيناريو التريد-إن والتقسيط على شجرة السيارات (draft).

الأرقام من صاحب العمل (للمراجعة المحاسبية) — مش من عندنا:
  تكلفة 800,000 · بيع 1,000,000 · عربون 50,000 · استبدال 200,000 (قيمة عادلة 185,000) ·
  مقدم 150,000 · تقسيط 600,000 · فوايد 36,000 على 12 شهر · عمولة 10,000 · بدون ضرائب.

المطلوب: ميزان متوازن بعد كل قيد، ربح العقد 175,000، والفوايد تتحقق شهريًا 3,000.
الشجرة draft، فالتطبيق هنا في وضع الاختبار (mode="test") — مفيش نشر.
"""
import os
import tempfile
from datetime import date
from decimal import Decimal

_TMP = os.path.join(tempfile.mkdtemp(prefix="cars-tradein-"), "test.db")
os.environ["DATABASE_URL"] = "sqlite:///" + _TMP

import app.core.sqlite_compat  # noqa: F401,E402
from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

# قاعدة الاختبار بتتبني هنا بنفسه — مش من app.core.database — عشان الاختبار ما يعتمدش على
# ترتيب تشغيل الملفات ولا على DATABASE_URL اللي ملف تاني يكون ظبطه قبله.
engine = create_engine("sqlite+pysqlite:///" + _TMP)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
from app.models.base import Base  # noqa: E402
from app.models import Account, ActivityProfile, Company, JournalEntry, JournalLine, ProfileVersion  # noqa: E402
from app.services import cars_posting as cp  # noqa: E402
from app.services.ledger import post_entry, seed_ledger, trial_balance  # noqa: E402
from app.services.profiles import apply_profile, seed_profiles  # noqa: E402

SALE = Decimal("1000000")
COST = Decimal("800000")
DEPOSIT = Decimal("50000")
AGREED = Decimal("200000")
FAIR = Decimal("185000")
DOWN = Decimal("150000")
FINANCED = Decimal("600000")
INTEREST = Decimal("36000")
MONTHS = 12
COMMISSION_AMT = Decimal("10000")


def _company(db):
    c = Company(code="T", name="شركة اختبار", currency_code="EGP")
    db.add(c)
    db.flush()
    seed_ledger(db, c)
    seed_profiles(db)
    db.commit()
    return c


def _draft_tree(db, company):
    cars = db.scalar(select(ActivityProfile).where(ActivityProfile.key == "cars"))
    ver = db.scalar(select(ProfileVersion).where(ProfileVersion.profile_id == cars.id)
                    .order_by(ProfileVersion.version.desc()))
    assert ver.status == "published", "الشجرة معتمدة ومنشورة"
    apply_profile(db, company.id, ver.id, mode="apply")
    db.commit()
    return ver


def _post(db, company, stype, sid, lines):
    entry, _ = post_entry(db, company_id=company.id, entry_date=date(2026, 12, 20),
                          source_type=stype, source_id=sid, lines=lines, memo=stype)
    db.commit()
    return entry


def test_trade_in_scenario_on_the_draft_tree():
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        company = _company(db)
        _draft_tree(db, company)

        entries = [
            _post(db, company, "cars_reservation", 1, cp.reservation(DEPOSIT)),
            _post(db, company, "cars_contract", 2, cp.contract(
                sale_price=SALE, deposit=DEPOSIT, tradein_agreed=AGREED, tradein_fair=FAIR,
                down_payment=DOWN, financed_principal=FINANCED, interest=INTEREST)),
            _post(db, company, "cars_cogs", 3, cp.cost_of_sold(COST)),
            _post(db, company, "cars_commission", 4, cp.commission(COMMISSION_AMT)),
            _post(db, company, "cars_installment", 5, cp.installment_paid(
                cash=Decimal("53000"), interest_part=Decimal("3000"))),
        ]

        # كل قيد متوازن لوحده
        for e in entries:
            lines = db.scalars(select(JournalLine).where(JournalLine.entry_id == e.id)).all()
            assert sum(l.debit for l in lines) == sum(l.credit for l in lines), e.number

        rows = trial_balance(db, company.id)
        assert sum(r["debit"] for r in rows) == sum(r["credit"] for r in rows)

        codes = {a.id: a.code for a in db.scalars(select(Account).where(Account.company_id == company.id)).all()}
        sums: dict[str, list[Decimal]] = {}
        for aid, d, c in db.execute(select(JournalLine.account_id, JournalLine.debit, JournalLine.credit)
                                    .where(JournalLine.entry_id.in_([e.id for e in entries]))).all():
            row = sums.setdefault(codes[aid], [Decimal("0"), Decimal("0")])
            row[0] += d
            row[1] += c

        dr = lambda code: sums.get(code, [Decimal("0"), Decimal("0")])[0]   # noqa: E731
        cr = lambda code: sums.get(code, [Decimal("0"), Decimal("0")])[1]   # noqa: E731

        profit = cr("4000") + cr("4290") - dr("5000") - dr("6600") - dr("6390")
        assert profit == Decimal("175000.00"), profit
        assert cr("1215") - dr("1215") == Decimal("33000.00")     # فوايد غير مكتسبة بعد أول قسط
        assert dr("1210") - cr("1210") == Decimal("583000.00")    # أقساط بعد أول قسط
        assert cr("2200") - dr("2200") == Decimal("0.00")         # العربون اتقفل
        assert dr("1320") == FAIR                                 # عربية العميل بقيمتها العادلة
        assert cr("2300") - dr("2300") == COMMISSION_AMT
        assert cp.monthly_interest(INTEREST, MONTHS) * MONTHS == INTEREST
        # الفايدة الفعلية خيار في الإعدادات: نفس الإجمالي، شهور مختلفة
        eff = cp.interest_schedule(FINANCED, INTEREST, MONTHS, "effective")
        assert len(eff) == MONTHS and sum(eff) == INTEREST
        assert eff[0] != eff[-1] and eff[0] > eff[-1]
        assert db.query(JournalEntry).filter(JournalEntry.company_id == company.id).count() == 5
    finally:
        db.close()
