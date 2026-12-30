"""Department and position masters. Plain lists: no posting, no money. Existing employees keep their
free-text department/job title; a master link is only set when a user chooses one."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_any_permission, require_permission
from app.core.database import get_db
from app.models import Company, Employee, HrDepartment, HrPosition, User
from app.services.audit import log_audit, snapshot

router = APIRouter(tags=["hr"])
VIEW = require_permission("employees.view")
CREATE = require_permission("employees.create")
UPDATE = require_permission("employees.update")
KINDS = {"departments": (HrDepartment, "department_id", "department"), "positions": (HrPosition, "position_id", "job_title")}


class MasterIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class MasterPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_active: bool | None = None


def _cid(db: Session) -> int:
    return db.scalar(select(Company.id).limit(1))


def _kind(kind: str):
    if kind not in KINDS:
        raise HTTPException(404, "Unknown list")
    return KINDS[kind]


def _out(db: Session, m, fk: str) -> dict:
    n = db.scalar(select(func.count(Employee.id)).where(getattr(Employee, fk) == m.id, Employee.is_active.is_(True)))
    return {"id": m.id, "name": m.name, "is_active": m.is_active, "active_employees": n}


def _dup(db: Session, model, cid: int, name: str, exclude: int | None = None):
    q = select(model).where(model.company_id == cid, func.lower(model.name) == name.lower())
    if exclude:
        q = q.where(model.id != exclude)
    if db.scalar(q) is not None:
        raise HTTPException(409, "This name already exists")


@router.get("/hr/masters/{kind}/picker")
def master_picker(kind: str, db: Session = Depends(get_db),
                  user: User = Depends(require_any_permission("employees.view", "employees.create", "employees.update"))):
    """Active names and ids only, for choosing a department/position while entering an employee.
    No employee records, salaries or headcounts."""
    model, _, _ = _kind(kind)
    return [{"id": m.id, "name": m.name} for m in db.scalars(select(model).where(model.is_active.is_(True)).order_by(model.name))]


@router.get("/hr/masters/{kind}")
def list_masters(kind: str, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    model, fk, _ = _kind(kind)
    return [_out(db, m, fk) for m in db.scalars(select(model).order_by(model.name))]


@router.post("/hr/masters/{kind}", status_code=201)
def create_master(kind: str, data: MasterIn, request: Request, db: Session = Depends(get_db), user: User = Depends(CREATE)):
    model, fk, _ = _kind(kind)
    cid, name = _cid(db), data.name.strip()
    if not name:
        raise HTTPException(422, "Name is required")
    _dup(db, model, cid, name)
    m = model(company_id=cid, name=name)
    db.add(m)
    db.flush()
    log_audit(db, user=user, action="create", entity=model.__tablename__, entity_id=m.id, after=snapshot(m), request=request)
    db.commit()
    return _out(db, m, fk)


@router.patch("/hr/masters/{kind}/{item_id}")
def update_master(kind: str, item_id: int, data: MasterPatch, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(UPDATE)):
    """Renaming also renames the text on employees linked to it, so reports stay consistent.
    Deactivating hides it from new assignments; employees already linked are not changed."""
    model, fk, text = _kind(kind)
    m = db.get(model, item_id)
    if m is None:
        raise HTTPException(404, "Not found")
    before = snapshot(m)
    ch = data.model_dump(exclude_unset=True)
    if "name" in ch:
        name = (ch["name"] or "").strip()
        if not name:
            raise HTTPException(422, "Name is required")
        _dup(db, model, m.company_id, name, exclude=m.id)
        m.name = name
        for e in db.scalars(select(Employee).where(getattr(Employee, fk) == m.id)):
            setattr(e, text, name)
    if "is_active" in ch and ch["is_active"] is not None:
        m.is_active = ch["is_active"]
    db.flush()
    log_audit(db, user=user, action="update", entity=model.__tablename__, entity_id=m.id, before=before, after=snapshot(m), request=request)
    db.commit()
    return _out(db, m, fk)
