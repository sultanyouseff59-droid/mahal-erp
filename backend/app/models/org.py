from sqlalchemy import (Boolean, CheckConstraint, Column, ForeignKey, Index, String, Table,
                        UniqueConstraint, false, text)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import PK, ActiveMixin, Base, IdMixin, TimestampMixin

branch_brands = Table(
    "branch_brands", Base.metadata,
    Column("branch_id", PK, ForeignKey("branches.id"), primary_key=True),
    Column("brand_id", PK, ForeignKey("brands.id"), primary_key=True),
)


class Company(IdMixin, TimestampMixin, ActiveMixin, Base):
    __tablename__ = "companies"
    __table_args__ = (CheckConstraint("length(currency_code) = 3", name="currency_code_len"),)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    display_name: Mapped[str | None] = mapped_column(String(80), nullable=True)  # shown on login/top bar; empty = company name
    currency_code: Mapped[str] = mapped_column(String(3))  # set from settings.default_currency by the seed
    # البروفايل المطبّق على الشركة (نسخة سطح المكتب: شركة واحدة لكل تنصيب)
    activity_profile_id: Mapped[int | None] = mapped_column(PK, ForeignKey("activity_profiles.id"))
    profile_version_id: Mapped[int | None] = mapped_column(PK, ForeignKey("profile_versions.id"))


class Brand(IdMixin, TimestampMixin, ActiveMixin, Base):
    __tablename__ = "brands"
    __table_args__ = (UniqueConstraint("company_id", "code"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(200))


class Branch(IdMixin, TimestampMixin, ActiveMixin, Base):
    __tablename__ = "branches"
    __table_args__ = (
        UniqueConstraint("company_id", "code"),
        # at most one headquarters per company
        Index("uq_branches_one_hq", "company_id", unique=True,
              postgresql_where=text("is_headquarters"), sqlite_where=text("is_headquarters")),
    )
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(String(500))
    phone: Mapped[str | None] = mapped_column(String(50))
    is_headquarters: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    brands: Mapped[list[Brand]] = relationship(secondary=branch_brands, lazy="selectin")

    @property
    def brand_ids(self) -> list[int]:
        return sorted(b.id for b in self.brands)


class Warehouse(IdMixin, TimestampMixin, ActiveMixin, Base):
    __tablename__ = "warehouses"
    __table_args__ = (
        UniqueConstraint("company_id", "code"),
        CheckConstraint("warehouse_type IN ('main', 'branch', 'transit')", name="type_valid"),
    )
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    branch_id: Mapped[int | None] = mapped_column(PK, ForeignKey("branches.id"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(200))
    warehouse_type: Mapped[str] = mapped_column(String(20), default="main", server_default="main")
