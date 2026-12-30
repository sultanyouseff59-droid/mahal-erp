"""Company structure. Every read/write is filtered by the caller's brand/branch scope:
- out-of-scope records are invisible (404), in-scope-but-not-writable records give 403;
- creating brands/branches and re-assigning brands needs company-wide access."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.models import Branch, Brand, Company, User, Warehouse
from app.schemas.org import (BranchCreate, BranchOut, BranchUpdate, BrandCreate, BrandOut,
                             BrandUpdate, CompanyOut, CompanyUpdate, WarehouseCreate, WarehouseOut, WarehouseUpdate)
from app.services.access import get_scope
from app.services.audit import log_audit, snapshot
from app.services.crud import flush_or_409
from app.services.scoping import visible_branch_ids, visible_brand_ids

router = APIRouter(prefix="/organization", tags=["organization"])

VIEW = require_permission("organization.view")
CREATE = require_permission("organization.create")
CREATE_COMPANY_WIDE = require_permission("organization.create", unrestricted=True)
UPDATE = require_permission("organization.update")
UPDATE_SETTINGS = require_permission("settings.update", unrestricted=True)


def _company(db: Session) -> Company:
    c = db.scalar(select(Company).order_by(Company.id))
    if c is None:
        raise HTTPException(500, "Company not initialised. Run: python -m app.cli seed")
    return c


def _get(db: Session, model, obj_id: int):
    obj = db.get(model, obj_id)
    if obj is None:
        raise HTTPException(404, f"{model.__name__} not found")
    return obj


def _brands(db: Session, company_id: int, ids: list[int]) -> list[Brand]:
    ids = list(set(ids))
    rows = list(db.scalars(select(Brand).where(Brand.id.in_(ids), Brand.company_id == company_id))) if ids else []
    if len(rows) != len(ids):
        raise HTTPException(400, "One or more brand_ids are invalid")
    return rows


def _branch_snap(b: Branch) -> dict:
    return snapshot(b, {"brand_ids": b.brand_ids})


def _finish_create(db, user, request, obj, entity, snap=snapshot, audit_scope=lambda o: {}):
    flush_or_409(db, obj)
    log_audit(db, user=user, action="create", entity=entity, entity_id=obj.id,
              after=snap(obj), request=request, **audit_scope(obj))
    db.commit()
    db.refresh(obj)
    return obj


def _finish_update(db, user, request, obj, entity, before, snap=snapshot, audit_scope=lambda o: {}):
    flush_or_409(db, obj)
    log_audit(db, user=user, action="update", entity=entity, entity_id=obj.id,
              before=before, after=snap(obj), request=request, **audit_scope(obj))
    db.commit()
    db.refresh(obj)
    return obj


# ---- scope guards ----
def _branch_for_write(db: Session, user: User, branch_id: int) -> Branch:
    obj = _get(db, Branch, branch_id)
    if not get_scope(db, user, "organization.view").can_read_branch(obj.id, obj.brand_ids):
        raise HTTPException(404, "Branch not found")
    if not get_scope(db, user, "organization.update").can_write_branch(obj.id, obj.brand_ids):
        raise HTTPException(403, "This branch is outside your write scope (or shared with another brand)")
    return obj


def _assert_branch_writable(db: Session, user: User, perm: str, branch_id: int | None) -> None:
    """For warehouse create/move. A warehouse without a branch is company-level."""
    scope = get_scope(db, user, perm)
    if branch_id is None:
        if not scope.unrestricted:
            raise HTTPException(403, "Company-level warehouses need company-wide access")
        return
    br = db.get(Branch, branch_id)
    if br is None:
        raise HTTPException(400, "branch_id is invalid")
    if not scope.can_write_branch(br.id, br.brand_ids):
        raise HTTPException(403, "branch_id is outside your scope")


@router.get("/company", response_model=CompanyOut)
def get_company(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """اسم الشركة وعملتها: أي شاشة بتحتاجه، ومش بيانات مالية — فمش مربوط بصلاحية الإعدادات."""
    return _company(db)


@router.patch("/company", response_model=CompanyOut)
def update_company(data: CompanyUpdate, request: Request, db: Session = Depends(get_db),
                   user: User = Depends(UPDATE_SETTINGS)):
    """Needs settings.update with company-wide scope. A no-op request changes and logs nothing.
    NOTE: once financial documents exist, changing currency_code must be blocked or converted."""
    obj = _company(db)
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if getattr(obj, k) != v}
    if not changes:
        return obj
    before = snapshot(obj)
    for k, v in changes.items():
        setattr(obj, k, v)
    return _finish_update(db, user, request, obj, "companies", before)


# ---- brands ----
@router.get("/brands", response_model=list[BrandOut])
def list_brands(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """البراندات قايمة مرجعية بتظهر في شاشات البيع والشراء — مش بيانات إعدادات."""
    ids = visible_brand_ids(db, get_scope(db, user, "organization.view"))
    stmt = select(Brand).order_by(Brand.id)
    if ids is not None:
        stmt = stmt.where(Brand.id.in_(list(ids)))
    return db.scalars(stmt).all()


@router.post("/brands", response_model=BrandOut, status_code=201)
def create_brand(data: BrandCreate, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(CREATE_COMPANY_WIDE)):
    obj = Brand(company_id=_company(db).id, code=data.code.upper(), name=data.name)
    return _finish_create(db, user, request, obj, "brands", audit_scope=lambda o: {"brand_id": o.id})


@router.patch("/brands/{brand_id}", response_model=BrandOut)
def update_brand(brand_id: int, data: BrandUpdate, request: Request,
                 db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    obj = _get(db, Brand, brand_id)
    vis = visible_brand_ids(db, get_scope(db, user, "organization.view"))
    if vis is not None and obj.id not in vis:
        raise HTTPException(404, "Brand not found")
    w = get_scope(db, user, "organization.update")
    if not (w.unrestricted or obj.id in w.brand_ids):
        raise HTTPException(403, "This brand is outside your write scope")
    before = snapshot(obj)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    return _finish_update(db, user, request, obj, "brands", before, audit_scope=lambda o: {"brand_id": o.id})


# ---- branches ----
@router.get("/branches", response_model=list[BranchOut])
def list_branches(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """الفروع للفلترة في الشاشات. اللي معاه صلاحية الإعدادات بيشوف نطاقه، وغيره القايمة."""
    ids = visible_branch_ids(db, get_scope(db, user, "organization.view"))
    stmt = select(Branch).order_by(Branch.id)
    if ids is not None:
        stmt = stmt.where(Branch.id.in_(list(ids)))
    return db.scalars(stmt).all()


@router.post("/branches", response_model=BranchOut, status_code=201)
def create_branch(data: BranchCreate, request: Request, db: Session = Depends(get_db),
                  user: User = Depends(CREATE_COMPANY_WIDE)):
    company = _company(db)
    obj = Branch(company_id=company.id, code=data.code.upper(), name=data.name, address=data.address,
                 phone=data.phone, is_headquarters=data.is_headquarters)
    obj.brands = _brands(db, company.id, data.brand_ids)
    return _finish_create(db, user, request, obj, "branches", _branch_snap,
                          audit_scope=lambda o: {"branch_id": o.id})


@router.patch("/branches/{branch_id}", response_model=BranchOut)
def update_branch(branch_id: int, data: BranchUpdate, request: Request,
                  db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    obj = _branch_for_write(db, user, branch_id)
    changes = data.model_dump(exclude_unset=True)
    brand_ids = changes.pop("brand_ids", None)
    if (brand_ids is not None or "is_headquarters" in changes) \
            and not get_scope(db, user, "organization.update").unrestricted:
        raise HTTPException(403, "Changing a branch's brands or HQ flag needs company-wide access")
    before = _branch_snap(obj)
    for k, v in changes.items():
        setattr(obj, k, v)
    if brand_ids is not None:
        obj.brands = _brands(db, obj.company_id, brand_ids)
    return _finish_update(db, user, request, obj, "branches", before, _branch_snap,
                          audit_scope=lambda o: {"branch_id": o.id})


# ---- warehouses ----
def ensure_default_warehouse(db: Session) -> None:
    """A shop must never be blocked by a missing warehouse: if none exists at all, create the default main one
    (company level). Existing warehouses and data are never touched."""
    if db.scalar(select(Warehouse.id).limit(1)) is not None:
        return
    company = db.scalar(select(Company).order_by(Company.id))
    if company is None:
        return
    db.add(Warehouse(company_id=company.id, branch_id=None, code="WH-MAIN", name="المخزن الرئيسي", warehouse_type="main"))
    db.commit()


@router.get("/warehouses", response_model=list[WarehouseOut])
def list_warehouses(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """المخازن اللي الكاشير بيبيع منها. اللي معاه صلاحية الإعدادات بيشوف نطاقه بس،
    والكاشير بيشوف القايمة عشان يقدر يفتح شاشة البيع."""
    ensure_default_warehouse(db)
    from app.services.access import has_permission
    ids = (visible_branch_ids(db, get_scope(db, user, "organization.view"))
           if has_permission(db, user, "organization.view") else None)
    stmt = select(Warehouse).order_by(Warehouse.id)
    if ids is not None:
        # A company-level warehouse (branch NULL), like the main store, is available to every user:
        # the rest of the code already treats it that way, and the picker must agree.
        stmt = stmt.where((Warehouse.branch_id.is_(None)) | (Warehouse.branch_id.in_(list(ids))))
    return db.scalars(stmt).all()


@router.post("/warehouses", response_model=WarehouseOut, status_code=201)
def create_warehouse(data: WarehouseCreate, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(CREATE)):
    _assert_branch_writable(db, user, "organization.create", data.branch_id)
    obj = Warehouse(company_id=_company(db).id, code=data.code.upper(), name=data.name,
                    branch_id=data.branch_id, warehouse_type=data.warehouse_type)
    return _finish_create(db, user, request, obj, "warehouses",
                          audit_scope=lambda o: {"branch_id": o.branch_id})


@router.patch("/warehouses/{warehouse_id}", response_model=WarehouseOut)
def update_warehouse(warehouse_id: int, data: WarehouseUpdate, request: Request,
                     db: Session = Depends(get_db), user: User = Depends(UPDATE)):
    obj = _get(db, Warehouse, warehouse_id)
    vis = visible_branch_ids(db, get_scope(db, user, "organization.view"))
    if vis is not None and (obj.branch_id is None or obj.branch_id not in vis):
        raise HTTPException(404, "Warehouse not found")
    _assert_branch_writable(db, user, "organization.update", obj.branch_id)
    changes = data.model_dump(exclude_unset=True)
    if "branch_id" in changes:
        _assert_branch_writable(db, user, "organization.update", changes["branch_id"])
    before = snapshot(obj)
    for k, v in changes.items():
        setattr(obj, k, v)
    return _finish_update(db, user, request, obj, "warehouses", before,
                          audit_scope=lambda o: {"branch_id": o.branch_id})
