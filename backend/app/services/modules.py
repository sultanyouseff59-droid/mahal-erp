"""Module activation: read the state, switch a module on or off, and record who did it.

Every switch writes an audit row in the same transaction, so the activity log and the state can
never disagree. Turning a module off keeps every row it ever wrote.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.module_registry import MODULES, catalog
from app.core.timeutil import utcnow
from app.models import Company, CompanyModule, Module, User
from app.services.audit import log_audit


def sync_catalog(db: Session) -> None:
    """Idempotent: add missing catalog rows, refresh names/descriptions. Never removes a row."""
    existing = {m.key: m for m in db.scalars(select(Module))}
    for row in catalog():
        key = row["key"]
        m = existing.get(key)
        if m is None:
            m = Module(key=key)
            db.add(m)
        m.name_ar = row["name_ar"]
        m.name_en = row["name_en"]
        m.description_ar = row.get("description_ar")
        m.icon = row.get("icon")
        m.functions = row.get("functions_ar") or []
        m.sort = row.get("sort", 100)
    db.flush()


def company_id(db: Session) -> int:
    c = db.scalar(select(Company).order_by(Company.id))
    return c.id if c else 0


def state_map(db: Session, company: int | None = None) -> dict[str, CompanyModule]:
    cid = company or company_id(db)
    rows = db.scalars(select(CompanyModule).where(CompanyModule.company_id == cid))
    return {r.module_key: r for r in rows}


def is_enabled(db: Session, key: str, company: int | None = None) -> bool:
    row = state_map(db, company).get(key)
    return bool(row and row.enabled)


def set_enabled(db: Session, key: str, enabled: bool, user: User | None) -> CompanyModule:
    if key not in MODULES:
        raise KeyError(key)
    cid = company_id(db)
    row = db.scalar(select(CompanyModule).where(
        CompanyModule.company_id == cid, CompanyModule.module_key == key))
    before = bool(row.enabled) if row else False
    if row is None:
        row = CompanyModule(company_id=cid, module_key=key, enabled=False)
        db.add(row)
        db.flush()
    if before == enabled:
        return row
    row.enabled = enabled
    if enabled:
        row.enabled_at = utcnow()
        row.enabled_by = user.id if user else None
    else:
        row.disabled_at = utcnow()
    log_audit(db, user=user, action="module.enable" if enabled else "module.disable",
              entity="module", entity_id=key, before={"enabled": before}, after={"enabled": enabled})
    db.flush()
    return row


def library(db: Session) -> list[dict]:
    """The library screen: catalog + this company's state."""
    states = state_map(db)
    out = []
    for row in catalog():
        st = states.get(row["key"])
        out.append({
            "key": row["key"],
            "name_ar": row["name_ar"],
            "name_en": row["name_en"],
            "description_ar": row.get("description_ar"),
            "icon": row.get("icon"),
            "functions_ar": row.get("functions_ar") or [],
            "frontend": row.get("frontend"),
            "available": bool(row.get("available", True)),
            "enabled": bool(st and st.enabled),
            "enabled_at": st.enabled_at.isoformat() if st and st.enabled_at else None,
            "disabled_at": st.disabled_at.isoformat() if st and st.disabled_at else None,
        })
    return out
