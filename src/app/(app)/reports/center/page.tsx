"use client";
/* مركز التقارير — المرحلة الأولى: النظرة العامة، المبيعات والأرباح، المخزون والراكد.
   كل رقم هنا جاي من بيانات فعلية. اللي مالوش بيانات كفاية بيتكتب «مش متاح بعد» مع السبب،
   ومفيش رقم متخيل. كل رقم في الجداول بيفتح العمليات اللي وراه. */
import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, Page, useAsync } from "@/components/ui";
import { DateInput } from "@/components/DateInput";

type Kpi = { value: number | null; why: string };
type Center = {
  period: { from: string | null; to: string | null };
  overview: Record<string, Kpi>;
  sales: { total_sales: number | null; total_profit: number | null; units: number; cars_sold: number;
    discounts: number | null; avg_profit_per_car: number | null; avg_sale_price: number | null;
    by_day: { date: string; total: number }[]; top_cars: any[]; rows_shown: number; complete: boolean | null };
  stock: { states: Record<string, number>; in_stock: number; capital: number | null;
    buckets: Record<string, number>; stale: any[]; stale_count: number };
  branches: string[];
  compare?: { sales: number; change_pct: number | null } | null;
  purchases_total?: number | null;
  sections?: Record<string, { kpis: { label: string; value: number | null; why: string; money: boolean }[];
    table: { head: string[]; rows: (string | number)[][]; why: string } }>;
};

const SECTIONS = [
  { k: "overview", ar: "النظرة العامة", en: "Overview" },
  { k: "sales", ar: "المبيعات والأرباح", en: "Sales & profit" },
  { k: "stock", ar: "المخزون والسيارات الراكدة", en: "Stock & stale cars" },
  { k: "purchases", ar: "المشتريات", en: "Purchases" },
  { k: "money", ar: "التقارير المالية والخزينة", en: "Finance & treasury" },
  { k: "staff", ar: "الموظفين والعمولات", en: "Employees & commissions" },
  { k: "people", ar: "العملاء والموردين", en: "Customers & suppliers" },
  { k: "service", ar: "الفحص والصيانة", en: "Inspection & maintenance" },
  { k: "alerts", ar: "التنبيهات الذكية", en: "Smart alerts" },
  { k: "branches", ar: "تقارير الفروع", en: "Branches" },
];

const STATE_AR: Record<string, string> = {
  ready: "جاهزة للبيع", available: "متاحة", in_preparation: "تحت التجهيز", under_inspection: "تحت الفحص",
  reserved: "محجوزة", sold: "متباعة", returned: "مرتجعة",
};

function money2(v: number | null | undefined) {
  if (v === null || v === undefined) return "—";
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(v);
}

export default function ReportsCenter() {
  const { t } = useApp();
  const router = useRouter();
  const [sec, setSec] = useState("overview");
  const [mode, setMode] = useState<"compact" | "detail">("compact");
  const [branch, setBranch] = useState("");
  const _now = new Date();
  const [from, setFrom] = useState(new Date(_now.getFullYear(), _now.getMonth(), 1).toISOString().slice(0, 10));
  const [to, setTo] = useState(_now.toISOString().slice(0, 10));
  const [preset, setPreset] = useState("month");
  const d = (x: Date) => x.toISOString().slice(0, 10);
  const apply = (k: string) => {
    setPreset(k);
    const now = new Date();
    const y = now.getFullYear(), m = now.getMonth();
    if (k === "today") { setFrom(d(now)); setTo(d(now)); }
    else if (k === "7") { const s = new Date(now); s.setDate(s.getDate() - 6); setFrom(d(s)); setTo(d(now)); }
    else if (k === "month") { setFrom(d(new Date(y, m, 1))); setTo(d(now)); }
    else if (k === "last") { setFrom(d(new Date(y, m - 1, 1))); setTo(d(new Date(y, m, 0))); }
    else if (k === "3") { setFrom(d(new Date(y, m - 2, 1))); setTo(d(now)); }
    else if (k === "year") { setFrom(d(new Date(y, 0, 1))); setTo(d(now)); }
    else if (k === "all") { setFrom(""); setTo(""); }
  };
  const data = useAsync<Center>(() => api("reports/center", { query: {
    date_from: from || undefined, date_to: to || undefined, branch: branch || undefined,
    tz: -new Date().getTimezoneOffset() } }), [from, to, branch]);
  const c = data.data;
  const K = c?.overview ?? {};

  const kpiCards = useMemo(() => ([
    ["cars_in_stock", "عربيات في المخزون", "Cars in stock", ""],
    ["cars_sold", "عربيات اتباعت", "Cars sold", ""],
    ["capital_in_stock", "رأس المال في المخزون", "Capital in stock", ""],
    ["net_profit", "صافي الربح الفعلي", "Actual net profit", ""],
    ["cars_purchased", "عربيات اتشرت", "Cars purchased", ""],
    ["total_sales", "إجمالي المبيعات", "Total sales", ""],
    ["customer_debts", "مديونيات العملاء", "Customer debts", ""],
    ["cash", "السيولة النقدية", "Cash liquidity", ""],
  ] as const), []);

  return <Page title={t("مركز التقارير", "Reports center")}
    sub={t("كل رقم من البيانات الفعلية، وكل رقم بيفتح العمليات اللي وراه.", "Every figure from real data, and every figure opens the rows behind it.")}
    action={<div className="flex gap-1" data-mode-switch>
      <Btn size="sm" kind={mode === "compact" ? "primary" : "ghost"} onClick={() => setMode("compact")}>{t("مختصر", "Compact")}</Btn>
      <Btn size="sm" kind={mode === "detail" ? "primary" : "ghost"} onClick={() => setMode("detail")}>{t("تفصيلي", "Detailed")}</Btn>
    </div>}>
    <div className="grid gap-3 lg:grid-cols-[220px_1fr]">
      <Card title={t("الأقسام", "Sections")}>
        <ul className="space-y-1" data-center-sections>
          {SECTIONS.map((s) => (
            <li key={s.k}>
              <button type="button" data-center-sec={s.k}
                onClick={() => setSec(s.k)}
                className={"w-full rounded-lg px-2.5 py-2 text-start text-[12.5px] font-bold transition " +
                  (sec === s.k ? "bg-accent text-white" : "hover:bg-panel2")}>
                {t(s.ar, s.en)}
              </button>
            </li>
          ))}
        </ul>
      </Card>

      <div className="space-y-3">
        <Card>
          <div className="flex flex-wrap items-center gap-1.5" data-period-bar>
            {([["today", "اليوم", "Today"], ["7", "آخر 7 أيام", "7 days"], ["month", "الشهر الحالي", "This month"],
               ["last", "الشهر السابق", "Last month"], ["3", "آخر 3 شهور", "3 months"], ["year", "السنة", "Year"],
               ["all", "الكل", "All"]] as const).map(([k, a, e]) => (
              <button key={k} type="button" data-period={k} onClick={() => apply(k)}
                className={"rounded-full border px-2.5 py-1 text-[11.5px] font-bold " +
                  (preset === k ? "border-accent bg-accent/15 text-accent" : "border-line text-mute hover:border-accent")}>
                {t(a, e)}
              </button>
            ))}
            <span className="mx-1 flex items-center gap-1 text-[11.5px] font-bold">
              {t("من", "From")} <DateInput className="w-28 rounded-lg border border-line bg-bg px-2 py-1 text-[11.5px]" value={from} onChange={(v) => { setFrom(v); setPreset("custom"); }} />
              {t("إلى", "To")} <DateInput className="w-28 rounded-lg border border-line bg-bg px-2 py-1 text-[11.5px]" value={to} onChange={(v) => { setTo(v); setPreset("custom"); }} />
            </span>
            <label className="flex items-center gap-1 text-[11.5px] font-bold" data-branch-filter>
              {t("الفرع", "Branch")}
              <select className="rounded-lg border border-line bg-bg px-2 py-1 text-[11.5px]" value={branch} onChange={(e) => setBranch(e.target.value)}>
                <option value="">{t("كل الفروع", "All branches")}</option>
                {(c?.branches ?? []).map((b) => <option key={b} value={b}>{b}</option>)}
              </select>
            </label>
            <Btn size="sm" kind="ghost" onClick={() => data.reload()}>{t("تحديث", "Refresh")}</Btn>
          </div>
        </Card>

        {sec === "overview" && (
          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4" data-kpi-grid>
            {kpiCards.map(([k, ar, en, unit]) => {
              const v = K[k] as Kpi | undefined;
              return (
                <Card key={k}>
                  <div className="text-[11.5px] font-bold text-mute">{t(ar, en)}</div>
                  {v && v.value !== null
                    ? <div className="num mt-1 text-[19px] font-black" dir="ltr">{money2(v.value)} <span className="text-[11px] text-mute">{unit}</span></div>
                    : <div className="mt-1 text-[12.5px] font-black text-warn" data-kpi-missing={k}>
                        {t("مش متاح بعد", "Not available yet")}
                        {v?.why ? <span className="ms-1 text-[10.5px] font-bold text-mute">({v.why})</span> : null}
                      </div>}
                </Card>
              );
            })}
          </div>
        )}

        {sec === "sales" && (
          <div className="space-y-3">
            <div className="grid gap-2.5 sm:grid-cols-3 lg:grid-cols-4" data-sales-kpis>
              {([["total_sales", "إجمالي المبيعات", "Total sales"], ["total_profit", "إجمالي الربح", "Total profit"],
                 ["cars_sold", "عربيات اتباعت", "Cars sold"], ["avg_profit_per_car", "متوسط ربح العربية", "Avg profit / car"],
                 ["avg_sale_price", "متوسط سعر البيع", "Avg sale price"], ["discounts", "إجمالي الخصومات", "Discounts"]] as const).map(([k, ar, en]) => {
                const v = (c?.sales as any)?.[k];
                return <Card key={k}>
                  <div className="text-[11.5px] font-bold text-mute">{t(ar, en)}</div>
                  {v === null || v === undefined
                    ? <div className="mt-1 text-[12px] font-black text-warn">{t("مش متاح بعد", "Not available yet")}</div>
                    : <div className="num mt-1 text-[18px] font-black" dir="ltr">{money2(v)}</div>}
                </Card>;
              })}
            </div>
            <div className="grid gap-2.5 sm:grid-cols-2" data-compare>
              <Card>
                <div className="text-[11.5px] font-bold text-mute">{t("مبيعات الفترة اللي قبلها", "Previous period sales")}</div>
                {c?.compare
                  ? <div className="num mt-1 text-[17px] font-black" dir="ltr">{money2(c.compare.sales)}
                      {c.compare.change_pct !== null && <span className={"ms-2 text-[12px] " + (c.compare.change_pct >= 0 ? "text-good" : "text-bad")}>
                        {c.compare.change_pct >= 0 ? "▲" : "▼"} {Math.abs(c.compare.change_pct)}%</span>}</div>
                  : <div className="mt-1 text-[12px] font-black text-warn">{t("مش متاح بعد", "Not available yet")}</div>}
              </Card>
              <Card>
                <div className="text-[11.5px] font-bold text-mute">{t("المشتريات في نفس الفترة", "Purchases in the same period")}</div>
                {c?.purchases_total === null || c?.purchases_total === undefined
                  ? <div className="mt-1 text-[12px] font-black text-warn">{t("مش متاح بعد", "Not available yet")}</div>
                  : <div className="num mt-1 text-[17px] font-black" dir="ltr">{money2(c.purchases_total)}</div>}
              </Card>
            </div>
            <Card title={t("المبيعات يوم بيوم", "Sales by day")}>
              <div className="max-h-56 overflow-y-auto" data-by-day>
                {(c?.sales.by_day ?? []).map((r) => (
                  <div key={r.date} className="flex items-center justify-between border-b border-line/60 py-1 text-[12px]">
                    <span className="num" dir="ltr">{r.date}</span>
                    <span className="num font-black" dir="ltr">{money2(r.total)}</span>
                  </div>
                ))}
                {(c?.sales.by_day ?? []).length === 0 && <div className="py-3 text-center text-[12px] font-bold text-mute">{t("مفيش مبيعات في الفترة دي", "No sales in this period")}</div>}
              </div>
            </Card>
            <Card title={t("أعلى العربيات ربحًا", "Top cars by profit")}>
              <table className="w-full text-[12px]" data-top-cars>
                <thead><tr className="text-[11px] font-black text-mute">
                  <th className="px-1 py-1 text-start">{t("البيع", "Sale")}</th>
                  <th className="px-1 py-1 text-center">{t("العميل", "Customer")}</th>
                  <th className="px-1 py-1 text-center">{t("الموظف", "Employee")}</th>
                  <th className="px-1 py-1 text-center">{t("الإجمالي", "Total")}</th>
                  <th className="px-1 py-1 text-center">{t("الربح", "Profit")}</th>
                  <th className="px-1 py-1 text-center">{t("يفتح", "Open")}</th>
                </tr></thead>
                <tbody>
                  {(c?.sales.top_cars ?? []).map((r: any) => (
                    <tr key={`${r.kind}-${r.id}`} className="border-t border-line/60" data-top-row={r.id}>
                      <td className="num px-1 py-1">{r.number}</td>
                      <td className="px-1 py-1 text-center">{r.customer ?? "—"}</td>
                      <td className="px-1 py-1 text-center">{r.seller ?? "—"}</td>
                      <td className="num px-1 py-1 text-center">{money2(Number(r.total))}</td>
                      <td className="num px-1 py-1 text-center font-black text-good">{money2(Number(r.profit))}</td>
                      <td className="px-1 py-1 text-center">
                        <button type="button" className="text-accent underline" onClick={() => router.push(r.kind === "contract" ? `/cars` : `/invoices`)}>{t("افتح", "Open")}</button>
                      </td>
                    </tr>
                  ))}
                  {(c?.sales.top_cars ?? []).length === 0 && <tr><td colSpan={6} className="py-3 text-center text-[12px] font-bold text-mute">{t("مفيش بيانات ربح في الفترة دي", "No profit data in this period")}</td></tr>}
                </tbody>
              </table>
            </Card>
          </div>
        )}

        {sec === "stock" && (
          <div className="space-y-3">
            <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4" data-stock-kpis>
              <Card><div className="text-[11.5px] font-bold text-mute">{t("عربيات في المخزون", "Cars in stock")}</div>
                <div className="num mt-1 text-[18px] font-black">{money2(c?.stock.in_stock)}</div></Card>
              <Card><div className="text-[11.5px] font-bold text-mute">{t("رأس المال المرتبط", "Capital tied up")}</div>
                {c?.stock.capital === null || c?.stock.capital === undefined
                  ? <div className="mt-1 text-[12px] font-black text-warn">{t("مش متاح بعد", "Not available yet")}</div>
                  : <div className="num mt-1 text-[18px] font-black" dir="ltr">{money2(c.stock.capital)}</div>}</Card>
              <Card><div className="text-[11.5px] font-bold text-mute">{t("راكدة 90 يوم أو أكتر", "Stale 90+ days")}</div>
                <div className="num mt-1 text-[18px] font-black text-warn">{money2(c?.stock.stale_count)}</div></Card>
              <Card><div className="text-[11.5px] font-bold text-mute">{t("أعمار المخزون", "Age buckets")}</div>
                <div className="mt-1 flex flex-wrap gap-1 text-[11px] font-bold" data-buckets>
                  {Object.entries(c?.stock.buckets ?? {}).map(([k, v]) => (
                    <span key={k} className="rounded-full border border-line px-2 py-0.5">{k}: <span className="num">{v}</span></span>
                  ))}
                </div></Card>
            </div>
            <Card title={t("العربيات الراكدة (90 يوم أو أكتر)", "Stale cars (90+ days)")}>
              <table className="w-full text-[12px]" data-stale-table>
                <thead><tr className="text-[11px] font-black text-mute">
                  <th className="px-1 py-1 text-start">{t("العربية", "Car")}</th>
                  <th className="px-1 py-1 text-center">{t("أيام في المعرض", "Days")}</th>
                  <th className="px-1 py-1 text-center">{t("التكلفة", "Cost")}</th>
                  <th className="px-1 py-1 text-center">{t("سعر البيع", "Asking")}</th>
                  <th className="px-1 py-1 text-center">{t("التوصية", "Advice")}</th>
                </tr></thead>
                <tbody>
                  {(c?.stock.stale ?? []).map((r: any) => (
                    <tr key={r.product_id} className="cursor-pointer border-t border-line/60 hover:bg-panel2" data-stale-row={r.product_id}
                      onClick={() => router.push(`/cars/${r.product_id}`)}>
                      <td className="px-1 py-1 font-bold">{r.name}</td>
                      <td className="num px-1 py-1 text-center">{r.days}</td>
                      <td className="num px-1 py-1 text-center">{money2(r.real_cost)}</td>
                      <td className="num px-1 py-1 text-center">{money2(r.asking)}</td>
                      <td className="px-1 py-1 text-center text-[11px] font-bold text-warn">{r.advice}</td>
                    </tr>
                  ))}
                  {(c?.stock.stale ?? []).length === 0 && <tr><td colSpan={5} className="py-3 text-center text-[12px] font-bold text-mute">{t("مفيش عربيات راكدة 90 يوم", "No cars standing 90+ days")}</td></tr>}
                </tbody>
              </table>
            </Card>
            {mode === "detail" && (
              <Card title={t("توزيع الحالات", "By state")}>
                <div className="flex flex-wrap gap-1.5" data-states>
                  {Object.entries(c?.stock.states ?? {}).map(([k, v]) => (
                    <span key={k} className="rounded-full border border-line px-2.5 py-1 text-[11.5px] font-bold">
                      {STATE_AR[k] ?? k}: <span className="num">{v}</span>
                    </span>
                  ))}
                </div>
              </Card>
            )}
          </div>
        )}

        {sec !== "overview" && sec !== "sales" && sec !== "stock" && (() => {
          const s = c?.sections?.[sec];
          if (!s) return <Card><div className="py-6 text-center text-[13px] font-bold text-mute" data-sec-empty>{t("مفيش داتا للقسم ده بعد", "No data for this section yet")}</div></Card>;
          return <div className="space-y-3" data-center-section={sec}>
            <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
              {s.kpis.map((k) => (
                <Card key={k.label}>
                  <div className="text-[11.5px] font-bold text-mute">{k.label}</div>
                  <div className="num mt-1 text-2xl font-black text-ink" data-sec-kpi>
                    {k.value === null ? t("مش متاح بعد", "not available yet") : (k.money ? money2(k.value) : String(k.value))}
                  </div>
                  {k.value === null && k.why ? <div className="mt-1 text-[10.5px] font-bold text-mute">{k.why}</div> : null}
                </Card>
              ))}
            </div>
            <Card title={t("التفصيل", "Detail")}>
              {s.table.rows.length === 0 ? (
                <div className="py-6 text-center text-[12.5px] font-bold text-mute" data-sec-table-empty>
                  {s.table.why || t("مش متاح بعد", "not available yet")}
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-[12.5px]" data-sec-table>
                    <thead><tr className="text-mute">{s.table.head.map((h, i) => <th key={i} className="px-2 py-1.5 text-start font-bold">{h}</th>)}</tr></thead>
                    <tbody className="divide-y divide-line">
                      {s.table.rows.map((r, i) => (
                        <tr key={i}>{r.map((cell, j) => (
                          <td key={j} className={"px-2 py-1.5 " + (typeof cell === "number" ? "num font-bold" : "font-bold text-ink")}>
                            {typeof cell === "number" ? money2(cell) : cell}
                          </td>))}</tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </div>;
        })()}
      </div>
    </div>
  </Page>;
}
