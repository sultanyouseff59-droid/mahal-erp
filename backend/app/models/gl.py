"""Accounting module tables: fiscal periods, cost centres, cheques and the posting-key map.

These sit on top of the ledger that already exists. Nothing here replaces a posting rule: a
closed period refuses new entries, a cheque moves money through the same post_entry engine, and
account_mappings only says which account a key posts to (the code fallbacks stay as they are).
"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, String,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, Base, IdMixin, TimestampMixin

NORMAL_SIDES = ("debit", "credit")
PERIOD_STATUS = ("open", "closed")
CHEQUE_STATUS = ("in_collection", "collected", "returned", "postdated", "cancelled")


class FiscalYear(IdMixin, TimestampMixin, Base):
    __tablename__ = "fiscal_years"
    __table_args__ = (UniqueConstraint("company_id", "name"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    name: Mapped[str] = mapped_column(String(40))
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), default="open", server_default="open")


class FiscalPeriod(IdMixin, TimestampMixin, Base):
    """A month inside a fiscal year. Closing it refuses any new entry dated inside it."""
    __tablename__ = "fiscal_periods"
    __table_args__ = (UniqueConstraint("company_id", "year_id", "month"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    year_id: Mapped[int] = mapped_column(PK, ForeignKey("fiscal_years.id"), index=True)
    month: Mapped[int] = mapped_column(Integer)
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), default="open", server_default="open", index=True)
    closed_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CostCenter(IdMixin, TimestampMixin, Base):
    __tablename__ = "cost_centers"
    __table_args__ = (UniqueConstraint("company_id", "code"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(120))
    branch_id: Mapped[int | None] = mapped_column(PK, ForeignKey("branches.id"), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class Cheque(IdMixin, TimestampMixin, Base):
    """A cheque received from a customer (incoming) or issued to a supplier (outgoing).

    Nothing posts when it is recorded: money moves only when it is collected or paid, and the
    entry it produces is tied to the cheque so it can never post twice.
    """
    __tablename__ = "cheques"
    __table_args__ = (CheckConstraint("direction IN ('in','out')", name="cheque_direction_valid"),
                      CheckConstraint("amount > 0", name="cheque_amount_positive"))
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    direction: Mapped[str] = mapped_column(String(4), index=True)
    number: Mapped[str | None] = mapped_column(String(60))
    bank: Mapped[str | None] = mapped_column(String(120))
    drawer: Mapped[str] = mapped_column(String(150))          # الساحب / المستفيد
    customer_id: Mapped[int | None] = mapped_column(PK, ForeignKey("customers.id"), index=True)
    supplier_id: Mapped[int | None] = mapped_column(PK, ForeignKey("suppliers.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    due_on: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(20), default="postdated", server_default="postdated", index=True)
    status_label: Mapped[str | None] = mapped_column(String(60))
    method_id: Mapped[int | None] = mapped_column(PK, ForeignKey("payment_methods.id"))
    note: Mapped[str | None] = mapped_column(String(500))
    settled_on: Mapped[date | None] = mapped_column(Date)
    journal_id: Mapped[int | None] = mapped_column(PK, ForeignKey("journal_entries.id"))
    created_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))


class ChequeEvent(IdMixin, TimestampMixin, Base):
    __tablename__ = "cheque_events"
    cheque_id: Mapped[int] = mapped_column(PK, ForeignKey("cheques.id"), index=True)
    status: Mapped[str] = mapped_column(String(20))
    happened_on: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(300))
    user_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))


class AccountMapping(IdMixin, TimestampMixin, Base):
    """Which account a posting key uses. The engine still has its code defaults, so a company
    that never opens this screen keeps posting exactly where it posts today."""
    __tablename__ = "account_mappings"
    __table_args__ = (UniqueConstraint("company_id", "key"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    key: Mapped[str] = mapped_column(String(40))
    account_id: Mapped[int] = mapped_column(PK, ForeignKey("accounts.id"))
    label_ar: Mapped[str] = mapped_column(String(120))
    label_en: Mapped[str] = mapped_column(String(120))


class BankStatementLine(IdMixin, TimestampMixin, Base):
    """One line of the bank's own statement, as the shop reads it. It is matched to a book
    movement (a journal line on the same account) or marked ignored; nothing posts from here."""
    __tablename__ = "bank_statement_lines"
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    account_id: Mapped[int] = mapped_column(PK, ForeignKey("accounts.id"), index=True)
    statement_date: Mapped[date] = mapped_column(Date, index=True)
    description: Mapped[str | None] = mapped_column(String(300))
    money_in: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    money_out: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    journal_line_id: Mapped[int | None] = mapped_column(PK, ForeignKey("journal_lines.id"), index=True)
    ignored: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")


class BankReconciliation(IdMixin, TimestampMixin, Base):
    __tablename__ = "bank_reconciliations"
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    account_id: Mapped[int] = mapped_column(PK, ForeignKey("accounts.id"), index=True)
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    book_balance: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    statement_balance: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    difference: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    closed_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
