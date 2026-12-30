"""Phase 2F accounting API: manual expenses plus live P&L and stock valuation.

No GL yet: revenue, COGS and valuation are computed from the posted sales/purchase
invoices on every read, so money, units and the audit log can never disagree about
what was sold or bought. COGS uses weighted-average purchase cost per variant; units
that were never purchased (stock present before costs existed) carry no cost basis and
are surfaced explicitly instead of being silently costed at zero."""
import re
from datetime import date as _date, datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.services.access import has_permission
from app.core.database import get_db
from app.models import (Account, AppSetting, Branch, Brand, Company, CustodySettlement, EmployeeCustody, Expense, ExpenseBudget, ExpenseCategory, ExpenseRecurring,
                        JournalLine, PurchaseInvoice, PurchaseInvoiceLine, Supplier, SupplierClaim,
                        SalesInvoice, SalesInvoiceLine, StockBalance, User, Warehouse)
from app.models.catalog import ProductVariant
from app.schemas.accounting import (ExpenseCategoryIn, ExpenseCategoryOut, ExpenseCreate,
                                    ExpenseOut, PnlOut, StockValuationLine, StockValuationOut)
from app.services.audit import log_audit, snapshot
from app.services.crud import flush_or_409
from app.services.ledger import Line, post_entry
from app.services.posting import method_by_code

router = APIRouter(tags=["accounting"])

def _booked_expense():
    """A staff claim is a claim, not an expense, until it is approved: everywhere a number means
    'what the shop spent', a pending or rejected staff claim is left out. Ordinary expenses are
    unaffected."""
    # المصروف المعلّق (مش معتمد) أو المرفوض مش مصروف حصل: بيتسجل على 2170/دائنون بس،
    # ومش بيدخل قائمة الدخل ولا الأرباح. ده كان بيسرّب 500 معلقة جوه إجمالي المصروفات.
    from sqlalchemy import and_
    return and_(Expense.pay_status.in_(("approved", "paid")), Expense.status != "voided")


EXP_VIEW = require_permission("expenses.view")
EXP_CREATE = require_permission("expenses.create")
EXP_APPROVE = require_permission("expenses.approve")
PNL_VIEW = require_permission("pnl.view", unrestricted=True)
COGS_VIEW = require_permission("cogs.view", unrestricted=True)

TWO_PLACES = Decimal("0.01")


def _money(x: Decimal) -> Decimal:
    return x.quantize(TWO_PLACES)


def _company_id(db: Session) -> int:
    return db.scalar(select(Company.id).limit(1))  # single-company system


def _cost_pools(db: Session) -> dict[int, tuple[Decimal, Decimal]]:
    """variant_id -> (costed_qty, costed_value) from the perpetual moving-average pool."""
    from app.models import VariantCost
    rows = db.execute(select(VariantCost.variant_id, VariantCost.costed_qty,
                             VariantCost.costed_value)).all()
    return {vid: (qty, val) for vid, qty, val in rows}


@router.post("/expenses", response_model=ExpenseOut, status_code=201)
def create_expense(data: ExpenseCreate, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(EXP_CREATE)):
    cid = _company_id(db)
    method = method_by_code(db, cid, data.payment_method_code)
    from app.services.posting import resolve_wallet
    wallet_id = resolve_wallet(db, cid, method, data.wallet_id)
    expense = Expense(company_id=cid, title=data.title, category=data.category,
                      amount=_money(data.amount), note=data.note, payment_method_id=method.id, wallet_id=wallet_id,
                      created_by_id=user.id, beneficiary=data.beneficiary, kind=data.kind,
                      pay_status=data.pay_status, branch_id=data.branch_id, brand_id=data.brand_id,
                      tax_rate=data.tax_rate, due_date=data.due_date)
    flush_or_409(db, expense)
    db.refresh(expense)
    if not expense.code:
        expense.code = f"{_exp_settings(db)['prefix']}-{expense.created_at.year}-{expense.id}"
        db.flush()
    # Money leaves the treasury only when paid; anything owed sits in payables (2000).
    cr_acct = method.account_id if expense.pay_status == "paid" else "2000"
    post_entry(db, company_id=cid, entry_date=expense.created_at.date(),
               lines=[Line("6000", debit=expense.amount), Line(cr_acct, credit=expense.amount)],
               source_type="expense", source_id=expense.id, memo=expense.title, user_id=user.id)
    log_audit(db, user=user, action="create", entity="expenses", entity_id=expense.id,
              after=snapshot(expense), request=request)
    db.commit()
    return expense


@router.get("/expenses", response_model=list[ExpenseOut])
def list_expenses(limit: int = 100, pay_status: str | None = None, branch_id: int | None = None,
                  db: Session = Depends(get_db), user: User = Depends(EXP_VIEW)):
    from app.models import PaymentMethod
    q = select(Expense).where(Expense.status != "voided")
    if pay_status:
        wanted = [x for x in pay_status.split(",") if x in ("paid", "approved", "pending", "rejected")]
        q = q.where(Expense.pay_status.in_(wanted or ["__none__"]))
    if branch_id == 0:  # 0 means the expenses that were never given a branch
        q = q.where(Expense.branch_id.is_(None))
    elif branch_id is not None:
        q = q.where(Expense.branch_id == branch_id)
    rows = db.scalars(q.order_by(Expense.id.desc()).limit(min(limit, 500))).all()
    codes = {m.id: m.code for m in db.scalars(select(PaymentMethod))}
    for e in rows:
        e.payment_method_code = codes.get(e.payment_method_id)  # the edit screen keeps the method and number
    return rows


@router.post("/expenses/{expense_id}/pay", response_model=ExpenseOut)
def pay_expense(expense_id: int, request: Request, db: Session = Depends(get_db),
                user: User = Depends(EXP_CREATE)):
    """Settle a pending/approved expense: payable -> cash/bank/wallet. Paying twice is refused."""
    from app.models import PaymentMethod
    cid = _company_id(db)
    exp = db.get(Expense, expense_id)
    if exp is None or exp.company_id != cid or exp.status == "voided":
        raise HTTPException(404, "Expense not found")
    if exp.pay_status == "paid":
        raise HTTPException(409, "المصروف ده مدفوع بالفعل — مش بيتدفع مرتين")
    if exp.pay_status == "pending":
        raise HTTPException(409, "المصروف ده مستني موافقة — لازم يتعمد الأول قبل السداد")
    if exp.pay_status == "rejected":
        raise HTTPException(409, "المصروف ده مرفوض — مش بيتدفع")
    method = db.get(PaymentMethod, exp.payment_method_id) if exp.payment_method_id else None
    if method is None:
        raise HTTPException(422, "This expense has no payment method to pay with")
    post_entry(db, company_id=cid, entry_date=_date.today(),
               lines=[Line("2000", debit=exp.amount), Line(method.account_id, credit=exp.amount)],
               source_type="expense_payment", source_id=exp.id,
               memo=f"سداد {exp.code or exp.id} - {exp.title}", user_id=user.id)
    exp.pay_status = "paid"
    log_audit(db, user=user, action="pay", entity="expenses", entity_id=exp.id,
              after=snapshot(exp), request=request)
    db.commit()
    db.refresh(exp)
    return exp


def _decision_out(db: Session, e: Expense, names: dict[int, str]) -> dict:
    return {"id": e.id, "code": e.code or f"EXP-{e.created_at.year}-{e.id}", "title": e.title,
            "category": e.category, "amount": _money(e.amount), "note": e.note,
            "beneficiary": e.beneficiary, "pay_status": e.pay_status,
            "requested_at": e.created_at.date().isoformat(),
            "requester": names.get(e.created_by_id) or "—",
            "decision_note": e.decision_note,
            "decided_at": e.decided_at.isoformat() if e.decided_at else None,
            "decider": names.get(e.decided_by_id) if e.decided_by_id else None,
            "payment_method_code": getattr(e, "payment_method_code", None),
            "staff_user_id": getattr(e, "staff_user_id", None),
            "staff_name": (names.get(getattr(e, "staff_user_id", None))
                           if getattr(e, "staff_user_id", None) else None)}


def _user_names(db: Session) -> dict[int, str]:
    return {u.id: (u.full_name or u.username) for u in db.scalars(select(User)).all()}


@router.get("/expense-approvals")
def expense_approvals(month: str | None = None, db: Session = Depends(get_db),
                      user: User = Depends(EXP_VIEW)):
    """The approval step, in one place. Waiting is every pending expense whatever its date (a
    request from last month is still waiting); decided is one month, the month of the decision.
    Each total is the sum of the list it names."""
    from app.models import PaymentMethod
    cid = _company_id(db)
    m = _budget_month(month)
    rows = db.scalars(select(Expense).where(Expense.company_id == cid,
                                            Expense.status != "voided")).all()
    codes = {x.id: x.code for x in db.scalars(select(PaymentMethod))}
    for e in rows:
        e.payment_method_code = codes.get(e.payment_method_id)
    names = _user_names(db)
    waiting = [e for e in rows if e.pay_status == "pending"]
    decided = [e for e in rows if e.pay_status in ("approved", "rejected", "paid")
               and e.decided_at is not None and _month_key(e.decided_at.date()) == m]
    waiting.sort(key=lambda e: (e.created_at, e.id))
    decided.sort(key=lambda e: (e.decided_at, e.id), reverse=True)
    return {"month": m,
            "waiting": [_decision_out(db, e, names) for e in waiting],
            "waiting_total": _money(sum((e.amount for e in waiting), Decimal(0))),
            "waiting_count": len(waiting),
            "decided": [_decision_out(db, e, names) for e in decided],
            "decided_count": len(decided),
            "approved_month": _money(sum((e.amount for e in decided if e.pay_status == "approved"), Decimal(0))),
            "paid_month": _money(sum((e.amount for e in decided if e.pay_status == "paid"), Decimal(0))),
            "rejected_month": _money(sum((e.amount for e in decided if e.pay_status == "rejected"), Decimal(0))),
            "can_approve": has_permission(db, user, "expenses.approve")}


def _decide_expense(db: Session, cid: int, expense_id: int, approve: bool, note: str | None,
                    request: Request, user: User) -> Expense:
    from app.models import PaymentMethod
    exp = db.get(Expense, expense_id)
    if exp is None or exp.company_id != cid or exp.status == "voided":
        raise HTTPException(404, "Expense not found")
    if exp.pay_status == "paid":
        raise HTTPException(409, "المصروف ده مدفوع — القرار مش بيتغير بعد السداد")
    if exp.pay_status == "approved":
        raise HTTPException(409, "المصروف ده معتمد بالفعل")
    if exp.pay_status == "rejected":
        raise HTTPException(409, "المصروف ده مرفوض بالفعل")
    if exp.pay_status != "pending":
        raise HTTPException(409, "المصروف ده مش مستني موافقة")
    before = snapshot(exp)
    exp.pay_status = "approved" if approve else "rejected"
    exp.decision_note = (note or "").strip()[:300] or None
    exp.decided_by_id = user.id
    exp.decided_at = datetime.now(timezone.utc)
    if approve and exp.staff_user_id:
        # a staff claim was never booked, so approving it books the expense now
        post_entry(db, company_id=cid, entry_date=_date.today(),
                   lines=[Line("6000", debit=exp.amount), Line("2000", credit=exp.amount)],
                   source_type="expense", source_id=exp.id, memo=exp.title, user_id=user.id)
    if not approve and not exp.staff_user_id:
        # the accrual posted when it was recorded is taken back: a rejected request must not
        # sit in the P&L or in payables. Nothing moves in the treasury (it was never paid).
        post_entry(db, company_id=cid, entry_date=_date.today(),
                   lines=[Line("2000", debit=exp.amount), Line("6000", credit=exp.amount)],
                   source_type="expense_reject", source_id=exp.id,
                   memo=f"رفض {exp.code or exp.id} - {exp.title}", user_id=user.id)
    log_audit(db, user=user, action="approve" if approve else "reject", entity="expenses",
              entity_id=exp.id, before=before, after=snapshot(exp), request=request)
    db.commit()
    db.refresh(exp)
    return exp


@router.post("/expenses/{expense_id}/approve", response_model=ExpenseOut)
def approve_expense(expense_id: int, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(EXP_APPROVE), data: dict | None = None):
    """Approve what is waiting. Approving does not pay: paying stays the separate action."""
    return _decide_expense(db, _company_id(db), expense_id, True, (data or {}).get("note"), request, user)


@router.post("/expenses/{expense_id}/reject", response_model=ExpenseOut)
def reject_expense(expense_id: int, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(EXP_APPROVE), data: dict | None = None):
    """Reject with an optional reason. The row stays, with the reason and who decided."""
    return _decide_expense(db, _company_id(db), expense_id, False, (data or {}).get("note"), request, user)


@router.get("/expense-categories", response_model=list[ExpenseCategoryOut])
def list_expense_categories(include_inactive: bool = False, db: Session = Depends(get_db),
                            user: User = Depends(EXP_VIEW)):
    cid = _company_id(db)
    q = select(ExpenseCategory).where(ExpenseCategory.company_id == cid)
    if not include_inactive:
        q = q.where(ExpenseCategory.is_active.is_(True))
    return db.scalars(q.order_by(ExpenseCategory.name)).all()


@router.post("/expense-categories", response_model=ExpenseCategoryOut, status_code=201)
def create_expense_category(data: ExpenseCategoryIn, request: Request, db: Session = Depends(get_db),
                            user: User = Depends(EXP_CREATE)):
    cid = _company_id(db)
    name = data.name.strip()
    if db.scalar(select(ExpenseCategory).where(ExpenseCategory.company_id == cid, ExpenseCategory.name == name)):
        raise HTTPException(409, "هذا البند موجود بالفعل")
    if data.parent_id is not None and db.get(ExpenseCategory, data.parent_id) is None:
        raise HTTPException(422, "Parent category not found")
    cat = ExpenseCategory(company_id=cid, name=name, kind=data.kind, parent_id=data.parent_id)
    flush_or_409(db, cat)
    log_audit(db, user=user, action="create", entity="expense_categories", entity_id=cat.id,
              after=snapshot(cat), request=request)
    db.commit()
    db.refresh(cat)
    return cat


@router.patch("/expense-categories/{cat_id}", response_model=ExpenseCategoryOut)
def update_expense_category(cat_id: int, data: ExpenseCategoryIn, request: Request,
                            db: Session = Depends(get_db), user: User = Depends(EXP_CREATE)):
    cid = _company_id(db)
    cat = db.get(ExpenseCategory, cat_id)
    if cat is None or cat.company_id != cid:
        raise HTTPException(404, "Category not found")
    name = data.name.strip()
    if db.scalar(select(ExpenseCategory).where(ExpenseCategory.company_id == cid,
                                               ExpenseCategory.name == name, ExpenseCategory.id != cat.id)):
        raise HTTPException(409, "هذا البند موجود بالفعل")
    before = snapshot(cat)
    cat.name, cat.kind, cat.parent_id = name, data.kind, data.parent_id
    log_audit(db, user=user, action="update", entity="expense_categories", entity_id=cat.id,
              before=before, after=snapshot(cat), request=request)
    db.commit()
    db.refresh(cat)
    return cat


@router.delete("/expense-categories/{cat_id}", status_code=204)
def deactivate_expense_category(cat_id: int, request: Request, db: Session = Depends(get_db),
                                user: User = Depends(EXP_CREATE)):
    """Deactivate, never delete: booked expenses keep their history."""
    cid = _company_id(db)
    cat = db.get(ExpenseCategory, cat_id)
    if cat is None or cat.company_id != cid:
        raise HTTPException(404, "Category not found")
    before = snapshot(cat)
    cat.is_active = False
    log_audit(db, user=user, action="deactivate", entity="expense_categories", entity_id=cat.id,
              before=before, after=snapshot(cat), request=request)
    db.commit()
    return Response(status_code=204)


@router.get("/expenses/dashboard")
def expenses_dashboard(months: int = 12, db: Session = Depends(get_db), user: User = Depends(EXP_VIEW)):
    """The expenses dashboard, on ONE window: the current month.

    Every headline number, the split by type, the top items and the last point of the
    series are computed over the same month, so the parts always add up to the whole:
    approved + pending = total, and paid + unpaid = total. The 12-month series is the only
    historical block, and its last point is exactly `total`.

    One status drives the three cards, and it is a real lifecycle, not a label:
    pending -> approved -> paid. `paid` counts as approved, so approved + pending = total.
    """
    from datetime import date as _date

    cid = _company_id(db)
    # اللوحة بتعرض كل المصروفات (بما فيها المعلّق والمرفوض) — الفصل عن قائمة الدخل حاصل في
    # _booked_expense اللي التقارير بتستخدمها، مش بحذف الصفوف من الشاشة.
    rows = db.scalars(select(Expense).where(Expense.company_id == cid, Expense.status != "voided",
                                            Expense.pay_status != "rejected")).all()
    rejected_rows = db.scalars(select(Expense).where(Expense.company_id == cid, Expense.status != "voided",
                                                     Expense.pay_status == "rejected")).all()
    today = _date.today()
    months = max(1, min(months, 24))

    def bucket(d: _date) -> str:
        return f"{d.year:04d}-{d.month:02d}"

    series = []
    y, m = today.year, today.month
    for _ in range(months):
        series.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    series.reverse()
    totals = {k: Decimal(0) for k in series}
    for e in rows:
        k = bucket(e.created_at.date())
        if k in totals:
            totals[k] += e.amount

    this_key = bucket(today)
    month_rows = [e for e in rows if bucket(e.created_at.date()) == this_key]
    total = sum((e.amount for e in month_rows), Decimal(0))

    # الحالات حصرية: المدفوع مش بيتحسب تحت «معتمد» كمان. قبل كده approved = total - pending
    # فالمصروف المدفوع كان بيتحسب مرتين (مدفوع + معتمد) ومجموع الكروت كان بيطلع أكبر من الإجمالي.
    pending = sum((e.amount for e in month_rows if e.pay_status == "pending"), Decimal(0))
    paid = sum((e.amount for e in month_rows if e.pay_status == "paid"), Decimal(0))
    approved = sum((e.amount for e in month_rows if e.pay_status == "approved"), Decimal(0))
    unpaid = total - paid

    prev = series[-2] if len(series) > 1 else None
    prev_month = totals.get(prev, Decimal(0)) if prev else Decimal(0)
    growth = float(((total - prev_month) / prev_month) * 100) if prev_month > 0 else None

    kinds = {"administrative": Decimal(0), "operational": Decimal(0), "staff": Decimal(0), "other": Decimal(0)}
    for e in month_rows:
        kinds[e.kind if e.kind in kinds else "other"] += e.amount

    cats: dict[str, Decimal] = {}
    for e in month_rows:
        key = e.category or "غير مصنف"
        cats[key] = cats.get(key, Decimal(0)) + e.amount
    top = sorted(cats.items(), key=lambda kv: kv[1], reverse=True)[:5]

    def pct(x: Decimal) -> float:
        return round(float(x) / float(total) * 100, 1) if total else 0.0

    recent = sorted(rows, key=lambda e: (e.created_at, e.id), reverse=True)[:8]
    return {
        "period": this_key,
        "total": _money(total),
        "this_month": _money(total),
        "growth_pct": None if growth is None else round(growth, 1),
        "approved": _money(approved),
        "pending": _money(pending),
        "paid": _money(paid),
        "unpaid": _money(unpaid),
        "approved_pct": pct(approved),
        "pending_pct": pct(pending),
        "paid_pct": pct(paid),
        "by_status_pct": {"approved": pct(approved), "pending": pct(pending), "paid": pct(paid)},
        "months": [{"ym": k, "total": _money(totals[k])} for k in series],
        "by_kind": [{"kind": k, "total": _money(v), "pct": pct(v)} for k, v in kinds.items()],
        "top_categories": [{"name": n, "total": _money(v)} for n, v in top],
        "recent": [{"id": e.id, "code": e.code or f"EXP-{e.created_at.year}-{e.id}", "title": e.title,
                    "category": e.category, "beneficiary": e.beneficiary, "amount": _money(e.amount),
                    "date": e.created_at.date().isoformat(), "pay_status": e.pay_status} for e in recent],
        # the warning strip: only categories that HAVE a budget and have passed 90% of it
        "budget_alerts": _budget_lines(db, cid, this_key)["alerts"],
        # a small count only when something is actually due this month
        "recurring_due": _rec_list(db, cid)["due_count"],
        "recurring_due_total": _rec_list(db, cid)["due_total"],
        # the approval step: what is waiting to be approved, and what was rejected this month.
        # Rejected rows are not part of `total`. الحالات حصرية: approved (لسه مش مدفوع) + paid + pending = total.
        "pending_definition": "المعلّق = مصروف مستني موافقة (اتسجل بعلامة «يحتاج موافقة» ولسه ما اتعتمدش)",
        "pending_count": len([e for e in month_rows if e.pay_status == "pending"]),
        "approvals_waiting": len([e for e in db.scalars(select(Expense).where(
            Expense.company_id == cid, Expense.status != "voided", Expense.pay_status == "pending")).all()]),
        "rejected": _money(sum((e.amount for e in rejected_rows if bucket(e.created_at.date()) == this_key), Decimal(0))),
        "rejected_count": len([e for e in rejected_rows if bucket(e.created_at.date()) == this_key]),
    }



SET_DEFAULTS = {"prefix": "EXP", "tax": "0", "method": "cash"}


def _exp_settings(db: Session) -> dict:
    out = {}
    for k, d in SET_DEFAULTS.items():
        row = db.get(AppSetting, "exp_" + k)
        out[k] = row.value if row is not None and row.value != "" else d
    return out


@router.get("/expense-settings")
def get_expense_settings(db: Session = Depends(get_db), user: User = Depends(EXP_VIEW)):
    return _exp_settings(db)


@router.put("/expense-settings")
def put_expense_settings(data: dict, request: Request, db: Session = Depends(get_db),
                         user: User = Depends(EXP_CREATE)):
    import re
    prefix = str(data.get("prefix", "EXP")).strip().upper()
    if not re.fullmatch(r"[A-Z0-9\-]{1,10}", prefix):
        raise HTTPException(422, "Prefix must be 1-10 letters, digits or dashes")
    try:
        tax = Decimal(str(data.get("tax", "0")))
    except Exception:
        raise HTTPException(422, "Tax must be a number")
    if tax < 0 or tax > 100:
        raise HTTPException(422, "Tax must be between 0 and 100")
    method = str(data.get("method", "cash"))
    method_by_code(db, _company_id(db), method)
    before = _exp_settings(db)
    for k, v in (("prefix", prefix), ("tax", str(tax.normalize() if tax else 0)), ("method", method)):
        row = db.get(AppSetting, "exp_" + k)
        if row is None:
            db.add(AppSetting(key="exp_" + k, value=v))
        else:
            row.value = v
    log_audit(db, user=user, action="update", entity="expense_settings", entity_id=0,
              before=before, after={"prefix": prefix, "tax": str(tax), "method": method}, request=request)
    db.commit()
    return _exp_settings(db)


def _month_key(d: _date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


@router.get("/expenses/reports")
def expense_reports(db: Session = Depends(get_db), user: User = Depends(EXP_VIEW)):
    """Everything on the reports screen. One window (the current month) for the category split,
    top spenders and the sales ratio; the month series is separate and its last point equals
    the current-month total."""
    cid = _company_id(db)
    rows = db.scalars(select(Expense).where(Expense.company_id == cid, Expense.status != "voided")).all()
    today = _date.today()
    cur = _month_key(today)
    py, pm = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
    prev = f"{py:04d}-{pm:02d}"
    series = []
    y, m = today.year, today.month
    for _ in range(12):
        series.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    series.reverse()
    by_month = {k: Decimal(0) for k in series}
    for e in rows:
        k = _month_key(e.created_at.date())
        if k in by_month:
            by_month[k] += e.amount
    month_rows = [e for e in rows if _month_key(e.created_at.date()) == cur]
    total = sum((e.amount for e in month_rows), Decimal(0))
    prev_total = by_month.get(prev, Decimal(0))
    cats: dict[str, Decimal] = {}
    who: dict[str, Decimal] = {}
    for e in month_rows:
        cats[e.category or "غير مصنف"] = cats.get(e.category or "غير مصنف", Decimal(0)) + e.amount
        w = (e.beneficiary or "").strip() or "غير محدد"
        who[w] = who.get(w, Decimal(0)) + e.amount

    def pct(x: Decimal, base: Decimal):
        return round(float(x) / float(base) * 100, 1) if base else 0.0

    sales_total = Decimal(0)
    for inv in db.scalars(select(SalesInvoice).where(SalesInvoice.company_id == cid, SalesInvoice.status == "posted")).all():
        if _month_key(inv.created_at.date()) == cur:
            sales_total += inv.total
    return {
        "period": cur, "previous_period": prev,
        "total": _money(total), "previous_total": _money(prev_total),
        "change": _money(total - prev_total),
        "change_pct": None if prev_total <= 0 else round(float((total - prev_total) / prev_total) * 100, 1),
        "by_category": [{"name": n, "total": _money(v), "pct": pct(v, total)}
                        for n, v in sorted(cats.items(), key=lambda kv: kv[1], reverse=True)],
        "top_spenders": [{"name": n, "total": _money(v), "pct": pct(v, total)}
                         for n, v in sorted(who.items(), key=lambda kv: kv[1], reverse=True)[:8]],
        "by_month": [{"ym": k, "total": _money(by_month[k])} for k in series],
        "sales_total": _money(sales_total),
        "expense_to_sales_pct": None if sales_total <= 0 else round(float(total / sales_total) * 100, 1),
    }


@router.get("/expenses/by-branch")
def expenses_by_branch(db: Session = Depends(get_db), user: User = Depends(EXP_VIEW)):
    """Current month per branch. Expenses with no branch are shown as their own line so the
    lines always add up to the month total."""
    cid = _company_id(db)
    cur = _month_key(_date.today())
    rows = [e for e in db.scalars(select(Expense).where(Expense.company_id == cid, Expense.status != "voided",
                                                        Expense.pay_status != "rejected", _booked_expense())).all()
            if _month_key(e.created_at.date()) == cur]
    names = {b.id: b.name for b in db.scalars(select(Branch))}
    agg: dict = {}
    for e in rows:
        a = agg.setdefault(e.branch_id, {"total": Decimal(0), "count": 0, "pending": Decimal(0)})
        a["total"] += e.amount
        a["count"] += 1
        if e.pay_status == "pending":
            a["pending"] += e.amount
    total = sum((e.amount for e in rows), Decimal(0))
    out = [{"branch_id": k, "name": names.get(k) if k else "بدون فرع", "total": _money(v["total"]),
            "count": v["count"], "pending": _money(v["pending"]),
            "pct": round(float(v["total"]) / float(total) * 100, 1) if total else 0.0}
           for k, v in sorted(agg.items(), key=lambda kv: kv[1]["total"], reverse=True)]
    return {"period": cur, "total": _money(total), "count": len(rows), "branches": out}



# ---- estimated budgets (الميزانيات التقديرية) ----
def _budget_month(m: str | None) -> str:
    m = (m or "").strip() or _month_key(_date.today())
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", m):
        raise HTTPException(422, "Month must be YYYY-MM")
    return m


def _budget_actual(db: Session, cid: int, month: str) -> dict[str, Decimal]:
    """What the month actually spent per category: the same posted rows the dashboard and the
    reports read. A voided row is out, exactly as it is everywhere else."""
    out: dict[str, Decimal] = {}
    rows = db.scalars(select(Expense).where(Expense.company_id == cid, Expense.status != "voided",
                                            Expense.pay_status != "rejected", _booked_expense())).all()
    for e in rows:
        if _month_key(e.created_at.date()) != month or not e.category:
            continue
        out[e.category] = out.get(e.category, Decimal(0)) + e.amount
    return out


def _budget_lines(db: Session, cid: int, month: str) -> dict:
    """One line per BUDGETED category only: a category without a budget has no target, so it
    gets no line and no invented number. remaining and pct are computed from the same two
    figures shown on the line, so they always recompute."""
    budgets = db.scalars(select(ExpenseBudget).where(ExpenseBudget.company_id == cid,
                                                     ExpenseBudget.month == month)
                         .order_by(ExpenseBudget.category)).all()
    actual = _budget_actual(db, cid, month)
    lines = []
    for b in budgets:
        spent = _money(actual.get(b.category, Decimal(0)))
        limit = _money(b.amount)
        pct = round(float(spent) / float(limit) * 100, 1) if limit > 0 else None
        state = "over" if pct is not None and pct >= 100 else ("warn" if pct is not None and pct >= 90 else "ok")
        lines.append({"category": b.category, "budget": limit, "spent": spent,
                      "remaining": _money(limit - spent), "pct": pct, "state": state})
    lines.sort(key=lambda x: (-(x["pct"] or 0), x["category"]))
    return {"month": month, "lines": lines,
            "total_budget": _money(sum((x["budget"] for x in lines), Decimal(0))),
            "total_spent": _money(sum((x["spent"] for x in lines), Decimal(0))),
            "count": len(lines),
            "alerts": [x for x in lines if x["state"] in ("warn", "over")]}


@router.get("/expense-budgets")
def list_budgets(month: str | None = None, db: Session = Depends(get_db), user: User = Depends(EXP_VIEW)):
    """The budgets of one month with their usage. One window: the budget's own month."""
    return _budget_lines(db, _company_id(db), _budget_month(month))


@router.put("/expense-budgets")
def set_budget(data: dict, request: Request, db: Session = Depends(get_db), user: User = Depends(EXP_CREATE)):
    """Set or change one category's budget for one month. A zero amount removes the budget
    (and with it the warning). Nothing here ever writes to an expense row."""
    cid = _company_id(db)
    month = _budget_month(data.get("month"))
    cat = str(data.get("category") or "").strip()
    if not cat:
        raise HTTPException(422, "Category is required")
    try:
        amount = _money(Decimal(str(data.get("amount", 0))))
    except Exception:
        raise HTTPException(422, "Amount must be a number")
    if amount < 0:
        raise HTTPException(422, "Amount cannot be negative")
    row = db.scalar(select(ExpenseBudget).where(ExpenseBudget.company_id == cid,
                                                ExpenseBudget.category == cat, ExpenseBudget.month == month))
    before = {"month": month, "category": cat, "amount": str(_money(row.amount)) if row else None}
    if amount == 0:
        if row is not None:
            db.delete(row)
    elif row is None:
        db.add(ExpenseBudget(company_id=cid, category=cat, month=month, amount=amount))
    else:
        row.amount = amount
    log_audit(db, user=user, action="set", entity="expense_budgets", entity_id=0, before=before,
              after={"month": month, "category": cat, "amount": str(amount)}, request=request)
    db.commit()
    return _budget_lines(db, cid, month)


@router.delete("/expense-budgets")
def remove_budget(month: str, category: str, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(EXP_CREATE)):
    """Removing a budget removes the limit and its warning; the expenses stay exactly as posted."""
    cid = _company_id(db)
    m = _budget_month(month)
    row = db.scalar(select(ExpenseBudget).where(ExpenseBudget.company_id == cid,
                                                ExpenseBudget.category == category, ExpenseBudget.month == m))
    if row is None:
        raise HTTPException(404, "Budget not found")
    before = {"month": m, "category": category, "amount": str(_money(row.amount))}
    db.delete(row)
    log_audit(db, user=user, action="delete", entity="expense_budgets", entity_id=0, before=before,
              after={"month": m, "category": category, "amount": None}, request=request)
    db.commit()
    return _budget_lines(db, cid, m)


@router.post("/expense-budgets/copy")
def copy_budgets(data: dict, request: Request, db: Session = Depends(get_db), user: User = Depends(EXP_CREATE)):
    """Copy a month's budgets into another month so he does not retype them. A category that
    already has a budget in the target month is left alone, never overwritten."""
    cid = _company_id(db)
    src = _budget_month(data.get("from_month"))
    dst = _budget_month(data.get("to_month"))
    if src == dst:
        raise HTTPException(422, "Pick two different months")
    have = {r.category for r in db.scalars(select(ExpenseBudget).where(ExpenseBudget.company_id == cid,
                                                                      ExpenseBudget.month == dst)).all()}
    copied, skipped = [], []
    for r in db.scalars(select(ExpenseBudget).where(ExpenseBudget.company_id == cid,
                                                    ExpenseBudget.month == src).order_by(ExpenseBudget.category)).all():
        if r.category in have:
            skipped.append(r.category)
            continue
        db.add(ExpenseBudget(company_id=cid, category=r.category, month=dst, amount=r.amount))
        copied.append(r.category)
    log_audit(db, user=user, action="copy", entity="expense_budgets", entity_id=0,
              before={"from_month": src}, after={"to_month": dst, "copied": copied, "skipped": skipped},
              request=request)
    db.commit()
    out = _budget_lines(db, cid, dst)
    out["copied"], out["skipped"] = copied, skipped
    return out


# ---- recurring expenses (المصروفات المتكررة) ----
def _rec_out(db: Session, r: ExpenseRecurring, month: str, codes: dict, today: _date) -> dict:
    """One standing expense with what the screen needs: where it stands THIS month.
    Nothing posts by itself - `state` only says whether it is due now, coming later, already
    posted this month, or paused."""
    posted = r.last_posted_month == month
    if not r.is_active:
        state = "paused"
    elif posted:
        state = "posted"
    elif r.day_of_month <= today.day:
        state = "due"
    else:
        state = "upcoming"
    branch = db.get(Branch, r.branch_id) if r.branch_id else None
    brand = db.get(Brand, r.brand_id) if r.brand_id else None
    return {"id": r.id, "title": r.title, "category": r.category, "amount": _money(r.amount),
            "note": r.note, "beneficiary": r.beneficiary, "kind": r.kind, "pay_status": r.pay_status,
            "payment_method_code": codes.get(r.payment_method_id), "day_of_month": r.day_of_month,
            "branch_id": r.branch_id, "branch_name": branch.name if branch else None,
            "brand_id": r.brand_id, "brand_name": brand.name if brand else None,
            "is_active": r.is_active, "last_posted_month": r.last_posted_month,
            "posted_this_month": posted,
            "days_until_due": (r.day_of_month - today.day) if not posted and r.is_active else None,
            "state": state}


def _rec_list(db: Session, cid: int) -> dict:
    from app.models import PaymentMethod
    month = _month_key(_date.today())
    today = _date.today()
    codes = {m.id: m.code for m in db.scalars(select(PaymentMethod))}
    rows = db.scalars(select(ExpenseRecurring).where(ExpenseRecurring.company_id == cid)
                      .order_by(ExpenseRecurring.day_of_month, ExpenseRecurring.id)).all()
    items = [_rec_out(db, r, month, codes, today) for r in rows]
    due = [x for x in items if x["state"] == "due"]
    upcoming = [x for x in items if x["state"] == "upcoming"]
    return {"month": month, "today": today.isoformat(), "items": items,
            "due": due, "upcoming": upcoming,
            "due_count": len(due), "upcoming_count": len(upcoming),
            "due_total": _money(sum((x["amount"] for x in due), Decimal(0))),
            "upcoming_total": _money(sum((x["amount"] for x in upcoming), Decimal(0)))}


@router.get("/expense-recurring")
def list_recurring(db: Session = Depends(get_db), user: User = Depends(EXP_VIEW)):
    """What is due now and what is coming this month, plus everything defined."""
    return _rec_list(db, _company_id(db))


def _rec_apply(db: Session, cid: int, data: dict, row: ExpenseRecurring | None) -> ExpenseRecurring:
    """Validate and apply one create or edit. Only what was sent changes."""
    if row is None or "title" in data:
        title = str(data.get("title") or "").strip()
        if not title:
            raise HTTPException(422, "Title is required")
    if row is None or "amount" in data:
        try:
            amount = _money(Decimal(str(data.get("amount", 0))))
        except Exception:
            raise HTTPException(422, "Amount must be a number")
        if amount <= 0:
            raise HTTPException(422, "Amount must be more than zero")
    if row is None or "day_of_month" in data:
        try:
            day = int(data.get("day_of_month") or 1)
        except Exception:
            raise HTTPException(422, "Due day must be a number")
        if day < 1 or day > 28:
            raise HTTPException(422, "Due day must be between 1 and 28")
    if row is None:
        method = method_by_code(db, cid, str(data.get("payment_method_code") or "cash"))
        row = ExpenseRecurring(company_id=cid, title=title, amount=amount, day_of_month=day,
                               payment_method_id=method.id)
        if data.get("category"):
            row.category = str(data["category"]).strip() or None
        row.note = data.get("note") or None
        row.beneficiary = data.get("beneficiary") or None
        row.kind = str(data.get("kind") or "operational")
        row.pay_status = str(data.get("pay_status") or "paid")
        row.branch_id = data.get("branch_id") or None
        row.brand_id = data.get("brand_id") or None
        return row
    if "title" in data:
        row.title = title
    if "amount" in data:
        row.amount = amount
    if "day_of_month" in data:
        row.day_of_month = day
    if data.get("payment_method_code"):
        row.payment_method_id = method_by_code(db, cid, str(data["payment_method_code"])).id
    if "category" in data:
        row.category = (str(data["category"]).strip() or None) if data.get("category") else None
    if "note" in data:
        row.note = data.get("note") or None
    if "beneficiary" in data:
        row.beneficiary = data.get("beneficiary") or None
    if data.get("kind"):
        row.kind = str(data["kind"])
    if data.get("pay_status"):
        row.pay_status = str(data["pay_status"])
    if "branch_id" in data:
        row.branch_id = data.get("branch_id") or None
    if "brand_id" in data:
        row.brand_id = data.get("brand_id") or None
    if "is_active" in data:
        row.is_active = bool(data["is_active"])
    return row


@router.post("/expense-recurring", status_code=201)
def create_recurring(data: dict, request: Request, db: Session = Depends(get_db), user: User = Depends(EXP_CREATE)):
    """Define a standing expense once. Nothing is posted here: it only becomes due."""
    cid = _company_id(db)
    row = _rec_apply(db, cid, data, None)
    flush_or_409(db, row)
    log_audit(db, user=user, action="create", entity="expense_recurring", entity_id=row.id,
              after=snapshot(row), request=request)
    db.commit()
    return _rec_list(db, cid)


@router.patch("/expense-recurring/{rec_id}")
def update_recurring(rec_id: int, data: dict, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(EXP_CREATE)):
    """Edit or pause one standing expense. Pausing stops it being due; it posts nothing."""
    cid = _company_id(db)
    row = db.get(ExpenseRecurring, rec_id)
    if row is None or row.company_id != cid:
        raise HTTPException(404, "Recurring expense not found")
    before = snapshot(row)
    _rec_apply(db, cid, data, row)
    log_audit(db, user=user, action="update", entity="expense_recurring", entity_id=row.id,
              before=before, after=snapshot(row), request=request)
    db.commit()
    return _rec_list(db, cid)


@router.delete("/expense-recurring/{rec_id}")
def delete_recurring(rec_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(EXP_CREATE)):
    """Remove the standing definition. Expenses it already posted are ordinary rows and stay."""
    cid = _company_id(db)
    row = db.get(ExpenseRecurring, rec_id)
    if row is None or row.company_id != cid:
        raise HTTPException(404, "Recurring expense not found")
    before = snapshot(row)
    db.delete(row)
    log_audit(db, user=user, action="delete", entity="expense_recurring", entity_id=rec_id,
              before=before, after=None, request=request)
    db.commit()
    return _rec_list(db, cid)


@router.post("/expense-recurring/{rec_id}/post", status_code=201)
def post_recurring(rec_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(EXP_CREATE)):
    """One deliberate tap turns the standing item into a real expense, through the same code
    path as a hand-entered one, so treasury, payables, the P&L and the budgets treat it exactly
    the same. Posting the same item twice in one month is refused."""
    from app.models import PaymentMethod
    cid = _company_id(db)
    row = db.get(ExpenseRecurring, rec_id)
    if row is None or row.company_id != cid:
        raise HTTPException(404, "Recurring expense not found")
    month = _month_key(_date.today())
    if row.last_posted_month == month:
        raise HTTPException(409, "تم ترحيل المصروف المتكرر ده الشهر ده بالفعل")
    if not row.is_active:
        raise HTTPException(409, "المصروف المتكرر ده موقوف — شغّله الأول قبل الترحيل")
    method = db.get(PaymentMethod, row.payment_method_id) if row.payment_method_id else None
    if method is None:
        raise HTTPException(422, "This recurring expense has no payment method")
    data = ExpenseCreate(title=row.title, category=row.category, amount=row.amount, note=row.note,
                         payment_method_code=method.code, beneficiary=row.beneficiary, kind=row.kind,
                         pay_status=row.pay_status, branch_id=row.branch_id, brand_id=row.brand_id)
    exp = create_expense(data, request, db, user)
    row.last_posted_month = month
    log_audit(db, user=user, action="post", entity="expense_recurring", entity_id=row.id,
              after={"expense_id": exp.id, "month": month, "amount": str(exp.amount)}, request=request)
    db.commit()
    return {"expense_id": exp.id, "code": exp.code, "month": month, "amount": _money(exp.amount)}

import os
import uuid
from urllib.parse import quote

from fastapi import File, UploadFile


# ---- suppliers & payment claims (الموردون ومطالبات الدفع) ----
ALLOWED_CLAIM_FILES = {"image/jpeg", "image/png", "image/webp", "image/gif", "application/pdf"}
MAX_CLAIM_FILE_BYTES = 10 * 1024 * 1024


def _claims_root() -> str:
    """The same attachment root the purchases use: next to the database file, i.e. inside the
    per-user app-data folder. A claim's file lives under attachments/claims/<id>/."""
    env = os.environ.get("MAM_ATTACHMENT_DIR")
    if env:
        return env
    try:
        from app.core.database import engine
        db = engine.url.database if engine.dialect.name == "sqlite" else None
        if db:
            return os.path.join(os.path.dirname(os.path.abspath(db)), "attachments")
    except Exception:
        pass
    return "attachments"


def _claim_dir(claim_id: int) -> str:
    return os.path.join(_claims_root(), "claims", str(claim_id))


def _claim_out(db: Session, c: SupplierClaim) -> dict:
    sup = db.get(Supplier, c.supplier_id)
    exp = db.get(Expense, c.paid_expense_id) if c.paid_expense_id else None
    return {"id": c.id, "supplier_id": c.supplier_id, "supplier_name": sup.name if sup else "",
            "amount": _money(c.amount), "claim_date": c.claim_date.isoformat(),
            "due_date": c.due_date.isoformat() if c.due_date else None,
            "description": c.description, "category": c.category, "status": c.status,
            "paid_at": c.paid_at, "paid_expense_id": c.paid_expense_id,
            "paid_expense_code": exp.code if exp else None,
            "attachment": ({"filename": c.attachment_filename, "mime": c.attachment_mime,
                            "size": c.attachment_size,
                            "url": f"/api/v1/supplier-claims/{c.id}/attachment/file"}
                           if c.attachment_stored_name else None)}


@router.get("/supplier-claims")
def list_claims(month: str | None = None, supplier_id: int | None = None,
                db: Session = Depends(get_db), user: User = Depends(EXP_VIEW)):
    """Claims for ONE month (the window is stated on screen), plus the real debt: every open
    claim regardless of its date. Each total is the sum of its own list, never of a mix."""
    cid = _company_id(db)
    m = _budget_month(month)
    q = select(SupplierClaim).where(SupplierClaim.company_id == cid)
    if supplier_id:
        q = q.where(SupplierClaim.supplier_id == supplier_id)
    rows = db.scalars(q.order_by(SupplierClaim.claim_date, SupplierClaim.id)).all()
    in_month = [c for c in rows if _month_key(c.claim_date) == m]
    open_all = [c for c in rows if c.status == "open"]
    listed = [_claim_out(db, c) for c in in_month]
    return {"month": m, "claims": listed,
            "total": _money(sum((c.amount for c in in_month), Decimal(0))),
            "count": len(listed),
            "paid_in_month": _money(sum((c.amount for c in in_month if c.status == "paid"), Decimal(0))),
            "open_in_month": _money(sum((c.amount for c in in_month if c.status == "open"), Decimal(0))),
            "open_all_total": _money(sum((c.amount for c in open_all), Decimal(0))),
            "open_all_count": len(open_all)}


@router.get("/expenses/suppliers")
def supplier_overview(month: str | None = None, db: Session = Depends(get_db), user: User = Depends(EXP_VIEW)):
    """What is owed per supplier: opening balance plus the claims still open. Suppliers are real
    records the shop creates; nothing is seeded."""
    cid = _company_id(db)
    m = _budget_month(month)
    sups = db.scalars(select(Supplier).where(Supplier.company_id == cid).order_by(Supplier.name)).all()
    claims = db.scalars(select(SupplierClaim).where(SupplierClaim.company_id == cid)).all()
    out = []
    # الدفتر هو الأصل: 2000 عليه الرصيد الافتتاحي (بقى بيترحّل قيد) + المشتريات الآجلة - المدفوع له.
    # قبل كده كان الرقم بيتجمع من الخانة المكتوبة + المطالبات، فبعد ما يتدفع للمورد كان بيفضل ظاهر عليه.
    book = dict(db.execute(select(JournalLine.supplier_id,
                                  func.coalesce(func.sum(JournalLine.credit - JournalLine.debit), 0))
                           .join(Account, Account.id == JournalLine.account_id)
                           .where(Account.code == "2000", JournalLine.supplier_id.is_not(None))
                           .group_by(JournalLine.supplier_id)).all())
    for s in sups:
        mine = [c for c in claims if c.supplier_id == s.id]
        open_mine = [c for c in mine if c.status == "open"]
        owed = _money(max(Decimal(0), Decimal(str(book.get(s.id, 0) or 0)))
                      + sum((c.amount for c in open_mine), Decimal(0)))
        out.append({"id": s.id, "code": s.code, "name": s.name, "phone": s.phone, "note": s.note,
                    "is_active": s.is_active, "opening_balance": _money(Decimal(str(s.opening_balance or 0))),
                    "open_claims": len(open_mine), "owed": owed,
                    "claims_in_month": len([c for c in mine if _month_key(c.claim_date) == m]),
                    "paid_total": _money(sum((c.amount for c in mine if c.status == "paid"), Decimal(0)))})
    return {"month": m, "suppliers": out,
            "owed_total": _money(sum((x["owed"] for x in out), Decimal(0))),
            "open_claims": sum((x["open_claims"] for x in out), 0)}


def _claim_fields(db: Session, cid: int, data: dict, row: SupplierClaim | None) -> SupplierClaim:
    if row is None or "supplier_id" in data:
        try:
            sid = int(data.get("supplier_id") or 0)
        except Exception:
            raise HTTPException(422, "Supplier is required")
        sup = db.get(Supplier, sid)
        if sup is None or sup.company_id != cid:
            raise HTTPException(422, "Supplier not found")
    if row is None or "amount" in data:
        try:
            amount = _money(Decimal(str(data.get("amount", 0))))
        except Exception:
            raise HTTPException(422, "Amount must be a number")
        if amount <= 0:
            raise HTTPException(422, "Amount must be more than zero")
    if row is None or "claim_date" in data:
        try:
            claim_date = _date.fromisoformat(str(data.get("claim_date") or _date.today().isoformat()))
        except Exception:
            raise HTTPException(422, "Claim date must be a date")
    if row is None:
        row = SupplierClaim(company_id=cid, supplier_id=sid, amount=amount, claim_date=claim_date,
                            description=(str(data.get("description") or "").strip() or None),
                            category=(str(data.get("category") or "").strip() or None),
                            created_by_id=None)
        row.status = "open"
    else:
        if "supplier_id" in data:
            row.supplier_id = sid
        if "amount" in data:
            row.amount = amount
        if "claim_date" in data:
            row.claim_date = claim_date
        if "description" in data:
            row.description = (str(data.get("description") or "").strip() or None)
        if "category" in data:
            row.category = (str(data.get("category") or "").strip() or None)
    if "due_date" in data:
        raw = data.get("due_date")
        try:
            row.due_date = _date.fromisoformat(str(raw)) if raw else None
        except Exception:
            raise HTTPException(422, "Due date must be a date")
    return row


@router.post("/supplier-claims", status_code=201)
def create_claim(data: dict, request: Request, db: Session = Depends(get_db), user: User = Depends(EXP_CREATE)):
    """Record what a supplier claims. Nothing is paid here and no expense is created: a claim is
    a debt until it is paid."""
    cid = _company_id(db)
    row = _claim_fields(db, cid, data, None)
    row.created_by_id = user.id
    flush_or_409(db, row)
    log_audit(db, user=user, action="create", entity="supplier_claims", entity_id=row.id,
              after=snapshot(row), request=request)
    db.commit()
    return _claim_out(db, row)


@router.patch("/supplier-claims/{claim_id}")
def update_claim(claim_id: int, data: dict, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(EXP_CREATE)):
    cid = _company_id(db)
    row = db.get(SupplierClaim, claim_id)
    if row is None or row.company_id != cid:
        raise HTTPException(404, "Claim not found")
    if row.status == "paid":
        raise HTTPException(409, "المطالبة مدفوعة — مش بتتعدل بعد الدفع")
    before = snapshot(row)
    _claim_fields(db, cid, data, row)
    log_audit(db, user=user, action="update", entity="supplier_claims", entity_id=row.id,
              before=before, after=snapshot(row), request=request)
    db.commit()
    return _claim_out(db, row)


@router.delete("/supplier-claims/{claim_id}")
def delete_claim(claim_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(EXP_CREATE)):
    """Remove a claim that was recorded by mistake. A paid claim cannot be removed: it produced
    an expense, and that expense is reversed through the expense screens, never by deleting."""
    cid = _company_id(db)
    row = db.get(SupplierClaim, claim_id)
    if row is None or row.company_id != cid:
        raise HTTPException(404, "Claim not found")
    if row.status == "paid":
        raise HTTPException(409, "المطالبة مدفوعة وفيها مصروف مرحّل — مش بتتحذف")
    before = snapshot(row)
    db.delete(row)
    log_audit(db, user=user, action="delete", entity="supplier_claims", entity_id=claim_id,
              before=before, after=None, request=request)
    db.commit()
    return {"deleted": claim_id}


@router.post("/supplier-claims/{claim_id}/pay", status_code=201)
def pay_claim(claim_id: int, data: dict, request: Request, db: Session = Depends(get_db),
              user: User = Depends(EXP_CREATE)):
    """Paying a claim posts a real expense through the same path as any other expense, so the
    treasury or wallet, the P&L, the budgets and the reports treat it the same. The claim closes
    with the expense code it produced, and paying it twice is refused."""
    cid = _company_id(db)
    row = db.get(SupplierClaim, claim_id)
    if row is None or row.company_id != cid:
        raise HTTPException(404, "Claim not found")
    if row.status == "paid":
        raise HTTPException(409, "المطالبة دي مدفوعة بالفعل")
    sup = db.get(Supplier, row.supplier_id)
    if sup is None:
        raise HTTPException(422, "Supplier not found")
    method_code = str(data.get("payment_method_code") or "cash")
    body = ExpenseCreate(title=(row.description or f"سداد مطالبة {sup.name}")[:200],
                         category=row.category, amount=row.amount,
                         note=(f"سداد مطالبة مورد: {sup.name}"), payment_method_code=method_code,
                         beneficiary=sup.name, kind="operational", pay_status="paid",
                         wallet_id=data.get("wallet_id"))
    exp = create_expense(body, request, db, user)
    row.status = "paid"
    row.paid_expense_id = exp.id
    row.paid_at = datetime.now(timezone.utc)
    log_audit(db, user=user, action="pay", entity="supplier_claims", entity_id=row.id,
              after={"expense_id": exp.id, "code": exp.code, "amount": str(exp.amount)}, request=request)
    db.commit()
    return {"claim": _claim_out(db, row), "expense_id": exp.id, "code": exp.code,
            "amount": _money(exp.amount)}


@router.post("/supplier-claims/{claim_id}/attachment", status_code=201)
async def upload_claim_attachment(claim_id: int, request: Request, file: UploadFile = File(...),
                                  db: Session = Depends(get_db), user: User = Depends(EXP_CREATE)):
    """The claim's paper (invoice, receipt, photo) in the same attachment storage the purchases
    use: same file types, same size cap, same folder root, reachable only through the API."""
    cid = _company_id(db)
    row = db.get(SupplierClaim, claim_id)
    if row is None or row.company_id != cid:
        raise HTTPException(404, "Claim not found")
    mime = (file.content_type or "").lower()
    if mime not in ALLOWED_CLAIM_FILES:
        raise HTTPException(422, "Only a PDF file or an image can be attached")
    data = await file.read()
    if not data:
        raise HTTPException(422, "The file is empty")
    if len(data) > MAX_CLAIM_FILE_BYTES:
        raise HTTPException(422, "The file is larger than 10 MB")
    folder = _claim_dir(claim_id)
    os.makedirs(folder, exist_ok=True)
    name = uuid.uuid4().hex
    with open(os.path.join(folder, name), "wb") as fh:
        fh.write(data)
    row.attachment_filename = (file.filename or "attachment")[:255]
    row.attachment_mime = mime
    row.attachment_size = len(data)
    row.attachment_stored_name = name
    log_audit(db, user=user, action="attach", entity="supplier_claims", entity_id=row.id,
              after={"filename": row.attachment_filename}, request=request)
    db.commit()
    return _claim_out(db, row)


@router.get("/supplier-claims/{claim_id}/attachment/file")
def download_claim_attachment(claim_id: int, db: Session = Depends(get_db), user: User = Depends(EXP_VIEW)):
    cid = _company_id(db)
    row = db.get(SupplierClaim, claim_id)
    if row is None or row.company_id != cid or not row.attachment_stored_name:
        raise HTTPException(404, "Attachment not found")
    path = os.path.join(_claim_dir(claim_id), row.attachment_stored_name)
    if not os.path.isfile(path):
        raise HTTPException(404, "Attachment not found")
    with open(path, "rb") as fh:
        fname = row.attachment_filename or "attachment"
        disp = f"inline; filename=\"attachment\"; filename*=UTF-8''{quote(fname)}"
        return Response(fh.read(), media_type=row.attachment_mime or "application/octet-stream",
                        headers={"Content-Disposition": disp})


# ---- employee custody (عهد الموظفين) ----
from app.models import PaymentMethod
def _custody_dir(row_id: int) -> str:
    return os.path.join(_claims_root(), "custody", str(row_id))


def _custody_settled(db: Session, custody_id: int) -> Decimal:
    rows = db.scalars(select(CustodySettlement).where(CustodySettlement.custody_id == custody_id)).all()
    return _money(sum((s.amount for s in rows), Decimal(0)))


def _custody_out(db: Session, c: EmployeeCustody, names: dict[int, str],
                 settles: list[CustodySettlement], methods: dict[int, str]) -> dict:
    mine = sorted([s for s in settles if s.custody_id == c.id], key=lambda s: (s.settled_on, s.id))
    settled = _money(sum((s.amount for s in mine), Decimal(0)))
    return {"id": c.id, "user_id": c.user_id, "employee": names.get(c.user_id) or f"#{c.user_id}",
            "amount": _money(c.amount), "settled": settled,
            "outstanding": _money(c.amount - settled),
            "custody_date": c.custody_date.isoformat(),
            "source": methods.get(c.payment_method_id) or "—",
            "description": c.description, "note": c.note,
            "settlements": [{"id": s.id, "amount": _money(s.amount), "settled_on": s.settled_on.isoformat(),
                             "note": s.note, "by": names.get(s.created_by_id) or "—"} for s in mine],
            "attachment": ({"filename": c.attachment_filename, "mime": c.attachment_mime,
                            "size": c.attachment_size, "url": f"/api/v1/custodies/{c.id}/attachment/file"}
                           if c.attachment_stored_name else None)}


@router.get("/custodies")
def list_custodies(month: str | None = None, db: Session = Depends(get_db), user: User = Depends(EXP_VIEW)):
    """The window is stated on screen: the list is one month of hand-overs, while the outstanding
    figures are every custody that still has money on it, whatever its date. A fully settled
    custody is never counted as outstanding."""
    from app.models import PaymentMethod
    cid = _company_id(db)
    m = _budget_month(month)
    rows = db.scalars(select(EmployeeCustody).where(EmployeeCustody.company_id == cid)
                      .order_by(EmployeeCustody.custody_date, EmployeeCustody.id)).all()
    settles = db.scalars(select(CustodySettlement).where(CustodySettlement.company_id == cid)).all()
    names = _user_names(db)
    methods = {x.id: (x.name_ar or x.code) for x in db.scalars(select(PaymentMethod))}
    in_month = [c for c in rows if _month_key(c.custody_date) == m]
    items = [_custody_out(db, c, names, list(settles), methods) for c in in_month]
    open_rows = [c for c in rows if _custody_settled(db, c.id) < c.amount]
    per_emp: dict[int, dict] = {}
    for c in open_rows:
        out = _money(c.amount - _custody_settled(db, c.id))
        e = per_emp.setdefault(c.user_id, {"user_id": c.user_id, "name": names.get(c.user_id) or f"#{c.user_id}",
                                           "outstanding": Decimal(0), "open_count": 0})
        e["outstanding"] += out
        e["open_count"] += 1
    employees = [{"user_id": e["user_id"], "name": e["name"], "outstanding": _money(e["outstanding"]),
                  "open_count": e["open_count"]} for e in per_emp.values()]
    employees.sort(key=lambda x: -x["outstanding"])
    settled_month = _money(sum((s.amount for s in settles if _month_key(s.settled_on) == m), Decimal(0)))
    return {"month": m, "items": items, "count": len(items),
            "handed_in_month": _money(sum((c.amount for c in in_month), Decimal(0))),
            "settled_in_month": settled_month,
            "outstanding_total": _money(sum((e["outstanding"] for e in employees), Decimal(0))),
            "outstanding_count": len(open_rows),
            "employees": employees}


def _custody_source(db: Session, cid: int, method_code: str, wallet_id: int | None) -> tuple[PaymentMethod, int | None]:
    from app.services.posting import resolve_wallet
    method = method_by_code(db, cid, method_code or "cash")
    return method, resolve_wallet(db, cid, method, wallet_id)


@router.post("/custodies", status_code=201)
def create_custody(data: dict, request: Request, db: Session = Depends(get_db), user: User = Depends(EXP_CREATE)):
    """Hand money to an employee. It is an advance on 1400, not an expense: the treasury drops by
    the amount and the employee owes it until it is settled."""
    cid = _company_id(db)
    try:
        emp_id = int(data.get("user_id") or 0)
    except Exception:
        raise HTTPException(422, "Employee is required")
    emp = db.get(User, emp_id)
    if emp is None:
        raise HTTPException(422, "Employee not found")
    try:
        amount = _money(Decimal(str(data.get("amount", 0))))
    except Exception:
        raise HTTPException(422, "Amount must be a number")
    if amount <= 0:
        raise HTTPException(422, "Amount must be more than zero")
    try:
        when = _date.fromisoformat(str(data.get("custody_date") or _date.today().isoformat()))
    except Exception:
        raise HTTPException(422, "Date must be a date")
    method, wallet_id = _custody_source(db, cid, str(data.get("payment_method_code") or "cash"), data.get("wallet_id"))
    row = EmployeeCustody(company_id=cid, user_id=emp.id, amount=amount, custody_date=when,
                          payment_method_id=method.id, wallet_id=wallet_id,
                          description=(str(data.get("description") or "").strip() or None),
                          note=(str(data.get("note") or "").strip() or None),
                          created_by_id=user.id)
    flush_or_409(db, row)
    post_entry(db, company_id=cid, entry_date=when,
               lines=[Line("1400", debit=amount), Line(method.account_id, credit=amount)],
               source_type="employee_custody", source_id=row.id,
               memo=f"عهدة {emp.full_name or emp.username}", user_id=user.id)
    log_audit(db, user=user, action="create", entity="employee_custodies", entity_id=row.id,
              after=snapshot(row), request=request)
    db.commit()
    return _custody_out(db, row, _user_names(db), [], {})


@router.patch("/custodies/{custody_id}")
def update_custody(custody_id: int, data: dict, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(EXP_CREATE)):
    """Edit a hand-over. The amount can never go under what was already settled, and a change in
    amount posts the difference, so the treasury and 1400 always match the record."""
    cid = _company_id(db)
    row = db.get(EmployeeCustody, custody_id)
    if row is None or row.company_id != cid:
        raise HTTPException(404, "Custody not found")
    before = snapshot(row)
    settled = _custody_settled(db, row.id)
    if "amount" in data:
        try:
            amount = _money(Decimal(str(data.get("amount", 0))))
        except Exception:
            raise HTTPException(422, "Amount must be a number")
        if amount <= 0:
            raise HTTPException(422, "Amount must be more than zero")
        if amount < settled:
            raise HTTPException(409, "المبلغ الجديد أقل من اللي اتسدد بالفعل — مش ينفع")
        delta = _money(amount - row.amount)
        if delta:
            method = db.get(PaymentMethod, row.payment_method_id) if row.payment_method_id else None
            if method is None:
                raise HTTPException(422, "This custody has no payment source")
            lines = ([Line("1400", debit=delta), Line(method.account_id, credit=delta)] if delta > 0
                     else [Line(method.account_id, debit=-delta), Line("1400", credit=-delta)])
            post_entry(db, company_id=cid, entry_date=row.custody_date, lines=lines,
                       source_type="employee_custody_edit", source_id=row.id,
                       memo=f"تعديل عهدة #{row.id}", user_id=user.id)
        row.amount = amount
    if "custody_date" in data:
        try:
            row.custody_date = _date.fromisoformat(str(data.get("custody_date")))
        except Exception:
            raise HTTPException(422, "Date must be a date")
    if "description" in data:
        row.description = (str(data.get("description") or "").strip() or None)
    if "note" in data:
        row.note = (str(data.get("note") or "").strip() or None)
    if "user_id" in data:
        emp = db.get(User, int(data.get("user_id") or 0))
        if emp is None:
            raise HTTPException(422, "Employee not found")
        row.user_id = emp.id
    log_audit(db, user=user, action="update", entity="employee_custodies", entity_id=row.id,
              before=before, after=snapshot(row), request=request)
    db.commit()
    return _custody_out(db, row, _user_names(db), [], {})


@router.post("/custodies/{custody_id}/settlements", status_code=201)
def settle_custody(custody_id: int, data: dict, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(EXP_CREATE)):
    """The employee returns part or all of it. The money goes back into the SAME source it came
    from, and returning more than what is outstanding is refused."""
    cid = _company_id(db)
    row = db.get(EmployeeCustody, custody_id)
    if row is None or row.company_id != cid:
        raise HTTPException(404, "Custody not found")
    settled = _custody_settled(db, row.id)
    outstanding = _money(row.amount - settled)
    if outstanding <= 0:
        raise HTTPException(409, "العهدة دي مسددة بالكامل — مفيش باقي عليها")
    try:
        amount = _money(Decimal(str(data.get("amount", 0))))
    except Exception:
        raise HTTPException(422, "Amount must be a number")
    if amount <= 0:
        raise HTTPException(422, "Amount must be more than zero")
    if amount > outstanding:
        raise HTTPException(409, f"المبلغ أكبر من المتبقي على العهدة ({outstanding}) — راجع المبلغ")
    try:
        when = _date.fromisoformat(str(data.get("settled_on") or _date.today().isoformat()))
    except Exception:
        raise HTTPException(422, "Date must be a date")
    method = db.get(PaymentMethod, row.payment_method_id) if row.payment_method_id else None
    if method is None:
        raise HTTPException(422, "This custody has no payment source")
    s = CustodySettlement(company_id=cid, custody_id=row.id, amount=amount, settled_on=when,
                          note=(str(data.get("note") or "").strip() or None), created_by_id=user.id)
    flush_or_409(db, s)
    post_entry(db, company_id=cid, entry_date=when,
               lines=[Line(method.account_id, debit=amount), Line("1400", credit=amount)],
               source_type="custody_settlement", source_id=s.id,
               memo=f"تسوية عهدة #{row.id}", user_id=user.id)
    log_audit(db, user=user, action="settle", entity="employee_custodies", entity_id=row.id,
              after={"settlement_id": s.id, "amount": str(amount), "settled_on": when.isoformat()},
              request=request)
    db.commit()
    mine = db.scalars(select(CustodySettlement).where(CustodySettlement.custody_id == row.id)).all()
    return _custody_out(db, row, _user_names(db), list(mine), {})


@router.post("/custodies/{custody_id}/attachment", status_code=201)
async def upload_custody_attachment(custody_id: int, request: Request, file: UploadFile = File(...),
                                    db: Session = Depends(get_db), user: User = Depends(EXP_CREATE)):
    """The signed paper for the hand-over, in the same attachment storage the purchases use."""
    cid = _company_id(db)
    row = db.get(EmployeeCustody, custody_id)
    if row is None or row.company_id != cid:
        raise HTTPException(404, "Custody not found")
    mime = (file.content_type or "").lower()
    if mime not in ALLOWED_CLAIM_FILES:
        raise HTTPException(422, "Only a PDF file or an image can be attached")
    data = await file.read()
    if not data:
        raise HTTPException(422, "The file is empty")
    if len(data) > MAX_CLAIM_FILE_BYTES:
        raise HTTPException(422, "The file is larger than 10 MB")
    folder = _custody_dir(custody_id)
    os.makedirs(folder, exist_ok=True)
    name = uuid.uuid4().hex
    with open(os.path.join(folder, name), "wb") as fh:
        fh.write(data)
    row.attachment_filename = (file.filename or "attachment")[:255]
    row.attachment_mime = mime
    row.attachment_size = len(data)
    row.attachment_stored_name = name
    log_audit(db, user=user, action="attach", entity="employee_custodies", entity_id=row.id,
              after={"filename": row.attachment_filename}, request=request)
    db.commit()
    return _custody_out(db, row, _user_names(db), [], {})


@router.get("/custodies/{custody_id}/attachment/file")
def download_custody_attachment(custody_id: int, db: Session = Depends(get_db), user: User = Depends(EXP_VIEW)):
    cid = _company_id(db)
    row = db.get(EmployeeCustody, custody_id)
    if row is None or row.company_id != cid or not row.attachment_stored_name:
        raise HTTPException(404, "Attachment not found")
    path = os.path.join(_custody_dir(custody_id), row.attachment_stored_name)
    if not os.path.isfile(path):
        raise HTTPException(404, "Attachment not found")
    with open(path, "rb") as fh:
        fname = row.attachment_filename or "attachment"
        disp = f"inline; filename=\"attachment\"; filename*=UTF-8''{quote(fname)}"
        return Response(fh.read(), media_type=row.attachment_mime or "application/octet-stream",
                        headers={"Content-Disposition": disp})


# ---- staff expense claims (مصروفات الموظفين) ----
def _staff_dir(row_id: int) -> str:
    return os.path.join(_claims_root(), "staff", str(row_id))


def _staff_out(db: Session, e: Expense, names: dict[int, str]) -> dict:
    return {"id": e.id, "code": e.code or f"EXP-{e.created_at.year}-{e.id}",
            "staff_user_id": e.staff_user_id, "employee": names.get(e.staff_user_id) or "—",
            "title": e.title, "category": e.category, "amount": _money(e.amount),
            "claim_date": e.created_at.date().isoformat(),
            "description": e.note, "pay_status": e.pay_status,
            "decision_note": e.decision_note, "decider": names.get(e.decided_by_id) if e.decided_by_id else None,
            "decided_at": e.decided_at.isoformat() if e.decided_at else None,
            "paid": e.pay_status == "paid",
            "attachment": ({"filename": e.attachment_filename, "mime": e.attachment_mime,
                            "size": e.attachment_size, "url": f"/api/v1/staff-claims/{e.id}/attachment/file"}
                           if e.attachment_stored_name else None)}


@router.get("/staff-claims")
def list_staff_claims(month: str | None = None, db: Session = Depends(get_db), user: User = Depends(EXP_VIEW)):
    """A staff claim is an ordinary expense with the employee marked on it, so it goes through the
    SAME approval step. The window is stated: the list is one month of claims, while what the shop
    owes the employee (approved and still unpaid) is every such claim whatever its date. That
    figure is NOT the custody figure; both are returned and labelled apart."""
    cid = _company_id(db)
    m = _budget_month(month)
    rows = db.scalars(select(Expense).where(Expense.company_id == cid, Expense.status != "voided",
                                            Expense.staff_user_id.is_not(None))
                      .order_by(Expense.id)).all()
    names = _user_names(db)
    in_month = [e for e in rows if _month_key(e.created_at.date()) == m]
    items = [_staff_out(db, e, names) for e in in_month]
    owed_rows = [e for e in rows if e.pay_status == "approved"]
    per_emp: dict[int, dict] = {}
    for e in owed_rows:
        x = per_emp.setdefault(e.staff_user_id, {"user_id": e.staff_user_id,
                                                 "name": names.get(e.staff_user_id) or "—",
                                                 "owed": Decimal(0), "count": 0})
        x["owed"] += e.amount
        x["count"] += 1
    employees = [{"user_id": x["user_id"], "name": x["name"], "owed": _money(x["owed"]),
                  "count": x["count"]} for x in per_emp.values()]
    employees.sort(key=lambda x: -x["owed"])
    custody = list_custodies(month=m, db=db, user=user)
    return {"month": m, "items": items, "count": len(items),
            "total_in_month": _money(sum((e.amount for e in in_month), Decimal(0))),
            "paid_in_month": _money(sum((e.amount for e in in_month if e.pay_status == "paid"), Decimal(0))),
            "approved_unpaid_in_month": _money(sum((e.amount for e in in_month if e.pay_status == "approved"), Decimal(0))),
            "pending_in_month": _money(sum((e.amount for e in in_month if e.pay_status == "pending"), Decimal(0))),
            "rejected_in_month": _money(sum((e.amount for e in in_month if e.pay_status == "rejected"), Decimal(0))),
            "owed_to_staff_total": _money(sum((x["owed"] for x in employees), Decimal(0))),
            "owed_to_staff_count": len(owed_rows),
            "employees": employees,
            "custody_outstanding_total": custody["outstanding_total"],
            "custody_employees": custody["employees"]}


@router.post("/staff-claims", status_code=201)
def create_staff_claim(data: dict, request: Request, db: Session = Depends(get_db),
                       user: User = Depends(EXP_CREATE)):
    """An employee's claim: recorded as an expense that needs approval, with the employee marked
    on it. Nothing is paid here and nothing reaches the treasury until it is approved and paid."""
    cid = _company_id(db)
    try:
        emp_id = int(data.get("user_id") or 0)
    except Exception:
        raise HTTPException(422, "Employee is required")
    emp = db.get(User, emp_id)
    if emp is None:
        raise HTTPException(422, "Employee not found")
    try:
        amount = _money(Decimal(str(data.get("amount", 0))))
    except Exception:
        raise HTTPException(422, "Amount must be a number")
    if amount <= 0:
        raise HTTPException(422, "Amount must be more than zero")
    method, wallet_id = _custody_source(db, cid, str(data.get("payment_method_code") or "cash"), data.get("wallet_id"))
    desc = (str(data.get("description") or "").strip() or None)
    exp = Expense(company_id=cid, title=(desc or f"مطالبة مصروف موظف - {emp.full_name or emp.username}")[:200],
                  category=(str(data.get("category") or "").strip() or None), amount=amount,
                  note=desc, payment_method_id=method.id, wallet_id=wallet_id, created_by_id=user.id,
                  beneficiary=(emp.full_name or emp.username), kind="operational", pay_status="pending",
                  staff_user_id=emp.id)
    flush_or_409(db, exp)
    db.refresh(exp)
    if not exp.code:
        exp.code = f"{_exp_settings(db)['prefix']}-{exp.created_at.year}-{exp.id}"
        db.flush()
    # nothing is posted here: a claim is not an expense until it is approved
    log_audit(db, user=user, action="create", entity="staff_claims", entity_id=exp.id,
              after=snapshot(exp), request=request)
    db.commit()
    return _staff_out(db, exp, _user_names(db))


@router.post("/staff-claims/{claim_id}/attachment", status_code=201)
async def upload_staff_attachment(claim_id: int, request: Request, file: UploadFile = File(...),
                                  db: Session = Depends(get_db), user: User = Depends(EXP_CREATE)):
    """The employee's receipt, in the same attachment storage the purchases use."""
    cid = _company_id(db)
    row = db.get(Expense, claim_id)
    if row is None or row.company_id != cid or row.staff_user_id is None:
        raise HTTPException(404, "Claim not found")
    mime = (file.content_type or "").lower()
    if mime not in ALLOWED_CLAIM_FILES:
        raise HTTPException(422, "Only a PDF file or an image can be attached")
    data = await file.read()
    if not data:
        raise HTTPException(422, "The file is empty")
    if len(data) > MAX_CLAIM_FILE_BYTES:
        raise HTTPException(422, "The file is larger than 10 MB")
    folder = _staff_dir(claim_id)
    os.makedirs(folder, exist_ok=True)
    name = uuid.uuid4().hex
    with open(os.path.join(folder, name), "wb") as fh:
        fh.write(data)
    row.attachment_filename = (file.filename or "attachment")[:255]
    row.attachment_mime = mime
    row.attachment_size = len(data)
    row.attachment_stored_name = name
    log_audit(db, user=user, action="attach", entity="staff_claims", entity_id=row.id,
              after={"filename": row.attachment_filename}, request=request)
    db.commit()
    return _staff_out(db, row, _user_names(db))


@router.get("/staff-claims/{claim_id}/attachment/file")
def download_staff_attachment(claim_id: int, db: Session = Depends(get_db), user: User = Depends(EXP_VIEW)):
    cid = _company_id(db)
    row = db.get(Expense, claim_id)
    if row is None or row.company_id != cid or not row.attachment_stored_name:
        raise HTTPException(404, "Attachment not found")
    path = os.path.join(_staff_dir(claim_id), row.attachment_stored_name)
    if not os.path.isfile(path):
        raise HTTPException(404, "Attachment not found")
    with open(path, "rb") as fh:
        fname = row.attachment_filename or "attachment"
        disp = f"inline; filename=\"attachment\"; filename*=UTF-8''{quote(fname)}"
        return Response(fh.read(), media_type=row.attachment_mime or "application/octet-stream",
                        headers={"Content-Disposition": disp})


@router.get("/accounting/pnl", response_model=PnlOut)
def pnl(db: Session = Depends(get_db), user: User = Depends(PNL_VIEW)):
    company_id = _company_id(db)
    lines = db.scalars(select(SalesInvoiceLine)
                       .join(SalesInvoice, SalesInvoice.id == SalesInvoiceLine.invoice_id)
                       .where(SalesInvoice.company_id == company_id, SalesInvoice.status == "posted")).all()
    revenue = Decimal(0)
    cogs = Decimal(0)
    uncosted_units = Decimal(0)
    uncosted_revenue = Decimal(0)
    discounts = db.scalar(select(func.coalesce(func.sum(SalesInvoice.discount), 0))
                          .where(SalesInvoice.company_id == company_id, SalesInvoice.status == "posted")) or Decimal(0)
    for line in lines:
        revenue += line.line_total
        # costed_qty x unit_cost was captured at posting from the moving-average pool;
        # the rest of the line had no cost basis and stays uncosted forever.
        costed = line.costed_qty if line.unit_cost is not None else Decimal(0)
        uncosted = line.qty - costed
        if costed:
            cogs += costed * line.unit_cost
        if uncosted:
            uncosted_units += uncosted
            uncosted_revenue += line.line_total * (uncosted / line.qty)
    # Sales returns take revenue back and put cost back: they are separate rows, never edits of the invoice.
    from app.models.returns import SalesReturn, SalesReturnLine
    ref, back = db.execute(
        select(func.coalesce(func.sum(SalesReturnLine.refund_amount), 0), func.coalesce(func.sum(SalesReturnLine.cost_amount), 0))
        .join(SalesReturn, SalesReturn.id == SalesReturnLine.return_id)
        .join(SalesInvoice, SalesInvoice.id == SalesReturn.invoice_id)
        .where(SalesReturn.company_id == company_id, SalesInvoice.status == "posted")).one()
    revenue = _money(revenue - discounts - Decimal(str(ref)))
    cogs = _money(cogs - Decimal(str(back)))
    # رقم واحد ومصدر واحد: P&L بياخد الإيراد والتكلفة من **الدفتر** (نفس قائمة الدخل بالظبط)،
    # مش من بنود الفواتير — عشان عقود بيع العربيات تدخل، والمرتجعات وعكوس البيع تتحسب مرة واحدة.
    from app.models import Account as _Acc2, JournalEntry as _JE2, JournalLine as _JL2
    def _ledger_amount(code: str, credit_normal: bool = True) -> Decimal:
        d, c = db.execute(select(func.coalesce(func.sum(_JL2.debit), 0), func.coalesce(func.sum(_JL2.credit), 0))
                          .join(_JE2, _JE2.id == _JL2.entry_id).join(_Acc2, _Acc2.id == _JL2.account_id)
                          .where(_JE2.company_id == company_id, _Acc2.code == code)).one()
        d, c = Decimal(str(d or 0)), Decimal(str(c or 0))
        return _money((c - d) if credit_normal else (d - c))
    ledger_revenue = _money(_ledger_amount("4000") - _ledger_amount("4100", credit_normal=False))
    ledger_cogs = _ledger_amount("5000", credit_normal=False)
    # استرجاع العربيات: عكس الإيراد (4100) وإيراد الاسترجاع (4950) من قيود الاسترجاع بس،
    # عشان يظهروا سطرين منفصلين وميتخلطوش مع مرتجعات المبيعات العادية.
    from app.models import Account, JournalEntry, JournalLine
    buy_returns = Decimal(0); buy_income = Decimal(0)
    for code, dr, cr in db.execute(select(Account.code, func.coalesce(func.sum(JournalLine.debit), 0),
                                          func.coalesce(func.sum(JournalLine.credit), 0))
                                   .join(Account, Account.id == JournalLine.account_id)
                                   .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                                   .where(JournalEntry.company_id == company_id,
                                          JournalEntry.source_type == "car_buyback",
                                          Account.code.in_(("4100", "4950")))
                                   .group_by(Account.code)).all():
        if code == "4100":
            buy_returns = _money(dr)
        else:
            buy_income = _money(cr)
    revenue = _money(revenue - buy_returns)
    expenses = _money(db.scalar(select(func.coalesce(func.sum(Expense.amount), 0))
                                .where(Expense.company_id == company_id, Expense.status == "posted",
                                       Expense.pay_status != "rejected", _booked_expense())) or Decimal(0))
    # الأرقام المعروضة من الدفتر؛ وأرقام بنود الفواتير بتفضل متاحة كتفصيل للمراجعة.
    gross = _money(ledger_revenue - ledger_cogs)
    return PnlOut(revenue=ledger_revenue, cogs=ledger_cogs, gross_profit=gross, expenses=expenses,
                  net_profit=_money(gross + buy_income - expenses), uncosted_units=uncosted_units,
                  uncosted_revenue=_money(uncosted_revenue),
                  buyback_returns=buy_returns, buyback_income=buy_income)


@router.get("/accounting/stock-valuation", response_model=StockValuationOut)
def stock_valuation(db: Session = Depends(get_db), user: User = Depends(COGS_VIEW)):
    company_id = _company_id(db)
    pools = _cost_pools(db)
    rows = db.execute(
        select(StockBalance.variant_id, func.sum(StockBalance.on_hand))
        .join(Warehouse, Warehouse.id == StockBalance.warehouse_id)
        .where(Warehouse.company_id == company_id)
        .group_by(StockBalance.variant_id)).all()
    lines: list[StockValuationLine] = []
    total = Decimal(0)
    uncosted = Decimal(0)
    for variant_id, on_hand in rows:
        if on_hand is None or on_hand <= 0:
            continue
        pool_qty, pool_value = pools.get(variant_id, (Decimal(0), Decimal(0)))
        costed = min(pool_qty, on_hand)  # invariant; clamp keeps this true already
        uncosted_here = on_hand - costed
        sku = db.scalar(select(ProductVariant.sku).where(ProductVariant.id == variant_id))
        if costed > 0:
            avg = pool_value / pool_qty if pool_qty else Decimal(0)
            value = _money(costed * avg)
            total += value
            lines.append(StockValuationLine(variant_id=variant_id, sku=sku, on_hand=on_hand,
                                            costed_qty=costed, avg_cost=_money(avg),
                                            value=value))
        if uncosted_here > 0:
            uncosted += uncosted_here
            if costed <= 0:
                lines.append(StockValuationLine(variant_id=variant_id, sku=sku,
                                                on_hand=on_hand, costed_qty=Decimal(0),
                                                avg_cost=Decimal(0), value=Decimal(0)))
    lines.sort(key=lambda l: l.variant_id)
    return StockValuationOut(lines=lines, total_value=_money(total), uncosted_units=uncosted)

@router.get("/expenses/{expense_id}")
def get_expense(expense_id: int, db: Session = Depends(get_db), user: User = Depends(EXP_VIEW)):
    """One expense with the names its printed sheet needs (branch, brand, payment method, shop).
    Read-only: the sheet prints exactly the stored row, never a recomputed figure."""
    from app.models import Brand, PaymentMethod
    cid = _company_id(db)
    e = db.get(Expense, expense_id)
    if e is None or e.company_id != cid:
        raise HTTPException(404, "Expense not found")
    method = db.get(PaymentMethod, e.payment_method_id) if e.payment_method_id else None
    branch = db.get(Branch, e.branch_id) if e.branch_id else None
    brand = db.get(Brand, e.brand_id) if e.brand_id else None
    company = db.get(Company, cid)
    tax_rate = Decimal(e.tax_rate or 0)
    tax_amount = _money(e.amount * tax_rate / 100) if tax_rate else _money(Decimal(0))
    return {
        "id": e.id, "code": e.code or f"EXP-{e.created_at.year}-{e.id}", "title": e.title,
        "category": e.category, "amount": _money(e.amount), "note": e.note,
        "beneficiary": e.beneficiary, "kind": e.kind, "pay_status": e.pay_status,
        "tax_rate": tax_rate, "tax_amount": tax_amount, "due_date": e.due_date,
        "date": e.created_at.date().isoformat(), "created_at": e.created_at,
        "status": e.status, "void_reason": e.void_reason,
        "payment_method_code": method.code if method else None,
        "payment_method_name": method.name_ar if method else None,
        "branch_name": branch.name if branch else None, "brand_name": brand.name if brand else None,
        "company_name": (company.display_name or company.name) if company else "",
        "replaced_by_id": e.replaced_by_id,
    }
