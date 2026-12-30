"""The module catalog: what a company can switch on, in one place.

The catalog is the single source of truth for the library screen, the navigation and the
server-side guard. A module is listed here only when it ships a real screen and real routes —
nothing appears in the library that does nothing.

`core` modules are never switchable: sales, purchases, inventory, accounting, treasury,
customers/suppliers, expenses, employees, reports, branches/warehouses, barcode/printing,
users/permissions and settings stay available to every activity.
"""

from __future__ import annotations

CORE_KEYS = (
    "core.sales", "core.purchases", "core.inventory", "core.accounting", "core.treasury",
    "core.parties", "core.expenses", "core.hr", "core.reports", "core.org",
    "core.barcode", "core.users", "core.settings",
)

# key -> catalog entry. `routes` are the API prefixes the module owns: when the module is off,
# these prefixes are refused on the server, not only hidden in the UI.
MODULES: dict[str, dict] = {
    "clothing": {
        "name_ar": "الملابس والأحذية",
        "name_en": "Clothing & shoes",
        "description_ar": "مقاسات وألوان ومواسم، ومخزون مفصّل لكل مقاس ولون، من غير ما تلمس شاشات البيع أو المخزون.",
        "icon": "shirt",
        "sort": 10,
        "functions_ar": [
            "مصفوفة المقاسات والألوان لكل صنف",
            "مخزون كل مقاس ولون على حدة",
            "الموسم على الصنف (صيفي/شتوي/طول السنة)",
            "تنبيه المقاسات اللي قربت تخلص",
        ],
        "routes": ("/clothing",),
        "frontend": "/clothing",
        "available": True,
    },
    "cars": {
        "name_ar": "معارض السيارات",
        "name_en": "Car showroom",
        "description_ar": "بيانات العربية (شاسيه، موتور، سنة، عداد، لوحة، فحص) فوق الصنف العادي، من غير أي نظام بيع أو مخزون تاني.",
        "icon": "car",
        "sort": 20,
        "functions_ar": [
            "رقم الشاسيه والموتور لكل عربية",
            "سنة الموديل والعداد واللون",
            "حالة العربية (متاحة/محجوزة/متباعة/في الخدمة)",
            "تاريخ الفحص القادم لكل عربية",
        ],
        "routes": ("/cars",),
        "frontend": "/cars",
        "available": True,
    },
    "electronics": {
        "name_ar": "الإلكترونيات",
        "name_en": "Electronics",
        "description_ar": "سيريال لكل جهاز، وضمان بتاريخ انتهاء، وسجل صيانة — والبيع والمخزون بيفضلوا في الأساس.",
        "icon": "plug",
        "sort": 30,
        "functions_ar": [
            "رقم سيريال لكل قطعة على حدة",
            "مدة الضمان وتاريخ انتهائه لكل جهاز",
            "سجل صيانة: العطل والإجراء والتكلفة",
            "قايمة الأجهزة اللي ضمانها قرب يخلص",
        ],
        "routes": ("/electronics",),
        "frontend": "/electronics",
        "available": True,
    },
    "restaurants": {
        "name_ar": "المطاعم والكافيهات",
        "name_en": "Restaurants & cafés",
        "description_ar": "طاولات وطلبات ومكونات الأطباق — والطلب نفسه فاتورة بيع عادية من الكاشير، مش نظام بيع تاني.",
        "icon": "cup",
        "sort": 40,
        "functions_ar": [
            "طاولات بمناطق وعدد كراسي وحالة",
            "طلب مفتوح على كل طاولة مربوط بفاتورة الكاشير",
            "مكونات كل طبق (ريسيبي) بالكمية",
            "إغلاق الطلب وتحرير الطاولة",
        ],
        "routes": ("/restaurants",),
        "frontend": "/restaurants",
        "available": True,
    },
    "mobiles": {
        "name_ar": "موبايلات",
        "name_en": "Mobiles",
        "description_ar": "على أساس الإلكترونيات: IMEI، جديد/مستعمل، وحالة البطارية — من غير شاشة زيادة.",
        "icon": "plug",
        "sort": 35,
        "functions_ar": ["IMEI لكل جهاز", "جديد/مستعمل", "حالة البطارية"],
        # الموبايلات بتتدار من شاشة الإلكترونيات نفسها (سيريال/IMEI وضمان)، فالموديول بيفتح عليها
        "routes": (),
        "frontend": "/electronics",
        "available": True,
    },
    "appliances": {
        "name_ar": "أجهزة كهربائية",
        "name_en": "Electrical appliances",
        "description_ar": "على أساس الإلكترونيات: تركيب، وضمان منفصل للكومبروسور والقطع.",
        "icon": "plug",
        "sort": 36,
        "functions_ar": ["تركيب", "ضمان الكومبروسور/القطع"],
        "routes": (),
        "frontend": "/electronics",
        "available": True,
    },
    "homegoods": {
        "name_ar": "أدوات منزلية",
        "name_en": "Home goods",
        "description_ar": "ماركة ولون ومقاس بسيط على الصنف — من غير سيريال ولا ضمان.",
        "icon": "box",
        "sort": 37,
        "functions_ar": ["ماركة", "لون", "مقاس بسيط"],
        "routes": (),
        "frontend": "/products",
        "available": True,
    },
    "furniture": {
        "name_ar": "الأثاث",
        "name_en": "Furniture",
        "description_ar": "خامة وتشطيب، تفصيل بمدة تسليم، وتوصيل وتركيب — على نفس الصنف اللي بيتباع في الكاشير.",
        "icon": "chair",
        "sort": 50,
        "functions_ar": [
            "الخامة والتشطيب لكل قطعة",
            "تفصيل حسب الطلب مع مدة التسليم بالأيام",
            "توصيل وتركيب وعنوان التسليم",
            "المتاح من كل قطعة من المخزون",
        ],
        "routes": ("/furniture",),
        "frontend": "/furniture",
        "available": True,
    },
}


def catalog() -> list[dict]:
    """Everything the library can show, in display order."""
    rows = []
    for key, m in sorted(MODULES.items(), key=lambda kv: kv[1].get("sort", 100)):
        rows.append({"key": key, **{k: v for k, v in m.items() if k != "sort"}, "sort": m.get("sort", 100)})
    return rows


def get_module(key: str) -> dict | None:
    return MODULES.get(key)


def route_owner(path: str) -> str | None:
    """Which module owns this API path, if any. Core paths return None (always allowed)."""
    for key, m in MODULES.items():
        for prefix in m.get("routes", ()):
            if path == prefix or path.startswith(prefix.rstrip("/") + "/"):
                return key
    return None


# Chart-of-accounts template per activity. Applied when the business type is chosen: only the
# accounts that are missing are added, so an account the owner renamed or moved is never touched.
MODULE_ACCOUNTS: dict[str, list[tuple[str, str, str, str]]] = {
    "cars": [
        ("1210", "أقساط مستحقة على العملاء", "Installments receivable", "asset"),
        ("1310", "عربيات في التجهيز", "Cars in preparation", "asset"),
        ("2200", "مقدمات حجز", "Reservation deposits", "liability"),
        ("2300", "عمولات مستحقة", "Commissions payable", "liability"),
        ("4300", "استبدال", "Trade-in", "revenue"),
        ("6600", "عمولات", "Commissions", "expense"),
    ],
    "clothing": [
        ("1310", "مخزون موسم سابق", "Previous season stock", "asset"),
        ("2300", "عمولات مستحقة", "Commissions payable", "liability"),
        ("6700", "تقادم مخزون", "Stock ageing", "expense"),
    ],
    "electronics": [
        ("1310", "قطع غيار", "Spare parts", "asset"),
        ("1220", "ذمم شركات التمويل", "Financiers receivable", "asset"),
        ("2300", "عمولات مستحقة", "Commissions payable", "liability"),
        ("4310", "تركيب وتوصيل", "Installation", "revenue"),
        ("4330", "عقود صيانة", "Service contracts", "revenue"),
        ("5030", "قطع غيار الصيانة", "Service parts", "expense"),
        ("6400", "مصروف ضمان", "Warranty expense", "expense"),
    ],
    "restaurants": [
        ("1310", "مكونات ومخزون مطبخ", "Kitchen stock", "asset"),
        ("4320", "خدمة وتوصيل", "Service and delivery", "revenue"),
        ("6400", "هالك وتالف", "Waste", "expense"),
    ],
    "furniture": [
        ("1310", "خامات تحت التشغيل", "Work in progress", "asset"),
        ("4340", "تفصيل حسب الطلب", "Made to order", "revenue"),
        ("6500", "ورشة وتشطيب", "Workshop", "expense"),
    ],
}

# What each activity adds to the sidebar. The entries point at real screens; nothing is listed
# here that does not open something that works.
# ------------------------------------------------------------------ تعريف شاشات النشاط
# كل نوع نشاط = قايمة أسماء شاشات من التعريف ده، بالترتيب اللي بيتعرض بيه.
# القاعدة: اللي بيختار نشاط مابيشوفش غير شاشات نشاطه + الرئيسية + الشاشات المشتركة.
# مفيش شروط متفرقة في الكود — أي نشاط جديد = سطر واحد في ACTIVITY_PROFILES.
SCREENS: dict[str, dict] = {
    "home":        {"href": "/", "ar": "الرئيسية", "en": "Home", "icon": "home", "perm": ""},
    "sales":       {"href": "/sales", "ar": "المبيعات", "en": "Sales", "icon": "cart", "perm": "sales.view"},
    "sales_tables": {"href": "/sales", "ar": "المبيعات (طاولات)", "en": "Sales (tables)", "icon": "cart", "perm": "sales.view"},
    "purchases":   {"href": "/purchases", "ar": "المشتريات والأصناف", "en": "Purchases & items", "icon": "truck", "perm": "purchases.view"},
    "products":    {"href": "/products", "ar": "المنتجات", "en": "Products", "icon": "box", "perm": "products.view"},
    "clothing":    {"href": "/clothing", "ar": "المنتجات (مقاسات وألوان)", "en": "Products (sizes & colours)", "icon": "box", "perm": "clothing.view"},
    "electronics": {"href": "/electronics", "ar": "الإلكترونيات (سيريال وضمان)", "en": "Electronics (serial & warranty)", "icon": "box", "perm": "electronics.view"},
    "furniture":   {"href": "/furniture", "ar": "الأثاث (خامات وتفصيل)", "en": "Furniture (materials & made to order)", "icon": "box", "perm": "furniture.view"},
    "restaurants": {"href": "/restaurants", "ar": "المطاعم (طاولات ومكونات)", "en": "Restaurants (tables & recipes)", "icon": "cup", "perm": "restaurants.view"},
    "inventory":   {"href": "/inventory", "ar": "المخزون", "en": "Stock & transfer", "icon": "stock", "perm": "inventory.view"},
    "stocktake":   {"href": "/stocktake", "ar": "الجرد", "en": "Stocktake", "icon": "scan", "perm": "inventory.view"},
    "treasury":    {"href": "/treasury", "ar": "الخزينة", "en": "Treasury", "icon": "wallet", "perm": "accounting.view"},
    "accounting":  {"href": "/accounting", "ar": "الحسابات", "en": "Accounting", "icon": "book", "perm": "accounting.view"},
    "journal":     {"href": "/journal", "ar": "القيود اليومية", "en": "Journal entries", "icon": "book", "perm": "accounting.view"},
    "invoices":    {"href": "/invoices", "ar": "الفواتير وإعادة الطباعة", "en": "Invoices & reprint", "icon": "doc", "perm": "sales.view"},
    "returns":     {"href": "/returns", "ar": "المرتجعات", "en": "Returns", "icon": "ret", "perm": "sales.view"},
    "exchange":    {"href": "/exchange", "ar": "استبدال", "en": "Exchange", "icon": "swap", "perm": "sales.view"},
    "people":      {"href": "/people", "ar": "العملاء والموردين", "en": "Customers & suppliers", "icon": "people", "perm": "customers.view"},
    # الموردين على شاشة لوحدها: الرصيد اللي علينا ليهم ومشترياتنا منهم ودفع في مكان واحد
    "suppliers":   {"href": "/suppliers", "ar": "الموردين", "en": "Suppliers", "icon": "people", "perm": "customers.view"},
    "credit":      {"href": "/credit", "ar": "الآجل (المديونيات)", "en": "Credit (receivables & payables)", "icon": "clock", "perm": "accounting.view"},
    "collect":     {"href": "/collect", "ar": "قبض", "en": "Collect payments", "icon": "wallet", "perm": "accounting.view"},
    "expenses":    {"href": "/expenses", "ar": "المصروفات", "en": "Expenses", "icon": "wallet", "perm": "accounting.view"},
    "reports":     {"href": "/reports", "ar": "التقارير", "en": "Reports", "icon": "chart", "perm": "reports.view"},
    "installments": {"href": "/installments", "ar": "التقسيط", "en": "Instalments", "icon": "clock", "perm": "cars.view"},
    # تقارير القيود: دفتر اليومية العام والأستاذ العام وميزان المراجعة — قراءة بس
    "ledger_reports": {"href": "/reports/ledger", "ar": "تقارير القيود", "en": "Ledger reports", "icon": "book", "perm": "accounting.view"},
    "reports_center": {"href": "/reports/center", "ar": "مركز التقارير", "en": "Reports center", "icon": "chart", "perm": "pnl.view"},
    "sales_report": {"href": "/sales-report", "ar": "تقرير الفواتير والأرباح", "en": "Sales & profit report", "icon": "chart", "perm": "pnl.view"},
    "shift":       {"href": "/shift", "ar": "إقفال الوردية", "en": "Close shift", "icon": "clock", "perm": "shift.view", "feature": "shift_close"},
    "phone":       {"href": "/phone", "ar": "سكانر الموبايل", "en": "Phone scanner", "icon": "phone", "perm": "phone.view"},
    "users":       {"href": "/users", "ar": "المستخدمون والصلاحيات", "en": "Users & permissions", "icon": "people", "perm": "users.view"},
    "settings":    {"href": "/settings", "ar": "الإعدادات", "en": "Settings", "icon": "gear", "perm": ""},
    # نوع النشاط: شاشة حقيقية بتفعّل الوحدة (كانت اتشالت والشاشة بقت سطر عرض بس)
    "activity":    {"href": "/welcome", "ar": "نوع النشاط", "en": "Business type", "icon": "gear", "perm": ""},
    # ---- شاشات معرض السيارات
    "cars":          {"href": "/cars", "ar": "السيارات (قايمة العربيات)", "en": "Cars (list)", "icon": "car", "perm": "cars.view"},
    "cars_purchase": {"href": "/cars/purchase", "ar": "شراء عربية", "en": "Buy a car", "icon": "truck", "perm": "cars.update"},
    "cars_batches":  {"href": "/cars/batches", "ar": "استلام دفعة", "en": "Batch intake", "icon": "truck", "perm": "cars.update"},
    "cars_sell":     {"href": "/cars/sell", "ar": "بيع عربية", "en": "Sell a car", "icon": "cart", "perm": "cars.update"},
    "cars_reserve":  {"href": "/cars/reserve", "ar": "حجز وعربون", "en": "Reservations & deposits", "icon": "clock", "perm": "cars.view"},
    "cars_tradein":  {"href": "/cars/tradein", "ar": "استبدال", "en": "Trade-in", "icon": "swap", "perm": "cars.view"},
    "cars_exchange": {"href": "/cars/exchanges", "ar": "صفقات الاستبدال", "en": "Exchange deals", "icon": "swap", "perm": "cars.view"},
    "cars_jobs":     {"href": "/cars/jobs", "ar": "فحص وأوامر شغل", "en": "Inspections & work orders", "icon": "clip", "perm": "cars.view"},
    "cars_report":   {"href": "/cars/report", "ar": "تقرير المعرض", "en": "Showroom report", "icon": "chart", "perm": "cars.view"},
    "cars_profit":   {"href": "/cars/profit", "ar": "تحليل ربح العربيات", "en": "Car profit analysis", "icon": "chart", "perm": "cars.view"},
    "cars_customers": {"href": "/cars/customers", "ar": "عملاء المعرض", "en": "Showroom customers", "icon": "people", "perm": "cars.view"},
    "cars_stocktake": {"href": "/cars/stocktake", "ar": "جرد العربيات", "en": "Vehicle stocktake", "icon": "scan", "perm": "cars.view"},
    "cars_import":   {"href": "/cars/import", "ar": "استيراد وتصدير Excel", "en": "Excel import & export", "icon": "doc", "perm": "cars.view"},
    "cars_quotes":   {"href": "/cars/quotes", "ar": "عروض الأسعار", "en": "Quotations", "icon": "doc", "perm": "cars.view"},
    "cars_brokers":  {"href": "/cars/brokers", "ar": "السماسرة", "en": "Brokers", "icon": "people", "perm": "cars.view"},
    "cars_commissions": {"href": "/cars/commissions", "ar": "عمولات السماسرة", "en": "Broker commissions", "icon": "wallet", "perm": "cars.view"},
    "cars_returns":  {"href": "/cars/returns", "ar": "رد الأموال والاسترجاع", "en": "Refunds & buybacks", "icon": "swap", "perm": "cars.view"},
    "cars_refunds":  {"href": "/cars/refunds", "ar": "طلبات رد الأموال", "en": "Refund requests", "icon": "swap", "perm": "cars.view"},
    "purchase_returns": {"href": "/purchases/returns", "ar": "مرتجعات المشتريات", "en": "Purchase returns", "icon": "ret", "perm": "purchases.view"},
}

# القوايم المعتمدة — بالترتيب، ومفيش شاشة من نشاط تاني جواها
ACTIVITY_PROFILES: dict[str, list[str]] = {
    "cars": ["home", "cars", "cars_purchase", "cars_batches", "cars_sell", "cars_quotes", "cars_brokers", "cars_commissions", "cars_returns", "cars_refunds", "purchase_returns", "purchases", "installments",
             "cars_reserve", "cars_tradein", "cars_jobs",
             "cars_report", "cars_profit", "cars_customers", "cars_stocktake", "cars_import", "ledger_reports", "activity",
             "treasury", "accounting", "journal", "invoices", "credit", "suppliers", "expenses", "reports", "reports_center", "users", "phone", "settings"],
    "clothing": ["home", "sales", "purchases", "purchase_returns", "clothing", "inventory", "stocktake", "treasury", "accounting", "journal", "invoices",
                 "returns", "exchange", "people", "suppliers", "credit", "installments", "collect", "expenses", "suppliers", "reports", "shift", "users", "phone", "settings"],
    "electronics": ["home", "sales", "purchases", "purchase_returns", "electronics", "inventory", "stocktake", "treasury", "accounting", "journal", "invoices",
                    "returns", "exchange", "people", "suppliers", "credit", "installments", "collect", "expenses", "reports", "shift", "users", "phone", "settings"],
    "mobiles": ["home", "sales", "purchases", "purchase_returns", "electronics", "inventory", "stocktake", "treasury", "accounting", "journal", "invoices",
                "returns", "exchange", "people", "suppliers", "credit", "installments", "collect", "expenses", "reports", "shift", "users", "phone", "settings"],
    "restaurants": ["home", "sales_tables", "restaurants", "inventory", "stocktake", "treasury", "accounting", "journal", "invoices",
                    "expenses", "reports", "shift", "users", "phone", "settings"],
    "furniture": ["home", "sales", "purchases", "purchase_returns", "furniture", "inventory", "stocktake", "treasury", "accounting", "journal", "invoices",
                  "returns", "people", "suppliers", "credit", "expenses", "reports", "users", "phone", "settings"],
    # معتمدة من صاحب المعرض: أجهزة كهربائية = قايمة الإلكترونيات بالظبط،
    # وأدوات منزلية = قايمة الملابس بس بشاشة «المنتجات» العادية (مفيش مقاسات ولا ألوان).
    "appliances": ["home", "sales", "purchases", "electronics", "inventory", "stocktake", "treasury", "accounting", "journal", "invoices",
                   "returns", "exchange", "people", "suppliers", "credit", "installments", "collect", "expenses", "reports", "shift", "users", "phone", "settings"],
    "homegoods": ["home", "sales", "purchases", "products", "inventory", "stocktake", "treasury", "accounting", "journal", "invoices",
                  "returns", "exchange", "people", "suppliers", "credit", "installments", "collect", "expenses", "reports", "shift", "users", "phone", "settings"],
}

# توافق قديم: الشاشات الخاصة بكل نشاط من غير الرئيسية (اللي لسه بيقرا MODULE_NAV)
MODULE_NAV: dict[str, list[dict]] = {
    k: [SCREENS[n] for n in names if n != "home"] for k, names in ACTIVITY_PROFILES.items()
}


def profile_nav(key: str) -> list[dict]:
    """قايمة القايمة الجانبية للنشاط: الشاشات المعتمدة بالترتيب، وبس.

    «عام» (أو أي نوع لسه ما لوش قايمة) بيرجّع فاضي، وساعتها القايمة كلها بتظهر زي الأول.
    """
    names = ACTIVITY_PROFILES.get(key or "", [])
    return [SCREENS[n] for n in names if n in SCREENS]
