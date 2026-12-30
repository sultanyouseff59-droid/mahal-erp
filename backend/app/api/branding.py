"""Public branding for the login page and print footer: display name and the developer credit. No other company data is exposed.
The developer name is one editable setting (Settings > About), admin only."""
import json
from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.manual_accounting import _admin
from app.core.database import get_db
from app.models import AppSetting, Company, User
from app.services.audit import log_audit

router = APIRouter(tags=["branding"])
DEV_KEY, DEV_DEFAULT = "developer_name", "Mahmoud Hagag"


class BrandingOut(BaseModel):
    name: str
    developer: str = DEV_DEFAULT
    glass_alpha: int = 82      # شفافية الزجاج ٠..١٠٠ (١٠٠ = شفاف تمامًا)
    glass_blur: int = 8        # قوة تمويه الخلفية ٠..٢٤
    glass_sheen: int = 55      # شدة اللمعة على الزجاج ٠..١٠٠
    bg_opacity: int = 100      # شفافية صورة الخلفية نفسها ٠..١٠٠
    bg_dim: int = 100          # تعتيم الخلفية ٠..١٠٠ (١٠٠ = تعتيم الصورة الافتراضي)
    glass_quality: str = "real"  # real = بلور حقيقي، fast = بلور أخف للأجهزة الضعيفة
    logo: str = ""          # data URL من تصميم الفاتورة، عشان شاشة الدخول والهيدر ياخدوا نفس اللوجو
    tagline: str = ""       # وصف/شعار المعرض تحت الاسم — اختياري، وفاضي = ما يطبعش
    background: str = ""    # صورة خلفية البرنامج اللي اختارها صاحب المعرض — فاضي = الصورة الافتراضية


class AboutIn(BaseModel):
    developer: str = Field(min_length=1, max_length=80)


TAGLINE_KEY = "shop_tagline"
BG_KEY = "app_background"      # صورة الخلفية (data URL) — الافتراضية جوه البرنامج
BG_MAX = 4_000_000             # ٤ ميجا كفاية لصورة 1920×1080 بعد الضغط


def _tagline(db: Session) -> str:
    row = db.get(AppSetting, TAGLINE_KEY)
    return (row.value or "").strip() if row else ""


def _developer(db: Session) -> str:
    row = db.get(AppSetting, DEV_KEY)
    return (row.value.strip() if row and row.value and row.value.strip() else DEV_DEFAULT)


def _background(db: Session) -> str:
    row = db.get(AppSetting, BG_KEY)
    value = (row.value or "").strip() if row else ""
    if value.startswith("data:image/") or value.startswith("preset:"):
        return value
    return ""


def _logo(db: Session) -> str:
    row = db.get(AppSetting, INV_KEY)
    try:
        d = json.loads(row.value) if row and row.value else {}
    except ValueError:
        return ""
    logo = d.get("logo") if isinstance(d, dict) else ""
    return logo if isinstance(logo, str) else ""


@router.get("/branding", response_model=BrandingOut)
def get_branding(db: Session = Depends(get_db)):
    c = db.scalar(select(Company).order_by(Company.id))
    return BrandingOut(name=((c.display_name or c.name) if c else "Mahal"), developer=_developer(db),
                       logo=_logo(db), tagline=_tagline(db), background=_background(db),
                       glass_alpha=_glass_alpha(db), glass_blur=_glass_blur(db),
                       glass_sheen=_glass_sheen(db), bg_opacity=_bg_opacity(db),
                       bg_dim=_bg_dim(db), glass_quality=_glass_quality(db))


class CompanyNameIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    tagline: str | None = Field(default=None, max_length=60)   # اختياري: وصف قصير تحت الاسم


GLASS_ALPHA_KEY, GLASS_BLUR_KEY = "glass_alpha", "glass_blur"
GLASS_SHEEN_KEY, BG_OPACITY_KEY, BG_DIM_KEY, GLASS_QUALITY_KEY = "glass_sheen", "bg_opacity", "bg_dim", "glass_quality"


def _int_setting(db: Session, key: str, default: int, lo: int, hi: int) -> int:
    row = db.get(AppSetting, key)
    try:
        v = int(float((row.value or "").strip())) if row and row.value else default
    except Exception:
        v = default
    return max(lo, min(hi, v))


def _glass_alpha(db: Session) -> int:
    return _int_setting(db, GLASS_ALPHA_KEY, 82, 0, 100)


def _glass_blur(db: Session) -> int:
    return _int_setting(db, GLASS_BLUR_KEY, 8, 0, 24)


def _glass_sheen(db: Session) -> int:
    return _int_setting(db, GLASS_SHEEN_KEY, 55, 0, 100)


def _bg_opacity(db: Session) -> int:
    return _int_setting(db, BG_OPACITY_KEY, 100, 0, 100)


def _bg_dim(db: Session) -> int:
    return _int_setting(db, BG_DIM_KEY, 100, 0, 100)


def _glass_quality(db: Session) -> str:
    row = db.get(AppSetting, GLASS_QUALITY_KEY)
    v = (row.value or "").strip() if row else ""
    return v if v in ("real", "fast") else "real"


class GlassIn(BaseModel):
    glass_alpha: int = Field(ge=0, le=100)
    glass_blur: int = Field(ge=0, le=24)
    glass_sheen: int = Field(default=55, ge=0, le=100)
    bg_opacity: int = Field(default=100, ge=0, le=100)
    bg_dim: int = Field(default=100, ge=0, le=100)
    glass_quality: str = "real"


@router.get("/settings/glass")
def get_glass(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {"glass_alpha": _glass_alpha(db), "glass_blur": _glass_blur(db),
            "glass_sheen": _glass_sheen(db), "bg_opacity": _bg_opacity(db),
            "bg_dim": _bg_dim(db), "glass_quality": _glass_quality(db)}


@router.put("/settings/glass")
def put_glass(payload: GlassIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """شفافية الزجاج وقوة تمويه الخلفية — إعداد المظهر اللي صاحب المعرض بيتحكم فيه بنفسه."""
    quality = payload.glass_quality if payload.glass_quality in ("real", "fast") else "real"
    for key, val in ((GLASS_ALPHA_KEY, payload.glass_alpha), (GLASS_BLUR_KEY, payload.glass_blur),
                     (GLASS_SHEEN_KEY, payload.glass_sheen), (BG_OPACITY_KEY, payload.bg_opacity),
                     (BG_DIM_KEY, payload.bg_dim), (GLASS_QUALITY_KEY, quality)):
        row = db.get(AppSetting, key)
        if row is None:
            db.add(AppSetting(key=key, value=str(val)))
        else:
            row.value = str(val)
    log_audit(db, user=user, action="update", entity="settings", entity_id="glass",
              after={"glass_alpha": payload.glass_alpha, "glass_blur": payload.glass_blur})
    db.commit()
    return {"glass_alpha": payload.glass_alpha, "glass_blur": payload.glass_blur}


@router.put("/settings/company-name", response_model=BrandingOut)
def put_company_name(body: CompanyNameIn, db: Session = Depends(get_db), user: User = Depends(_admin)):
    """اسم المعرض اللي بيظهر في الفواتير والعقد والهيدر وشاشة الدخول. بيتغير في أي وقت."""
    v = " ".join(body.name.split())
    if not v:
        raise HTTPException(422, "الاسم فاضي")
    c = db.scalar(select(Company).order_by(Company.id))
    if c is None:
        raise HTTPException(404, "مفيش شركة")
    before = c.display_name or c.name
    c.display_name = v
    if body.tagline is not None:
        tag = " ".join(body.tagline.split())[:60]
        row = db.get(AppSetting, TAGLINE_KEY)
        if row is None:
            db.add(AppSetting(key=TAGLINE_KEY, value=tag))
        else:
            row.value = tag
    log_audit(db, user=user, action="update", entity="companies", entity_id=str(c.id),
              before={"name": before}, after={"name": v, "tagline": body.tagline})
    db.commit()
    return get_branding(db)


@router.put("/settings/about", response_model=BrandingOut)
def put_about(body: AboutIn, db: Session = Depends(get_db), user: User = Depends(_admin)):
    v = " ".join(body.developer.split())
    if not v:
        raise HTTPException(422, "Name is empty")
    row = db.get(AppSetting, DEV_KEY)
    if row is None:
        db.add(AppSetting(key=DEV_KEY, value=v))
    else:
        row.value = v
    log_audit(db, user=user, action="update", entity="app_settings", entity_id=DEV_KEY, after={"developer": v})
    db.commit()
    return get_branding(db)


INV_KEY = "invoice_design"


class DesignIn(BaseModel):
    design: dict[str, Any]


@router.get("/settings/invoice-design")
def get_invoice_design(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.get(AppSetting, INV_KEY)
    try:
        return {"design": json.loads(row.value) if row and row.value else {}}
    except ValueError:
        return {"design": {}}


@router.put("/settings/invoice-design")
def put_invoice_design(body: DesignIn, db: Session = Depends(get_db), user: User = Depends(_admin)):
    raw = json.dumps(body.design, ensure_ascii=False)
    if len(raw) > 600_000:
        raise HTTPException(413, "Invoice design is too large (logo too big)")
    row = db.get(AppSetting, INV_KEY)
    if row is None:
        db.add(AppSetting(key=INV_KEY, value=raw))
    else:
        row.value = raw
    log_audit(db, user=user, action="update", entity="app_settings", entity_id=INV_KEY, after={"keys": sorted(body.design.keys())})
    db.commit()
    return {"design": body.design}


VIP_KEY = "vip_customers"


def load_vips(db: Session) -> dict[str, float]:
    row = db.get(AppSetting, VIP_KEY)
    try:
        d = json.loads(row.value) if row and row.value else {}
        return {str(k): float(v) for k, v in d.items()} if isinstance(d, dict) else {}
    except (ValueError, TypeError):
        return {}


class VipIn(BaseModel):
    vips: dict[str, float]


@router.get("/settings/vip")
def get_vip(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {"vips": load_vips(db)}


@router.put("/settings/vip")
def put_vip(body: VipIn, db: Session = Depends(get_db), user: User = Depends(_admin)):
    clean: dict[str, float] = {}
    for k, v in body.vips.items():
        if not str(k).isdigit() or v < 0 or v > 100:
            raise HTTPException(422, "VIP discount must be between 0 and 100")
        clean[str(k)] = round(float(v), 2)
    raw = json.dumps(clean)
    row = db.get(AppSetting, VIP_KEY)
    if row is None:
        db.add(AppSetting(key=VIP_KEY, value=raw))
    else:
        row.value = raw
    log_audit(db, user=user, action="update", entity="app_settings", entity_id=VIP_KEY, after={"count": len(clean)})
    db.commit()
    return {"vips": clean}


class BackgroundIn(BaseModel):
    image: str = Field(min_length=1)


@router.put("/settings/background", response_model=BrandingOut)
def put_background(body: BackgroundIn, db: Session = Depends(get_db), user: User = Depends(_admin)):
    """صورة خلفية البرنامج: صورة من جهازه بتتحول data URL وبتتخزن مع الإعدادات.

    بتفضل بعد إعادة التشغيل وعلى كل شاشة، وفاضي (DELETE) بيرجّع الصورة الافتراضية اللي جوه البرنامج.
    """
    image = (body.image or "").strip()
    if image.startswith("preset:"):
        # صورة من الجاليري اللي جوه البرنامج
        if image[7:] not in {f"bg{i}" for i in range(1, 9)}:
            raise HTTPException(422, "صورة غير معروفة")
        row = db.get(AppSetting, BG_KEY)
        if row is None:
            db.add(AppSetting(key=BG_KEY, value=image))
        else:
            row.value = image
        log_audit(db, user=user, action="update", entity="app_settings", entity_id=BG_KEY,
                  after={"background": image})
        db.commit()
        return get_branding(db)
    if not image.startswith("data:image/"):
        raise HTTPException(422, "لازم تكون صورة (JPG أو PNG أو WebP)")
    if len(image) > BG_MAX:
        raise HTTPException(413, "الصورة كبيرة — اختار صورة أصغر من ٣ ميجا")
    row = db.get(AppSetting, BG_KEY)
    if row is None:
        db.add(AppSetting(key=BG_KEY, value=image))
    else:
        row.value = image
    log_audit(db, user=user, action="update", entity="app_settings", entity_id=BG_KEY,
              after={"background_bytes": len(image)})
    db.commit()
    return get_branding(db)


@router.delete("/settings/background", response_model=BrandingOut)
def delete_background(db: Session = Depends(get_db), user: User = Depends(_admin)):
    """يرجّع صورة الخلفية الافتراضية اللي جوه البرنامج."""
    row = db.get(AppSetting, BG_KEY)
    if row is not None:
        row.value = ""
        log_audit(db, user=user, action="update", entity="app_settings", entity_id=BG_KEY,
                  after={"background": "default"})
        db.commit()
    return get_branding(db)
