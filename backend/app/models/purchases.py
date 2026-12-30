"""Phase 2E purchases: supplier invoices. Posting adds stock through the shared ledger
(kind 'purchase') in the same transaction, capturing the unit cost that later feeds COGS."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Text, CheckConstraint, Date, DateTime, Integer, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, Base, IdMixin, TimestampMixin


class PurchaseInvoice(IdMixin, TimestampMixin, Base):
    """A posted purchase into one warehouse. Numbers are sequential per company (PO-000001)."""
    __tablename__ = "purchase_invoices"
    __table_args__ = (
        UniqueConstraint("company_id", "number"),
        CheckConstraint("status IN ('posted','voided')", name="purchase_invoice_status_valid"),
        CheckConstraint("total >= 0", name="purchase_invoice_total_nonneg"),
    )
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    number: Mapped[str] = mapped_column(String(20))
    warehouse_id: Mapped[int] = mapped_column(PK, ForeignKey("warehouses.id"), index=True)
    supplier_name: Mapped[str | None] = mapped_column(String(200))
    supplier_id: Mapped[int | None] = mapped_column(PK, ForeignKey("suppliers.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="posted", server_default="posted")
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    # Purchase VAT: a rate the user types (0 by default), the amount posted to Input VAT.
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=0, server_default="0")
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    note: Mapped[str | None] = mapped_column(String(500))
    # A free comment the shop writes on the invoice itself (separate from the internal note).
    comment: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))
    # Correction trail: an invoice is never erased. Cancelling (or editing) it reverses its stock
    # and its journal entry and marks it voided; an edit links to the replacement invoice.
    due_date: Mapped[date | None] = mapped_column(Date)
    remind_every_days: Mapped[int | None] = mapped_column(Integer)
    last_reminded_on: Mapped[date | None] = mapped_column(Date)
    void_reason: Mapped[str | None] = mapped_column(String(300))
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    replaced_by_id: Mapped[int | None] = mapped_column(PK)


class PurchaseInvoiceLine(IdMixin, TimestampMixin, Base):
    """One purchased variant: qty > 0 at the captured unit cost, linked to its stock move."""
    __tablename__ = "purchase_invoice_lines"
    __table_args__ = (
        CheckConstraint("qty > 0", name="purchase_invoice_line_qty_positive"),
        CheckConstraint("unit_cost >= 0", name="purchase_invoice_line_cost_nonneg"),
    )
    invoice_id: Mapped[int] = mapped_column(PK, ForeignKey("purchase_invoices.id"), index=True)
    variant_id: Mapped[int] = mapped_column(PK, ForeignKey("product_variants.id"), index=True)
    qty: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    move_id: Mapped[int] = mapped_column(PK, ForeignKey("stock_moves.id"))
    # Per-type fields for this line (chassis/engine/plate, size/colour, IMEI, batch/expiry...).
    # JSON text: what the line carries is decided by the active business type, and hiding a type
    # must never drop what was already recorded.
    type_fields: Mapped[str | None] = mapped_column(Text)


class PurchasePayment(IdMixin, TimestampMixin, Base):
    """Payment made at purchase time; the unpaid rest is owed to the supplier (payable)."""
    __tablename__ = "purchase_payments"
    __table_args__ = (CheckConstraint("amount > 0", name="purchase_payment_amount_positive"),)
    invoice_id: Mapped[int] = mapped_column(PK, ForeignKey("purchase_invoices.id"), index=True)
    method_id: Mapped[int] = mapped_column(PK, ForeignKey("payment_methods.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    wallet_id: Mapped[int | None] = mapped_column(PK, ForeignKey("wallets.id"), index=True)


class PurchaseOrder(IdMixin, TimestampMixin, Base):
    """An order placed with a supplier BEFORE the goods arrive. It moves no stock and posts nothing;
    receiving goods against it creates a normal purchase invoice. Numbers: ORD-000001."""
    __tablename__ = "purchase_orders"
    __table_args__ = (
        UniqueConstraint("company_id", "number"),
        CheckConstraint("status IN ('draft','ordered','received','cancelled')", name="purchase_order_status_valid"),
    )
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    number: Mapped[str] = mapped_column(String(20))
    warehouse_id: Mapped[int] = mapped_column(PK, ForeignKey("warehouses.id"), index=True)
    supplier_id: Mapped[int | None] = mapped_column(PK, ForeignKey("suppliers.id"), index=True)
    supplier_name: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    note: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))


class PurchaseOrderLine(IdMixin, TimestampMixin, Base):
    __tablename__ = "purchase_order_lines"
    __table_args__ = (
        CheckConstraint("qty_ordered > 0", name="purchase_order_line_qty_positive"),
        CheckConstraint("qty_received >= 0", name="purchase_order_line_received_nonneg"),
        UniqueConstraint("order_id", "variant_id"),
    )
    order_id: Mapped[int] = mapped_column(PK, ForeignKey("purchase_orders.id"), index=True)
    variant_id: Mapped[int] = mapped_column(PK, ForeignKey("product_variants.id"), index=True)
    qty_ordered: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    qty_received: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")


class PurchaseInvoiceAttachment(IdMixin, TimestampMixin, Base):
    """A scanned invoice or photo attached to a purchase invoice. The file itself lives under
    data/attachments/purchases/<invoice_id>/ and is only reachable through the API."""
    __tablename__ = "purchase_invoice_attachments"
    invoice_id: Mapped[int] = mapped_column(PK, ForeignKey("purchase_invoices.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    mime: Mapped[str] = mapped_column(String(100))
    size: Mapped[int] = mapped_column(Integer)
    stored_name: Mapped[str] = mapped_column(String(120))
    uploaded_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
