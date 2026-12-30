from datetime import date, datetime, time
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.common import ORM


class EmployeeCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=50)
    job_title: str | None = Field(default=None, max_length=100)
    department: str | None = Field(default=None, max_length=100)
    department_id: int | None = None   # master link; sets the text name from the master
    position_id: int | None = None
    branch_id: int | None = None
    base_salary: Decimal = Field(default=0, ge=0, le=999999999.99)
    hire_date: date | None = None


class EmployeeUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=50)
    job_title: str | None = Field(default=None, max_length=100)
    department: str | None = Field(default=None, max_length=100)
    department_id: int | None = None   # master link; sets the text name from the master
    position_id: int | None = None
    branch_id: int | None = None
    base_salary: Decimal | None = Field(default=None, ge=0, le=999999999.99)
    is_active: bool | None = None


class EmployeeOut(ORM):
    id: int
    code: str
    full_name: str
    phone: str | None
    job_title: str | None
    department: str | None
    department_id: int | None = None
    position_id: int | None = None
    branch_id: int | None
    base_salary: Decimal | None   # None = the caller has no payroll right (salary is financial detail)
    hire_date: date | None
    is_active: bool
    created_at: datetime


class AttendanceIn(BaseModel):
    employee_id: int
    day: date
    status: str = Field(pattern="^(present|absent|leave)$")
    check_in: time | None = None
    note: str | None = Field(default=None, max_length=300)


class AttendanceOut(ORM):
    id: int
    employee_id: int
    day: date
    status: str
    check_in: time | None = None
    note: str | None


class AdvanceCreate(BaseModel):
    employee_id: int
    amount: Decimal = Field(gt=0, le=999999999.99)
    note: str | None = Field(default=None, max_length=300)
    payment_method_code: str = Field(default="cash", min_length=1, max_length=30)
    wallet_id: int | None = None


class AdvanceOut(ORM):
    id: int
    wallet_id: int | None = None
    employee_id: int
    amount: Decimal
    remaining: Decimal
    note: str | None
    created_at: datetime


class LeaveCreate(BaseModel):
    employee_id: int
    from_date: date
    to_date: date
    kind: str | None = Field(default=None, max_length=50)
    note: str | None = Field(default=None, max_length=300)


class LeaveOut(ORM):
    id: int
    employee_id: int
    from_date: date
    to_date: date
    kind: str | None
    status: str
    note: str | None
    created_at: datetime


class PayrollGenerate(BaseModel):
    employee_id: int
    month: str = Field(pattern="^\\d{4}-(0[1-9]|1[0-2])$")
    bonus: Decimal = Field(default=0, ge=0, le=999999999.99)
    deduction: Decimal = Field(default=0, ge=0, le=999999999.99)
    advance_deduction: Decimal = Field(default=0, ge=0, le=999999999.99)


class PayrollOut(ORM):
    id: int
    employee_id: int
    month: str
    base: Decimal
    bonus: Decimal
    deduction: Decimal
    advance_deduction: Decimal
    net: Decimal
    status: str
    expense_id: int | None
    created_at: datetime
