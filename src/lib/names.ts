/* اسم المستخدم في كل الشاشات عربي واحد: الحساب الافتراضي اللي بتيجي به الشجرة
   (full_name = «System Administrator»، username = «admin») كان بيظهر بثلاث أسماء مختلفة —
   «System Administrator» في اليومية، «مدير النظام» في الفواتير، «المدير» في الطباعة.
   الدالة دي هي المكان الوحيد اللي بيترجم الاسم، فكل الشاشات بتقول نفس الكلام. */
const NAMES_AR: Record<string, string> = {
  "system administrator": "مدير النظام",
  "system admin": "مدير النظام",
  "administrator": "مدير النظام",
  "admin": "مدير النظام",
  "superadmin": "مدير النظام",
  "super admin": "مدير النظام",
};
const ROLES_AR: Record<string, string> = {
  admin: "مدير النظام", superadmin: "مدير النظام", manager: "مدير", owner: "صاحب المحل",
  cashier: "كاشير", sales: "مبيعات", accountant: "محاسب", storekeeper: "أمين مخزن",
  viewer: "مشاهدة", purchasing: "مشتريات",
};
/** الاسم المعروض لأي مستخدم: عربي لو من الحسابات المعروفة، وإلا الاسم زي ما هو. */
export const personAr = (v?: string | null): string => {
  const raw = String(v ?? "").trim();
  if (!raw) return "";
  const k = raw.toLowerCase();
  return NAMES_AR[k] ?? ROLES_AR[k] ?? raw;
};
/** نفس الشيء للخلايا: فاضي = شرطة، مش سطر أبيض. */
export const personCell = (v?: string | null): string => personAr(v) || "—";
