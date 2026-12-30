"""خزائن ومحافظ: تحويل بين خزينتين + إدارة الخزائن.

الرصيد مش مخزّن هنا: بيتقرأ من القيود على الحسابات النقدية (is_cash_like)، فمافيش رقم
يتضارب مع المحاسبة. الجدول ده بس سجل التحويلات (من/إلى/المبلغ/السبب/التاريخ/القيد).
"""
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, PK, TimestampMixin


class TreasuryTransfer(IdMixin, TimestampMixin, Base):
    __tablename__ = "treasury_transfers"
    __table_args__ = (CheckConstraint("amount > 0", name="treasury_transfer_amount_positive"),
                      CheckConstraint("status IN ('posted','voided')", name="treasury_transfer_status_valid"),
                      CheckConstraint("from_account_id <> to_account_id", name="treasury_transfer_distinct"))
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    from_account_id: Mapped[int] = mapped_column(PK, ForeignKey("accounts.id"), index=True)
    to_account_id: Mapped[int] = mapped_column(PK, ForeignKey("accounts.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    moved_on: Mapped[date] = mapped_column(Date)
    reason: Mapped[str | None] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20), default="posted", server_default="posted")
    entry_id: Mapped[int | None] = mapped_column(PK, ForeignKey("journal_entries.id"))
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))
