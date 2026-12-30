"""Inventory: the stock ledger (append-only moves), per-warehouse balances, transfers
and stocktakes.

Every quantity change is a StockMove; StockBalance is the maintained per-warehouse total.
Transfers are paired moves grouped by a StockTransfer header; stocktakes compare physical
counts to the ledger and post adjust moves for the deltas. The on_hand >= 0 check is the
last line of defence against concurrent overselling: the loser of a race aborts with 409."""
from decimal import Decimal
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, Base, IdMixin, TimestampMixin

MOVE_KINDS = ("receive", "issue", "adjust", "transfer", "sale", "purchase")


class StockMove(IdMixin, TimestampMixin, Base):
    """One quantity change in one warehouse. qty is signed: receive/purchase/transfer-in > 0,
    issue/sale/transfer-out < 0, adjust any non-zero. Never updated or deleted - corrections
    are new moves."""
    __tablename__ = "stock_moves"
    __table_args__ = (
        CheckConstraint("kind IN ('receive','issue','adjust','transfer','sale','purchase')",
                        name="stock_move_kind_valid"),
        CheckConstraint("qty <> 0", name="stock_move_qty_nonzero"),
    )
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    warehouse_id: Mapped[int] = mapped_column(PK, ForeignKey("warehouses.id"), index=True)
    variant_id: Mapped[int] = mapped_column(PK, ForeignKey("product_variants.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    qty: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    note: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))


class StockBalance(IdMixin, TimestampMixin, Base):
    """Current on-hand per warehouse x variant, kept in the same transaction as the move.
    The CHECK keeps the balance from ever going negative even under concurrent requests."""
    __tablename__ = "stock_balances"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "variant_id"),
        CheckConstraint("on_hand >= 0", name="stock_balance_on_hand_nonneg"),
        CheckConstraint("reserved >= 0", name="stock_balance_reserved_nonneg"),
    )
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    warehouse_id: Mapped[int] = mapped_column(PK, ForeignKey("warehouses.id"), index=True)
    variant_id: Mapped[int] = mapped_column(PK, ForeignKey("product_variants.id"), index=True)
    on_hand: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    # Units promised to a held sale: still on the shelf, but not available to anyone else.
    # Available for sale = on_hand - reserved. Maintained only through the atomic guarded UPDATE
    # in app/services/reservations.py, so it can never drift from the reservations table.
    reserved: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")


class StockTransfer(IdMixin, TimestampMixin, Base):
    """Header grouping one warehouse-to-warehouse transfer.

    A transfer is a document with states, not an instant move: dispatching it takes the units out
    of the sending warehouse and leaves them on the way (status 'in_transit', no destination move
    yet); the receiving side then receives it, which is what puts the units into the destination.
    If the goods never arrive the transfer can be cancelled and the units go back to the sender.
    Transfers recorded before this existed are 'received' because they already moved both sides."""
    __tablename__ = "stock_transfers"
    __table_args__ = (
        CheckConstraint("from_warehouse_id <> to_warehouse_id",
                        name="stock_transfer_distinct_warehouses"),
        CheckConstraint("status IN ('in_transit','received','cancelled')",
                        name="stock_transfer_status_valid"),
    )
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    from_warehouse_id: Mapped[int] = mapped_column(PK, ForeignKey("warehouses.id"), index=True)
    to_warehouse_id: Mapped[int] = mapped_column(PK, ForeignKey("warehouses.id"), index=True)
    note: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(20), default="in_transit", server_default="received")
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StockTransferLine(IdMixin, TimestampMixin, Base):
    """One transferred variant: qty > 0, linked to its out (negative) and in (positive) moves."""
    __tablename__ = "stock_transfer_lines"
    __table_args__ = (CheckConstraint("qty > 0", name="stock_transfer_line_qty_positive"),)
    transfer_id: Mapped[int] = mapped_column(PK, ForeignKey("stock_transfers.id"), index=True)
    variant_id: Mapped[int] = mapped_column(PK, ForeignKey("product_variants.id"), index=True)
    qty: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    out_move_id: Mapped[int] = mapped_column(PK, ForeignKey("stock_moves.id"))
    # NOT NULL in every database already installed, so a dispatched line can never leave it empty:
    # while the transfer is on the way it holds the out move, and receiving replaces it with the real
    # in move. The transfer's status is what says whether the units arrived, never this column.
    in_move_id: Mapped[int] = mapped_column(PK, ForeignKey("stock_moves.id"))


class Stocktake(IdMixin, TimestampMixin, Base):
    """Header of one physical count in one warehouse."""
    __tablename__ = "stocktakes"
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    warehouse_id: Mapped[int] = mapped_column(PK, ForeignKey("warehouses.id"), index=True)
    note: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))


class StocktakeLine(IdMixin, TimestampMixin, Base):
    """One counted variant: what was counted, what the ledger held, the posted delta.
    move_id is NULL when counted equals the ledger (no adjust move needed)."""
    __tablename__ = "stocktake_lines"
    __table_args__ = (CheckConstraint("counted_qty >= 0", name="stocktake_line_counted_nonneg"),)
    stocktake_id: Mapped[int] = mapped_column(PK, ForeignKey("stocktakes.id"), index=True)
    variant_id: Mapped[int] = mapped_column(PK, ForeignKey("product_variants.id"), index=True)
    counted_qty: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    system_qty: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    delta: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    move_id: Mapped[int | None] = mapped_column(PK, ForeignKey("stock_moves.id"))


class StockReservation(IdMixin, TimestampMixin, Base):
    """One line of a held sale holds this many units of this variant in this warehouse.

    The row is the record of the promise; stock_balances.reserved is the running total kept in
    step with it. Status: held (still promised), consumed (the sale posted and the units left),
    released (the held sale was cancelled or its quantity reduced). One row per sales line
    (UNIQUE) so the same promise can never be counted twice."""
    __tablename__ = "stock_reservations"
    __table_args__ = (
        UniqueConstraint("sales_line_id", name="uq_stock_reservation_line"),
        CheckConstraint("qty > 0", name="stock_reservation_qty_positive"),
        CheckConstraint("status IN ('held','consumed','released')", name="stock_reservation_status_valid"),
    )
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    warehouse_id: Mapped[int] = mapped_column(PK, ForeignKey("warehouses.id"), index=True)
    variant_id: Mapped[int] = mapped_column(PK, ForeignKey("product_variants.id"), index=True)
    sales_invoice_id: Mapped[int] = mapped_column(PK, ForeignKey("sales_invoices.id"), index=True)
    sales_line_id: Mapped[int] = mapped_column(PK, ForeignKey("sales_invoice_lines.id"), index=True)
    qty: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    status: Mapped[str] = mapped_column(String(20), default="held", server_default="held")
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
