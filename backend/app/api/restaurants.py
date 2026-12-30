"""The restaurants module: tables, the open order on each table, and dish recipes.

The order is a normal sales invoice. This router never creates a sale of its own; it records
which table the invoice belongs to, and what a dish consumes from stock.
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.timeutil import utcnow
from app.services.modules import company_id as modules_company_id
from app.models import (Color, Product, ProductVariant, RestOrder, RestRecipe, RestTable,
                        SalesInvoice, Size, User)

router = APIRouter(prefix="/restaurants", tags=["restaurants"])

VIEW = require_permission("restaurants.view")
UPDATE = require_permission("restaurants.update")


class TableIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    area: str | None = None
    seats: int | None = None


class TablePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = None
    area: str | None = None
    seats: int | None = None
    status: str | None = None


class OrderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    table_id: int
    invoice_id: int | None = None
    guests: int | None = None


class RecipeLine(BaseModel):
    component_variant_id: int
    qty: float = 1


class RecipeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lines: list[RecipeLine] = []


@router.get("/tables")
def tables(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    rows = db.scalars(select(RestTable).order_by(RestTable.name)).all()
    open_orders = {o.table_id: o for o in db.scalars(select(RestOrder).where(RestOrder.closed_at.is_(None)))}
    out = []
    for t in rows:
        order = open_orders.get(t.id)
        total = None
        if order and order.invoice_id:
            inv = db.get(SalesInvoice, order.invoice_id)
            total = float(inv.total) if inv is not None and inv.total is not None else None
        out.append({"id": t.id, "name": t.name, "area": t.area, "seats": t.seats,
                    "status": t.status, "open_order_id": order.id if order else None,
                    "invoice_id": order.invoice_id if order else None, "total": total,
                    "opened_at": order.opened_at.isoformat() if order and order.opened_at else None})
    return {"tables": out}


@router.post("/tables")
def add_table(payload: TableIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    name = payload.name.strip()
    if not name:
        raise HTTPException(400, "اسم الطاولة مطلوب")
    if db.scalar(select(RestTable).where(RestTable.name == name)):
        raise HTTPException(409, "فيه طاولة بنفس الاسم")
    row = RestTable(name=name, area=payload.area, seats=payload.seats,
                    company_id=modules_company_id(db))
    db.add(row)
    db.commit()
    return {"id": row.id, "name": row.name}


@router.patch("/tables/{table_id}")
def patch_table(table_id: int, payload: TablePatch, db: Session = Depends(get_db),
                user: User = Depends(UPDATE)):
    row = db.get(RestTable, table_id)
    if row is None:
        raise HTTPException(404, "الطاولة مش موجودة")
    for field in ("name", "area", "seats", "status"):
        value = getattr(payload, field)
        if value is not None:
            if field == "status" and value not in ("free", "busy", "reserved"):
                raise HTTPException(400, "حالة الطاولة غير معروفة")
            setattr(row, field, value)
    db.commit()
    return {"id": row.id, "status": row.status}


@router.post("/orders")
def open_order(payload: OrderIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    table = db.get(RestTable, payload.table_id)
    if table is None:
        raise HTTPException(404, "الطاولة مش موجودة")
    if db.scalar(select(RestOrder).where(RestOrder.table_id == table.id, RestOrder.closed_at.is_(None))):
        raise HTTPException(409, "الطاولة عليها طلب مفتوح")
    if payload.invoice_id is not None and db.get(SalesInvoice, payload.invoice_id) is None:
        raise HTTPException(404, "الفاتورة مش موجودة")
    order = RestOrder(table_id=table.id, invoice_id=payload.invoice_id, guests=payload.guests,
                      opened_at=utcnow())
    db.add(order)
    table.status = "busy"
    db.commit()
    return {"id": order.id}


@router.post("/orders/{order_id}/close")
def close_order(order_id: int, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    order = db.get(RestOrder, order_id)
    if order is None:
        raise HTTPException(404, "الطلب مش موجود")
    order.closed_at = utcnow()
    table = db.get(RestTable, order.table_id)
    if table is not None:
        table.status = "free"
    db.commit()
    return {"id": order.id, "closed": True}


@router.get("/recipes/{product_id}")
def get_recipe(product_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    rows = db.execute(
        select(RestRecipe, Product.name, ProductVariant.barcode, Size.name, Color.name)
        .join(ProductVariant, ProductVariant.id == RestRecipe.component_variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
        .outerjoin(Size, Size.id == ProductVariant.size_id)
        .outerjoin(Color, Color.id == ProductVariant.color_id)
        .where(RestRecipe.product_id == product_id)).all()
    return {"lines": [{
        "id": r.id, "component_variant_id": r.component_variant_id, "qty": float(r.qty),
        "name": n, "barcode": bc, "size": s, "colour": c,
    } for r, n, bc, s, c in rows]}


@router.put("/recipes/{product_id}")
def set_recipe(product_id: int, payload: RecipeIn, db: Session = Depends(get_db),
               user: User = Depends(UPDATE)):
    if db.get(Product, product_id) is None:
        raise HTTPException(404, "الصنف مش موجود")
    for old in db.scalars(select(RestRecipe).where(RestRecipe.product_id == product_id)):
        db.delete(old)
    db.flush()
    for line in payload.lines:
        if db.get(ProductVariant, line.component_variant_id) is None:
            raise HTTPException(400, "مكوّن غير موجود")
        db.add(RestRecipe(product_id=product_id, component_variant_id=line.component_variant_id,
                          qty=line.qty))
    db.commit()
    return {"product_id": product_id, "lines": len(payload.lines)}
