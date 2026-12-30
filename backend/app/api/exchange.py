"""Piece-for-piece exchange in ONE operation: the returned items go back through the normal
sales-return flow and the new items through the normal sale flow. Nothing is re-implemented:
stock, cost, ledger and audit entries are exactly those of a return plus a sale. The two steps are
atomic here: if either fails, neither is saved. Money moves both ways (refund out by the chosen
method, new sale paid by the given tenders), so the shift reconciliation stays correct."""
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import returns as returns_api
from app.api import sales as sales_api
from app.core.database import get_db
from app.models import User
from app.schemas.sales import InvoiceCreate

router = APIRouter(tags=["sales"])


class ExchangeIn(BaseModel):
    invoice_id: int
    returned: returns_api.ReturnIn
    new_sale: InvoiceCreate


@router.post("/sales/exchange", status_code=201)
def exchange(data: ExchangeIn, request: Request, db: Session = Depends(get_db),
             user: User = Depends(returns_api.SALES_REFUND),
             _c: User = Depends(sales_api.CREATE)):
    _settle_the_right_way(db, data)
    real_commit = db.commit
    db.commit = db.flush  # type: ignore[method-assign]  # defer the single commit to the end
    try:
        ret = returns_api.return_sale(data.invoice_id, data.returned, request, db, user)
        inv = sales_api.post_invoice(data.new_sale, request, db, user, idempotency_key=None)
    except BaseException:
        db.commit = real_commit  # type: ignore[method-assign]
        db.rollback()
        raise
    db.commit = real_commit  # type: ignore[method-assign]
    db.commit()
    return {"return": ret, "invoice": inv}


def _settle_the_right_way(db: Session, data: ExchangeIn) -> None:
    """لو اللي رجع أغلى من اللي العميل خده، الفرق بيتسجل في حسابه — مفيش كاش بيطلع
    وهو لسه مدين. البيع الجديد بيتخصم من نفس الرصيد، والصافي هو اللي ليه."""
    from app.models import Customer, SalesInvoice, SalesInvoiceLine
    from app.services.posting import ZERO, allocate

    inv = db.get(SalesInvoice, data.invoice_id)
    if inv is None:
        raise HTTPException(404, "الفاتورة مش موجودة")
    lines = {l.id: l for l in db.scalars(
        select(SalesInvoiceLine).where(SalesInvoiceLine.invoice_id == inv.id)).all()}
    if not lines:
        return
    net = allocate(inv.total, {i: l.line_total for i, l in lines.items()})
    ret_value = ZERO
    for rl in data.returned.lines:
        line = lines.get(rl.invoice_line_id)
        if line is None or not line.qty:
            continue
        ret_value += Decimal(str(net.get(line.id, ZERO))) * Decimal(str(rl.qty)) / Decimal(str(line.qty))
    new_value = sum((Decimal(str(l.unit_price)) * Decimal(str(l.qty)) for l in data.new_sale.lines), ZERO)
    new_value -= Decimal(str(data.new_sale.discount or 0))
    if ret_value <= new_value:
        return
    cust_id = inv.customer_id
    if cust_id is None:
        name = (inv.customer_name or "").strip() or "عميل استبدال"
        cust = db.scalar(select(Customer).where(Customer.company_id == inv.company_id,
                                                func.lower(Customer.name) == name.lower()).limit(1))
        if cust is None:
            n = (db.scalar(select(func.count(Customer.id)).where(Customer.company_id == inv.company_id)) or 0) + 1
            cust = Customer(company_id=inv.company_id, code=f"CU{n:04d}", name=name)
            db.add(cust)
            db.flush()
        cust_id = cust.id
        inv.customer_id = cust_id
    data.returned.method_code = None      # القيمة على حساب العميل، مش كاش خارج من الخزينة
    data.new_sale.customer_id = cust_id
    data.new_sale.payments = []
