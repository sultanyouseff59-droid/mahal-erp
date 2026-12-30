"""Phase 2G HR: employees, daily attendance, advances, leave requests, monthly payroll.

Paying a payroll entry posts a matching expense (category payroll) in the same
transaction, so salaries reach the P&L exactly once and stay traceable to the audit log."""
from datetime import date, time
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Integer, Date, ForeignKey, Numeric, String, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PK, Base, IdMixin, TimestampMixin

ATTENDANCE_STATUSES = ("present", "absent", "leave")
LEAVE_STATUSES = ("pending", "approved", "rejected")
PAYROLL_STATUSES = ("draft", "paid")


class HrDepartment(IdMixin, TimestampMixin, Base):
    """Department master. Employees keep the free-text `department` too (existing data is never rewritten)."""
    __tablename__ = "hr_departments"
    __table_args__ = (UniqueConstraint("company_id", "name"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class HrPosition(IdMixin, TimestampMixin, Base):
    __tablename__ = "hr_positions"
    __table_args__ = (UniqueConstraint("company_id", "name"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class Employee(IdMixin, TimestampMixin, Base):
    __tablename__ = "employees"
    __table_args__ = (UniqueConstraint("company_id", "code"),
                      CheckConstraint("base_salary >= 0", name="employee_salary_nonneg"))
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    full_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(50))
    job_title: Mapped[str | None] = mapped_column(String(100))
    department: Mapped[str | None] = mapped_column(String(100))
    department_id: Mapped[int | None] = mapped_column(PK, ForeignKey("hr_departments.id"), index=True)
    position_id: Mapped[int | None] = mapped_column(PK, ForeignKey("hr_positions.id"), index=True)
    branch_id: Mapped[int | None] = mapped_column(PK, ForeignKey("branches.id"))
    base_salary: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    hire_date: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")


class AttendanceRecord(IdMixin, TimestampMixin, Base):
    """One row per employee per day."""
    __tablename__ = "attendance_records"
    __table_args__ = (UniqueConstraint("employee_id", "day"),
                      CheckConstraint("status IN ('present','absent','leave')",
                                      name="attendance_status_valid"))
    employee_id: Mapped[int] = mapped_column(PK, ForeignKey("employees.id"), index=True)
    day: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20))
    check_in: Mapped[time | None] = mapped_column(Time)   # arrival time; NULL = not recorded (never counted as late)
    note: Mapped[str | None] = mapped_column(String(300))


class Advance(IdMixin, TimestampMixin, Base):
    """Money lent to an employee; payroll deductions draw `remaining` down."""
    __tablename__ = "advances"
    __table_args__ = (CheckConstraint("amount > 0", name="advance_amount_positive"),
                      CheckConstraint("remaining >= 0", name="advance_remaining_nonneg"))
    employee_id: Mapped[int] = mapped_column(PK, ForeignKey("employees.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    remaining: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    note: Mapped[str | None] = mapped_column(String(300))
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))
    wallet_id: Mapped[int | None] = mapped_column(PK, ForeignKey("wallets.id"), index=True)


class LeaveRequest(IdMixin, TimestampMixin, Base):
    __tablename__ = "leave_requests"
    __table_args__ = (CheckConstraint("status IN ('pending','approved','rejected')",
                                      name="leave_status_valid"),
                      CheckConstraint("to_date >= from_date", name="leave_range_valid"))
    employee_id: Mapped[int] = mapped_column(PK, ForeignKey("employees.id"), index=True)
    from_date: Mapped[date] = mapped_column(Date)
    to_date: Mapped[date] = mapped_column(Date)
    kind: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    note: Mapped[str | None] = mapped_column(String(300))


class PayrollEntry(IdMixin, TimestampMixin, Base):
    """One draft per employee per month; paying it posts the salary expense once."""
    __tablename__ = "payroll_entries"
    __table_args__ = (UniqueConstraint("employee_id", "month"),
                      CheckConstraint("status IN ('draft','paid')", name="payroll_status_valid"),
                      CheckConstraint("bonus >= 0 AND deduction >= 0 AND advance_deduction >= 0",
                                      name="payroll_parts_nonneg"),
                      CheckConstraint("net >= 0", name="payroll_net_nonneg"))
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    employee_id: Mapped[int] = mapped_column(PK, ForeignKey("employees.id"), index=True)
    month: Mapped[str] = mapped_column(String(7))  # YYYY-MM
    base: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    bonus: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    deduction: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    advance_deduction: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0, server_default="0")
    net: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    expense_id: Mapped[int | None] = mapped_column(PK, ForeignKey("expenses.id"))
    created_by_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))


class PerformanceReview(IdMixin, TimestampMixin, Base):
    """A manual review written by a reviewer. Nothing is computed or inferred: the rating is the
    reviewer's own, on a fixed 1-5 scale (1 needs significant improvement, 2 below expectations,
    3 meets expectations, 4 exceeds expectations, 5 outstanding). Reviews are never edited or deleted;
    a correction is a new review."""
    __tablename__ = "performance_reviews"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="performance_rating_scale"),)
    company_id: Mapped[int] = mapped_column(PK, ForeignKey("companies.id"), index=True)
    employee_id: Mapped[int] = mapped_column(PK, ForeignKey("employees.id"), index=True)
    period: Mapped[str] = mapped_column(String(7))  # YYYY-MM the review covers
    rating: Mapped[int] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(String(2000))
    reviewer_id: Mapped[int] = mapped_column(PK, ForeignKey("users.id"))
