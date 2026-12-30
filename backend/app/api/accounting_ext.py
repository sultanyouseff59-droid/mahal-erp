"""Optional sales tax, bank reconciliation and cost centres.

Sales tax is OFF until it is switched on in the settings. When it is on, prices stay what the
customer sees (tax inclusive): the tax is carved out of the invoice total and posted to its own
liability account, so revenue and profit are never inflated by money that belongs to the tax
authority. With it off, every posting is exactly what it was before.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models import (Account, AppSetting, BankReconciliation, BankStatementLine, Company, CostCenter,
                        JournalEntry, JournalLine, User)
from app.services.audit import log_audit
from app.services.ledger import money

router = APIRouter(tags=["accounting-ext"])

ACC_VIEW = require_permission("accounting.view", unrestricted=True)
ACC_POST = require_permission("accounting.post", unrestricted=True)
OUTPUT_TAX_CODE = "2150"


def _cid(db: Session) -> int:
    return db.scalar(select(Company.id).limit(1))


def _admin(db: Session, user: User) -> None:
    from app.api.admin_reset import _admin_ids
    if not user.is_active or user.id not in _admin_ids(db):
        raise HTTPException(403, "الشاشة دي للأدمن بس")


def _setting(db: Session, key: str, default: str = "") -> str:
    row = db.get(AppSetting, key)
    return row.value if row is not None and row.value is not None else default


def _put_setting(db: Session, key: str, value: str) -> None:
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value))
    else:
        row.value = value


class TaxCfg:
    def __init__(self, enabled: bool, rate: Decimal, registered: bool = True):
        self.enabled = enabled
        self.rate = rate
        # مسجل في ض.ق.م؟ لو لا، الضريبة مش بتتجزّأ على حساب ضريبة (مش مستحقة للمصلحة
        # ومش قابلة للخصم): بتفضل جوه الإيراد في البيع وجوه التكلفة في الشراء.
        self.registered = registered

    def split(self, total: Decimal) -> tuple[Decimal, Decimal]:
        """(net, tax) for a tax-inclusive total. Tax is rounded to the piastre and the net is
        whatever is left, so net + tax always equals the total to the cent."""
        total = money(total)
        if not self.enabled or not self.registered or self.rate <= 0 or total == 0:
            return total, Decimal("0.00")
        tax = money(total - (total / (Decimal(1) + self.rate / Decimal(100))))
        return money(total - tax), tax


def tax_cfg(db: Session) -> TaxCfg:
    enabled = _setting(db, "sales_tax_enabled", "0") == "1"
    try:
        rate = Decimal(_setting(db, "sales_tax_rate", "0") or "0")
    except Exception:
        rate = Decimal(0)
    # الافتراضي «لا» لحد ما المحل يقول إنه مسجل. محل كان مفعّل الضريبة قبل الإعداد ده
    # بيفضل على سلوكه القديم (مسجل) لحد ما يغيّرها بنفسه.
    registered = _setting(db, "vat_registered", "1" if enabled else "0") == "1"
    return TaxCfg(enabled, rate, registered)


@router.get("/accounting/tax-settings")
def get_tax_settings(db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    """كل أرقام الضريبة حقول مفتوحة بيدخلها المستخدم. مفيش نسبة مدفونة في الكود ولا في البروفايل،
    والافتراضي صفر لحد ما هو يكتبها. ضريبة الجدول بند منفصل عن ضريبة القيمة المضافة."""
    cfg = tax_cfg(db)
    try:
        schedule_rate = Decimal(_setting(db, "schedule_tax_rate", "0") or "0")
    except Exception:
        schedule_rate = Decimal(0)
    return {"enabled": cfg.enabled, "rate": cfg.rate, "inclusive": True, "registered": cfg.registered,
            "schedule_tax_enabled": _setting(db, "schedule_tax_enabled", "0") == "1",
            "schedule_tax_rate": schedule_rate,
            "account": OUTPUT_TAX_CODE,
            "note_ar": "الأسعار شاملة الضريبة: الضريبة بتتجزّأ من إجمالي الفاتورة ومش بتزوّد اللي العميل بيدفعه."}


class TaxIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    rate: Decimal = Field(ge=0, le=100)
    registered: bool = False
    schedule_tax_enabled: bool = False
    schedule_tax_rate: Decimal = Field(default=Decimal(0), ge=0, le=100)


@router.put("/accounting/tax-settings")
def set_tax_settings(data: TaxIn, request: Request, db: Session = Depends(get_db), user: User = Depends(ACC_POST)):
    _admin(db, user)
    _put_setting(db, "sales_tax_enabled", "1" if data.enabled else "0")
    _put_setting(db, "sales_tax_rate", str(data.rate))
    _put_setting(db, "vat_registered", "1" if data.registered else "0")
    _put_setting(db, "schedule_tax_enabled", "1" if data.schedule_tax_enabled else "0")
    _put_setting(db, "schedule_tax_rate", str(data.schedule_tax_rate))
    log_audit(db, user=user, action="tax.settings", entity="app_settings", entity_id=None,
              after={"enabled": data.enabled, "rate": str(data.rate),
                     "schedule_tax_enabled": data.schedule_tax_enabled,
                     "schedule_tax_rate": str(data.schedule_tax_rate)}, request=request)
    db.commit()
    return {"enabled": data.enabled, "rate": data.rate,
            "schedule_tax_enabled": data.schedule_tax_enabled, "schedule_tax_rate": data.schedule_tax_rate}


class InterestMethodIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    method: str


@router.get("/accounting/interest-method")
def get_interest_method(db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    from app.services.cars_posting import INTEREST_METHOD_KEY
    row = db.get(AppSetting, INTEREST_METHOD_KEY)
    return {"method": (row.value if row and row.value in ("straight_line", "effective") else "straight_line"),
            "options": ["straight_line", "effective"]}


@router.put("/accounting/interest-method")
def set_interest_method(data: InterestMethodIn, request: Request, db: Session = Depends(get_db),
                        user: User = Depends(ACC_POST)):
    """تثبيت الفوايد: التساوي افتراضي، والفايدة الفعلية خيار. مفيش قيمة تانية مقبولة هنا."""
    _admin(db, user)
    if data.method not in ("straight_line", "effective"):
        raise HTTPException(422, "الطريقة لازم تكون straight_line أو effective")
    from app.services.cars_posting import INTEREST_METHOD_KEY
    _put_setting(db, INTEREST_METHOD_KEY, data.method)
    log_audit(db, user=user, action="interest.method", entity="app_settings", entity_id=None,
              after={"method": data.method}, request=request)
    db.commit()
    return {"method": data.method}


@router.get("/accounting/tax-report")
def tax_report(start: date | None = None, end: date | None = None, db: Session = Depends(get_db),
               user: User = Depends(ACC_VIEW)):
    """ضريبة المخرجات والمدخلات وصافي المستحق من القيود المرحّلة نفسها."""
    cid = _cid(db)

    def net(code: str) -> Decimal:
        row = db.execute(select(func.coalesce(func.sum(JournalLine.credit), 0), func.coalesce(func.sum(JournalLine.debit), 0))
                         .join(Account, Account.id == JournalLine.account_id)
                         .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                         .where(Account.company_id == cid, Account.code == code,
                                JournalEntry.entry_date >= (start or date(2000, 1, 1)),
                                JournalEntry.entry_date <= (end or date.today()))).one()
        return money(row[0] - row[1])

    out_tax = net(OUTPUT_TAX_CODE)
    in_tax = money(-net("1250"))
    cfg = tax_cfg(db)
    return {"enabled": cfg.enabled, "rate": cfg.rate, "output_tax": out_tax, "input_tax": in_tax,
            "net_due": money(out_tax - in_tax), "start": start, "end": end}


# ------------------------------------------------------------------ cost centres
class CenterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=2, max_length=120)


@router.get("/accounting/cost-centers")
def list_centers(db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    cid = _cid(db)
    rows = db.scalars(select(CostCenter).where(CostCenter.company_id == cid).order_by(CostCenter.code)).all()
    return {"centers": [{"id": c.id, "code": c.code, "name": c.name, "is_active": c.is_active} for c in rows]}


@router.post("/accounting/cost-centers", status_code=201)
def add_center(data: CenterIn, request: Request, db: Session = Depends(get_db), user: User = Depends(ACC_POST)):
    _admin(db, user)
    cid = _cid(db)
    if db.scalar(select(CostCenter).where(CostCenter.company_id == cid, CostCenter.code == data.code.strip())):
        raise HTTPException(400, "الكود ده مستخدم")
    c = CostCenter(company_id=cid, code=data.code.strip(), name=data.name.strip(), is_active=True)
    db.add(c)
    log_audit(db, user=user, action="cost_center.create", entity="cost_centers", entity_id=None,
              after={"code": c.code, "name": c.name}, request=request)
    db.commit()
    return {"id": c.id}


# ------------------------------------------------------------------ bank reconciliation
class StatementIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_id: int
    statement_date: date
    description: str | None = Field(default=None, max_length=300)
    money_in: Decimal = Decimal(0)
    money_out: Decimal = Decimal(0)


@router.get("/accounting/bank-reconciliation")
def bank_reconciliation(account_id: int, start: date | None = None, end: date | None = None,
                        db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    """رصيد الدفاتر من القيود، ورصيد الكشف من السطور المدخلة، والفرق، والمطابقة سطر بسطر."""
    cid = _cid(db)
    acc = db.get(Account, account_id)
    if acc is None:
        raise HTTPException(404, "الحساب مش موجود")
    start = start or date(date.today().year, 1, 1)
    end = end or date.today()

    book_rows = db.execute(select(JournalLine, JournalEntry).join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                           .where(JournalLine.account_id == account_id,
                                  JournalEntry.entry_date <= end).order_by(JournalEntry.entry_date, JournalEntry.id)).all()
    book_balance = money(sum((money(l.debit) - money(l.credit) for l, _ in book_rows), Decimal(0)))
    lines = db.scalars(select(BankStatementLine).where(BankStatementLine.company_id == cid,
                                                       BankStatementLine.account_id == account_id,
                                                       BankStatementLine.statement_date <= end)
                       .order_by(BankStatementLine.statement_date, BankStatementLine.id)).all()
    statement_balance = money(sum((money(s.money_in) - money(s.money_out) for s in lines), Decimal(0)))
    matched_ids = {s.journal_line_id for s in lines if s.journal_line_id}
    candidates = [{"journal_line_id": l.id, "date": e.entry_date, "number": e.number, "memo": l.memo or e.memo,
                   "debit": money(l.debit), "credit": money(l.credit), "matched": l.id in matched_ids}
                  for l, e in book_rows if e.entry_date >= start]
    return {"account": {"id": acc.id, "code": acc.code, "name_ar": acc.name_ar},
            "book_balance": book_balance, "statement_balance": statement_balance,
            "difference": money(book_balance - statement_balance),
            "statement_lines": [{"id": s.id, "date": s.statement_date, "description": s.description,
                                 "money_in": money(s.money_in), "money_out": money(s.money_out),
                                 "journal_line_id": s.journal_line_id, "ignored": s.ignored} for s in lines],
            "book_lines": candidates,
            "matched": len([s for s in lines if s.journal_line_id]),
            "unmatched_statement": len([s for s in lines if not s.journal_line_id and not s.ignored])}


@router.post("/accounting/bank-reconciliation/lines", status_code=201)
def add_statement_line(data: StatementIn, request: Request, db: Session = Depends(get_db),
                       user: User = Depends(ACC_POST)):
    cid = _cid(db)
    if money(data.money_in) < 0 or money(data.money_out) < 0:
        raise HTTPException(422, "المبلغ مش بالسالب")
    if money(data.money_in) == 0 and money(data.money_out) == 0:
        raise HTTPException(422, "اكتب مبلغ داخل أو خارج")
    row = BankStatementLine(company_id=cid, account_id=data.account_id, statement_date=data.statement_date,
                            description=data.description, money_in=money(data.money_in), money_out=money(data.money_out))
    db.add(row)
    log_audit(db, user=user, action="bank_line.create", entity="bank_statement_lines", entity_id=None,
              after={"date": str(data.statement_date), "in": str(data.money_in), "out": str(data.money_out)},
              request=request)
    db.commit()
    return {"id": row.id}


class MatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    journal_line_id: int | None = None
    ignored: bool | None = None


@router.post("/accounting/bank-reconciliation/lines/{line_id}/match")
def match_line(line_id: int, data: MatchIn, request: Request, db: Session = Depends(get_db),
               user: User = Depends(ACC_POST)):
    row = db.get(BankStatementLine, line_id)
    if row is None:
        raise HTTPException(404, "السطر مش موجود")
    if data.ignored is not None:
        row.ignored = data.ignored
        if data.ignored:
            row.journal_line_id = None
    if data.journal_line_id is not None:
        jl = db.get(JournalLine, data.journal_line_id)
        if jl is None:
            raise HTTPException(404, "حركة الدفاتر مش موجودة")
        if jl.account_id != row.account_id:
            raise HTTPException(400, "الحركة دي مش على نفس الحساب البنكي")
        taken = db.scalar(select(BankStatementLine).where(BankStatementLine.journal_line_id == jl.id,
                                                          BankStatementLine.id != row.id))
        if taken is not None:
            raise HTTPException(400, "الحركة دي مطابقة لسطر تاني")
        row.journal_line_id = jl.id
        row.ignored = False
    log_audit(db, user=user, action="bank_line.match", entity="bank_statement_lines", entity_id=row.id,
              after={"journal_line_id": row.journal_line_id, "ignored": row.ignored}, request=request)
    db.commit()
    return {"id": row.id, "journal_line_id": row.journal_line_id, "ignored": row.ignored}


@router.post("/accounting/bank-reconciliation/close")
def close_reconciliation(account_id: int, start: date, end: date, request: Request,
                         db: Session = Depends(get_db), user: User = Depends(ACC_POST)):
    _admin(db, user)
    cid = _cid(db)
    summary = bank_reconciliation(account_id=account_id, start=start, end=end, db=db, user=user)
    if summary["unmatched_statement"]:
        raise HTTPException(400, f"فيه {summary['unmatched_statement']} سطر في الكشف لسه ما اتطابقش")
    rec = BankReconciliation(company_id=cid, account_id=account_id, starts_on=start, ends_on=end,
                             book_balance=summary["book_balance"], statement_balance=summary["statement_balance"],
                             difference=summary["difference"], closed_by_id=user.id)
    db.add(rec)
    log_audit(db, user=user, action="bank_reconciliation.close", entity="bank_reconciliations", entity_id=None,
              after={"account": account_id, "difference": str(summary["difference"])}, request=request)
    db.commit()
    return {"id": rec.id, "difference": summary["difference"]}
