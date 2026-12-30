from datetime import date, datetime, time, timezone
from decimal import Decimal

from fastapi import Request
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.models import AuditLog, User

_SKIP = {"image", "image_original", "hashed_password", "created_at", "updated_at"}


def _jsonable(v):
    if isinstance(v, (datetime, date, time)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)
    return v


def snapshot(obj, extra: dict | None = None) -> dict:
    data = {a.key: _jsonable(getattr(obj, a.key))
            for a in inspect(obj).mapper.column_attrs if a.key not in _SKIP}
    if extra:
        data.update(extra)
    return data


def log_audit(db: Session, *, user: User | None, action: str, entity: str,
              entity_id=None, before: dict | None = None, after: dict | None = None,
              request: Request | None = None, username: str | None = None,
              brand_id: int | None = None, branch_id: int | None = None) -> None:
    """Adds the log row to the caller's transaction (no commit): the change and its
    audit entry succeed or fail together."""
    db.add(AuditLog(
        created_at=datetime.now(timezone.utc),
        user_id=user.id if user else None,
        username=user.username if user else username,
        action=action, entity=entity,
        entity_id=str(entity_id) if entity_id is not None else None,
        before=before, after=after,
        ip_address=request.client.host if request and request.client else None,
        brand_id=brand_id, branch_id=branch_id))
