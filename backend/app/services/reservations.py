"""Stock reservations for held sales: the units a held sale has promised itself.

A sale the cashier holds for a customer keeps its pieces on the shelf but out of everyone else's
reach: stock_balances.reserved goes up by exactly that quantity, and Available for sale is
on_hand - reserved. The promise is a stock_reservations row tied to its sales line, so the same
line can never be counted twice, and every held sale can be named when a sale is refused.

Concurrency: the same contract as the stock engine. The reservation is a single guarded UPDATE
(SET reserved = reserved + qty WHERE on_hand - reserved >= qty). SQLite ignores SELECT ... FOR
UPDATE, so nothing here depends on it: the database evaluates the guard against the committed value
of the row, and a loser gets rowcount 0 and a 409 instead of overselling.
"""
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import ProductVariant, SalesInvoice, StockBalance, StockReservation, Warehouse
from app.services.stock import balance_row

ZERO = Decimal("0")


def available_of(balance: StockBalance) -> Decimal:
    """What anyone may still sell: never negative, even when a stocktake left less than promised."""
    return max(ZERO, Decimal(balance.on_hand or 0) - Decimal(balance.reserved or 0))


def reserved_for(db: Session, warehouse_id: int, variant_id: int) -> Decimal:
    return Decimal(db.scalar(
        select(func.coalesce(func.sum(StockReservation.qty), 0))
        .where(StockReservation.warehouse_id == warehouse_id,
               StockReservation.variant_id == variant_id,
               StockReservation.status == "held")) or 0)


def held_by(db: Session, warehouse_id: int, variant_id: int) -> list[tuple[str, Decimal]]:
    """The held sales holding this variant in this warehouse, so a refusal can name them."""
    rows = db.execute(
        select(SalesInvoice.number, func.coalesce(func.sum(StockReservation.qty), 0))
        .join(SalesInvoice, SalesInvoice.id == StockReservation.sales_invoice_id)
        .where(StockReservation.warehouse_id == warehouse_id,
               StockReservation.variant_id == variant_id,
               StockReservation.status == "held")
        .group_by(SalesInvoice.number).order_by(SalesInvoice.number)).all()
    return [(n, Decimal(q or 0)) for n, q in rows]


def _shortfall(db: Session, warehouse: Warehouse, variant: ProductVariant, wanted, balance: StockBalance) -> str:
    held = held_by(db, warehouse.id, variant.id)
    msg = (f"الكمية المتاحة من {variant.sku} في {warehouse.name} هي {available_of(balance)} بس، "
           f"والمطلوب {Decimal(wanted)}.")
    if held:
        listing = "، ".join(f"{n} ({q})" for n, q in held)
        msg += f" فيه {Decimal(balance.reserved or 0)} محجوزين لبيع معلّق: {listing}. "
        msg += "لو البيع ده اتلغى أو اترحّل، الكمية ترجع متاحة."
    return msg


def ensure_available(db: Session, warehouse: Warehouse, variant: ProductVariant, qty) -> StockBalance:
    """Refuse a move that would take stock promised to a held sale."""
    balance = balance_row(db, warehouse, variant)
    if available_of(balance) < Decimal(qty):
        raise HTTPException(409, _shortfall(db, warehouse, variant, qty, balance))
    return balance


def reserve_line(db: Session, *, warehouse: Warehouse, variant: ProductVariant, qty,
                 invoice: SalesInvoice, line) -> StockReservation:
    """Reserve exactly qty for this sales line, atomically. Raises 409 and rolls back when short."""
    qty = Decimal(qty)
    balance = balance_row(db, warehouse, variant)
    stmt = (update(StockBalance)
            .where(StockBalance.id == balance.id,
                   StockBalance.on_hand - StockBalance.reserved >= qty)
            .values(reserved=StockBalance.reserved + qty)
            .execution_options(synchronize_session=False))
    if db.execute(stmt).rowcount != 1:
        db.rollback()  # nothing of this document survives a refused reservation
        raise HTTPException(409, _shortfall(db, warehouse, variant, qty, balance))
    db.refresh(balance)
    reservation = StockReservation(company_id=invoice.company_id, warehouse_id=warehouse.id,
                                   variant_id=variant.id, sales_invoice_id=invoice.id,
                                   sales_line_id=line.id, qty=qty, status="held")
    db.add(reservation)
    db.flush()
    return reservation


def _unhold(db: Session, reservation: StockReservation, status: str) -> None:
    """Give the promise back (released) or turn it into a real deduction (consumed)."""
    qty = Decimal(reservation.qty)
    balance_id = db.scalar(select(StockBalance.id).where(
        StockBalance.warehouse_id == reservation.warehouse_id,
        StockBalance.variant_id == reservation.variant_id))
    if balance_id is not None:
        db.execute(update(StockBalance)
                   .where(StockBalance.id == balance_id, StockBalance.reserved >= qty)
                   .values(reserved=StockBalance.reserved - qty)
                   .execution_options(synchronize_session=False))
    reservation.status = status
    reservation.released_at = datetime.now(timezone.utc) if status == "released" else None
    db.flush()


def release(db: Session, reservation: StockReservation) -> None:
    if reservation.status == "held":
        _unhold(db, reservation, "released")


def consume(db: Session, reservation: StockReservation) -> None:
    if reservation.status == "held":
        _unhold(db, reservation, "consumed")


def release_invoice(db: Session, invoice: SalesInvoice) -> int:
    """Release every promise a held sale still owns. Returns how many reservations were released."""
    rows = db.scalars(select(StockReservation).where(StockReservation.sales_invoice_id == invoice.id,
                                                     StockReservation.status == "held")).all()
    for r in rows:
        release(db, r)
    return len(rows)


def reservations_of(db: Session, invoice: SalesInvoice) -> list[StockReservation]:
    return list(db.scalars(select(StockReservation)
                           .where(StockReservation.sales_invoice_id == invoice.id)
                           .order_by(StockReservation.id)))
