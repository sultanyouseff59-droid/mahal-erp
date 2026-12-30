"""Sales and purchase returns (also the way to void a document: return every unit).
A return adds its own document, moves stock, restores the cost pool and posts its own balanced
journal entry. The original invoice is never edited. Quantities are checked against what is
still returnable under a row lock on the invoice, so two simultaneous returns cannot return
the same unit twice."""
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.timeutil import business_date
from app.models import (Company, JournalEntry, Product, ProductVariant, PurchaseInvoice, PurchaseInvoiceLine, PurchasePayment, PurchaseReturn,
                        PurchaseReturnLine, SalesInvoice, SalesInvoiceLine, SalesReturn, SalesReturnLine,
                        StockBalance, User, VariantCost, Warehouse)
from app.services.audit import log_audit, snapshot
from app.services.crud import flush_or_409
from app.services.ledger import Line, money, post_entry
from app.services.posting import ZERO, allocate, method_by_code
from app.services.stock import (add_cost_pool, apply_move, brand_scope, check_variant_scope, check_warehouse_scope,
                                _cost_row)

router = APIRouter(tags=["returns"])
SALES_REFUND = require_permission("sales.refund")
SALES_VIEW = require_permission("sales.view")
PUR_REFUND = require_permission("purchases.refund")
PUR_VIEW = require_permission("purchases.view")


class ReturnLineIn(BaseModel):
    invoice_line_id: int
    qty: Decimal = Field(gt=0, le=999999)

    @field_validator("qty")
    @classmethod
    def _whole_pieces(cls, v: Decimal) -> Decimal:
        """A clothes shop returns whole pieces; half a shirt is not a return."""
        if Decimal(v) != Decimal(v).to_integral_value():
            raise ValueError("qty must be a whole number")
        return v


class ReturnIn(BaseModel):
    lines: list[ReturnLineIn] = Field(min_length=1, max_length=100)
    # Money goes back through this payment method. Omitted: credited to the customer's/supplier's
    # account when the invoice has one, otherwise through cash.
    method_code: str | None = Field(default=None, max_length=30)
    wallet_id: int | None = None  # Vodafone Cash number, when the refund goes through Vodafone Cash
    note: str | None = Field(default=None, max_length=500)
    # جزء الرد اللي بيخرج فلوس فعلًا. الباقي بيتقفل على حساب العميل (مديونية) — مفيش فلوس تخرج
    # أكتر من اللي اتدفع. لو مش محدد، السلوك القديم: كله على الطريقة المختارة أو على حساب العميل.
    cash_amount: Decimal | None = Field(default=None, ge=0)


def _out(ret, lines, total_field: str):
    return {"id": ret.id, "number": ret.number, "invoice_id": ret.invoice_id, "method_id": ret.method_id,
            "total": getattr(ret, total_field), "note": ret.note, "created_at": ret.created_at,
            "canceled_at": getattr(ret, "canceled_at", None),
            "canceled": bool(getattr(ret, "canceled_at", None)),
            "cancel_reason": getattr(ret, "cancel_reason", None),
            "lines": [{"invoice_line_id": l.invoice_line_id, "variant_id": l.variant_id, "qty": l.qty,
                       "amount": getattr(l, "refund_amount", None) if hasattr(l, "refund_amount") else l.amount}
                      for l in lines]}


def _dedupe(data: ReturnIn):
    ids = [l.invoice_line_id for l in data.lines]
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "Each invoice line may appear once per return")


def _require_posted(db, source_type: str, source_id: int) -> None:
    """A document from before the ledger has no journal entry; reversing it would book a refund
    against revenue that was never recorded, so it is refused until that history is dealt with."""
    if db.scalar(select(JournalEntry.id).where(JournalEntry.source_type == source_type,
                                               JournalEntry.source_id == source_id)) is not None:
        return
    # مستند شراء العربية بيترحّل بقيد «car_purchase» على المنتج، مش بقيد فاتورة شراء — فبنقبل
    # المستند لما يكون فيه عربية وقيد شرائها موجود، بدل ما نرفضه كأنه من قبل اليومية.
    if source_type == "purchase_invoice":
        from app.models import CarDetail, Product, ProductVariant
        car_ids = db.scalars(select(Product.id).join(ProductVariant, ProductVariant.product_id == Product.id)
                             .join(PurchaseInvoiceLine, PurchaseInvoiceLine.variant_id == ProductVariant.id)
                             .where(PurchaseInvoiceLine.invoice_id == source_id)).all()
        for cid in car_ids:
            if db.scalar(select(CarDetail.id).where(CarDetail.product_id == cid)) is None:
                continue
            if db.scalar(select(JournalEntry.id).where(JournalEntry.source_type == "car_purchase",
                                                       JournalEntry.source_id == cid)) is not None:
                return
    raise HTTPException(409, "This document predates the ledger and is not posted; it cannot be returned automatically")


def _brand(db, variant_id: int) -> int:
    return db.scalar(select(Product.brand_id).join(ProductVariant, ProductVariant.product_id == Product.id)
                     .where(ProductVariant.id == variant_id))


@router.post("/sales/invoices/{invoice_id}/returns", status_code=201)
def return_sale(invoice_id: int, data: ReturnIn, request: Request, db: Session = Depends(get_db),
                user: User = Depends(SALES_REFUND)):
    _dedupe(data)
    inv = db.scalar(select(SalesInvoice).where(SalesInvoice.id == invoice_id).with_for_update())
    if inv is None:
        raise HTTPException(404, "Invoice not found")
    wh = db.get(Warehouse, inv.warehouse_id)
    check_warehouse_scope(db, user, "sales.refund", wh)
    if inv.status == "voided":
        raise HTTPException(409, "This invoice was cancelled, so it cannot be returned")
    _require_posted(db, "sales_invoice", inv.id)
    brands = brand_scope(db, user, "sales.refund")
    lines = {l.id: l for l in db.scalars(select(SalesInvoiceLine).where(SalesInvoiceLine.invoice_id == inv.id))}
    prior = {r[0]: (r[1], r[2], r[3]) for r in db.execute(
        select(SalesReturnLine.invoice_line_id, func.sum(SalesReturnLine.qty), func.sum(SalesReturnLine.refund_amount),
               func.sum(SalesReturnLine.costed_qty)).where(SalesReturnLine.invoice_line_id.in_(list(lines)))
        .group_by(SalesReturnLine.invoice_line_id))}
    net = allocate(inv.total, {i: l.line_total for i, l in lines.items()}) if lines else {}
    company = db.scalar(select(Company).where(Company.id == inv.company_id).with_for_update())
    number = f"RET-{db.scalar(select(func.count(SalesReturn.id)).where(SalesReturn.company_id == company.id)) + 1:06d}"
    method = method_by_code(db, company.id, data.method_code) if data.method_code else None
    if method is None and inv.customer_id is None:
        method = method_by_code(db, company.id, "cash")
    from app.services.posting import resolve_wallet
    wallet_id = resolve_wallet(db, company.id, method, data.wallet_id) if method else None
    ret = SalesReturn(company_id=company.id, number=number, invoice_id=inv.id, customer_id=inv.customer_id,
                      method_id=method.id if method else None, wallet_id=wallet_id, refund_total=0, note=data.note, created_by_id=user.id)
    flush_or_409(db, ret)
    db.refresh(ret)
    total = ZERO
    revenue: dict[int, Decimal] = {}
    cogs: dict[int, Decimal] = {}
    for rl in data.lines:
        line = lines.get(rl.invoice_line_id)
        if line is None:
            db.rollback()
            raise HTTPException(422, f"Line {rl.invoice_line_id} is not on this invoice")
        variant = db.get(ProductVariant, line.variant_id)
        check_variant_scope(db, user, variant, brands)
        p_qty, p_ref, p_costed = prior.get(line.id, (ZERO, ZERO, ZERO))
        remaining = line.qty - p_qty
        if rl.qty > remaining:
            db.rollback()
            raise HTTPException(409, f"Only {remaining} unit(s) of line {line.id} can still be returned")
        refund = (net[line.id] - p_ref) if rl.qty == remaining else money(net[line.id] * rl.qty / line.qty)
        costed = min(rl.qty, line.costed_qty - p_costed) if line.unit_cost is not None else ZERO
        cost_amt = money(costed * line.unit_cost) if costed > 0 else ZERO
        move, _ = apply_move(db, wh, variant, "receive", rl.qty, user, f"return {number} of {inv.number}")
        if costed > 0:
            add_cost_pool(db, variant.id, costed, line.unit_cost)
        bid = _brand(db, variant.id)
        revenue[bid] = revenue.get(bid, ZERO) + refund
        if cost_amt > 0:
            cogs[bid] = cogs.get(bid, ZERO) + cost_amt
        total += refund
        flush_or_409(db, SalesReturnLine(return_id=ret.id, invoice_line_id=line.id, variant_id=variant.id,
                                         qty=rl.qty, refund_amount=refund, costed_qty=costed,
                                         cost_amount=cost_amt, move_id=move.id))
    ret.refund_total = total
    # المرتجع بيرجّع الضريبة اللي في الفاتورة الأصلية بنفس نسبتها.
    from app.api.accounting_ext import tax_cfg
    _net, _tax = tax_cfg(db).split(total)
    entry = [Line("4100", debit=a, brand_id=b) for b, a in revenue.items() if a > 0]
    if _tax > 0:
        entry.append(Line("2150", debit=_tax))
    # مرتجع نقدي جوه وردية مفتوحة بيخرج من درج الكاشير، مش من الخزينة
    from app.services import shift as shift_svc
    _drawer = shift_svc.drawer_account(db, company_id=company.id, cashier_id=user.id)
    _shift = shift_svc.current_shift(db, company_id=company.id, cashier_id=user.id) if _drawer else None
    if _shift is not None:
        ret.shift_id = _shift.id
    # تقسيم الرد: اللي اتدفع فعلًا يترد فلوس، والباقي يتقفل على حساب العميل
    cash_out = total if data.cash_amount is None else min(Decimal(str(data.cash_amount)), total)
    credit_part = total - cash_out
    ret.cash_refunded = cash_out
    flush_or_409(db, ret)
    if cash_out > 0:
        if method and _drawer and method.code == "cash":
            entry.append(Line(_drawer, credit=cash_out, cashier_id=user.id))
        else:
            entry.append(Line(method.account_id, credit=cash_out) if method
                         else Line("1200", credit=cash_out, customer_id=inv.customer_id))
    if credit_part > 0:
        entry.append(Line("1200", credit=credit_part, customer_id=inv.customer_id))
    for b, a in cogs.items():
        entry += [Line("1300", debit=a, brand_id=b), Line("5000", credit=a, brand_id=b)]
    if total > 0:
        post_entry(db, company_id=company.id, entry_date=business_date(), lines=entry,
                   source_type="sales_return", source_id=ret.id, memo=f"مرتجع {number} من {inv.number}", user_id=user.id)
    log_audit(db, user=user, action="create", entity="sales_returns", entity_id=ret.id, after=snapshot(ret), request=request)
    db.commit()
    rows = db.scalars(select(SalesReturnLine).where(SalesReturnLine.return_id == ret.id)).all()
    return _out(ret, rows, "refund_total")


@router.get("/sales/invoices/{invoice_id}/returns")
def list_sales_returns(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(SALES_VIEW)):
    rets = db.scalars(select(SalesReturn).where(SalesReturn.invoice_id == invoice_id).order_by(SalesReturn.id)).all()
    return [_out(r, db.scalars(select(SalesReturnLine).where(SalesReturnLine.return_id == r.id)).all(), "refund_total")
            for r in rets]


@router.post("/purchases/invoices/{invoice_id}/returns", status_code=201)
def return_purchase(invoice_id: int, data: ReturnIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(PUR_REFUND)):
    _dedupe(data)
    inv = db.scalar(select(PurchaseInvoice).where(PurchaseInvoice.id == invoice_id).with_for_update())
    if inv is None:
        raise HTTPException(404, "Invoice not found")
    wh = db.get(Warehouse, inv.warehouse_id)
    check_warehouse_scope(db, user, "purchases.refund", wh)
    if inv.status == "voided":
        raise HTTPException(409, "This purchase was cancelled, so it cannot be returned")
    _require_posted(db, "purchase_invoice", inv.id)
    brands = brand_scope(db, user, "purchases.refund")
    lines = {l.id: l for l in db.scalars(select(PurchaseInvoiceLine).where(PurchaseInvoiceLine.invoice_id == inv.id))}
    prior = {r[0]: r[1] for r in db.execute(
        select(PurchaseReturnLine.invoice_line_id, func.sum(PurchaseReturnLine.qty))
        .where(PurchaseReturnLine.invoice_line_id.in_(list(lines))).group_by(PurchaseReturnLine.invoice_line_id))}
    company = db.scalar(select(Company).where(Company.id == inv.company_id).with_for_update())
    number = f"PRT-{db.scalar(select(func.count(PurchaseReturn.id)).where(PurchaseReturn.company_id == company.id)) + 1:06d}"
    method = method_by_code(db, company.id, data.method_code) if data.method_code else None
    if method is None and inv.supplier_id is None:
        method = method_by_code(db, company.id, "cash")
    from app.services.posting import resolve_wallet
    wallet_id = resolve_wallet(db, company.id, method, data.wallet_id) if method else None
    ret = PurchaseReturn(company_id=company.id, number=number, invoice_id=inv.id, supplier_id=inv.supplier_id,
                         method_id=method.id if method else None, wallet_id=wallet_id, total=0, note=data.note, created_by_id=user.id)
    flush_or_409(db, ret)
    db.refresh(ret)
    total = ZERO
    inventory: dict[int, Decimal] = {}
    variance = ZERO
    _touched_products: list[int] = []
    for rl in data.lines:
        line = lines.get(rl.invoice_line_id)
        if line is None:
            db.rollback()
            raise HTTPException(422, f"Line {rl.invoice_line_id} is not on this invoice")
        variant = db.get(ProductVariant, line.variant_id)
        check_variant_scope(db, user, variant, brands)
        remaining = line.qty - prior.get(line.id, ZERO)
        if rl.qty > remaining:
            db.rollback()
            raise HTTPException(409, f"Only {remaining} unit(s) of line {line.id} can still be returned")
        amount = money(rl.qty * line.unit_cost)
        # Inventory is relieved at the CURRENT moving-average cost (same method as sales), for the
        # units that are in the costed pool. The supplier is credited/refunds the ORIGINAL invoice
        # amount. Any difference is booked to 5100 (purchase return cost variance), never forced.
        pool = _cost_row(db, variant.id)
        take_q = min(rl.qty, pool.costed_qty)
        relief = ZERO
        if take_q > 0:
            avg = pool.costed_value / pool.costed_qty
            relief = money(take_q * avg) if take_q < pool.costed_qty else money(pool.costed_value)
            pool.costed_qty = pool.costed_qty - take_q
            pool.costed_value = pool.costed_value - (take_q * avg if pool.costed_qty > 0 else pool.costed_value)
            if pool.costed_qty == 0:
                pool.costed_value = ZERO
            flush_or_409(db, pool)
        # The pool is relieved BEFORE the stock move: the move's clamp then sees a pool that already
        # fits the lower on-hand and cannot scale it down a second time. A refused move (409,
        # units no longer on hand) rolls the whole return back.
        move, _ = apply_move(db, wh, variant, "issue", -rl.qty, user, f"return {number} of {inv.number}")
        bid = _brand(db, variant.id)
        inventory[bid] = inventory.get(bid, ZERO) + relief
        variance += amount - relief
        total += amount
        flush_or_409(db, PurchaseReturnLine(return_id=ret.id, invoice_line_id=line.id, variant_id=variant.id,
                                            qty=rl.qty, amount=amount, move_id=move.id))
        _touched_products.append(variant.product_id)
    ret.total = total
    flush_or_409(db, ret)
    # المرتجع على فاتورة لسه متدفعتش بيقلّل المتبقي الأول — الكاش مابيرجعش لبضاعة ما اتدفعتش.
    paid_before = db.scalar(select(func.coalesce(func.sum(PurchasePayment.amount), 0))
                            .where(PurchasePayment.invoice_id == inv.id)) or ZERO
    unpaid = max(ZERO, (inv.total or ZERO) - paid_before)
    offset = min(total, unpaid)
    cash_part = total - offset
    # PurchaseInvoice مالوش عمود balance_due (المتبقي بيتحسب: الإجمالي − المدفوع)، فمفيش عمود
    # يتعدّل هنا. اللي بيسجّل التقليل هو القيد: مدين 2000 (المورد) بقيمة الجزء غير المدفوع،
    # فحساب المورد هو اللي بيقل، ومكانش فيه أي كتابة على الفاتورة.
    if offset > 0 and cash_part <= 0:
        ret.method_id = None
    entry = [Line("1300", credit=a, brand_id=b) for b, a in inventory.items() if a > 0]
    if variance > 0:
        entry.append(Line("5100", credit=variance))
    elif variance < 0:
        entry.append(Line("5100", debit=-variance))
    # الجزء اللي كان مستحق بيقفل حساب المورد، والجزء اللي اتدفع فعلًا بيرجع كاش/بنك
    if offset > 0:
        entry.append(Line("2000", debit=offset, supplier_id=inv.supplier_id))
    if cash_part > 0:
        entry.append(Line(method.account_id, debit=cash_part) if method else Line("2000", debit=cash_part, supplier_id=inv.supplier_id))
    if total > 0:
        post_entry(db, company_id=company.id, entry_date=business_date(), lines=entry,
                   source_type="purchase_return", source_id=ret.id, memo=f"مرتجع {number} من {inv.number}", user_id=user.id)
    # العربية اللي المرتجع سحبها من المخزن تخرج من المعرض (حالة «مرتجعة للمورد»)، وترجع
    # حالتها زي ما كانت لو المخزون رجع تاني (مرتجع اتلغى/اترجّع).
    from app.api.cars import sync_returned_car_status
    sync_returned_car_status(db, _touched_products)
    log_audit(db, user=user, action="create", entity="purchase_returns", entity_id=ret.id, after=snapshot(ret), request=request)
    db.commit()
    rows = db.scalars(select(PurchaseReturnLine).where(PurchaseReturnLine.return_id == ret.id)).all()
    return _out(ret, rows, "total")


@router.get("/purchases/invoices/{invoice_id}/returns")
def list_purchase_returns(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(PUR_VIEW)):
    rets = db.scalars(select(PurchaseReturn).where(PurchaseReturn.invoice_id == invoice_id).order_by(PurchaseReturn.id)).all()
    return [_out(r, db.scalars(select(PurchaseReturnLine).where(PurchaseReturnLine.return_id == r.id)).all(), "total")
            for r in rets]

@router.get("/purchases/returns")
def list_all_purchase_returns(limit: int = 200, db: Session = Depends(get_db), user: User = Depends(PUR_VIEW)):
    """كل مرتجعات الموردين — الشاشة وتاب «مرتجعات الموردين» بيقروا من هنا.

    الحالة مش مسودة/مرحّل: المرتجع بيتسجّل وبيترحّل قيده في نفس اللحظة، فالحالة
    «مرحّل» لما يكون له قيد في اليومية، و«بدون قيد» لو مستند قديم قبل اليومية.
    """
    from app.models import Supplier
    rows = db.scalars(select(PurchaseReturn).order_by(PurchaseReturn.id.desc()).limit(min(limit, 500))).all()
    posted_ids = set(db.scalars(select(JournalEntry.source_id)
                                .where(JournalEntry.source_type == "purchase_return",
                                       JournalEntry.source_id.in_([r.id for r in rows] or [0]))))
    out = []
    for r in rows:
        inv = db.get(PurchaseInvoice, r.invoice_id) if r.invoice_id else None
        sup = db.get(Supplier, r.supplier_id) if r.supplier_id else None
        lines = db.scalars(select(PurchaseReturnLine).where(PurchaseReturnLine.return_id == r.id)).all()
        out.append({"id": r.id, "number": r.number,
                    "date": (r.created_at.date().isoformat() if getattr(r, "created_at", None) else None),
                    "supplier_id": r.supplier_id, "supplier_name": (sup.name if sup is not None else None),
                    "invoice_id": r.invoice_id, "invoice_number": (inv.number if inv is not None else None),
                    "invoice_date": (inv.created_at.date().isoformat() if inv is not None and getattr(inv, "created_at", None) else None),
                    "total": float(r.total or 0), "note": r.note,
                    "qty": float(sum((l.qty or 0) for l in lines)),
                    "status": ("canceled" if getattr(r, "canceled_at", None) else
                               ("posted" if r.id in posted_ids else "unposted")),
                    "status_ar": ("ملغي" if getattr(r, "canceled_at", None) else
                                  ("مرحّل" if r.id in posted_ids else "بدون قيد")),
                    "canceled": bool(getattr(r, "canceled_at", None)),
                    "cancel_reason": getattr(r, "cancel_reason", None)})
    return {"returns": out, "count": len(out), "total": float(sum(x["total"] for x in out))}

class CancelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default=None, max_length=300)
    confirm: bool = False


@router.post("/purchases/returns/{return_id}/cancel")
def cancel_purchase_return(return_id: int, data: CancelIn, request: Request, db: Session = Depends(get_db),
                           user: User = Depends(PUR_REFUND)):
    """إلغاء مرتجع مورد: بيعكس القيد، بيرجّع الكمية للمخزن، وبيرجّع حالة العربية زي ما كانت.

    المستند نفسه ما بيتمسحش — بيفضل في السجل بحالة «ملغي» مع سبب الإلغاء، لأن الحذف بيمسح
    أثر محاسبة اتسجل خلاص.
    """
    from datetime import datetime as _dt
    from app.models import Account as _Acc, JournalLine as _JL
    ret = db.scalar(select(PurchaseReturn).where(PurchaseReturn.id == return_id).with_for_update())
    if ret is None:
        raise HTTPException(404, "المرتجع مش موجود")
    if getattr(ret, "canceled_at", None) is not None:
        raise HTTPException(409, "المرتجع ده ملغي خلاص")
    if not data.confirm:
        raise HTTPException(422, "لازم تأكيد الإلغاء")
    # السبب إلزامي: إلغاء مرتجع بيحرّك مخزون ورصيد مورد وقيد — «إلغاء» من غير سبب مش توثيق
    _reason = (data.reason or "").strip()
    if len(_reason) < 3:
        raise HTTPException(422, "اكتب سبب إلغاء المرتجع (٣ حروف على الأقل)")
    inv = db.get(PurchaseInvoice, ret.invoice_id)
    wh = db.get(Warehouse, inv.warehouse_id) if inv is not None else None
    rows = db.scalars(select(PurchaseReturnLine).where(PurchaseReturnLine.return_id == ret.id)).all()
    products: list[int] = []
    for rl in rows:
        variant = db.get(ProductVariant, rl.variant_id)
        if variant is None:
            continue
        products.append(variant.product_id)
        if wh is not None:
            # البضاعة بترجع للمخزن تاني بنفس الكمية اللي خرجت
            apply_move(db, wh, variant, "receive", rl.qty, user, f"إلغاء مرتجع {ret.number}")
        unit = (Decimal(str(rl.amount)) / Decimal(str(rl.qty))) if rl.qty else ZERO
        if unit > 0:
            add_cost_pool(db, variant.id, rl.qty, unit)
    # عكس قيد المرتجع سطر بسطر (مدين/دائن مقلوبين) — القيد الأصلي بيفضل في الدفاتر
    entry = db.scalar(select(JournalEntry).where(JournalEntry.source_type == "purchase_return",
                                                JournalEntry.source_id == ret.id))
    if entry is not None:
        rev = []
        for jl in db.scalars(select(_JL).where(_JL.entry_id == entry.id)).all():
            acc = db.get(_Acc, jl.account_id)
            if acc is None:
                continue
            rev.append(Line(acc.code, debit=jl.credit or ZERO, credit=jl.debit or ZERO,
                            supplier_id=jl.supplier_id, brand_id=jl.brand_id, memo="إلغاء مرتجع"))
        if rev:
            post_entry(db, company_id=ret.company_id, entry_date=business_date(), lines=rev,
                       source_type="purchase_return_cancel", source_id=ret.id,
                       memo=f"إلغاء مرتجع {ret.number} — {_reason}", user_id=user.id)
    ret.canceled_at = _dt.now()
    ret.canceled_by_id = getattr(user, "id", None)
    ret.cancel_reason = _reason
    flush_or_409(db, ret)
    # حالة العربية تتبع المخزون: الكمية رجعت ⇒ ترجع لحالتها اللي كانت قبل المرتجع
    from app.api.cars import sync_returned_car_status
    sync_returned_car_status(db, products)
    log_audit(db, user=user, action="cancel", entity="purchase_returns", entity_id=ret.id,
              after=snapshot(ret), request=request)
    db.commit()
    return _out(ret, rows, "total")
