from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, Base, IdMixin, TimestampMixin


class Wallet(IdMixin, TimestampMixin, Base):
    """A Vodafone Cash number the shop receives on. Internal tracking only: the app never touches
    the real wallet. `status` is set by hand (active / full / unavailable). Exactly one active
    default is used when a sale does not name a number."""
    __tablename__ = "wallets"
    __table_args__ = (UniqueConstraint("company_id", "number"),
                      CheckConstraint("status IN ('active','full','unavailable')", name="wallet_status_valid"))
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    number: Mapped[str] = mapped_column(String(30))
    label: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Balance the wallet really had when it was added to the app.
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    # Optional: the most the wallet can receive/hold; shown as a warning, never blocks a sale.
    limit_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    note: Mapped[str | None] = mapped_column(String(300))


class WalletMove(IdMixin, TimestampMixin, Base):
    """Money leaving or entering a wallet that is not a sale/purchase/expense: cash withdrawal
    at an agent (wallet -> cash drawer), deposit (cash -> wallet), fee, or a transfer to another
    shop wallet. Each posts a journal entry, so the ledger Vodafone account stays equal to the sum of wallets."""
    __tablename__ = "wallet_moves"
    __table_args__ = (CheckConstraint("amount > 0", name="wallet_move_amount_positive"),
                      CheckConstraint("kind IN ('withdraw_cash','deposit_cash','fee','transfer')", name="wallet_move_kind_valid"),
                      CheckConstraint("status IN ('posted','voided')", name="wallet_move_status_valid"))
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    wallet_id: Mapped[int] = mapped_column(PK, ForeignKey("wallets.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    to_wallet_id: Mapped[int | None] = mapped_column(PK, ForeignKey("wallets.id"))
    moved_on: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20), default="posted", server_default="posted")
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))
