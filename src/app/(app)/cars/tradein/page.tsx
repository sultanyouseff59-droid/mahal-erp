"use client";
/* شاشة «استبدال» — شاشة واحدة بقرار سلطان (٢٩ ديسمبر):
   القايمة والإنشاء والخطوات في مكان واحد، ومفيش شاشة اسمها «صفقات الاستبدال» تاني.
   الخطوات السبع ظاهرة مرقّمة فوق، وكل صفقة بتفتح تفاصيلها من القايمة نفسها. */
import ExchangeList from "@/components/ExchangeList";
import ExchangePanel from "@/components/ExchangePanel";
import { useState } from "react";
import { useApp } from "@/lib/ctx";
import { Card, Page } from "@/components/ui";

const STEPS: [string, string][] = [
  ["العميل", "Customer"],
  ["عربية العميل", "Customer car"],
  ["الفحص والتقييم", "Inspection & valuation"],
  ["عربية المعرض", "Showroom car"],
  ["الفرق", "Difference"],
  ["الاعتماد", "Approval"],
  ["الإتمام", "Completion"],
];

export default function TradeInPage() {
  const { t } = useApp();
  // التفاصيل بتفتح بانل جوه نفس الشاشة — مفيش صفحة منفصلة
  const [sel, setSel] = useState<number | null>(null);
  return (
    <div style={{ "--accent": "249 115 22" } as React.CSSProperties}>
      <Page title={t("استبدال", "Trade-in")}
        sub={t("عربية العميل داخلة كجزء من تمن عربية المعرض — الخطوات السبع كلها من الشاشة دي.",
               "The customer's car counts toward the showroom car — all seven steps from this screen.")}>
        <Card className="mb-4">
          <div className="mb-2 text-[12px] font-black text-mute">{t("الخطوات", "Steps")}</div>
          <ol data-exchange-steps className="grid gap-2 sm:grid-cols-4 lg:grid-cols-7">
            {STEPS.map(([ar, en], i) => (
              <li key={ar} className="flex items-center gap-2 rounded-xl border border-line bg-panel2 px-2 py-1.5">
                <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-accent text-[12px] font-black text-accentink">{i + 1}</span>
                <span className="text-[12px] font-bold text-ink">{t(ar, en)}</span>
              </li>
            ))}
          </ol>
        </Card>
        <ExchangeList onOpen={setSel} />
        {sel !== null && <ExchangePanel id={sel} onClose={() => setSel(null)} />}
      </Page>
    </div>
  );
}
