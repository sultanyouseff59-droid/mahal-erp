"""Phase 2H assets: fixed-asset register with straight-line depreciation.

Book value is computed, not stored: cost - (cost - salvage) * months_elapsed / useful_life,
floored at the salvage value, only while the asset is active. Disposal freezes the value at
the disposal date and records the proceeds."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (
        CheckConstraint("cost >= 0", name="ck_assets_cost_nonneg"),
        CheckConstraint("salvage_value >= 0", name="ck_assets_salvage_nonneg"),
        CheckConstraint("useful_life_months > 0", name="ck_assets_life_positive"),
        CheckConstraint("status IN ('active','disposed')", name="ck_assets_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    code: Mapped[str] = mapped_column(String(30), index=True)
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    purchase_date: Mapped[date] = mapped_column(Date)
    cost: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    salvage_value: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    useful_life_months: Mapped[int] = mapped_column()
    status: Mapped[str] = mapped_column(String(20), default="active")
    disposed_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    disposal_proceeds: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
