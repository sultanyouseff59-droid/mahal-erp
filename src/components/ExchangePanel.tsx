"use client";
/* بانل تفاصيل الاستبدال جوه شاشة «استبدال» — قرار سلطان: مفيش صفحة تفاصيل منفصلة.
   بيلفّ نفس شاشة التفاصيل الموجودة ويمرّر لها رقم الاستبدال، فمفيش نسخة تانية من المنطق. */
import ExchangeDealPage from "@/app/(app)/cars/exchanges/[id]/page";
import { Btn } from "@/components/ui";
import { useApp } from "@/lib/ctx";

export default function ExchangePanel({ id, onClose }: { id: number; onClose: () => void }) {
  const { t } = useApp();
  return (
    <div data-exchange-panel={id} className="mt-4 rounded-2xl border border-line bg-panel p-2">
      <div className="mb-1 flex justify-end">
        <Btn kind="ghost" size="sm" data-panel-close onClick={onClose}>{t("إغلاق التفاصيل", "Close details")}</Btn>
      </div>
      <ExchangeDealPage params={{ id: String(id) }} />
    </div>
  );
}
