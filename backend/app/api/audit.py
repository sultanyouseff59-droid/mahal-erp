from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models import AuditLog, User
from app.schemas.auth import AuditLogOut
from app.services.access import get_scope
from app.services.scoping import visible_branch_ids

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("", response_model=list[AuditLogOut])
def list_audit_logs(entity: str | None = None, action: str | None = None, user_id: int | None = None,
                    date_from: datetime | None = None, date_to: datetime | None = None,
                    limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
                    db: Session = Depends(get_db),
                    actor: User = Depends(require_permission("audit.view"))):
    stmt = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit).offset(offset)
    scope = get_scope(db, actor, "audit.view")
    if not scope.unrestricted:
        # Scoped viewers only see entries tagged with a brand/branch inside their scope.
        # Untagged entries (logins, user/role administration) are company-level: hidden.
        branches = visible_branch_ids(db, scope) or set()
        stmt = stmt.where(or_(AuditLog.brand_id.in_(list(scope.brand_ids)),
                              AuditLog.branch_id.in_(list(branches))))
    if entity:
        stmt = stmt.where(AuditLog.entity == entity)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if user_id:
        stmt = stmt.where(AuditLog.user_id == user_id)
    if date_from:
        stmt = stmt.where(AuditLog.created_at >= date_from)
    if date_to:
        stmt = stmt.where(AuditLog.created_at <= date_to)
    return db.scalars(stmt).all()
