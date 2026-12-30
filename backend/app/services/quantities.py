"""The one calculation for «how many pieces do we have», for every screen.

Every total a screen prints comes from here. A screen that needs a different cut (one warehouse,
one product, one variant, a date in the past) passes a parameter; it does not write its own
SUM(stock_balances.on_hand) again.

Why this module exists: on 16 Dec 2026 the shop read 152 pieces on the products screen and 151 on
the stock screen, one piece apart. Each screen had written its own sum: the products screen summed
on_hand and never subtracted what a held sale had promised, the stock screen summed
max(0, on_hand - reserved). Two sums, two answers.

The three numbers and what they mean:
  on_hand / pieces   physical pieces on the shelf (promised pieces are still on the shelf)
  reserved           pieces a held sale has promised; they cannot be sold twice
  available          pieces that can actually be sold = on_hand - reserved, never below zero per
                     item, so the total is the sum of the numbers he can read on the rows
"""
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.timeutil import shop_day_start_aware, tz_offset
from app.models import Product, ProductVariant, StockBalance, StockMove

ZERO = Decimal(0)


def _balances(db: Session, warehouse_ids: list[int] | None, brand_ids: set[int] | None,
              category_id: int | None, product_ids: list[int] | None, variant_ids: list[int] | None,
              as_of: date | None, tz: int | None, include_archived: bool = False):
    """Rows of (variant, warehouse, on_hand, reserved) for the requested cut, with the quantity
    rewound to the end of `as_of` when a past date is asked for."""
    stmt = (select(StockBalance.variant_id, StockBalance.warehouse_id, StockBalance.on_hand,
                   StockBalance.reserved, Product.id)
            .join(ProductVariant, ProductVariant.id == StockBalance.variant_id)
            .join(Product, Product.id == ProductVariant.product_id))
    if warehouse_ids is not None:
        stmt = stmt.where(StockBalance.warehouse_id.in_(warehouse_ids))
    if brand_ids is not None:
        stmt = stmt.where(Product.brand_id.in_(brand_ids))
    if category_id is not None:
        stmt = stmt.where(Product.category_id == category_id)
    if product_ids is not None:
        stmt = stmt.where(Product.id.in_(product_ids))
    if variant_ids is not None:
        stmt = stmt.where(StockBalance.variant_id.in_(variant_ids))
    # المقاس أو الصنف المؤرشف مش جزء من المعروض: لو عدّيناه هنا ونسيناه في شاشة، الرقمين بيفرقوا
    # قطعة (نفس اللي حصل 16 ديسمبر). الجرد اللي محتاج يشوف المؤرشف بيطلب include_archived=True.
    if not include_archived:
        stmt = stmt.where(ProductVariant.is_active.is_(True), Product.is_active.is_(True))
    after: dict[tuple[int, int], Decimal] = {}
    if as_of is not None:
        end = shop_day_start_aware(as_of + timedelta(days=1), tz_offset(tz))
        for wid, vid, s in db.execute(select(StockMove.warehouse_id, StockMove.variant_id, func.sum(StockMove.qty))
                                      .where(StockMove.created_at >= end)
                                      .group_by(StockMove.warehouse_id, StockMove.variant_id)):
            after[(wid, vid)] = Decimal(s or 0)
    return stmt, after


def variant_stock(db: Session, *, warehouse_ids: list[int] | None = None,
                  brand_ids: set[int] | None = None, category_id: int | None = None,
                  product_ids: list[int] | None = None, variant_ids: list[int] | None = None,
                  as_of: date | None = None, tz: int | None = None) -> dict[int, dict[str, Decimal]]:
    """Per variant: on_hand, reserved, available (summed over the warehouses in the cut)."""
    stmt, after = _balances(db, warehouse_ids, brand_ids, category_id, product_ids, variant_ids, as_of, tz)
    out: dict[int, dict[str, Decimal]] = {}
    for vid, wid, on_hand, reserved, _pid in db.execute(stmt).all():
        q = Decimal(on_hand or 0) - after.get((wid, vid), ZERO)
        r = Decimal(reserved or 0)
        row = out.setdefault(vid, {"on_hand": ZERO, "reserved": ZERO, "available": ZERO})
        row["on_hand"] += q
        row["reserved"] += r
        row["available"] += max(ZERO, q - r)
    return out


def stock_totals(db: Session, *, warehouse_ids: list[int] | None = None,
                 brand_ids: set[int] | None = None, category_id: int | None = None,
                 product_ids: list[int] | None = None, as_of: date | None = None,
                 tz: int | None = None) -> dict[str, str]:
    """The three numbers every screen prints, plus how many items and size/colour rows they cover."""
    stmt, after = _balances(db, warehouse_ids, brand_ids, category_id, product_ids, None, as_of, tz)
    pieces = reserved = available = ZERO
    variants: set[int] = set()
    products: set[int] = set()
    for vid, wid, on_hand, res, pid in db.execute(stmt).all():
        q = Decimal(on_hand or 0) - after.get((wid, vid), ZERO)
        r = Decimal(res or 0)
        pieces += q
        reserved += r
        available += max(ZERO, q - r)
        variants.add(vid)
        products.add(pid)
    return {"pieces": str(pieces), "reserved": str(reserved), "available": str(available),
            "variants": str(len(variants)), "products": str(len(products))}
