"""عمولات السماسرة بدفعاتها: مستحقة / مدفوعة / متأخرة + خصم من الخزينة + سجل.

العمولة المستحقة مش رقم مخزّن: بتتحسب من صفقات البيع (CarDeal.broker_commission) لصفقات
اتعقدت (فيها فاتورة أو عقد). كل دفعة بتترحّل قيد: مدين 2300 «عمولات مستحقة» / دائن الخزينة
اللي دفعت — فاللي في الخزينة واللي في الحساب بيتحركوا مع بعض، والرصيد ما يتضاربش.
"""
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.timeutil import business_date
from app.models import (Account, BrokerCommissionPayment, CarBroker, CarDeal, Company, JournalLine, User)
from app.services.audit import log_audit, snapshot
from app.services.ledger import Line, money, post_entry

router = APIRouter(prefix="/commissions", tags=["commissions"])
VIEW = require_permission("accounting.view")
POST = require_permission("accounting.create")
ZERO = Decimal("0.00")
DUE_DAYS = 7  # مهلة السداد بعد تاريخ الصفقة قبل ما تتحسب متأخرة


class PayIn(BaseModel):
    broker_id: int
    deal_id: int | None = None
    amount: Decimal = Field(gt=0, le=999999999.99)
    account_id: int
    paid_on: date | None = None
    note: str | None = Field(default=None, max_length=300)


def _cid(db: Session) -> int:
    return db.scalar(select(Company.id).limit(1))


def _d(x) -> Decimal:
    return Decimal(str(x or 0)).quantize(Decimal("0.01"))


def _rows(db: Session, cid: int) -> list[dict]:
    deals = list(db.scalars(select(CarDeal).where(CarDeal.company_id == cid,
                                                  CarDeal.broker_id.is_not(None),
                                                  CarDeal.broker_commission > 0)))
    paid_by_deal = {did: amt for did, amt in db.execute(
        select(BrokerCommissionPayment.deal_id, func.coalesce(func.sum(BrokerCommissionPayment.amount), 0))
        .where(BrokerCommissionPayment.company_id == cid, BrokerCommissionPayment.status == "posted",
               BrokerCommissionPayment.deal_id.is_not(None))
        .group_by(BrokerCommissionPayment.deal_id)).all()}
    paid_by_broker = {bid: amt for bid, amt in db.execute(
        select(BrokerCommissionPayment.broker_id, func.coalesce(func.sum(BrokerCommissionPayment.amount), 0))
        .where(BrokerCommissionPayment.company_id == cid, BrokerCommissionPayment.status == "posted")
        .group_by(BrokerCommissionPayment.broker_id)).all()}
    brokers = {b.id: b for b in db.scalars(select(CarBroker).where(CarBroker.company_id == cid))}
    today = business_date()
    out = []
    for dl in deals:
        due = _d(dl.broker_commission)
        paid = _d(paid_by_deal.get(dl.id, 0))
        # دفعات عامة على السمسار (من غير صفقة) بتتخصم من الأقدم
        remaining = max(ZERO, due - paid)
        sold_on = (dl.created_at.date() if dl.created_at else today)
        due_on = sold_on + timedelta(days=DUE_DAYS)
        status = "paid" if remaining <= 0 else ("overdue" if today > due_on else "due")
        b = brokers.get(dl.broker_id)
        out.append({"deal_id": dl.id, "broker_id": dl.broker_id,
                    "broker_name": b.name if b else f"#{dl.broker_id}",
                    "broker_phone": b.phone if b else None,
                    "product_id": dl.product_id, "customer_name": dl.customer_name,
                    "due": str(due), "paid": str(paid), "remaining": str(remaining),
                    "sold_on": sold_on.isoformat(), "due_on": due_on.isoformat(), "status": status})
    # الدفعات العامة (من غير صفقة) بتتوزّع على الصفقات بالأقدم
    for bid, amt in paid_by_broker.items():
        extra = _d(amt) - sum(_d(r["paid"]) for r in out if r["broker_id"] == bid)
        if extra <= 0:
            continue
        for r in sorted([r for r in out if r["broker_id"] == bid], key=lambda x: x["sold_on"]):
            if extra <= 0:
                break
            rem = _d(r["remaining"])
            if rem <= 0:
                continue
            take = min(rem, extra)
            r["remaining"] = str(rem - take)
            r["paid"] = str(_d(r["paid"]) + take)
            r["status"] = "paid" if _d(r["remaining"]) <= 0 else r["status"]
            extra -= take
    return out


@router.get("")
def list_commissions(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    cid = _cid(db)
    rows = _rows(db, cid)
    total_due = sum((_d(r["due"]) for r in rows), ZERO)
    total_paid = sum((_d(r["paid"]) for r in rows), ZERO)
    total_remaining = sum((_d(r["remaining"]) for r in rows), ZERO)
    overdue = sum((_d(r["remaining"]) for r in rows if r["status"] == "overdue"), ZERO)
    return {"rows": rows, "total_due": str(_d(total_due)), "total_paid": str(_d(total_paid)),
            "total_remaining": str(_d(total_remaining)), "overdue": str(_d(overdue)),
            "count_due": sum(1 for r in rows if r["status"] == "due"),
            "count_overdue": sum(1 for r in rows if r["status"] == "overdue"),
            "count_paid": sum(1 for r in rows if r["status"] == "paid")}


@router.get("/payments")
def list_payments(limit: int = Query(default=50, ge=1, le=300), db: Session = Depends(get_db),
                  user: User = Depends(VIEW)):
    cid = _cid(db)
    rows = list(db.scalars(select(BrokerCommissionPayment).where(BrokerCommissionPayment.company_id == cid)
                           .order_by(BrokerCommissionPayment.paid_on.desc(), BrokerCommissionPayment.id.desc())
                           .limit(limit)))
    brokers = {b.id: b.name for b in db.scalars(select(CarBroker).where(CarBroker.company_id == cid))}
    accs = {a.id: a.name_ar for a in db.scalars(select(Account).where(Account.company_id == cid))}
    return {"payments": [{"id": p.id, "broker_id": p.broker_id, "broker_name": brokers.get(p.broker_id, f"#{p.broker_id}"),
                          "deal_id": p.deal_id, "amount": str(_d(p.amount)), "paid_on": p.paid_on.isoformat(),
                          "account_id": p.account_id, "account_name": accs.get(p.account_id, ""),
                          "note": p.note, "status": p.status, "entry_id": p.entry_id} for p in rows]}


@router.post("/pay", status_code=201)
def pay_commission(data: PayIn, request: Request, db: Session = Depends(get_db), user: User = Depends(POST)):
    cid = _cid(db)
    broker = db.get(CarBroker, data.broker_id)
    if broker is None or broker.company_id != cid:
        raise HTTPException(404, "السمسار غير موجود")
    acc = db.get(Account, data.account_id)
    if acc is None or acc.company_id != cid or not acc.is_cash_like:
        raise HTTPException(404, "الخزينة غير موجودة")
    if not acc.is_active:
        raise HTTPException(409, f"الخزينة «{acc.name_ar}» معطّلة")
    amount = _d(data.amount)
    rows = [r for r in _rows(db, cid) if r["broker_id"] == data.broker_id
            and (data.deal_id is None or r["deal_id"] == data.deal_id)]
    remaining = sum((_d(r["remaining"]) for r in rows), ZERO)
    if amount > remaining:
        raise HTTPException(409, f"المتبقي للسمسار {remaining} — مينفعش تدفع {amount}")
    # الرصيد المتاح في الخزينة
    bal = _d(db.scalar(select(func.coalesce(func.sum(JournalLine.debit - JournalLine.credit), 0))
                       .where(JournalLine.account_id == acc.id)) or 0)
    if amount > bal:
        raise HTTPException(409, f"رصيد «{acc.name_ar}» {bal} — مينفعش تدفع {amount}")
    paid_on = data.paid_on or business_date()
    pay = BrokerCommissionPayment(company_id=cid, broker_id=broker.id, deal_id=data.deal_id, amount=amount,
                                 paid_on=paid_on, account_id=acc.id,
                                 note=(data.note or "").strip() or None, status="posted",
                                 created_by_id=user.id)
    db.add(pay)
    db.flush()
    entry, _ = post_entry(db, company_id=cid, entry_date=paid_on,
                          lines=[Line("2300", debit=amount), Line(acc.id, credit=amount)],
                          source_type="commission_payment", source_id=pay.id,
                          memo=f"عمولة سمسرة — {broker.name}", user_id=user.id)
    pay.entry_id = entry.id
    log_audit(db, user=user, action="commission.pay", entity="broker_commission_payments",
              entity_id=pay.id, after=snapshot(pay), request=request)
    db.commit()
    return {"id": pay.id, "amount": str(amount), "entry_id": entry.id, "paid_on": paid_on.isoformat()}


@router.post("/payments/{payment_id}/void")
def void_payment(payment_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(POST)):
    cid = _cid(db)
    pay = db.get(BrokerCommissionPayment, payment_id)
    if pay is None or pay.company_id != cid:
        raise HTTPException(404, "الدفعة غير موجودة")
    if pay.status == "voided":
        return {"id": pay.id, "status": "voided"}
    post_entry(db, company_id=cid, entry_date=business_date(),
               lines=[Line(pay.account_id, debit=pay.amount), Line("2300", credit=pay.amount)],
               source_type="commission_payment_void", source_id=pay.id,
               memo=f"إلغاء دفعة عمولة #{pay.id}", user_id=user.id)
    pay.status = "voided"
    log_audit(db, user=user, action="commission.void", entity="broker_commission_payments",
              entity_id=pay.id, after=snapshot(pay), request=request)
    db.commit()
    return {"id": pay.id, "status": "voided"}
