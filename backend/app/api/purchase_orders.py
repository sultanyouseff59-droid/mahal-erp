"""Purchase orders: what you ordered from a supplier before the goods arrive. A PO moves no stock and
posts nothing. Receiving goods against it runs the normal purchase-invoice flow (stock, cost, ledger,
audit) in the same transaction and then records what arrived on the order."""
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import purchases as purchases_api
from app.api.deps import require_permission
from app.core.database import get_db
from app.models import Company, ProductVariant, PurchaseOrder, PurchaseOrderLine, Supplier, User
from app.schemas.purchases import PurchaseCreate, PurchaseLineIn, TenderIn
from app.services.audit import log_audit, snapshot
from app.services.crud import flush_or_409
from app.services.stock import brand_scope, check_variant_scope, check_warehouse_scope, ensure_variant_active, get_warehouse

router = APIRouter(prefix="/purchases/orders", tags=["purchases"])
VIEW = require_permission("purchases.view")
CREATE = require_permission("purchases.create")


class OrderLineIn(BaseModel):
    variant_id: int
    qty: Decimal = Field(gt=0, le=999999)


class OrderCreate(BaseModel):
    warehouse_id: int
    supplier_id: int | None = None
    supplier_name: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=500)
    lines: list[OrderLineIn] = Field(min_length=1, max_length=200)


class ReceiveLine(BaseModel):
    line_id: int
    qty: Decimal = Field(gt=0, le=999999)
    unit_cost: Decimal = Field(ge=0, le=999999999.99)


class ReceiveIn(BaseModel):
    lines: list[ReceiveLine] = Field(min_length=1, max_length=200)
    payments: list[TenderIn] | None = Field(default=None, max_length=10)


def _out(db: Session, o: PurchaseOrder) -> dict:
    lines = db.scalars(select(PurchaseOrderLine).where(PurchaseOrderLine.order_id == o.id).order_by(PurchaseOrderLine.id)).all()
    vs = {v.id: v for v in db.scalars(select(ProductVariant).where(ProductVariant.id.in_([l.variant_id for l in lines])))}
    return {"id": o.id, "number": o.number, "warehouse_id": o.warehouse_id, "supplier_id": o.supplier_id,
            "supplier_name": o.supplier_name, "status": o.status, "note": o.note, "created_at": o.created_at.isoformat(),
            "lines": [{"id": l.id, "variant_id": l.variant_id, "sku": vs[l.variant_id].sku, "qty_ordered": str(l.qty_ordered),
                       "qty_received": str(l.qty_received)} for l in lines]}


def _order(db: Session, user: User, order_id: int, lock: bool = False) -> PurchaseOrder:
    q = select(PurchaseOrder).where(PurchaseOrder.id == order_id)
    o = db.scalar(q.with_for_update() if lock else q)
    if o is None:
        raise HTTPException(404, "Order not found")
    check_warehouse_scope(db, user, "purchases.view", get_warehouse(db, o.warehouse_id))
    return o


@router.post("", status_code=201)
def create_order(data: OrderCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(CREATE)):
    wh = get_warehouse(db, data.warehouse_id)
    check_warehouse_scope(db, user, "purchases.create", wh)
    brands = brand_scope(db, user, "purchases.create")
    seen: set[int] = set()
    for l in data.lines:
        if l.variant_id in seen:
            raise HTTPException(422, "Duplicate variant in lines")
        seen.add(l.variant_id)
        v = db.get(ProductVariant, l.variant_id)
        if v is None:
            raise HTTPException(404, f"Variant {l.variant_id} not found")
        check_variant_scope(db, user, v, brands)
        ensure_variant_active(db, v)
    if data.supplier_id is not None:
        s = db.get(Supplier, data.supplier_id)
        if s is None or not s.is_active or s.company_id != wh.company_id:
            raise HTTPException(422, "supplier_id is invalid or inactive")
    company = db.scalar(select(Company).where(Company.id == wh.company_id).with_for_update())
    n = db.scalar(select(func.count(PurchaseOrder.id)).where(PurchaseOrder.company_id == company.id)) + 1
    o = PurchaseOrder(company_id=company.id, number=f"ORD-{n:06d}", warehouse_id=wh.id, supplier_id=data.supplier_id,
                      supplier_name=data.supplier_name, status="draft", note=data.note, created_by_id=user.id)
    flush_or_409(db, o)
    for l in data.lines:
        flush_or_409(db, PurchaseOrderLine(order_id=o.id, variant_id=l.variant_id, qty_ordered=l.qty))
    log_audit(db, user=user, action="create", entity="purchase_orders", entity_id=o.id, after=snapshot(o), request=request)
    db.commit()
    return _out(db, o)


@router.get("")
def list_orders(status: str | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    q = select(PurchaseOrder).order_by(PurchaseOrder.id.desc()).limit(200)
    if status:
        q = q.where(PurchaseOrder.status == status)
    out = []
    for o in db.scalars(q):
        try:
            check_warehouse_scope(db, user, "purchases.view", get_warehouse(db, o.warehouse_id))
        except HTTPException:
            continue
        out.append(_out(db, o))
    return out


@router.get("/{order_id}")
def get_order(order_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    return _out(db, _order(db, user, order_id))


def _transition(order_id: int, new: str, allowed: set[str], request: Request, db: Session, user: User):
    o = _order(db, user, order_id, lock=True)
    check_warehouse_scope(db, user, "purchases.create", get_warehouse(db, o.warehouse_id))
    if o.status not in allowed:
        raise HTTPException(409, f"An order that is {o.status} cannot be set to {new}")
    before = snapshot(o)
    o.status = new
    log_audit(db, user=user, action="update", entity="purchase_orders", entity_id=o.id, before=before, after=snapshot(o), request=request)
    db.commit()
    return _out(db, o)


@router.post("/{order_id}/mark-ordered")
def mark_ordered(order_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(CREATE)):
    return _transition(order_id, "ordered", {"draft"}, request, db, user)


@router.post("/{order_id}/cancel")
def cancel_order(order_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(CREATE)):
    o = db.get(PurchaseOrder, order_id)
    if o is not None and db.scalar(select(func.coalesce(func.sum(PurchaseOrderLine.qty_received), 0)).where(PurchaseOrderLine.order_id == o.id)) > 0:
        raise HTTPException(409, "Goods were already received against this order; it cannot be cancelled")
    return _transition(order_id, "cancelled", {"draft", "ordered"}, request, db, user)


@router.post("/{order_id}/receive", status_code=201)
def receive(order_id: int, data: ReceiveIn, request: Request, db: Session = Depends(get_db), user: User = Depends(CREATE)):
    o = _order(db, user, order_id, lock=True)
    if o.status != "ordered":
        raise HTTPException(409, "Only an order marked as ordered can receive goods")
    lines = {l.id: l for l in db.scalars(select(PurchaseOrderLine).where(PurchaseOrderLine.order_id == o.id).with_for_update())}
    got: dict[int, ReceiveLine] = {}
    for r in data.lines:
        l = lines.get(r.line_id)
        if l is None:
            raise HTTPException(422, f"Line {r.line_id} is not on this order")
        if r.line_id in got:
            raise HTTPException(422, "Duplicate line in receipt")
        if r.qty > l.qty_ordered - l.qty_received:
            raise HTTPException(409, f"Only {l.qty_ordered - l.qty_received} still expected for line {r.line_id}")
        got[r.line_id] = r
    purchase = PurchaseCreate(warehouse_id=o.warehouse_id, supplier_id=o.supplier_id, supplier_name=o.supplier_name,
                              payments=data.payments, note=f"Received against {o.number}",
                              lines=[PurchaseLineIn(variant_id=lines[i].variant_id, qty=r.qty, unit_cost=r.unit_cost) for i, r in got.items()])
    real_commit = db.commit
    db.commit = db.flush  # type: ignore[method-assign]  # one transaction: purchase + order update
    try:
        inv = purchases_api.post_invoice(purchase, request, db, user)
        before = snapshot(o)
        for i, r in got.items():
            lines[i].qty_received = lines[i].qty_received + r.qty
        if all(l.qty_received >= l.qty_ordered for l in lines.values()):
            o.status = "received"
        db.flush()
        log_audit(db, user=user, action="receive", entity="purchase_orders", entity_id=o.id, before=before, after=snapshot(o), request=request)
    except BaseException:
        db.commit = real_commit  # type: ignore[method-assign]
        db.rollback()
        raise
    db.commit = real_commit  # type: ignore[method-assign]
    db.commit()
    return {"order": _out(db, o), "invoice_id": getattr(inv, "id", None) if not isinstance(inv, dict) else inv.get("id")}
