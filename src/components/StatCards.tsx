"use client";
/* صف كروت الأرقام في أي شاشة: كل كارت لونه وشفافيته بإيد المستخدم، أو «من غير تلوين» (زجاج محايد).
   التحكم بيبان بس لما يدوس زرار «الألوان» جنب الصف، وكل اختيار بيتحفظ لكل كارت ولكل مستخدم
   في نفس ملف التخطيط (/ui/layout) تحت المفتاح statStyles. */
import { useEffect, useState } from "react";
import { cx } from "@/components/ui";
import { num } from "@/lib/format";
import { initStyles, subscribeStyles, getStyles, setStyle, tintOf, type StatStyle as Style } from "@/lib/statStyles";

export type StatItem = { id: string; label: string; value: unknown; sub?: string; bad?: boolean };

export function StatCards({ items, cols = 5, dataAttr }: { items: StatItem[]; cols?: number; dataAttr?: string }) {
  const [styles, setStyles] = useState<Record<string, Style>>({});
  const [open, setOpen] = useState(false);
  const [sel, setSel] = useState<string | null>(null);
  useEffect(() => {
    initStyles(); setStyles({ ...getStyles() });
    return subscribeStyles(() => setStyles({ ...getStyles() }));
  }, []);

  return (
    <div className="mb-4" data-stat-cards={dataAttr}>
      <div className="mb-1.5 flex items-center justify-end">
        <button data-stat-edit onClick={() => { setOpen((v) => !v); setSel(null); }}
          className={cx("flex items-center gap-1 rounded-full border px-2.5 py-1 text-[10.5px] font-bold transition",
            open ? "border-accent bg-accent/10 text-accent" : "border-line text-mute hover:text-ink")}>
          <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round"><path d="M12 3a9 9 0 100 18h1.5a2 2 0 002-2 2 2 0 012-2H19a2 2 0 002-2 9 9 0 00-9-9z" /><circle cx="8" cy="10" r="1" fill="currentColor" /><circle cx="12" cy="7.5" r="1" fill="currentColor" /><circle cx="16" cy="10" r="1" fill="currentColor" /></svg>
          {open ? "دوس على أي كارت تلوّنه" : "الألوان"}
        </button>
      </div>
      <div className={cx("grid gap-3", cols === 5 ? "grid-cols-2 lg:grid-cols-5" : cols === 4 ? "grid-cols-2 lg:grid-cols-4" : "grid-cols-2 lg:grid-cols-3")}>
        {items.map((c) => {
          const st = styles[c.id] ?? {};
          const alpha = st.a === undefined ? 1 : Math.max(0, Math.min(1, st.a));
          const none = st.none || !st.c;
          const on = open && sel === c.id;
          return (
            <div key={c.id} data-stat-card={c.id} onClick={() => { if (open) setSel(on ? null : c.id); }}
              className={cx("relative rounded-2xl border p-3 transition", open && "cursor-pointer")}
              style={{ background: none ? "rgb(var(--panel))" : tintOf(st.c!, 0.16 * alpha + 0.04),
                       borderColor: on ? "rgb(var(--accent))" : none ? "rgb(var(--line))" : tintOf(st.c!, 0.42 * alpha + 0.1) }}>
              <div className="text-[11px] font-bold text-mute">{c.label}</div>
              <div className={cx("num mt-1 text-xl font-extrabold", c.bad && "text-bad")} dir="ltr" style={{ textAlign: "start" }}>
                {c.value === undefined || c.value === null ? "—" : num(Number(c.value))}
              </div>
              {c.sub && <div className="mt-0.5 text-[10px] text-mute">{c.sub}</div>}
              {on && (
                <div data-stat-panel={c.id} className="absolute inset-x-1 top-full z-30 mt-1 rounded-xl border border-line bg-panel p-2 shadow-[0_18px_40px_-18px_rgba(0,0,0,.7)]" onClick={(e) => e.stopPropagation()}>
                  <label className="flex items-center gap-2 text-[10.5px] font-bold text-mute">
                    <span className="w-9">لون</span>
                    <input type="color" data-stat-color value={st.c || "#F79433"}
                      onChange={(e) => setStyle(c.id, { c: e.target.value, none: false })} className="h-6 w-9 cursor-pointer rounded border border-line bg-transparent p-0" />
                  </label>
                  <label className="mt-1 flex items-center gap-2 text-[10.5px] font-bold text-mute">
                    <span className="w-9">شفافية</span>
                    <input type="range" min={0} max={100} step={5} data-stat-alpha value={Math.round(alpha * 100)}
                      onChange={(e) => setStyle(c.id, { a: Number(e.target.value) / 100 })} className="h-1.5 flex-1 cursor-pointer accent-[rgb(var(--accent))]" />
                  </label>
                  <button data-stat-none onClick={() => setStyle(c.id, { none: !st.none })}
                    className={cx("mt-1.5 w-full rounded-lg px-2 py-1 text-[10.5px] font-bold", st.none ? "bg-accent text-white" : "bg-panel2 text-mute")}>
                    {st.none ? "✓ من غير تلوين" : "من غير تلوين"}
                  </button>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
