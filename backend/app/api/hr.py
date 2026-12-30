"""Phase 2G HR API: employees, attendance, advances, leave, payroll.

Paying payroll posts the GROSS salary expense (base + bonus - deduction) in the same
transaction, exactly once - the entry's draft->paid transition is guarded. Advances are
receivables: issuing one posts no expense, and a payroll advance deduction reduces the
cash paid (entry.net), never the recognized wage cost."""
from decimal import Decimal

from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_any_permission, require_permission
from app.core.database import get_db
from app.models import (Advance, AttendanceRecord, Company, Employee, Expense, HrDepartment, HrPosition,
                        LeaveRequest, PayrollEntry, PerformanceReview, User)
from app.schemas.hr import (AdvanceCreate, AdvanceOut, AttendanceIn, AttendanceOut,
                            EmployeeCreate, EmployeeOut, EmployeeUpdate, LeaveCreate,
                            LeaveOut, PayrollGenerate, PayrollOut)
from app.services.access import has_permission
from app.services.audit import log_audit, snapshot
from app.services.crud import flush_or_409
from app.services.ledger import Line, post_entry
from app.services.posting import method_by_code
from app.services.xlsx import build_xlsx

router = APIRouter(tags=["hr"])

EMP_VIEW = require_permission("employees.view")
EMP_CREATE = require_permission("employees.create")
EMP_UPDATE = require_permission("employees.update")
ATT_VIEW = require_permission("attendance.view")
ATT_CREATE = require_permission("attendance.create")
LOAN_VIEW = require_permission("loans.view")
LOAN_CREATE = require_permission("loans.create")
LEAVE_VIEW = require_permission("leave.view")
LEAVE_CREATE = require_permission("leave.create")
LEAVE_APPROVE = require_permission("leave.approve")
PAY_VIEW = require_permission("payroll.view")
PAY_CREATE = require_permission("payroll.create")
PAY_PAY = require_permission("payroll.pay")

TWO_PLACES = Decimal("0.01")


def _salary_right(db: Session, user: User, write: bool = False) -> bool:
    """Salary is financial detail: visible with payroll.view/create, settable only with payroll.create."""
    codes = ("payroll.create",) if write else ("payroll.view", "payroll.create")
    return any(has_permission(db, user, c) for c in codes)


def _emp_out(db: Session, user: User, emp: Employee) -> EmployeeOut:
    out = EmployeeOut.model_validate(emp, from_attributes=True)
    if not _salary_right(db, user):
        out.base_salary = None
    return out


def _money(x) -> Decimal:
    # pydantic leaves untouched numeric defaults as ints; coerce before quantizing
    return Decimal(str(x)).quantize(TWO_PLACES)


def _company_id(db: Session) -> int:
    return db.scalar(select(Company.id).limit(1))  # single-company system


def _employee(db: Session, employee_id: int) -> Employee:
    emp = db.get(Employee, employee_id)
    if emp is None:
        raise HTTPException(404, "Employee not found")
    return emp


def _apply_masters(db: Session, fields: dict) -> dict:
    """Validate department_id / position_id (same company, active) and mirror the master name into the text field.
    A typed department / job title with no id is matched to a master by name (case-insensitive) or creates one."""
    for key, model, text in (("department_id", HrDepartment, "department"), ("position_id", HrPosition, "job_title")):
        typed = (fields.get(text) or "").strip() if text in fields else None
        if fields.get(key) is None and typed:
            cid = _company_id(db)
            m = db.scalar(select(model).where(model.company_id == cid, func.lower(model.name) == typed.lower()))
            if m is None:
                m = model(company_id=cid, name=typed)
                db.add(m)
                db.flush()
            elif not m.is_active:
                m.is_active = True
            fields[key] = m.id
        if fields.get(key) is not None:
            m = db.get(model, fields[key])
            if m is None or not m.is_active:
                raise HTTPException(422, f"{key} is invalid or inactive")
            fields[text] = m.name
    return fields


@router.post("/employees", response_model=EmployeeOut, status_code=201)
def create_employee(data: EmployeeCreate, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(EMP_CREATE)):
    company_id = _company_id(db)
    if data.base_salary and not _salary_right(db, user, write=True):
        raise HTTPException(403, "Missing permission: payroll.create (salary is financial detail)")
    seq = db.scalar(select(func.count(Employee.id)).where(Employee.company_id == company_id)) + 1
    emp = Employee(company_id=company_id, code=f"EMP-{seq:03d}", **_apply_masters(db, data.model_dump()))
    flush_or_409(db, emp)
    db.refresh(emp)
    log_audit(db, user=user, action="create", entity="employees", entity_id=emp.id,
              after=snapshot(emp), request=request)
    db.commit()
    return _emp_out(db, user, emp)


class EmployeePick(BaseModel):
    id: int
    code: str
    full_name: str


@router.get("/employees/picker", response_model=list[EmployeePick])
def employee_picker(db: Session = Depends(get_db),
                    user: User = Depends(require_any_permission(
                        "attendance.view", "attendance.create", "loans.view", "loans.create",
                        "leave.view", "leave.create", "payroll.view", "payroll.create"))):
    """Names only (no salary, phone or job title) so a user who may record attendance, leave,
    advances or payroll can pick an employee without employee-detail access."""
    rows = db.execute(select(Employee.id, Employee.code, Employee.full_name)
                      .where(Employee.is_active.is_(True)).order_by(Employee.id)).all()
    return [EmployeePick(id=i, code=c, full_name=n) for i, c, n in rows]


@router.get("/employees", response_model=list[EmployeeOut])
def list_employees(active_only: bool = False, db: Session = Depends(get_db),
                   user: User = Depends(EMP_VIEW)):
    stmt = select(Employee).order_by(Employee.id)
    if active_only:
        stmt = stmt.where(Employee.is_active.is_(True))
    return [_emp_out(db, user, e) for e in db.scalars(stmt).all()]


@router.patch("/employees/{employee_id}", response_model=EmployeeOut)
def update_employee(employee_id: int, data: EmployeeUpdate, request: Request,
                    db: Session = Depends(get_db), user: User = Depends(EMP_UPDATE)):
    emp = _employee(db, employee_id)
    if "base_salary" in data.model_dump(exclude_unset=True) and not _salary_right(db, user, write=True):
        raise HTTPException(403, "Missing permission: payroll.create (salary is financial detail)")
    before = snapshot(emp)
    for field, value in _apply_masters(db, data.model_dump(exclude_unset=True)).items():
        setattr(emp, field, value)
    flush_or_409(db, emp)
    log_audit(db, user=user, action="update", entity="employees", entity_id=emp.id,
              before=before, after=snapshot(emp), request=request)
    db.commit()
    return _emp_out(db, user, emp)


@router.post("/attendance", response_model=AttendanceOut, status_code=201)
def mark_attendance(data: AttendanceIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(ATT_CREATE)):
    _employee(db, data.employee_id)
    existing = db.scalar(select(AttendanceRecord).where(
        AttendanceRecord.employee_id == data.employee_id, AttendanceRecord.day == data.day))
    if existing is not None:  # one row per employee per day: update in place
        before = snapshot(existing)
        existing.status = data.status
        existing.check_in = data.check_in
        existing.note = data.note
        flush_or_409(db, existing)
        log_audit(db, user=user, action="update", entity="attendance_records",
                  entity_id=existing.id, before=before, after=snapshot(existing), request=request)
        db.commit()
        return existing
    rec = AttendanceRecord(**data.model_dump())
    flush_or_409(db, rec)
    db.refresh(rec)
    log_audit(db, user=user, action="create", entity="attendance_records", entity_id=rec.id,
              after=snapshot(rec), request=request)
    db.commit()
    return rec


@router.get("/attendance", response_model=list[AttendanceOut])
def list_attendance(employee_id: int | None = None, month: str | None = None,
                    limit: int = 200, db: Session = Depends(get_db),
                    user: User = Depends(ATT_VIEW)):
    stmt = select(AttendanceRecord).order_by(AttendanceRecord.day.desc()).limit(min(limit, 1000))
    if employee_id is not None:
        stmt = stmt.where(AttendanceRecord.employee_id == employee_id)
    if month:
        stmt = stmt.where(func.strftime("%Y-%m", AttendanceRecord.day) == month
                          if db.bind.dialect.name == "sqlite" else
                          func.to_char(AttendanceRecord.day, "YYYY-MM") == month)
    return db.scalars(stmt).all()


@router.post("/advances", response_model=AdvanceOut, status_code=201)
def create_advance(data: AdvanceCreate, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(LOAN_CREATE)):
    emp = _employee(db, data.employee_id)
    cid = _company_id(db)
    method = method_by_code(db, cid, data.payment_method_code)
    from app.services.posting import resolve_wallet
    adv = Advance(employee_id=data.employee_id, amount=_money(data.amount), wallet_id=resolve_wallet(db, cid, method, data.wallet_id),
                  remaining=_money(data.amount), note=data.note, created_by_id=user.id)
    flush_or_409(db, adv)
    db.refresh(adv)
    post_entry(db, company_id=cid, entry_date=adv.created_at.date(),
               lines=[Line("1400", debit=adv.amount, employee_id=emp.id), Line(method.account_id, credit=adv.amount)],
               source_type="advance", source_id=adv.id, memo=f"سلفة {emp.full_name}", user_id=user.id)
    log_audit(db, user=user, action="create", entity="advances", entity_id=adv.id,
              after=snapshot(adv), request=request)
    db.commit()
    return adv


@router.get("/advances", response_model=list[AdvanceOut])
def list_advances(employee_id: int | None = None, open_only: bool = False,
                  db: Session = Depends(get_db), user: User = Depends(LOAN_VIEW)):
    stmt = select(Advance).order_by(Advance.id.desc())
    if employee_id is not None:
        stmt = stmt.where(Advance.employee_id == employee_id)
    if open_only:
        stmt = stmt.where(Advance.remaining > 0)
    return db.scalars(stmt).all()


@router.post("/leave", response_model=LeaveOut, status_code=201)
def create_leave(data: LeaveCreate, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(LEAVE_CREATE)):
    _employee(db, data.employee_id)
    if data.to_date < data.from_date:
        raise HTTPException(422, "to_date cannot be before from_date")
    leave = LeaveRequest(**data.model_dump())
    flush_or_409(db, leave)
    db.refresh(leave)
    log_audit(db, user=user, action="create", entity="leave_requests", entity_id=leave.id,
              after=snapshot(leave), request=request)
    db.commit()
    return leave


@router.get("/leave", response_model=list[LeaveOut])
def list_leave(employee_id: int | None = None, status: str | None = None,
               db: Session = Depends(get_db), user: User = Depends(LEAVE_VIEW)):
    stmt = select(LeaveRequest).order_by(LeaveRequest.id.desc())
    if employee_id is not None:
        stmt = stmt.where(LeaveRequest.employee_id == employee_id)
    if status:
        stmt = stmt.where(LeaveRequest.status == status)
    return db.scalars(stmt).all()


@router.post("/leave/{leave_id}/decision", response_model=LeaveOut)
def decide_leave(leave_id: int, approve: bool, request: Request,
                 db: Session = Depends(get_db), user: User = Depends(LEAVE_APPROVE)):
    leave = db.get(LeaveRequest, leave_id)
    if leave is None:
        raise HTTPException(404, "Leave request not found")
    if leave.status != "pending":
        raise HTTPException(409, "Leave request is already decided")
    before = snapshot(leave)
    leave.status = "approved" if approve else "rejected"
    flush_or_409(db, leave)
    log_audit(db, user=user, action="update", entity="leave_requests", entity_id=leave.id,
              before=before, after=snapshot(leave), request=request)
    db.commit()
    return leave


@router.post("/payroll/generate", response_model=PayrollOut, status_code=201)
def generate_payroll(data: PayrollGenerate, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(PAY_CREATE)):
    emp = _employee(db, data.employee_id)
    if db.scalar(select(PayrollEntry.id).where(PayrollEntry.employee_id == emp.id,
                                               PayrollEntry.month == data.month)):
        raise HTTPException(409, "Payroll for this employee and month already exists")
    outstanding = db.scalar(select(func.coalesce(func.sum(Advance.remaining), 0))
                            .where(Advance.employee_id == emp.id)) or Decimal(0)
    if data.advance_deduction > outstanding:
        raise HTTPException(422, f"Advance deduction exceeds outstanding advances ({outstanding})")
    net = _money(emp.base_salary + data.bonus - data.deduction - data.advance_deduction)
    if net < 0:
        raise HTTPException(422, "Deductions exceed the salary")
    entry = PayrollEntry(company_id=_company_id(db), employee_id=emp.id, month=data.month,
                         base=_money(emp.base_salary), bonus=_money(data.bonus),
                         deduction=_money(data.deduction),
                         advance_deduction=_money(data.advance_deduction), net=net,
                         created_by_id=user.id)
    flush_or_409(db, entry)
    db.refresh(entry)
    log_audit(db, user=user, action="create", entity="payroll_entries", entity_id=entry.id,
              after=snapshot(entry), request=request)
    db.commit()
    return entry


@router.get("/payroll", response_model=list[PayrollOut])
def list_payroll(employee_id: int | None = None, month: str | None = None,
                 db: Session = Depends(get_db), user: User = Depends(PAY_VIEW)):
    stmt = select(PayrollEntry).order_by(PayrollEntry.id.desc())
    if employee_id is not None:
        stmt = stmt.where(PayrollEntry.employee_id == employee_id)
    if month:
        stmt = stmt.where(PayrollEntry.month == month)
    return db.scalars(stmt).all()


@router.post("/payroll/{entry_id}/pay", response_model=PayrollOut)
def pay_payroll(entry_id: int, request: Request, method_code: str = "cash", wallet_id: int | None = None, db: Session = Depends(get_db),
                user: User = Depends(PAY_PAY)):
    entry = pay_payroll_entry(db, entry_id, user, request, method_code, wallet_id)
    db.commit()
    return entry


def pay_payroll_entry(db: Session, entry_id: int, user: User, request: Request | None = None,
                      method_code: str = "cash", wallet_id: int | None = None) -> PayrollEntry:
    """Pay one payroll entry exactly once, in a single transaction.

    Wage expense is recognized at the GROSS amount (base + bonus - deduction): the
    advance deduction reduces the cash the employee receives, not the wage cost - the
    advance itself was a receivable, never an expense. The deduction is settled against
    the oldest outstanding advances; if they no longer cover it (another payment drew
    them down first), the pay is refused and the entry stays draft instead of recording
    a partial settlement that disagrees with the entry."""
    entry = db.scalar(select(PayrollEntry).where(PayrollEntry.id == entry_id).with_for_update())
    if entry is None:
        raise HTTPException(404, "Payroll entry not found")
    if entry.status == "paid":
        raise HTTPException(409, "Payroll entry is already paid")
    before = snapshot(entry)
    emp = _employee(db, entry.employee_id)
    gross = _money(entry.base + entry.bonus - entry.deduction)

    left = entry.advance_deduction
    advances = []
    if left > 0:
        advances = db.scalars(select(Advance).where(Advance.employee_id == emp.id,
                                                    Advance.remaining > 0)
                              .order_by(Advance.id).with_for_update()).all()
        outstanding = sum((a.remaining for a in advances), Decimal(0))
        if outstanding < left:
            raise HTTPException(409, "Outstanding advances no longer cover the deduction; "
                                     "regenerate the entry with a lower advance deduction")

    method = method_by_code(db, entry.company_id, method_code)
    from app.services.posting import resolve_wallet
    expense = Expense(company_id=entry.company_id, payment_method_id=method.id, wallet_id=resolve_wallet(db, entry.company_id, method, wallet_id),
                      title=f"راتب {emp.full_name} - {entry.month}", category="رواتب",
                      amount=gross,
                      note=f"payroll entry {entry.id}; net cash paid {entry.net}"
                           + (f" after settling advances {entry.advance_deduction}"
                              if entry.advance_deduction > 0 else ""),
                      created_by_id=user.id)
    flush_or_409(db, expense)
    db.refresh(expense)
    for adv in advances:
        if left <= 0:
            break
        take = min(left, adv.remaining)
        adv.remaining = _money(adv.remaining - take)
        flush_or_409(db, adv)
        left -= take
    entry.status = "paid"
    entry.expense_id = expense.id
    flush_or_409(db, entry)
    post_entry(db, company_id=entry.company_id, entry_date=expense.created_at.date(),
               lines=[Line("6100", debit=gross, employee_id=emp.id),
                      Line("1400", credit=entry.advance_deduction, employee_id=emp.id),
                      Line(method.account_id, credit=entry.net)],
               source_type="payroll_entry", source_id=entry.id,
               memo=f"مرتب {emp.full_name} {entry.month}", user_id=user.id)
    log_audit(db, user=user, action="update", entity="payroll_entries", entity_id=entry.id,
              before=before, after=snapshot(entry), request=request)
    log_audit(db, user=user, action="create", entity="expenses", entity_id=expense.id,
              after=snapshot(expense), request=request)
    return entry


# ---- reports (each section is gated by the right to see its own data) ----
def _month_bounds(month: str):
    from datetime import date as _d
    try:
        y, m = int(month[:4]), int(month[5:7])
        start = _d(y, m, 1)
    except Exception:
        raise HTTPException(422, "month must be YYYY-MM")
    end = _d(y + (m == 12), m % 12 + 1, 1)
    return start, end


@router.get("/hr/reports/attendance")
def attendance_report(month: str, work_start: str = "09:00", grace_minutes: int = 10, department: str | None = None,
                      db: Session = Depends(get_db), user: User = Depends(ATT_VIEW)):
    """Per employee: present/absent/leave days and late arrivals. A day is late only when a check-in
    time was recorded and it is after work_start + grace; days without a check-in are listed as
    'unrecorded', never counted as on time or late."""
    from datetime import time as _t
    start, end = _month_bounds(month)
    try:
        hh, mm = work_start.split(":"); limit = int(hh) * 60 + int(mm) + max(grace_minutes, 0)
        _t(int(hh), int(mm))
    except Exception:
        raise HTTPException(422, "work_start must be HH:MM")
    emps = {e.id: e for e in db.scalars(select(Employee).order_by(Employee.id))}
    rows = {i: {"employee_id": i, "code": e.code, "full_name": e.full_name, "department": e.department,
                "present": 0, "absent": 0, "leave": 0, "late": 0, "late_minutes": 0, "unrecorded_checkin": 0}
            for i, e in emps.items() if e.is_active
            and (department is None or _clean(e.department).lower() == _clean(department).lower())}
    for r in db.scalars(select(AttendanceRecord).where(AttendanceRecord.day >= start, AttendanceRecord.day < end)):
        row = rows.get(r.employee_id)
        if row is None:
            continue
        row[r.status] += 1
        if r.status == "present":
            if r.check_in is None:
                row["unrecorded_checkin"] += 1
            else:
                mins = r.check_in.hour * 60 + r.check_in.minute
                if mins > limit:
                    row["late"] += 1
                    row["late_minutes"] += mins - (limit - max(grace_minutes, 0))
    return {"month": month, "work_start": work_start, "grace_minutes": grace_minutes, "rows": list(rows.values())}


@router.get("/hr/reports/leave-balance")
def leave_balance_report(year: int, annual_days: int = 21, db: Session = Depends(get_db),
                         user: User = Depends(LEAVE_VIEW)):
    """Approved leave days that fall inside the year against an allowance given in the request.
    The allowance is a parameter, not stored policy: the system holds no leave entitlement rules."""
    from datetime import date as _d, timedelta
    y0, y1 = _d(year, 1, 1), _d(year, 12, 31)
    used: dict[int, int] = {}
    for l in db.scalars(select(LeaveRequest).where(LeaveRequest.status == "approved",
                                                   LeaveRequest.to_date >= y0, LeaveRequest.from_date <= y1)):
        days = (min(l.to_date, y1) - max(l.from_date, y0)).days + 1
        used[l.employee_id] = used.get(l.employee_id, 0) + days
    pend = {}
    for l in db.scalars(select(LeaveRequest).where(LeaveRequest.status == "pending")):
        pend[l.employee_id] = pend.get(l.employee_id, 0) + (l.to_date - l.from_date).days + 1
    rows = [{"employee_id": e.id, "code": e.code, "full_name": e.full_name, "allowance": annual_days,
             "used": used.get(e.id, 0), "remaining": annual_days - used.get(e.id, 0),
             "pending_days": pend.get(e.id, 0)}
            for e in db.scalars(select(Employee).where(Employee.is_active.is_(True)).order_by(Employee.id))]
    return {"year": year, "annual_days": annual_days, "rows": rows}


@router.get("/hr/reports/payroll-adjustments")
def payroll_adjustments_report(month: str, db: Session = Depends(get_db), user: User = Depends(PAY_VIEW)):
    _month_bounds(month)
    rows = db.execute(select(PayrollEntry, Employee.code, Employee.full_name)
                      .join(Employee, Employee.id == PayrollEntry.employee_id)
                      .where(PayrollEntry.month == month).order_by(PayrollEntry.employee_id)).all()
    out = [{"employee_id": p.employee_id, "code": c, "full_name": n, "base": p.base, "bonus": p.bonus,
            "deduction": p.deduction, "advance_deduction": p.advance_deduction, "net": p.net, "status": p.status}
           for p, c, n in rows]
    z = Decimal(0)
    return {"month": month, "rows": out, "total_bonus": sum((r["bonus"] for r in out), z),
            "total_deduction": sum((r["deduction"] for r in out), z),
            "total_advance_deduction": sum((r["advance_deduction"] for r in out), z)}


PERF_VIEW = require_permission("performance.view")
PERF_CREATE = require_permission("performance.create")


class ReviewIn(BaseModel):
    employee_id: int
    period: str
    rating: int = Field(ge=1, le=5)
    notes: str | None = Field(default=None, max_length=2000)


@router.get("/hr/performance/scale")
def performance_scale(user: User = Depends(PERF_VIEW)):
    return {"scale": [{"rating": 1, "label_en": "Needs significant improvement", "label_ar": "يحتاج تحسينًا كبيرًا"},
                      {"rating": 2, "label_en": "Below expectations", "label_ar": "أقل من المتوقع"},
                      {"rating": 3, "label_en": "Meets expectations", "label_ar": "يحقق المتوقع"},
                      {"rating": 4, "label_en": "Exceeds expectations", "label_ar": "يتجاوز المتوقع"},
                      {"rating": 5, "label_en": "Outstanding", "label_ar": "متميز"}]}


@router.post("/hr/performance", status_code=201)
def add_review(data: ReviewIn, request: Request, db: Session = Depends(get_db), user: User = Depends(PERF_CREATE)):
    _month_bounds(data.period)
    _employee(db, data.employee_id)
    rev = PerformanceReview(company_id=_company_id(db), reviewer_id=user.id, **data.model_dump())
    flush_or_409(db, rev)
    log_audit(db, user=user, action="create", entity="performance_reviews", entity_id=rev.id,
              after=snapshot(rev), request=request)
    db.commit()
    return {"id": rev.id}


@router.get("/hr/performance")
def list_reviews(employee_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(PERF_VIEW)):
    q = (select(PerformanceReview, Employee.code, Employee.full_name, User.username)
         .join(Employee, Employee.id == PerformanceReview.employee_id)
         .join(User, User.id == PerformanceReview.reviewer_id).order_by(PerformanceReview.id.desc()).limit(500))
    if employee_id is not None:
        q = q.where(PerformanceReview.employee_id == employee_id)
    return [{"id": r.id, "employee_id": r.employee_id, "code": c, "full_name": n, "period": r.period,
             "rating": r.rating, "notes": r.notes, "reviewer": u, "created_at": r.created_at}
            for r, c, n, u in db.execute(q).all()]


def _clean(v: str | None) -> str:
    return (v or "").strip() or "-"


@router.get("/hr/lists")
def hr_lists(db: Session = Depends(get_db), user: User = Depends(EMP_VIEW)):
    """Departments and job positions as they are used on active employees (no salaries here)."""
    dep: dict[str, int] = {}
    pos: dict[str, int] = {}
    for e in db.scalars(select(Employee).where(Employee.is_active.is_(True))):
        dep[_clean(e.department)] = dep.get(_clean(e.department), 0) + 1
        pos[_clean(e.job_title)] = pos.get(_clean(e.job_title), 0) + 1
    f = lambda d: [{"name": k, "headcount": v} for k, v in sorted(d.items())]
    return {"departments": f(dep), "positions": f(pos)}


@router.get("/hr/reports/by-department")
def by_department_report(month: str | None = None, db: Session = Depends(get_db), user: User = Depends(PAY_VIEW)):
    """Headcount, contracted base salary and (when month=YYYY-MM is given) payroll totals per department."""
    if month is not None:
        _month_bounds(month)
    rows: dict[str, dict] = {}
    emp_dep: dict[int, str] = {}
    for e in db.scalars(select(Employee).where(Employee.is_active.is_(True))):
        d = _clean(e.department); emp_dep[e.id] = d
        r = rows.setdefault(d, {"department": d, "headcount": 0, "base_salary_total": Decimal(0),
                                "payroll_net": Decimal(0), "payroll_paid": Decimal(0), "payroll_draft": Decimal(0)})
        r["headcount"] += 1; r["base_salary_total"] += e.base_salary
    if month is not None:
        for p in db.scalars(select(PayrollEntry).where(PayrollEntry.month == month)):
            d = emp_dep.get(p.employee_id)
            if d is None:      # payroll of an employee who is no longer active still counts
                emp = db.get(Employee, p.employee_id); d = _clean(emp.department if emp else None)
                rows.setdefault(d, {"department": d, "headcount": 0, "base_salary_total": Decimal(0),
                                    "payroll_net": Decimal(0), "payroll_paid": Decimal(0), "payroll_draft": Decimal(0)})
            r = rows[d]; r["payroll_net"] += p.net
            r["payroll_paid" if p.status == "paid" else "payroll_draft"] += p.net
    return {"month": month, "rows": [rows[k] for k in sorted(rows)]}


# ---- Excel exports (same right as the other exports: reports.export, plus the screen's own view right) ----
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
HR_EXPORT = require_permission("reports.export")


def _xlsx_response(title: str, header, rows) -> Response:
    return Response(build_xlsx(title, header, rows, rtl=True), media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{title}.xlsx"'})


@router.get("/hr/exports/employees.xlsx")
def export_employees(db: Session = Depends(get_db), user: User = Depends(EMP_VIEW), _e: User = Depends(HR_EXPORT)):
    """Employee list. The salary column is included only for callers who may see salaries."""
    salary = _salary_right(db, user)
    header = ["الكود", "الاسم", "الهاتف", "الوظيفة", "القسم", "تاريخ التعيين", "الحالة"] + (["الراتب الأساسي"] if salary else [])
    rows = []
    for e in db.scalars(select(Employee).order_by(Employee.id)).all():
        row = [e.code, e.full_name, e.phone or "", e.job_title or "", e.department or "",
               str(e.hire_date) if e.hire_date else "", "نشط" if e.is_active else "موقوف"]
        if salary:
            row.append(e.base_salary)
        rows.append(row)
    return _xlsx_response("employees", header, rows)


@router.get("/hr/exports/payroll.xlsx")
def export_payroll(month: str | None = None, db: Session = Depends(get_db), user: User = Depends(PAY_VIEW),
                   _e: User = Depends(HR_EXPORT)):
    """Payroll entries (all months, or one YYYY-MM): base, bonus, deductions, advance deduction, net, status."""
    stmt = select(PayrollEntry, Employee).join(Employee, Employee.id == PayrollEntry.employee_id).order_by(PayrollEntry.month.desc(), Employee.id)
    if month:
        stmt = stmt.where(PayrollEntry.month == month)
    rows = [[emp.code, emp.full_name, p.month, p.base, p.bonus, p.deduction, p.advance_deduction, p.net,
             "مدفوع" if p.status == "paid" else "مسودة"] for p, emp in db.execute(stmt).all()]
    return _xlsx_response("payroll", ["الكود", "الموظف", "الشهر", "الراتب الأساسي", "حافز", "خصم", "خصم سلفة", "الصافي", "الحالة"], rows)
