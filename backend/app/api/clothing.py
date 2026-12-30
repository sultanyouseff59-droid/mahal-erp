"""The clothing module: stock by size and colour, with the season and each size's own minimum.

This module owns no sales, purchase, stock or accounting code. It reads the same balances the
core writes and lays them out the way a clothes shop reads them — a size/colour matrix per item.
Turning the module off hides this screen and refuses these routes; nothing is deleted.
"""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models import Color, Product, ProductVariant, Size, StockBalance, User
from app.services.audit import log_audit
from app.services.stock import brand_scope, visible_warehouse_ids

router = APIRouter(prefix="/clothing", tags=["clothing"])

VIEW = require_permission("clothing.view")
UPDATE = require_permission("clothing.update")

SEASONS = ("summer", "winter", "all")


class SeasonIn(BaseModel):
    season: Literal["summer", "winter", "all"] | None = None


@router.get("/matrix")
def size_colour_matrix(warehouse_id: int | None = None, season: str | None = None,
                       db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """Every item with its sizes down the side and its colours across the top.

    Quantities come from stock_balances — the same number the stock screen prints — and each
    cell carries that size's own minimum, so «قرب يخلص» means something specific.
    """
    wh_ids = visible_warehouse_ids(db, user, "clothing.view")
    brand_ids = brand_scope(db, user, "clothing.view")
    stmt = (select(StockBalance, ProductVariant, Product, Size.name, Color.name)
            .join(ProductVariant, ProductVariant.id == StockBalance.variant_id)
            .join(Product, Product.id == ProductVariant.product_id)
            .outerjoin(Size, Size.id == ProductVariant.size_id)
            .outerjoin(Color, Color.id == ProductVariant.color_id))
    if warehouse_id is not None:
        stmt = stmt.where(StockBalance.warehouse_id == warehouse_id)
    elif wh_ids is not None:
        stmt = stmt.where(StockBalance.warehouse_id.in_(sorted(wh_ids) or [-1]))
    if brand_ids is not None:
        stmt = stmt.where(Product.brand_id.in_(sorted(brand_ids) or [-1]))
    if season in SEASONS:
        stmt = stmt.where(Product.season == season)

    items: dict[int, dict] = {}
    for bal, var, prod, size_name, color_name in db.execute(stmt).all():
        item = items.get(prod.id)
        if item is None:
            item = items[prod.id] = {
                "product_id": prod.id, "name": prod.name, "code": prod.code,
                "season": prod.season, "sizes": set(), "colours": set(), "cells": [],
            }
        qty = float(bal.on_hand or 0)
        size_name = size_name or "—"
        color_name = color_name or "—"
        min_stock = float(var.min_stock) if var.min_stock is not None else None
        item["sizes"].add(size_name)
        item["colours"].add(color_name)
        item["cells"].append({
            "variant_id": var.id, "size": size_name, "colour": color_name,
            "qty": qty, "barcode": var.barcode, "min_stock": min_stock,
            "low": min_stock is not None and qty <= min_stock,
        })

    out = []
    for item in items.values():
        item["sizes"] = sorted(item["sizes"])
        item["colours"] = sorted(item["colours"])
        item["total"] = sum(c["qty"] for c in item["cells"])
        item["low_count"] = sum(1 for c in item["cells"] if c["low"])
        out.append(item)
    out.sort(key=lambda x: x["name"] or "")
    return {"items": out, "warehouse_id": warehouse_id, "season": season}


@router.post("/season/{product_id}")
def set_season(product_id: int, payload: SeasonIn, db: Session = Depends(get_db),
               user: User = Depends(UPDATE)):
    """The season is a property of the item, so it is written on the product itself."""
    prod = db.get(Product, product_id)
    if prod is None:
        raise HTTPException(404, "الصنف مش موجود")
    before = prod.season
    prod.season = payload.season
    log_audit(db, user=user, action="clothing.season", entity="product", entity_id=str(product_id),
              before={"season": before}, after={"season": prod.season})
    db.commit()
    return {"product_id": product_id, "season": prod.season}
