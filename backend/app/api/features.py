"""The activity-profile switches the screen needs: which features this shop turned on.

Only the keys that exist in the profile catalog are returned, and a company with no setting yet
gets False for every one of them, so a screen can never show a feature the backend would refuse.
"""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models import Company, User
from app.models.profiles import TenantSetting
from app.services.profile_defs import FEATURE_KEYS

router = APIRouter(prefix="/features", tags=["features"])


@router.get("")
def features(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cid = db.scalar(select(Company.id).order_by(Company.id).limit(1))   # نظام شركة واحدة
    rows = db.scalars(select(TenantSetting).where(TenantSetting.company_id == cid,
                                                  TenantSetting.scope == "feature")).all()
    values = {r.key: str(r.value or "").strip().lower() in ("1", "true", "on", "yes") for r in rows}
    return {"features": {k: bool(values.get(k, False)) for k in sorted(FEATURE_KEYS)}}
