"""Mobile scan API: one code in, one stock answer out.

The phone reads a barcode or a QR that carries a variant SKU and asks this endpoint. Everything
it needs comes back in one response, so a shop-floor scan is one request, not five.

Access: the caller needs inventory.view, and the answer is filtered by the caller's brand scope
like every other module — an out-of-scope code answers 404, exactly as if it did not exist.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models import Product, User, Warehouse
from app.services import stock_lookup
from app.services.stock import (brand_scope, check_warehouse_scope, get_warehouse,
                                visible_warehouse_ids)

router = APIRouter(prefix="/products", tags=["mobile"])

VIEW = require_permission("inventory.view")

NOT_FOUND = "الكود ده مش موجود عندك — راجع الباركود أو ابحث بالاسم"


def _pick_warehouse(db: Session, user: User, warehouse_id: int | None):
    """The warehouse the answer is about. A named one must be inside the caller's scope; without
    one we use the main warehouse, or the first warehouse the caller may see."""
    if warehouse_id is not None:
        warehouse = get_warehouse(db, warehouse_id)
        check_warehouse_scope(db, user, "inventory.view", warehouse)
        return warehouse
    default = stock_lookup.default_warehouse(db)
    visible = visible_warehouse_ids(db, user, "inventory.view")
    if visible is None:
        return default
    if default is not None and default.id in visible:
        return default
    first = db.scalar(select(Warehouse).where(Warehouse.id.in_(visible))
                      .order_by(Warehouse.id)) if visible else None
    if first is None:
        raise HTTPException(403, "مفيش مخزن متاح لحسابك")
    return first


@router.get("/by-code/{code}")
def by_code(code: str, warehouse_id: int | None = None, db: Session = Depends(get_db),
            user: User = Depends(VIEW)):
    """GET /api/v1/products/by-code/{code} — what the phone shows after a scan.

    `code` is the barcode, or the variant SKU (a QR usually carries the SKU).
    """
    variant = stock_lookup.resolve_code(db, code)
    if variant is None:
        raise HTTPException(404, NOT_FOUND)

    brand_ids = brand_scope(db, user, "inventory.view")
    if brand_ids is not None:
        brand_id = db.scalar(select(Product.brand_id).where(Product.id == variant.product_id))
        if brand_id not in brand_ids:
            raise HTTPException(404, NOT_FOUND)     # outside your scope is invisible, not forbidden

    warehouse = _pick_warehouse(db, user, warehouse_id)
    try:
        return stock_lookup.lookup(db, code, warehouse.id if warehouse is not None else None)
    except LookupError:
        raise HTTPException(409, "مفيش مخزن متسجل على النظام لسه")
