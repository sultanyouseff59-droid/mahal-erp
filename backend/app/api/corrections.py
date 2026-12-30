"""Cancel (delete) and edit of posted documents, ADMIN ONLY.

Nothing is erased. Cancelling a sales invoice, purchase invoice or expense appends the opposite stock
moves and a mirror journal entry, marks the document 'voided' with who/when/why, and writes an audit
row. Editing is one atomic operation: cancel the old document and post the corrected one in the same
transaction (all or nothing), the old one pointing at its replacement. A document that has returns
against it cannot be cancelled or edited (cancel the returns' effect first is not possible, so it is
refused with a clear message); a purchase whose units were already sold cannot be cancelled."""
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api import accounting as accounting_api
from app.api import purchases as purchases_api
from app.api import sales as sales_api
from app.api.admin_reset import _admin_ids
from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.timeutil import business_date
from app.models import (PartyPayment, Expense, JournalEntry, JournalLine, PaymentMethod, PayrollEntry, ProductVariant, PurchaseInvoice,
                        PurchaseInvoiceLine, PurchaseReturn, SalesInvoice, SalesInvoiceLine, SalesPayment, SalesReturn, User,
                        VariantCost, Warehouse)
from app.schemas.accounting import ExpenseCreate
from app.schemas.purchases import PurchaseCreate
from app.schemas.sales import InvoiceCreate
from app.services.audit import log_audit, snapshot
from app.services.crud import flush_or_409
from app.services.ledger import Line, money, post_entry, reverse_entry
from app.services.stock import add_cost_pool, apply_move

router = APIRouter(prefix="/corrections", tags=["corrections"])
ZERO = Decimal(0)


def _admin(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> User:
    if not user.is_active or user.id not in _admin_ids(db):
        raise HTTPException(403, "Only an administrator can edit or delete posted documents")
    return user


class VoidIn(BaseModel):
    reason: str | None = Field(default=None, max_length=300)


def _mark(doc, user: User, reason: str | None) -> None:
    doc.status = "voided"
    doc.void_reason = (reason or "").strip() or None
    doc.voided_at = datetime.now(timezone.utc)
    doc.voided_by_id = user.id


def _reverse_journal(db: Session, source_type: str, source_id: int, user: User, memo: str) -> None:
    entry = db.scalar(select(JournalEntry).where(JournalEntry.source_type == source_type,
                                                 JournalEntry.source_id == source_id))
    if entry is not None:
        reverse_entry(db, entry, entry_date=business_date(), user_id=user.id, memo=memo)


def _customer_balance(db: Session, customer_id: int) -> Decimal:
    """What the customer still owes us, straight from the ledger (positive = he owes)."""
    debit, credit = db.execute(
        select(func.coalesce(func.sum(JournalLine.debit), 0), func.coalesce(func.sum(JournalLine.credit), 0))
        .where(JournalLine.customer_id == customer_id)).one()
    return money(Decimal(debit or 0)) - money(Decimal(credit or 0))


def _refund_after_void(db: Session, inv: SalesInvoice, user: User, request: Request) -> Decimal:
    """Give the customer his money back, each pound to the method that took it.

    Cancelling a paid invoice used to leave him in credit with the cash still in the drawer, and the
    old refund took the whole amount out of the cash box whichever way he had paid. Two things
    happen now, and between them every method ends up exactly where it started:

    - The cancel itself reverses the sale entry, and that entry debited each payment method with
      what it took, so the reversal credits every method back with exactly its own money.
    - What he paid on his account (a receipt) is not part of the sale entry, so it is still owed:
      it is paid back out to the account it was paid into, capped at what he actually owes and at
      the invoice total, so an older credit is never paid out twice. Nothing ever comes out of the
      cash drawer for money that did not go into it, and anything still owed stays as credit.
    """
    from app.models import PaymentMethod
    tenders = db.scalars(select(SalesPayment).where(SalesPayment.invoice_id == inv.id)
                         .order_by(SalesPayment.id)).all()
    by_method: list[dict] = []
    returned = ZERO
    for t in tenders:
        amt = money(Decimal(t.amount))
        method = db.get(PaymentMethod, t.method_id) if t.method_id is not None else None
        if method is not None and (method.code or "") == "deposit":
            # العربون مخرجش من الخزينة وقت البيع — اتخصم من التزام الحجز. ردّه معناه
            # رجوع الالتزام مكانه، مش كاش خارج، فمش بيتحسب في المبلغ اللي بيترد.
            by_method.append({"method_id": t.method_id, "amount": str(amt), "via": "deposit released"})
            continue
        returned = money(returned + amt)
        by_method.append({"method_id": t.method_id, "amount": str(amt), "via": "cancel entry"})
    paid_back = ZERO
    still_credit = ZERO
    if inv.customer_id is not None:
        balance = _customer_balance(db, inv.customer_id)
        amount = money(min(-balance, Decimal(inv.total))) if balance < 0 else ZERO
        if amount > 0:
            received: list[tuple[int | None, Decimal]] = [
                (r.method_id, money(Decimal(r.amount)))
                for r in db.scalars(select(PartyPayment).where(
                    PartyPayment.customer_id == inv.customer_id,
                    PartyPayment.kind == "customer_receipt",
                    or_(PartyPayment.sales_invoice_id == inv.id, PartyPayment.sales_invoice_id.is_(None)),
                    PartyPayment.created_at >= inv.created_at,
                ).order_by(PartyPayment.id)).all()]
            lines = [Line("1200", debit=amount, customer_id=inv.customer_id)]
            left = amount
            refunds = []
            for method_id, paid in received:
                if left <= 0:
                    break
                take = money(min(paid, left))
                if take <= 0:
                    continue
                method = db.get(PaymentMethod, method_id) if method_id is not None else None
                if method is None:
                    continue  # never guess an account: an unknown method is not refunded blindly
                lines.append(Line(method.account_id, credit=take))
                refunds.append({"method_id": method_id, "amount": str(take)})
                left = money(left - take)
            if refunds:
                post_entry(db, company_id=inv.company_id, entry_date=business_date(), lines=lines,
                           source_type="sales_invoice_refund", source_id=inv.id,
                           memo=f"رد مبلغ فاتورة ملغاة {inv.number}", user_id=user.id)
                paid_back = money(sum((Decimal(x["amount"]) for x in refunds), Decimal(0)))
                still_credit = money(amount - paid_back)
                by_method += [{"method_id": x["method_id"], "amount": x["amount"], "via": "refund"}
                              for x in refunds]
    total = money(returned + paid_back)
    if total <= 0:
        return ZERO
    log_audit(db, user=user, action="refund", entity="sales_invoices", entity_id=inv.id,
              after={"refunded": str(total), "by_cancel_entry": str(returned),
                     "refund_entry": str(paid_back), "still_credit": str(still_credit),
                     "by_method": by_method, "reason": "invoice cancelled"}, request=request)
    return total


def _restore_car_after_cancel(db: Session, inv: SalesInvoice, user: User) -> None:
    """إلغاء بيع عربية: العربية ترجع لحالتها اللي كانت عليها، والعربون يرجع حجز شغّال.

    من غير ده العربية بتفضل «متباعة» والبيع التاني بيترفض، والعربون يفضل التزام معلق
    من غير حجز يشرحه.
    """
    from app.models import CarDeal, CarDetail, CarReservation, CarSaleContract
    # صفقة المعرض اللي الفاتورة دي بتاعتها: بتتقفل «ملغية» عشان تخرج من قايمة المبيعة
    # وتظهر في الاسترجاع، ومن غير كده تفضل sold/running على عربية رجعت المخزن.
    for d in db.scalars(select(CarDeal).where(CarDeal.invoice_id == inv.id)).all():
        d.status = "cancelled"
        d.payment_status = "cancelled"
        d.delivery_status = "cancelled"
    # ممكن يكون على الفاتورة أكتر من عقد (إعادة محاولة/نسخة). الأقدم هو اللي اتعمل وقت البيع
    # وبيسجل الحالة اللي كانت عليها العربية قبلها؛ الأحدث بيسجل «sold» فبيخلي الإرجاع بلا أثر.
    contracts = list(db.scalars(select(CarSaleContract).where(CarSaleContract.sale_invoice_id == inv.id)
                                .order_by(CarSaleContract.id)).all())
    contract = next((c for c in contracts if (c.status_before or "") not in ("sold", "delivered")),
                    contracts[0] if contracts else None)
    # بيع الكاش مبيعملش عقد، فالعربية كانت بتفضل «مباعة» بعد إلغاء الفاتورة. بنجيب العربية من
    # سطور الفاتورة نفسها، والعقد لو موجود بيبقى أدق في الحالة اللي كانت عليها.
    product_ids = {contract.product_id} if contract is not None else set()
    if not product_ids:
        for line in db.scalars(select(SalesInvoiceLine).where(SalesInvoiceLine.invoice_id == inv.id)).all():
            variant = db.get(ProductVariant, line.variant_id)
            if variant is not None:
                product_ids.add(variant.product_id)
    for pid in product_ids:
        detail = db.scalar(select(CarDetail).where(CarDetail.product_id == pid))
        if detail is not None:
            detail.status = (contract.status_before if contract is not None and (contract.status_before or "") not in ("sold", "delivered") else "available")
    for c in contracts:
        c.voided_on = business_date()
    res = db.scalar(select(CarReservation)
                    .where(CarReservation.product_id.in_(list(product_ids)),
                           CarReservation.status == "done")
                    .order_by(CarReservation.id.desc()))
    if res is not None:
        res.status = "active"      # العربون رجع التزام على المعرض لحد ما يتحل


def _void_sale(db: Session, inv_id: int, user: User, reason: str | None, request: Request):
    inv = db.scalar(select(SalesInvoice).where(SalesInvoice.id == inv_id).with_for_update())
    if inv is None:
        raise HTTPException(404, "Invoice not found")
    if inv.status == "voided":
        raise HTTPException(409, "This invoice is already cancelled")
    if db.scalar(select(func.count(SalesReturn.id)).where(SalesReturn.invoice_id == inv.id)):
        raise HTTPException(409, "This invoice has returns or an exchange against it, so it cannot be cancelled or edited. Leave it as is.")
    if db.scalar(select(func.count(PartyPayment.id)).where(PartyPayment.sales_invoice_id == inv.id)):
        raise HTTPException(409, "This invoice has instalment payments recorded against it, so it cannot be cancelled or edited. Leave it as is.")
    before = snapshot(inv)
    wh = db.get(Warehouse, inv.warehouse_id)
    for line in db.scalars(select(SalesInvoiceLine).where(SalesInvoiceLine.invoice_id == inv.id)):
        variant = db.get(ProductVariant, line.variant_id)
        apply_move(db, wh, variant, "receive", line.qty, user, f"cancel {inv.number}")
        if line.unit_cost is not None and line.costed_qty > 0:
            add_cost_pool(db, variant.id, line.costed_qty, line.unit_cost)
    _reverse_journal(db, "sales_invoice", inv.id, user, f"Cancel {inv.number}")
    _restore_car_after_cancel(db, inv, user)
    _mark(inv, user, reason)
    flush_or_409(db, inv)
    log_audit(db, user=user, action="void", entity="sales_invoices", entity_id=inv.id, before=before,
              after=snapshot(inv, {"reason": inv.void_reason}), request=request)
    refunded = _refund_after_void(db, inv, user, request)
    return inv, refunded


def _void_purchase(db: Session, inv_id: int, user: User, reason: str | None, request: Request) -> PurchaseInvoice:
    inv = db.scalar(select(PurchaseInvoice).where(PurchaseInvoice.id == inv_id).with_for_update())
    if inv is None:
        raise HTTPException(404, "Purchase not found")
    if inv.status == "voided":
        raise HTTPException(409, "This purchase is already cancelled")
    if db.scalar(select(func.count(PurchaseReturn.id)).where(PurchaseReturn.invoice_id == inv.id)):
        raise HTTPException(409, "This purchase has returns against it, so it cannot be cancelled or edited. Leave it as is.")
    if db.scalar(select(func.count(PartyPayment.id)).where(PartyPayment.purchase_invoice_id == inv.id)):
        raise HTTPException(409, "This purchase has instalment payments recorded against it, so it cannot be cancelled or edited. Leave it as is.")
    before = snapshot(inv)
    wh = db.get(Warehouse, inv.warehouse_id)
    for line in db.scalars(select(PurchaseInvoiceLine).where(PurchaseInvoiceLine.invoice_id == inv.id)):
        variant = db.get(ProductVariant, line.variant_id)
        pool = db.scalar(select(VariantCost).where(VariantCost.variant_id == variant.id))
        if pool is not None:
            take = min(line.qty, pool.costed_qty)
            pool.costed_qty = pool.costed_qty - take
            pool.costed_value = max(ZERO, pool.costed_value - take * line.unit_cost)
            if pool.costed_qty == 0:
                pool.costed_value = ZERO
            flush_or_409(db, pool)
        # A 409 here (units already sold or moved) rolls everything back: the purchase stays intact.
        try:
            apply_move(db, wh, variant, "issue", -line.qty, user, f"cancel {inv.number}")
        except HTTPException as e:
            if e.status_code == 409:
                raise HTTPException(409, "This purchase cannot be cancelled or edited because some of its units were already sold or moved. Nothing was changed.")
            raise
    _reverse_journal(db, "purchase_invoice", inv.id, user, f"Cancel {inv.number}")
    _mark(inv, user, reason)
    flush_or_409(db, inv)
    log_audit(db, user=user, action="void", entity="purchase_invoices", entity_id=inv.id, before=before,
              after=snapshot(inv, {"reason": inv.void_reason}), request=request)
    return inv


def _void_expense(db: Session, exp_id: int, user: User, reason: str | None, request: Request) -> Expense:
    exp = db.scalar(select(Expense).where(Expense.id == exp_id).with_for_update())
    if exp is None:
        raise HTTPException(404, "Expense not found")
    if exp.status == "voided":
        raise HTTPException(409, "This expense is already cancelled")
    if db.scalar(select(PayrollEntry.id).where(PayrollEntry.expense_id == exp.id)):
        raise HTTPException(409, "This expense was created by payroll. Change it from the payroll screen.")
    before = snapshot(exp)
    _reverse_journal(db, "expense", exp.id, user, f"Cancel expense {exp.id}")
    _mark(exp, user, reason)
    flush_or_409(db, exp)
    log_audit(db, user=user, action="void", entity="expenses", entity_id=exp.id, before=before,
              after=snapshot(exp, {"reason": exp.void_reason}), request=request)
    return exp


@router.post("/sales/{invoice_id}/void")
def void_sale(invoice_id: int, data: VoidIn, request: Request, db: Session = Depends(get_db), user: User = Depends(_admin)):
    inv, refunded = _void_sale(db, invoice_id, user, data.reason, request)
    db.commit()
    return {"id": inv.id, "number": inv.number, "status": inv.status, "refunded": str(refunded)}


@router.post("/sales/{invoice_id}/edit", status_code=201)
def edit_sale(invoice_id: int, data: InvoiceCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(_admin)):
    old, _refunded = _void_sale(db, invoice_id, user, "edited", request)
    new = sales_api.post_invoice(data, request, db, user)  # commits both, or raises and nothing persists
    old = db.get(SalesInvoice, invoice_id)
    old.replaced_by_id = new.id
    log_audit(db, user=user, action="edit", entity="sales_invoices", entity_id=old.id,
              after={"replaced_by": new.id, "new_number": new.number}, request=request)
    db.commit()
    return new


@router.post("/purchases/{invoice_id}/void")
def void_purchase(invoice_id: int, data: VoidIn, request: Request, db: Session = Depends(get_db), user: User = Depends(_admin)):
    inv = _void_purchase(db, invoice_id, user, data.reason, request)
    db.commit()
    return {"id": inv.id, "number": inv.number, "status": inv.status}


@router.post("/purchases/{invoice_id}/edit", status_code=201)
def edit_purchase(invoice_id: int, data: PurchaseCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(_admin)):
    _void_purchase(db, invoice_id, user, "edited", request)
    new = purchases_api.post_invoice(data, request, db, user)
    old = db.get(PurchaseInvoice, invoice_id)
    old.replaced_by_id = new.id
    log_audit(db, user=user, action="edit", entity="purchase_invoices", entity_id=old.id,
              after={"replaced_by": new.id, "new_number": new.number}, request=request)
    db.commit()
    return new


@router.post("/expenses/{expense_id}/void")
def void_expense(expense_id: int, data: VoidIn, request: Request, db: Session = Depends(get_db), user: User = Depends(_admin)):
    exp = _void_expense(db, expense_id, user, data.reason, request)
    db.commit()
    return {"id": exp.id, "status": exp.status}


@router.post("/expenses/{expense_id}/edit", status_code=201)
def edit_expense(expense_id: int, data: ExpenseCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(_admin)):
    """Editing a posted expense at any time: the old row is reversed and the corrected one is
    posted in the same transaction, so treasury, payables and the P&L move together and always
    match the last edit. The audit row keeps the before and after values field by field."""
    old0 = db.get(Expense, expense_id)
    if old0 is None:
        raise HTTPException(404, "Expense not found")
    before = snapshot(old0)
    _void_expense(db, expense_id, user, "edited", request)
    new = accounting_api.create_expense(data, request, db, user)
    old = db.get(Expense, expense_id)
    old.replaced_by_id = new.id
    after = snapshot(db.get(Expense, new.id))
    changed = {k: {"from": before.get(k), "to": after.get(k)} for k in set(before) | set(after)
               if before.get(k) != after.get(k)}
    log_audit(db, user=user, action="edit", entity="expenses", entity_id=old.id,
              before=before, after={**after, "replaced_by": new.id, "changed": changed}, request=request)
    db.commit()
    return new


@router.get("/can")
def can_correct(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {"admin": bool(user.is_active and user.id in _admin_ids(db))}


def _pay_rows(db: Session, model, doc_id: int):
    from app.models import PaymentMethod
    rows = db.execute(select(PaymentMethod.code, model.amount, model.wallet_id).join(PaymentMethod, PaymentMethod.id == model.method_id)
                      .where(model.invoice_id == doc_id).order_by(model.id)).all()
    return [{"method_code": c, "amount": str(a), "wallet_id": w} for c, a, w in rows]


def _line_rows(db: Session, line_model, doc_id: int, price_field: str):
    from app.models import Color, Product, Size
    rows = db.execute(
        select(line_model, ProductVariant, Product, Size.name, Color.name)
        .join(ProductVariant, ProductVariant.id == line_model.variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
        .outerjoin(Size, Size.id == ProductVariant.size_id).outerjoin(Color, Color.id == ProductVariant.color_id)
        .where(line_model.invoice_id == doc_id).order_by(line_model.id)).all()
    return [{"variant_id": v.id, "name": p.name, "code": p.code, "sku": v.sku, "size": sn, "color": cn,
             "qty": str(l.qty), "price": str(getattr(l, price_field))} for l, v, p, sn, cn in rows]


@router.get("/{kind}/{doc_id}")
def edit_payload(kind: str, doc_id: int, db: Session = Depends(get_db), user: User = Depends(_admin)):
    """Everything the edit screen needs, plus whether the document can be changed at all and why not."""
    from app.models import PurchasePayment, SalesPayment
    if kind == "sales":
        d = db.get(SalesInvoice, doc_id)
        if d is None:
            raise HTTPException(404, "Invoice not found")
        blocked = ("cancelled" if d.status == "voided" else
                   "returns" if db.scalar(select(func.count(SalesReturn.id)).where(SalesReturn.invoice_id == d.id)) else None)
        return {"kind": kind, "id": d.id, "number": d.number, "status": d.status, "blocked": blocked,
                "warehouse_id": d.warehouse_id, "party_id": d.customer_id, "party_name": d.customer_name,
                "discount": str(d.discount), "note": d.note, "total": str(d.total),
                "lines": _line_rows(db, SalesInvoiceLine, d.id, "unit_price"), "payments": _pay_rows(db, SalesPayment, d.id)}
    if kind == "purchases":
        d = db.get(PurchaseInvoice, doc_id)
        if d is None:
            raise HTTPException(404, "Purchase not found")
        blocked = ("cancelled" if d.status == "voided" else
                   "returns" if db.scalar(select(func.count(PurchaseReturn.id)).where(PurchaseReturn.invoice_id == d.id)) else None)
        return {"kind": kind, "id": d.id, "number": d.number, "status": d.status, "blocked": blocked,
                "warehouse_id": d.warehouse_id, "party_id": d.supplier_id, "party_name": d.supplier_name,
                "discount": "0", "note": d.note, "total": str(d.total),
                "lines": _line_rows(db, PurchaseInvoiceLine, d.id, "unit_cost"), "payments": _pay_rows(db, PurchasePayment, d.id)}
    raise HTTPException(404, "Unknown document type")
