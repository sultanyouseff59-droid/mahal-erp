"""The electronics module: serials, warranty and the service log.

One row per physical unit. Selling the unit is still a normal sale on the sales screen; this
module only records which unit left the shop, until when it is under warranty, and what came
back for repair.
"""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.timeutil import utcnow
from app.models import (Color, ElectronicService, ElectronicUnit, Product, ProductVariant, Size, User)

router = APIRouter(prefix="/electronics", tags=["electronics"])

VIEW = require_permission("electronics.view")
UPDATE = require_permission("electronics.update")

STATUSES = ("in_stock", "sold", "service", "returned")


class UnitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    variant_id: int
    serial_no: str
    warranty_months: int | None = None
    notes: str | None = None


class UnitPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str | None = None
    sold_at: date | None = None
    warranty_months: int | None = None
    notes: str | None = None


class ServiceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    opened_at: date
    fault: str | None = None
    action: str | None = None
    cost: float | None = None


def _row(db: Session, unit_id: int) -> ElectronicUnit:
    unit = db.get(ElectronicUnit, unit_id)
    if unit is None:
        raise HTTPException(404, "الوحدة مش موجودة")
    return unit


def _out(unit: ElectronicUnit, name: str | None = None, size: str | None = None, colour: str | None = None) -> dict:
    return {
        "id": unit.id, "variant_id": unit.variant_id, "serial_no": unit.serial_no,
        "status": unit.status, "warranty_months": unit.warranty_months,
        "sold_at": unit.sold_at.isoformat() if unit.sold_at else None,
        "warranty_until": unit.warranty_until.isoformat() if unit.warranty_until else None,
        "notes": unit.notes, "product": name, "size": size, "colour": colour,
    }


@router.get("/units")
def list_units(q: str | None = None, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    stmt = (select(ElectronicUnit, Product.name, Size.name, Color.name)
            .join(ProductVariant, ProductVariant.id == ElectronicUnit.variant_id)
            .join(Product, Product.id == ProductVariant.product_id)
            .outerjoin(Size, Size.id == ProductVariant.size_id)
            .outerjoin(Color, Color.id == ProductVariant.color_id)
            .order_by(ElectronicUnit.id.desc()))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(ElectronicUnit.serial_no.ilike(like) | Product.name.ilike(like))
    rows = db.execute(stmt.limit(500)).all()
    return {"units": [_out(u, n, s, c) for u, n, s, c in rows]}


@router.post("/units")
def create_unit(payload: UnitIn, db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    serial = payload.serial_no.strip()
    if not serial:
        raise HTTPException(400, "رقم السيريال مطلوب")
    if db.scalar(select(ElectronicUnit).where(ElectronicUnit.serial_no == serial)):
        raise HTTPException(409, "السيريال ده مسجّل قبل كده")
    var = db.get(ProductVariant, payload.variant_id)
    if var is None:
        raise HTTPException(404, "الصنف/المقاس مش موجود")
    unit = ElectronicUnit(variant_id=var.id, serial_no=serial,
                          warranty_months=payload.warranty_months, notes=payload.notes)
    db.add(unit)
    db.commit()
    db.refresh(unit)
    return _out(unit)


@router.patch("/units/{unit_id}")
def patch_unit(unit_id: int, payload: UnitPatch, db: Session = Depends(get_db),
               user: User = Depends(UPDATE)):
    unit = _row(db, unit_id)
    if payload.status is not None:
        if payload.status not in STATUSES:
            raise HTTPException(400, "حالة غير معروفة")
        unit.status = payload.status
    if payload.warranty_months is not None:
        unit.warranty_months = payload.warranty_months
    if payload.notes is not None:
        unit.notes = payload.notes
    if payload.sold_at is not None:
        unit.sold_at = datetime.combine(payload.sold_at, datetime.min.time())
        months = unit.warranty_months or 0
        unit.warranty_until = payload.sold_at + timedelta(days=30 * months) if months else None
        if unit.status == "in_stock":
            unit.status = "sold"
    db.commit()
    return _out(unit)


@router.get("/units/{unit_id}/service")
def service_log(unit_id: int, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    _row(db, unit_id)
    rows = db.scalars(select(ElectronicService).where(ElectronicService.unit_id == unit_id)
                      .order_by(ElectronicService.id.desc())).all()
    return {"service": [{
        "id": s.id, "opened_at": s.opened_at.isoformat(),
        "closed_at": s.closed_at.isoformat() if s.closed_at else None,
        "fault": s.fault, "action": s.action,
        "cost": float(s.cost) if s.cost is not None else None,
    } for s in rows]}


@router.post("/units/{unit_id}/service")
def add_service(unit_id: int, payload: ServiceIn, db: Session = Depends(get_db),
                user: User = Depends(UPDATE)):
    _row(db, unit_id)
    row = ElectronicService(unit_id=unit_id, opened_at=payload.opened_at, fault=payload.fault,
                            action=payload.action, cost=payload.cost)
    db.add(row)
    db.commit()
    return {"id": row.id}


@router.get("/warranty-due")
def warranty_due(days: int = 30, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """Units whose warranty ends inside the next `days` days — the list a shop calls back from."""
    until = utcnow().date() + timedelta(days=max(0, min(days, 365)))
    rows = db.execute(
        select(ElectronicUnit, Product.name)
        .join(ProductVariant, ProductVariant.id == ElectronicUnit.variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
        .where(ElectronicUnit.warranty_until.is_not(None), ElectronicUnit.warranty_until <= until)
        .order_by(ElectronicUnit.warranty_until)).all()
    return {"units": [_out(u, n) for u, n in rows]}
