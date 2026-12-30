"""طبقة إعداد النشاط (Industry Configuration).

مصدر واحد للحقيقة: قايمة الأنشطة المعتمدة، وتعريف حقول كل نشاط، وكروت الرئيسية، والمصطلحات.
الشاشة مابتخمنش ومابتقراش الإعداد من أكتر من مكان — بتاخد حزمة واحدة من هنا.

القواعد:
* النشاط من قايمة معتمدة. مفيش نص حر (قرار المالك ٢١ ديسمبر ٢٠٢٦).
* الحقل اللي ليه عمود قديم في جدول الأصناف بيتكتب في الاتنين (العمود + جدول القيم) لحد ما
  الترحيل يخلص — ده اللي بيخلي القراءة القديمة شغالة.
* إقفال وحدة أو تغيير نوع مابيحذفش صف واحد.
"""
from __future__ import annotations

import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.module_registry import catalog, get_module, profile_nav
from app.models import AppSetting
from app.services import home_cards
from app.services.modules import is_enabled, library

TYPE_KEY = "business_type"
SEEN_KEY = "business_type_seen"

# نوع الحقل: text | number | bool | date | choice
# column: اسم العمود القديم في products لو الحقل موجود هناك (كتابة مزدوجة مؤقتة)


def _f(key: str, ar: str, en: str, kind: str = "text", *, column: str | None = None,
       options: list[str] | None = None, labels: dict[str, str] | None = None,
       required: bool = False, sort: int = 0, section: str = "item") -> dict:
    """labels: التسمية العربية للقيمة المخزّنة. العرض عربي والتخزين زي ما هو (available/reserved…)."""
    return {"key": key, "label_ar": ar, "label_en": en, "type": kind, "column": column,
            "options": options or [], "labels": labels or {}, "required": required,
            "section": section, "sort": sort}


INDUSTRY_FIELDS: dict[str, list[dict]] = {
    "general": [],
    "clothing": [
        _f("season", "الموسم", "Season", "text", column="season", sort=10),
        _f("fabric", "الخامة", "Fabric", sort=20),
        _f("department", "القسم", "Department", sort=30),
    ],
    "cars": [
        # رقم الشاسيه هو هوية العربية: عربية من غيره مالهاش معنى، فالحقل إجباري.
        _f("chassis_no", "رقم الشاسيه", "Chassis no", required=True, sort=10),
        _f("engine_no", "رقم الموتور", "Engine no", sort=20),
        _f("model_year", "سنة الموديل", "Model year", "number", sort=30),
        _f("odometer_km", "العداد (كم)", "Odometer km", "number", sort=40),
        # الحقول دي كانت بلوك مكتوب بالإيد في فورم الصنف؛ بقت من التعريف زي أي حقل نشاط.
        # قيم status هي اللي شاشة العربيات بتعدّها (available/reserved/sold/service)، وأي قيمة
        # تانية مسموحة بس التقارير بتعدّ المعروفة وتجمع الباقي.
        _f("plate_no", "رقم اللوحة", "Plate no", sort=50),
        _f("inspection_due", "الفحص القادم", "Inspection due", "date", sort=60),
        _f("status", "حالة العربية", "Car status", "choice", sort=70,
           options=["available", "reserved", "sold", "service"],
           labels={"available": "متاحة", "reserved": "محجوزة", "sold": "مباعة", "service": "في الصيانة"}),
        _f("notes", "ملاحظات", "Notes", sort=80),
    ],
    "electronics": [
        _f("serial_no", "السيريال", "Serial no", sort=10),
        _f("warranty_months", "الضمان (شهور)", "Warranty (months)", "number", sort=20),
        _f("model_no", "الموديل", "Model", sort=30),
    ],
    "mobiles": [
        _f("imei", "IMEI", "IMEI", "text", column="imei", sort=10),
        _f("device_condition", "جديد ولا مستعمل", "Condition", "choice", column="device_condition",
           options=["جديد", "مستعمل"], sort=20),
        _f("battery_health", "حالة البطارية", "Battery health", "text", column="battery_health", sort=30),
        _f("storage_gb", "السعة (جيجا)", "Storage (GB)", "number", sort=40),
    ],
    "appliances": [
        _f("installation", "يحتاج تركيب", "Needs installation", "bool", column="installation", sort=10),
        _f("parts_warranty_months", "ضمان القطع (شهور)", "Parts warranty (months)", "number",
           column="parts_warranty_months", sort=20),
    ],
    "homegoods": [
        _f("simple_size", "المقاس", "Size", "text", column="simple_size", sort=10),
        _f("material", "الخامة", "Material", "text", column="material", sort=20),
    ],
    "restaurants": [
        _f("kitchen_note", "ملاحظة المطبخ", "Kitchen note", sort=10),
        _f("recipe_units", "مكونات الطبق", "Recipe units", sort=20),
    ],
    "furniture": [
        _f("material", "الخامة", "Material", "text", column="material", required=True, sort=10),
        _f("finish", "التشطيب", "Finish", "text", column="finish", sort=20),
        _f("delivery_days", "مدة التسليم (يوم)", "Delivery (days)", "number", sort=30),
    ],
}

# كروت الرئيسية: مفتاح، عنوان، وجهة. من غير أرقام في المرحلة دي — الأرقام بتيجي من تقارير
# النشاط لما تتبني، وممنوع نعرض رقم من مصدر مش متحقق منه.
INDUSTRY_CARDS: dict[str, list[dict]] = {
    "general": [],
    # كروت الملابس: الأرقام من فواتير البيع المرحّلة، دفتر المخزون (مقاس/لون)، ودفتر اليومية.
    "clothing": [
        {"key": "sales_today", "label_ar": "مبيعات اليوم", "label_en": "Today's sales", "href": "/sales",
         "kind": "stat", "icon": "cart", "span": 3, "accent": True, "source": "clothing.sales_today"},
        {"key": "profit_today", "label_ar": "ربح إجمالي اليوم", "label_en": "Gross profit today", "href": "/reports",
         "kind": "stat", "icon": "coin", "span": 3, "source": "clothing.profit_today"},
        {"key": "pieces_today", "label_ar": "قطع مباعة", "label_en": "Pieces sold", "href": "/sales",
         "kind": "stat", "icon": "box", "span": 3, "source": "clothing.pieces_today"},
        {"key": "shortcuts", "label_ar": "اختصارات", "label_en": "Shortcuts", "href": "/sales",
         "kind": "shortcuts", "icon": "swap", "span": 3, "rows": 2,
         "items": [{"label": "نقطة بيع", "icon": "cart", "href": "/sales"},
                   {"label": "مرتجع / استبدال", "icon": "swap", "href": "/returns"},
                   {"label": "جرد بالماسح", "icon": "stock", "href": "/stocktake"},
                   {"label": "إضافة صنف", "icon": "box", "href": "/products"}]},
        {"key": "low_stock", "label_ar": "أصناف قرب تخلص", "label_en": "Items running low", "href": "/inventory",
         "kind": "list", "icon": "alert", "span": 5, "source": "clothing.low_stock"},
        {"key": "recent_invoices", "label_ar": "آخر الفواتير", "label_en": "Recent invoices", "href": "/invoices",
         "kind": "list", "icon": "doc", "span": 4, "source": "clothing.recent_invoices"},
        {"key": "best_movers", "label_ar": "الأكثر مبيعاً — لون / مقاس", "label_en": "Best movers — colour / size",
         "href": "/sales-report", "kind": "bars", "icon": "chart", "span": 4, "source": "clothing.best_movers"},
        {"key": "missing_sizes", "label_ar": "مقاسات ناقصة", "label_en": "Missing sizes", "href": "/clothing",
         "kind": "chips", "icon": "stock", "span": 5, "source": "clothing.missing_sizes"},
    ],
    # كروت معرض السيارات: حالة العربية، الحجز، الفحص، الرخص، رأس المال، وربح كل عربية.
    "cars": [
        {"key": "cars_available", "label_ar": "عربيات متاحة", "label_en": "Cars available", "href": "/cars",
         "kind": "stat", "icon": "car", "span": 3, "accent": True, "source": "cars.available"},
        {"key": "cars_reserved", "label_ar": "محجوزة", "label_en": "Reserved", "href": "/cars",
         "kind": "stat", "icon": "clip", "span": 3, "source": "cars.reserved"},
        {"key": "cars_sold", "label_ar": "مباعة", "label_en": "Sold", "href": "/cars",
         "kind": "stat", "icon": "truck", "span": 3, "source": "cars.sold"},
        {"key": "shortcuts", "label_ar": "اختصارات", "label_en": "Shortcuts", "href": "/cars",
         "kind": "shortcuts", "icon": "swap", "span": 3, "rows": 2,
         "items": [{"label": "إضافة عربية", "icon": "car", "href": "/cars"},
                   {"label": "حجز بعربون", "icon": "clip", "href": "/cars"},
                   {"label": "جرد عربيات", "icon": "stock", "href": "/cars"},
                   {"label": "تسجيل فحص", "icon": "gear", "href": "/cars"}]},
        {"key": "inspection_due", "label_ar": "عربيات مستحقة الفحص", "label_en": "Inspection due", "href": "/cars",
         "kind": "list", "icon": "clip", "span": 5, "source": "cars.inspection_due"},
        {"key": "profit_per_car", "label_ar": "ربح كل عربية", "label_en": "Profit per car", "href": "/cars",
         "kind": "list", "icon": "coin", "span": 4, "source": "cars.profit_per_car"},
        {"key": "documents_expiring", "label_ar": "رخص وتأمين قرب تنتهي", "label_en": "Licences & insurance expiring",
         "href": "/cars", "kind": "chips", "icon": "doc", "span": 5, "source": "cars.documents_expiring"},
        {"key": "capital", "label_ar": "رأس المال المحبوس في المعرض", "label_en": "Capital tied up", "href": "/cars",
         "kind": "money", "icon": "wallet", "span": 4, "source": "cars.capital"},
        {"key": "in_workshop", "label_ar": "عربيات في الترميم", "label_en": "In the workshop", "href": "/cars",
         "kind": "stat", "icon": "gear", "span": 3, "source": "cars.in_workshop"},
    ],
    "electronics": [
        {"key": "units", "label_ar": "الأجهزة بالسيريال", "label_en": "Serial units", "href": "/electronics"},
        {"key": "warranty", "label_ar": "الضمانات", "label_en": "Warranties", "href": "/electronics"},
    ],
    "mobiles": [
        {"key": "units", "label_ar": "الأجهزة", "label_en": "Devices", "href": "/electronics"},
        {"key": "imei", "label_ar": "أجهزة بالـIMEI", "label_en": "IMEI devices", "href": "/products"},
    ],
    "appliances": [
        {"key": "install", "label_ar": "أجهزة للتركيب", "label_en": "To install", "href": "/products"},
        {"key": "warranty", "label_ar": "ضمان القطع", "label_en": "Parts warranty", "href": "/products"},
    ],
    "homegoods": [
        {"key": "items", "label_ar": "الأصناف", "label_en": "Items", "href": "/products"},
    ],
    "restaurants": [
        {"key": "tables", "label_ar": "الطاولات", "label_en": "Tables", "href": "/restaurants"},
        {"key": "recipes", "label_ar": "مكونات الأطباق", "label_en": "Recipes", "href": "/restaurants"},
    ],
    "furniture": [
        {"key": "items", "label_ar": "الأثاث", "label_en": "Furniture", "href": "/furniture"},
        {"key": "delivery", "label_ar": "مدد التسليم", "label_en": "Delivery times", "href": "/furniture"},
    ],
}

TERMS: dict[str, dict[str, tuple[str, str]]] = {
    "general": {},
    "cars": {"item": ("عربية", "Car"), "sale": ("عقد بيع", "Sale contract")},
    "mobiles": {"item": ("جهاز", "Device")},
    "electronics": {"item": ("جهاز", "Device")},
    "clothing": {"item": ("قطعة", "Piece")},
    "furniture": {"item": ("قطعة", "Piece")},
    "restaurants": {"item": ("طبق", "Dish"), "sale": ("طلب", "Order")},
    "appliances": {"item": ("جهاز", "Device")},
    "homegoods": {"item": ("صنف", "Item")},
}


def allowed_keys() -> list[str]:
    """الأنشطة المعتمدة: «عام» + كل وحدة في المكتبة."""
    return ["general"] + [m["key"] for m in catalog()]


def current_type(db: Session) -> str:
    row = db.get(AppSetting, TYPE_KEY)
    key = (row.value or "").strip() if row else ""
    # «عام» المتسجل معناها إن محدش اختار نشاط فعلاً، فمش بتمنع نشاط البناء إنه يشتغل.
    if key and key != "general" and get_module(key) is not None:
        return key
    # نشاط البناء (activity.txt جنب البرنامج): البرنامج بيتسلّم بنشاطه من أول تشغيل.
    from app.core.config import settings
    build_key = (getattr(settings, "activity", "") or "").strip()
    if build_key and build_key != "general" and get_module(build_key) is not None:
        return build_key
    if key == "general":
        return "general"
    # تنصيب قديم: النوع هو أول وحدة مفعّلة
    enabled = [r["key"] for r in library(db) if r.get("enabled")]
    return enabled[0] if enabled else "general"


def industries() -> list[dict]:
    out = [{"key": "general", "name_ar": "تجزئة عام", "name_en": "General retail",
            "line_ar": "أي نشاط: أصناف وأسعار ومخزون من غير حقول زيادة.", "available": True}]
    for m in catalog():
        out.append({"key": m["key"], "name_ar": m["name_ar"], "name_en": m["name_en"],
                    "line_ar": m.get("description_ar", ""), "available": m.get("available", True)})
    return out


def field_defs(key: str) -> list[dict]:
    return sorted(INDUSTRY_FIELDS.get(key, []), key=lambda f: f["sort"])


# نوع النشاط بيتحدد مرة واحدة وقت أول تشغيل. التغيير بعده مش من جوه البرنامج — من أداة
# الإعداد اللي جنب البرنامج (tools/تغيير-نوع-النشاط.cmd) وبتستخدم نفس الدالة دي.
ONCE_ONLY = ("نوع النشاط بيتحدد عند تسجيل الدخول، ومفيش تغيير ليه من جوه البرنامج.")


def type_chosen(db: Session) -> bool:
    """هل في نوع نشاط متسجل فعلاً؟ العلامة «تم الرد» لوحدها مش دليل — تنصيب قديم ممكن تكون
    العلامة متسجلة والنوع فاضي، وساعتها الشاشة لازم تتفرض تاني."""
    row = db.get(AppSetting, TYPE_KEY)
    key = (row.value or "").strip() if row else ""
    return bool(key) and is_allowed(key)


def can_change_type(db: Session, user) -> bool:
    """تغيير النوع صلاحية إدارية. اللي مش معاه الصلاحية ما يتفرضش عليه شاشة يعملها."""
    if user is None:
        return False
    try:
        from app.services.access import has_permission
        return bool(getattr(user, "is_superuser", False)) or has_permission(db, user, "modules.update")
    except Exception:
        return bool(getattr(user, "is_superuser", False))


# أول تشغيل بعد التحديث: شاشة النشاط تظهر مرة واحدة كمان لو النوع متسجل من قبل،
# عشان صاحب المحل يشوف واجهة نشاطه. العلامة بتتحط في الترحيل 0066 وبتتشال بعد الاختيار.
REPICK_KEY = "activity_repick"
REPICK_BACKUP_KEY = "activity_repick_backup"


# طريق الرجوع من برّه البرنامج: وجود الملف ده (جنب البرنامج أو في فولدر البيانات) بيرجّع
# شاشة اختيار النشاط. الاختيار بيمسح الملف لوحده — مفيش أي زر جوه الشاشات.
RESET_FILE = "اعادة-اختيار-النشاط.txt"


def reset_file_paths() -> list[str]:
    out: list[str] = []
    try:
        from app.api.admin_reset import _db_dir
        d = _db_dir()
        if d:
            out.append(os.path.join(d, RESET_FILE))
    except Exception:
        pass
    app_dir = os.environ.get("MAM_APP_DIR")
    if app_dir:
        out.append(os.path.join(app_dir, RESET_FILE))
    return out


def reset_requested() -> bool:
    return any(os.path.isfile(p) for p in reset_file_paths())


def clear_reset_file() -> None:
    for p in reset_file_paths():
        try:
            if os.path.isfile(p):
                os.remove(p)
        except OSError:
            pass


def repick_pending(db: Session) -> bool:
    row = db.get(AppSetting, REPICK_KEY)
    flag = bool(row and (row.value or "").strip() == "1")
    return flag or reset_requested()


def backup_before_repick(db: Session) -> str | None:
    """نسخة كاملة (كل الجداول) قبل ما شاشة النشاط تظهر — مرة واحدة بس.

    مفيش حذف ولا تصفير: النسخة بتتكتب في فولدر النسخ الاحتياطي، والبيانات بتفضل مكانها.
    """
    stamp = "initial"
    for p in reset_file_paths():
        if os.path.isfile(p):
            stamp = "reset:%d" % int(os.path.getmtime(p))
            break
    row = db.get(AppSetting, REPICK_BACKUP_KEY)
    if row is not None and (row.value or "") == stamp:
        return None
    from app.api.admin_reset import write_backup
    path = write_backup(db, "before-activity")
    if row is None:
        db.add(AppSetting(key=REPICK_BACKUP_KEY, value=stamp))
    else:
        row.value = stamp
    db.commit()
    return path


def ensure_first_run_basics(db: Session) -> bool:
    """تنصيب نضيف لازم يبقى صالح للاستخدام من أول دخول: مخزن مفعّل، وأول مستخدم مدير.

    شاشة الرئيسية كانت بتقول «مفيش مخزن مفعّل في الشركة» والمستخدم بيظهر «عامل» — لأن
    التهيئة الأولية ما كانتش بتكمل (مخزن/دور). الدالة دي بتكمّل الناقص بس، ومابتلمسش
    أي تنصيب فيه الاتنين — مفيش حذف ومفيش تعديل على بيانات موجودة.
    """
    from app.models import Company, Role, User, UserRole, Warehouse

    changed = False
    # ١) مخزن مفعّل
    has_wh = db.scalar(select(Warehouse.id).where(Warehouse.is_active.is_(True)).limit(1))
    if has_wh is None:
        cid = db.scalar(select(Company.id).limit(1))
        if cid is not None:
            # ممكن يكون المخزن موجود ومقفول — نفتحه بدل ما نعمل واحد تاني بنفس الكود
            off = db.scalar(select(Warehouse).where(Warehouse.company_id == cid,
                                                   Warehouse.code == "WH-MAIN").limit(1))
            if off is not None:
                off.is_active = True
            else:
                db.add(Warehouse(company_id=cid, branch_id=None, code="WH-MAIN", name="المخزن الرئيسي",
                                 warehouse_type="main"))
            changed = True
    # ٢) أول مستخدم: مدير النظام
    users = db.scalars(select(User).order_by(User.id)).all()
    if len(users) == 1:
        u = users[0]
        admin_role = db.scalar(select(Role).where(Role.code == "admin"))
        if admin_role is not None:
            has_role = db.scalar(select(UserRole.id).where(UserRole.user_id == u.id).limit(1))
            if has_role is None:
                db.add(UserRole(user_id=u.id, role_id=admin_role.id))
                changed = True
        if not u.is_superuser:
            u.is_superuser = True
            changed = True
    return changed


def ensure_build_activity(db: Session, user=None) -> bool:
    """نشاط البناء (activity.txt) لازم يبقى مفعّل فعليًا، مش اسم بيتقرا وخلاص.

    تنصيب نضيف = قاعدة فاضية + activity.txt بيقول cars، ومفيش صف في company_modules.
    قبل كده الشاشات كانت بتقول «الوحدة مقفولة» لأن الاسم بيتقرا من الإعداد ومحدش فعّل الوحدة.
    الدالة بتشتغل مرة واحدة بس (لما النوع لسه ما اتسجلش)، وما بتلمسش تنصيب فيه اختيار مسجّل —
    حتى لو صاحبه قافل الوحدة بنفسه.
    """
    from app.core.config import settings
    from app.services.audit import log_audit
    from app.services.modules import is_enabled, set_enabled

    key = (getattr(settings, "activity", "") or "").strip()
    if not key or key == "general" or get_module(key) is None:
        return False
    row = db.get(AppSetting, TYPE_KEY)
    if row is not None and (row.value or "").strip():
        return False                      # في اختيار مسجّل — ما نلمسوش
    if not is_enabled(db, key):
        set_enabled(db, key, True, user)
    # الاختيار اتعمل فعلاً: علامة «أعد الاختيار» وملف إعادة الاختيار بيتشالوا،
    # وإلا seen تفضل false والشاشة تلف على نفسها للأبد على تنصيب نضيف.
    try:
        clear_reset_file()
    except Exception:
        pass
    for k, v in ((TYPE_KEY, key), (SEEN_KEY, "1"), (REPICK_KEY, "0")):
        r = db.get(AppSetting, k)
        if r is None:
            db.add(AppSetting(key=k, value=v))
        else:
            r.value = v
    log_audit(db, user=user, action="update", entity="industry", entity_id=None,
              before={"type": ""}, after={"type": key, "reason": "build activity"})
    return True


def must_choose(db: Session, user) -> bool:
    """مفيش شاشة نشاط جوه البرنامج خلاص: الاختيار بقى على شاشة الدخول قبل ما الجلسة تبدأ.
    الدالة سايبينها (بترجع False) عشان أي كود قديم بينده عليها ما يتكسرش."""
    return False


def bundle(db: Session, tz: int = 0, user=None) -> dict:
    """حزمة الإعداد اللي الشاشة بتقراها مرة واحدة عند الدخول.

    tz فرق توقيت المتصفح بالدقايق (زي /reports/dashboard) عشان «النهاردة» تبقى بنفس اليوم
    اللي الكاشير شايفه، مش يوم السيرفر.
    """
    tz = max(-840, min(840, int(tz or 0)))
    key = current_type(db)
    entry = get_module(key) or {}
    enabled = [r["key"] for r in library(db) if r.get("enabled")]
    return {
        "type": key,
        "name_ar": entry.get("name_ar", "عام"),
        "name_en": entry.get("name_en", "General"),
        "frontend": entry.get("frontend"),
        "modules": enabled,
        "fields": field_defs(key),
        # الإعداد بيقول الكارت إيه، وhome_cards بيحط أرقامه من القاعدة
        "cards": home_cards.build(db, INDUSTRY_CARDS.get(key, []), tz),
        "nav": profile_nav(key),
        "terms": {k: {"ar": v[0], "en": v[1]} for k, v in TERMS.get(key, {}).items()},
        # الشاشة دي بقت شاشة «نوع النشاط» الدائمة: بتفتح من أول تشغيل (التطبيق بيحوّل لها لو
        # النوع فاضي) وبتفتح تاني في أي وقت من «تغيير نوع النشاط» في القايمة. عشان كده seen
        # هنا false دايمًا — لو رجعت true الشاشة كانت بتقفل نفسها وترجع الرئيسية فورًا، فما كانش
        # فيه مدخل لتغيير النوع بعد الاختيار الأول.
        # التحويل الإجباري بقى مسؤولية /modules/business-type وحدها، وما بيتفرضش على اللي مش
        # معاه صلاحية modules.update.
        "seen": type_chosen(db) and not repick_pending(db),   # شاشة النشاط لسه مطلوبة؟ لأ
        "chosen": type_chosen(db),                            # اختار بنفسه؟ (مش الافتراضي)
    }


def is_allowed(key: str) -> bool:
    return key == "general" or get_module(key) is not None


# ---------------------------------------------------------------- اختيار النشاط في مكان واحد
# المشكلة (٢٣ ديسمبر ٢٠٢٦): شاشة إدارة الوحدات كانت بتفعّل الوحدة في جدول company_modules بس،
# والنوع business_type — اللي منه كروت الرئيسية وحقول الصنف والمصطلحات والقوايم — بيفضل زي ما هو.
# فالوحدة تتفعّل، ويبان سطر واحد في القايمة، والسيستم نفسه ما بيتغيّرش. الاتنين بقوا من هنا.
def _module_accounts(db: Session, key: str) -> None:
    from app.core.module_registry import MODULE_ACCOUNTS
    from app.models import Account, Company
    company_id = db.scalar(select(Company.id).limit(1))
    if company_id is None:
        return
    have = {a.code for a in db.scalars(select(Account).where(Account.company_id == company_id)).all()}
    for code, ar, en, typ in MODULE_ACCOUNTS.get(key, []):
        if code in have:
            continue
        db.add(Account(company_id=company_id, code=code, name_ar=ar, name_en=en, type=typ,
                       is_system=False, is_cash_like=False,
                       normal_side="credit" if typ in ("liability", "equity", "revenue") else "debit"))


def _apply_profile(db: Session, key: str, user) -> None:
    """نسخة النشاط المنشورة بتتطبق هنا. أي فشل مابيمنعش اختيار النوع — بيتسجل ويستمر."""
    try:
        from app.models import ActivityProfile, Company, ProfileVersion
        from app.services.profiles import apply_profile, seed_profiles
        seed_profiles(db)
        prof = db.scalar(select(ActivityProfile).where(ActivityProfile.key == key))
        if prof is None or not prof.current_version_id:
            return
        ver = db.get(ProfileVersion, prof.current_version_id)
        if ver is None or ver.status != "published":
            return
        company_id = db.scalar(select(Company.id).limit(1))
        apply_profile(db, company_id, ver.id, mode="apply", user_id=user.id if user else None)
    except Exception:
        db.rollback()


def choose_type(db: Session, key: str, user=None, request=None) -> str:
    """يختار نوع النشاط: يفعّل وحدته، يظبط حساباته، يطبق نسخته المنشورة، ويسجّل الاختيار.

    نفس الدالة بتستخدمها شاشة أول تشغيل و«إدارة الوحدات» — الاختيار من أي مكان بيغيّر السيستم
    كله (الرئيسية، الحقول، المصطلحات، القوايم)، مش سطر في القايمة بس. مابيحذفش ولا بيعدّل صف
    بيانات واحد، و«عام» بيقفل الوحدات من غير ما يمسح حاجة.
    """
    from app.services.audit import log_audit
    from app.services.modules import set_enabled

    if key != "general" and get_module(key) is None:
        from fastapi import HTTPException
        raise HTTPException(400, "النوع ده مش في قايمة الأنشطة المعتمدة")
    before = current_type(db)
    if key == "general":
        for row in library(db):
            if row.get("enabled"):
                set_enabled(db, row["key"], False, user)
    else:
        set_enabled(db, key, True, user)
        _module_accounts(db, key)
        _apply_profile(db, key, user)
    clear_reset_file()          # الاختيار بيمسح ملف إعادة الاختيار لوحده
    for k, v in ((TYPE_KEY, key), (SEEN_KEY, "1"), (REPICK_KEY, "0")):
        row = db.get(AppSetting, k)
        if row is None:
            db.add(AppSetting(key=k, value=v))
        else:
            row.value = v
    log_audit(db, user=user, action="update", entity="industry", entity_id=None,
              before={"type": before}, after={"type": key}, request=request)
    return before
