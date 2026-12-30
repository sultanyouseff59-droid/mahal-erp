"""Shift close API: open a drawer, count it, close it, and read the report.

The legacy endpoints under /sales/shift are kept for the old screen: they still only record an
audit row. Once the shop's activity profile turns the shift_close feature on, that old close is
refused with a clear Arabic message and the real close (/shifts/…) is the only way to close.
"""
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.timeutil import shop_day_start_aware, shop_today, tz_offset
from app.models import AuditLog, PaymentMethod, SalesInvoice, SalesPayment, SalesReturn, User
from app.models.shift import Shift, ShiftCount, ShiftMovement, ShiftSetting
from app.services import shift as svc
from app.services.audit import log_audit
from app.services.ledger import money

router = APIRouter(prefix="/shifts", tags=["shifts"])
VIEW = require_permission("shift.view")
OPEN = require_permission("shift.open")
CLOSE = require_permission("shift.close")
ON_BEHALF = require_permission("shift.close_on_behalf")
VIEW_ALL = require_permission("shift.view_all")


def _company(db: Session, user: User) -> int:
    from app.models import Company
    return db.scalar(select(Company.id).order_by(Company.id).limit(1))


def _shift_out(db: Session, sh: Shift) -> dict:
    cashier = db.get(User, sh.cashier_id)
    closed_by = db.get(User, sh.closed_by_id) if sh.closed_by_id else None
    approver = db.get(User, sh.approved_by_id) if sh.approved_by_id else None
    return {"id": sh.id, "status": sh.status, "branch_id": sh.branch_id, "register_key": sh.register_key,
            "cashier_id": sh.cashier_id, "cashier": cashier.username if cashier else None,
            "opened_at": sh.opened_at.isoformat() if sh.opened_at else None,
            "closed_at": sh.closed_at.isoformat() if sh.closed_at else None,
            "opening_cash": str(sh.opening_cash or 0), "handed_cash": str(sh.handed_cash or 0),
            "float_next": str(sh.float_next or 0), "note": sh.note,
            "closed_by": closed_by.username if closed_by else None,
            "approved_by": approver.username if approver else None}


@router.get("/current")
def current(db: Session = Depends(get_db), user: User = Depends(VIEW), register_key: str = ""):
    sh = svc.current_shift(db, company_id=_company(db, user), cashier_id=user.id, register_key=register_key)
    if sh is None:
        return {"shift": None, "enabled": svc.feature_on(db, _company(db, user)), "lines": [], "invoices": 0}
    lines, n = svc.expected(db, sh)
    cfg = svc.settings(db, _company(db, user))
    return {"shift": _shift_out(db, sh), "enabled": True, "lines": lines, "invoices": n,
            "settings": {"reason_required_above": str(cfg.reason_required_above),
                         "approve_above": str(cfg.approve_above),
                         "next_float_default": str(cfg.next_float_default)}}


class OpenIn(BaseModel):
    branch_id: int | None = None
    register_key: str = Field(default="", max_length=40)
    opening_cash: Decimal = Field(default=Decimal(0), ge=0, max_digits=14, decimal_places=2)
    note: str | None = Field(default=None, max_length=300)


@router.post("/open", status_code=201)
def open_shift(data: OpenIn, request: Request, db: Session = Depends(get_db), user: User = Depends(OPEN)):
    sh = svc.open_shift(db, user=user, company_id=_company(db, user), branch_id=data.branch_id,
                        register_key=data.register_key, opening_cash=data.opening_cash,
                        note=data.note, request=request)
    db.commit()
    lines, n = svc.expected(db, sh)
    return {"shift": _shift_out(db, sh), "lines": lines, "invoices": n}


class Denomination(BaseModel):
    denomination: Decimal = Field(ge=0)
    qty: int = Field(ge=0)


class CountIn(BaseModel):
    method_id: int
    amount: Decimal | None = None
    counted: Decimal | None = None
    denominations: list[Denomination] | None = None


class CloseIn(BaseModel):
    counts: list[CountIn]
    note: str | None = Field(default=None, max_length=300)
    float_next: Decimal | None = Field(default=None, ge=0)
    approved_by_username: str | None = None


@router.post("/{shift_id}/close")
def close_shift(shift_id: int, data: CloseIn, request: Request, db: Session = Depends(get_db),
                user: User = Depends(CLOSE)):
    sh = db.get(Shift, shift_id)
    if sh is None or sh.company_id != _company(db, user):
        raise HTTPException(404, "الوردية مش موجودة")
    closing_for_other = sh.cashier_id != user.id
    if closing_for_other:
        from app.services.access import has_permission
        if not has_permission(db, user, "shift.close_on_behalf"):
            raise HTTPException(403, "مش مسموح تقفل وردية كاشير تاني من غير صلاحية الإقفال بالنيابة")
    approver = None
    if data.approved_by_username:
        approver = db.scalar(select(User).where(User.username == data.approved_by_username))
        if approver is None:
            raise HTTPException(404, "المستخدم اللي بيعتمد مش موجود")
    counts = [{"method_id": c.method_id,
               "amount": c.amount if c.amount is not None else (c.counted or Decimal(0)),
               "denominations": [d.model_dump() for d in (c.denominations or [])]} for c in data.counts]
    out = svc.close_shift(db, shift=sh, counts=counts, user=user, note=data.note,
                          float_next=data.float_next, approved_by=approver, request=request)
    db.commit()
    return out


class MoveIn(BaseModel):
    direction: str
    method_id: int
    amount: Decimal = Field(gt=0)
    reason: str = Field(min_length=1, max_length=200)
    account_code: str | None = None


@router.post("/{shift_id}/movements", status_code=201)
def add_movement(shift_id: int, data: MoveIn, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(OPEN)):
    sh = db.get(Shift, shift_id)
    if sh is None or sh.company_id != _company(db, user):
        raise HTTPException(404, "الوردية مش موجودة")
    mv = svc.add_movement(db, shift=sh, direction=data.direction, method_id=data.method_id,
                          amount=data.amount, reason=data.reason, account_code=data.account_code,
                          user=user, request=request)
    db.commit()
    return {"id": mv.id, "shift_id": mv.shift_id, "direction": mv.direction, "amount": str(mv.amount),
            "reason": mv.reason, "journal_entry_id": mv.journal_entry_id}


@router.get("")
def history(db: Session = Depends(get_db), user: User = Depends(VIEW), limit: int = Query(default=50, ge=1, le=200),
            status: str | None = None, cashier_id: int | None = None, branch_id: int | None = None):
    from app.services.access import has_permission
    q = select(Shift).where(Shift.company_id == _company(db, user))
    if not has_permission(db, user, "shift.view_all"):
        q = q.where(Shift.cashier_id == user.id)
    elif cashier_id:
        q = q.where(Shift.cashier_id == cashier_id)
    if status:
        q = q.where(Shift.status == status)
    if branch_id:
        q = q.where(Shift.branch_id == branch_id)
    rows = db.scalars(q.order_by(Shift.opened_at.desc()).limit(limit)).all()
    return [_shift_out(db, r) for r in rows]


@router.get("/{shift_id}")
def report(shift_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    from app.services.access import has_permission
    sh = db.get(Shift, shift_id)
    if sh is None or sh.company_id != _company(db, user):
        raise HTTPException(404, "الوردية مش موجودة")
    if sh.cashier_id != user.id and not has_permission(db, user, "shift.view_all"):
        raise HTTPException(403, "مش مسموح تشوف وردية كاشير تاني")
    lines = svc.expected(db, sh)[0] if sh.status == "open" else (__import__("json").loads(sh.expected_json) if sh.expected_json else [])
    moves = [{"id": m.id, "direction": m.direction, "amount": str(m.amount), "reason": m.reason,
              "at": m.created_at.isoformat() if m.created_at else None,
              "by": (db.get(User, m.created_by_id).username if m.created_by_id and db.get(User, m.created_by_id) else None)}
             for m in db.scalars(select(ShiftMovement).where(ShiftMovement.shift_id == sh.id)
                                 .order_by(ShiftMovement.id)).all()]
    counts = [{"method_id": c.method_id, "kind": c.kind, "denomination": str(c.denomination or 0),
               "qty": c.qty, "amount": str(c.amount)}
              for c in db.scalars(select(ShiftCount).where(ShiftCount.shift_id == sh.id)).all()]
    return {"shift": _shift_out(db, sh), "lines": lines, "movements": moves, "counts": counts}


@router.get("/settings/current")
def get_settings(db: Session = Depends(get_db), user: User = Depends(VIEW)):
    cfg = svc.settings(db, _company(db, user))
    return {"reason_required_above": str(cfg.reason_required_above),
            "approve_above": str(cfg.approve_above), "next_float_default": str(cfg.next_float_default)}


class SettingsIn(BaseModel):
    reason_required_above: Decimal | None = Field(default=None, ge=0)
    approve_above: Decimal | None = Field(default=None, ge=0)
    next_float_default: Decimal | None = Field(default=None, ge=0)


@router.put("/settings/current")
def put_settings(data: SettingsIn, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(require_permission("settings.update"))):
    cfg = svc.settings(db, _company(db, user))
    if data.reason_required_above is not None:
        cfg.reason_required_above = money(data.reason_required_above)
    if data.approve_above is not None:
        cfg.approve_above = money(data.approve_above)
    if data.next_float_default is not None:
        cfg.next_float_default = money(data.next_float_default)
    if Decimal(cfg.approve_above) < Decimal(cfg.reason_required_above):
        raise HTTPException(422, "حد الموافقة لازم يكون أكبر من حد السبب")
    db.flush()
    log_audit(db, user=user, action="update", entity="shift_settings", entity_id=cfg.id,
              after={"reason_required_above": str(cfg.reason_required_above),
                     "approve_above": str(cfg.approve_above),
                     "next_float_default": str(cfg.next_float_default)}, request=request)
    db.commit()
    return {"reason_required_above": str(cfg.reason_required_above),
            "approve_above": str(cfg.approve_above), "next_float_default": str(cfg.next_float_default)}


# ---------------------------------------------------------------- الشاشة القديمة (سجل فقط)
legacy = APIRouter(prefix="/sales/shift", tags=["sales"])
CREATE = require_permission("sales.create")
ENTITY = "shift_close"


def _since(db: Session, user: User, now: datetime, off):
    last = db.scalar(select(AuditLog.created_at).where(
        AuditLog.user_id == user.id, AuditLog.entity == ENTITY).order_by(AuditLog.created_at.desc()))
    if last is not None:
        return last if last.tzinfo else last.replace(tzinfo=timezone.utc)
    return shop_day_start_aware(shop_today(off, now), off)


def _legacy_expected(db: Session, user: User, since: datetime, until: datetime):
    methods = db.scalars(select(PaymentMethod).where(PaymentMethod.is_active.is_(True)).order_by(PaymentMethod.id)).all()
    paid = dict(db.execute(
        select(SalesPayment.method_id, func.coalesce(func.sum(SalesPayment.amount), 0))
        .join(SalesInvoice, SalesInvoice.id == SalesPayment.invoice_id)
        .where(SalesInvoice.status == "posted", SalesInvoice.created_by_id == user.id, SalesPayment.created_at >= since,
               SalesPayment.created_at <= until).group_by(SalesPayment.method_id)).all())
    refunds = dict(db.execute(
        select(SalesReturn.method_id, func.coalesce(func.sum(SalesReturn.refund_total), 0))
        .where(SalesReturn.created_by_id == user.id, SalesReturn.method_id.is_not(None),
               SalesReturn.created_at >= since, SalesReturn.created_at <= until)
        .group_by(SalesReturn.method_id)).all())
    lines = []
    for m in methods:
        p, r = Decimal(paid.get(m.id, 0)), Decimal(refunds.get(m.id, 0))
        lines.append({"method_id": m.id, "code": m.code, "name_ar": m.name_ar, "name_en": m.name_en,
                      "is_cash": m.code == "cash", "sales": str(p), "refunds": str(r), "expected": str(p - r)})
    return lines


@legacy.get("")
def legacy_summary(tz: int | None = None, db: Session = Depends(get_db), user: User = Depends(CREATE)):
    off = tz_offset(tz)
    now = datetime.now(timezone.utc)
    since = _since(db, user, now, off)
    return {"since": since.isoformat(), "until": now.isoformat(), "lines": _legacy_expected(db, user, since, now)}


class LegacyCloseIn(BaseModel):
    counts: list[dict] = []
    note: str | None = None


@legacy.post("/close", status_code=201)
def legacy_close(data: LegacyCloseIn | None = None, request: Request = None, tz: int | None = None,
                 db: Session = Depends(get_db), user: User = Depends(CREATE)):
    """الشاشة القديمة: بتسجل سطر تدقيق بس، مفيش قيود. بتترفض لما العلم يتفعّل."""
    if svc.feature_on(db, _company(db, user)):
        raise HTTPException(409, "إقفال الوردية بقى من شاشة «إقفال الوردية» الجديدة — الشاشة القديمة دي للقراءة بس")
    off = tz_offset(tz)
    now = datetime.now(timezone.utc)
    since = _since(db, user, now, off)
    lines = _legacy_expected(db, user, since, now)
    counted = {int(c["method_id"]): money(c.get("counted", 0)) for c in (data.counts if data else [])}
    out = []
    for l in lines:
        c = counted.get(l["method_id"], Decimal(l["expected"]))
        out.append({**l, "counted": str(c), "difference": str(c - Decimal(l["expected"]))})
    after = {"since": since.isoformat(), "until": now.isoformat(), "lines": out,
             "note": data.note if data else None}
    log_audit(db, user=user, action="close", entity=ENTITY, entity_id=user.id, after=after, request=request)
    db.commit()
    return after
