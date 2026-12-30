"use client";
import { useEffect, useState, type ReactNode } from "react";
import { cx } from "@/components/ui";
import { getTones, initTones, setTone, subscribeTones, KPI_TONES, type KpiTone } from "@/lib/kpiTones";

/* كارت المؤشر (KPI): سطح ملوّن كامل — أيقونة في بادج، التسمية صغيرة، الرقم كبير أبيض،
   وخط رفيع تحت الرقم. اللون بييجي من prop، فتبديل الباليت كله = تغيير قيمة واحدة.
   الباليت: برتقالي (accent) · عنبري دافي (amber) · أحمر هادي (red) · فحمي غامق (charcoal).
   ممنوع بنفسجي أو أخضر في البرنامج. */
export type { KpiTone };

/* soft: نفس اللون كصبغة شفافة على الزجاج — للرئيسية، عشان مايبقاش بلوك مصمت. */
const SOFT: Record<KpiTone, { bg: string; edge: string; line: string }> = {
  accent: { bg: "rgba(247,148,51,.17)", edge: "rgba(247,148,51,.42)", line: "rgba(255,255,255,.5)" },
  amber: { bg: "rgba(217,164,65,.16)", edge: "rgba(217,164,65,.40)", line: "rgba(255,255,255,.45)" },
  red: { bg: "rgba(209,96,90,.16)", edge: "rgba(209,96,90,.42)", line: "rgba(255,255,255,.42)" },
  charcoal: { bg: "rgba(120,130,150,.14)", edge: "rgba(150,160,180,.30)", line: "rgba(255,255,255,.32)" },
};

const TONE: Record<KpiTone, { bg: string; edge: string; line: string }> = {
  accent: { bg: "linear-gradient(135deg, #f79433 0%, #e2570f 55%, #b8430a 100%)", edge: "rgba(255,255,255,.22)", line: "rgba(255,255,255,.55)" },
  amber: { bg: "linear-gradient(135deg, #d9a441 0%, #b9802a 55%, #8a5c15 100%)", edge: "rgba(255,255,255,.20)", line: "rgba(255,255,255,.5)" },
  red: { bg: "linear-gradient(135deg, #d1605a 0%, #a83b36 55%, #7d2723 100%)", edge: "rgba(255,255,255,.18)", line: "rgba(255,255,255,.45)" },
  charcoal: { bg: "linear-gradient(135deg, #3b4150 0%, #262b36 55%, #1a1e26 100%)", edge: "rgba(255,255,255,.14)", line: "rgba(255,255,255,.35)" },
};

const TONE_NAMES: Record<KpiTone, string> = { accent: "برتقالي", amber: "عنبري", red: "أحمر", charcoal: "فحمي" };

export function KpiCard({ label, value, unit, hint, icon, tone: toneProp = "charcoal", spark, id, soft, editing, always }: {
  label: string;
  value: ReactNode;
  unit?: string;
  hint?: string;
  icon?: ReactNode;
  tone?: KpiTone;
  spark?: number[];          // اختياري: أرقام بسيطة تترسم كخط رفيع تحت الرقم
  id?: string;               // مفتاح الكارت: بلونه المحفوظ ولوحة تغيير اللون
  soft?: boolean;            // صبغة شفافة خفيفة على الزجاج بدل البلوك المصمت
  editing?: boolean;         // أدوات التخصيص تبان في وضع «تخصيص الرئيسية» بس
  always?: boolean;          // شاشات برّه الرئيسية: زرار اللون يبان على الوقوف بالماوس
}) {
  const [tones, setTones] = useState<Record<string, string>>({});
  const [open, setOpen] = useState(false);
  useEffect(() => {
    initTones();
    setTones(getTones());
    return subscribeTones(() => setTones(getTones()));
  }, []);
  const custom = id ? tones[id] : undefined;
  const isHex = !!custom && custom.startsWith("#");
  const tone: KpiTone = (!isHex && (custom as KpiTone)) || toneProp;
  const base = soft ? SOFT[tone] : TONE[tone];
  // لون حر: نفس اللون كصبغة شفافة على الزجاج — أي درجة يختارها تتطبق وتتحفظ
  const hexTint = (hex: string, a: number) => {
    const h = hex.replace("#", "");
    const n = parseInt(h.length === 3 ? h.split("").map((c) => c + c).join("") : h, 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
  };
  const t = isHex
    ? { bg: hexTint(custom!, soft ? 0.18 : 0.55), edge: hexTint(custom!, 0.45), line: "rgba(255,255,255,.45)" }
    : base;
  const points = (() => {
    if (!spark || spark.length < 2) return "";
    const max = Math.max(...spark), min = Math.min(...spark);
    const span = max - min || 1;
    return spark.map((v, i) => `${(i / (spark.length - 1)) * 100},${28 - ((v - min) / span) * 24}`).join(" ");
  })();
  return (
    <div data-kpi={tone} data-kpi-card
      className="group relative flex h-full min-h-[104px] flex-col justify-between overflow-hidden rounded-2xl p-3.5 text-white"
      style={soft
        ? { background: t.bg, border: `1px solid ${t.edge}`, backdropFilter: "blur(10px)", WebkitBackdropFilter: "blur(10px)", boxShadow: "inset 0 1px 0 rgba(255,255,255,.14)" }
        : { background: t.bg, border: `1px solid ${t.edge}`, boxShadow: "0 10px 26px -14px rgba(0,0,0,.65), inset 0 1px 0 rgba(255,255,255,.16)" }}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate text-[11.5px] font-bold leading-tight text-white/90" title={label}>{label}</div>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {(id && (editing || always)) ? (
            <button type="button" onClick={() => setOpen((v) => !v)} aria-label="لون الكارت" data-kpi-tone-btn
              className={cx("grid h-7 w-7 place-items-center rounded-[9px] bg-white/20 text-white transition",
                editing ? "opacity-100" : "opacity-0 group-hover:opacity-100", open && "bg-white/35 opacity-100")}
              style={{ boxShadow: "inset 0 1px 0 rgba(255,255,255,.35)" }}>
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" aria-hidden>
                <circle cx="12" cy="12" r="4" /><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2" />
              </svg>
            </button>
          ) : null}
          <span className="grid h-7 w-7 place-items-center rounded-[9px] bg-white/22 text-white"
            style={{ boxShadow: "inset 0 1px 0 rgba(255,255,255,.35)" }}>
            {icon ?? <span className="h-3 w-3 rounded-sm bg-white/80" />}
          </span>
        </div>
      </div>
      <div className="mt-2 flex min-w-0 items-baseline gap-1">
        <span className="num min-w-0 overflow-hidden text-ellipsis whitespace-nowrap text-[24px] font-black leading-none text-white" dir="auto">{value}</span>
        {unit ? <span className="shrink-0 text-[11px] font-bold text-white/80">{unit}</span> : null}
      </div>
      {points
        ? <svg viewBox="0 0 100 30" preserveAspectRatio="none" className="mt-1.5 h-[14px] w-full" aria-hidden>
            <polyline points={points} fill="none" stroke={t.line} strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        : <div className="mt-1.5 h-[2px] w-full rounded-full" style={{ background: t.line }} />}
      {hint ? <div className="mt-1 truncate text-[10px] font-bold text-white/75">{hint}</div> : null}

      {id && (editing || always) && open ? (
        <div data-kpi-tone-menu className="absolute inset-x-2 bottom-2 z-20 rounded-xl border border-white/25 bg-[#141821]/95 p-2 shadow-2xl">
          <div className="mb-1.5 flex items-center justify-between">
            <span className="text-[10.5px] font-extrabold text-white/85">لون الكارت</span>
            <button type="button" onClick={() => { setTone(id, null); setOpen(false); }}
              className="rounded-full px-2 py-0.5 text-[10px] font-bold text-white/70 hover:bg-white/10 hover:text-white">
              الافتراضي
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {KPI_TONES.map((k) => (
              <button key={k} type="button" title={TONE_NAMES[k]} onClick={() => { setTone(id, k); setOpen(false); }}
                data-kpi-tone={k}
                className={cx("h-6 w-6 rounded-full border-2 transition", tone === k && !isHex ? "border-white" : "border-white/30 hover:border-white/70")}
                style={{ background: TONE[k].bg }} />
            ))}
            {/* عجلة ألوان حرة: أي درجة يختارها تتطبق كصبغة شفافة وتتحفظ */}
            <label className="relative grid h-6 w-6 cursor-pointer place-items-center rounded-full border-2 border-dashed border-white/50"
              title="أي لون">
              <span className="pointer-events-none absolute inset-0 rounded-full"
                style={{ background: "conic-gradient(#f00,#ff0,#0f0,#0ff,#00f,#f0f,#f00)" }} />
              <input type="color" value={isHex ? custom! : "#f79433"} data-kpi-color
                onChange={(e) => setTone(id, e.target.value)}
                className="h-6 w-6 cursor-pointer opacity-0" />
            </label>
            {isHex ? <span className="text-[9.5px] font-bold text-white/80" dir="ltr">{custom}</span> : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}
