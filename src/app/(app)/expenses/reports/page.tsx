"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { useAsync } from "@/components/ui";
import ExpensesNav from "@/components/ExpensesNav";

/* التقارير والتحليلات. Every figure on this screen comes from /expenses/reports, which reads
   the real expense and sales rows. One window for the split, the spenders and the ratio (the
   current month); the month series is its own 12-month window and its last point equals the
   current-month total. Parts add up to the whole, and the ratio always shows its denominator. */

const MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"];
const monthName = (ym: string) => `${MONTHS_AR[Number(ym.slice(5, 7)) - 1]} ${ym.slice(0, 4)}`;
const nfmt = (x: number | string) => Number(x || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });
const kfmt = (x: number) => (x >= 1000 ? Math.round(x / 1000) + "K" : String(Math.round(x)));
const BARS = ["rgb(var(--accent))", "#185aee", "#22b573", "#f5b12a", "rgb(var(--accent))", "#c9483a", "#0ea5a4", "rgb(var(--accent))"];

function useFit() {
  const [fit, setFit] = useState({ z: 1, h: 706 });
  useEffect(() => {
    const f = () => {
      const z = Math.min(1.35, Math.max(0.8, window.innerWidth / 1366));
      setFit({ z, h: Math.round((window.innerHeight - 62) / z) });
    };
    f();
    window.addEventListener("resize", f);
    return () => window.removeEventListener("resize", f);
  }, []);
  return fit;
}

function useBox<T extends HTMLElement>() {
  const ref = useRef<T | null>(null);
  const [box, setBox] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const read = () => setBox({ w: el.clientWidth, h: el.clientHeight });
    read();
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, box] as const;
}

const CARD = "flex min-h-0 flex-col rounded-2xl border border-line bg-panel p-2.5 shadow-[0_10px_24px_-22px_rgba(45,30,120,.55)]";
const WHY = "rounded-lg bg-panel2 px-2 py-1 text-[10px] text-[#8b86a3]";

function Head({ title, icon }: { title: string; icon: string }) {
  return (
    <div className="mb-1.5 flex flex-none items-center gap-1.5">
      <h2 className="text-[13px] font-extrabold text-ink">{title}</h2>
      <svg viewBox="0 0 24 24" className="h-[15px] w-[15px] text-ink" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d={icon} /></svg>
    </div>
  );
}

export default function ExpenseReports() {
  const { t } = useApp();
  const q = useAsync<any>(() => api("expenses/reports"), []);
  const d = q.data;
  const { z, h } = useFit();
  const [chartRef, chartBox] = useBox<HTMLDivElement>();

  const total = Number(d?.total ?? 0);
  const prev = Number(d?.previous_total ?? 0);
  const change = Number(d?.change ?? 0);
  const changePct = d?.change_pct;
  const sales = Number(d?.sales_total ?? 0);
  const ratio = d?.expense_to_sales_pct;
  const cats: any[] = d?.by_category ?? [];
  const who: any[] = d?.top_spenders ?? [];
  const months: any[] = d?.by_month ?? [];
  const maxMonth = Math.max(1, ...months.map((m) => Number(m.total)));
  const maxCat = Math.max(1, ...cats.map((c) => Number(c.total)));
  const none = t("لا يوجد", "None");

  const W = Math.max(220, chartBox.w), H = Math.max(70, chartBox.h), PADL = 34, PADB = 16, PADT = 8;
  const pts = months.map((m, i) => ({
    x: PADL + (i * (W - PADL - 8)) / Math.max(1, months.length - 1),
    y: H - PADB - (Number(m.total) / maxMonth) * (H - PADB - PADT),
    v: Number(m.total), ym: m.ym,
  }));
  const line = pts.map((p, i) => `${i ? "L" : "M"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
  const area = pts.length ? `${line} L${pts[pts.length - 1].x.toFixed(1)},${H - PADB} L${pts[0].x.toFixed(1)},${H - PADB} Z` : "";

  return (
    <div dir="rtl" style={{ zoom: z, height: h }} className="flex gap-2.5 overflow-hidden p-2.5">
      <ExpensesNav active="reports" />

      <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-2">
        <div className="flex flex-none flex-wrap items-end justify-between gap-2">
          <div>
            <h1 className="text-[21px] font-extrabold leading-tight text-ink">{t("التقارير والتحليلات", "Reports & analytics")}</h1>
            <p className="text-[11.5px] text-[#8b86a3]">
              {d ? `${t("الفترة", "Period")}: ${monthName(d.period)} — ${t("كل الأرقام من مصروفاتك ومبيعاتك المسجلة.", "every figure comes from your recorded expenses and sales.")}` : t("بيتم التحميل...", "Loading...")}
            </p>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="rounded-full bg-panel2 px-2.5 py-1 text-[11px] font-bold text-ink">
              {t("هذا الشهر", "This month")}: {d ? monthName(d.period) : "—"}
            </span>
            <span className="rounded-full bg-panel2 px-2.5 py-1 text-[11px] font-bold text-[#6b6683]">
              {t("الشهر السابق", "Previous")}: {d ? monthName(d.previous_period) : "—"}
            </span>
          </div>
        </div>

        {/* KPI row */}
        <div className="grid flex-none grid-cols-4 gap-2">
          {[
            { bg: "rgb(var(--panel2))", label: t("إجمالي مصروفات الشهر", "This month's expenses"), value: total === 0 ? none : nfmt(total), cls: total === 0 ? "text-[#8b86a3] text-[14px]" : "text-ink text-[19px]", sub: `${cats.length} ${t("بند", "categories")}` },
            { bg: "rgb(var(--panel2))", label: t("الشهر السابق", "Previous month"), value: prev === 0 ? none : nfmt(prev), cls: prev === 0 ? "text-[#8b86a3] text-[14px]" : "text-ink text-[19px]", sub: d ? monthName(d.previous_period) : "—" },
            {
              bg: "rgb(var(--panel2))", label: t("التغيير عن الشهر السابق", "Change vs last month"),
              value: changePct == null ? none : `${changePct > 0 ? "+" : ""}${changePct}%`,
              cls: changePct == null ? "text-[#8b86a3] text-[14px]" : changePct > 0 ? "text-[#c9483a] text-[19px]" : "text-[#1a9e5f] text-[19px]",
              sub: changePct == null ? t("مفيش شهر سابق للمقارنة", "no earlier month to compare") : `${change > 0 ? "+" : ""}${nfmt(change)} ${t("عن الشهر السابق", "vs last month")}`,
            },
            {
              bg: "rgb(var(--panel2))", label: t("المصروف ÷ المبيعات", "Expenses ÷ sales"),
              value: ratio == null ? none : `${ratio}%`,
              cls: ratio == null ? "text-[#8b86a3] text-[14px]" : "text-ink text-[19px]",
              sub: sales > 0 ? `${t("المبيعات", "sales")}: ${nfmt(sales)}` : t("مفيش مبيعات مسجلة الشهر ده", "no sales recorded this month"),
            },
          ].reverse().map((k) => (
            <div key={k.label} className="flex min-h-0 flex-col justify-center rounded-2xl px-3 py-1.5" style={{ background: k.bg }}>
              <div className="flex items-baseline justify-between gap-1">
                <span className="num font-extrabold leading-none" dir="ltr"><span className={k.cls}>{k.value}</span></span>
                <span className="truncate text-[10.5px] font-bold text-ink">{k.label}</span>
              </div>
              <div className="mt-1 truncate text-start text-[9.5px] text-[#8b86a3]">{k.sub}</div>
            </div>
          ))}
        </div>

        {/* body */}
        <div className="grid min-h-0 flex-1 grid-cols-[1.25fr_1fr] gap-2.5">
          <div className="flex min-h-0 flex-col gap-2.5">
            <section className={CARD + " flex-[1.15]"}>
              <Head icon="M4 20h16M7 16V9m5 7V5m5 11v-4" title={t("المصروفات خلال 12 شهر", "Expenses over 12 months")} />
              <div ref={chartRef} className="relative min-h-0 flex-1">
                {chartBox.w > 0 && (
                  <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} className="absolute inset-0">
                    <defs>
                      <linearGradient id="rg" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="rgb(var(--accent))" stopOpacity="0.32" />
                        <stop offset="100%" stopColor="rgb(var(--accent))" stopOpacity="0.02" />
                      </linearGradient>
                    </defs>
                    {[0, 0.5, 1].map((f, i) => {
                      const y = PADT + f * (H - PADB - PADT);
                      return <g key={i}><line x1={PADL} y1={y} x2={W - 4} y2={y} stroke="rgb(var(--panel2))" strokeWidth="1" /><text x={PADL - 4} y={y + 3} textAnchor="end" fontSize="8" fill="#a29db8">{kfmt(maxMonth * (1 - f))}</text></g>;
                    })}
                    {area && <path d={area} fill="url(#rg)" />}
                    {line && <path d={line} fill="none" stroke="rgb(var(--accent))" strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round" />}
                    {pts.map((p, i) => <circle key={i} cx={p.x} cy={p.y} r="2.1" fill="#111112" stroke="rgb(var(--accent))" strokeWidth="1.5" />)}
                    {months.map((m, i) => (
                      <text key={m.ym} x={pts[i]?.x ?? 0} y={H - 3} textAnchor="middle" fontSize="7.4" fill={m.ym === d?.period ? "rgb(var(--accent))" : "#a29db8"} fontWeight={m.ym === d?.period ? "700" : "400"}>
                        {MONTHS_AR[Number(m.ym.slice(5, 7)) - 1]}
                      </text>
                    ))}
                  </svg>
                )}
                {total === 0 && <div className="absolute inset-0 grid place-items-center"><div className={WHY}>{t("مفيش حركات في آخر 12 شهر عشان نرسمها", "no movements in the last 12 months to plot")}</div></div>}
              </div>
            </section>

            <section className={CARD + " flex-1"}>
              <div className="mb-1.5 flex flex-none items-center justify-between">
                <Head icon="M12 3a9 9 0 109 9h-9z" title={t("المصروفات حسب البند", "Expenses by category")} />
                <span className="text-[10px] font-bold text-[#8b86a3]">{t("إجمالي الشهر", "month total")}: <b className="num" dir="ltr">{total === 0 ? "—" : nfmt(total)}</b></span>
              </div>
              <div className="min-h-0 flex-1 space-y-[5px] overflow-auto pe-1">
                {cats.length === 0 && <div className={WHY}>{t("لسه مفيش مصروفات متصنفة الشهر ده", "no categorised expenses this month yet")}</div>}
                {cats.map((c, i) => (
                  <div key={c.name} className="flex items-center gap-2">
                    <span className="num w-[54px] shrink-0 text-[10.5px] font-bold text-ink" dir="ltr">{nfmt(c.total)}</span>
                    <span className="num w-[38px] shrink-0 text-[10px] text-[#8b86a3]" dir="ltr">{c.pct}%</span>
                    <div className="h-[8px] min-w-0 flex-1 overflow-hidden rounded-full bg-panel2">
                      <div className="h-full rounded-full" style={{ width: `${Math.max(2, (Number(c.total) / maxCat) * 100)}%`, background: BARS[i % BARS.length] }} />
                    </div>
                    <span className="w-[104px] shrink-0 truncate text-[10.5px] font-bold text-ink">{c.name}</span>
                  </div>
                ))}
              </div>
            </section>
          </div>

          <div className="flex min-h-0 flex-col gap-2.5">
            <section className={CARD + " flex-[1.1]"}>
              <div className="mb-1.5 flex flex-none items-center justify-between">
                <Head icon="M12 3l2.6 5.6 6.1.8-4.5 4.2 1.2 6-5.4-3-5.4 3 1.2-6L3.3 9.4l6.1-.8z" title={t("أكتر المستفيدين", "Top spenders")} />
                <span className="text-[10px] font-bold text-[#8b86a3]">{t("هذا الشهر", "this month")}</span>
              </div>
              <div className="flex min-h-0 flex-1 flex-col justify-around overflow-auto">
                {who.length === 0 && <div className={WHY}>{t("مفيش مستفيدين مسجلين الشهر ده", "no beneficiaries recorded this month")}</div>}
                {who.map((w, i) => (
                  <div key={w.name} className="flex items-center gap-2 border-b border-line py-[3px] last:border-0">
                    <span className="num w-[52px] shrink-0 text-[10.5px] font-extrabold text-ink" dir="ltr">{nfmt(w.total)}</span>
                    <div className="h-[7px] w-[54px] shrink-0 overflow-hidden rounded-full bg-panel2">
                      <div className="h-full rounded-full" style={{ width: `${Math.max(4, Number(w.pct))}%`, background: BARS[i % BARS.length] }} />
                    </div>
                    <span className="num w-[34px] shrink-0 text-[10px] text-[#8b86a3]" dir="ltr">{w.pct}%</span>
                    <span className="min-w-0 flex-1 truncate text-[10.5px] font-bold text-ink">{w.name}</span>
                  </div>
                ))}
              </div>
            </section>

            <section className={CARD + " flex-[0.9]"}>
              <Head icon="M4 19h16M4 5v14M8 15l4-6 4 3 3-5" title={t("نسبة المصروف للمبيعات", "Expense-to-sales ratio")} />
              {sales > 0 ? (
                <div className="flex min-h-0 flex-1 flex-col justify-center gap-1.5">
                  <div className="flex items-baseline justify-between">
                    <span className="num text-[30px] font-extrabold leading-none text-ink" dir="ltr">{ratio}%</span>
                    <span className="text-[10.5px] font-bold text-[#6b6683]">{t("من المبيعات", "of sales")}</span>
                  </div>
                  <div className="h-[11px] overflow-hidden rounded-full bg-panel2">
                    <div className="h-full rounded-full bg-[#185aee]" style={{ width: `${Math.min(100, Number(ratio))}%` }} />
                  </div>
                  <div className="grid grid-cols-2 gap-1 pt-0.5 text-[10px] text-[#8b86a3]">
                    <div>{t("المصروفات", "Expenses")}: <b className="num text-ink" dir="ltr">{nfmt(total)}</b></div>
                    <div>{t("المبيعات المسجلة", "Recorded sales")}: <b className="num text-ink" dir="ltr">{nfmt(sales)}</b></div>
                  </div>
                  <div className="text-[9.5px] leading-4 text-[#a29db8]">{t("النسبة = مصروفات الشهر ÷ مبيعات الشهر المسجلة (فواتير البيع المرحّلة).", "Ratio = this month's expenses ÷ this month's posted sales invoices.")}</div>
                </div>
              ) : (
                <div className="space-y-1">
                  <div className="text-[12.5px] font-bold text-ink">{t("النسبة مش محسوبة", "The ratio is not calculated")}</div>
                  <div className={WHY}>{t("مفيش فواتير بيع مرحّلة الشهر ده، فمفيش مقام نقسم عليه. سجّل مبيعاتك والنسبة هتظهر هنا لوحدها.", "No posted sales invoices this month, so there is no denominator to divide by. Record sales and the ratio appears here on its own.")}</div>
                </div>
              )}
            </section>
          </div>
        </div>
      </div>
    </div>
  );
}
