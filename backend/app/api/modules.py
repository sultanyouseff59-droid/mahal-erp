"""Module management («إدارة الوحدات والأنشطة التجارية»).

Switching a module on or off is a company-level setting: it needs company-wide
settings.update, and every change lands in the activity log.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.core.module_registry import get_module
from app.models import AppSetting, User
from app.services.modules import is_enabled, library, set_enabled

router = APIRouter(prefix="/modules", tags=["modules"])

VIEW = require_permission("modules.view")
UPDATE = require_permission("modules.update", unrestricted=True)


@router.get("")
def list_modules(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"modules": library(db)}


# ---------------------------------------------------------------- the first-login question
# «إيه نوع نشاطك؟» is asked once, on a brand-new install, right after the first sign-in. The answer
# is remembered here so an existing install (which already has modules switched on) never sees it.
TYPE_KEY = "business_type"


def _chosen(db: Session) -> str:
    row = db.get(AppSetting, TYPE_KEY)
    return (row.value or "") if row else ""


@router.get("/business-type")
def business_type(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """seen = النوع متحدد فعلاً، مش مجرد إن حد داس قبل كده.

    لو النوع فاضي، seen بترجع false فيفتح التطبيق شاشة «إيه نوع نشاطك؟» قبل أي شاشة تانية —
    من غير ما يمسح أي بيانات. ولو المستخدم مش من حقه يغيّر النوع، seen بترجع true عشان
    ما يتفرضش عليه شاشة ما يقدرش يكملها."""
    from app.services.industry import backup_before_repick, current_type, must_choose, repick_pending
    if repick_pending(db):
        try:
            backup_before_repick(db)   # نسخة كاملة قبل الشاشة، مرة واحدة، من غير أي حذف
        except Exception:
            pass                        # فشل النسخة ما يمنعش الشاشة، والخطأ بيتسجل في اللوج
    enabled = [row["key"] for row in library(db) if row.get("enabled")]
    # seen = في نوع مسجّل فعلاً. كانت true على طول، فتنصيب نضيف كان بيعدّي من غير ما يختار
    # نشاط، والوحدة تفضل مقفولة. دلوقتي الشاشة بتظهر لما النوع مش مسجّل.
    from app.services.industry import type_chosen
    return {"seen": bool(type_chosen(db)) and not repick_pending(db), "current": current_type(db),
            "enabled": enabled, "repick": repick_pending(db)}


@router.post("/business-type")
def set_business_type(payload: dict, user: User = Depends(UPDATE), db: Session = Depends(get_db)):
    """نفس اختيار النشاط اللي في شاشة أول تشغيل — مسار واحد للاتنين (services/industry.choose_type)."""
    from app.services.industry import ONCE_ONLY, choose_type, repick_pending, type_chosen
    key = str(payload.get("key") or "general").strip()
    if type_chosen(db) and not repick_pending(db):
        raise HTTPException(409, ONCE_ONLY)
    if key != "general" and get_module(key) is None:
        raise HTTPException(400, "النوع مش موجود")
    choose_type(db, key, user)
    db.commit()
    return {"ok": True, "key": key}


@router.get("/profile")
def profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """الوحدة المختارة وملفها: القايمة الجانبية، الكروت، والتقارير اللي بتخصها."""
    from app.core.module_registry import profile_nav
    from app.services.industry import current_type
    row = db.get(AppSetting, TYPE_KEY)
    key = (row.value if row and row.value else "") or current_type(db)
    enabled = [r["key"] for r in library(db) if r.get("enabled")]
    entry = get_module(key) if key else None
    nav = profile_nav(key)
    # نوع النشاط بيتحدد مرة واحدة وقت أول تشغيل. مفيش مدخل في القايمة لتغييره، والوحدات
    # ما بتتعدلش من جوه البرنامج — التغيير بقى من أداة الإعداد اللي برّه البرنامج.
    return {"type": key, "name_ar": (entry or {}).get("name_ar", ""), "name_en": (entry or {}).get("name_en", ""),
            "enabled": enabled,
            "nav": nav,
            "frontend": (entry or {}).get("frontend")}


@router.get("/{key}")
def module_detail(key: str, user: User = Depends(VIEW), db: Session = Depends(get_db)):
    row = next((m for m in library(db) if m["key"] == key), None)
    if row is None:
        raise HTTPException(404, "الوحدة مش موجودة")
    return row


@router.post("/{key}/enable")
def enable_module(key: str, user: User = Depends(UPDATE), db: Session = Depends(get_db)):
    """تفعيل وحدة من «إدارة الوحدات» = اختيار نشاط، مش مفتاح في جدول.

    قبل ٢٣ ديسمبر كان بيكتب company_modules بس، والنوع business_type ما بيتغيّرش — فالكارت يقول
    «مفعّلة» والسيستم يفضل زي ما هو (مفيش كروت، مفيش حقول، مفيش مصطلحات). بقى نفس مسار شاشة
    أول تشغيل: الوحدة تتفعّل والنوع يتغيّر معاها، من غير ما يمسح أي بيانات.
    """
    if get_module(key) is None:
        raise HTTPException(404, "الوحدة مش موجودة")
    from app.services.industry import choose_type
    choose_type(db, key, user)
    db.commit()
    return {"key": key, "enabled": True, "type": key}


@router.post("/{key}/disable")
def disable_module(key: str, user: User = Depends(UPDATE), db: Session = Depends(get_db)):
    """إيقاف الوحدة بيخفي شاشاتها بس. لو كانت هي النشاط الحالي، النوع يرجع «عام» —
    الوحدات التانية زي ما هي، ومفيش صف بيانات بيتمسح."""
    if get_module(key) is None:
        raise HTTPException(404, "الوحدة مش موجودة")
    from app.services.industry import TYPE_KEY, current_type
    set_enabled(db, key, False, user)
    if current_type(db) == key:
        row = db.get(AppSetting, TYPE_KEY)
        if row is None:
            db.add(AppSetting(key=TYPE_KEY, value="general"))
        else:
            row.value = "general"
    db.commit()
    return {"key": key, "enabled": False}


@router.get("/{key}/state")
def module_state(key: str, user: User = Depends(VIEW), db: Session = Depends(get_db)):
    return {"key": key, "enabled": is_enabled(db, key)}
