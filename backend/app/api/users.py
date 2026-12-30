"""Users, roles, permissions.

Anti-escalation rules (non-superusers):
- may only manage users whose permissions are a subset of their own (never a superuser);
- may only grant/revoke roles whose permissions are a subset of their own;
- may only grant a role within their own brand/branch scope (never company-wide unless they are);
- may only see/manage users that hold an assignment inside their scope.
Role definitions are global, so creating/editing roles needs company-wide access."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.security import hash_password
from app.models import Branch, Brand, Permission, Role, User, UserRole
from app.schemas.auth import (PasswordReset, PermissionOut, RoleAssign, RoleCreate, RoleOut,
                              RoleUpdate, UserCreate, UserOut, UserUpdate)
from app.services.access import get_scope, user_permission_codes
from app.services.audit import log_audit, snapshot
from app.services.crud import flush_or_409
from app.services.scoping import visible_branch_ids

router = APIRouter(tags=["users & roles"])


def _usnap(u: User) -> dict:
    return snapshot(u, {"roles": [(a.role_code, a.brand_id, a.branch_id) for a in u.role_assignments]})


def _rsnap(r: Role) -> dict:
    return snapshot(r, {"permission_codes": r.permission_codes})


def _visible_user_ids(db: Session, actor: User, code: str) -> set[int] | None:
    scope = get_scope(db, actor, code)
    if scope.unrestricted:
        return None
    branches = visible_branch_ids(db, scope) or set()
    cond = or_(UserRole.brand_id.in_(list(scope.brand_ids)), UserRole.branch_id.in_(list(branches)))
    ids = set(db.scalars(select(UserRole.user_id).where(cond)))
    ids.add(actor.id)
    return ids


def _load_user(db: Session, actor: User, user_id: int, code: str, manage: bool) -> User:
    u = db.get(User, user_id)
    visible = _visible_user_ids(db, actor, code)
    if u is None or (visible is not None and u.id not in visible):
        raise HTTPException(404, "User not found")
    if manage and not actor.is_superuser:
        if u.is_superuser:
            raise HTTPException(403, "Only a superuser can manage a superuser")
        if not user_permission_codes(db, u) <= user_permission_codes(db, actor):
            raise HTTPException(403, "This user holds permissions you do not have")
    return u


def _assert_can_grant_role(db: Session, actor: User, role: Role) -> None:
    if actor.is_superuser:
        return
    if not set(role.permission_codes) <= user_permission_codes(db, actor):
        raise HTTPException(403, "You cannot grant or revoke a role with permissions you do not hold")


def _assert_scope_grant(db: Session, actor: User, brand_id: int | None, branch_id: int | None) -> None:
    scope = get_scope(db, actor, "users.update")
    if scope.unrestricted:
        return
    if brand_id is None and branch_id is None:
        raise HTTPException(403, "You cannot grant company-wide roles")
    if brand_id is not None:
        ok = brand_id in scope.brand_ids
    else:
        br = db.get(Branch, branch_id)
        ok = br is not None and scope.can_write_branch(br.id, br.brand_ids)
    if not ok:
        raise HTTPException(403, "That brand/branch is outside your scope")


# ---------------- users ----------------
@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), actor: User = Depends(require_permission("users.view"))):
    stmt = select(User).order_by(User.id)
    ids = _visible_user_ids(db, actor, "users.view")
    if ids is not None:
        stmt = stmt.where(User.id.in_(list(ids)))
    return db.scalars(stmt).all()


@router.get("/users/{user_id}", response_model=UserOut)
def get_user(user_id: int, db: Session = Depends(get_db),
             actor: User = Depends(require_permission("users.view"))):
    return _load_user(db, actor, user_id, "users.view", manage=False)


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(data: UserCreate, request: Request, db: Session = Depends(get_db),
                actor: User = Depends(require_permission("users.create", unrestricted=True))):
    if data.is_superuser and not actor.is_superuser:
        raise HTTPException(403, "Only a superuser can create a superuser")
    u = User(username=data.username.lower(), email=str(data.email).lower(), full_name=data.full_name,
             hashed_password=hash_password(data.password), is_superuser=data.is_superuser)
    flush_or_409(db, u)
    # Roles arrive with the account in one call. If any of them cannot be granted, the whole thing
    # is undone: a half-created user with no role can sign in and reach nothing, which is worse
    # than a clear refusal.
    for rid in (data.role_ids or []):
        role = db.get(Role, int(rid))
        if role is None:
            db.rollback()
            raise HTTPException(400, "الدور مش موجود")
        _assert_can_grant_role(db, actor, role)
        db.add(UserRole(user_id=u.id, role_id=role.id))
    try:
        log_audit(db, user=actor, action="create", entity="users", entity_id=u.id, after=_usnap(u), request=request)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(u)
    return u


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, data: UserUpdate, request: Request, db: Session = Depends(get_db),
                actor: User = Depends(require_permission("users.update"))):
    u = _load_user(db, actor, user_id, "users.update", manage=True)
    changes = data.model_dump(exclude_unset=True)
    if "is_superuser" in changes and not actor.is_superuser:
        raise HTTPException(403, "Only a superuser can change superuser status")
    if u.id == actor.id and (changes.get("is_active") is False or changes.get("is_superuser") is False):
        raise HTTPException(400, "You cannot deactivate or demote your own account")
    before = _usnap(u)
    if "email" in changes:
        changes["email"] = str(changes["email"]).lower()
    if changes.get("is_active") is False and u.is_active:
        u.token_version += 1  # a later re-activation must not resurrect old tokens
    for k, v in changes.items():
        setattr(u, k, v)
    flush_or_409(db, u)
    log_audit(db, user=actor, action="update", entity="users", entity_id=u.id,
              before=before, after=_usnap(u), request=request)
    db.commit()
    db.refresh(u)
    return u


@router.post("/users/{user_id}/reset-password", status_code=204)
def reset_password(user_id: int, data: PasswordReset, request: Request, db: Session = Depends(get_db),
                   actor: User = Depends(require_permission("users.update"))):
    u = _load_user(db, actor, user_id, "users.update", manage=True)
    u.hashed_password = hash_password(data.new_password)
    u.token_version += 1
    u.failed_login_count = 0
    u.locked_until = None
    log_audit(db, user=actor, action="reset_password", entity="users", entity_id=u.id, request=request)
    db.commit()


@router.post("/users/{user_id}/roles", response_model=UserOut, status_code=201)
def assign_role(user_id: int, data: RoleAssign, request: Request, db: Session = Depends(get_db),
                actor: User = Depends(require_permission("users.update"))):
    u = _load_user(db, actor, user_id, "users.update", manage=True)
    if data.brand_id is not None and data.branch_id is not None:
        raise HTTPException(400, "Limit a role to a brand OR a branch, not both")
    role = db.get(Role, data.role_id)
    if role is None:
        raise HTTPException(400, "role_id is invalid")
    if data.brand_id is not None and db.get(Brand, data.brand_id) is None:
        raise HTTPException(400, "brand_id is invalid")
    if data.branch_id is not None and db.get(Branch, data.branch_id) is None:
        raise HTTPException(400, "branch_id is invalid")
    _assert_can_grant_role(db, actor, role)
    _assert_scope_grant(db, actor, data.brand_id, data.branch_id)
    before = _usnap(u)
    flush_or_409(db, UserRole(user_id=u.id, role_id=role.id, brand_id=data.brand_id, branch_id=data.branch_id))
    db.refresh(u)
    log_audit(db, user=actor, action="assign_role", entity="users", entity_id=u.id,
              before=before, after=_usnap(u), request=request)
    db.commit()
    return u


@router.delete("/users/{user_id}/roles/{assignment_id}", response_model=UserOut)
def remove_role(user_id: int, assignment_id: int, request: Request, db: Session = Depends(get_db),
                actor: User = Depends(require_permission("users.update"))):
    u = _load_user(db, actor, user_id, "users.update", manage=True)
    ur = db.get(UserRole, assignment_id)
    if ur is None or ur.user_id != u.id:
        raise HTTPException(404, "Role assignment not found")
    _assert_can_grant_role(db, actor, ur.role)
    _assert_scope_grant(db, actor, ur.brand_id, ur.branch_id)
    before = _usnap(u)
    db.delete(ur)
    db.flush()
    db.refresh(u)
    log_audit(db, user=actor, action="remove_role", entity="users", entity_id=u.id,
              before=before, after=_usnap(u), request=request)
    db.commit()
    return u


# ---------------- roles & permissions ----------------
def _perms(db: Session, codes: list[str]) -> list[Permission]:
    codes = list(set(codes))
    rows = list(db.scalars(select(Permission).where(Permission.code.in_(codes)))) if codes else []
    if len(rows) != len(codes):
        known = {p.code for p in rows}
        raise HTTPException(400, f"Unknown permission codes: {sorted(set(codes) - known)}")
    return rows


@router.get("/permissions", response_model=list[PermissionOut])
def list_permissions(db: Session = Depends(get_db), _: User = Depends(require_permission("roles.view"))):
    return db.scalars(select(Permission).order_by(Permission.module, Permission.action)).all()


@router.get("/roles", response_model=list[RoleOut])
def list_roles(db: Session = Depends(get_db), _: User = Depends(require_permission("roles.view"))):
    return db.scalars(select(Role).order_by(Role.id)).all()


@router.post("/roles", response_model=RoleOut, status_code=201)
def create_role(data: RoleCreate, request: Request, db: Session = Depends(get_db),
                actor: User = Depends(require_permission("roles.create", unrestricted=True))):
    perms = _perms(db, data.permission_codes)
    if not actor.is_superuser and not {p.code for p in perms} <= user_permission_codes(db, actor):
        raise HTTPException(403, "You cannot put permissions you do not hold into a role")
    r = Role(code=data.code, name=data.name, description=data.description, is_system=False)
    r.permissions = perms
    flush_or_409(db, r)
    log_audit(db, user=actor, action="create", entity="roles", entity_id=r.id, after=_rsnap(r), request=request)
    db.commit()
    db.refresh(r)
    return r


@router.patch("/roles/{role_id}", response_model=RoleOut)
def update_role(role_id: int, data: RoleUpdate, request: Request, db: Session = Depends(get_db),
                actor: User = Depends(require_permission("roles.update", unrestricted=True))):
    r = db.get(Role, role_id)
    if r is None:
        raise HTTPException(404, "Role not found")
    changes = data.model_dump(exclude_unset=True)
    codes = changes.pop("permission_codes", None)
    if codes is not None and r.code == "admin":
        raise HTTPException(400, "The admin role always holds every permission")
    if not actor.is_superuser:
        mine = user_permission_codes(db, actor)
        if not set(r.permission_codes) <= mine:
            raise HTTPException(403, "You cannot edit a role that holds permissions you do not have")
    new_perms = _perms(db, codes) if codes is not None else None
    if new_perms is not None and not actor.is_superuser and not {p.code for p in new_perms} <= mine:
        raise HTTPException(403, "You cannot put permissions you do not hold into a role")
    # قفل الباب على النفس: لو الدور ده هو اللي بيدّي اللي بيعمل التعديل صلاحية إدارة المستخدمين،
    # منسيبوش يشيلها من نفسه — وإلا يقفل على نفسه البرنامج ومش هيلاقي حد يرجّعه.
    if new_perms is not None and not actor.is_superuser:
        my_role_ids = {a.role_id for a in (actor.role_assignments or [])}
        if role_id in my_role_ids:
            keep = {p.code for p in new_perms}
            after = set()
            for a in (actor.role_assignments or []):
                role = db.get(Role, a.role_id)
                if role is None:
                    continue
                after |= (keep if role.id == role_id else set(role.permission_codes))
            lost = {"users.view", "users.update", "roles.update", "roles.create"} - after
            if lost:
                raise HTTPException(400, "التعديل ده هيقفل عليك إدارة المستخدمين والصلاحيات — "
                                         "سيب لنفسك صلاحية إدارة المستخدمين أو عدّل من حساب مدير عام")
    before = _rsnap(r)
    for k, v in changes.items():
        setattr(r, k, v)
    if new_perms is not None:
        r.permissions = new_perms
    flush_or_409(db, r)
    log_audit(db, user=actor, action="update", entity="roles", entity_id=r.id,
              before=before, after=_rsnap(r), request=request)
    db.commit()
    db.refresh(r)
    return r
