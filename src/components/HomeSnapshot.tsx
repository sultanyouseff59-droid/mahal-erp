"use client";
/* The five numbers he asked to see the moment the app opens: today's sales, today's gross profit,
   cash in the treasury, what customers still owe, and items at (or under) the reorder line.
   Every figure is live from /reports/home-snapshot, and each card opens its own module. */
import Link from "next/link";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { num } from "@/lib/format";
import { useAsync } from "@/components/ui";

const DASH = "—";

function Arrow() {
  return <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0 text-mute transition group-hover:text-accent" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M10 6l-6 6 6 6M4 12h16" /></svg>;
}
function Icon({ d, col }: { d: string; col: string }) {
  return <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl" style={{ background: col + "1f" }}><svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke={col} strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg></span>;
}

function Card({ href, label, value, note, col, d }: { href: string; label: string; value: string; note: string; col: string; d: string }) {
  return (
    <Link href={href} data-snap={href}
      className="group flex min-w-0 items-center gap-2.5 rounded-2xl border bg-panel px-3 py-2.5 transition hover:-translate-y-0.5"
      style={{ borderColor: col + "33", boxShadow: "0 2px 10px -6px " + col + "66" }}>
      <Icon d={d} col={col} />
      <span className="min-w-0 flex-1">
        <span className="block truncate text-[11px] font-bold text-mute">{label}</span>
        <span className="num block truncate text-[19px] font-black leading-tight">{value}</span>
        <span className="block truncate text-[10px] font-bold text-mute">{note}</span>
      </span>
      <Arrow />
    </Link>);
}

export default function HomeSnapshot() {
  const { t } = useApp();
  const tz = -new Date().getTimezoneOffset();
  const q = useAsync<any>(() => api("reports/home-snapshot", { query: { tz } }), []);
  // كارت المبيعات بيفتح تقرير النشاط نفسه: معرض السيارات مالوش «تقرير الفواتير والأرباح»،
  // فلينك ثابت كان بيرجّعه للرئيسية من غير ما يفهم ليه.
  const prof = useAsync<any>(() => api("modules/profile").catch(() => null), []);
  const navHrefs: string[] = (prof.data?.nav ?? []).map((n: any) => n.href);
  const salesHref = navHrefs.includes("/sales-report") ? "/sales-report"
    : navHrefs.includes("/cars/report") ? "/cars/report" : "/reports";
  const d = q.data;
  const money = d?.money !== false;
  const s = d?.today ?? {};
  const tr = d?.treasury ?? {};
  const rc = d?.receivables ?? {};
  const st = d?.stock ?? {};
  const v = (x: any) => (money && x != null ? num(x) : DASH);
  return (
    <section data-snap-row className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5">
      <Card href={salesHref} col="#4f86f0" d="M4 17l5-5 3 3 7-7M20 8h-4M20 8v4"
        label={t("مبيعات اليوم", "Today's sales")} value={v(s.sales)}
        note={d ? t(`${num(s.invoices ?? 0)} فاتورة`, `${num(s.invoices ?? 0)} invoices`) : ""} />
      <Card href={salesHref} col="#2fb7a0" d="M4 18V9M10 18V5M16 18v-6M22 18V7"
        label={t("مجمل ربح اليوم", "Gross profit today")} value={v(s.profit)}
        note={t("بعد تكلفة البضاعة", "after cost of goods")} />
      <Card href="/treasury" col="rgb(var(--accent))" d="M3 8h18v11a2 2 0 01-2 2H5a2 2 0 01-2-2zM3 8l2-3h14l2 3M16 14h3"
        label={t("النقدية في الخزينة", "Cash in treasury")} value={money && tr.cash != null ? num(tr.cash) : DASH}
        note={money && tr.total != null ? t(`مع البنك والمحافظ ${num(tr.total)}`, `with bank and wallets ${num(tr.total)}`) : ""} />
      <Card href="/credit" col="#f2a93b" d="M12 3v18M8 7h5a3 3 0 010 6H8a3 3 0 000 6h6"
        label={t("مستحقات على العملاء", "Outstanding receivables")} value={money && rc.total != null ? num(rc.total) : DASH}
        note={d ? (rc.overdue > 0 ? t(`${num(rc.overdue)} فاتورة متأخرة`, `${num(rc.overdue)} overdue`) : t(`${num(rc.invoices ?? 0)} فاتورة آجلة`, `${num(rc.invoices ?? 0)} on credit`)) : ""} />
      <Card href="/inventory" col="#e0505a" d="M12 3l8 4v10l-8 4-8-4V7zM12 12l8-4M12 12v9M12 12L4 8"
        label={t("أصناف ناقصة", "Low stock")} value={d ? num(st.low ?? 0) : DASH}
        note={d ? t(`منها ${num(st.out ?? 0)} خلصت`, `${num(st.out ?? 0)} out of stock`) : ""} />
    </section>);
}
