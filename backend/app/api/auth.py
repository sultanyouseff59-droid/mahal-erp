from datetime import timedelta

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.security import (create_access_token, hash_password, verify_password,
                               verify_password_constant_time)
from app.core.timeutil import as_aware, utcnow
from app.models import User
from app.schemas.auth import MeOut, PasswordChange, TokenOut, UserOut, UsernameChange
from app.services.access import user_permission_codes
from app.services.audit import log_audit

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), remember: bool = Form(False),
          activity: str = Form(""), db: Session = Depends(get_db)):
    ident = form.username.strip().lower()
    user = db.scalar(select(User).where(
        (func.lower(User.username) == ident) | (func.lower(User.email) == ident)))
    now = utcnow()

    if user is not None and user.locked_until is not None and as_aware(user.locked_until) > now:
        log_audit(db, user=None, username=ident[:50], action="login_blocked", entity="auth", request=request)
        db.commit()
        raise HTTPException(429, "Too many failed attempts. Try again later.")

    password_ok = verify_password_constant_time(form.password, user.hashed_password if user else None)
    if user is None or not password_ok or not user.is_active:
        if user is not None:
            user.failed_login_count = (user.failed_login_count or 0) + 1
            if user.failed_login_count >= settings.max_failed_logins:
                user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
                user.failed_login_count = 0
        log_audit(db, user=None, username=ident[:50], action="login_failed", entity="auth", request=request)
        db.commit()
        raise HTTPException(401, "Incorrect username or password")

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    # تنصيب نضيف: نشاط البناء (activity.txt) بيتفعّل مع أول دخول، فشاشات النشاط بتشتغل
    # من غير ما حد يلمس API. مابيلمسش أي تنصيب فيه اختيار مسجّل.
    try:
        from app.services.industry import ensure_build_activity, ensure_first_run_basics
        ensure_first_run_basics(db)          # مخزن مفعّل + أول مستخدم مدير (تنصيب نضيف)
        ensure_build_activity(db, user)      # نشاط البناء يتفعّل ويتسجل
    except Exception:
        pass
    # النشاط بيتختار على شاشة الدخول: بيتطبق هنا قبل ما الجلسة تبدأ، فالبرنامج بيفتح على نشاطه
    # من غير أي شاشة جوه البرنامج. القيمة اللي جاية لازم تكون من الأنشطة المعتمدة.
    want = (activity or "").strip()
    if want:
        try:
            from app.services import industry as ind
            if ind.is_allowed(want) and want != ind.current_type(db):
                ind.choose_type(db, want, user, request)
                log_audit(db, user=user, action="update", entity="industry",
                          after={"type": want, "via": "login"}, request=request)
        except Exception:
            db.rollback()   # اختيار النشاط مايفشّلش الدخول نفسه
    log_audit(db, user=user, action="login", entity="auth", entity_id=user.id, request=request)
    db.commit()
    return TokenOut(access_token=create_access_token(user.id, user.token_version, remember=remember))


@router.get("/activity")
def activity_options(db: Session = Depends(get_db)):
    """بتقراها شاشة الدخول قبل أي جلسة: نشاط البرنامج الحالي، والأنشطة المعتمدة اللي تتختار.
    مفيش أي بيانات محل هنا — أسماء الأنشطة بس."""
    from app.core.config import settings
    from app.services import industry as ind
    return {"current": ind.current_type(db), "build": (getattr(settings, "activity", "") or "").strip(),
            "options": ind.industries()}


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    data = UserOut.model_validate(user).model_dump()
    return MeOut(**data, permissions=sorted(user_permission_codes(db, user)))


@router.post("/change-password", response_model=TokenOut)
def change_password(data: PasswordChange, request: Request,
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Invalidates every previously issued token and returns a fresh one for this session."""
    if not verify_password(data.current_password, user.hashed_password):
        raise HTTPException(400, "Current password is incorrect")
    if data.current_password == data.new_password:
        raise HTTPException(400, "New password must differ from the current password")
    user.hashed_password = hash_password(data.new_password)
    user.token_version += 1
    log_audit(db, user=user, action="change_password", entity="users", entity_id=user.id, request=request)
    db.commit()
    return TokenOut(access_token=create_access_token(user.id, user.token_version))


@router.post("/change-username", response_model=UserOut)
def change_username(data: UsernameChange, request: Request,
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Own login name only. Needs the current password. Roles, data and password are untouched; the
    session stays valid (tokens carry the user id, not the name). The old name is kept in the audit log."""
    if not verify_password(data.current_password, user.hashed_password):
        raise HTTPException(400, "Current password is incorrect")
    new = data.new_username.lower()
    if new == user.username:
        raise HTTPException(400, "That is already your username")
    if db.scalar(select(User.id).where(User.username == new)) is not None:
        raise HTTPException(409, "That username is already taken")
    old = user.username
    user.username = new
    log_audit(db, user=user, action="change_username", entity="users", entity_id=user.id,
              before={"username": old}, after={"username": new}, request=request)
    db.commit()
    db.refresh(user)
    return user
