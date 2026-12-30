"""Phase 2D sales: POS invoices. Selling deducts stock through the shared ledger
(kind 'sale') in the same transaction, so an invoice can never sell stock that is
not on hand, and every sale is traceable from money to units to the audit log."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Text, CheckConstraint, Date, DateTime, Index, Integer, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, Base, IdMixin, TimestampMixin

INVOICE_STATUSES = ("posted", "voided")


class SalesInvoice(IdMixin, TimestampMixin, Base):
    """A posted sale in one warehouse. Numbers are sequential per company (INV-000001).
    v8 posts immediately; void/refund flows come with the returns milestone."""
    __tablename__ = "sales_invoices"
    __table_args__ = (
        UniqueConstraint("company_id", "number"),
        # one key per cart: a repeated submit (double click, retry) finds the invoice it already made
        Index("ix_sales_invoices_client_key", "company_id", "client_key", unique=True),
        # 'held' is a sale the cashier is holding for a customer: it owns a stock reservation but has
        # posted nothing (no stock move, no journal). It becomes 'posted' when the sale completes.
        CheckConstraint("status IN ('held','posted','voided')", name="sales_invoice_status_valid"),
        CheckConstraint("discount >= 0", name="sales_invoice_discount_nonneg"),
        CheckConstraint("total >= 0", name="sales_invoice_total_nonneg"),
    )
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    number: Mapped[str] = mapped_column(String(20))
    warehouse_id: Mapped[int] = mapped_column(PK, ForeignKey("warehouses.id"), index=True)
    customer_name: Mapped[str | None] = mapped_column(String(200))
    customer_id: Mapped[int | None] = mapped_column(PK, ForeignKey("customers.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="posted", server_default="posted")
    discount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    # الضريبة المستخرجة من الإجمالي وقت البيع (شاملة السعر). صفر لما الضريبة تكون مقفولة.
    tax_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    note: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))
    # البياع: الموظف اللي البيعة بتتحسب عليه. الاختيار الصريح وقت البيع، وإلا اللي داخل.
    # الاسم بيتحفظ وقتها كمان عشان الورقة المطبوعة تفضل صح لو الموظف اتغيّر اسمه بعدين.
    salesperson_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"), index=True)
    salesperson_name: Mapped[str | None] = mapped_column(String(200))
    # Correction trail: an invoice is never erased. Cancelling (or editing) it reverses its stock
    # and its journal entry and marks it voided; an edit links to the replacement invoice.
    # Credit terms (آجل): when the rest is due and how often to remind about it.
    due_date: Mapped[date | None] = mapped_column(Date)
    remind_every_days: Mapped[int | None] = mapped_column(Integer)
    last_reminded_on: Mapped[date | None] = mapped_column(Date)
    # Invoice-level discount entered as a percentage (the fixed amount is still in `discount`).
    discount_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    void_reason: Mapped[str | None] = mapped_column(String(300))
    held_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # الوردية اللي الفاتورة دي اتولدت جواها (بس لما إقفال الوردية مفعّل)
    shift_id: Mapped[int | None] = mapped_column(PK, ForeignKey("shifts.id"), index=True)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    replaced_by_id: Mapped[int | None] = mapped_column(PK)
    # the cart's own key, sent by the till screen; NULL for documents made any other way
    client_key: Mapped[str | None] = mapped_column(String(64))


class SalesInvoiceLine(IdMixin, TimestampMixin, Base):
    """One sold variant: qty > 0 at the captured unit price, linked to its stock move."""
    __tablename__ = "sales_invoice_lines"
    __table_args__ = (
        CheckConstraint("qty > 0", name="sales_invoice_line_qty_positive"),
        CheckConstraint("unit_price >= 0", name="sales_invoice_line_price_nonneg"),
    )
    invoice_id: Mapped[int] = mapped_column(PK, ForeignKey("sales_invoices.id"), index=True)
    variant_id: Mapped[int] = mapped_column(PK, ForeignKey("product_variants.id"), index=True)
    qty: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    # Per-type fields recorded at the moment of sale (which batch went out, the serial, the car).
    type_fields: Mapped[str | None] = mapped_column(Text)
    # Cost basis captured at posting (weighted-average purchase cost at that moment).
    # NULL means no purchase cost existed then; a later purchase never rewrites history.
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    # How many of this line's units drew from the costed pool at posting (costed-first
    # policy); the rest (qty - costed_qty) had no cost basis and stays uncosted.
    costed_qty: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    # NULL while the sale is held: nothing has moved yet, the units are only reserved.
    move_id: Mapped[int | None] = mapped_column(PK, ForeignKey("stock_moves.id"))
    # Per-line discount, kept for display/printing. unit_price is already the price charged after it.
    list_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    discount_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))


class SalesPayment(IdMixin, TimestampMixin, Base):
    """One tender on an invoice (cash, Vodafone Cash...). Payments may total less than the
    invoice total; the rest is credit on the customer's account (receivable)."""
    __tablename__ = "sales_payments"
    __table_args__ = (CheckConstraint("amount > 0", name="sales_payment_amount_positive"),)
    invoice_id: Mapped[int] = mapped_column(PK, ForeignKey("sales_invoices.id"), index=True)
    method_id: Mapped[int] = mapped_column(PK, ForeignKey("payment_methods.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    wallet_id: Mapped[int | None] = mapped_column(PK, ForeignKey("wallets.id"), index=True)  # Vodafone Cash number it landed on
