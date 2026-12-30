"""Credit (آجل): money customers still owe us (receivables) and we still owe suppliers (payables), per invoice.

An invoice's remaining balance = total - what was paid at the till - instalments recorded here. Each instalment is a
normal party payment (customer receipt / supplier payment) linked to the invoice, so the ledger, the customer/supplier
balance and the cash/bank accounts all move exactly as for any other settlement. Reminders are in-app only."""
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import ledger as ledger_api
from app.core.timeutil import as_aware, shop_today, tz_offset
from app.api.deps import require_permission
from app.core.database import get_db
from app.models import (Customer, PartyPayment, PaymentMethod, PurchaseInvoice, PurchasePayment, SalesInvoice,
                        SalesPayment, Supplier, User)
from app.services.audit import log_audit, snapshot

router = APIRouter(prefix="/credit", tags=["credit"])
VIEW = require_permission("accounting.view")
POST = require_permission("accounting.create")
ZERO = Decimal(0)


def _kind(kind: str):
    if kind == "sales":
        return SalesInvoice, SalesPayment, "sales_invoice_id", Customer, "customer_id", "customer_name", "customer_receipt"
    if kind == "purchases":
        return PurchaseInvoice, PurchasePayment, "purchase_invoice_id", Supplier, "supplier_id", "supplier_name", "supplier_payment"
    raise HTTPException(404, "Use sales or purchases")


def _party_credit_map(db: Session, party_ids) -> dict[int, float]:
    """رصيد الطرف الدائن من دفتر ١٢٠٠ (دائن − مدين). موجب = عندنا له فلوس، مش عليه.

    ده مصدر الحقيقة اللي الكشف والميزان بيقروا منه — الشاشة كانت بتقرا «متبقي الفاتورة»
    بس، فعميل دفع بعربيته كان بيطلع مديون."""
    from app.models import Account, JournalLine
    ids = [i for i in (party_ids or []) if i]
    if not ids:
        return {}
    rows = db.execute(
        select(JournalLine.customer_id, func.coalesce(func.sum(JournalLine.credit - JournalLine.debit), 0))
        .join(Account, Account.id == JournalLine.account_id)
        .where(Account.code == "1200", JournalLine.customer_id.in_(ids))
        .group_by(JournalLine.customer_id)).all()
    return {int(cid): float(val or 0) for cid, val in rows}


def _prefetch(db: Session, kind: str, inv_ids: list[int]) -> dict:
    """كل الأرقام اللي شاشة الآجل محتاجاها لكل الفواتير في 4 استعلامات بدل 4 لكل فاتورة.
    (2048 فاتورة كانت بتعمل ~8000 استعلام وبتخنق الشاشة.)"""
    if not inv_ids:
        return {"paid": {}, "inst": {}, "credited": {}, "party": {}, "settled": {}}
    Inv, Till, link_col, Party, party_col, name_col, _ = _kind(kind)
    paid = {iid: amt for iid, amt in db.execute(
        select(Till.invoice_id, func.coalesce(func.sum(Till.amount), 0)).where(Till.invoice_id.in_(inv_ids))
        .group_by(Till.invoice_id)).all()}
    inst: dict[int, list] = {}
    for pid, iid, amount, paid_on, note, code in db.execute(
            select(PartyPayment.id, getattr(PartyPayment, link_col), PartyPayment.amount, PartyPayment.paid_on,
                   PartyPayment.note, PaymentMethod.code)
            .join(PaymentMethod, PaymentMethod.id == PartyPayment.method_id)
            .where(getattr(PartyPayment, link_col).in_(inv_ids)).order_by(PartyPayment.id)).all():
        inst.setdefault(iid, []).append((pid, amount, paid_on, note, code))
    from app.models import PurchaseReturn, SalesReturn
    if kind == "sales":
        # المرتجع بيقلّل المتبقي بالجزء اللي اتقفل على حساب العميل بس (مش النقدي اللي رجع له)
        credited = {iid: amt for iid, amt in db.execute(
            select(SalesReturn.invoice_id,
                   func.coalesce(func.sum(SalesReturn.refund_total - func.coalesce(SalesReturn.cash_refunded, 0)), 0))
            .where(SalesReturn.invoice_id.in_(inv_ids))
            .group_by(SalesReturn.invoice_id)).all()}
        # الاستبدال سداد: قيمة عربية العميل بتقفل الفاتورة زي أي دفعة (قيد cars_tradein)
        from app.services.tradein import settled_map
        settled = settled_map(db, inv_ids)
    else:
        settled = {}
        credited = {iid: amt for iid, amt in db.execute(
            select(PurchaseReturn.invoice_id, func.coalesce(func.sum(PurchaseReturn.total), 0))
            .where(PurchaseReturn.invoice_id.in_(inv_ids), PurchaseReturn.method_id.is_(None),
                   PurchaseReturn.canceled_at.is_(None))
            .group_by(PurchaseReturn.invoice_id)).all()}
    party_ids = {getattr(i, party_col) for i in db.scalars(select(Inv).where(Inv.id.in_(inv_ids))) if getattr(i, party_col)}
    party = {p.id: p for p in db.scalars(select(Party).where(Party.id.in_(party_ids)))} if party_ids else {}
    credit_by_party = _party_credit_map(db, party_ids) if kind == "sales" else {}
    # تحصيلات على حساب العميل مش مربوطة بفاتورة معينة (سند قبض عام): بتتوزّع على فواتيره
    # بالأقدم أولًا. من غير كده الشاشة كانت تقول إن عليه 2700 وهو مدين بـ1100 بس،
    # لأن التحصيل كان ظاهر في كشف حسابه وضايع من الآجل.
    alloc: dict[int, Decimal] = {}
    if kind == "sales" and party_ids:
        from app.models import SalesInvoice as _SI
        open_receipts: dict[int, Decimal] = {cid: amt for cid, amt in db.execute(
            select(PartyPayment.customer_id, func.coalesce(func.sum(PartyPayment.amount), 0))
            .where(PartyPayment.customer_id.in_(party_ids), PartyPayment.kind == "customer_receipt",
                   PartyPayment.sales_invoice_id.is_(None))
            .group_by(PartyPayment.customer_id)).all()}
        if any(v > 0 for v in open_receipts.values()):
            rows = db.execute(select(_SI.id, _SI.customer_id, _SI.total).where(_SI.id.in_(inv_ids))
                              .order_by(_SI.customer_id, _SI.id)).all()
            for iid, cid, total in rows:
                pool = open_receipts.get(cid, ZERO)
                if pool <= 0:
                    continue
                due = (total or ZERO) - paid.get(iid, ZERO) - credited.get(iid, ZERO) - settled.get(iid, ZERO) \
                    - sum((a for _p, a, _d, _n, _c in inst.get(iid, [])), ZERO)
                if due <= 0:
                    continue
                take = min(due, pool)
                alloc[iid] = take
                open_receipts[cid] = pool - take
    return {"paid": paid, "inst": inst, "credited": credited, "party": party, "alloc": alloc,
            "settled": settled, "credit_by_party": credit_by_party}


def _row(db: Session, kind: str, inv, today: date, pre: dict | None = None) -> dict:
    Inv, Till, link_col, Party, party_col, name_col, _ = _kind(kind)
    if pre is not None:
        paid_now = pre["paid"].get(inv.id, ZERO) or ZERO
        inst = pre["inst"].get(inv.id, [])
        inst_total = sum((amount for _pid, amount, _d, _n, _c in inst), ZERO)
        credited = pre["credited"].get(inv.id, ZERO) or ZERO
        settled = pre.get("settled", {}).get(inv.id, ZERO) or ZERO
        party = pre["party"].get(getattr(inv, party_col)) if getattr(inv, party_col) else None
        collected_off = pre.get("alloc", {}).get(inv.id, ZERO) or ZERO
    else:
        paid_now = db.scalar(select(func.coalesce(func.sum(Till.amount), 0)).where(Till.invoice_id == inv.id)) or ZERO
        inst = [(p.id, p.amount, p.paid_on, p.note, c) for p, c in db.execute(
            select(PartyPayment, PaymentMethod.code).join(PaymentMethod, PaymentMethod.id == PartyPayment.method_id)
            .where(getattr(PartyPayment, link_col) == inv.id).order_by(PartyPayment.id)).all()]
        inst_total = sum((amount for _pid, amount, _d, _n, _c in inst), ZERO)
        credited = ZERO
    # المرتجع اللي اتسجل على حساب الطرف (مش كاش اترجّعله) بيقلّل المتبقي —
    # من غيره الشاشة بتفضل تقول إن عليه فلوس بضاعة رجعت.
    if pre is None:
        if kind == "sales":
            from app.models import SalesReturn as _Ret
            credited = db.scalar(select(func.coalesce(
                func.sum(_Ret.refund_total - func.coalesce(_Ret.cash_refunded, 0)), 0))
                .where(_Ret.invoice_id == inv.id)) or ZERO
            from app.services.tradein import settled_for
            settled = settled_for(db, inv.id)
        else:
            settled = ZERO
            from app.models import PurchaseReturn as _Ret
            credited = db.scalar(select(func.coalesce(func.sum(_Ret.total), 0))
                                 .where(_Ret.invoice_id == inv.id, _Ret.method_id.is_(None))) or ZERO
        party = db.get(Party, getattr(inv, party_col)) if getattr(inv, party_col) else None
    settled = locals().get("settled", ZERO) or ZERO
    collected_off = locals().get("collected_off", ZERO) or ZERO
    # رصيد الطرف من الدفاتر: موجب = له عندنا (فلوس مش دين)
    _pid = getattr(inv, party_col)
    if pre is not None:
        party_credit = float(pre.get("credit_by_party", {}).get(_pid, 0.0)) if _pid else 0.0
    else:
        party_credit = float(_party_credit_map(db, [_pid]).get(_pid, 0.0)) if (kind == "sales" and _pid) else 0.0
    remaining = inv.total - paid_now - inst_total - credited - collected_off - settled
    overdue = remaining > 0 and inv.due_date is not None and today > inv.due_date
    status = "paid" if remaining <= 0 else ("overdue" if overdue else ("partial" if (paid_now + inst_total + collected_off) > 0 else "unpaid"))
    n = inv.remind_every_days
    # the day the invoice was written on the shop's own clock: a credit sale at 00:30 belongs to today
    written = shop_today(tz_offset(), as_aware(inv.created_at))
    anchor = inv.due_date or ((written + timedelta(days=n)) if n else None)
    remind = bool(remaining > 0 and anchor is not None and today >= anchor
                  and (inv.last_reminded_on is None or n is None or (today - inv.last_reminded_on).days >= n))
    return {"kind": kind, "id": inv.id, "number": inv.number, "date": written.isoformat(),
            "party_id": party.id if party else None, "party_name": party.name if party else getattr(inv, name_col),
            "phone": party.phone if party else None, "total": str(inv.total), "paid_at_sale": str(paid_now),
            "instalments_total": str(inst_total), "returns_credited": str(credited), "collected_on_account": str(collected_off),
            "settled_by_tradein": str(settled),
            "party_credit": round(max(0.0, party_credit), 2),
            "remaining": str(remaining), "status": status,
            "due_date": inv.due_date.isoformat() if inv.due_date else None, "remind_every_days": n,
            "last_reminded_on": inv.last_reminded_on.isoformat() if inv.last_reminded_on else None,
            "days_overdue": (today - inv.due_date).days if overdue else 0, "remind_now": remind,
            "history": [{"id": pid, "date": pd.isoformat(), "amount": str(amount), "method": code, "note": note}
                        for pid, amount, pd, note, code in inst]}


def _list(db: Session, kind: str, status: str | None) -> list[dict]:
    Inv = _kind(kind)[0]
    today = date.today()
    invs = list(db.scalars(select(Inv).where(Inv.status == "posted").order_by(Inv.id.desc())))
    if kind == "purchases":
        # مستند شراء العربية بقى فاتورة شراء، لكن دينه متسجل في قيد «شراء عربية» وبيتقري تحت في
        # `_supplier_credit_without_document`. من غير الاستبعاد ده الدين بيتحسب مرتين.
        from app.models import CarDetail, ProductVariant as _PV, PurchaseInvoiceLine as _PIL
        _car_inv = set(db.scalars(select(_PIL.invoice_id)
                                  .join(_PV, _PV.id == _PIL.variant_id)
                                  .join(CarDetail, CarDetail.product_id == _PV.product_id)
                                  .where(_PIL.invoice_id.in_([i.id for i in invs] or [0]))))
        invs = [i for i in invs if i.id not in _car_inv]
    pre = _prefetch(db, kind, [i.id for i in invs])
    rows = []
    for inv in invs:
        r = _row(db, kind, inv, today, pre)
        # Only invoices that were ever on credit: not fully paid at the till, or with instalments.
        if Decimal(r["paid_at_sale"]) >= inv.total and not r["history"]:
            continue
        if status and r["status"] != status:
            continue
        rows.append(r)
    if kind == "purchases":
        rows.extend(_supplier_credit_without_document(db, today, status))
    return rows


def _supplier_credit_without_document(db: Session, today: date, status: str | None) -> list[dict]:
    """آجل مورد من غير فاتورة شراء: شراء عربية (مفرد أو ضمن دفعة) بيكتب قيد على حساب المورد
    من غير مستند، فشاشة الآجل كانت بتعدّيه. بنقرا القيود دي هنا عشان الرقم يطابق قايمة الموردين
    وكشف الحساب — نفس قاعدة الكشف: سطور قيود مرتبطة بطرف لما مفيش مستند."""
    from app.models import Account, JournalEntry, JournalLine
    rows = db.execute(
        select(JournalEntry.id, JournalEntry.entry_date, JournalEntry.memo, JournalEntry.number,
               JournalLine.supplier_id, JournalLine.credit, JournalLine.debit)
        .join(JournalLine, JournalLine.entry_id == JournalEntry.id)
        .join(Account, Account.id == JournalLine.account_id)
        .where(Account.code == "2000", JournalLine.supplier_id.is_not(None),
               JournalEntry.source_type.in_(("car_purchase", "car_purchase_adjust")))).all()
    names = {s.id: s.name for s in db.scalars(select(Supplier))}
    # سندات صرف مش مربوطة بفاتورة شراء: بتتوزّع على شراء العربيات بالأقدم أولًا.
    # من غير كده شاشة الآجل كانت بتفضل تقول علينا 300,000 والمورد اتسدد له 100,000 في كشفه.
    from app.models import CarDetail as _CD, PartyPayment as _PP, ProductVariant as _PV2
    from app.models import PurchaseInvoiceLine as _PIL2, PurchaseInvoice as _PI2
    # الدفعات اللي بتخص شراء العربيات: المربوطة بمستند عربية + اللي على الحساب من غير مستند.
    # الدفعات المربوطة بمستندات مورد عادية بتتخصم في حلقة الفواتير فوق، فمينفعش تتخصم هنا كمان.
    car_inv_ids = set(db.scalars(
        select(_PIL2.invoice_id).join(_PV2, _PV2.id == _PIL2.variant_id)
        .join(_CD, _CD.product_id == _PV2.product_id))) 
    open_pay: dict = {}
    for sup, inv_id, amt in db.execute(
            select(_PP.supplier_id, _PP.purchase_invoice_id, _PP.amount)
            .where(_PP.kind == "supplier_payment")).all():
        if inv_id is not None and inv_id not in car_inv_ids:
            continue
        open_pay[sup] = open_pay.get(sup, 0.0) + float(amt or 0)
    out = []
    for eid, day, memo, num, sid, credit, debit in sorted(rows, key=lambda r: ((r[1] or date.min), r[0])):
        remaining = float((credit or 0) - (debit or 0))
        pool = open_pay.get(sid, 0.0)
        if remaining > 0.005 and pool > 0:
            take = min(remaining, pool)
            remaining -= take
            open_pay[sid] = pool - take
        if remaining <= 0.005:
            continue
        st = "unpaid"
        if status and st != status:
            continue
        out.append({"invoice_id": None, "invoice_number": f"قيد {num}" if num else "قيد",
                    "party_id": sid, "party_name": names.get(sid),
                    "date": day.isoformat() if day else None, "due_date": None,
                    "total": remaining, "paid_at_sale": 0.0, "paid_later": 0.0,
                    "remaining": remaining, "status": st, "history": [],
                    "days_overdue": 0, "remind_now": False,
                    "source": "car_purchase", "note": memo or ""})
    return out


@router.get("/{kind}")
def credit_list(kind: str, status: str | None = None, page: int | None = None, page_size: int = 20,
                db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """kind = sales (receivables) or purchases (payables). status = unpaid | partial | overdue | paid.

    من غير `page` الرد زي ما هو (قايمة) — النسخ القديمة بتفضل شغالة. ومع `page` الرد صفحة
    واحدة + الإجماليات محسوبة على كل الفواتير، فالمتصفح مش بيستلم ألف صف عشان يرسم عشرين."""
    rows = _list(db, kind, status)
    if page is None:
        return rows
    size = max(1, min(int(page_size or 20), 200))
    start = max(0, (int(page) - 1) * size)
    owed = sum(float(r["remaining"]) for r in rows if r["status"] != "paid")
    # فلوس عندنا للعملاء (رصيد دائن في ١٢٠٠) — بتتعرض كرصيد ليهم، مش مديونية عليهم
    per_party = {r["party_id"]: max(0.0, float(r.get("party_credit") or 0)) for r in rows if r.get("party_id")}
    return {
        "rows": rows[start:start + size], "page": int(page), "page_size": size,
        "total": len(rows), "pages": max(1, (len(rows) + size - 1) // size),
        "totals": {"owed": round(owed, 2),
                   "credit": round(sum(per_party.values()), 2),
                   "overdue": sum(1 for r in rows if r["status"] == "overdue"),
                   "paid": sum(1 for r in rows if r["status"] == "paid")},
    }


@router.get("/reminders/due")
def reminders(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """Open credit invoices that need a call today (both directions). Drives the Home list and the bell."""
    out = [r for k in ("sales", "purchases") for r in _list(db, k, None) if r["remind_now"] or r["status"] == "overdue"]
    out.sort(key=lambda r: (-r["days_overdue"], r["due_date"] or "9999"))
    return {"count": len(out), "items": out}


class InstalmentIn(BaseModel):
    method_code: str = Field(min_length=1, max_length=30)
    wallet_id: int | None = None
    amount: Decimal = Field(gt=0, le=999999999.99)
    paid_on: date | None = None
    note: str | None = Field(default=None, max_length=500)


@router.post("/{kind}/{invoice_id}/payments", status_code=201)
def add_instalment(kind: str, invoice_id: int, data: InstalmentIn, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(POST)):
    Inv, _, link_col, Party, party_col, _, pkind = _kind(kind)
    inv = db.scalar(select(Inv).where(Inv.id == invoice_id).with_for_update())
    if inv is None:
        raise HTTPException(404, "Invoice not found")
    if inv.status != "posted":
        raise HTTPException(409, "This invoice is cancelled")
    pid = getattr(inv, party_col)
    if pid is None:
        raise HTTPException(422, "This invoice has no customer/supplier, so it cannot have instalments")
    remaining = Decimal(_row(db, kind, inv, date.today())["remaining"])
    if data.amount > remaining:
        raise HTTPException(422, f"Amount ({data.amount}) is more than what is left on this invoice ({remaining})")
    ledger_api._settle(db, request, user, pkind, Party, pid, ledger_api.PaymentIn(
        method_code=data.method_code, wallet_id=data.wallet_id, amount=data.amount, paid_on=data.paid_on, note=data.note), link={link_col: inv.id})
    inv = db.get(Inv, invoice_id)
    return _row(db, kind, inv, date.today())


class CalledIn(BaseModel):
    pass


@router.post("/{kind}/{invoice_id}/called")
def mark_called(kind: str, invoice_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(POST)):
    """"I called them": the next reminder comes after the invoice's remind-every period."""
    Inv = _kind(kind)[0]
    inv = db.get(Inv, invoice_id)
    if inv is None:
        raise HTTPException(404, "Invoice not found")
    inv.last_reminded_on = date.today()
    log_audit(db, user=user, action="update", entity=Inv.__tablename__, entity_id=inv.id, after={"last_reminded_on": str(inv.last_reminded_on)}, request=request)
    db.commit()
    return _row(db, kind, inv, date.today())


class TermsIn(BaseModel):
    due_date: date | None = None
    remind_every_days: int | None = Field(default=None, ge=1, le=365)


@router.patch("/{kind}/{invoice_id}/terms")
def set_terms(kind: str, invoice_id: int, data: TermsIn, request: Request, db: Session = Depends(get_db), user: User = Depends(POST)):
    Inv = _kind(kind)[0]
    inv = db.get(Inv, invoice_id)
    if inv is None:
        raise HTTPException(404, "Invoice not found")
    before = {"due_date": str(inv.due_date), "remind_every_days": inv.remind_every_days}
    inv.due_date, inv.remind_every_days = data.due_date, data.remind_every_days
    log_audit(db, user=user, action="update", entity=Inv.__tablename__, entity_id=inv.id, before=before,
              after={"due_date": str(inv.due_date), "remind_every_days": inv.remind_every_days}, request=request)
    db.commit()
    return _row(db, kind, inv, date.today())
