"""The furniture module: material, finish, made-to-order, delivery and installation.

Stock, sales and accounting stay in the core; this only records what the piece is made of and
what has to happen after it is sold.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models import FurnitureDetail, Product, ProductVariant, StockBalance, User

router = APIRouter(prefix="/furniture", tags=["furniture"])

VIEW = require_permission("furniture.view")
UPDATE = require_permission("furniture.update")


class FurnitureIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    material: str | None = None
    finish: str | None = None
    made_to_order: bool = False
    lead_days: int | None = None
    delivery_required: bool = False
    install_required: bool = False
    delivery_address: str | None = None
    notes: str | None = None


@router.get("/items")
def items(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    rows = db.execute(select(FurnitureDetail, Product)
                      .join(Product, Product.id == FurnitureDetail.product_id)
                      .order_by(FurnitureDetail.id.desc())).all()
    out = []
    for d, prod in rows:
        qty = db.scalar(select(func.coalesce(func.sum(StockBalance.on_hand), 0))
                        .join(ProductVariant, ProductVariant.id == StockBalance.variant_id)
                        .where(ProductVariant.product_id == prod.id)) or 0
        out.append({
            "product_id": prod.id, "name": prod.name, "code": prod.code,
            "material": d.material, "finish": d.finish, "made_to_order": d.made_to_order,
            "lead_days": d.lead_days, "delivery_required": d.delivery_required,
            "install_required": d.install_required, "delivery_address": d.delivery_address,
            "notes": d.notes, "on_hand": float(qty),
        })
    return {"items": out}


@router.put("/items/{product_id}")
def upsert(product_id: int, payload: FurnitureIn, db: Session = Depends(get_db),
           user: User = Depends(UPDATE)):
    if db.get(Product, product_id) is None:
        raise HTTPException(404, "الصنف مش موجود")
    row = db.scalar(select(FurnitureDetail).where(FurnitureDetail.product_id == product_id))
    if row is None:
        row = FurnitureDetail(product_id=product_id)
        db.add(row)
    for field, value in payload.model_dump().items():
        setattr(row, field, value)
    db.commit()
    return {"product_id": product_id}


@router.get("/candidates")
def candidates(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    taken = set(db.scalars(select(FurnitureDetail.product_id)))
    rows = db.scalars(select(Product).order_by(Product.name).limit(500)).all()
    return {"products": [{"id": p.id, "name": p.name, "code": p.code} for p in rows if p.id not in taken]}
