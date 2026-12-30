"""قايمة الشاشات كما هي في الواجهة اليوم — تُستخدم لبناء قوايم البروفايل بدون تغيير ظاهر."""

MENU_BASE = [
 {
  "href": "/",
  "ar": "الرئيسية",
  "en": "Home",
  "icon": "home",
  "perm": "",
  "module": ""
 },
 {
  "href": "/sales",
  "ar": "المبيعات",
  "en": "Sales",
  "icon": "cart",
  "perm": "sales.view",
  "module": ""
 },
 {
  "href": "/wallets",
  "ar": "محافظ فودافون كاش",
  "en": "Vodafone Cash wallets",
  "icon": "vodafone",
  "perm": "wallets.view",
  "module": ""
 },
 {
  "href": "/purchases",
  "ar": "المشتريات والأصناف",
  "en": "Purchases & items",
  "icon": "truck",
  "perm": "purchases.view",
  "module": ""
 },
 {
  "href": "/products",
  "ar": "المنتجات",
  "en": "Products",
  "icon": "box",
  "perm": "products.view",
  "module": ""
 },
 {
  "href": "/barcodes",
  "ar": "طباعة الباركود",
  "en": "Barcode printing",
  "icon": "doc",
  "perm": "products.view",
  "module": ""
 },
 {
  "href": "/inventory",
  "ar": "المخزون",
  "en": "Stock & transfer",
  "icon": "stock",
  "perm": "inventory.view",
  "module": ""
 },
 {
  "href": "/stocktake",
  "ar": "الجرد",
  "en": "Stocktake",
  "icon": "scan",
  "perm": "inventory.view",
  "module": ""
 },
 {
  "href": "/treasury",
  "ar": "الخزينة",
  "en": "Treasury",
  "icon": "wallet",
  "perm": "accounting.view",
  "module": ""
 },
 {
  "href": "/invoices",
  "ar": "الفواتير وإعادة الطباعة",
  "en": "Invoices & reprint",
  "icon": "doc",
  "perm": "sales.view",
  "module": ""
 },
 {
  "href": "/exchange",
  "ar": "استبدال",
  "en": "Exchange",
  "icon": "swap",
  "perm": "sales.view",
  "module": ""
 },
 {
  "href": "/returns",
  "ar": "المرتجعات",
  "en": "Returns",
  "icon": "ret",
  "perm": "sales.view",
  "module": ""
 },
 {
  "href": "/people",
  "ar": "العملاء والموردين",
  "en": "Customers & suppliers",
  "icon": "people",
  "perm": "customers.view",
  "module": ""
 },
 {
  "href": "/credit",
  "ar": "الآجل (المديونيات)",
  "en": "Credit (receivables & payables)",
  "icon": "clock",
  "perm": "accounting.view",
  "module": ""
 },
 {
  "href": "/collect",
  "ar": "قبض",
  "en": "Collect payments",
  "icon": "wallet",
  "perm": "accounting.view",
  "module": ""
 },
 {
  "href": "/adjust",
  "ar": "تسوية مخزن",
  "en": "Stock adjustment",
  "icon": "stock",
  "perm": "inventory.view",
  "module": ""
 },
 {
  "href": "/quote",
  "ar": "عرض أسعار",
  "en": "Price list & quotation",
  "icon": "doc",
  "perm": "products.view",
  "module": ""
 },
 {
  "href": "/expenses",
  "ar": "المصروفات",
  "en": "Expenses",
  "icon": "wallet",
  "perm": "accounting.view",
  "module": ""
 },
 {
  "href": "/reports",
  "ar": "التقارير",
  "en": "Reports",
  "icon": "chart",
  "perm": "reports.view",
  "module": ""
 },
 {
  "href": "/sales-report",
  "ar": "تقرير الفواتير والأرباح",
  "en": "Sales & profit report",
  "icon": "chart",
  "perm": "pnl.view",
  "module": ""
 },
 {
  "href": "/orders",
  "ar": "أوامر الشراء",
  "en": "Purchase orders",
  "icon": "clip",
  "perm": "purchases.view",
  "module": ""
 },
 {
  "href": "/shift",
  "ar": "إقفال الوردية",
  "en": "Close shift",
  "icon": "clock",
  "perm": "sales.view",
  "module": ""
 },
 {
  "href": "/accounting",
  "ar": "الحسابات",
  "en": "Accounting",
  "icon": "book",
  "perm": "accounting.view",
  "module": ""
 },
 {
  "href": "/assets",
  "ar": "الأصول",
  "en": "Assets",
  "icon": "gem",
  "perm": "accounting.view",
  "module": ""
 },
 {
  "href": "/hrx",
  "ar": "الحضور والمرتبات",
  "en": "Attendance & payroll",
  "icon": "id",
  "perm": "employees.view",
  "module": ""
 },
 {
  "href": "/import-export",
  "ar": "استيراد وتصدير Excel",
  "en": "Excel import/export",
  "icon": "doc",
  "perm": "",
  "module": ""
 },
 {
  "href": "/admin",
  "ar": "الإدارة",
  "en": "Administration",
  "icon": "people",
  "perm": "",
  "module": ""
 },
 {
  "href": "/hr",
  "ar": "الموارد البشرية",
  "en": "HR",
  "icon": "id",
  "perm": "employees.view",
  "module": ""
 },
 {
  "href": "/clothing",
  "ar": "الملابس (مقاسات وألوان)",
  "en": "Clothing (sizes & colours)",
  "icon": "box",
  "perm": "clothing.view",
  "module": "clothing"
 },
 {
  "href": "/cars",
  "ar": "السيارات (بيانات العربيات)",
  "en": "Cars (vehicle details)",
  "icon": "box",
  "perm": "cars.view",
  "module": "cars"
 },
 {
  "href": "/electronics",
  "ar": "الإلكترونيات (سيريال وضمان)",
  "en": "Electronics (serial & warranty)",
  "icon": "box",
  "perm": "electronics.view",
  "module": "electronics"
 },
 {
  "href": "/restaurants",
  "ar": "المطاعم (طاولات ومكونات)",
  "en": "Restaurants (tables & recipes)",
  "icon": "cup",
  "perm": "restaurants.view",
  "module": "restaurants"
 },
 {
  "href": "/furniture",
  "ar": "الأثاث (خامات وتفصيل)",
  "en": "Furniture (materials & made to order)",
  "icon": "box",
  "perm": "furniture.view",
  "module": "furniture"
 },
 {
  "href": "/phone",
  "ar": "الموبايل",
  "en": "Phone",
  "icon": "phone",
  "perm": "phone.view",
  "module": ""
 },
 {
  "href": "/settings",
  "ar": "الإعدادات",
  "en": "Settings",
  "icon": "gear",
  "perm": "",
  "module": ""
 }
]
