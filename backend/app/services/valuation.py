"""One stock valuation, used by every screen that shows what the stock is worth.

The rule (one rule, everywhere): a variant's unit cost is the moving average of its costed units
(the purchase cost pool); a variant with nothing costed falls back to its wholesale price; a
variant with neither has no cost, so its value is unknown and counted separately instead of being
guessed. Quantity is what the stock ledger holds.

The products screen and the inventory screen both read their money from here, so the two can never
show two different numbers again.
"""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

CENT = Decimal("0.01")


def _dec(x) -> Decimal | None:
    if x is None:
        return None
    return Decimal(str(x))


def unit_cost(pool, variant) -> Decimal | None:
    """Average cost of the costed units, else the wholesale price, else None (unknown)."""
    if pool is not None and pool.costed_qty and Decimal(pool.costed_qty) > 0:
        return (Decimal(pool.costed_value) / Decimal(pool.costed_qty)).quantize(CENT)
    wholesale = _dec(getattr(variant, "wholesale_price", None))
    return wholesale.quantize(CENT) if wholesale is not None else None


def variant_quantities(db: Session, warehouse_id: int | None = None, warehouse_ids=None) -> dict[int, Decimal]:
    """On hand per variant (all warehouses unless one is named)."""
    from app.models import StockBalance
    q = select(StockBalance.variant_id, func.coalesce(func.sum(StockBalance.on_hand), 0)).group_by(StockBalance.variant_id)
    if warehouse_id is not None:
        q = q.where(StockBalance.warehouse_id == warehouse_id)
    elif warehouse_ids is not None:
        q = q.where(StockBalance.warehouse_id.in_(list(warehouse_ids)))
    return {vid: Decimal(str(qty or 0)) for vid, qty in db.execute(q)}


def variant_costs(db: Session, variant_ids=None) -> dict[int, tuple[Decimal | None, Decimal | None]]:
    """variant_id -> (unit cost, unit retail-less value is computed by the caller)."""
    from app.models import ProductVariant, VariantCost
    pools = {p.variant_id: p for p in db.scalars(select(VariantCost))}
    q = select(ProductVariant)
    if variant_ids is not None:
        q = q.where(ProductVariant.id.in_(list(variant_ids)))
    out: dict[int, Decimal | None] = {}
    for v in db.scalars(q):
        out[v.id] = unit_cost(pools.get(v.id), v)
    return out


def stock_valuation(db: Session, warehouse_id: int | None = None, warehouse_ids=None) -> dict:
    """Total value of the stock plus what could not be priced, in one pass.

    Returns {"total_value", "unpriced_units", "unpriced_variants", "units", "by_variant"} where
    by_variant maps variant_id -> {"qty", "unit_cost", "value"}.
    """
    qty = variant_quantities(db, warehouse_id=warehouse_id, warehouse_ids=warehouse_ids)
    costs = variant_costs(db, list(qty.keys()) or None)
    total = Decimal(0)
    units = Decimal(0)
    unpriced_units = Decimal(0)
    unpriced_variants = 0
    by_variant: dict[int, dict] = {}
    for vid, q in qty.items():
        unit = costs.get(vid)
        value = (q * unit).quantize(CENT) if unit is not None else None
        if value is None:
            if q != 0:
                unpriced_variants += 1
                unpriced_units += q
        else:
            total += value
        units += q
        by_variant[vid] = {"qty": q, "unit_cost": unit, "value": value}
    return {"total_value": total.quantize(CENT), "unpriced_units": unpriced_units,
            "unpriced_variants": unpriced_variants, "units": units, "by_variant": by_variant}
