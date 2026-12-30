"""The electronics module: one row per physical unit, with its serial, warranty and service history.

The unit hangs on the variant the core already sells; stock, sales and accounting stay in the
core. Serial numbers exist because a fridge is not interchangeable with another fridge.
"""
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, Base, IdMixin, TimestampMixin


class ElectronicUnit(IdMixin, TimestampMixin, Base):
    __tablename__ = "electronic_units"
    __table_args__ = (
        CheckConstraint("status IN ('in_stock', 'sold', 'service', 'returned')", name="unit_status_valid"),
    )
    variant_id: Mapped[int] = mapped_column(PK, ForeignKey("product_variants.id"), index=True)
    serial_no: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(12), default="in_stock", server_default="in_stock")
    warranty_months: Mapped[int | None] = mapped_column()
    sold_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    warranty_until: Mapped[date | None] = mapped_column(Date, index=True)
    notes: Mapped[str | None] = mapped_column(String(500))


class ElectronicService(IdMixin, TimestampMixin, Base):
    """A maintenance visit for one unit. Cost is recorded here; posting it to expenses stays a
    core action, so the module never invents its own money path."""
    __tablename__ = "electronic_service"
    unit_id: Mapped[int] = mapped_column(PK, ForeignKey("electronic_units.id"), index=True)
    opened_at: Mapped[date] = mapped_column(Date)
    closed_at: Mapped[date | None] = mapped_column(Date)
    fault: Mapped[str | None] = mapped_column(String(300))
    action: Mapped[str | None] = mapped_column(Text)
    cost: Mapped[float | None] = mapped_column(Numeric(12, 2))
