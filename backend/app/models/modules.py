"""Module activation per company.

Nothing here touches business data: a row says whether a company has a module switched on.
Disabling a module never deletes anything — the data stays and comes back with the module.
"""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, UniqueConstraint, false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, Base, IdMixin, TimestampMixin


class Module(IdMixin, TimestampMixin, Base):
    """The catalog row: what the module is called and what it gives the company."""
    __tablename__ = "modules"
    key: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name_ar: Mapped[str] = mapped_column(String(120))
    name_en: Mapped[str] = mapped_column(String(120))
    description_ar: Mapped[str | None] = mapped_column(String(400))
    icon: Mapped[str | None] = mapped_column(String(40))
    functions: Mapped[list | None] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    sort: Mapped[int] = mapped_column(default=100, server_default="100")


class CompanyModule(IdMixin, TimestampMixin, Base):
    __tablename__ = "company_modules"
    __table_args__ = (UniqueConstraint("company_id", "module_key", name="uq_company_module"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    module_key: Mapped[str] = mapped_column(String(40), index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    enabled_by: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
