from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.scope import Scope
from app.models import Permission, User, UserRole, role_permissions


def user_permission_codes(db: Session, user: User) -> set[str]:
    if user.is_superuser:
        return set(db.scalars(select(Permission.code)))
    stmt = (select(Permission.code).distinct()
            .join(role_permissions, role_permissions.c.permission_id == Permission.id)
            .join(UserRole, UserRole.role_id == role_permissions.c.role_id)
            .where(UserRole.user_id == user.id))
    return set(db.scalars(stmt))


def has_permission(db: Session, user: User, code: str) -> bool:
    if user.is_superuser:
        return True
    return code in user_permission_codes(db, user)


def get_scope(db: Session, user: User, code: str) -> Scope:
    """Which brands/branches this user may touch for a given permission."""
    if user.is_superuser:
        return Scope(unrestricted=True)
    stmt = (select(UserRole.brand_id, UserRole.branch_id)
            .join(role_permissions, role_permissions.c.role_id == UserRole.role_id)
            .join(Permission, Permission.id == role_permissions.c.permission_id)
            .where(UserRole.user_id == user.id, Permission.code == code))
    return Scope.from_rows(db.execute(stmt).all())
