"""Phase 2F accounting core: manual expense entries. P&L and COGS are computed live
from sales/purchase invoices (no GL yet); expenses feed the net-profit line."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, Base, IdMixin, TimestampMixin


class Expense(IdMixin, TimestampMixin, Base):
    """One manual expense: title, amount, optional category and note."""
    __tablename__ = "expenses"
    __table_args__ = (CheckConstraint("amount > 0", name="expense_amount_positive"),
                      CheckConstraint("status IN ('posted','voided')", name="expense_status_valid"))
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str | None] = mapped_column(String(100))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    note: Mapped[str | None] = mapped_column(String(500))
    # NULL on rows created before the ledger existed: those are unposted history, not cash.
    payment_method_id: Mapped[int | None] = mapped_column(PK, ForeignKey("payment_methods.id"))
    wallet_id: Mapped[int | None] = mapped_column(PK, ForeignKey("wallets.id"), index=True)
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))
    shift_id: Mapped[int | None] = mapped_column(PK, ForeignKey("shifts.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="posted", server_default="posted")
    code: Mapped[str | None] = mapped_column(String(30))
    beneficiary: Mapped[str | None] = mapped_column(String(150))
    kind: Mapped[str] = mapped_column(String(20), default="operational", server_default="operational")
    pay_status: Mapped[str] = mapped_column(String(20), default="paid", server_default="paid", index=True)
    branch_id: Mapped[int | None] = mapped_column(PK, ForeignKey("branches.id"))
    brand_id: Mapped[int | None] = mapped_column(PK, ForeignKey("brands.id"))
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=0, server_default="0")
    due_date: Mapped[datetime | None] = mapped_column(Date)
    void_reason: Mapped[str | None] = mapped_column(String(300))
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    replaced_by_id: Mapped[int | None] = mapped_column(PK)
    # one approval step: pending -> approved, or rejected with its reason kept on the row
    decision_note: Mapped[str | None] = mapped_column(String(300))
    decided_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # a staff claim is an ordinary expense with a marker: it goes through the SAME approval step
    staff_user_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"), index=True)
    attachment_filename: Mapped[str | None] = mapped_column(String(255))
    attachment_mime: Mapped[str | None] = mapped_column(String(100))
    attachment_size: Mapped[int | None] = mapped_column(Integer)
    attachment_stored_name: Mapped[str | None] = mapped_column(String(100))


class ExpenseCategory(IdMixin, TimestampMixin, Base):
    """A user-defined expense item/category. Nothing is seeded: the shop names its own.

    `kind` is the accounting grouping used by the dashboard donut (administrative /
    operational / staff / other); `parent_id` allows a two-level tree. Expenses store the
    category name, so renaming a category here never rewrites history."""
    __tablename__ = "expense_categories"
    __table_args__ = (UniqueConstraint("company_id", "name", name="expense_category_name_unique"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(20), default="operational", server_default="operational")
    parent_id: Mapped[int | None] = mapped_column(PK, ForeignKey("expense_categories.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class VariantCost(IdMixin, TimestampMixin, Base):
    """Per-variant perpetual moving-average cost state for the COSTED pool only.

    Purchases add qty and value; sales consume at the current moving average
    (costed_value / costed_qty). Units received without a purchase cost (receives,
    adjustments, opening balances) never enter this pool, so unknown-cost stock stays
    unknown. Updated under a row lock in the same transaction as the stock move."""
    __tablename__ = "variant_costs"
    __table_args__ = (CheckConstraint("costed_qty >= 0", name="variant_cost_qty_nonneg"),
                      CheckConstraint("costed_value >= 0", name="variant_cost_value_nonneg"))
    variant_id: Mapped[int] = mapped_column(PK, ForeignKey("product_variants.id"), unique=True)
    costed_qty: Mapped[Decimal] = mapped_column(Numeric(18, 6), default=0, server_default="0")
    costed_value: Mapped[Decimal] = mapped_column(Numeric(18, 6), default=0, server_default="0")


class ExpenseBudget(IdMixin, TimestampMixin, Base):
    """A per-category spending limit for one month (YYYY-MM). A budget is a plan, never a
    posting: it moves no money and it is only ever compared with what the expense rows say."""
    __tablename__ = "expense_budgets"
    __table_args__ = (UniqueConstraint("company_id", "category", "month", name="expense_budget_unique"),
                      CheckConstraint("amount >= 0", name="expense_budget_amount_nonneg"))
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    category: Mapped[str] = mapped_column(String(100))
    month: Mapped[str] = mapped_column(String(7), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")


class ExpenseRecurring(IdMixin, TimestampMixin, Base):
    """A standing expense the shop defines once (rent, internet, salaries...). Nothing posts by
    itself: the screen shows what is due this month and posting it is one deliberate tap, which
    creates an ordinary expense through the same code path as a hand-entered one."""
    __tablename__ = "expense_recurring"
    __table_args__ = (CheckConstraint("amount > 0", name="expense_recurring_amount_positive"),
                      CheckConstraint("day_of_month BETWEEN 1 AND 28", name="expense_recurring_day_range"))
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str | None] = mapped_column(String(100))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    note: Mapped[str | None] = mapped_column(String(500))
    beneficiary: Mapped[str | None] = mapped_column(String(150))
    kind: Mapped[str] = mapped_column(String(20), default="operational", server_default="operational")
    pay_status: Mapped[str] = mapped_column(String(20), default="paid", server_default="paid")
    payment_method_id: Mapped[int | None] = mapped_column(PK, ForeignKey("payment_methods.id"))
    branch_id: Mapped[int | None] = mapped_column(PK, ForeignKey("branches.id"))
    brand_id: Mapped[int | None] = mapped_column(PK, ForeignKey("brands.id"))
    day_of_month: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    last_posted_month: Mapped[str | None] = mapped_column(String(7))


class SupplierClaim(IdMixin, TimestampMixin, Base):
    """What a supplier says he is owed. A claim is a debt, never a posting: it becomes an
    ordinary expense only when it is paid, and it keeps the code of that expense."""
    __tablename__ = "supplier_claims"
    __table_args__ = (CheckConstraint("amount > 0", name="supplier_claim_amount_positive"),
                      CheckConstraint("status IN ('open','paid')", name="supplier_claim_status_valid"))
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    supplier_id: Mapped[int] = mapped_column(PK, ForeignKey("suppliers.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    claim_date: Mapped[date] = mapped_column(Date, index=True)
    due_date: Mapped[date | None] = mapped_column(Date)
    description: Mapped[str | None] = mapped_column(String(300))
    category: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default="open", server_default="open")
    paid_expense_id: Mapped[int | None] = mapped_column(PK, ForeignKey("expenses.id"))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_id: Mapped[int | None] = mapped_column(PK, ForeignKey("users.id"))
    attachment_filename: Mapped[str | None] = mapped_column(String(255))
    attachment_mime: Mapped[str | None] = mapped_column(String(100))
    attachment_size: Mapped[int | None] = mapped_column(Integer)
    attachment_stored_name: Mapped[str | None] = mapped_column(String(120))

class EmployeeCustody(IdMixin, TimestampMixin, Base):
    """Money handed to an employee (عهدة): an advance on account 1400, never an expense. The
    employee owes it back until it is settled, and a settlement puts the money back in the same
    source it came from."""
    __tablename__ = "employee_custodies"
    __table_args__ = (CheckConstraint("amount > 0", name="custody_amount_positive"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    user_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    custody_date: Mapped[datetime] = mapped_column(Date)
    payment_method_id: Mapped[int | None] = mapped_column(PK, ForeignKey("payment_methods.id"))
    wallet_id: Mapped[int | None] = mapped_column(PK, ForeignKey("wallets.id"), index=True)
    description: Mapped[str | None] = mapped_column(String(300))
    note: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))
    attachment_filename: Mapped[str | None] = mapped_column(String(255))
    attachment_mime: Mapped[str | None] = mapped_column(String(100))
    attachment_size: Mapped[int | None] = mapped_column(Integer)
    attachment_stored_name: Mapped[str | None] = mapped_column(String(100))


class CustodySettlement(IdMixin, TimestampMixin, Base):
    """One return of custody money: date, amount, note. Part or all of it, never more."""
    __tablename__ = "custody_settlements"
    __table_args__ = (CheckConstraint("amount > 0", name="settlement_amount_positive"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    custody_id: Mapped[int] = mapped_column(PK, ForeignKey("employee_custodies.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    settled_on: Mapped[datetime] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(300))
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))
