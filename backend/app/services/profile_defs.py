"""The two profiles that ship in this phase, as data.

Clothing is published. Cars is a DRAFT version: its chart of accounts (trade-in, deposit,
commission) waits for the accountant's sign-off, so it can be applied for everything else but
never published as-is.
"""
from __future__ import annotations

# المفاتيح المقفولة — أي مفتاح خارجها يُرفض عند التطبيق
FEATURE_KEYS = {
    "pos_fast", "sales_contract", "shift_close", "returns_exchange", "offers",
    "installments", "trade_in", "commissions", "reservations", "delivery_install",
    "warranty", "service_tickets", "imei_capture", "serial_capture",
    "batches_expiry", "prescription",
    "landed_cost", "size_color_matrix", "season", "scale_weighing",
    "documents_expiry", "aging_alert",
}
PREFERENCE_KEYS = {"aging_days", "default_warehouse_visible", "receipt_footer"}
FIELD_TYPES = {"text", "number", "decimal", "date", "datetime", "select", "multiselect", "bool",
               "image", "barcode", "json"}
VISIBLE_IN = {"form", "list", "print", "filter"}
CARD_TYPES = {"count", "money", "list", "chart"}
COND_OPS = {"=", "!=", ">", ">=", "<", "<=", "in", "empty", "not_empty"}
METHODS = {"weighted_average", "specific_identification", "fifo", "fefo"}
REQUIRED_MAPPING_KEYS = ("sales_revenue", "sales_returns", "cogs", "inventory", "receivables",
                         "payables", "input_tax", "output_tax", "operating_expense")


def _features(on: list[str], off: list[str]) -> dict[str, bool]:
    out = {k: False for k in FEATURE_KEYS}
    for k in on:
        if k not in FEATURE_KEYS:
            raise KeyError(f"مفتاح علم غير معروف: {k}")
        out[k] = True
    for k in off:
        if k not in FEATURE_KEYS:
            raise KeyError(f"مفتاح علم غير معروف: {k}")
        out[k] = False
    return out


CLOTHING = {
    "key": "clothing",
    "name_ar": "متجر ملابس",
    "name_en": "Clothing store",
    "kind": "base",
    "version": 1,
    "status": "published",
    "features": _features(
        ["pos_fast", "size_color_matrix", "season", "offers", "returns_exchange"],
        ["installments", "warranty", "batches_expiry", "prescription", "trade_in", "landed_cost",
         "imei_capture", "serial_capture", "scale_weighing", "documents_expiry", "aging_alert",
         "reservations", "commissions", "delivery_install", "service_tickets", "sales_contract",
         "shift_close"]),
    "preferences": {"aging_days": 90},
    "terms": {
        "item": ("الصنف", "Item"), "items": ("الأصناف", "Items"),
        "sale": ("فاتورة بيع", "Sales invoice"), "sales": ("المبيعات", "Sales"),
        "customer": ("العميل", "Customer"), "return": ("استبدال أو مرتجع", "Exchange or return"),
        "price": ("السعر", "Price"), "variant": ("مقاس ولون", "Size and colour"),
    },
    "custom_fields": [
        {"entity": "item", "key": "department", "label_ar": "القسم", "label_en": "Department",
         "field_type": "select", "options": ["رجالي", "حريمي", "أطفالي"], "required": True,
         "visible_in": ["form", "list", "filter"], "sort": 10},
        {"entity": "item", "key": "season", "label_ar": "الموسم", "label_en": "Season",
         "field_type": "select", "options": ["صيفي", "شتوي", "طول السنة"], "required": False,
         "visible_in": ["form", "list", "filter"], "sort": 20},
        {"entity": "item", "key": "fabric", "label_ar": "الخامة", "label_en": "Fabric",
         "field_type": "text", "required": False, "visible_in": ["form"], "sort": 30},
    ],
    "menus": [],           # تُبنى من قايمة الشاشات الحالية عشان مفيش تغيير ظاهر
    "dashboards": [],
    "reports": [],
    "seed": {"categories": ["تيشيرت", "قميص", "بنطلون", "جاكيت", "فستان"],
             "return_reasons": ["مقاس غير مناسب", "عيب صناعة", "تغيير رأي"],
             "payment_methods": ["نقدي", "فودافون كاش", "بطاقة"]},
    "valuation": {"*": "weighted_average"},
    "coa": [],
}

CARS = {
    "key": "cars",
    "name_ar": "معرض سيارات",
    "name_en": "Car showroom",
    "kind": "base",
    "version": 1,
    "status": "published",   # اعتمدها صاحب العمل: القيمة العادلة، والتساوي في الفوايد، و4290/6390
    "features": _features(
        # shift_close مفعّل للمعرض بقرار الإدارة (٢٤ ديسمبر): المعرض بيتعامل كاش،
        # والكاشير مسؤول عن درج من الفتح للتقفيل.
        ["sales_contract", "installments", "trade_in", "commissions", "landed_cost",
         "documents_expiry", "aging_alert", "reservations", "shift_close"],
        ["pos_fast", "returns_exchange", "offers", "delivery_install", "warranty",
         "service_tickets", "imei_capture", "serial_capture", "batches_expiry", "prescription",
         "size_color_matrix", "season", "scale_weighing"]),
    "preferences": {"aging_days": 60},
    "terms": {
        "item": ("العربية", "Car"), "items": ("العربيات", "Cars"),
        "sale": ("عقد بيع", "Sales contract"), "sales": ("العقود", "Contracts"),
        "customer": ("المشتري", "Buyer"), "return": ("إلغاء عقد", "Contract cancellation"),
        "price": ("سعر البيع", "Selling price"), "variant": ("العربية", "Car"),
    },
    "custom_fields": [
        {"entity": "item", "key": "chassis_no", "label_ar": "رقم الشاسيه", "label_en": "Chassis no",
         "field_type": "text", "required": True, "visible_in": ["form", "list", "print", "filter"],
         "validation": {"unique_scope": "company"}, "sort": 10},
        {"entity": "item", "key": "engine_no", "label_ar": "رقم الموتور", "label_en": "Engine no",
         "field_type": "text", "required": True, "visible_in": ["form", "print"], "sort": 20},
        {"entity": "item", "key": "model_year", "label_ar": "سنة الموديل", "label_en": "Model year",
         "field_type": "number", "required": True, "validation": {"min": 1950, "max": 2100},
         "visible_in": ["form", "list", "filter"], "sort": 30},
        {"entity": "item", "key": "odometer_km", "label_ar": "العداد (كم)", "label_en": "Odometer km",
         "field_type": "number", "required": True, "visible_in": ["form", "list"], "sort": 40},
        {"entity": "item", "key": "car_condition", "label_ar": "حالة العربية", "label_en": "Condition",
         "field_type": "select", "options": ["جديدة", "مستعملة"], "required": True,
         "visible_in": ["form", "list", "filter"], "sort": 50},
        {"entity": "item", "key": "inspection_due", "label_ar": "الفحص القادم", "label_en": "Inspection due",
         "field_type": "date", "visible_in": ["form", "list"], "sort": 60,
         "source": "car_details.inspection_due"},
        {"entity": "contract", "key": "buyer_national_id", "label_ar": "الرقم القومي", "label_en": "National ID",
         "field_type": "text", "required": True, "validation": {"regex": "^[0-9]{14}$"},
         "visible_in": ["form", "print"], "sort": 10},
        {"entity": "contract", "key": "down_payment", "label_ar": "المقدم", "label_en": "Down payment",
         "field_type": "decimal", "required": True, "visible_in": ["form", "print"], "sort": 20},
        {"entity": "contract", "key": "installments_count", "label_ar": "عدد الأقساط", "label_en": "Installments",
         "field_type": "number", "visible_in": ["form", "print"], "sort": 30},
        {"entity": "contract", "key": "interest_rate", "label_ar": "نسبة الفايدة %", "label_en": "Interest %",
         "field_type": "decimal", "visible_in": ["form", "print"],
         "visible_if": {"field": "installments_count", "op": ">", "value": 0},
         "required_if": {"field": "installments_count", "op": ">", "value": 0}, "sort": 40},
        {"entity": "contract", "key": "trade_in_value", "label_ar": "قيمة الاستبدال", "label_en": "Trade-in value",
         "field_type": "decimal", "visible_in": ["form", "print"], "sort": 50},
        {"entity": "contract", "key": "broker_commission", "label_ar": "عمولة الوسيط", "label_en": "Broker commission",
         "field_type": "decimal", "visible_in": ["form", "print"], "sort": 60},
    ],
    "menus": [],
    "dashboards": [],
    "reports": [],
    "seed": {"categories": ["سيدان", "SUV", "هاتشباك", "بيك أب"],
             "return_reasons": ["إلغاء عقد", "عيب في العربية", "رفض التمويل"],
             "payment_methods": ["نقدي", "تحويل بنكي", "شيك"]},
    "valuation": {"*": "specific_identification"},
    # شجرة المعرض: مسودة لحد توقيع المحاسب (الاستبدال والعربون والعمولة)
    "coa": [
        {"code": "1210", "name_ar": "أقساط مستحقة على العملاء", "name_en": "Installments receivable", "type": "asset", "normal_side": "debit"},
        {"code": "1220", "name_ar": "شيكات تحت التحصيل", "name_en": "Cheques under collection", "type": "asset", "normal_side": "debit"},
        {"code": "1310", "name_ar": "عربيات في التجهيز", "name_en": "Cars in preparation", "type": "asset", "normal_side": "debit"},
        {"code": "1320", "name_ar": "عربيات مستعملة (استبدال)", "name_en": "Used cars (trade-in)", "type": "asset", "normal_side": "debit", "parent_code": "1300"},
        {"code": "2200", "name_ar": "مقدمات حجز", "name_en": "Reservation deposits", "type": "liability", "normal_side": "credit"},
        {"code": "2300", "name_ar": "عمولات مستحقة", "name_en": "Commissions payable", "type": "liability", "normal_side": "credit"},
        {"code": "4290", "name_ar": "فرق استبدال (ربح)", "name_en": "Trade-in gain", "type": "revenue", "normal_side": "credit"},
        {"code": "1215", "name_ar": "فوايد تقسيط غير مكتسبة", "name_en": "Unearned installment interest", "type": "asset", "normal_side": "credit"},
        {"code": "4900", "name_ar": "غرامات وإلغاءات", "name_en": "Penalties and cancellations", "type": "revenue", "normal_side": "credit"},
        {"code": "6390", "name_ar": "فرق استبدال (خسارة)", "name_en": "Trade-in loss", "type": "expense", "normal_side": "debit"},
        {"code": "6600", "name_ar": "عمولات", "name_en": "Commissions", "type": "expense", "normal_side": "debit"},
    ],
}

# v2 من بروفايل الملابس: نفس v1 بالحرف + إقفال الوردية مفعّل. v1 بيفضل زي ما هو في الكتالوج،
# فأي تنصيب قديم بيفضل على v1 لحد ما يطبّق v2 — مفيش تغيير صامت على بياناته.
_OFF_V2 = [k for k, v in CLOTHING["features"].items() if not v and k != "shift_close"]
_ON_V2 = [k for k, v in CLOTHING["features"].items() if v] + ["shift_close"]
CLOTHING_V2 = {**CLOTHING, "version": 2, "status": "published",
               "changelog_ar": "تشغيل إقفال الوردية (عهدة الكاشير والدرج والتوريد للخزينة)",
               "features": _features(_ON_V2, _OFF_V2)}

PROFILES = [CLOTHING, CLOTHING_V2, CARS]
