"""Accounting module: fiscal periods, cost centres, cheques, account statements and the
mapping of posting keys to accounts.

Everything reads the ledger that already exists. Nothing here re-posts a money document: a
closed period refuses new entries, and a cheque posts exactly once through post_entry.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from uuid import uuid4
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.models import (Account, Branch, Cheque, ChequeEvent, Company, CostCenter, Customer, FiscalPeriod,
                        FiscalYear, JournalEntry, JournalLine, PartyPayment, PaymentMethod, SalesInvoice,
                        PurchaseInvoice, Supplier, User)
from app.services.audit import log_audit
from app.services.ledger import Line, money, post_entry
from app.services.periods import period_for, seed_year

router = APIRouter(tags=["accounting-core"])

ACC_VIEW = require_permission("accounting.view", unrestricted=True)
ACC_POST = require_permission("accounting.post", unrestricted=True)


def _cid(db: Session) -> int:
    return db.scalar(select(Company.id).limit(1))


def _admin(db: Session, user: User) -> None:
    from app.api.admin_reset import _admin_ids
    if not user.is_active or user.id not in _admin_ids(db):
        raise HTTPException(403, "الشاشة دي للأدمن بس")


# ------------------------------------------------------------------ overview cards
@router.get("/accounting/overview")
def overview(start: date | None = None, end: date | None = None, db: Session = Depends(get_db),
             user: User = Depends(ACC_VIEW)):
    """The five numbers above the tabs: cash and banks, receivables, payables, cheques due this
    week and net profit for the period. All of them are read from posted lines."""
    cid = _cid(db)
    today = date.today()
    start = start or today.replace(day=1)
    end = end or today

    def balance(code: str) -> Decimal:
        acc = db.scalar(select(Account).where(Account.company_id == cid, Account.code == code))
        if acc is None:
            return Decimal(0)
        row = db.execute(select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
                         .where(JournalLine.account_id == acc.id)).one()
        return money(row[0] - row[1])

    cash_rows = db.execute(
        select(Account.code, func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
        .join(JournalLine, JournalLine.account_id == Account.id)
        .where(Account.company_id == cid, Account.is_cash_like.is_(True))
        .group_by(Account.code)).all()
    cash = sum((money(d - c) for _, d, c in cash_rows), Decimal(0))

    week_end = today.fromordinal(today.toordinal() + 7)
    due_week = db.execute(
        select(func.coalesce(func.sum(Cheque.amount), 0), func.count(Cheque.id))
        .where(Cheque.company_id == cid, Cheque.status.in_(("postdated", "in_collection")),
               Cheque.due_on >= today, Cheque.due_on <= week_end)).one()

    revenue = Decimal(0)
    expense = Decimal(0)
    rows = db.execute(
        select(Account.type, func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
        .join(JournalLine, JournalLine.account_id == Account.id)
        .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
        .where(Account.company_id == cid, Account.type.in_(("revenue", "expense")),
               JournalEntry.entry_date >= start, JournalEntry.entry_date <= end)
        .group_by(Account.type)).all()
    for typ, d, c in rows:
        if typ == "revenue":
            revenue += money(c - d)
        else:
            expense += money(d - c)

    return {"cash": cash, "receivables": balance("1200"), "payables": -balance("2000"),
            "cheques_due_week": money(due_week[0]), "cheques_due_week_count": int(due_week[1] or 0),
            "revenue": revenue, "expense": expense, "net_profit": money(revenue - expense),
            "period": {"start": start, "end": end}}


# ------------------------------------------------------------------ chart of accounts
@router.get("/accounting/chart")
def chart(q: str | None = None, db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    cid = _cid(db)
    stmt = select(Account).where(Account.company_id == cid)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Account.code.ilike(like), Account.name_ar.ilike(like), Account.name_en.ilike(like)))
    accounts = db.scalars(stmt.order_by(Account.code)).all()
    sums = {row[0]: (money(row[1]), money(row[2])) for row in db.execute(
        select(JournalLine.account_id, func.coalesce(func.sum(JournalLine.debit), 0),
               func.coalesce(func.sum(JournalLine.credit), 0)).group_by(JournalLine.account_id)).all()}
    names = {a.id: a.name_ar for a in accounts}
    out = []
    for a in accounts:
        d, c = sums.get(a.id, (Decimal(0), Decimal(0)))
        signed = money(d - c)
        shown = signed if a.normal_side == "debit" else money(-signed)
        out.append({"id": a.id, "code": a.code, "name_ar": a.name_ar, "name_en": a.name_en, "type": a.type,
                    "normal_side": a.normal_side, "parent_code": next((x.code for x in accounts if x.id == a.parent_id), None),
                    "parent_name": names.get(a.parent_id), "balance": shown, "debit": d, "credit": c,
                    "is_cash_like": a.is_cash_like, "is_system": a.is_system, "is_active": a.is_active,
                    "type_label": a.type_label, "normal_side_label": a.normal_side_label,
                    "source": a.source, "locked": a.locked})
    return {"accounts": out}


class AccountPatch(BaseModel):
    """كل حاجة في دليل الحسابات قابلة للتعديل: الكود، الاسم، النوع، طبيعة الرصيد، الأب، والتشغيل.
    القيود الوحيدة على الصحة المحاسبية: كود مكرر، وحساب مستخدم في قيود ما يتشالش."""
    model_config = ConfigDict(extra="forbid")
    code: str | None = Field(default=None, min_length=2, max_length=20)
    name_ar: str | None = Field(default=None, max_length=200)
    name_en: str | None = Field(default=None, max_length=200)
    type: str | None = None
    normal_side: str | None = None
    parent_code: str | None = Field(default=None, max_length=20)
    type_label: str | None = Field(default=None, max_length=60)
    normal_side_label: str | None = Field(default=None, max_length=60)
    is_active: bool | None = None
    is_cash_like: bool | None = None


@router.patch("/accounting/chart/{account_id}")
def patch_account(account_id: int, data: AccountPatch, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(ACC_POST)):
    _admin(db, user)
    acc = db.get(Account, account_id)
    if acc is None:
        raise HTTPException(404, "الحساب مش موجود")
    before = {"code": acc.code, "name_ar": acc.name_ar, "name_en": acc.name_en, "type": acc.type,
              "normal_side": acc.normal_side, "is_active": acc.is_active}
    cid = acc.company_id
    if data.code is not None:
        code = data.code.strip()
        if not re.fullmatch(r"[0-9A-Za-z\-]+", code):
            raise HTTPException(422, "كود الحساب: حروف وأرقام وشرطات بس")
        if db.scalar(select(Account.id).where(Account.company_id == cid, Account.code == code, Account.id != acc.id)):
            raise HTTPException(409, f"الكود {code} مستخدم لحساب تاني")
        acc.code = code
    if data.type is not None:
        if data.type not in ("asset", "liability", "equity", "revenue", "expense"):
            raise HTTPException(422, "نوع الحساب لازم أصل أو التزام أو حقوق ملكية أو إيراد أو مصروف")
        acc.type = data.type
    if data.parent_code is not None:
        if data.parent_code.strip() == "":
            acc.parent_id = None
        else:
            parent = db.scalar(select(Account).where(Account.company_id == cid, Account.code == data.parent_code.strip()))
            if parent is None:
                raise HTTPException(422, "الحساب الأب مش موجود")
            if parent.id == acc.id:
                raise HTTPException(422, "الحساب ما يبقاش أب لنفسه")
            acc.parent_id = parent.id
    if data.is_cash_like is not None:
        acc.is_cash_like = data.is_cash_like
    if data.normal_side is not None:
        if data.normal_side not in ("debit", "credit"):
            raise HTTPException(422, "طبيعة الرصيد لازم مدين أو دائن")
        acc.normal_side = data.normal_side
    if data.type_label is not None:
        acc.type_label = data.type_label.strip() or None
    if data.normal_side_label is not None:
        acc.normal_side_label = data.normal_side_label.strip() or None
    if data.name_ar:
        acc.name_ar = data.name_ar.strip()
    if data.name_en:
        acc.name_en = data.name_en.strip()
    if data.is_active is not None:
        if not data.is_active:
            used = db.scalar(select(func.count(JournalLine.id)).where(JournalLine.account_id == acc.id))
            if used:
                raise HTTPException(400, f"الحساب مستخدم في {used} سطر قيد — ما يتشالش، اقفله أو غيّر اسمه")
            from app.models import AccountMapping
            mapped = db.scalar(select(AccountMapping.key).where(AccountMapping.company_id == cid,
                                                                AccountMapping.account_id == acc.id))
            if mapped:
                raise HTTPException(400, f"الحساب مربوط بمفتاح ترحيل ({mapped}) — غيّر الربط الأول")
        acc.is_active = data.is_active
    # أي تعديل من المستخدم يقفل الحساب: البروفايل ما بيغيّرش اللي هو عمله
    acc.locked = "user"
    if acc.source == "seed":
        acc.source = "user"
    log_audit(db, user=user, action="account.update", entity="accounts", entity_id=acc.id,
              before=before, after=data.model_dump(exclude_none=True), request=request)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ journal entries
SOURCE_URLS = {
    "sales_invoice": "/invoices", "purchase_invoice": "/purchases", "expense": "/expenses",
    "customer_receipt": "/collect", "supplier_payment": "/suppliers", "sales_return": "/returns",
    "purchase_return": "/purchases", "car_purchase": "/cars", "car_sale": "/invoices",
    "car_expense": "/cars", "payroll_entry": "/hr", "asset": "/assets", "manual": "/journal",
}


@router.get("/accounting/entries")
def entries(start: date | None = None, end: date | None = None, status: str | None = None,
            q: str | None = None, account: str | None = None, source_type: str | None = None,
            limit: int = 50, offset: int = 0,
            db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    """دفتر اليومية: كل قيد مرحّل من أي عملية، بفلترة بالفترة والحساب والمصدر والبحث.

    فلتر الحساب بيجيب القيود اللي فيها سطر على الحساب ده، وبيرجّع القيد كامل (كل سطوره) عشان
    المدين والدائن يفضلوا متساويين — ده دفتر يومية، مش كشف حساب.
    """
    stmt = select(JournalEntry)
    if start:
        stmt = stmt.where(JournalEntry.entry_date >= start)
    if end:
        stmt = stmt.where(JournalEntry.entry_date <= end)
    if status:
        stmt = stmt.where(JournalEntry.status == status)
    if source_type:
        stmt = stmt.where(JournalEntry.source_type == source_type)
    if account:
        code = account.strip()
        stmt = stmt.where(JournalEntry.id.in_(
            select(JournalLine.entry_id).join(Account, Account.id == JournalLine.account_id)
            .where(Account.code == code)))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(JournalEntry.memo.ilike(like), JournalEntry.number.ilike(like),
                              JournalEntry.source_type.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    # مجاميع الفترة كلها (مش الصفحة): المدين والدائن لازم يتساووا — ده اللي بيتأكد منه المحاسب
    tot_d, tot_c = db.execute(
        select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
        .where(JournalLine.entry_id.in_(stmt.with_only_columns(JournalEntry.id)))).one()
    rows = db.scalars(stmt.order_by(JournalEntry.entry_date.desc(), JournalEntry.id.desc())
                      .limit(min(limit, 200)).offset(max(offset, 0))).all()
    ids = [e.id for e in rows]
    lines: dict[int, list] = {}
    if ids:
        for l, code, name in db.execute(select(JournalLine, Account.code, Account.name_ar)
                                        .join(Account, Account.id == JournalLine.account_id)
                                        .where(JournalLine.entry_id.in_(ids)).order_by(JournalLine.id)).all():
            lines.setdefault(l.entry_id, []).append({
                "id": l.id, "account": code, "account_name": name, "debit": money(l.debit),
                "credit": money(l.credit), "memo": l.memo, "branch_id": l.branch_id,
                "cost_center_id": l.cost_center_id})
    # مين أنشأ القيد، والمستند اللي جاي منه — المراجعة بتحتاج الاتنين
    from app.models import User as _User
    _who = {u.id: (u.full_name or u.username) for u in db.scalars(
        select(_User).where(_User.id.in_({e.created_by_id for e in rows if e.created_by_id})))} if rows else {}
    out = []
    for e in rows:
        ls = lines.get(e.id, [])
        out.append({"id": e.id, "number": e.number, "date": e.entry_date, "memo": e.memo,
                    "source_type": e.source_type, "source_id": e.source_id, "status": e.status,
                    "created_by_name": _who.get(e.created_by_id),
                    "source_url": SOURCE_URLS.get(e.source_type),
                    "period_id": e.period_id, "attachment_count": e.attachment_count,
                    "status_label": e.status_label,
                    "reversal_of_id": e.reversal_of_id,
                    "debit": sum((l["debit"] for l in ls), Decimal(0)),
                    "credit": sum((l["credit"] for l in ls), Decimal(0)), "lines": ls})
    return {"total": total, "entries": out,
            "totals": {"debit": money(tot_d), "credit": money(tot_c), "entries": total}}


class LineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account: str
    debit: Decimal = Decimal(0)
    credit: Decimal = Decimal(0)
    memo: str | None = Field(default=None, max_length=300)
    cost_center_id: int | None = None
    branch_id: int | None = None
    customer_id: int | None = None
    supplier_id: int | None = None


class EntryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entry_date: date
    memo: str = Field(min_length=2, max_length=500)
    lines: list[LineIn]
    status_label: str | None = Field(default=None, max_length=60)


@router.post("/accounting/entries/{entry_id}/approve")
def approve_entry(entry_id: int, db: Session = Depends(get_db), user: User = Depends(ACC_POST)):
    """اعتماد قيد مسودة: مسودة → مرحّل. القيد المرحّل ما بيتعدلش، والاعتماد بيتسجل في التدقيق."""
    entry = db.get(JournalEntry, entry_id)
    if entry is None:
        raise HTTPException(404, "القيد مش موجود")
    if entry.status == "posted":
        raise HTTPException(409, "القيد ده معتمد بالفعل")
    if entry.status != "draft":
        raise HTTPException(409, "مينفعش تعتمد قيد في حالته دي")
    total_d, total_c = db.execute(
        select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
        .where(JournalLine.entry_id == entry.id)).one()
    if total_d != total_c or not total_d:
        raise HTTPException(422, "القيد غير متوازن — مينفعش يتعتمد")
    entry.status = "posted"
    entry.status_label = None
    log_audit(db, user=user, action="approve", entity="journal_entries", entity_id=str(entry.id),
              after={"status": "posted", "number": entry.number})
    db.commit()
    return {"id": entry.id, "number": entry.number, "status": entry.status}


@router.post("/accounting/entries", status_code=201)
def post_manual(data: EntryIn, request: Request, db: Session = Depends(get_db), user: User = Depends(ACC_POST)):
    _admin(db, user)
    if len(data.lines) < 2:
        raise HTTPException(422, "القيد لازم يكون فيه سطرين على الأقل")
    cid = _cid(db)
    # رسالة الإقفال واحدة في كل المسارات (يدوي وتلقائي): post_entry بيرفض بنص واحد مفهوم
    period = period_for(db, cid, data.entry_date)
    lines = [Line(account=l.account, debit=money(l.debit), credit=money(l.credit), memo=l.memo,
                  branch_id=l.branch_id, cost_center_id=l.cost_center_id,
                  customer_id=l.customer_id, supplier_id=l.supplier_id) for l in data.lines]
    # Every manual entry is its own document: a unique key keeps the idempotency check from
    # collapsing two manual entries into the first one.
    key = uuid4().hex
    entry, created = post_entry(db, company_id=cid, entry_date=data.entry_date, lines=lines,
                                source_type="manual", source_id=0, source_key=key, memo=data.memo,
                                user_id=user.id)
    if created and period is not None:
        entry.period_id = period.id
    if data.status_label and data.status_label.strip():
        entry.status_label = data.status_label.strip()
    log_audit(db, user=user, action="journal.post", entity="journal_entries", entity_id=entry.id,
              after={"number": entry.number, "memo": data.memo}, request=request)
    db.commit()
    return {"id": entry.id, "number": entry.number, "created": created}


@router.post("/accounting/entries/{entry_id}/reverse", status_code=201)
def reverse(entry_id: int, request: Request, reason: str = Query(min_length=3, max_length=300),
            db: Session = Depends(get_db), user: User = Depends(ACC_POST)):
    _admin(db, user)
    from app.services.ledger import reverse_entry
    entry = db.get(JournalEntry, entry_id)
    if entry is None:
        raise HTTPException(404, "القيد مش موجود")
    if entry.reversal_of_id:
        raise HTTPException(400, "القيد ده عكس قيد تاني — مش بيتعكس")
    period = period_for(db, entry.company_id, date.today())
    if period is not None and period.status == "closed":
        raise HTTPException(400, "الفترة الحالية مقفولة")
    rev, created = reverse_entry(db, entry, entry_date=date.today(), user_id=user.id,
                                 memo=f"عكس {entry.number}: {reason}")
    if created:
        entry.status = "reversed"
    log_audit(db, user=user, action="journal.reverse", entity="journal_entries", entity_id=entry.id,
              after={"reversal": rev.number, "reason": reason}, request=request)
    db.commit()
    return {"id": rev.id, "number": rev.number, "created": created}


# ------------------------------------------------------------------ periods
@router.get("/accounting/periods")
def periods(db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    cid = _cid(db)
    seed_year(db, cid)
    db.commit()
    years = db.scalars(select(FiscalYear).where(FiscalYear.company_id == cid).order_by(FiscalYear.starts_on.desc())).all()
    out = []
    for y in years:
        ps = db.scalars(select(FiscalPeriod).where(FiscalPeriod.year_id == y.id).order_by(FiscalPeriod.month)).all()
        out.append({"id": y.id, "name": y.name, "starts_on": y.starts_on, "ends_on": y.ends_on,
                    "status": y.status,
                    "periods": [{"id": p.id, "month": p.month, "starts_on": p.starts_on, "ends_on": p.ends_on,
                                 "status": p.status, "closed_at": p.closed_at} for p in ps]})
    return {"years": out}


@router.get("/accounting/closing")
def closing_status(db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    """حالة الإقفال في سطر واحد: «مقفولة حتى [تاريخ]» — الأساس اللي الشاشة بتعرضه.

    الإقفال نفسه بيتم على الفترات الشهرية، والمنع بيحصل في post_entry لكل قيد
    (يدوي أو تلقائي) بتاريخ جوه فترة مقفولة.
    """
    cid = _cid(db)
    seed_year(db, cid)
    db.commit()
    closed = db.scalars(select(FiscalPeriod).where(FiscalPeriod.company_id == cid,
                                                   FiscalPeriod.status == "closed")
                        .order_by(FiscalPeriod.ends_on.desc())).all()
    through = closed[0].ends_on if closed else None
    return {"closed_through": through.isoformat() if through else None,
            "closed_count": len(closed),
            "last_closed_month": f"{closed[0].starts_on:%Y-%m}" if closed else None,
            "message": (f"الفترة مقفولة حتى {through:%Y-%m-%d} — أي قيد بتاريخ قبل كده بيترفض"
                        if through else "الدفاتر مفتوحة — مفيش فترة مقفولة")}


@router.get("/accounting/periods/{period_id}/summary")
def period_summary(period_id: int, db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    """اللي جوه الشهر قبل إقفاله: عدد القيود وإجماليها، وكام قيد/مسودة لسه مش مرحّل.

    الإقفال على شهر فيه حركة بيمنع تعديلها بعد كده، فالشاشة بتسأل بعد ما تعرض الأرقام دي.
    """
    p = db.get(FiscalPeriod, period_id)
    if p is None:
        raise HTTPException(404, "الفترة مش موجودة")
    posted, total = db.execute(
        select(func.count(JournalEntry.id), func.coalesce(func.sum(JournalLine.debit), 0))
        .select_from(JournalEntry).join(JournalLine, JournalLine.entry_id == JournalEntry.id)
        .where(JournalEntry.company_id == p.company_id, JournalEntry.status == "posted",
               JournalEntry.entry_date >= p.starts_on, JournalEntry.entry_date <= p.ends_on)).one()
    drafts = db.scalar(select(func.count(JournalEntry.id)).where(
        JournalEntry.company_id == p.company_id, JournalEntry.status == "draft",
        JournalEntry.entry_date >= p.starts_on, JournalEntry.entry_date <= p.ends_on)) or 0
    return {"id": p.id, "month": p.month, "status": p.status,
            "starts_on": p.starts_on.isoformat(), "ends_on": p.ends_on.isoformat(),
            "entries": int(posted or 0), "total": str(total or 0), "drafts": int(drafts)}


@router.post("/accounting/periods/{period_id}/close")
def close_period(period_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(ACC_POST)):
    _admin(db, user)
    p = db.get(FiscalPeriod, period_id)
    if p is None:
        raise HTTPException(404, "الفترة مش موجودة")
    if p.status == "closed":
        return {"id": p.id, "status": "closed"}
    unposted = db.scalar(select(func.count(JournalEntry.id)).where(JournalEntry.status == "draft",
                                                                  JournalEntry.entry_date >= p.starts_on,
                                                                  JournalEntry.entry_date <= p.ends_on)) or 0
    if unposted:
        raise HTTPException(400, f"فيه {unposted} قيد مسودة في الفترة — رحّلهم أو امسحهم الأول")
    p.status = "closed"
    p.closed_by_id = user.id
    p.closed_at = datetime.now().astimezone()
    log_audit(db, user=user, action="period.close", entity="fiscal_periods", entity_id=p.id,
              after={"month": p.month}, request=request)
    db.commit()
    return {"id": p.id, "status": p.status}


@router.post("/accounting/periods/{period_id}/reopen")
def reopen_period(period_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(ACC_POST)):
    _admin(db, user)
    p = db.get(FiscalPeriod, period_id)
    if p is None:
        raise HTTPException(404, "الفترة مش موجودة")
    p.status = "open"
    p.closed_by_id = None
    p.closed_at = None
    log_audit(db, user=user, action="period.reopen", entity="fiscal_periods", entity_id=p.id, request=request)
    db.commit()
    return {"id": p.id, "status": p.status}


# ------------------------------------------------------------------ vouchers
@router.get("/accounting/vouchers")
def vouchers(kind: str | None = None, start: date | None = None, end: date | None = None,
             limit: int = 100, db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    stmt = select(PartyPayment)
    if kind:
        stmt = stmt.where(PartyPayment.kind == kind)
    if start:
        stmt = stmt.where(PartyPayment.paid_on >= start)
    if end:
        stmt = stmt.where(PartyPayment.paid_on <= end)
    rows = db.scalars(stmt.order_by(PartyPayment.paid_on.desc(), PartyPayment.id.desc()).limit(min(limit, 300))).all()
    cust = {c.id: c.name for c in db.scalars(select(Customer)).all()}
    sup = {s.id: s.name for s in db.scalars(select(Supplier)).all()}
    meth = {m.id: m.name_ar for m in db.scalars(select(PaymentMethod)).all()}
    return {"vouchers": [{
        "id": r.id, "kind": r.kind, "date": r.paid_on, "amount": money(r.amount),
        "party": cust.get(r.customer_id) if r.customer_id else sup.get(r.supplier_id),
        "method": meth.get(r.method_id), "note": r.note,
        "invoice_id": r.sales_invoice_id or r.purchase_invoice_id} for r in rows]}


# ------------------------------------------------------------------ statements
@router.get("/accounting/statement")
def statement(account_id: int | None = None, customer_id: int | None = None, supplier_id: int | None = None,
              start: date | None = None, end: date | None = None, db: Session = Depends(get_db),
              user: User = Depends(ACC_VIEW)):
    """كشف حساب: حركة حساب من القيود نفسها، برصيد جاري — مش رقم مخزّن."""
    cid = _cid(db)
    cond = None
    title = ""
    if account_id:
        acc = db.get(Account, account_id)
        if acc is None:
            raise HTTPException(404, "الحساب مش موجود")
        cond = JournalLine.account_id == account_id
        title = f"{acc.code} — {acc.name_ar}"
        normal = acc.normal_side
    elif customer_id:
        cond = JournalLine.customer_id == customer_id
        title = "عميل: " + (db.scalar(select(Customer.name).where(Customer.id == customer_id)) or "")
        normal = "debit"
    elif supplier_id:
        cond = JournalLine.supplier_id == supplier_id
        title = "مورد: " + (db.scalar(select(Supplier.name).where(Supplier.id == supplier_id)) or "")
        normal = "credit"
    else:
        raise HTTPException(422, "اختار حساب أو عميل أو مورد")
    opening = Decimal(0)
    if start:
        row = db.execute(select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
                         .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
                         .where(cond, JournalEntry.entry_date < start)).one()
        opening = money(row[0] - row[1])
    stmt = select(JournalLine, JournalEntry, Account.code, Account.name_ar).join(
        JournalEntry, JournalEntry.id == JournalLine.entry_id).join(Account, Account.id == JournalLine.account_id).where(cond)
    if start:
        stmt = stmt.where(JournalEntry.entry_date >= start)
    if end:
        stmt = stmt.where(JournalEntry.entry_date <= end)
    rows = db.execute(stmt.order_by(JournalEntry.entry_date, JournalEntry.id)).all()
    running = opening
    out = []
    for l, e, code, name in rows:
        running = money(running + money(l.debit) - money(l.credit))
        # الرصيد الجاري نفسه خام (مدين − دائن) زي ما هو؛ balance_shown هو نفس الرقم بطبيعة الحساب
        # عشان العرض يبقى زي الختامي بالظبط (حساب مورد طبيعته دائن: ٥٠٠,٠٠٠ موجب مش سالب)
        out.append({"date": e.entry_date, "number": e.number, "memo": l.memo or e.memo, "account": code,
                    "debit": money(l.debit), "credit": money(l.credit), "balance": running,
                    "balance_shown": running if normal == "debit" else money(-running)})
    shown = running if normal == "debit" else money(-running)
    # الافتتاحي المعروض لازم يكون بنفس طبيعة الحساب زي الختامي — قبل كده كان خام،
    # فحساب دائن كان بيطلع «افتتاحي −٥٠٠,٠٠٠» و«ختامي +٥٠٠,٠٠٠» في نفس اللحظة.
    opening_shown = opening if normal == "debit" else money(-opening)
    return {"title": title, "opening": opening_shown, "opening_raw": opening, "closing": shown,
            "rows": out, "normal_side": normal}


# ------------------------------------------------------------------ cheques
class ChequeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    direction: str
    drawer: str = Field(min_length=2, max_length=150)
    number: str | None = Field(default=None, max_length=60)
    bank: str | None = Field(default=None, max_length=120)
    customer_id: int | None = None
    supplier_id: int | None = None
    amount: Decimal
    due_on: date
    method_id: int | None = None
    status_label: str | None = Field(default=None, max_length=60)
    note: str | None = Field(default=None, max_length=500)


@router.get("/accounting/cheques")
def cheques(direction: str | None = None, status: str | None = None, limit: int = 200,
            db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    stmt = select(Cheque)
    if direction:
        stmt = stmt.where(Cheque.direction == direction)
    if status:
        stmt = stmt.where(Cheque.status == status)
    rows = db.scalars(stmt.order_by(Cheque.due_on, Cheque.id).limit(min(limit, 400))).all()
    cust = {c.id: c.name for c in db.scalars(select(Customer)).all()}
    sup = {s.id: s.name for s in db.scalars(select(Supplier)).all()}
    today = date.today()
    return {"cheques": [{
        "id": c.id, "direction": c.direction, "number": c.number, "bank": c.bank, "drawer": c.drawer,
        "party": cust.get(c.customer_id) if c.customer_id else sup.get(c.supplier_id),
        "amount": money(c.amount), "due_on": c.due_on, "status": c.status, "status_label": c.status_label, "note": c.note,
        "settled_on": c.settled_on, "overdue": c.status in ("postdated", "in_collection") and c.due_on < today,
        "days": (c.due_on - today).days} for c in rows]}


@router.post("/accounting/cheques", status_code=201)
def add_cheque(data: ChequeIn, request: Request, db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    if data.direction not in ("in", "out"):
        raise HTTPException(422, "نوع الشيك لازم داخل أو خارج")
    if money(data.amount) <= 0:
        raise HTTPException(422, "مبلغ الشيك لازم يكون أكبر من صفر")
    cid = _cid(db)
    c = Cheque(company_id=cid, direction=data.direction, drawer=data.drawer.strip(), number=data.number,
               bank=data.bank, customer_id=data.customer_id, supplier_id=data.supplier_id,
               amount=money(data.amount), due_on=data.due_on,
               status="postdated" if data.due_on > date.today() else "in_collection",
               status_label=(data.status_label or "").strip() or None,
               method_id=data.method_id, note=data.note, created_by_id=user.id)
    db.add(c)
    db.flush()
    db.add(ChequeEvent(cheque_id=c.id, status=c.status, happened_on=date.today(), note="تسجيل الشيك", user_id=user.id))
    log_audit(db, user=user, action="cheque.create", entity="cheques", entity_id=c.id,
              after={"amount": str(c.amount), "direction": c.direction}, request=request)
    db.commit()
    return {"id": c.id, "status": c.status}


class ChequeMove(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str
    method_id: int | None = None
    happened_on: date | None = None
    status_label: str | None = Field(default=None, max_length=60)
    note: str | None = Field(default=None, max_length=300)


@router.post("/accounting/cheques/{cheque_id}/move")
def move_cheque(cheque_id: int, data: ChequeMove, request: Request, db: Session = Depends(get_db),
                user: User = Depends(ACC_POST)):
    """تحصيل أو إرجاع أو إلغاء شيك. التحصيل هو اللي بيرحّل قيد؛ الباقي بيغيّر الحالة بس."""
    if data.status not in ("collected", "returned", "cancelled", "in_collection"):
        raise HTTPException(422, "حالة الشيك مش معروفة")
    c = db.get(Cheque, cheque_id)
    if c is None:
        raise HTTPException(404, "الشيك مش موجود")
    if c.status in ("collected", "cancelled"):
        raise HTTPException(400, "الشيك ده اتقفل خلاص")
    when = data.happened_on or date.today()
    if data.status == "collected":
        method_id = data.method_id or c.method_id
        if method_id is None:
            raise HTTPException(422, "اختار طريقة التحصيل (خزينة أو بنك)")
        method = db.get(PaymentMethod, method_id)
        if method is None:
            raise HTTPException(404, "طريقة الدفع مش موجودة")
        # شيك داخل: فلوس دخلت الخزينة/البنك، والقيد بيقفل رصيد العميل.
        # شيك خارج: فلوس خرجت، والقيد بيقفل رصيد المورد.
        lines = ([Line(account=method.account_id, debit=c.amount),
                  Line(account="1200", credit=c.amount, customer_id=c.customer_id)] if c.direction == "in" else
                 [Line(account="2000", debit=c.amount, supplier_id=c.supplier_id),
                  Line(account=method.account_id, credit=c.amount)])
        entry, _ = post_entry(db, company_id=c.company_id, entry_date=when, lines=lines,
                              source_type="cheque", source_id=c.id, memo=f"تحصيل شيك {c.number or c.id} — {c.drawer}",
                              user_id=user.id)
        c.journal_id = entry.id
        c.settled_on = when
        c.method_id = method_id
    c.status = data.status
    if data.status_label and data.status_label.strip():
        c.status_label = data.status_label.strip()[:60]
    db.add(ChequeEvent(cheque_id=c.id, status=data.status, happened_on=when, note=data.note, user_id=user.id))
    log_audit(db, user=user, action="cheque." + data.status, entity="cheques", entity_id=c.id,
              after={"status": data.status}, request=request)
    db.commit()
    return {"id": c.id, "status": c.status}


# ------------------------------------------------------------------ mappings
# كل مفتاح ترحيل بيفهمه محرك اليومية بيظهر في الشاشة، ويتربط بأي حساب موجود.
from app.services.ledger import POSTING_KEYS as _POSTING_KEYS  # noqa: E402

MAPPING_LABELS = {
    "sales_revenue": ("إيراد المبيعات", "Sales revenue"),
    "sales_returns": ("مرتجعات المبيعات", "Sales returns"),
    "cogs": ("تكلفة البضاعة المباعة", "Cost of goods sold"),
    "inventory": ("المخزون", "Inventory"),
    "receivables": ("العملاء (مدينون)", "Receivables"),
    "payables": ("الموردون (دائنون)", "Payables"),
    "input_tax": ("ضريبة مدخلات", "Input VAT"),
    "output_tax": ("ضريبة مخرجات", "Output VAT"),
    "interest_income": ("إيرادات فوايد التقسيط", "Installment interest income"),
    "operating_expense": ("مصروفات تشغيلية", "Operating expenses"),
}
MAPPING_KEYS = [(key, *MAPPING_LABELS.get(key, (key, key)), code) for key, code in _POSTING_KEYS.items()]


@router.get("/accounting/mappings")
def mappings(db: Session = Depends(get_db), user: User = Depends(ACC_VIEW)):
    cid = _cid(db)
    from app.models import AccountMapping
    have = {m.key: m for m in db.scalars(select(AccountMapping).where(AccountMapping.company_id == cid)).all()}
    accs = {a.code: a for a in db.scalars(select(Account).where(Account.company_id == cid)).all()}
    out = []
    for key, ar, en, default_code in MAPPING_KEYS:
        m = have.get(key)
        code = (db.get(Account, m.account_id).code if m else default_code)
        out.append({"key": key, "label_ar": ar, "label_en": en, "account": code,
                    "account_name": accs[code].name_ar if code in accs else "", "default": default_code})
    return {"mappings": out}


class MappingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account: str


@router.put("/accounting/mappings/{key}")
def set_mapping(key: str, data: MappingIn, request: Request, db: Session = Depends(get_db),
                user: User = Depends(ACC_POST)):
    _admin(db, user)
    from app.models import AccountMapping
    cid = _cid(db)
    if key not in {k for k, *_ in MAPPING_KEYS}:
        raise HTTPException(404, "المفتاح مش معروف")
    acc = db.scalar(select(Account).where(Account.company_id == cid, Account.code == data.account))
    if acc is None:
        raise HTTPException(404, "الحساب مش موجود")
    row = db.scalar(select(AccountMapping).where(AccountMapping.company_id == cid, AccountMapping.key == key))
    label = next((ar, en) for k, ar, en, _ in MAPPING_KEYS if k == key)
    if row is None:
        row = AccountMapping(company_id=cid, key=key, account_id=acc.id, label_ar=label[0], label_en=label[1])
        db.add(row)
    else:
        row.account_id = acc.id
    log_audit(db, user=user, action="mapping.set", entity="account_mappings", entity_id=row.id,
              after={"key": key, "account": data.account}, request=request)
    db.commit()
    return {"ok": True}
