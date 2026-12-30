import { redirect } from "next/navigation";

// «أدوات المعرض» القديمة اتفرّقت على الشاشات: الورق والعقود في ملف العربية، وسجل الحركة
// وتثبيت الفوايد في تقرير المعرض، والجرد والاستيراد بقوا شاشات لوحدهم في القايمة.
export default function CarsToolsGone() {
  redirect("/cars");
}
