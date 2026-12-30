from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, MetaData, func, true
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column

# BigInteger on PostgreSQL, Integer on SQLite (tests) so autoincrement works in both.
PK = BigInteger().with_variant(Integer(), "sqlite")

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


class IdMixin:
    id: Mapped[int] = mapped_column(PK, primary_key=True, autoincrement=True)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class ActiveMixin:
    """Master data is never hard-deleted; it is deactivated."""
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False)


class BrandBranchScopedMixin:
    """Add to every transactional table (sales, purchases, journals...) so data can be
    filtered per brand / branch."""

    @declared_attr
    def brand_id(cls) -> Mapped[int]:
        return mapped_column(PK, ForeignKey("brands.id"), index=True, nullable=False)

    @declared_attr
    def branch_id(cls) -> Mapped[int]:
        return mapped_column(PK, ForeignKey("branches.id"), index=True, nullable=False)
