"use client";
import { useSearchParams } from "next/navigation";
import Count from "@/components/Count";
import { useApp } from "@/lib/ctx";
import { cx } from "@/components/ui";

/** الجرد — a screen for counting only.
 *
 * The manager asked for this: stock, transfers and quantities have their own places, and this
 * screen carries the two counting modes and nothing else, with the same fields and numbers the
 * counting screen always had.
 */
export default function Stocktake() {
  const { t } = useApp();
  const sp = useSearchParams();
  const view = sp.get("tab") === "scan" ? "scan" : "base";
  const tab = (id: "base" | "scan", ar: string, en: string) => (
    <a href={`/stocktake?tab=${id}`} data-stocktake-tab={id}
      className={cx("rounded-xl px-4 py-2 text-sm font-bold", view === id ? "bg-accent text-accentink" : "bg-panel2 text-ink")}>
      {t(ar, en)}
    </a>);
  return (
    <div className="space-y-3" data-stocktake-screen>
      {/* his ask: the page name sits centred at the top, bigger, in the program's own accent colour */}
      <div className="text-center text-3xl font-black leading-tight text-accent" data-stocktake-title>{t("الجرد", "Stocktake")}</div>
      <div className="flex flex-wrap items-center justify-center gap-2">
        {tab("base", "جرد يدوي", "Manual count")}
        {tab("scan", "جرد بالماسح الضوئي", "Scanner count")}
      </div>
      <Count view={view} chrome={false} />
    </div>
  );
}
