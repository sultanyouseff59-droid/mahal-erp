"""Phase 2G HR: employees, attendance_records, advances, leave_requests, payroll_entries.

ADDITIVE ONLY. Hand-written to mirror app/models/hr.py exactly.

Revision ID: 0012_hr
Revises: 0011_variant_costs
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0012_hr"
down_revision: Union[str, None] = "0011_variant_costs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def _id():
    return sa.Column("id", PK, autoincrement=True, nullable=False)


def _timestamps():
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def _fk(table, name, ref):
    return sa.ForeignKeyConstraint([f"{name}_id"], [f"{ref}.id"],
                                   name=op.f(f"fk_{table}_{name}_id_{ref}"))


def upgrade() -> None:
    op.create_table(
        "employees", _id(),
        sa.Column("company_id", PK, nullable=False),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("phone", sa.String(50), nullable=True),
        sa.Column("job_title", sa.String(100), nullable=True),
        sa.Column("branch_id", PK, nullable=True),
        sa.Column("base_salary", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("hire_date", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="1", nullable=False),
        *_timestamps(),
        sa.CheckConstraint("base_salary >= 0", name="employee_salary_nonneg"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_employees")),
        sa.UniqueConstraint("company_id", "code", name=op.f("uq_employees_company_id_code")),
        _fk("employees", "company", "companies"),
        _fk("employees", "branch", "branches"),
    )
    op.create_index(op.f("ix_employees_company_id"), "employees", ["company_id"])

    op.create_table(
        "attendance_records", _id(),
        sa.Column("employee_id", PK, nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("note", sa.String(300), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("status IN ('present','absent','leave')", name="attendance_status_valid"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attendance_records")),
        sa.UniqueConstraint("employee_id", "day", name=op.f("uq_attendance_records_employee_id_day")),
        _fk("attendance_records", "employee", "employees"),
    )
    op.create_index(op.f("ix_attendance_records_employee_id"), "attendance_records", ["employee_id"])

    op.create_table(
        "advances", _id(),
        sa.Column("employee_id", PK, nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("remaining", sa.Numeric(12, 2), nullable=False),
        sa.Column("note", sa.String(300), nullable=True),
        sa.Column("created_by_id", PK, nullable=False),
        *_timestamps(),
        sa.CheckConstraint("amount > 0", name="advance_amount_positive"),
        sa.CheckConstraint("remaining >= 0", name="advance_remaining_nonneg"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_advances")),
        _fk("advances", "employee", "employees"),
        _fk("advances", "created_by", "users"),
    )
    op.create_index(op.f("ix_advances_employee_id"), "advances", ["employee_id"])

    op.create_table(
        "leave_requests", _id(),
        sa.Column("employee_id", PK, nullable=False),
        sa.Column("from_date", sa.Date(), nullable=False),
        sa.Column("to_date", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(50), nullable=True),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("note", sa.String(300), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("status IN ('pending','approved','rejected')", name="leave_status_valid"),
        sa.CheckConstraint("to_date >= from_date", name="leave_range_valid"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_leave_requests")),
        _fk("leave_requests", "employee", "employees"),
    )
    op.create_index(op.f("ix_leave_requests_employee_id"), "leave_requests", ["employee_id"])

    op.create_table(
        "payroll_entries", _id(),
        sa.Column("company_id", PK, nullable=False),
        sa.Column("employee_id", PK, nullable=False),
        sa.Column("month", sa.String(7), nullable=False),
        sa.Column("base", sa.Numeric(12, 2), nullable=False),
        sa.Column("bonus", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("deduction", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("advance_deduction", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("net", sa.Numeric(12, 2), nullable=False),
        sa.Column("status", sa.String(20), server_default="draft", nullable=False),
        sa.Column("expense_id", PK, nullable=True),
        sa.Column("created_by_id", PK, nullable=False),
        *_timestamps(),
        sa.CheckConstraint("status IN ('draft','paid')", name="payroll_status_valid"),
        sa.CheckConstraint("bonus >= 0 AND deduction >= 0 AND advance_deduction >= 0",
                           name="payroll_parts_nonneg"),
        sa.CheckConstraint("net >= 0", name="payroll_net_nonneg"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payroll_entries")),
        sa.UniqueConstraint("employee_id", "month", name=op.f("uq_payroll_entries_employee_id_month")),
        _fk("payroll_entries", "company", "companies"),
        _fk("payroll_entries", "employee", "employees"),
        _fk("payroll_entries", "expense", "expenses"),
        _fk("payroll_entries", "created_by", "users"),
    )
    op.create_index(op.f("ix_payroll_entries_company_id"), "payroll_entries", ["company_id"])
    op.create_index(op.f("ix_payroll_entries_employee_id"), "payroll_entries", ["employee_id"])


def downgrade() -> None:
    op.drop_table("payroll_entries")
    op.drop_table("leave_requests")
    op.drop_table("advances")
    op.drop_table("attendance_records")
    op.drop_table("employees")
