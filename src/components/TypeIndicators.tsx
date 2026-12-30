"use client";
/* أرقام النوع المفعّل على الرئيسية: كل رقم من الحركات الحقيقية (حالة العربية، وحدة الإلكترونيات
   وضمانها، طاولة المطعم، مخزون المقاسات). النوع اللي مفيش له بيانات بعد مش بيظهر بكارت فاضي. */
import Link from "next/link";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { num } from "@/lib/format";
import { useAsync } from "@/components/ui";

type Card = { key: string; ar: string; en: string; value: number; href: string };

export default function TypeIndicators() {
  const { t } = useApp();
  const q = useAsync<{ cards: Card[] }>(() => api("reports/type-indicators"), []);
  // كارت رقمه صفر مالوش معنى على الرئيسية: كان بياخد صف كامل من كروت ٠ ويوحّش الصفحة
  const cards = (q.data?.cards ?? []).filter((c) => Number(c.value) > 0);
  if (!cards.length) return null;
  return (
    /* auto-fit: كارت واحد أو اتنين بيملوا العرض بدل ما يبقوا مربع صغير في نص الصف */
    <section data-type-indicators className="grid gap-2" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))" }}>
      {cards.map((c) => (
        <Link key={c.key} href={c.href} data-type-card={c.key}
          className="rounded-2xl border border-line bg-panel px-3 py-2 transition hover:-translate-y-0.5 hover:border-accent">
          <span className="block truncate text-[11px] font-bold text-mute">{t(c.ar, c.en)}</span>
          <span className="num block text-[20px] font-black leading-tight">{num(c.value)}</span>
        </Link>
      ))}
    </section>
  );
}
