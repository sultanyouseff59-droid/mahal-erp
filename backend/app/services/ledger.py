"""General-ledger engine. Every money document posts ONE balanced journal entry here.

Rules enforced in code (and covered by tests on SQLite and PostgreSQL):
- an entry must balance (sum of debits == sum of credits, to the cent) and have >= 2 lines;
- posting is idempotent per (company, source_type, source_id, source_key): a retry, double
  click or race returns the existing entry instead of posting twice;
- entries are append-only: a correction is a reversing entry, never an edit;
- numbers (JE-000001) are issued under the company row lock, so they never duplicate."""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Account, Company, JournalEntry, JournalLine, PaymentMethod

TWO = Decimal("0.01")

# (code, name_ar, name_en, type, is_cash_like). Codes are referenced by posting rules.
DEFAULT_ACCOUNTS = [
    ("1000", "الخزينة (نقدي)", "Cash on hand", "asset", True),
    ("1005", "نقدية الكاشير (عهدة)", "Cashier drawer", "asset", True),
    ("1010", "فودافون كاش", "Vodafone Cash wallet", "asset", True),
    ("1100", "حساب البنك", "Bank account", "asset", True),
    ("1110", "بطاقات / أخرى", "Card and other receipts", "asset", True),
    ("1200", "العملاء (مدينون)", "Accounts receivable", "asset", False),
    ("1250", "ضريبة قيمة مضافة مدخلات", "Input VAT", "asset", False),
    ("1300", "المخزون", "Inventory", "asset", False),
    ("1400", "سلف الموظفين", "Employee advances", "asset", False),
    ("1500", "الأصول الثابتة", "Fixed assets", "asset", False),
    ("1590", "مجمع الإهلاك", "Accumulated depreciation", "asset", False),
    ("2000", "الموردون (دائنون)", "Accounts payable", "liability", False),
    ("2150", "ضريبة قيمة مضافة مخرجات", "Output VAT", "liability", False),
    ("3000", "رأس المال", "Owner's equity", "equity", False),
    ("3100", "أرباح محتجزة", "Retained earnings", "equity", False),
    ("4000", "إيرادات المبيعات", "Sales revenue", "revenue", False),
    ("4100", "مرتجعات المبيعات", "Sales returns", "revenue", False),
    ("5000", "تكلفة البضاعة المباعة", "Cost of goods sold", "expense", False),
    ("6000", "مصروفات تشغيلية", "Operating expenses", "expense", False),
    ("6100", "مصروف الأجور", "Wages expense", "expense", False),
    ("5100", "فروق تكلفة مرتجعات المشتريات", "Purchase return cost variance", "expense", False),
    ("6200", "مصروف الإهلاك", "Depreciation expense", "expense", False),
    ("6300", "خسائر استبعاد الأصول", "Loss on asset disposal", "expense", False),
    ("4200", "أرباح استبعاد الأصول", "Gain on asset disposal", "revenue", False),
    ("4300", "إيرادات فوايد التقسيط", "Installment interest income", "revenue", False),
    # عربون حجز العميل اتلغى جزئيًا: الجزء اللي المعرض بيحتفظ به إيراد لوحده،
    # مش مبيعات ومش غرامة عامة — عشان يبان في التقارير تحت اسمه.
    ("4295", "إيرادات إلغاء حجوزات", "Reservation cancellation income", "revenue", False),
    ("4400", "زيادة نقدية (تحتاج مراجعة المحاسب)", "Cash overage", "revenue", False),
    ("6900", "عجز نقدية (تحتاج مراجعة المحاسب)", "Cash shortage", "expense", False),
    ("5210", "خسائر جرد المخزون", "Stocktake shortage", "expense", False),
]
# Contra accounts: accumulated depreciation reduces assets and sales returns reduce revenue, so
# their balance grows on the opposite side of their type.
CONTRA_SIDES = {"1590": "credit", "4100": "debit"}

DEFAULT_METHODS = [("cash", "نقدي", "Cash", "1000"), ("vodafone_cash", "فودافون كاش", "Vodafone Cash", "1010"),
                   ("bank_transfer", "تحويل بنكي", "Bank transfer", "1100"), ("card", "بطاقة بنكية", "Bank card", "1110"),
                   ("other", "أخرى", "Other", "1110")]


def seed_ledger(db: Session, company: Company) -> None:
    """Idempotent: adds missing accounts and payment methods, never edits existing ones."""
    have = {a.code: a for a in db.scalars(select(Account).where(Account.company_id == company.id))}
    for code, ar, en, typ, cash in DEFAULT_ACCOUNTS:
        if code not in have:
            a = Account(company_id=company.id, code=code, name_ar=ar, name_en=en, type=typ,
                        is_system=True, is_cash_like=cash,
                        normal_side=CONTRA_SIDES.get(code) or
                        ("credit" if typ in ("liability", "equity", "revenue") else "debit"))
            db.add(a)
            have[code] = a
    db.flush()
    methods = {m.code for m in db.scalars(select(PaymentMethod).where(PaymentMethod.company_id == company.id))}
    for code, ar, en, acct in DEFAULT_METHODS:
        if code not in methods:
            db.add(PaymentMethod(company_id=company.id, code=code, name_ar=ar, name_en=en,
                                 account_id=have[acct].id))
    db.flush()


@dataclass
class Line:
    account: str | int           # account code (str) or id (int)
    debit: Decimal = Decimal(0)
    credit: Decimal = Decimal(0)
    brand_id: int | None = None
    customer_id: int | None = None
    supplier_id: int | None = None
    employee_id: int | None = None
    cashier_id: int | None = None
    memo: str | None = None
    branch_id: int | None = None
    cost_center_id: int | None = None


def money(x) -> Decimal:
    return Decimal(x).quantize(TWO)


# The posting rules ask for these codes by name. A company may point any of them at another
# account from the accounting settings; with no mapping rows the codes are used as they are, so an
# install that never opens that screen posts exactly where it posts today.
POSTING_KEYS = {"sales_revenue": "4000", "sales_returns": "4100", "cogs": "5000", "inventory": "1300",
                "receivables": "1200", "payables": "2000", "input_tax": "1250", "output_tax": "2150",
                "interest_income": "4300", "operating_expense": "6000"}
def _mapped_accounts(db: Session, company_id: int) -> dict[str, int]:
    """default code -> the account the company chose for it. Read on every posting: a mapping the
    user has just changed must take effect immediately, so nothing is cached."""
    from app.models.gl import AccountMapping
    rows = db.scalars(select(AccountMapping).where(AccountMapping.company_id == company_id)).all()
    out: dict[str, int] = {}
    if rows:
        by_id = {a.id: a.code for a in db.scalars(select(Account).where(Account.company_id == company_id)).all()}
        for r in rows:
            default = POSTING_KEYS.get(r.key)
            if default and by_id.get(r.account_id) != default:
                out[default] = r.account_id
    return out


def account_id(db: Session, company_id: int, ref: str | int) -> int:
    if isinstance(ref, int):
        return ref
    mapped = _mapped_accounts(db, company_id).get(ref)
    if mapped is not None:
        return mapped
    aid = db.scalar(select(Account.id).where(Account.company_id == company_id, Account.code == ref))
    if aid is None:
        # حساب من قالب النشاط مش متزرّع (قاعدة اتعملت من غير اختيار النشاط): بنعمله هنا
        # بدل ما القيد يفشل برسالة «شغّل التهيئة» اللي مش بتقول الحساب الناقص.
        spec = chart_account(ref)
        if spec is not None:
            acc = Account(company_id=company_id, code=ref, name_ar=spec["name_ar"],
                          name_en=spec.get("name_en"), type=spec["type"],
                          normal_side=spec.get("normal_side") or
                          ("credit" if spec["type"] in ("liability", "equity", "revenue") else "debit"),
                          is_system=True)
            db.add(acc)
            db.flush()
            return acc.id
        raise HTTPException(422, f"حساب «{ref}» غير موجود في شجرة الحسابات — ضيفه من شجرة الحسابات الأول")
    return aid


_CHART_CACHE = None


def chart_account(code: str):
    """الحساب من قوالب الأنشطة (كل الحسابات اللي أي نشاط بيعرّفها) — للضمان وقت أي قيد."""
    global _CHART_CACHE
    if _CHART_CACHE is None:
        _CHART_CACHE = {}
        try:
            from app.services import profile_defs as _pd
            for name in dir(_pd):
                prof = getattr(_pd, name)
                if not isinstance(prof, dict):
                    continue
                for row in prof.get("coa") or []:
                    if isinstance(row, dict) and row.get("code"):
                        _CHART_CACHE.setdefault(str(row["code"]), row)
        except Exception:
            pass
        # أسماء المتغيرات مش من نفس اسم البارامتر code: كان اللوب بيغطّي عليه فيرجّع آخر
        # كود في القايمة (5210 مصروف) بدل الحساب المطلوب.
        for _c, _ar, _en, _typ, _cash in DEFAULT_ACCOUNTS:
            _CHART_CACHE.setdefault(str(_c), {"code": str(_c), "name_ar": _ar, "name_en": _en,
                                              "type": _typ})
    return _CHART_CACHE.get(str(code))


def _refuse_closed_period(db: Session, company_id: int, entry_date: date) -> None:
    """A closed month refuses every new entry dated inside it, whatever the document is."""
    from app.models.gl import FiscalPeriod
    row = db.scalar(select(FiscalPeriod).where(FiscalPeriod.company_id == company_id,
                                               FiscalPeriod.starts_on <= entry_date,
                                               FiscalPeriod.ends_on >= entry_date,
                                               FiscalPeriod.status == "closed"))
    if row is not None:
        raise HTTPException(400, (
            f"الفترة مقفولة حتى {row.ends_on:%d/%m/%Y} — مش ينفع تسجّل حركة بتاريخ {entry_date:%d/%m/%Y}. "
            "غيّر التاريخ أو افتح الفترة من شاشة الحسابات ← إقفال الفترة"))


def post_entry(db: Session, *, company_id: int, entry_date: date, lines: list[Line], source_type: str,
               source_id: int, source_key: str = "", memo: str | None = None,
               user_id: int | None = None, reversal_of_id: int | None = None) -> tuple[JournalEntry, bool]:
    """Returns (entry, created). Caller owns the transaction (no commit here)."""
    lines = [l for l in lines if money(l.debit) > 0 or money(l.credit) > 0]
    if len(lines) < 2:
        raise HTTPException(422, "A journal entry needs at least two lines")
    debit = sum((money(l.debit) for l in lines), Decimal(0))
    credit = sum((money(l.credit) for l in lines), Decimal(0))
    if debit != credit:
        raise HTTPException(422, f"Unbalanced journal entry: debit {debit} credit {credit}")
    _refuse_closed_period(db, company_id, entry_date)
    # ترانزاكشن حقيقي مفتوح قبل أي SAVEPOINT: في SQLite لو الـSAVEPOINT كان أول أمر في الاتصال،
    # الـRELEASE بيـcommit الشغل اللي جوّه — يعني القيد بيتحفظ قبل سطوره. الاختبار (kill -9 في نص
    # الترحيل) كشف ده فعلاً: كان بيسيب رأس قيد من غير سطور. السطرين دول بيمنعوا التكرار.
    try:
        raw = db.connection().connection.dbapi_connection
        if getattr(raw, "in_transaction", True) is False:
            db.connection().exec_driver_sql("BEGIN")
    except Exception:
        pass
    # Serialize numbering and the idempotency check per company.
    company = db.scalar(select(Company).where(Company.id == company_id).with_for_update())
    existing = db.scalar(select(JournalEntry).where(
        JournalEntry.company_id == company_id, JournalEntry.source_type == source_type,
        JournalEntry.source_id == source_id, JournalEntry.source_key == source_key))
    if existing is not None:
        return existing, False
    seq = 0
    entry = None
    for _attempt in range(30):
        # Numbering under contention: the count is re-read on every try and the insert sits in a
        # savepoint, so a lost race retries with the next number instead of failing the document.
        seq = db.scalar(select(func.count(JournalEntry.id)).where(JournalEntry.company_id == company.id)) + 1
        candidate = JournalEntry(company_id=company_id, number=f"JE-{seq:06d}", entry_date=entry_date, memo=memo,
                                 source_type=source_type, source_id=source_id, source_key=source_key,
                                 created_by_id=user_id, reversal_of_id=reversal_of_id)
        sp = db.begin_nested()
        try:
            db.add(candidate)
            db.flush()
            sp.commit()
            entry = candidate
            break
        except IntegrityError:
            sp.rollback()
            continue
    if entry is None:
        raise HTTPException(409, "Could not post the journal entry; please retry")
    for l in lines:
        db.add(JournalLine(entry_id=entry.id, account_id=account_id(db, company_id, l.account),
                           debit=money(l.debit), credit=money(l.credit), brand_id=l.brand_id,
                           customer_id=l.customer_id, supplier_id=l.supplier_id,
                           employee_id=l.employee_id, cashier_id=l.cashier_id, memo=l.memo,
                           branch_id=l.branch_id, cost_center_id=l.cost_center_id))
    db.flush()
    return entry, True


def reverse_entry(db: Session, entry: JournalEntry, *, entry_date: date, user_id: int | None,
                  memo: str | None = None) -> tuple[JournalEntry, bool]:
    """Append a mirror entry (debits and credits swapped). Reversing twice returns the first reversal."""
    done = db.scalar(select(JournalEntry).where(JournalEntry.reversal_of_id == entry.id))
    if done is not None:
        return done, False
    src = db.scalars(select(JournalLine).where(JournalLine.entry_id == entry.id)).all()
    lines = [Line(account=l.account_id, debit=l.credit, credit=l.debit, brand_id=l.brand_id,
                  customer_id=l.customer_id, supplier_id=l.supplier_id, employee_id=l.employee_id,
                  memo=l.memo) for l in src]
    return post_entry(db, company_id=entry.company_id, entry_date=entry_date, lines=lines,
                      source_type="reversal", source_id=entry.id, memo=memo or f"Reversal of {entry.number}",
                      user_id=user_id, reversal_of_id=entry.id)


def trial_balance(db: Session, company_id: int, up_to: date | None = None) -> list[dict]:
    """One row per account with activity: totals and the signed balance in its normal side."""
    q = (select(Account.id, Account.code, Account.name_ar, Account.name_en, Account.type,
                func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
         .join(JournalLine, JournalLine.account_id == Account.id)
         .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
         .where(Account.company_id == company_id))
    if up_to is not None:
        q = q.where(JournalEntry.entry_date <= up_to)
    rows = db.execute(q.group_by(Account.id, Account.code, Account.name_ar, Account.name_en, Account.type)
                      .order_by(Account.code)).all()
    out = []
    for aid, code, ar, en, typ, d, c in rows:
        d, c = money(d), money(c)
        debit_normal = typ in ("asset", "expense")
        out.append({"account_id": aid, "code": code, "name_ar": ar, "name_en": en, "type": typ,
                    "debit": d, "credit": c, "balance": (d - c) if debit_normal else (c - d)})
    return out
