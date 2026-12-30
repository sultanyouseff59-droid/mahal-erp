from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class UserUiLayout(Base):
    """The screen arrangement a user builds with «تخصيص» (F1): one JSON blob per user.

    It lives in the database, not only in the browser, so the arrangement survives a restart, an
    update and a reinstall. Nothing here is business data: a missing or broken blob only means the
    screens fall back to their default arrangement.
    """
    __tablename__ = "user_ui_layouts"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    data: Mapped[str] = mapped_column(Text, default="{}")
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
