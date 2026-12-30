"""Phase 2H assets: fixed-asset register with computed straight-line depreciation.

Book value is always computed, never stored: cost - (cost - salvage) * elapsed/life,
floored at the salvage value and capped at the cost. A disposed asset freezes at its
disposal date. Ledger postings live in asset_posting.py and are explicit and opt-in; the register itself posts nothing."""
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models import Asset, Company, JournalEntry, User
from app.schemas.assets import AssetCreate, AssetOut, AssetUpdate, DisposeIn
from app.services.audit import log_audit, snapshot
from app.services.crud import flush_or_409

router = APIRouter(tags=["assets"])

A_VIEW = require_permission("assets.view")
A_CREATE = require_permission("assets.create")
A_UPDATE = require_permission("assets.update")
A_DELETE = require_permission("assets.delete")

TWO_PLACES = Decimal("0.01")


def book_value(asset: Asset, on: date | None = None) -> tuple[Decimal, Decimal]:
    """(book_value, accumulated_depreciation) straight-line by whole months."""
    on = on or date.today()
    if asset.status == "disposed" and asset.disposed_at is not None:
        on = min(on, asset.disposed_at)
    months = max(0, (on.year - asset.purchase_date.year) * 12
                 + on.month - asset.purchase_date.month)
    months = min(months, asset.useful_life_months)
    depreciable = asset.cost - asset.salvage_value
    acc = (depreciable * months / asset.useful_life_months).quantize(TWO_PLACES)
    value = max(asset.salvage_value, asset.cost - acc).quantize(TWO_PLACES)
    return value, acc


def _out(asset: Asset) -> AssetOut:
    # computed fields are attached as plain attributes before from_attributes validation
    asset.book_value, asset.accumulated_depreciation = book_value(asset)
    return AssetOut.model_validate(asset)


def _asset(db: Session, asset_id: int) -> Asset:
    a = db.get(Asset, asset_id)
    if a is None:
        raise HTTPException(404, "Asset not found")
    return a


@router.post("/assets", response_model=AssetOut, status_code=201)
def create_asset(data: AssetCreate, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(A_CREATE)):
    company_id = db.scalar(select(Company.id).limit(1))
    seq = db.scalar(select(func.count(Asset.id)).where(Asset.company_id == company_id)) + 1
    asset = Asset(company_id=company_id, code=f"AST-{seq:03d}", created_by_id=user.id,
                  **data.model_dump())
    flush_or_409(db, asset)
    db.refresh(asset)
    log_audit(db, user=user, action="create", entity="assets", entity_id=asset.id,
              after=snapshot(asset), request=request)
    db.commit()
    return _out(asset)


@router.get("/assets", response_model=list[AssetOut])
def list_assets(status: str | None = None, db: Session = Depends(get_db),
                user: User = Depends(A_VIEW)):
    stmt = select(Asset).order_by(Asset.id)
    if status:
        stmt = stmt.where(Asset.status == status)
    return [_out(a) for a in db.scalars(stmt).all()]


@router.patch("/assets/{asset_id}", response_model=AssetOut)
def update_asset(asset_id: int, data: AssetUpdate, request: Request,
                 db: Session = Depends(get_db), user: User = Depends(A_UPDATE)):
    asset = _asset(db, asset_id)
    if asset.status == "disposed":
        raise HTTPException(409, "A disposed asset cannot be edited")
    changes = data.model_dump(exclude_unset=True)
    if ({"salvage_value", "useful_life_months"} & changes.keys()) and db.scalar(
            select(JournalEntry.id).where(JournalEntry.source_type.in_(("asset_acquisition", "asset_depreciation")),
                                          JournalEntry.source_id == asset.id).limit(1)):
        raise HTTPException(409, "Salvage value and useful life cannot change after ledger postings exist")
    before = snapshot(asset)
    for field, value in changes.items():
        setattr(asset, field, value)
    flush_or_409(db, asset)
    log_audit(db, user=user, action="update", entity="assets", entity_id=asset.id,
              before=before, after=snapshot(asset), request=request)
    db.commit()
    return _out(asset)


@router.post("/assets/{asset_id}/dispose", response_model=AssetOut)
def dispose_asset(asset_id: int, data: DisposeIn, request: Request,
                  db: Session = Depends(get_db), user: User = Depends(A_UPDATE)):
    asset = db.scalar(select(Asset).where(Asset.id == asset_id).with_for_update())
    if asset is None:
        raise HTTPException(404, "Asset not found")
    if asset.status == "disposed":
        raise HTTPException(409, "Asset is already disposed")
    if data.disposed_at < asset.purchase_date:
        raise HTTPException(422, "Disposal date cannot be before the purchase date")
    if db.scalar(select(JournalEntry.id).where(
            JournalEntry.source_type.in_(("asset_acquisition", "asset_depreciation")),
            JournalEntry.source_id == asset.id).limit(1)):
        raise HTTPException(409, "This asset has ledger postings. Disposal with ledger accounting is not "
                                 "supported yet, so it is blocked instead of leaving the ledger wrong.")
    before = snapshot(asset)
    asset.status = "disposed"
    asset.disposed_at = data.disposed_at
    asset.disposal_proceeds = data.proceeds
    flush_or_409(db, asset)
    log_audit(db, user=user, action="update", entity="assets", entity_id=asset.id,
              before=before, after=snapshot(asset), request=request)
    db.commit()
    return _out(asset)
