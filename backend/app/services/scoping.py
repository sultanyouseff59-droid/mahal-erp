"""Turns a user's Scope into concrete brand/branch id sets for queries.
None means 'no restriction'."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.scope import Scope
from app.models import branch_brands


def visible_branch_ids(db: Session, scope: Scope) -> set[int] | None:
    """Branches the user holds directly + every branch serving a brand the user holds."""
    if scope.unrestricted:
        return None
    ids = set(scope.branch_ids)
    if scope.brand_ids:
        ids |= set(db.scalars(select(branch_brands.c.branch_id)
                              .where(branch_brands.c.brand_id.in_(list(scope.brand_ids)))))
    return ids


def visible_brand_ids(db: Session, scope: Scope) -> set[int] | None:
    """Brands the user holds + the brands of branches the user holds directly."""
    if scope.unrestricted:
        return None
    ids = set(scope.brand_ids)
    if scope.branch_ids:
        ids |= set(db.scalars(select(branch_brands.c.brand_id)
                              .where(branch_brands.c.branch_id.in_(list(scope.branch_ids)))))
    return ids
