"""Phase 5 ledger: chart of accounts, balanced journal entries, customers, suppliers and
payment methods. Money documents post entries through app.services.ledger.post_entry, which
refuses unbalanced entries and is idempotent per source document."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (Text, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, ActiveMixin, Base, IdMixin, TimestampMixin

ACCOUNT_TYPES = ("asset", "liability", "equity", "revenue", "expense")


class Account(IdMixin, TimestampMixin, ActiveMixin, Base):
    __tablename__ = "accounts"
    __table_args__ = (UniqueConstraint("company_id", "code"),
                      CheckConstraint("type IN ('asset','liability','equity','revenue','expense')",
                                      name="account_type_valid"))
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    name_ar: Mapped[str] = mapped_column(String(200))
    name_en: Mapped[str] = mapped_column(String(200))
    type: Mapped[str] = mapped_column(String(20))
    parent_id: Mapped[int | None] = mapped_column(PK, ForeignKey("accounts.id"))
    # System accounts are referenced by posting rules and cannot be deactivated.
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Cash, bank and wallet accounts: the ones a payment method may point at.
    is_cash_like: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Which side increases the balance. Derived from the type when the row is created, then kept,
    # so a contra account (accumulated depreciation, sales returns) shows the sign it really has.
    normal_side: Mapped[str] = mapped_column(String(6), default="debit", server_default="debit")
    # ما يكتبه المستخدم بنفسه بدل الاختيار الجاهز: بيتعرض على الشاشة زي ما هو، والحساب المحاسبي
    # بيفضل على نوعه الصحيح عشان الميزانية وقائمة الدخل ما يتلغبطوش.
    type_label: Mapped[str | None] = mapped_column(String(60))
    normal_side_label: Mapped[str | None] = mapped_column(String(60))
    # من فين جه الحساب: seed (شجرة النظام) أو profile (بروفايل نشاط) أو user (كتبه المستخدم).
    # شجرة البروفايل نقطة بداية: أول ما المستخدم يعدّل الحساب بيتقفل (locked='user') ومش بيتغيّر في ترقية.
    source: Mapped[str] = mapped_column(String(10), default="seed", server_default="seed")
    locked: Mapped[str] = mapped_column(String(10), default="none", server_default="none")
    # نوع الخزينة لو الحساب نقدي: cash / bank / wallet. شاشة إدارة الخزائن بتعرضه وبتفلتر بيه.
    cash_kind: Mapped[str | None] = mapped_column(String(10))


class JournalEntry(IdMixin, TimestampMixin, Base):
    """One balanced posting. (source_type, source_id, source_key) is unique per company, so
    re-posting the same document (retry, double click, race) returns the existing entry."""
    __tablename__ = "journal_entries"
    __table_args__ = (UniqueConstraint("company_id", "number"),
                      UniqueConstraint("company_id", "source_type", "source_id", "source_key"))
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    number: Mapped[str] = mapped_column(String(20))
    entry_date: Mapped[date] = mapped_column(Date, index=True)
    memo: Mapped[str | None] = mapped_column(String(500))
    source_type: Mapped[str] = mapped_column(String(40))
    source_id: Mapped[int] = mapped_column(PK)
    source_key: Mapped[str] = mapped_column(String(40), default="", server_default="")
    reversal_of_id: Mapped[int | None] = mapped_column(PK, ForeignKey("journal_entries.id"), unique=True)
    created_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    # posted is the only state a money document produces; draft exists for a manual entry that
    # has not been posted yet, reversed marks an entry a reversal has been raised against.
    status: Mapped[str] = mapped_column(String(10), default="posted", server_default="posted", index=True)
    status_label: Mapped[str | None] = mapped_column(String(60))
    period_id: Mapped[int | None] = mapped_column(PK, ForeignKey("fiscal_periods.id"), index=True)
    attachment_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class JournalLine(IdMixin, TimestampMixin, Base):
    __tablename__ = "journal_lines"
    __table_args__ = (CheckConstraint("debit >= 0 AND credit >= 0 AND (debit = 0 OR credit = 0) AND (debit + credit) > 0",
                                      name="journal_line_one_side"),)
    entry_id: Mapped[int] = mapped_column(PK, ForeignKey("journal_entries.id"), index=True)
    account_id: Mapped[int] = mapped_column(PK, ForeignKey("accounts.id"), index=True)
    debit: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    credit: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=0, server_default="0")
    brand_id: Mapped[int | None] = mapped_column(PK, ForeignKey("brands.id"), index=True)
    customer_id: Mapped[int | None] = mapped_column(PK, ForeignKey("customers.id"), index=True)
    supplier_id: Mapped[int | None] = mapped_column(PK, ForeignKey("suppliers.id"), index=True)
    employee_id: Mapped[int | None] = mapped_column(PK, ForeignKey("employees.id"), index=True)
    # الكاشير صاحب الدرج: مستخدم (users) مش موظف HR — عشان رصيد الدرج يتحسب لكل واحد لوحده
    cashier_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"), index=True)
    memo: Mapped[str | None] = mapped_column(String(300))
    branch_id: Mapped[int | None] = mapped_column(PK, ForeignKey("branches.id"), index=True)
    cost_center_id: Mapped[int | None] = mapped_column(PK, ForeignKey("cost_centers.id"), index=True)


class Customer(IdMixin, TimestampMixin, ActiveMixin, Base):
    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("company_id", "code"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(50))
    # خانات العميل اللي شاشة بيع العربية بتجمعها (كلها اختيارية، نص حر)
    phone2: Mapped[str | None] = mapped_column(String(50))
    national_id: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(120))
    address: Mapped[str | None] = mapped_column(String(300))
    kind: Mapped[str | None] = mapped_column(String(20))
    source: Mapped[str | None] = mapped_column(String(60))
    owner_employee: Mapped[str | None] = mapped_column(String(120))
    note: Mapped[str | None] = mapped_column(String(500))
    # what was already owed to him before the app: part of the debt, never a posting
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")


class Supplier(IdMixin, TimestampMixin, ActiveMixin, Base):
    __tablename__ = "suppliers"
    __table_args__ = (UniqueConstraint("company_id", "code"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(50))
    note: Mapped[str | None] = mapped_column(String(500))
    # what was already owed to him before the app: part of the debt, never a posting
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")


class PaymentMethod(IdMixin, TimestampMixin, ActiveMixin, Base):
    """Cash, Vodafone Cash, bank transfer, card, other. Each posts to its own cash-like account."""
    __tablename__ = "payment_methods"
    __table_args__ = (UniqueConstraint("company_id", "code"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    code: Mapped[str] = mapped_column(String(30))
    name_ar: Mapped[str] = mapped_column(String(100))
    name_en: Mapped[str] = mapped_column(String(100))
    account_id: Mapped[int] = mapped_column(PK, ForeignKey("accounts.id"))


class PartyPayment(IdMixin, TimestampMixin, Base):
    """Money moving against a counterparty balance outside an invoice: a customer receipt
    (settles accounts receivable) or a supplier payment (settles accounts payable)."""
    __tablename__ = "party_payments"
    __table_args__ = (CheckConstraint("amount > 0", name="party_payment_amount_positive"),
                      CheckConstraint("kind IN ('customer_receipt','supplier_payment')", name="party_payment_kind_valid"),
                      CheckConstraint("(customer_id IS NULL) <> (supplier_id IS NULL)", name="party_payment_one_party"))
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    customer_id: Mapped[int | None] = mapped_column(PK, ForeignKey("customers.id"), index=True)
    supplier_id: Mapped[int | None] = mapped_column(PK, ForeignKey("suppliers.id"), index=True)
    method_id: Mapped[int] = mapped_column(PK, ForeignKey("payment_methods.id"))
    wallet_id: Mapped[int | None] = mapped_column(PK, ForeignKey("wallets.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    paid_on: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))
    # An instalment on a specific credit invoice (NULL = a general payment on the account).
    sales_invoice_id: Mapped[int | None] = mapped_column(PK, ForeignKey("sales_invoices.id"), index=True)
    purchase_invoice_id: Mapped[int | None] = mapped_column(PK, ForeignKey("purchase_invoices.id"), index=True)


class JournalDraft(IdMixin, TimestampMixin, Base):
    """مسودة قيد يدوي — جدول مستقل تمامًا: مابتلمسش اليومية ولا أي رصيد لحد ما تتعتمد."""
    __tablename__ = "journal_drafts"
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    entry_date: Mapped[date] = mapped_column(Date, index=True)
    memo: Mapped[str] = mapped_column(String(500))
    lines: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="pending", server_default="pending", index=True)
    created_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    created_by_name: Mapped[str | None] = mapped_column(String(100))
    approved_by_name: Mapped[str | None] = mapped_column(String(100))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    entry_id: Mapped[int | None] = mapped_column(PK, ForeignKey("journal_entries.id"))
    entry_number: Mapped[str | None] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(String(500))
