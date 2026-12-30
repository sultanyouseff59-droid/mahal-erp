"""واجهة إعداد النشاط: الحزمة، القايمة، تغيير النوع، وقيم الحقول المخصصة.

كل حاجة هنا على السيرفر: النوع من قايمة معتمدة، والقيم بتتحقق من تعريف الحقل قبل الحفظ.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.models import AppSetting, CustomFieldValue, Product, User
from app.services import home_cards, industry as ind
from app.services.audit import log_audit
from app.services.modules import library, set_enabled

# كروت فيها مبالغ: بطاقات المبيعات/الربح، وقوايم الفواتير والأكثر مبيعًا وربح العربية ورأس المال
# (صفوفها فيها مبالغ حتى لو الكارت نفسه مش kind=money).
MONEY_SOURCES = ("sales_today", "profit_today", "recent_invoices", "best_movers",
                 "profit_per_car", "capital", "top_movers")
MONEY_KEYS = ("amount", "revenue", "profit", "total", "price", "cost", "value_money")


def _hide_money(cards: list[dict]) -> list[dict]:
    """بيمسح أي مبلغ من كروت الرئيسية لغير المسموح له — العدد والكمية بيفضلوا."""
    out = []
    for card in cards:
        src = str(card.get("source") or "")
        if card.get("kind") == "money" or src.endswith(MONEY_SOURCES):
            out.append({**card, "data": {"value": None, "money": False}})
            continue
        data = card.get("data")
        if isinstance(data, dict):
            data = dict(data)
            money_card = any(src.endswith(m) for m in MONEY_SOURCES)
            for k in MONEY_KEYS:
                if k in data:
                    data[k] = None
            if money_card:
                # المبالغ بتتحول لشرطة (مش null) عشان الصفوف تفضل ظاهرة بعناوينها.
                if "value" in data:
                    data["value"] = "—"
                data["unit"] = None
                if "footer" in data:
                    data["footer"] = "—"
            rows = data.get("rows")
            if isinstance(rows, list):
                data["rows"] = [
                    ({**r, **{k: None for k in MONEY_KEYS if k in r},
                      **({"value": "—"} if money_card and "value" in r else {})}
                     if isinstance(r, dict) else r)
                    for r in rows]
            card = {**card, "data": data}
        out.append(card)
    return out


router = APIRouter(prefix="/industry", tags=["industry"])

# قراءة حزمة النشاط محتاجة لأي مستخدم مسجّل: شاشة البيع وفورم الصنف بيقروا منها.
# التعديل لسه على صلاحية الإعدادات.
VIEW = get_current_user
UPDATE = require_permission("modules.update", unrestricted=True)


@router.get("")
def get_config(tz: int = 0, db: Session = Depends(get_db), user: User = Depends(VIEW)):
    """حزمة الإعداد: النوع، الحقول، الكروت، القوايم، المصطلحات، الوحدات المفعّلة.

    tz = فرق توقيت المتصفح بالدقايق، زي /reports/dashboard، عشان أرقام «النهاردة» تبقى صح."""
    out = ind.bundle(db, tz, user)
    # المبالغ المالية مش بيانات عامة: كروت فيها مبلغ بترجع فاضية لغير المسموح له، زي
    # /reports/dashboard بالظبط. الكميات والعدد بتفضل زي ما هي.
    from app.services.access import has_permission
    # مفتاح الأرقام المالية واحد في البرنامج كله: financial_statements.view أو pnl.view.
    # reports.view مش مفتاح مبالغ — مدير المخزن عنده reports.view ومايشوفش الربح.
    if not (has_permission(db, user, "financial_statements.view")
            or has_permission(db, user, "pnl.view")):
        out["cards"] = _hide_money(out.get("cards") or [])
    return out


@router.get("/list")
def list_industries(user: User = Depends(VIEW)):
    """الأنشطة المعتمدة. مفيش نص حر — اللي مش في القايمة بيتعمل له طلب تعريف."""
    return {"industries": ind.industries(), "allowed": ind.allowed_keys()}


@router.post("")
def set_type(payload: dict, request: Request, db: Session = Depends(get_db),
             user: User = Depends(UPDATE)):
    """تغيير نوع النشاط: يفعّل وحدته، يطبق نسخته المنشورة، ويحفظ الاختيار.
    مابيحذفش ولا بيعدّل صف بيانات واحد. نفس المسار اللي شاشة إدارة الوحدات بتستخدمه."""
    key = str(payload.get("key") or "").strip()
    if not key:
        raise HTTPException(400, "النوع مطلوب")
    if ind.type_chosen(db) and not ind.repick_pending(db):
        raise HTTPException(409, ind.ONCE_ONLY)
    if not ind.is_allowed(key):
        raise HTTPException(400, "النوع ده مش في قايمة الأنشطة المعتمدة")
    previous = ind.choose_type(db, key, user, request)
    db.commit()
    return {"ok": True, "type": key, "previous": previous}


# ---------------------------------------------------------------- قيم الحقول المخصصة
ENTITY = "item"          # الصنف
ENTITY_TABLE = {"item": Product}


def _company_id(db: Session) -> int:
    from app.models import Company
    cid = db.scalar(select(Company.id).limit(1))
    if cid is None:
        raise HTTPException(400, "مفيش شركة")
    return cid


def _defs_by_key(db: Session) -> dict[str, dict]:
    return {f["key"]: f for f in ind.field_defs(ind.current_type(db))}


CAR_DETAIL_KEYS = ("chassis_no", "engine_no", "model_year", "odometer_km",
                   "plate_no", "inspection_due", "status", "notes")


def _sync_car_detail(db: Session, product_id: int, values: dict, defs: dict[str, dict]) -> None:
    """حقول نوع السيارات بتتكتب كمان في سجل العربية (car_details) — شاشة المعرض والحجوزات
    والكروت بتقرا منه. التعريف نفسه لسه في INDUSTRY_FIELDS بس، ومفيش حقل مكتوب في الشاشة."""
    from app.models import CarDetail
    row = db.scalar(select(CarDetail).where(CarDetail.product_id == product_id))
    for key in CAR_DETAIL_KEYS:
        if key not in values:
            continue
        defn = defs[key]
        text, num, boolean, day = _coerce(defn, values[key])
        val = num if defn["type"] == "number" else (day if defn["type"] == "date" else text)
        if val is not None and key == "model_year":
            val = int(val)
        elif val is not None and key == "odometer_km":
            val = float(val)
        if row is None:
            row = CarDetail(product_id=product_id)
            db.add(row)
        setattr(row, key, val)


def _coerce(defn: dict, raw):
    """يتحقق من القيمة حسب تعريف الحقل ويرجّع (value_text, value_number, value_bool, value_date)."""
    kind = defn["type"]
    label = defn["label_ar"]
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        if defn.get("required"):
            raise HTTPException(400, f"«{label}» مطلوب")
        return None, None, None, None
    if kind == "number":
        try:
            num = Decimal(str(raw).strip())
        except (InvalidOperation, ValueError):
            raise HTTPException(400, f"«{label}» لازم يكون رقم")
        return None, num, None, None
    if kind == "bool":
        val = raw if isinstance(raw, bool) else str(raw).strip().lower() in ("1", "true", "yes", "أيوة", "نعم")
        return None, None, val, None
    if kind == "date":
        try:
            d = datetime.fromisoformat(str(raw).strip()[:10]).date()
        except ValueError:
            raise HTTPException(400, f"«{label}» لازم يكون تاريخ")
        return None, None, None, d
    if kind == "choice" and defn.get("options"):
        val = str(raw).strip()
        if val not in defn["options"]:
            raise HTTPException(400, f"«{label}» لازم يكون من: {' / '.join(defn['options'])}")
        return val, None, None, None
    return str(raw).strip(), None, None, None


def _require_complete(db: Session, cid: int, entity: str, entity_id: int, defs: dict[str, dict]) -> None:
    """الحقول الإجبارية لازم تكون مليانة بعد الحفظ — وإلا الرسالة بتقول إيه الناقص بالعربي."""
    db.flush()
    rows = {r.field_key: r for r in db.scalars(select(CustomFieldValue).where(
        CustomFieldValue.company_id == cid, CustomFieldValue.entity == entity,
        CustomFieldValue.entity_id == entity_id)).all()}
    missing = []
    for key, defn in defs.items():
        if not defn.get("required"):
            continue
        row = rows.get(key)
        empty = (row is None or ((row.value_text or "").strip() == "" and row.value_number is None
                                 and row.value_bool is None and row.value_date is None))
        if empty:
            missing.append(defn["label_ar"])
    if missing:
        raise HTTPException(400, "لازم تكمل: " + " / ".join(missing))


def _check_entity(entity: str, entity_id: int, db: Session):
    model = ENTITY_TABLE.get(entity)
    if model is None:
        raise HTTPException(400, "النوع ده من الكيانات مش مدعوم")
    obj = db.get(model, entity_id)
    if obj is None:
        raise HTTPException(404, "الكيان مش موجود")
    return obj


@router.get("/values/{entity}/{entity_id}")
def get_values(entity: str, entity_id: int, db: Session = Depends(get_db),
               user: User = Depends(VIEW)):
    _check_entity(entity, entity_id, db)
    cid = _company_id(db)
    rows = db.scalars(select(CustomFieldValue).where(
        CustomFieldValue.company_id == cid, CustomFieldValue.entity == entity,
        CustomFieldValue.entity_id == entity_id)).all()
    out: dict[str, object] = {}
    for r in rows:
        if r.value_number is not None:
            out[r.field_key] = float(r.value_number)
        elif r.value_bool is not None:
            out[r.field_key] = r.value_bool
        elif r.value_date is not None:
            out[r.field_key] = r.value_date.isoformat()
        else:
            out[r.field_key] = r.value_text
    return {"entity": entity, "entity_id": entity_id, "values": out,
            "fields": list(_defs_by_key(db).keys())}


@router.put("/values/{entity}/{entity_id}")
def put_values(entity: str, entity_id: int, payload: dict, request: Request,
               db: Session = Depends(get_db), user: User = Depends(require_permission("products.update"))):
    """حفظ قيم الحقول المخصصة. القيمة بتتحقق من تعريف الحقل، والحقل اللي ليه عمود قديم
    بيتكتب في الاتنين (قراءة مزدوجة أثناء الترحيل)."""
    obj = _check_entity(entity, entity_id, db)
    defs = _defs_by_key(db)
    values = payload.get("values") or {}
    if not isinstance(values, dict):
        raise HTTPException(400, "values لازم تكون كائن")
    cid = _company_id(db)
    before: dict[str, object] = {}
    for key, raw in values.items():
        defn = defs.get(key)
        if defn is None:
            raise HTTPException(400, f"الحقل «{key}» مش من حقول نشاطك الحالي")
        text, num, boolean, day = _coerce(defn, raw)
        row = db.scalar(select(CustomFieldValue).where(
            CustomFieldValue.company_id == cid, CustomFieldValue.entity == entity,
            CustomFieldValue.entity_id == entity_id, CustomFieldValue.field_key == key))
        if row is None:
            row = CustomFieldValue(company_id=cid, entity=entity, entity_id=entity_id, field_key=key)
            db.add(row)
        before[key] = row.value_text if row.value_number is None else row.value_number
        row.value_text, row.value_number, row.value_bool, row.value_date = text, num, boolean, day
        col = defn.get("column")
        if col and hasattr(obj, col):
            setattr(obj, col, num if defn["type"] == "number" else (boolean if defn["type"] == "bool" else text))
    if entity == "item" and "chassis_no" in defs:
        _sync_car_detail(db, entity_id, values, defs)
    _require_complete(db, cid, entity, entity_id, defs)
    log_audit(db, user=user, action="update", entity=entity, entity_id=entity_id,
              before=before, after=values, request=request)
    db.commit()
    return {"ok": True, "entity": entity, "entity_id": entity_id, "saved": list(values.keys())}

class UnlockIn(BaseModel):
    password: str


@router.post("/unlock")
def unlock_money_cards(payload: UnlockIn, request: Request,
                       db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """فتح الكروت المالية بباسوورد الإدارة.

    التحقق هنا في السيرفر مش في الشاشة. الباسوورد = «كلمة سر الإدارة» من الإعدادات لو موجودة،
    وإلا باسوورد حساب المدير. كل فتح بيتسجل في سجل التدقيق: مين وامتى.
    """
    from app.core.security import verify_password_constant_time
    from app.models import Company
    secret = db.scalar(select(AppSetting).where(AppSetting.key == "admin_password_hash"))
    hashed = secret.value if secret and secret.value else None
    if not hashed:
        admin = db.scalar(select(User).where(User.is_superuser.is_(True), User.is_active.is_(True)))
        hashed = admin.hashed_password if admin else None
    if not hashed or not verify_password_constant_time(payload.password or "", hashed):
        log_audit(db, user=user, action="unlock_money_cards_denied", entity="industry",
                  entity_id=0, request=request)
        db.commit()
        raise HTTPException(403, "كلمة السر غلط")
    log_audit(db, user=user, action="unlock_money_cards", entity="industry", entity_id=0, request=request)
    db.commit()
    tz = int(request.query_params.get("tz") or 0)
    key = ind.current_type(db)
    cards = home_cards.build(db, ind.INDUSTRY_CARDS.get(key, []), tz)
    money = [c for c in cards if c.get("kind") == "money"
             or str(c.get("source") or "").endswith(MONEY_SOURCES)]
    return {"cards": {c["key"]: c.get("data") for c in money}}
