"use client";
import Link from "next/link";
import Guard from "@/components/Guard";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { useAsync } from "@/components/ui";
import { n, num } from "@/lib/format";
import { REFICON } from "@/lib/reficon";

type Summary = { total: number; cash: number; bank: number; electronic: number; opening_today: number; receipts_today: number; payments_today: number; net_today: number; balance_now: number; receipts_count: number; payments_count: number };
type Move = { id: number; date: string; time: string; kind: "in" | "out"; memo: string; amount: number; method: string; account_code: string; source_type: string; branch: string };
type Day = { date: string; in: number; out: number };

const I = ({ d, className }: { d: string; className?: string }) => <svg viewBox="0 0 24 24" className={className ?? "h-5 w-5"} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>;
const IC = {
  wallet: "M3 7h16a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2zM3 7l2-3h11l2 3M16 13h3",
  chart: "M4 19V5M4 19h16M8 16v-5m4 5V8m4 8v-3",
  bars: "M5 20V10m5 10V4m5 16v-7",
  clock: "M12 21a9 9 0 100-18 9 9 0 000 18zM12 7v5l3 2",
  list: "M4 6h16M4 12h16M4 18h16",
  arrowUp: "M12 19V5m-6 6l6-6 6 6",
  arrowDown: "M12 5v14m6-6l-6 6-6-6",
  cal: "M4 6h16v14H4zM8 3v4M16 3v4M4 10h16",
  branch: "M4 21V8l8-5 8 5v13M9 21v-6h6v6",
  trend: "M4 17l6-6 4 4 6-7",
  coins: "M9 6c3 0 5 1 5 2s-2 2-5 2-5-1-5-2 2-2 5-2zM4 8v4c0 1 2 2 5 2s5-1 5-2V8M10 14c3 0 5 1 5 2s-2 2-5 2-5-1-5-2 2-2 5-2zM20 10v4",
};

const nf2 = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fmt2 = (x: number) => nf2.format(Number(x ?? 0));
const arDate = (iso: string) => { const [y, m, d] = iso.split("-"); return `${d}/${m}/${y}`; };
const arShort = (iso: string) => { const [, m, d] = iso.split("-"); return `${d}/${m}`; };
const dayName = (iso: string) => new Date(iso + "T00:00:00").toLocaleDateString("ar-EG", { weekday: "long" });
const niceStep = (x: number) => { if (x <= 0) return 1; const p = Math.pow(10, Math.floor(Math.log10(x))); for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= x) return m * p; return 10 * p; };
const axisLabel = (v: number) => v >= 1000000 ? (v / 1000000).toFixed(v % 1000000 ? 1 : 0) + "M" : v >= 1000 ? (v / 1000).toFixed(v % 1000 ? 1 : 0) + "K" : String(Math.round(v));
// أسماء طرق الدفع بتيجي من الداتابيز وممكن تكون إنجليزي (Cash / Vodafone / Return / deposit).
// الشاشة عربية، فبنترجم المعروف وما بنسيبش إنجليزي في جدول الحركة.
const METHOD_AR: Record<string, string> = {
  cash: "نقداً", "cash on hand": "نقداً", vodafone: "فودافون كاش", "vodafone cash": "فودافون كاش",
  bank: "تحويل بنكي", "bank transfer": "تحويل بنكي", card: "بطاقة", visa: "بطاقة", instapay: "إنستاباي",
  return: "مرتجع", refund: "مرتجع", deposit: "إيداع", "deposit_cash": "إيداع كاش", withdraw_cash: "سحب كاش",
  transfer: "تحويل", cheque: "شيك", check: "شيك",
};
const methodAr = (code: string, name: string) => {
  const fixed = code === "1000" ? "نقداً" : code === "1010" ? "محفظة" : code === "1100" || code === "1110" ? "تحويل بنكي" : "";
  if (fixed) return fixed;
  return METHOD_AR[String(name ?? "").trim().toLowerCase()] ?? name;
};

/** Amount only — his rule: no currency label next to numbers on screen. */
function Money({ v, size = 14, light }: { v: number; size?: number; light?: boolean }) {
  const txt = fmt2(v);
  // long amounts shrink so they never run past the card or under the arrow
  const fs = size;
  return <span className="inline-flex items-baseline justify-center gap-1 whitespace-nowrap" dir="ltr">
    <span className={"num font-black " + (light ? "text-white" : "text-ink")} style={{ fontSize: fs }}>{txt}</span>
  </span>;
}

function BalanceCard({ label, value, img, w, h, tone }: { label: string; value: number; img: string; w: number; h: number; tone: "total" | "cash" | "bank" | "electronic" }) {
  const bg = tone === "total" ? "linear-gradient(135deg,rgb(var(--accent)),rgb(var(--accent)))" : tone === "cash" ? "var(--tint-cash)" : tone === "bank" ? "var(--tint-bank)" : "var(--tint-wallet)";
  const line = tone === "total" ? "rgb(var(--mute))" : tone === "cash" ? "#f07a3c" : tone === "bank" ? "#2fa86a" : "rgb(var(--accent))";
  const border = tone === "total" ? "transparent" : tone === "cash" ? "var(--tint-cash-line)" : tone === "bank" ? "var(--tint-bank-line)" : "var(--tint-wallet-line)";
  return <div className="relative rounded-2xl border px-3 py-2.5 shadow-sm" style={{ background: bg, borderColor: border }} data-balance={tone}>
    {tone === "total" && <img src={REFICON["c-arrow"]} alt="" aria-hidden className="absolute start-1 top-1/2 -translate-y-1/2 opacity-90" style={{ width: 56, height: 56 }} />}
    <div className="flex items-center justify-end gap-1.5">
      <span className={"text-[13px] font-black leading-5 " + (tone === "total" ? "text-white" : "text-ink")}>{label}</span>
      <img src={img} alt="" aria-hidden style={{ width: w, height: h }} />
    </div>
    <div className={"mt-1 text-center " + (tone === "total" ? "pe-2 ps-[60px] overflow-hidden" : "")} data-balance-amount><Money v={value} size={22} light={tone === "total"} /></div>
    <div className="mx-auto mt-2 h-[3px] w-[46%] rounded-full" style={{ background: `linear-gradient(90deg, ${line} 0%, ${line} 70%, transparent 100%)` }} />
  </div>;
}


/** Tile glyphs drawn to the reference's shapes: crisp at any zoom, same silhouettes and purple. */
function TileGlyph({ k, size = 34 }: { k: string; size?: number }) {
  const P = "rgb(var(--accent))";
  const common = { width: size, height: size, viewBox: "0 0 40 40" } as const;
  if (k === "safe") return <svg {...common}><rect x="4" y="5" width="32" height="27" rx="4" fill={P} opacity=".22" /><rect x="4" y="5" width="32" height="27" rx="4" fill="none" stroke={P} strokeWidth="2.4" /><circle cx="20" cy="18" r="7" fill="none" stroke={P} strokeWidth="2.4" /><circle cx="20" cy="18" r="2" fill={P} /><rect x="10" y="34" width="20" height="2.6" rx="1.3" fill={P} /></svg>;
  if (k === "cashin") return <svg {...common}><circle cx="20" cy="20" r="16" fill={P} /><path d="M20 11v13m-5.5-5.5L20 25l5.5-6" fill="none" stroke="#fff" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" /></svg>;
  if (k === "move") return <svg {...common}><path d="M8 14h17l-4-4" fill="none" stroke={P} strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" /><path d="M32 26H15l4 4" fill="none" stroke={P} strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" /></svg>;
  if (k === "exp") return <svg {...common}><rect x="9" y="5" width="22" height="30" rx="3" fill={P} /><path d="M14 13h12M14 19h12M14 25h8" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" /></svg>;
  if (k === "shift") return <svg {...common}><circle cx="20" cy="20" r="16" fill={P} /><path d="M12 20.5l5.5 5.5L28 15" fill="none" stroke="#fff" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" /></svg>;
  return <svg {...common}><circle cx="20" cy="20" r="14" fill="none" stroke={P} strokeWidth="3" /><path d="M20 6a14 14 0 0 1 12 8l-12 6z" fill={P} opacity=".55" /><path d="M20 6v14l12-6" fill="none" stroke={P} strokeWidth="2.4" strokeLinejoin="round" /></svg>;
}

function Tile({ href, label, sub, glyph }: { href: string; label: string; sub: string; glyph: string }) {
  return <Link href={href} className="flex items-center gap-2.5 rounded-2xl border border-line bg-panel px-2.5 py-2 shadow-sm transition hover:border-accent" data-tile>
    <span className="grid h-[38px] w-[38px] shrink-0 place-items-center"><TileGlyph k={glyph} /></span>
    <span className="min-w-0"><span className="block truncate text-[14px] font-black text-ink">{label}</span>
      <span className="block truncate text-[10.5px] font-semibold text-mute">{sub}</span></span>
  </Link>;
}

/** Panel header: purple bar, title on the right, the icon at the outer (right) edge, as in the design. */
function PanelHead({ title, icon, light }: { title: string; icon: string; light?: boolean }) {
  if (light) return <div className="rounded-t-2xl px-4 py-2.5" style={{ background: "var(--tint-wallet)" }}>
    <span className="flex items-center justify-end gap-2 text-[13.5px] font-black" style={{ color: "rgb(var(--accent))" }}><I d={icon} className="h-4 w-4" />{title}</span>
  </div>;
  return <div className="rounded-t-2xl px-4 py-2.5 text-white" style={{ background: "linear-gradient(90deg,rgb(var(--accent)),rgb(var(--accent)))" }}>
    <span className="flex items-center justify-end gap-2 text-[13.5px] font-black"><I d={icon} className="h-4 w-4" />{title}</span>
  </div>;
}

function TreasuryBody() {
  const { t } = useApp();
  const days = 5;
  const tz = -new Date().getTimezoneOffset();  // the shop's own day, the same number the home screen sends
  const sum = useAsync<Summary>(() => api("treasury/summary", { query: { tz } }), []);
  const moves = useAsync<Move[]>(() => api("treasury/movements", { query: { limit: 5 } }), []);
  const daily = useAsync<Day[]>(() => api("treasury/daily", { query: { days, tz } }), []);
  const s = sum.data;
  const bars = useMemo(() => daily.data ?? [], [daily.data]);
  const peak = Math.max(1, ...bars.map((d) => Math.max(Number(d.in), Number(d.out))));
  const scale = peak <= 1 ? 3 : niceStep(peak / 3) * 3;
  const _n = new Date(); const today = `${_n.getFullYear()}-${String(_n.getMonth() + 1).padStart(2, "0")}-${String(_n.getDate()).padStart(2, "0")}`;  // his own day, not UTC
  const slot = 262 / Math.max(1, bars.length);

  return <div className="mx-auto w-full max-w-7xl px-3 pb-2 pt-3">
    <div className="mb-2 flex flex-wrap items-end justify-between gap-3">
      <div>
        <div className="flex items-center justify-end gap-2">
          <h1 className="text-[21px] font-extrabold leading-6 text-ink">{t("الخزينة", "Treasury")}</h1>
          <span className="grid h-9 w-9 place-items-center rounded-xl text-white shadow-sm" style={{ background: "linear-gradient(135deg,rgb(var(--accent)),rgb(var(--accent)))" }}><I d={IC.wallet} className="h-[19px] w-[19px]" /></span>
        </div>
        <p className="mt-0.5 text-[11.5px] font-semibold text-mute">{t("إدارة العمليات المالية ومتابعة أرصدة الخزائن", "Cash operations and balances")}</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Link href="/accounting" className="flex items-center gap-2 rounded-xl px-4 py-1.5 text-[12.5px] font-black text-white shadow-lg shadow-indigo-900/20" style={{ background: "linear-gradient(90deg,rgb(var(--accent)),rgb(var(--accent)))" }} data-report>
          {t("عرض التقرير", "View report")}<I d={IC.bars} className="h-4 w-4" /></Link>
        <span className="flex items-center gap-2 rounded-xl border border-line bg-panel px-3 py-1.5 text-[12.5px] font-bold text-ink" data-range>
          <I d={IC.cal} className="h-4 w-4 text-mute" /><span dir="ltr" className="num">{arDate(bars[0]?.date ?? today)} - {arDate(bars[bars.length - 1]?.date ?? today)}</span>
        </span>
        <span className="flex items-center gap-2 rounded-xl border border-line bg-panel px-3 py-1.5 text-[12.5px] font-bold text-ink">
          <I d={IC.branch} className="h-4 w-4 text-mute" />{t("الفرع الرئيسي", "Main branch")}
        </span>
      </div>
    </div>

    <div className="grid gap-2.5 sm:grid-cols-2 xl:grid-cols-4">
      <BalanceCard label={t("إجمالي رصيد الخزينة", "Total treasury balance")} value={n(s?.total)} img={REFICON["c-coins"]} w={18} h={32} tone="total" />
      <BalanceCard label={t("رصيد النقدية", "Cash balance")} value={n(s?.cash)} img={REFICON["c-cash"]} w={40} h={40} tone="cash" />
      <BalanceCard label={t("رصيد الحسابات البنكية", "Bank accounts balance")} value={n(s?.bank)} img={REFICON["c-bank"]} w={40} h={40} tone="bank" />
      <BalanceCard label={t("رصيد المحافظ الإلكترونية", "Electronic wallets")} value={n(s?.electronic)} img={REFICON["c-wallet"]} w={43} h={40} tone="electronic" />
    </div>

    <div className="mt-2.5 grid gap-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
      <Tile href="/treasury/accounts" label={t("إدارة الخزائن", "Manage cash boxes")} sub={t("إضافة / تعديل / تعطيل خزينة", "Add, edit, disable")} glyph="safe" />
      <Tile href="/accounting?tab=vouchers" label={t("سندات القبض", "Receipt vouchers")} sub={t("سند قبض / صرف", "Receipt and payment vouchers")} glyph="cashin" />
      <Tile href="/treasury/transfer" label={t("التحويلات المالية", "Transfers")} sub={t("تحويل بين الخزائن", "Between cash boxes")} glyph="move" />
      <Tile href="/expenses" label={t("المصروفات", "Expenses")} sub={t("مصروفات متنوعة", "Misc expenses")} glyph="exp" />
      <Tile href="/shift" label={t("إغلاق الوردية", "Close shift")} sub={t("مطابقة الرصيد اليومي", "Daily reconciliation")} glyph="shift" />
      <Tile href="/treasury/moves" label={t("حركة الخزينة", "Treasury movements")} sub={t("عرض جميع الحركات", "All movements")} glyph="treas" />
    </div>

    <div className="mt-2.5 grid items-stretch gap-2.5 xl:h-[330px] xl:grid-cols-[minmax(0,1.12fr)_minmax(0,2.5fr)_minmax(0,1.7fr)]">
      <section className="flex h-full flex-col overflow-hidden rounded-2xl border border-line bg-panel" data-today>
        <PanelHead title={t("ملخص اليوم", "Today's summary")} icon={IC.cal} light />
        <div className="min-h-0 flex-1 overflow-y-auto px-3 py-2">
          <div className="flex items-center justify-between gap-2 border-b border-line pb-1.5">
            <div className="min-w-0 text-start">
              <span className="flex items-center gap-1.5 whitespace-nowrap text-[11.5px] font-black text-ink"><I d={IC.arrowUp} className="h-3.5 w-3.5 text-ok" />{t("إجمالي المقبوضات", "Total receipts")}</span>
              <span className="block text-[10px] font-semibold leading-3 text-mute">{num(n(s?.receipts_count))} {t("عملية", "entries")}</span>
            </div>
            <span className="min-w-0 shrink" data-today-in><Money v={n(s?.receipts_today)} size={13} /></span>
          </div>
          <div className="flex items-center justify-between gap-2 border-b border-line py-1.5">
            <div className="min-w-0 text-start">
              <span className="flex items-center gap-1.5 whitespace-nowrap text-[11.5px] font-black text-ink"><I d={IC.arrowDown} className="h-3.5 w-3.5 text-bad" />{t("إجمالي المدفوعات", "Total payments")}</span>
              <span className="block text-[10px] font-semibold leading-3 text-mute">{num(n(s?.payments_count))} {t("عملية", "entries")}</span>
            </div>
            <span className="min-w-0 shrink" data-today-out><Money v={n(s?.payments_today)} size={13} /></span>
          </div>
          <div className="flex items-center justify-between gap-2 py-1.5">
            <span className="flex items-center gap-1.5 whitespace-nowrap text-[11.5px] font-black text-ink"><I d={IC.trend} className="h-3.5 w-3.5 text-ink" />{t("صافي الحركة", "Net movement")}</span>
            <span className="min-w-0 shrink text-ok" data-today-net><Money v={n(s?.net_today)} size={14} /></span>
          </div>
          <div className="mt-1.5 rounded-xl border border-line px-2 py-1 text-center" style={{ background: "var(--tint-wallet)" }}>
            <span className="flex items-center justify-center gap-1.5 text-[11.5px] font-black text-ink">{t("الرصيد الافتتاحي", "Opening balance")}</span>
            <div className="mt-0.5" data-opening><Money v={n(s?.opening_today)} size={15} /></div>
          </div>
          <div className="mt-1.5 rounded-xl px-2 py-1 text-center text-white" style={{ background: "linear-gradient(135deg,rgb(var(--accent)),rgb(var(--accent)))" }}>
            <span className="flex items-center justify-center gap-1.5 text-[11.5px] font-black text-white">{t("الرصيد الحالي", "Current balance")}<span className="text-white/70"><I d={IC.coins} className="h-3.5 w-3.5" /></span></span>
            <div className="mt-0.5" data-current><Money v={n(s?.balance_now)} size={15} light /></div>
          </div>
        </div>
      </section>

      <section className="flex h-full flex-col overflow-hidden rounded-2xl border border-line bg-panel" data-latest>
        <PanelHead title={t("آخر حركات الخزينة", "Latest treasury movements")} icon={IC.list} />
        <div className="min-h-0 flex-1 overflow-auto">
          <table className="tgrid">
            <thead className="sticky top-0 z-10" style={{ background: "rgb(var(--panel))" }}><tr>
              <th>{t("النوع", "Type")}</th><th>{t("البيان", "Description")}</th><th>{t("المبلغ", "Amount")}</th>
              <th>{t("طريقة الدفع", "Method")}</th><th>{t("التاريخ", "Date")}</th><th>{t("الفرع", "Branch")}</th></tr></thead>
            <tbody>
              {(moves.data ?? []).length === 0 && <tr><td colSpan={6} className="py-8 text-center text-sm font-semibold text-mute">{t("مفيش حركات لسه", "No movements yet")}</td></tr>}
              {(moves.data ?? []).map((m) => <tr key={m.id} data-move>
                <td><span className={"inline-block rounded-md px-2 py-0.5 text-[11px] font-black " + (m.kind === "in" ? "bg-ok/15 text-ok" : "bg-bad/15 text-bad")}>{m.kind === "in" ? t("مقبوض", "In") : t("مصروف", "Out")}</span></td>
                <td className="truncate">{m.memo}</td>
                <td className="num" dir="ltr">{m.kind === "in" ? fmt2(m.amount) : "-" + fmt2(m.amount)}</td>
                <td>{methodAr(m.account_code, m.method)}</td>
                <td><span className="num" dir="ltr">{arDate(m.date)}{m.time ? " " + m.time : ""}</span></td>
                <td>{m.branch || "—"}</td></tr>)}
            </tbody>
          </table>
        </div>
        <div className="flex justify-end px-3 py-1.5">
          <Link href="/treasury/moves" className="inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-[12px] font-black text-white" style={{ background: "rgb(var(--accent))" }} data-all-moves>
            <span className="text-[14px] leading-none">›</span>{t("عرض كل الحركات", "Show all movements")}</Link>
        </div>
      </section>

      <section className="flex h-full flex-col overflow-hidden rounded-2xl border border-line bg-panel" data-chart>
        <PanelHead title={t("حركة الخزينة خلال الفترة", "Treasury movement over the period")} icon={IC.bars} />
        <div className="flex items-center justify-center gap-4 pt-2 text-[11.5px] font-bold text-mute">
          <span className="flex items-center gap-1.5">{t("مدفوعات", "Out")}<span className="h-2.5 w-2.5 rounded-full bg-bad" /></span>
          <span className="flex items-center gap-1.5">{t("مقبوضات", "In")}<span className="h-2.5 w-2.5 rounded-full bg-ok" /></span>
        </div>
        <div className="flex flex-1 items-center justify-center px-2 pb-1 pt-1">
          <svg viewBox="0 0 300 196" className="h-[196px] w-full" role="img" aria-label="chart">
            <rect x="30" y="6" width="266" height="146" rx="4" fill="color-mix(in srgb, rgb(var(--panel)) 82%, rgb(var(--accent)) 18%)" />
            {[0, 1, 2, 3].map((i) => <line key={i} x1="30" x2="296" y1={6 + i * (146 / 3)} y2={6 + i * (146 / 3)} stroke="rgb(var(--panel))" strokeWidth="1.5" />)}
            {bars.map((d, i) => <line key={"v" + d.date} x1={30 + i * slot} x2={30 + i * slot} y1="6" y2="152" stroke="rgb(var(--panel))" strokeWidth="1.5" />)}
            {[0, 1, 2, 3].map((i) => <text key={"y" + i} x="26" y={10 + i * (146 / 3)} textAnchor="end" fontSize="9.5" fontWeight="800" fill="rgb(var(--ink))">{axisLabel((scale * (3 - i)) / 3)}</text>)}
            {bars.map((d, i) => {
              const x = 30 + i * slot;
              const hin = Math.max(2, (Number(d.in) / scale) * 146); const hout = Math.max(2, (Number(d.out) / scale) * 146);
              return <g key={d.date}>
                <rect x={x + slot * 0.28} y={152 - hin} width={slot * 0.2} height={hin} rx="2" fill="#34a853" />
                <rect x={x + slot * 0.52} y={152 - hout} width={slot * 0.2} height={hout} rx="2" fill="#ea4335" />
                <text x={x + slot * 0.5} y={170} textAnchor="middle" fontSize="9.5" fontWeight="800" fill="rgb(var(--ink))">{dayName(d.date)}</text>
                <text x={x + slot * 0.5} y={186} textAnchor="middle" fontSize="9.5" fontWeight="800" fill="rgb(var(--ink))">{arShort(d.date)}</text>
              </g>;
            })}
          </svg>
        </div>
      </section>
    </div>

    <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-2 text-[11.5px] font-bold text-mute" data-statusbar>
      <span className="flex items-center gap-1.5 text-ok"><span className="grid h-4 w-4 place-items-center rounded-full bg-ok/20 text-[10px]">✓</span>{t("النظام يعمل بشكل طبيعي", "System running normally")}</span>
      <span className="flex items-center gap-1.5"><I d={IC.clock} className="h-3.5 w-3.5" />{t("آخر تحديث", "Last update")}: <span className="num" dir="ltr">{new Date().toLocaleDateString("en-GB")} {new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}</span></span>
    </div>
  </div>;
}

/** الحاجز المالي: الشاشة دي بتتعرض بس لو الصلاحية موجودة، وإلا «مالكش صلاحية». */
export default function Treasury() {
  return <Guard perm="accounting.view" what={{ ar: "الخزينة", en: "the treasury" }}><TreasuryBody /></Guard>;
}
