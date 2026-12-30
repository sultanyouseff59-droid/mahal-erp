"""Sales and purchase returns. A return never edits the original document: it adds its own
rows, moves stock back (or out) and posts its own journal entry that offsets the original."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, Base, IdMixin, TimestampMixin


class SalesReturn(IdMixin, TimestampMixin, Base):
    __tablename__ = "sales_returns"
    __table_args__ = (UniqueConstraint("company_id", "number"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    number: Mapped[str] = mapped_column(String(20))
    invoice_id: Mapped[int] = mapped_column(PK, ForeignKey("sales_invoices.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(PK, ForeignKey("customers.id"))
    # Set when money is handed back through a payment method; NULL = credited to the customer's account.
    method_id: Mapped[int | None] = mapped_column(PK, ForeignKey("payment_methods.id"))
    refund_total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    # الجزء اللي خرج فلوس فعلًا من المرتجع؛ الباقي اتقفل على حساب الطرف
    cash_refunded: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    wallet_id: Mapped[int | None] = mapped_column(PK, ForeignKey("wallets.id"), index=True)  # Vodafone Cash number the refund left from
    note: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))
    shift_id: Mapped[int | None] = mapped_column(PK, ForeignKey("shifts.id"), index=True)


class SalesReturnLine(IdMixin, TimestampMixin, Base):
    __tablename__ = "sales_return_lines"
    __table_args__ = (CheckConstraint("qty > 0", name="sales_return_line_qty_positive"),)
    return_id: Mapped[int] = mapped_column(PK, ForeignKey("sales_returns.id"), index=True)
    invoice_line_id: Mapped[int] = mapped_column(PK, ForeignKey("sales_invoice_lines.id"), index=True)
    variant_id: Mapped[int] = mapped_column(PK, ForeignKey("product_variants.id"))
    qty: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    refund_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    costed_qty: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    cost_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    move_id: Mapped[int] = mapped_column(PK, ForeignKey("stock_moves.id"))


class PurchaseReturn(IdMixin, TimestampMixin, Base):
    __tablename__ = "purchase_returns"
    __table_args__ = (UniqueConstraint("company_id", "number"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    number: Mapped[str] = mapped_column(String(20))
    invoice_id: Mapped[int] = mapped_column(PK, ForeignKey("purchase_invoices.id"), index=True)
    supplier_id: Mapped[int | None] = mapped_column(PK, ForeignKey("suppliers.id"))
    # Set when the supplier refunds money into a payment method; NULL = reduces what we owe the supplier.
    method_id: Mapped[int | None] = mapped_column(PK, ForeignKey("payment_methods.id"))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    wallet_id: Mapped[int | None] = mapped_column(PK, ForeignKey("wallets.id"), index=True)  # Vodafone Cash number the supplier refund arrived on
    note: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))
    # المرتجع ما بيتمسحش: الإلغاء بيسيبه في السجل بحالته، وبيعكس القيد والمخزون
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime)
    canceled_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    cancel_reason: Mapped[str | None] = mapped_column(String(300))


class PurchaseReturnLine(IdMixin, TimestampMixin, Base):
    __tablename__ = "purchase_return_lines"
    __table_args__ = (CheckConstraint("qty > 0", name="purchase_return_line_qty_positive"),)
    return_id: Mapped[int] = mapped_column(PK, ForeignKey("purchase_returns.id"), index=True)
    invoice_line_id: Mapped[int] = mapped_column(PK, ForeignKey("purchase_invoice_lines.id"), index=True)
    variant_id: Mapped[int] = mapped_column(PK, ForeignKey("product_variants.id"))
    qty: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    move_id: Mapped[int] = mapped_column(PK, ForeignKey("stock_moves.id"))
