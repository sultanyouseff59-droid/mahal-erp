"""The restaurants module: tables, which core invoice belongs to which table, and recipes.

An order in this module IS a normal sales invoice — the same one the till prints, the same one
that moves stock and posts revenue. The module only adds the table it was opened on and the
ingredients a dish consumes.
"""
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, Base, IdMixin, TimestampMixin


class RestTable(IdMixin, TimestampMixin, Base):
    __tablename__ = "rest_tables"
    __table_args__ = (CheckConstraint("status IN ('free', 'busy', 'reserved')", name="rest_table_status_valid"),)
    # ملكية الطاولة للشركة: من غير العمود ده مكنش ينفع نعرف الطاولة بتاعة مين، فتصفير شركة
    # واحدة كان هيقف عليها (أو يمسحها بالغلط). النهارده بقى كل صف واضح.
    company_id: Mapped[int | None] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    name: Mapped[str] = mapped_column(String(40), unique=True)
    area: Mapped[str | None] = mapped_column(String(60))
    seats: Mapped[int | None] = mapped_column()
    status: Mapped[str] = mapped_column(String(10), default="free", server_default="free")


class RestOrder(IdMixin, TimestampMixin, Base):
    """Links a table to the sales invoice that carries the order. Closing the order does not
    touch the invoice: the till's invoice stays exactly as it was."""
    __tablename__ = "rest_orders"
    table_id: Mapped[int] = mapped_column(PK, ForeignKey("rest_tables.id"), index=True)
    invoice_id: Mapped[int | None] = mapped_column(PK, ForeignKey("sales_invoices.id"), index=True)
    guests: Mapped[int | None] = mapped_column()
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RestRecipe(IdMixin, TimestampMixin, Base):
    """What one sold unit of a dish consumes, in the ingredient's own unit."""
    __tablename__ = "rest_recipes"
    product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), index=True)
    component_variant_id: Mapped[int] = mapped_column(PK, ForeignKey("product_variants.id"), index=True)
    qty: Mapped[float] = mapped_column(Numeric(12, 3), default=1, server_default="1")
