"use client";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { money, num } from "@/lib/format";
import { useAsync } from "@/components/ui";

type Day = { day: string; net: string | null; profit?: string | null };
const PERIODS: [string, string, string][] = [["today", "اليوم", "Today"], ["yesterday", "أمس", "Yesterday"], ["week", "آخر 7 أيام", "Last 7 days"], ["month", "هذا الشهر", "This month"], ["d30", "آخر 30 يوم", "Last 30 days"]];
const PAY_COL = ["#4f86f0", "rgb(var(--accent))", "#f2a93b", "#2fb7a0", "#e06a8c"];
const nf0 = (v: number) => num(Math.round(v));

function IconWallet() { return <svg viewBox="0 0 64 64" className="h-16 w-16"><defs><linearGradient id="hw1" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#6aa5ff" /><stop offset="1" stopColor="#2f5fd8" /></linearGradient></defs><rect x="6" y="14" width="46" height="36" rx="8" fill="#9fc2ff" /><rect x="6" y="20" width="50" height="34" rx="9" fill="url(#hw1)" /><rect x="38" y="31" width="22" height="13" rx="6.5" fill="#fff" opacity=".95" /><circle cx="46" cy="37.5" r="2.6" fill="#2f5fd8" /></svg>; }
function IconCoins() { return <svg viewBox="0 0 64 64" className="h-16 w-16"><defs><linearGradient id="hc1" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#ffd666" /><stop offset="1" stopColor="#e69a1c" /></linearGradient></defs>{[46, 38, 30].map((y, i) => <g key={y}><ellipse cx={22 + (i % 2) * 4} cy={y + 6} rx="16" ry="6" fill="#c9840f" /><rect x={6 + (i % 2) * 4} y={y} width="32" height="6" fill="url(#hc1)" /><ellipse cx={22 + (i % 2) * 4} cy={y} rx="16" ry="6" fill="#ffe28a" /></g>)}{[44, 36].map((y, i) => <g key={y}><ellipse cx="46" cy={y + 5} rx="12" ry="4.6" fill="#c9840f" /><rect x="34" y={y} width="24" height="5" fill="url(#hc1)" /><ellipse cx="46" cy={y} rx="12" ry="4.6" fill="#ffe28a" /></g>)}</svg>; }
function IconPrinter() { return <svg viewBox="0 0 64 64" className="h-16 w-16"><rect x="14" y="8" width="36" height="22" rx="4" fill="#fff" stroke="rgb(var(--mute))" strokeWidth="2" /><path d="M21 15h22M21 21h22" stroke="rgb(var(--mute))" strokeWidth="2.4" strokeLinecap="round" /><rect x="6" y="28" width="52" height="22" rx="8" fill="rgb(var(--accent))" /><rect x="6" y="28" width="52" height="8" rx="4" fill="rgb(var(--accent))" /><rect x="16" y="44" width="32" height="14" rx="3" fill="#fff" stroke="rgb(var(--mute))" strokeWidth="2" /><path d="M22 50h20M22 54h14" stroke="rgb(var(--mute))" strokeWidth="2" strokeLinecap="round" /></svg>; }
function IconBox() { return <svg viewBox="0 0 64 64" className="h-16 w-16"><defs><linearGradient id="hb1" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#f6bd7a" /><stop offset="1" stopColor="#d98a3d" /></linearGradient></defs><path d="M32 14l22 9v22l-22 10-22-10V23z" fill="url(#hb1)" /><path d="M32 14l22 9-22 9-22-9z" fill="#fbd5a1" /><path d="M32 32v23" stroke="#c07a2e" strokeWidth="2" /><path d="M26 18l22 9v7l-6-2.4v-6l-22-9z" fill="#e8b676" opacity=".7" /><path d="M32 4l14 24H18z" fill="#f5a623" stroke="#fff" strokeWidth="2.5" strokeLinejoin="round" transform="translate(0 0) scale(.62) translate(30 6)" /><text x="32.4" y="27" textAnchor="middle" fontSize="10" fontWeight="900" fill="#fff">!</text></svg>; }

function relTime(at: string, t: (a: string, e: string) => string) {
  const m = Math.max(0, Math.round((Date.now() - new Date(at).getTime()) / 60000));
  if (m < 1) return t("الآن", "now");
  if (m < 60) return t(`منذ ${num(m)} ${m === 1 ? "دقيقة" : m === 2 ? "دقيقتين" : m <= 10 ? "دقائق" : "دقيقة"}`, `${num(m)} min ago`);
  const h = Math.round(m / 60); if (h < 24) return t(`منذ ${num(h)} ${h === 1 ? "ساعة" : h === 2 ? "ساعتين" : h <= 10 ? "ساعات" : "ساعة"}`, `${num(h)} h ago`);
  const d = Math.round(h / 24); return t(`منذ ${num(d)} ${d === 1 ? "يوم" : d === 2 ? "يومين" : d <= 10 ? "أيام" : "يوم"}`, `${num(d)} d ago`);
}

export function HomeChart({ data: raw, tab, lang }: { data: Day[]; tab: string; lang: string }) {
  const [hov, setHov] = useState<number | null>(null);
  // الترتيب ثابت: الأقدم على اليمين والأحدث على الشمال (زي قراية التاريخ في العربي).
  // كان بييجي من السيرفر من الأحدث للأقدم، فالشكل كان بيبدأ بالنهاردة.
  const data = [...raw].sort((a, b) => (a.day < b.day ? 1 : a.day > b.day ? -1 : 0));
  const vals = data.map((d) => Number(d.net ?? 0));      // المبيعات
  const prof = data.map((d) => Number(d.profit ?? 0));   // الربح
  const total = vals.reduce((a, b) => a + b, 0);
  const mx0 = Math.max(1, ...vals, ...prof), step = Math.pow(10, Math.floor(Math.log10(mx0))); const mx = Math.ceil(mx0 / step) * step;
  const W = 640, H = 118, L = 40, R = 10, T = 16, B = 20, iw = W - L - R, ih = H - T - B;
  const x = (i: number) => L + (data.length <= 1 ? iw / 2 : (i / (data.length - 1)) * iw), y = (v: number) => T + ih - (v / mx) * ih;
  // منحنى ناعم (catmull-rom → bezier) لكل سلسلة، ونفس الكود للخطين عشان يطلعوا بنفس الطبع.
  const spline = (ys: number[]) => {
    const pts = ys.map((v, i) => [x(i), y(v)] as [number, number]);
    let d = pts.length ? `M${pts[0][0]},${pts[0][1]}` : "";
    for (let i = 0; i < pts.length - 1; i++) { const p0 = pts[i - 1] ?? pts[i], p1 = pts[i], p2 = pts[i + 1], p3 = pts[i + 2] ?? p2; const c = 0.18; const lo = Math.min(p1[1], p2[1]), hi = Math.max(p1[1], p2[1]), cl = (v: number) => Math.min(hi, Math.max(lo, v)); d += ` C${p1[0] + (p2[0] - p0[0]) * c},${cl(p1[1] + (p2[1] - p0[1]) * c)} ${p2[0] - (p3[0] - p1[0]) * c},${cl(p2[1] - (p3[1] - p1[1]) * c)} ${p2[0]},${p2[1]}`; }
    return { d, pts };
  };
  const S = spline(vals), P = spline(prof);
  const d = S.d, pts = S.pts, dP = P.d, ptsP = P.pts;
  const area = pts.length ? `${d} L${pts[pts.length - 1][0]},${T + ih} L${pts[0][0]},${T + ih}Z` : "";
  const peak = vals.indexOf(Math.max(...vals, 0)); const act = Math.max(0, hov ?? peak);
  const lbl = (s: string) => tab === "week" ? new Intl.DateTimeFormat(lang === "ar" ? "ar-EG" : "en-US", { weekday: "long" }).format(new Date(s + "T12:00:00")) : String(Number(s.slice(8)));
  const every = data.length > 12 ? Math.ceil(data.length / 10) : 1;
  const ticks = [0, mx / 2, mx];
  const kfmt = (v: number) => v >= 1000 ? `${nf0(v / 1000)}K` : nf0(v);
  const dayLabel = (i: number) => {
    const dd = data[i]; if (!dd) return "";
    const d0 = new Date(dd.day + "T12:00:00");
    return new Intl.DateTimeFormat(lang === "ar" ? "ar-EG" : "en-US", { day: "numeric", month: "short" }).format(d0);
  };
  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;         // إحداثيات الـviewBox
    let best = 0, bd = Infinity;
    for (let i = 0; i < data.length; i++) { const dd = Math.abs(x(i) - px); if (dd < bd) { bd = dd; best = i; } }
    if (best !== hov) setHov(best);                              // مش بنعمل state في كل حركة
  };
  const hasData = vals.some((v) => v !== 0) || prof.some((v) => v !== 0);
  const tipX = Math.min(W - 62, Math.max(L + 58, pts[act]?.[0] ?? W / 2));
  const tipY = Math.max(T + 16, Math.min(pts[act]?.[1] ?? T + ih, ptsP[act]?.[1] ?? T + ih) - 40);
  return (<svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ direction: "ltr" }}
    onPointerMove={onMove} onPointerLeave={() => setHov(null)} data-chart>
    <defs><linearGradient id="hdA" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="rgb(var(--accent))" stopOpacity=".26" /><stop offset="1" stopColor="rgb(var(--accent))" stopOpacity=".02" /></linearGradient></defs>
    {/* دليل الخطين */}
    <g transform={`translate(${L + 4},${T + 1})`}>
      <circle cx="4" cy="0" r="2.8" fill="rgb(var(--accent))" />
      <text x="10" y="3.4" fontSize="9" fill="currentColor" opacity=".8">{lang === "ar" ? "المبيعات" : "Sales"}</text>
      <circle cx="62" cy="0" r="2.8" fill="currentColor" opacity=".55" />
      <text x="68" y="3.4" fontSize="9" fill="currentColor" opacity=".8">{lang === "ar" ? "الربح" : "Profit"}</text>
    </g>
    {ticks.map((v, i) => <g key={i}><line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke="currentColor" strokeOpacity={i === 0 ? ".30" : ".12"} strokeDasharray={i === 0 ? "" : "4 5"} /><text x={L - 5} y={y(v) + 3} textAnchor="end" fontSize="9" fill="currentColor" opacity=".75">{kfmt(v)}</text></g>)}
    {vals.every((v) => v === 0) && prof.every((v) => v === 0) && (
      <g><text x={W / 2} y={T + ih / 2 - 2} textAnchor="middle" fontSize="13" fontWeight="700" fill="currentColor" opacity=".7">{lang === "ar" ? "مفيش مبيعات في الفترة دي" : "No sales in this range"}</text>
        <text x={W / 2} y={T + ih / 2 + 14} textAnchor="middle" fontSize="9" fill="currentColor" opacity=".45">{lang === "ar" ? "أول ما تبيع، الخط بيرسم لوحده" : "The line appears as soon as you sell"}</text></g>)}
    {area && <path d={area} fill="url(#hdA)" />}
    {d && <path d={d} fill="none" stroke="rgb(var(--accent))" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />}
    {dP && <path d={dP} fill="none" stroke="currentColor" strokeOpacity=".55" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />}
    {hasData && pts.length > 0 && <g><line x1={pts[act]?.[0] ?? 0} x2={pts[act]?.[0] ?? 0} y1={T - 4} y2={T + ih} stroke="currentColor" strokeOpacity=".18" />
      <g transform={`translate(${tipX},${tipY})`}>
        <rect x="-52" y="-13" width="104" height="34" rx="8" fill="rgb(var(--panel))" stroke="currentColor" strokeOpacity=".22" />
        <text textAnchor="middle" y="-2" fontSize="8.5" fill="currentColor" opacity=".72">{dayLabel(act)}</text>
        <circle cx="-40" cy="11" r="2.6" fill="rgb(var(--accent))" />
        <text x="-33" y="14" fontSize="10" fontWeight="800" fill="rgb(var(--accent))">{num(vals[act] ?? 0)}</text>
        <circle cx="-40" cy="24" r="2.6" fill="currentColor" opacity=".55" />
        <text x="-33" y="27" fontSize="10" fontWeight="700" fill="currentColor" opacity=".85">{num(prof[act] ?? 0)}</text>
      </g></g>}
    {hasData && ptsP.map((p, i) => <circle key={"p" + i} cx={p[0]} cy={p[1]} r={i === act ? 4.2 : 2.8} fill="rgb(var(--panel))" stroke="currentColor" strokeOpacity={i === act ? ".8" : ".45"} strokeWidth="1.8" />)}
    {hasData && pts.map((p, i) => <circle key={i} cx={p[0]} cy={p[1]} r={i === act ? 5 : 3.4} fill="rgb(var(--panel))" stroke="rgb(var(--accent))" strokeWidth="2" />)}
    {data.map((dd, i) => i % every === 0 || i === data.length - 1 ? <text key={i} x={x(i)} y={H - 4} textAnchor="middle" fontSize="9" fill="currentColor" opacity=".7">{lbl(dd.day)}</text> : null)}
    {pts.map((p, i) => <rect key={"h" + i} x={p[0] - iw / data.length / 2} y={T} width={iw / data.length} height={ih} fill="transparent" onMouseEnter={() => setHov(i)} />)}
  </svg>);
}

function Donut({ rows, total, lang }: { rows: { ar: string; en: string; amount: string }[]; total: number; lang: string }) {
  const r = 52, c = 2 * Math.PI * r; let acc = 0;
  return (<svg viewBox="0 0 140 140" className="h-40 w-40 shrink-0" style={{ direction: "ltr" }}>
    <circle cx="70" cy="70" r={r} fill="none" stroke="currentColor" strokeOpacity=".08" strokeWidth="18" />
    {total > 0 && rows.map((x, i) => { const f = Number(x.amount) / total; const el = <circle key={i} cx="70" cy="70" r={r} fill="none" stroke={PAY_COL[i % PAY_COL.length]} strokeWidth="18" strokeDasharray={`${Math.max(0, f * c - 1.5)} ${c}`} strokeDashoffset={-acc * c} transform="rotate(-90 70 70)" />; acc += f; return el; })}
    <text x="70" y="68" textAnchor="middle" fontSize="15" fontWeight="800" fill="currentColor">{num(total)}</text>
  </svg>);
}

export default function HomeDash() {
  const { t, lang } = useApp();
  const [period, setPeriod] = useState("today"); const [tab, setTab] = useState<"week" | "d30" | "month">("week");
  const tz = -new Date().getTimezoneOffset();
  const q = useAsync<any>(() => api("reports/dashboard", { query: { period, tz } }), [period]);
  const d = q.data;
  const showMoney = d?.money !== false;
  const pay = d?.payments ?? []; const payTot = pay.reduce((a: number, x: any) => a + Number(x.amount), 0);
  const series: Day[] = d ? d[tab] : [];
  const periodLbl = PERIODS.find((p) => p[0] === period); const pl = periodLbl ? t(periodLbl[1], periodLbl[2]) : "";
  const dash = "—";
  const kindInfo: Record<string, { ar: string; en: string; col: string; ic: string }> = {
    sale: { ar: "فاتورة بيع جديدة", en: "New sales invoice", col: "rgb(var(--accent))", ic: "M5 6h2l2 9h9l2-6H8" },
    return: { ar: "مرتجع تم تسجيله", en: "Return recorded", col: "#f2a93b", ic: "M9 7L5 11l4 4M5 11h9a4 4 0 010 8h-2" },
    purchase: { ar: "استلام بضاعة من المخزن", en: "Goods received", col: "#2fb7a0", ic: "M12 3l8 4v10l-8 4-8-4V7zM12 12l8-4M12 12v9M12 12L4 8" },
    transfer: { ar: "تحويل أصناف بين الفروع", en: "Stock transfer between branches", col: "#4f86f0", ic: "M7 8h12l-3-3M17 16H5l3 3" },
  };
  const card = "card-soft rounded-2xl border border-line bg-panel p-4";
  const Stat = ({ tint, border, badge, bcol, icon, big, label, note }: any) => (
    <div className="relative flex items-center justify-between gap-2 overflow-hidden rounded-2xl border p-4" style={{ background: tint, borderColor: border, boxShadow: "0 2px 8px -3px " + border }}>
      <div className="min-w-0">
        <span className="inline-block rounded-full px-3 py-0.5 text-xs font-bold text-white" style={{ background: bcol }}>{badge}</span>
        <div className="num mt-1 text-3xl font-black leading-tight">{big}</div>
        <div className="text-sm font-extrabold">{label}</div>
        <div className="mt-1 text-xs text-mute">{note}</div></div>
      <div className="shrink-0">{icon}</div>
    </div>);
  return (<section data-dash className="space-y-4">
    <div className="flex items-center justify-between gap-3">
      <h2 className="flex items-center gap-2 text-xl font-black"><svg viewBox="0 0 24 24" className="h-6 w-6" fill="rgb(var(--accent))"><rect x="3" y="12" width="4" height="9" rx="1.2" /><rect x="10" y="6" width="4" height="15" rx="1.2" /><rect x="17" y="3" width="4" height="18" rx="1.2" opacity=".7" /></svg>{t("لوحة التحكم الرئيسية", "Main dashboard")}</h2>
      <label className="card-soft flex items-center gap-2 rounded-full border border-line bg-panel px-4 py-2 text-sm font-bold">
        <svg viewBox="0 0 24 24" className="h-5 w-5 text-accent" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"><rect x="4" y="5" width="16" height="15" rx="3" /><path d="M8 3v4M16 3v4M4 10h16" /></svg>
        <select data-dash-period value={period} onChange={(e) => setPeriod(e.target.value)} className="bg-transparent font-bold outline-none" aria-label="period">{PERIODS.map((p) => <option key={p[0]} value={p[0]}>{t(p[1], p[2])}</option>)}</select></label>
    </div>
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <Stat tint="linear-gradient(135deg,rgba(80,130,240,.16),rgba(120,150,255,.06))" border="rgba(80,130,240,.35)" bcol="#4f86f0" badge={pl} icon={<IconWallet />} big={showMoney && d ? num(d.net_sales) : dash} label={t("صافي المبيعات", "Net sales")} note={t("بعد الخصومات والمرتجعات", "after discounts and returns")} />
      <Stat tint="linear-gradient(135deg,rgba(47,183,160,.18),rgba(47,183,160,.05))" border="rgba(47,183,160,.35)" bcol="#2fb7a0" badge={pl} icon={<IconCoins />} big={showMoney && d ? num(d.profit) : dash} label={t("إجمالي الربح", "Gross profit")} note={t("الربح بعد تكلفة البضاعة", "profit after cost of goods")} />
      <Stat tint="linear-gradient(135deg,rgba(123,97,255,.18),rgba(123,97,255,.05))" border="rgba(123,97,255,.35)" bcol="rgb(var(--accent))" badge={pl} icon={<IconPrinter />} big={d ? num(d.invoices) : dash} label={t("عدد الفواتير", "Invoices")} note={showMoney && d ? t(`متوسط الفاتورة ${num(d.avg_invoice)}`, `average invoice ${num(d.avg_invoice)}`) : ""} />
      <Stat tint="linear-gradient(135deg,rgba(242,169,59,.2),rgba(242,169,59,.05))" border="rgba(242,169,59,.4)" bcol="#f2a93b" badge={t("تنبيه", "Alert")} icon={<IconBox />} big={d ? num(d.low_stock) : dash} label={t("أصناف تحتاج إعادة طلب", "Items to reorder")} note={t("أصناف وصلت للحد الأدنى", "items at the minimum level")} />
    </div>
    <div className="grid gap-4 lg:grid-cols-[1fr_2fr]">
      <div className={card}>
        <h3 className="mb-3 flex items-center gap-2 font-extrabold"><svg viewBox="0 0 24 24" className="h-5 w-5" fill="#4f86f0"><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z" opacity=".85" /></svg>{t("طرق الدفع", "Payment methods")}</h3>
        {payTot > 0 ? <div className="flex items-center justify-between gap-3">
          <ul className="space-y-3 text-sm font-bold">{pay.map((x: any, i: number) => <li key={i} className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full" style={{ background: PAY_COL[i % PAY_COL.length] }} /><span>{lang === "ar" ? x.ar : x.en}</span><span className="num text-xs text-mute">{Math.round((Number(x.amount) / payTot) * 100)}%</span></li>)}</ul>
          <Donut rows={pay} total={payTot} lang={lang} /></div> : <div className="py-10 text-center text-sm text-mute">{showMoney ? t("لا توجد مبيعات في الفترة", "No sales in this period") : dash}</div>}
      </div>
      <div className={card}>
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 font-extrabold"><svg viewBox="0 0 24 24" className="h-5 w-5" fill="rgb(var(--accent))"><rect x="3" y="12" width="4" height="9" rx="1.2" /><rect x="10" y="6" width="4" height="15" rx="1.2" /><rect x="17" y="3" width="4" height="18" rx="1.2" opacity=".7" /></svg>{t("أداء المبيعات", "Sales performance")}</h3>
          <div className="flex gap-2 text-xs font-bold">{([["week", "آخر 7 أيام", "Last 7 days"], ["d30", "آخر 30 يوم", "Last 30 days"], ["month", "هذا الشهر", "This month"]] as const).map((x) => <button key={x[0]} data-dash-tab={x[0]} onClick={() => setTab(x[0])} className={"rounded-full px-4 py-1.5 " + (tab === x[0] ? "bg-accent text-white" : "bg-panel2 text-mute")}>{t(x[1], x[2])}</button>)}</div></div>
        {showMoney && d ? <>
          <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs font-bold text-mute">
            <span>{t("إجمالي الفترة", "Period total")}: <span className="num text-ink">{money(series.reduce((a, x) => a + Number(x.net ?? 0), 0))}</span></span>
            <span>{t("أفضل يوم", "Best day")}: <span className="num text-ink">{money(Math.max(0, ...series.map((x) => Number(x.net ?? 0))))}</span></span>
            <span>{t("أيام فيها مبيعات", "Days with sales")}: <span className="num text-ink">{num(series.filter((x) => Number(x.net ?? 0) > 0).length)} / {num(series.length)}</span></span>
          </div>
          <HomeChart data={series} tab={tab} lang={lang} />
        </> : <div className="py-10 text-center text-mute">{dash}</div>}
      </div>
    </div>
    <div className="grid gap-4 lg:grid-cols-3">
      <div className={card}>
        <h3 className="mb-3 flex items-center gap-2 font-extrabold"><svg viewBox="0 0 24 24" className="h-5 w-5" fill="#e0505a"><path d="M12 3a6 6 0 00-6 6v4l-2 3h16l-2-3V9a6 6 0 00-6-6zM10 19a2 2 0 004 0z" /></svg>{t("تنبيهات مهمة", "Important alerts")}</h3>
        <ul className="space-y-2 text-sm font-bold">
          {d?.low_stock > 0 && <li data-dash-alert className="flex items-center gap-2 rounded-xl border px-3 py-2.5" style={{ background: "rgba(224,80,90,.1)", borderColor: "rgba(224,80,90,.3)", color: "#c93a45" }}><span className="grid h-5 w-5 place-items-center rounded-full bg-[#e0505a] text-xs text-white">!</span>{t(`المخزون عند الحد الأدنى: ${num(d.low_stock)} صنف`, `Stock at minimum: ${num(d.low_stock)} items`)}</li>}
          {d?.unpaid_invoices > 0 && <li data-dash-alert className="flex items-center gap-2 rounded-xl border px-3 py-2.5" style={{ background: "rgba(224,80,90,.1)", borderColor: "rgba(224,80,90,.3)", color: "#c93a45" }}><span className="grid h-5 w-5 place-items-center rounded-full bg-[#e0505a] text-xs text-white">!</span>{t(`${num(d.unpaid_invoices)} فواتير معلقة للدفع`, `${num(d.unpaid_invoices)} invoices awaiting payment`)}</li>}
          {d && !(d.low_stock > 0) && !(d.unpaid_invoices > 0) && <li className="py-6 text-center text-mute">{t("لا توجد تنبيهات", "No alerts")}</li>}
        </ul></div>
      <div className={card}>
        <h3 className="mb-3 flex items-center gap-2 font-extrabold"><svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="rgb(var(--accent))" strokeWidth="2" strokeLinecap="round"><circle cx="12" cy="12" r="8.5" /><path d="M12 7v5l3 2" /></svg>{t("آخر العمليات", "Recent activity")}</h3>
        <ul className="space-y-2 text-sm">{(d?.recent ?? []).map((r: any, i: number) => { const k = kindInfo[r.kind]; return <li key={i} data-dash-recent className="flex items-center gap-3 rounded-xl bg-panel2 px-3 py-2">
          <span className="grid h-6 w-6 shrink-0 place-items-center rounded-lg" style={{ background: k.col + "22" }}><svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke={k.col} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d={k.ic} /></svg></span>
          <span className="flex-1 font-bold">{t(k.ar, k.en)}</span><span className="text-xs text-mute">{relTime(r.at, t)}</span></li>; })}
          {d && (d.recent ?? []).length === 0 && <li className="py-6 text-center text-mute">{t("لا توجد عمليات بعد", "No activity yet")}</li>}</ul></div>
      <div className={card}>
        <h3 className="mb-3 flex items-center gap-2 font-extrabold"><svg viewBox="0 0 24 24" className="h-5 w-5" fill="rgb(var(--accent))"><path d="M7 4h10v4a5 5 0 01-10 0zM5 5H3v2a3 3 0 003 3M19 5h2v2a3 3 0 01-3 3M10 14h4v3h2v3H8v-3h2z" /></svg>{t("الأصناف الأكثر مبيعاً", "Top selling items")}</h3>
        <ul className="space-y-2.5 text-sm font-bold">{(d?.top_items ?? []).map((x: any, i: number) => <li key={i} data-dash-top className="flex items-center justify-between gap-2"><span className="flex items-center gap-2"><span className="num text-mute">{num(i + 1)}.</span><span>{x.name}</span></span><span className="rounded-full bg-panel2 px-4 py-1.5 text-xs text-ink">{num(x.qty)} {t("قطعة", "pcs")}</span></li>)}
          {d && (!showMoney || (d.top_items ?? []).length === 0) && <li className="py-6 text-center font-normal text-mute">{showMoney ? t("لا توجد مبيعات في الفترة", "No sales in this period") : dash}</li>}</ul></div>
    </div>
  </section>);
}
