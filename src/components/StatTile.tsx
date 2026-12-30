"use client";
/* كارت رقم واحد (Stat) — نفس شكل الكارت القديم بالظبط، وبياخد لونه وشفافيته لو اتبعتله id. */
import { useEffect, useState, type ReactNode } from "react";
import { cx } from "@/components/ui";
import { initStyles, subscribeStyles, getStyles, setStyle, tintOf, type StatStyle } from "@/lib/statStyles";

export function StatTile({ label, value, sub, tone, id }: { label: ReactNode; value: ReactNode; sub?: ReactNode; tone?: "ok" | "bad" | "warn"; id?: string }) {
  const [st, setSt] = useState<StatStyle>({});
  useEffect(() => {
    if (!id) return;
    initStyles(); setSt({ ...(getStyles()[id] ?? {}) });
    return subscribeStyles(() => setSt({ ...(getStyles()[id] ?? {}) }));
  }, [id]);
  const [open, setOpen] = useState(false);
  const alpha = st.a === undefined ? 1 : Math.max(0, Math.min(1, st.a));
  const none = !st.c || st.none;
  return (
    <div data-stat-card={id} className="relative rounded-2xl border p-4"
      style={{ background: none ? "rgb(var(--panel))" : tintOf(st.c!, 0.16 * alpha + 0.04),
               borderColor: open ? "rgb(var(--accent))" : none ? "rgb(var(--line))" : tintOf(st.c!, 0.42 * alpha + 0.1) }}>
      {id && (
        <button type="button" data-stat-open aria-label="لون الكارت" onClick={() => setOpen((v) => !v)}
          className={cx("absolute top-1.5 end-1.5 grid h-5 w-5 place-items-center rounded-md transition",
            open ? "text-accent" : "text-mute/50 hover:text-accent")}>
          <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round"><path d="M12 3a9 9 0 100 18h1.5a2 2 0 002-2 2 2 0 012-2H19a2 2 0 002-2 9 9 0 00-9-9z" /><circle cx="8" cy="10" r="1" fill="currentColor" /><circle cx="12" cy="7.5" r="1" fill="currentColor" /><circle cx="16" cy="10" r="1" fill="currentColor" /></svg>
        </button>
      )}
      {open && (
        <div data-stat-panel={id} className="absolute inset-x-1 top-full z-30 mt-1 rounded-xl border border-line bg-panel p-2 shadow-[0_18px_40px_-18px_rgba(0,0,0,.7)]">
          <label className="flex items-center gap-2 text-[10.5px] font-bold text-mute">
            <span className="w-9">لون</span>
            <input type="color" data-stat-color value={st.c || "#F79433"}
              onChange={(e) => setStyle(id!, { c: e.target.value, none: false })} className="h-6 w-9 cursor-pointer rounded border border-line bg-transparent p-0" />
          </label>
          <label className="mt-1 flex items-center gap-2 text-[10.5px] font-bold text-mute">
            <span className="w-9">شفافية</span>
            <input type="range" min={0} max={100} step={5} data-stat-alpha value={Math.round(alpha * 100)}
              onChange={(e) => setStyle(id!, { a: Number(e.target.value) / 100 })} className="h-1.5 flex-1 cursor-pointer accent-[rgb(var(--accent))]" />
          </label>
          <button data-stat-none onClick={() => setStyle(id!, { none: !st.none })}
            className={cx("mt-1.5 w-full rounded-lg px-2 py-1 text-[10.5px] font-bold", st.none ? "bg-accent text-white" : "bg-panel2 text-mute")}>
            {st.none ? "✓ من غير تلوين" : "من غير تلوين"}
          </button>
        </div>
      )}
      <div className="text-xs font-semibold text-mute">{label}</div>
      <div className={cx("mt-1 text-2xl font-extrabold", tone === "ok" && "text-ok", tone === "bad" && "text-bad", tone === "warn" && "text-warn")} dir="ltr" style={{ textAlign: "start" }}>{value}</div>
      {sub && <div className="mt-0.5 text-xs text-mute">{sub}</div>}
    </div>
  );
}
