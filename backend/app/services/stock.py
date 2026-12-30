"""Shared stock engine: warehouse/variant resolution, brand/branch scope checks and the
atomic ledger move. Used by the inventory and sales APIs.

Concurrency contract: the balance update is a single atomic conditional UPDATE
(SET on_hand = on_hand + qty WHERE id AND on_hand + qty >= 0). Concurrent requests
serialize on the row lock; the loser re-evaluates the guard against the winner's
committed value, gets rowcount 0 and is refused with 409. The on_hand >= 0 CHECK in the
schema is only the last line of defence behind this. Missing balance rows are created
inside a savepoint so the loser of a first-move race re-reads the winner's row instead
of aborting the whole request."""
from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Product, ProductVariant, StockBalance, StockMove, User, Warehouse
from app.services.access import get_scope
from app.services.crud import flush_or_409
from app.services.scoping import visible_branch_ids, visible_brand_ids


def brand_scope(db: Session, user: User, perm: str) -> set[int] | None:
    """None = unrestricted; otherwise the brand ids this user may touch for `perm`."""
    return visible_brand_ids(db, get_scope(db, user, perm))


def check_warehouse_scope(db: Session, user: User, perm: str, warehouse: Warehouse) -> None:
    """Company main warehouses (branch NULL) are visible to every scoped user; branch
    warehouses follow branch/brand scope."""
    scope = get_scope(db, user, perm)
    if scope.unrestricted or warehouse.branch_id is None:
        return
    if warehouse.branch_id not in (visible_branch_ids(db, scope) or set()):
        raise HTTPException(403, "This warehouse is outside your scope")


def check_variant_scope(db: Session, user: User, variant: ProductVariant,
                        brand_ids: set[int] | None) -> None:
    if brand_ids is None:
        return
    if not brand_ids:
        # a role limited to a branch inherits that branch's brands; a branch with none linked means
        # the staff member can sell nothing at all. Say exactly that, instead of "outside your scope".
        raise HTTPException(403, "This branch has no brands linked yet, so its staff cannot sell or buy anything. "
                                 "Link a brand to the branch first.")
    brand_id = db.scalar(select(Product.brand_id).where(Product.id == variant.product_id))
    if brand_id not in brand_ids:
        raise HTTPException(403, "This variant's brand is outside your scope")


def ensure_variant_active(db: Session, variant: ProductVariant) -> None:
    """Archived (inactive) products/variants keep their history but cannot enter NEW sales,
    purchases or transfers. Returns of earlier documents deliberately skip this check."""
    product = db.get(Product, variant.product_id)
    if not variant.is_active or product is None or not product.is_active:
        raise HTTPException(409, f"{variant.sku} is archived and cannot be used in new documents")


def visible_warehouse_ids(db: Session, user: User, perm: str) -> set[int] | None:
    """None = all warehouses; otherwise the ids the user may see for `perm`
    (company main warehouses included)."""
    scope = get_scope(db, user, perm)
    if scope.unrestricted:
        return None
    branch_ids = visible_branch_ids(db, scope) or set()
    return set(db.scalars(select(Warehouse.id)
                          .where((Warehouse.branch_id.is_(None)) |
                                 (Warehouse.branch_id.in_(branch_ids)))))


def get_warehouse(db: Session, warehouse_id: int) -> Warehouse:
    warehouse = db.get(Warehouse, warehouse_id)
    if warehouse is None:
        raise HTTPException(404, "Warehouse not found")
    return warehouse


def resolve_variant(db: Session, variant_id: int | None, barcode: str | None) -> ProductVariant:
    if variant_id is not None:
        variant = db.get(ProductVariant, variant_id)
    else:
        variant = db.scalar(select(ProductVariant).where(ProductVariant.barcode == barcode.strip()))
    if variant is None:
        raise HTTPException(404, "Variant not found")
    return variant


def balance_row(db: Session, warehouse: Warehouse, variant: ProductVariant) -> StockBalance:
    balance = db.scalar(select(StockBalance).where(StockBalance.warehouse_id == warehouse.id,
                                                   StockBalance.variant_id == variant.id))
    if balance is None:
        balance = StockBalance(company_id=warehouse.company_id, warehouse_id=warehouse.id,
                               variant_id=variant.id, on_hand=0)
        try:
            with db.begin_nested():
                db.add(balance)
                db.flush()
        except IntegrityError:
            balance = db.scalar(select(StockBalance).where(StockBalance.warehouse_id == warehouse.id,
                                                           StockBalance.variant_id == variant.id))
    return balance


def apply_move(db: Session, warehouse: Warehouse, variant: ProductVariant, kind: str,
               signed_qty, user: User, note: str | None) -> tuple[StockMove, StockBalance]:
    """One ledger move + its atomic balance update. Caller commits. 409 when the move
    would take the balance below zero; anything flushed earlier in this request is rolled
    back so multi-line operations (transfers, invoices) stay atomic."""
    balance = balance_row(db, warehouse, variant)
    stmt = (update(StockBalance)
            .where(StockBalance.id == balance.id,
                   StockBalance.on_hand + signed_qty >= 0)
            .values(on_hand=StockBalance.on_hand + signed_qty)
            .execution_options(synchronize_session=False))
    if db.execute(stmt).rowcount != 1:
        db.rollback()
        current = db.scalar(select(StockBalance.on_hand).where(StockBalance.id == balance.id))
        raise HTTPException(409, f"Insufficient stock: on hand {current}, move {signed_qty}")
    move = StockMove(company_id=warehouse.company_id, warehouse_id=warehouse.id,
                     variant_id=variant.id, kind=kind, qty=signed_qty, note=note,
                     created_by_id=user.id)
    flush_or_409(db, move)
    db.refresh(balance)
    # Transfers preserve total on-hand (a clamp mid-transfer would see the half-moved
    # total and corrupt the pool); purchase/sale pools are handled by the posting caller.
    if kind not in ("purchase", "sale", "transfer"):
        clamp_cost_pool(db, variant.id)
    return move, balance


def _cost_row(db: Session, variant_id: int) -> "VariantCost":
    """The variant's cost-pool row under a row lock (created inside a savepoint so the
    loser of a first-purchase race re-reads the winner's row, same pattern as balances)."""
    from app.models import VariantCost
    row = db.scalar(select(VariantCost).where(VariantCost.variant_id == variant_id)
                    .with_for_update())
    if row is not None:
        return row
    row = VariantCost(variant_id=variant_id, costed_qty=0, costed_value=0)
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
    except IntegrityError:
        pass
    return db.scalar(select(VariantCost).where(VariantCost.variant_id == variant_id)
                     .with_for_update())


def add_cost_pool(db: Session, variant_id: int, qty, unit_cost) -> None:
    """Purchase receipt: qty enters the costed pool at its actual unit cost."""
    from decimal import Decimal
    row = _cost_row(db, variant_id)
    row.costed_qty = row.costed_qty + Decimal(qty)
    row.costed_value = row.costed_value + Decimal(qty) * Decimal(unit_cost)
    flush_or_409(db, row)


def add_cost_value(db: Session, variant_id: int, amount) -> None:
    """Capitalise money onto units already in the pool (customs, transport, repairs on a car).

    Value only, no quantity: the units are already there, and their average cost goes up by the
    amount spent on them. This is what keeps a car's profit real without inventing a purchase row.
    """
    from decimal import Decimal
    row = _cost_row(db, variant_id)
    # Value may be capitalised before the purchase row is typed (a car that arrived on a deposit):
    # the amount joins the pool and lands on the units as soon as they are received.
    row.costed_value = row.costed_value + Decimal(amount)
    flush_or_409(db, row)


def consume_cost_pool(db: Session, variant_id: int, qty) -> "tuple[Decimal, Decimal | None]":
    """Sale: draw up to `qty` units from the costed pool (costed-first policy for mixed
    pools). Returns (costed_qty, moving-average unit cost at full precision, or None when
    nothing was costed). The remainder of the sale is uncosted and stays so forever."""
    from decimal import Decimal
    qty = Decimal(qty)
    row = _cost_row(db, variant_id)
    take = min(qty, row.costed_qty)
    if take <= 0:
        return Decimal(0), None
    avg = row.costed_value / row.costed_qty  # full internal precision, no rounding here
    row.costed_qty = row.costed_qty - take
    row.costed_value = row.costed_value - take * avg
    if row.costed_qty == 0:
        row.costed_value = Decimal(0)  # no fractional residue after the last unit
    flush_or_409(db, row)
    return take, avg


def clamp_cost_pool(db: Session, variant_id: int) -> None:
    """After uncosted moves (receive/adjust/stocktake): the costed pool can never exceed
    total on-hand. If a downward move cuts into it, scale the value down proportionally.
    Company-wide costing scope: one pool per variant across all warehouses."""
    from decimal import Decimal
    from app.models import StockBalance as SB
    total = db.scalar(select(func.coalesce(func.sum(SB.on_hand), 0))
                      .where(SB.variant_id == variant_id)) or Decimal(0)
    row = _cost_row(db, variant_id)
    if row.costed_qty > total:
        row.costed_value = row.costed_value * (total / row.costed_qty) if total > 0 else Decimal(0)
        row.costed_qty = total
        flush_or_409(db, row)
