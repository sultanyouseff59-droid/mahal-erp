"use client";
// صفحة المسار بقت غلاف رقيق: القايمة نفسها في components/ExchangeList
// عشان شاشة «استبدال» تعرضها جواها، ومفيش نسختين من نفس الكود.
import ExchangeList from "@/components/ExchangeList";

export default function ExchangesPage() {
  return <ExchangeList />;
}
