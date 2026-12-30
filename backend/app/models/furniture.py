"""The furniture module: material, finish, made-to-order lead time, delivery and installation.

The piece is a normal product; this table carries the facts a sofa has and a shirt does not.
"""
from sqlalchemy import Boolean, ForeignKey, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, Base, IdMixin, TimestampMixin


class FurnitureDetail(IdMixin, TimestampMixin, Base):
    __tablename__ = "furniture_details"
    product_id: Mapped[int] = mapped_column(PK, ForeignKey("products.id"), unique=True, index=True)
    material: Mapped[str | None] = mapped_column(String(80))
    finish: Mapped[str | None] = mapped_column(String(80))
    made_to_order: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    lead_days: Mapped[int | None] = mapped_column()
    delivery_required: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    install_required: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    delivery_address: Mapped[str | None] = mapped_column(String(300))
    notes: Mapped[str | None] = mapped_column(String(500))
