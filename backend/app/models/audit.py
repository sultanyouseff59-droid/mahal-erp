from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, Base, IdMixin


class AuditLog(IdMixin, Base):
    """Append-only. Written in the same transaction as the change it describes."""
    __tablename__ = "audit_logs"
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True)
    user_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"), index=True)
    username: Mapped[str | None] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(50), index=True)
    entity: Mapped[str] = mapped_column(String(100), index=True)
    entity_id: Mapped[str | None] = mapped_column(String(100))
    before: Mapped[dict | None] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    after: Mapped[dict | None] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    ip_address: Mapped[str | None] = mapped_column(String(64))
    brand_id: Mapped[int | None] = mapped_column(PK, ForeignKey("brands.id"), index=True)
    branch_id: Mapped[int | None] = mapped_column(PK, ForeignKey("branches.id"), index=True)
