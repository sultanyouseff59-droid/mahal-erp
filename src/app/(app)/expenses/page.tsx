"use client";
import { useEffect, useRef, useState } from "react";
import Guard from "@/components/Guard";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { day } from "@/lib/format";
import { Btn, useAsync } from "@/components/ui";
import { useRouter } from "next/navigation";
import ExpensesNav, { EXP_TILES as TILES, ExpIcon as Ico } from "@/components/ExpensesNav";

/* Expenses dashboard. Every number on this screen is a live aggregate over the expense
   rows (see /expenses/dashboard); nothing here is a stored total or a mock figure.
   The screen fills the real window: it is laid out against a 1366x768 design box and
   scaled with CSS zoom, so the panels grow with the window and the page never scrolls. */

const KIND_AR: Record<string, string> = { administrative: "إدارية", operational: "تشغيلية", staff: "موظفين", other: "أخرى" };
const KIND_EN: Record<string, string> = { administrative: "Administrative", operational: "Operational", staff: "Staff", other: "Other" };
const KIND_COLOR: Record<string, string> = { administrative: "rgb(var(--accent))", operational: "#185aee", staff: "#22b573", other: "#f5b12a" };
const ST_AR: Record<string, string> = { approved: "معتمد", pending: "معلق", paid: "مدفوع" };
const ST_EN: Record<string, string> = { approved: "Approved", pending: "Pending", paid: "Paid" };
const ST_CLS: Record<string, string> = {
  approved: "bg-[#e7f7ee] text-ok",
  paid: "bg-[#e7f7ee] text-ok",
  pending: "bg-[#fdf1e3] text-[#e08a1e]",
};
const MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"];

const kfmt = (x: number) => (x >= 1000 ? Math.round(x / 1000) + "K" : String(Math.round(x)));
const nfmt = (x: number | string) => Number(x || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });

/* The design box is 1366x768. z scales it to the real window, so nothing looks small on a
   big screen and nothing is cut on a small one; the height is the real height minus the
   62px header, divided by the same z so the scaled result is exactly the viewport. */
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

function PanelHead({ icon, title }: { icon: string; title: string }) {
  return (
    <div className="mb-1.5 flex flex-none items-center gap-1.5">
      <h2 className="text-[13.5px] font-extrabold text-ink">{title}</h2>
      <svg viewBox="0 0 24 24" className="h-[16px] w-[16px] text-ink" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d={icon} /></svg>
    </div>
  );
}

const CARD = "flex min-h-0 flex-col rounded-2xl border border-line bg-panel p-2.5 shadow-[0_10px_24px_-22px_rgba(45,30,120,.55)]";
const WHY = "rounded-lg bg-panel2 px-2 py-1 text-[10px] text-mute";

function ExpensesDashboardBody() {
  const { t } = useApp();
  const router = useRouter();
  const d = useAsync<any>(() => api("expenses/dashboard"), []);
  const can = useAsync<any>(() => api("corrections/can"), []);
  const admin = !!(can.data?.can_edit_expense ?? can.data?.admin ?? can.data?.can ?? false);
  const data = d.data;
  const { z, h } = useFit();
  const months: { ym: string; total: string }[] = data?.months ?? [];
  const maxMonth = Math.max(1, ...months.map((m) => Number(m.total)));
  const total = Number(data?.total ?? 0);
  const bs = { approved: Number(data?.approved ?? 0), pending: Number(data?.pending ?? 0), paid: Number(data?.paid ?? 0) };
  const bp = { approved: data?.approved_pct ?? 0, pending: data?.pending_pct ?? 0, paid: data?.paid_pct ?? 0 };
  const growth = data?.growth_pct;
  const kinds: { kind: string; total: string; pct: number }[] = (data?.by_kind ?? []).filter((k: any) => Number(k.total) > 0);
  const top: { name: string; total: string }[] = data?.top_categories ?? [];
  const maxTop = Math.max(1, ...top.map((x) => Number(x.total)));
  const recent: any[] = data?.recent ?? [];
  const alerts: { category: string; budget: string; spent: string; pct: number | null; state: string }[] = data?.budget_alerts ?? [];
  const recDue = Number(data?.recurring_due ?? 0);
  const empty = total === 0 && recent.length === 0;
  const none = t("لا يوجد", "None");

  const [chartRef, chartBox] = useBox<HTMLDivElement>();
  const [donutRef, donutBox] = useBox<HTMLDivElement>();
  const [tileRef, tileBox] = useBox<HTMLDivElement>();

  // line chart geometry, measured from its own box so it grows with the panel
  const W = Math.max(200, chartBox.w), H = Math.max(70, chartBox.h), PADL = 34, PADB = 16, PADT = 8;
  const pts = months.map((m, i) => {
    const x = PADL + (i * (W - PADL - 8)) / Math.max(1, months.length - 1);
    const y = H - PADB - (Number(m.total) / maxMonth) * (H - PADB - PADT);
    return { x, y, v: Number(m.total), ym: m.ym };
  });
  const line = pts.map((p, i) => `${i ? "L" : "M"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
  const area = pts.length ? `${line} L${pts[pts.length - 1].x.toFixed(1)},${H - PADB} L${pts[0].x.toFixed(1)},${H - PADB} Z` : "";

  // donut geometry, sized from the panel height
  const dsz = Math.round(Math.min(104, Math.max(56, (donutBox.h || 96) - 4)));
  const R = (dsz - 14) / 2, C = 2 * Math.PI * R;
  let acc = 0;
  const arcs = kinds.map((k) => {
    const frac = Number(k.pct) / 100;
    const seg = { color: KIND_COLOR[k.kind] ?? "rgb(var(--accent))", dash: `${(frac * C).toFixed(2)} ${(C - frac * C).toFixed(2)}`, offset: (-acc * C).toFixed(2) };
    acc += frac;
    return seg;
  });

  // tile icons follow the tile height
  const tileIcon = Math.round(Math.min(46, Math.max(20, (tileBox.h ? (tileBox.h - 8) / 2 : 110) - 30)));

  return (
    <div dir="rtl" style={{ zoom: z, height: h }} className="flex gap-2.5 overflow-hidden p-2.5">
      <ExpensesNav active="dash" />

      <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-2">
        {/* hero */}
        <div className="relative h-[86px] flex-none overflow-hidden rounded-[20px] border border-line bg-panel">
          
          <div className="relative flex h-full items-center justify-between px-5">
            <div className="grid h-[54px] w-[54px] shrink-0 place-items-center rounded-[16px] bg-accent/15 ring-1 ring-line shadow-[0_6px_18px_-8px_rgba(0,0,0,.55)]">
              <svg viewBox="0 0 24 24" className="h-[26px] w-[26px] text-white" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M3 7a2 2 0 012-2h12v3M3 7v10a2 2 0 002 2h15V9H5a2 2 0 01-2-2zM16 13h2" /></svg>
            </div>
            <div className="min-w-0 flex-1 text-start">
              <h1 className="text-[27px] font-extrabold leading-tight text-ink">{t("المصروفات", "Expenses")}</h1>
              <p className="mt-0.5 text-[12px] text-mute">{t("إدارة شاملة لجميع المصروفات ومتابعة صرفها", "Everything about expenses and how they are paid")}</p>
            </div>
          </div>
        </div>

        {/* budget warning strip: only categories that HAVE a budget and passed 90% of it */}
        {alerts.length > 0 && (() => {
          const anyOver = alerts.some((a) => a.state === "over");
          return (
            <div className="flex flex-none flex-wrap items-center gap-1.5 rounded-2xl border px-3 py-1.5"
              style={{ borderColor: anyOver ? "#f0c9c9" : "#f0e0bb", background: anyOver ? "#fdf2f2" : "#fdf9ee" }}>
              <span className="grid h-6 w-6 shrink-0 place-items-center rounded-lg"
                style={{ background: anyOver ? "#f7dede" : "#f7ecd2", color: anyOver ? "#c0392b" : "#a97a12" }}>
                <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 8v5M12 16h.01M10.3 3.9L2.6 17.3A1.6 1.6 0 004 19.7h16a1.6 1.6 0 001.4-2.4L13.7 3.9a1.6 1.6 0 00-2.8 0z" /></svg>
              </span>
              <span className="text-[11.5px] font-extrabold" style={{ color: anyOver ? "#8f2f2f" : "#8a6410" }}>{t("تنبيه الميزانية", "Budget alert")}</span>
              {alerts.slice(0, 4).map((a) => (
                <button key={a.category} type="button" onClick={() => router.push("/expenses/budgets")}
                  className="rounded-lg bg-panel2 px-2 py-[2px] text-[10.5px] font-bold hover:bg-panel"
                  style={{ color: a.state === "over" ? "#c0392b" : "#a97a12" }}>
                  {a.category} · <span className="num" dir="ltr">{Number(a.pct ?? 0)}%</span> {a.state === "over" ? t("تجاوز", "over") : t("قارب الحد", "near limit")}
                </button>
              ))}
              {alerts.length > 4 && <span className="text-[10.5px] font-bold text-mute">+{alerts.length - 4}</span>}
              <button type="button" onClick={() => router.push("/expenses/budgets")} className="ms-auto text-[10.5px] font-bold text-ink hover:underline">{t("الميزانيات ←", "Budgets →")}</button>
            </div>
          );
        })()}

        {/* a small count, only when something is actually due this month */}
        {recDue > 0 && (
          <button type="button" onClick={() => router.push("/expenses/recurring")}
            className="flex flex-none items-center gap-1.5 self-start rounded-xl border border-line bg-panel2 px-2.5 py-1 text-[11px] font-bold text-ink hover:bg-panel2">
            <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M12 8v4l3 2M21 12a9 9 0 11-18 0 9 9 0 0118 0z" /></svg>
            {t(`${recDue} مصروف متكرر مستحق الشهر ده`, `${recDue} recurring expense(s) due this month`)}
            <span className="num" dir="ltr">{Number(data?.recurring_due_total ?? 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span>
          </button>
        )}

        {/* empty state banner */}
        {empty && (
          <div className="flex flex-none items-center gap-3 rounded-2xl border border-line bg-panel2 px-4 py-2.5">
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-panel text-ink">
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M4 6h16v12H4zM8 10h8M8 14h5" /></svg>
            </span>
            <div className="min-w-0 flex-1 text-start">
              <div className="text-[13px] font-extrabold text-ink">{t("لسه مفيش مصروفات مسجلة", "No expenses recorded yet")}</div>
              <div className="text-[11px] text-[#6b6683]">{t("سجّل أول مصروف والنسب والرسوم هنا هتبدأ تتكوّن من بياناتك الحقيقية.", "Record your first expense and these panels start filling from your real data.")}</div>
            </div>
            <Btn size="sm" onClick={() => router.push("/expenses/new")}>{t("تسجيل أول مصروف", "Record first expense")}</Btn>
          </div>
        )}

        {/* KPI row */}
        <div className="grid flex-[0.45] grid-cols-5 gap-2">
          {[
            {
              bg: "rgb(var(--panel2))", icon: "k_growth",
              value: growth == null ? none : `${Math.abs(Number(growth)).toFixed(1)}%`,
              cls: growth == null ? "text-mute text-[14px]" : "text-ink text-[20px]",
              label: t("نمو المصروفات", "Expense growth"),
              sub: growth == null ? t("مفيش شهر سابق للمقارنة", "no earlier month to compare") : t("مقارنة بالشهر السابق", "vs last month"),
              arrow: growth,
            },
            { bg: "rgb(var(--panel) / .52)", icon: "k_total", value: total === 0 ? none : nfmt(data?.this_month ?? 0), cls: total === 0 ? "text-mute text-[14px]" : "text-ink text-[20px]", label: t("إجمالي المصروفات", "Total expenses"), sub: t("هذا الشهر", "this month") },
            { bg: "rgb(var(--panel) / .52)", icon: "k_approved", value: bs.approved === 0 ? none : nfmt(bs.approved), cls: bs.approved === 0 ? "text-mute text-[14px]" : "text-ok text-[20px]", label: t("مصروفات معتمدة", "Approved"), sub: bs.approved === 0 ? t("مفيش مصروفات معتمدة", "none approved yet") : `${bp.approved}% ${t("من الشهر", "of month")}` },
            { bg: "rgb(var(--panel) / .52)", icon: "k_pending", value: bs.pending === 0 ? none : nfmt(bs.pending), cls: bs.pending === 0 ? "text-mute text-[14px]" : "text-bad text-[20px]", label: t("مصروفات معلقة — مستني موافقة", "Pending - waiting for approval"), sub: bs.pending === 0 ? t("مفيش مصروفات معلقة", "none pending") : `${bp.pending}% ${t("من الشهر", "of month")}` },
            { bg: "rgb(var(--panel) / .52)", icon: "k_paid", value: bs.paid === 0 ? none : nfmt(bs.paid), cls: bs.paid === 0 ? "text-mute text-[14px]" : "text-ink text-[20px]", label: t("مصروفات مدفوعة", "Paid"), sub: bs.paid === 0 ? t("مفيش مصروفات مدفوعة", "none paid yet") : `${bp.paid}% ${t("من الشهر", "of month")}` },
          ].reverse().map((k) => (
            <div key={k.icon} className="flex min-h-0 items-center gap-2 rounded-2xl px-2.5 py-1.5" style={{ background: k.bg }}>
              <Ico src={k.icon} size={38} />
              <div className="min-w-0 flex-1 text-start">
                <div className="flex items-baseline justify-end gap-1">
                  <span className={"num font-extrabold leading-none " + k.cls} dir="ltr">{k.value}</span>
                  {k.arrow != null && <span className={Number(k.arrow) >= 0 ? "text-[10px] text-bad" : "text-[10px] text-ok"}>{Number(k.arrow) >= 0 ? "▲" : "▼"}</span>}
                </div>
                <div className="mt-0.5 truncate text-[10.5px] font-bold text-ink">{k.label}</div>
                <div className="truncate text-[9.5px] text-mute">{k.sub}</div>
              </div>
            </div>
          ))}
        </div>

        {/* charts row */}
        <div className="grid min-h-0 flex-[1.15] grid-cols-[1.15fr_1fr_1fr] gap-2.5">
          <section className={CARD}>
            <PanelHead icon="M4 20h16M7 16V9m5 7V5m5 11v-4" title={t("المصروفات خلال 12 شهر", "Expenses over 12 months")} />
            <div className="px-1 text-[9px] font-bold text-mute">{t("الأرقام تحت المحور = رقم الشهر (1 = يناير)", "numbers under the axis = month (1 = January)")}</div>
            <div ref={chartRef} className="relative min-h-0 flex-1">
              {chartBox.w > 0 && (
                <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} className="absolute inset-0">
                  <defs>
                    <linearGradient id="ag" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="rgb(var(--accent))" stopOpacity="0.32" />
                      <stop offset="100%" stopColor="rgb(var(--accent))" stopOpacity="0.02" />
                    </linearGradient>
                  </defs>
                  {[0, 0.5, 1].map((f, i) => {
                    const y = PADT + f * (H - PADB - PADT);
                    return <g key={i}><line x1={PADL} y1={y} x2={W - 4} y2={y} stroke="rgb(var(--panel2))" strokeWidth="1" /><text x={PADL - 4} y={y + 3} textAnchor="end" fontSize="8" fill="#a29db8">{kfmt(maxMonth * (1 - f))}</text></g>;
                  })}
                  {area && <path d={area} fill="url(#ag)" />}
                  {line && <path d={line} fill="none" stroke="rgb(var(--accent))" strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round" />}
                  {pts.map((p, i) => <circle key={i} cx={p.x} cy={p.y} r="2.1" fill="#fff" stroke="rgb(var(--accent))" strokeWidth="1.5" />)}
                  {months.map((m, i) => (
                    <text key={m.ym} x={pts[i]?.x ?? 0} y={H - 3} textAnchor="middle" fontSize="8.6" fontWeight="700" fill="#a29db8">{Number(m.ym.slice(5, 7))}</text>
                  ))}
                </svg>
              )}
              {empty && <div className="absolute inset-0 grid place-items-center"><div className={WHY}>{t("مفيش حركات في آخر 12 شهر عشان نرسمها", "no movements in the last 12 months to plot")}</div></div>}
            </div>
          </section>

          <section className={CARD}>
            <PanelHead icon="M12 3a9 9 0 109 9h-9z" title={t("المصروفات حسب النوع", "Expenses by type")} />
            <div ref={donutRef} className="flex min-h-0 flex-1 items-center justify-between gap-2">
              <div className="relative shrink-0" style={{ width: dsz, height: dsz }}>
                <svg width={dsz} height={dsz} viewBox={`0 0 ${dsz} ${dsz}`}>
                  <circle cx={dsz / 2} cy={dsz / 2} r={R} fill="none" stroke="rgb(var(--panel2))" strokeWidth="13" />
                  {arcs.map((a, i) => (
                    <circle key={i} cx={dsz / 2} cy={dsz / 2} r={R} fill="none" stroke={a.color} strokeWidth="13"
                      strokeDasharray={a.dash} strokeDashoffset={a.offset} transform={`rotate(-90 ${dsz / 2} ${dsz / 2})`} strokeLinecap="butt" />
                  ))}
                </svg>
                <div className="absolute inset-0 grid place-content-center text-center">
                  <div className="num text-[13px] font-extrabold text-ink" dir="ltr">{total >= 1000 ? (total / 1000).toFixed(1) + "K" : nfmt(total)}</div>
                  <div className="text-[8.5px] text-mute">{t("الإجمالي", "Total")}</div>
                </div>
              </div>
              <div className="flex min-w-0 flex-1 flex-col justify-center gap-[5px]">
                {kinds.length === 0 && <div className={WHY}>{t("لسه مفيش مصروفات متصنفة عشان نقسمها بالنوع", "no categorised expenses to split by type yet")}</div>}
                {kinds.map((k) => (
                  <div key={k.kind} className="flex items-center justify-between gap-1">
                    <span className="rounded-full px-1.5 py-[1px] text-[9.5px] font-bold text-white" style={{ background: KIND_COLOR[k.kind] ?? "rgb(var(--accent))" }} dir="ltr">{k.pct}%</span>
                    <span className="truncate text-[10.5px] font-bold text-ink">{t(KIND_AR[k.kind] ?? k.kind, KIND_EN[k.kind] ?? k.kind)}</span>
                  </div>
                ))}
              </div>
            </div>
          </section>

          <section className={CARD}>
            <PanelHead icon="M12 3l2.6 5.6 6.1.8-4.5 4.2 1.2 6-5.4-3-5.4 3 1.2-6L3.3 9.4l6.1-.8z" title={t("أكتر بنود المصروفات", "Top expense items")} />
            <div className="flex min-h-0 flex-1 flex-col justify-around gap-[6px]">
              {top.length === 0 && <div className={WHY}>{t("لسه مفيش بنود مصروفات مسجلة عشان نرتبها", "no expense items recorded to rank yet")}</div>}
              {top.map((x, i) => (
                <div key={x.name} className="flex items-center gap-2">
                  <span className="num w-[42px] shrink-0 text-[10px] font-bold text-ink" dir="ltr">{nfmt(x.total)}</span>
                  <div className="h-[7px] min-w-0 flex-1 overflow-hidden rounded-full bg-panel2">
                    <div className="h-full rounded-full" style={{ width: `${Math.max(4, (Number(x.total) / maxTop) * 100)}%`, background: ["rgb(var(--accent))", "#185aee", "#22b573", "#f5b12a", "rgb(var(--accent))"][i % 5] }} />
                  </div>
                  <span className="w-[92px] shrink-0 truncate text-[10.5px] font-bold text-ink">{x.name}</span>
                </div>
              ))}
            </div>
          </section>
        </div>

        {/* bottom: tiles + table */}
        <div className="grid min-h-0 flex-[1.05] grid-cols-2 gap-2.5">
          <div ref={tileRef} className="grid min-h-0 grid-cols-4 grid-rows-2 gap-2">
            {TILES.map((x) => (
              <button key={x.icon} type="button" data-exp-tile={x.href} disabled={x.soon} aria-disabled={x.soon || undefined}
                onClick={x.soon ? undefined : () => router.push(x.href)} title={t(x.ar, x.en) + (x.soon ? " — " + t("قريباً", "Soon") : "")}
                className={"flex min-h-0 flex-col items-center justify-center gap-1 rounded-2xl border border-line bg-panel px-1 py-1.5 " + (x.soon ? "cursor-not-allowed opacity-45" : "hover:bg-panel2")}>
                <Ico src={x.icon} size={tileIcon} />
                <span className="text-center text-[9.5px] font-bold leading-tight text-ink">{t(x.ar, x.en)}</span>
                {x.soon && <span className="rounded-md bg-panel2 px-1 py-[1px] text-[8px] font-bold text-[#6b6683]">{t("قريباً", "Soon")}</span>}
              </button>
            ))}
          </div>

          <section className={CARD}>
            <div className="mb-1.5 flex flex-none items-center justify-between">
              <div className="flex items-center gap-1.5">
                <h2 className="text-[13px] font-extrabold text-ink">{t("آخر حركات المصروفات", "Recent expense movements")}</h2>
                <svg viewBox="0 0 24 24" className="h-[14px] w-[14px] text-ink" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round"><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></svg>
              </div>
              <button type="button" onClick={() => router.push("/expenses/list")} className="text-[10.5px] font-bold text-ink hover:underline">{t("عرض الكل ←", "View all →")}</button>
            </div>
            <div className="min-h-0 flex-1 overflow-auto">
              <table className="w-full text-[11px]">
                <thead className="sticky top-0 z-10 bg-panel2 text-[10px] text-mute">
                  <tr className="border-b border-line">
                    <th className="py-1 text-start font-bold">{t("التاريخ", "Date")}</th>
                    <th className="py-1 text-start font-bold">{t("المستفيد", "Beneficiary")}</th>
                    <th className="py-1 text-start font-bold">{t("البند", "Category")}</th>
                    <th className="py-1 text-end font-bold">{t("المبلغ", "Amount")}</th>
                    <th className="py-1 text-center font-bold">{t("الحالة", "Status")}</th>
                    <th className="py-1 text-center font-bold">{t("طباعة", "Print")}</th>
                  </tr>
                </thead>
                <tbody>
                  {recent.map((r) => (
                    <tr key={r.id} className="border-b border-line last:border-0">
                      <td className="num py-[5px] text-[#6b6683]" dir="ltr">{day(r.date)}</td>
                      <td className="py-[5px] text-[#6b6683]"><div className="truncate">{r.beneficiary || r.code}</div></td>
                      <td className="py-[5px] font-bold text-ink"><div className="truncate">{r.category || r.title}</div></td>
                      <td className="num py-[5px] text-end font-extrabold text-ink" dir="ltr">{nfmt(r.amount)}</td>
                      <td className="py-[5px] text-center">
                        <span className={"inline-block rounded-md px-2 py-[2px] text-[9.5px] font-bold " + (ST_CLS[r.pay_status] ?? ST_CLS.paid)}>{t(ST_AR[r.pay_status] ?? "مدفوع", ST_EN[r.pay_status] ?? "Paid")}</span>
                      </td>
                      <td className="py-[5px]">
                        <div className="flex items-center justify-center gap-1">
                          <button type="button" title={t("طباعة سند A4", "Print A4 voucher")}
                            onClick={() => window.open(`/print/expenses/${r.id}`, "_blank")}
                            className="grid h-5 w-5 place-items-center rounded border border-line text-ink hover:bg-panel2">
                            <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M7 9V4h10v5M7 19h10v-5H7zM5 9h14a2 2 0 012 2v5h-4" /></svg>
                          </button>
                          {admin && (
                            <button type="button" title={t("تعديل المصروف", "Edit expense")}
                              onClick={() => router.push(`/expenses/${r.id}/edit`)}
                              className="grid h-5 w-5 place-items-center rounded border border-line text-ink hover:bg-panel2">
                              <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M4 20h4l10-10-4-4L4 16zM14 6l4 4" /></svg>
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                  {recent.length === 0 && <tr><td colSpan={6} className="py-6 text-center text-[11px] text-mute">{t("مفيش مصروفات مسجلة بعد، ابدأ بتسجيل أول مصروف", "No expenses yet, start by recording the first one")}</td></tr>}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}

/** الحاجز المالي: الشاشة دي بتتعرض بس لو الصلاحية موجودة، وإلا «مالكش صلاحية». */
export default function ExpensesDashboard() {
  return <Guard perm="expenses.view" what={{ ar: "المصروفات", en: "expenses" }}><ExpensesDashboardBody /></Guard>;
}
