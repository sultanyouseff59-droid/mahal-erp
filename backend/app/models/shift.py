"""Cashier shifts: the drawer a cashier is responsible for between opening and closing.

A shift is the unit the cash is reconciled in: it opens with a float, collects the cash tenders of
the invoices rung up inside it, pays the cash refunds, takes the drawer movements, and closes by
transferring what was handed to the treasury and leaving the rest as the next float. Everything the
close posts goes through the same posting engine as every other document, one entry per payment
method, so a repeated close can never post twice.
"""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text,
                        text)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, Base, IdMixin, TimestampMixin

SHIFT_STATUSES = ("open", "closed", "reopened")
MOVEMENT_DIRECTIONS = ("in", "out")


class Shift(IdMixin, TimestampMixin, Base):
    __tablename__ = "shifts"
    __table_args__ = (
        # وردية مفتوحة واحدة لكل كاشير على نفس الصندوق — القاعدة في الداتابيز مش في الواجهة
        Index("ix_shifts_one_open", "company_id", "cashier_id", "register_key", unique=True,
              sqlite_where=text("status = 'open'"), postgresql_where=text("status = 'open'")),
        CheckConstraint("status IN ('open','closed','reopened')", name="shift_status_valid"),
        CheckConstraint("opening_cash >= 0", name="shift_opening_cash_nonneg"),
    )
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    branch_id: Mapped[int | None] = mapped_column(PK, ForeignKey("branches.id"), index=True)
    register_key: Mapped[str] = mapped_column(String(40), default="", server_default="")
    cashier_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(12), default="open", server_default="open", index=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    opening_cash: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    # لقطة وقت الإقفال: المتوقع والفعلي والفرق لكل طريقة دفع (JSON) — التقرير بيتطبع منها بعد كده
    expected_json: Mapped[str | None] = mapped_column(Text)
    counted_json: Mapped[str | None] = mapped_column(Text)
    variance_json: Mapped[str | None] = mapped_column(Text)
    handed_cash: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    float_next: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    closed_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    approved_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    note: Mapped[str | None] = mapped_column(String(300))
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ShiftCount(IdMixin, TimestampMixin, Base):
    """ما عدّه الكاشير: إما فئات نقدية (200/100/…/معدن) أو إجمالي إيصالات لكل طريقة دفع."""
    __tablename__ = "shift_counts"
    __table_args__ = (CheckConstraint("amount >= 0", name="shift_count_amount_nonneg"),)
    shift_id: Mapped[int] = mapped_column(PK, ForeignKey("shifts.id"), index=True)
    method_id: Mapped[int] = mapped_column(PK, ForeignKey("payment_methods.id"), index=True)
    kind: Mapped[str] = mapped_column(String(12), default="total", server_default="total")  # cash | slip | total
    denomination: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    qty: Mapped[int | None] = mapped_column(Integer)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, server_default="0")


class ShiftMovement(IdMixin, TimestampMixin, Base):
    """حركة على الدرج في نص الوردية: إيداع أو سحب أو مصروف، بسبب ومستخدم ووقت."""
    __tablename__ = "shift_movements"
    __table_args__ = (CheckConstraint("direction IN ('in','out')", name="shift_movement_direction_valid"),
                      CheckConstraint("amount > 0", name="shift_movement_amount_positive"))
    shift_id: Mapped[int] = mapped_column(PK, ForeignKey("shifts.id"), index=True)
    direction: Mapped[str] = mapped_column(String(3))
    method_id: Mapped[int] = mapped_column(PK, ForeignKey("payment_methods.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    reason: Mapped[str] = mapped_column(String(200))
    account_code: Mapped[str | None] = mapped_column(String(20))   # الطرف الآخر: مصروف/عهدة/خزينة
    created_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    journal_entry_id: Mapped[int | None] = mapped_column(PK, ForeignKey("journal_entries.id"))


class ShiftSetting(IdMixin, TimestampMixin, Base):
    """حدود الإقفال لكل شركة: فوق كام لازم سبب، وفوق كام لازم موافقة مدير."""
    __tablename__ = "shift_settings"
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), unique=True, index=True)
    reason_required_above: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=50, server_default="50")
    approve_above: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=500, server_default="500")
    next_float_default: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, server_default="0")
