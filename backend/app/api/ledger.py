"""Counterparties (customers, suppliers), payment methods, receipts and supplier payments,
chart of accounts, journal and trial balance. Reports here read the ledger only."""
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_any_permission, require_any_permission, require_permission
from app.core.database import get_db
from app.models import (Account, Company, Customer, JournalEntry, JournalLine, PartyPayment,
                        PaymentMethod, PurchaseInvoice, SalesInvoice, Supplier, User, Expense, Advance,
                        PayrollEntry)
from app.schemas.common import ORM, Code, Name, PatchModel
from app.services.audit import log_audit, snapshot
from app.services.crud import flush_or_409
from app.services.ledger import Line, money, post_entry, trial_balance
from app.services.posting import method_by_code

router = APIRouter(tags=["ledger"])

CUST_VIEW = require_permission("customers.view")
CUST_CREATE = require_permission("customers.create")
CUST_UPDATE = require_permission("customers.update")
# قراءة الموردين محتاجة كمان لأي حد بيعمل مشتريات: شاشة الفاتورة لازم تختار مورد،
# ومن غير القراءة دي الشاشة بتفتح بموردين فاضيين وتبقى مش قابلة للاستخدام.
SUP_VIEW = require_any_permission("suppliers.view", "purchases.view", "purchases.create")
SUP_CREATE = require_permission("suppliers.create")
SUP_UPDATE = require_permission("suppliers.update")
ACC_VIEW = require_permission("accounting.view", unrestricted=True)
ACC_POST = require_permission("accounting.post", unrestricted=True)
METHOD_VIEW = require_any_permission("sales.view", "purchases.view", "expenses.view", "accounting.view")


def _company_id(db: Session) -> int:
    return db.scalar(select(Company.id).limit(1))  # single-company system


class PartyIn(BaseModel):
    code: Code | None = None  # auto: C1, C2... / S1, S2... when omitted
    name: Name
    phone: str | None = Field(default=None, max_length=50)
    note: str | None = Field(default=None, max_length=500)
    # what was already owed before the app: it posts a journal entry, never a figure on a screen alone
    opening_balance: Decimal | None = Field(default=None, ge=0, le=999999999.99)


class PartyPatch(PatchModel):
    name: Name | None = None
    phone: str | None = Field(default=None, max_length=50)
    note: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None
    # suppliers only: what was owed to him before the app (ignored for customers)
    opening_balance: Decimal | None = Field(default=None, ge=0, le=999999999.99)


class PartyOut(ORM):
    id: int
    code: str
    name: str
    phone: str | None
    note: str | None
    is_active: bool
    balance: Decimal = Decimal(0)  # customer: owed to us; supplier: owed by us (from the ledger)
    opening_balance: Decimal = Decimal(0)  # what was owed before the app; it is posted as an entry
    # للموردين بس: إجمالي اللي اشتريناه منه وعدد مرات الشراء وآخرها — من نفس قيود حساب الآجل
    purchases_total: Decimal = Decimal(0)
    purchases_count: int = 0
    last_purchase: date | None = None


class PaymentIn(BaseModel):
    method_code: str = Field(min_length=1, max_length=30)
    # الدفعة ممكن تتعلق بمستند شراء معين: المستند بيوري المدفوع والمتبقي بتاعه من غير ما
    # الحالة تتقرا من رصيد حساب الموردين.
    purchase_invoice_id: int | None = None
    amount: Decimal = Field(gt=0, le=999999999.99)
    wallet_id: int | None = None
    paid_on: date | None = None
    note: str | None = Field(default=None, max_length=500)


class PaymentOut(ORM):
    id: int
    kind: str
    customer_id: int | None
    supplier_id: int | None
    method_id: int
    amount: Decimal
    paid_on: date
    note: str | None


def _post_party_opening(db: Session, kind: str, obj, delta: Decimal, user) -> None:
    """رصيد افتتاحي على عميل أو مورد = فلوس، فلازم يترحّل قيد زي المحفظة والخزينة.

    عميل عليه فلوس قبل البرنامج: مدين 1200 / دائن 3000.
    مورد له فلوس علينا قبل البرنامج: مدين 3000 / دائن 2000.
    التعديل بيفرق: القيد بيتسجل بالفرق بس، مش بالرصيد الجديد كله.
    """
    delta = money(delta)
    if delta == 0:
        return
    from app.services.ledger import seed_ledger
    cid = obj.company_id
    seed_ledger(db, db.get(Company, cid))
    seq = db.scalar(select(func.count(JournalEntry.id)).where(
        JournalEntry.company_id == cid, JournalEntry.source_type == "party_opening",
        JournalEntry.source_id == obj.id)) or 0
    memo = f"رصيد افتتاحي — {obj.name}"
    amt = abs(delta)
    if kind == "customer":
        lines = ([Line("1200", debit=amt, customer_id=obj.id, memo=memo), Line("3000", credit=amt, memo=memo)]
                 if delta > 0 else
                 [Line("1200", credit=amt, customer_id=obj.id, memo=memo), Line("3000", debit=amt, memo=memo)])
    else:
        lines = ([Line("2000", credit=amt, supplier_id=obj.id, memo=memo), Line("3000", debit=amt, memo=memo)]
                 if delta > 0 else
                 [Line("2000", debit=amt, supplier_id=obj.id, memo=memo), Line("3000", credit=amt, memo=memo)])
    post_entry(db, company_id=cid, entry_date=date.today(), lines=lines, source_type="party_opening",
               source_id=obj.id, source_key=f"v{seq + 1}", memo=memo, user_id=getattr(user, "id", None))


def _balance(db: Session, party: str, party_id: int) -> Decimal:
    """Customer: debits - credits on 1200. Supplier: credits - debits on 2000."""
    code, col = ("1200", JournalLine.customer_id) if party == "customer" else ("2000", JournalLine.supplier_id)
    row = db.execute(select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
                     .join(Account, Account.id == JournalLine.account_id)
                     .where(Account.code == code, col == party_id)).one()
    d, c = money(row[0]), money(row[1])
    return d - c if party == "customer" else c - d


def _supplier_buys(db: Session, supplier_id: int) -> dict:
    """مشترياتك من المورد: من قيود حساب الآجل (2000) اللي عليها اسمه — نفس مصدر الرصيد، فأي
    شراء آجل (عربية أو فاتورة مورد) بيبان هنا وفي رصيده مع بعض."""
    # المشتريات من مستندات الشراء نفسها: الشراء الكاش مابيعدّيش على 2000 خالص، فكانت بطاقة
    # المورد بتقول «مشتريات 0.00» وهو اشترى منه. المستند هو المصدر، وقيود الشراء القديمة اللي
    # بلا مستند (قبل ما الشراء يعمل مستند) بتتضاف لوحدها.
    from app.models import Product as _Prod, ProductVariant as _PVar
    from app.models import PurchaseInvoice as _PI
    from app.models import PurchaseInvoiceLine as _PIL
    _doc_products = (select(_PVar.product_id).join(_PIL, _PIL.variant_id == _PVar.id)
                     .join(_PI, _PI.id == _PIL.invoice_id)
                     .where(_PI.supplier_id == supplier_id))
    docs = db.execute(
        select(func.coalesce(func.sum(_PI.total), 0), func.count(_PI.id), func.max(_PI.created_at))
        .where(_PI.supplier_id == supplier_id, _PI.status == "posted")).one()
    legacy = db.execute(
        select(func.coalesce(func.sum(JournalLine.credit - JournalLine.debit), 0),
               func.count(func.distinct(JournalEntry.id)), func.max(JournalEntry.entry_date))
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .join(Account, Account.id == JournalLine.account_id)
        .where(Account.code == "2000", JournalLine.supplier_id == supplier_id,
               JournalEntry.source_type == "car_purchase",
               JournalEntry.source_id.notin_(_doc_products))).one()
    total = (docs[0] or 0) + (legacy[0] or 0)
    count = int(docs[1] or 0) + int(legacy[1] or 0)
    last = max([x for x in (docs[2], legacy[2]) if x is not None], default=None)
    row = (total, count, last)
    return {"purchases_total": money(row[0] or 0), "purchases_count": int(row[1] or 0),
            "last_purchase": row[2]}


def _party_out(db: Session, party: str, obj) -> PartyOut:
    out = PartyOut.model_validate(obj)
    out.balance = _balance(db, party, obj.id)
    if party == "supplier":
        extra = _supplier_buys(db, obj.id)
        out.purchases_total = extra["purchases_total"]
        out.purchases_count = extra["purchases_count"]
        out.last_purchase = extra["last_purchase"]
    return out


def _crud(kind: str, Model, view, create, update):
    base = "/customers" if kind == "customer" else "/suppliers"

    @router.get(base, response_model=list[PartyOut], name=f"list_{kind}s")
    def list_(db: Session = Depends(get_db), user: User = Depends(view)):
        return [_party_out(db, kind, o) for o in db.scalars(select(Model).order_by(Model.name, Model.id))]

    @router.post(base, response_model=PartyOut, status_code=201, name=f"create_{kind}")
    def create_(data: PartyIn, request: Request, db: Session = Depends(get_db), user: User = Depends(create)):
        code = data.code
        if not code:
            prefix = "C" if kind == "customer" else "S"
            n = (db.scalar(select(func.count(Model.id))) or 0) + 1
            while db.scalar(select(Model.id).where(Model.code == f"{prefix}{n}")):
                n += 1
            code = f"{prefix}{n}"
        opening = money(data.opening_balance or 0)
        obj = Model(company_id=_company_id(db), code=code, name=data.name, phone=data.phone, note=data.note,
                    opening_balance=opening)
        flush_or_409(db, obj)
        db.refresh(obj)
        _post_party_opening(db, kind, obj, opening, user)
        log_audit(db, user=user, action="create", entity=Model.__tablename__, entity_id=obj.id,
                  after=snapshot(obj), request=request)
        db.commit()
        return _party_out(db, kind, obj)

    @router.patch(base + "/{pid}", response_model=PartyOut, name=f"update_{kind}")
    def update_(pid: int, data: PartyPatch, request: Request, db: Session = Depends(get_db),
                user: User = Depends(update)):
        obj = db.get(Model, pid)
        if obj is None:
            raise HTTPException(404, f"{kind.title()} not found")
        before = snapshot(obj)
        old_opening = money(Decimal(str(obj.opening_balance or 0)))
        for k, v in data.model_dump(exclude_unset=True).items():
            if k == "is_active" and v is None:
                raise HTTPException(422, "is_active cannot be null")
            setattr(obj, k, v)
        flush_or_409(db, obj)
        new_opening = money(Decimal(str(obj.opening_balance or 0)))
        if new_opening != old_opening:
            _post_party_opening(db, kind, obj, new_opening - old_opening, user)
        log_audit(db, user=user, action="update", entity=Model.__tablename__, entity_id=obj.id,
                  before=before, after=snapshot(obj), request=request)
        db.commit()
        return _party_out(db, kind, obj)


_crud("customer", Customer, CUST_VIEW, CUST_CREATE, CUST_UPDATE)
_crud("supplier", Supplier, SUP_VIEW, SUP_CREATE, SUP_UPDATE)


def _settle(db: Session, request: Request, user: User, kind: str, Model, pid: int, data: PaymentIn, link: dict | None = None) -> PartyPayment:
    # Lock the counterparty row: two simultaneous settlements cannot both pass the balance check.
    party = db.scalar(select(Model).where(Model.id == pid).with_for_update())
    if party is None:
        raise HTTPException(404, "Not found")
    cid = party.company_id
    method = method_by_code(db, cid, data.method_code)
    from app.services.posting import resolve_wallet
    wallet_id = resolve_wallet(db, cid, method, data.wallet_id)
    amount = money(data.amount)
    owed = _balance(db, "customer" if kind == "customer_receipt" else "supplier", pid)
    if amount > owed:
        raise HTTPException(422, f"Amount ({amount}) exceeds the outstanding balance ({owed})")
    # دفعة المورد لازم تنزل على مستندات الشراء المفتوحة (الأقدم أولًا)، وإلا الفاتورة تفضل
    # «غير مدفوعة» والرصيد في السجل ما يطابقش رصيد المورد. لو المستند محدد بنستخدمه، ولو
    # المبلغ أكبر منه الباقي بيتوزّع على اللي بعده.
    parts: list[tuple[PartyPayment, object]] = []
    if kind == "supplier_payment":
        from app.models import PurchaseInvoice, PurchasePayment, PurchaseReturn
        open_invs = db.scalars(select(PurchaseInvoice)
                               .where(PurchaseInvoice.supplier_id == pid, PurchaseInvoice.status == "posted")
                               .order_by(PurchaseInvoice.id)).all()
        if link and link.get("purchase_invoice_id"):
            wanted = int(link["purchase_invoice_id"])
            open_invs = [i for i in open_invs if i.id == wanted] + [i for i in open_invs if i.id != wanted]
        left = amount
        for inv in open_invs:
            if left <= 0:
                break
            paid = db.scalar(select(func.coalesce(func.sum(PurchasePayment.amount), 0))
                             .where(PurchasePayment.invoice_id == inv.id)) or Decimal(0)
            later = db.scalar(select(func.coalesce(func.sum(PartyPayment.amount), 0))
                              .where(PartyPayment.purchase_invoice_id == inv.id)) or Decimal(0)
            credited = db.scalar(select(func.coalesce(func.sum(PurchaseReturn.total), 0))
                                 .where(PurchaseReturn.invoice_id == inv.id,
                                        PurchaseReturn.canceled_at.is_(None))) or Decimal(0)
            due = Decimal(str(inv.total or 0)) - Decimal(str(paid)) - Decimal(str(later)) - Decimal(str(credited))
            if due <= Decimal("0.005"):
                continue
            take = min(left, due)
            part = PartyPayment(company_id=cid, kind=kind, method_id=method.id, amount=take, wallet_id=wallet_id,
                                supplier_id=pid, paid_on=data.paid_on or date.today(), note=data.note,
                                created_by_id=user.id, purchase_invoice_id=inv.id)
            flush_or_409(db, part)
            parts.append((part, inv))
            left -= take
        if not parts:
            part = PartyPayment(company_id=cid, kind=kind, method_id=method.id, amount=amount, wallet_id=wallet_id,
                                supplier_id=pid, paid_on=data.paid_on or date.today(), note=data.note,
                                created_by_id=user.id)
            flush_or_409(db, part)
            parts.append((part, None))
        pay = parts[0][0]
    else:
        pay = PartyPayment(company_id=cid, kind=kind, method_id=method.id, amount=amount, wallet_id=wallet_id,
                           customer_id=pid, paid_on=data.paid_on or date.today(), note=data.note,
                           created_by_id=user.id, **(link or {}))
        flush_or_409(db, pay)
    db.refresh(pay)
    if kind == "customer_receipt":
        lines = [Line(method.account_id, debit=amount), Line("1200", credit=amount, customer_id=pid)]
    else:
        lines = [Line("2000", debit=amount, supplier_id=pid), Line(method.account_id, credit=amount)]
    if kind == "supplier_payment":
        # بيان القيد بيقول الدفعة على أنهي مستند — «بدون بيان» مش بيوثّق حاجة
        for part, inv in parts:
            _lines = [Line("2000", debit=part.amount, supplier_id=pid),
                      Line(method.account_id, credit=part.amount)]
            _memo = (data.note or (f"دفعة للمورد — {inv.number}" if inv is not None else "دفعة للمورد"))
            post_entry(db, company_id=cid, entry_date=part.paid_on, lines=_lines, source_type=kind,
                       source_id=part.id, memo=_memo, user_id=user.id)
        log_audit(db, user=user, action="create", entity="party_payments", entity_id=pay.id,
                  after=snapshot(pay), request=request)
        db.commit()
        return pay
    post_entry(db, company_id=cid, entry_date=pay.paid_on, lines=lines, source_type=kind, source_id=pay.id,
               memo=data.note, user_id=user.id)
    log_audit(db, user=user, action="create", entity="party_payments", entity_id=pay.id,
              after=snapshot(pay), request=request)
    db.commit()
    return pay


@router.post("/customers/{pid}/receipts", response_model=PaymentOut, status_code=201)
def customer_receipt(pid: int, data: PaymentIn, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(ACC_POST)):
    return _settle(db, request, user, "customer_receipt", Customer, pid, data)


@router.post("/suppliers/{pid}/payments", response_model=PaymentOut, status_code=201)
def supplier_payment(pid: int, data: PaymentIn, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(ACC_POST)):
    link = {"purchase_invoice_id": data.purchase_invoice_id} if data.purchase_invoice_id else None
    return _settle(db, request, user, "supplier_payment", Supplier, pid, data, link=link)


class MethodOut(ORM):
    id: int
    code: str
    name_ar: str
    name_en: str
    account_id: int


@router.get("/payment-methods", response_model=list[MethodOut])
def list_methods(db: Session = Depends(get_db), user: User = Depends(METHOD_VIEW)):
    return db.scalars(select(PaymentMethod).where(PaymentMethod.is_active.is_(True)).order_by(PaymentMethod.id)).all()


class NewMethodIn(ORM):
    name: str


@router.post("/payment-methods", response_model=MethodOut, status_code=201)
def create_method(data: NewMethodIn, db: Session = Depends(get_db), user: User = Depends(METHOD_VIEW)):
    """A payment method he types himself: it gets its own cash account so its money stays separate.

    Every method created this way sits under one parent group, «طرق دفع أخرى», so the chart of
    accounts stays tidy while the treasury report still shows each method on its own line.
    """
    name = (data.name or "").strip()
    if not name:
        raise HTTPException(400, "اكتب اسم طريقة الدفع")
    company_id = db.scalar(select(PaymentMethod.company_id).limit(1)) or db.scalar(select(Account.company_id).limit(1))
    if company_id is None:
        raise HTTPException(400, "مفيش شركة مسجلة")
    group = db.scalar(select(Account).where(Account.company_id == company_id, Account.name_ar == "طرق دفع أخرى"))
    if group is None:
        group = Account(company_id=company_id, code="1115", name_ar="طرق دفع أخرى",
                        name_en="Other payment methods", type="asset", is_system=False, is_cash_like=False)
        db.add(group)
        db.flush()
    # next free code under the group
    n = 1
    while db.scalar(select(Account.id).where(Account.company_id == company_id, Account.code == f"1115{n:02d}")):
        n += 1
    account = Account(company_id=company_id, code=f"1115{n:02d}", name_ar=name, name_en=name,
                      type="asset", parent_id=group.id, is_system=False, is_cash_like=True)
    db.add(account)
    db.flush()
    code = "pm_" + "".join(ch for ch in name.lower().replace(" ", "_") if (ch.isascii() and ch.isalnum()) or ch == "_")[:20]
    if not code or code == "pm_" or db.scalar(select(PaymentMethod).where(PaymentMethod.company_id == company_id, PaymentMethod.code == code)):
        code = f"pm_custom_{account.id}"
    method = PaymentMethod(company_id=company_id, code=code, name_ar=name, name_en=name, account_id=account.id)
    db.add(method)
    db.commit()
    return method


class AccountOut(ORM):
    id: int
    code: str
    name_ar: str
    name_en: str
    type: str
    is_cash_like: bool


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    return db.scalars(select(Account).where(Account.is_active.is_(True)).order_by(Account.code)).all()


@router.get("/accounting/trial-balance")
def get_trial_balance(up_to: date | None = None, db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    rows = trial_balance(db, _company_id(db), up_to)
    total_d = sum((r["debit"] for r in rows), Decimal(0))
    total_c = sum((r["credit"] for r in rows), Decimal(0))
    return {"rows": rows, "total_debit": total_d, "total_credit": total_c, "balanced": total_d == total_c}


@router.get("/accounting/journal")
def list_journal(limit: int = 50, db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    entries = db.scalars(select(JournalEntry).order_by(JournalEntry.id.desc()).limit(min(limit, 200))).all()
    out = []
    for e in entries:
        lines = db.execute(select(JournalLine, Account.code).join(Account, Account.id == JournalLine.account_id)
                           .where(JournalLine.entry_id == e.id).order_by(JournalLine.id)).all()
        out.append({"id": e.id, "number": e.number, "date": e.entry_date, "memo": e.memo,
                    "source_type": e.source_type, "source_id": e.source_id, "reversal_of_id": e.reversal_of_id,
                    "lines": [{"account": code, "debit": l.debit, "credit": l.credit, "brand_id": l.brand_id,
                               "customer_id": l.customer_id, "supplier_id": l.supplier_id,
                               "employee_id": l.employee_id} for l, code in lines]})
    return out


def _unposted(db: Session, Model, source_type: str, extra=None):
    posted = select(JournalEntry.source_id).where(JournalEntry.source_type == source_type)
    stmt = select(Model.id).where(Model.id.not_in(posted))
    if extra is not None:
        stmt = stmt.where(extra)
    return [r for r in db.scalars(stmt.order_by(Model.id))]


@router.get("/accounting/unposted")
def unposted_documents(db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    """Documents that exist but have NO journal entry (created before the ledger existed).
    They are reported as unposted history: they are never treated as zero activity and never
    auto-posted, because their payment method and settlement history were not recorded."""
    payroll_expense_ids = select(PayrollEntry.expense_id).where(PayrollEntry.expense_id.is_not(None))
    items = {
        "sales_invoices": _unposted(db, SalesInvoice, "sales_invoice"),
        "purchase_invoices": _unposted(db, PurchaseInvoice, "purchase_invoice"),
        "expenses": _unposted(db, Expense, "expense", Expense.id.not_in(payroll_expense_ids)),
        "advances": _unposted(db, Advance, "advance"),
        "payroll_entries": _unposted(db, PayrollEntry, "payroll_entry", PayrollEntry.status == "paid"),
    }
    return {"total": sum(len(v) for v in items.values()), "documents": items}

# ---------------------------------------------------------------- كشف المورد والقيد اليدوي


class SupLineIn(BaseModel):
    account_code: str
    debit: Decimal = Field(default=Decimal(0), ge=0, le=999999999.99)
    credit: Decimal = Field(default=Decimal(0), ge=0, le=999999999.99)


class SupEntryIn(BaseModel):
    """قيد يدوي على المورد. إما سطور كاملة، أو الشكل البسيط: مدين/دائن + مبلغ + الحساب المقابل."""
    model_config = ConfigDict(extra="forbid")
    entry_date: date | None = None
    memo: str = Field(min_length=3, max_length=500)
    lines: list[SupLineIn] | None = None
    side: str | None = None            # debit / credit على حساب المورد
    amount: Decimal | None = Field(default=None, gt=0, le=999999999.99)
    counter_account: str | None = None  # الحساب اللي الطرف التاني بيتحط عليه


@router.get("/suppliers/{pid}/entries")
def supplier_entries(pid: int, db: Session = Depends(get_db), user: User = Depends(SUP_VIEW)):
    """كل القيود اللي اتعملت على المورد، بالترتيب، مع الرصيد بعد كل قيد."""
    sup = db.get(Supplier, pid)
    if sup is None:
        raise HTTPException(404, "المورد مش موجود")
    rows = db.execute(
        select(JournalEntry.entry_date, JournalEntry.id, JournalEntry.number, JournalEntry.source_type,
               JournalEntry.memo, JournalLine.debit, JournalLine.credit)
        .join(JournalLine, JournalLine.entry_id == JournalEntry.id)
        .join(Account, Account.id == JournalLine.account_id)
        .where(Account.code == "2000", JournalLine.supplier_id == pid)
        .order_by(JournalEntry.entry_date, JournalEntry.id, JournalLine.id)).all()
    out, run = [], Decimal(0)
    for d, eid, num, stype, memo, debit, credit in rows:
        run = money(run + money(credit) - money(debit))
        out.append({"entry_id": eid, "number": num, "date": d.isoformat() if d else None,
                    "source": stype, "memo": memo, "debit": str(money(debit)),
                    "credit": str(money(credit)), "balance": str(run)})
    return {"supplier": {"id": sup.id, "name": sup.name, "phone": sup.phone},
            "balance": str(_balance(db, "supplier", pid)), "entries": out}


@router.post("/suppliers/{pid}/entries", status_code=201)
def supplier_manual_entry(pid: int, data: SupEntryIn, db: Session = Depends(get_db),
                          user: User = Depends(SUP_VIEW)):
    """قيد يدوي على المورد — بينزل في الحسابات على طول، من غير خطوة ترحيل تانية.

    مدين على المورد = قلّلنا اللي عليه (خصم أو تصحيح)، دائن = زوّدنا اللي عليه.
    القيد لازم يتوازن (مدين = دائن) وإلا بيترفض برسالة عربية واضحة.
    """
    from app.services.ledger import Line, post_entry
    sup = db.get(Supplier, pid)
    if sup is None:
        raise HTTPException(404, "المورد مش موجود")
    cid = sup.company_id
    accs = {a.code: a for a in db.scalars(select(Account).where(Account.company_id == cid)).all()}

    raw: list[tuple[str, Decimal, Decimal]] = []
    if data.lines:
        for l in data.lines:
            if l.debit > 0 and l.credit > 0:
                raise HTTPException(422, "السطر الواحد يا مدين يا دائن — مش الاتنين")
            if l.debit <= 0 and l.credit <= 0:
                raise HTTPException(422, "كل سطر لازم يكون فيه مبلغ مدين أو دائن")
            raw.append((l.account_code, money(l.debit), money(l.credit)))
    else:
        side = (data.side or "").strip().lower()
        amount = money(data.amount or 0)
        counter = (data.counter_account or "").strip()
        if side not in ("debit", "credit"):
            raise HTTPException(422, "اختار نوع القيد: مدين أو دائن على المورد")
        if amount <= 0:
            raise HTTPException(422, "اكتب مبلغ القيد")
        if not counter:
            raise HTTPException(422, "اختار الحساب المقابل للقيد")
        if counter == "2000":
            raise HTTPException(422, "الحساب المقابل لازم يكون حساب تاني غير حساب الموردين")
        raw.append(("2000", amount, Decimal(0)) if side == "debit" else ("2000", Decimal(0), amount))
        raw.append((counter, Decimal(0), amount) if side == "debit" else (counter, amount, Decimal(0)))

    total_d = sum((r[1] for r in raw), Decimal(0))
    total_c = sum((r[2] for r in raw), Decimal(0))
    if total_d != total_c:
        raise HTTPException(422, f"القيد مش متوازن: مدين {money(total_d)} ودائن {money(total_c)} — لازم يتساووا")
    if not any(code == "2000" for code, _d, _c in raw):
        raise HTTPException(422, "القيد لازم يلمس حساب الموردين (2000) — ده قيد على المورد")

    lines = []
    for code, d, c in raw:
        acc = accs.get(code)
        if acc is None:
            raise HTTPException(422, f"الحساب {code} مش موجود في شجرة الحسابات")
        lines.append(Line(account=acc.id, debit=d, credit=c, supplier_id=pid if code == "2000" else None))
    n = (db.scalar(select(func.count(JournalEntry.id)).where(JournalEntry.source_type == "supplier_manual")) or 0) + 1
    e, _ = post_entry(db, company_id=cid, entry_date=data.entry_date or date.today(), lines=lines,
                      source_type="supplier_manual", source_id=n, memo=data.memo.strip(),
                      user_id=getattr(user, "id", None))
    db.commit()
    return {"id": e.id, "number": e.number, "debit": str(money(total_d)), "credit": str(money(total_c)),
            "balance": str(_balance(db, "supplier", pid))}
