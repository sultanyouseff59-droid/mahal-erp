"use client";
/* خانة تاريخ واحدة لكل البرنامج: التاريخ على اليمين، وزرار التقويم جواها على الشمال،
   ومن غير قطع ولا فراغ ميت. الضغط على الخانة أو الزرار بيفتح تقويم عربي (شهور وأيام بالعربي)
   فيه تنقّل بالشهر والسنة و«النهارده» و«امسح». الكتابة بتفهم:
   ٢٥/١٢/٢٠٢٦ · ٢٥-١٢-٢٠٢٦ · ٢٥ ١٢ ٢٠٢٦ · ٢٠٢٦-١٢-٢٥ (وكمان أرقام عربية).
   value/onChange بيستخدموا yyyy-mm-dd زي type=date بالظبط، فكل الشاشات القديمة شغالة زي ما هي. */
import { useEffect, useMemo, useRef, useState } from "react";
import { latinDigits } from "@/lib/format";

const MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"];
const DAYS = ["سبت", "أحد", "اثنين", "ثلاثاء", "أربعاء", "خميس", "جمعة"];

const pad = (n: number) => String(n).padStart(2, "0");
const show = (v: string) => { const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v || ""); return m ? `${m[3]}/${m[2]}/${m[1]}` : ""; };

/** أي صيغة من الصيغ المقبولة → yyyy-mm-dd، وإلا سلسلة فاضية. */
export function parseDate(raw: string): string {
  const s = latinDigits(String(raw || "")).trim();
  let y = 0, mo = 0, d = 0;
  let m = /^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/.exec(s);
  if (m) { y = +m[1]; mo = +m[2]; d = +m[3]; }
  if (!y) {
    m = /^(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{4})$/.exec(s);
    if (m) { d = +m[1]; mo = +m[2]; y = +m[3]; }
  }
  if (!y && /^\d{8}$/.test(s)) { d = +s.slice(0, 2); mo = +s.slice(2, 4); y = +s.slice(4); }
  if (!y || mo < 1 || mo > 12 || d < 1 || d > 31) return "";
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) return "";
  return `${y}-${pad(mo)}-${pad(d)}`;
}

const isoOf = (y: number, mo: number, d: number) => `${y}-${pad(mo)}-${pad(d)}`;
const todayIso = () => { const t = new Date(); return isoOf(t.getFullYear(), t.getMonth() + 1, t.getDate()); };

export function DateInput({ value, onChange, className, placeholder = "يوم/شهر/سنة", disabled, ...rest }: {
  value: string; onChange: (v: string) => void; className?: string; placeholder?: string; disabled?: boolean; [k: string]: any;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [txt, setTxt] = useState(show(value));
  const [open, setOpen] = useState(false);
  const [up, setUp] = useState(false);
  const init = parseDate(value) || todayIso();
  const [view, setView] = useState(() => { const [y, m] = init.split("-"); return { y: +y, m: +m }; });

  useEffect(() => { if (parseDate(txt) !== (value || "")) setTxt(show(value)); }, [value]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    const onEsc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", onDoc); document.addEventListener("keydown", onEsc);
    return () => { document.removeEventListener("mousedown", onDoc); document.removeEventListener("keydown", onEsc); };
  }, [open]);

  const grid = useMemo(() => {
    const first = new Date(Date.UTC(view.y, view.m - 1, 1));
    const startDow = (first.getUTCDay() + 1) % 7;          // السبت = 0
    const daysInMonth = new Date(Date.UTC(view.y, view.m, 0)).getUTCDate();
    const cells: (number | null)[] = Array(startDow).fill(null);
    for (let d = 1; d <= daysInMonth; d++) cells.push(d);
    while (cells.length % 7) cells.push(null);
    return cells;
  }, [view]);

  function typed(raw: string) {
    const d = latinDigits(raw).replace(/[^\d/\-. ]/g, "").slice(0, 10);
    setTxt(d);
    const v = parseDate(d);
    if (v) onChange(v);
    else if (!d.trim()) onChange("");
  }
  function pick(d: number) { const v = isoOf(view.y, view.m, d); onChange(v); setTxt(show(v)); setOpen(false); }
  function step(months: number) {
    setView((v) => { const t = v.m - 1 + months; return { y: v.y + Math.floor(t / 12), m: ((t % 12) + 12) % 12 + 1 }; });
  }
  const sel = parseDate(value);
  const today = todayIso();

  return (
    <div ref={box} className={"relative block w-full " + (className ?? "")} dir="rtl">
      <div className={"flex h-[34px] w-full items-center justify-between rounded-xl border border-line bg-panel2 pe-1 ps-0 transition focus-within:border-accent " + (disabled ? "opacity-60" : "")}>
        <input {...rest} type="text" inputMode="numeric" dir="ltr" lang="en" maxLength={10} value={txt} placeholder={placeholder}
          disabled={disabled}
          onChange={(e) => typed(e.target.value)}
          onFocus={() => { if (!open) setOpen(true); }}
          onKeyDown={(e) => { if (e.key === "Enter") { const v = parseDate(txt); if (v) { onChange(v); setTxt(show(v)); setOpen(false); } } }}
          onBlur={() => { const v = parseDate(txt); if (v) { onChange(v); setTxt(show(v)); } else if (txt.trim()) setTxt(show(value)); }}
          className="num h-full min-w-0 flex-1 bg-transparent px-2 text-right text-[13px] font-bold tracking-wide outline-none" />
        <button type="button" tabIndex={-1} aria-label="التقويم" disabled={disabled}
          onClick={() => {
            const r = box.current?.getBoundingClientRect();
            setUp(!!r && r.bottom + 340 > window.innerHeight && r.top > 340);
            setOpen((v) => !v);
            const base = parseDate(value) || today; const [y, m] = base.split("-"); setView({ y: +y, m: +m });
          }}
          className="grid h-7 w-7 shrink-0 place-items-center rounded-lg text-mute transition hover:bg-panel hover:text-accent">
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <rect x="3.5" y="5" width="17" height="15.5" rx="3" /><path d="M8 3v3.5M16 3v3.5M3.5 10h17" />
          </svg>
        </button>
      </div>

      {open && (
        <div data-date-pop className={"absolute z-[80] w-[264px] rounded-2xl border border-line p-2 shadow-[0_28px_60px_-18px_rgba(0,0,0,.9)] " + (up ? "bottom-full mb-1" : "top-full mt-1")}
          style={{ background: "rgb(var(--bg))", insetInlineStart: 0 }}>
          <div className="mb-1.5 flex items-center justify-between">
            <button type="button" onClick={() => step(-12)} className="grid h-7 w-7 place-items-center rounded-lg text-mute hover:bg-panel2 hover:text-ink" aria-label="السنة اللي فاتت">»</button>
            <button type="button" onClick={() => step(-1)} className="grid h-7 w-7 place-items-center rounded-lg text-mute hover:bg-panel2 hover:text-ink" aria-label="الشهر اللي فات">›</button>
            <div className="flex-1 text-center text-[12.5px] font-black">{MONTHS[view.m - 1]} {view.y}</div>
            <button type="button" onClick={() => step(1)} className="grid h-7 w-7 place-items-center rounded-lg text-mute hover:bg-panel2 hover:text-ink" aria-label="الشهر الجاي">‹</button>
            <button type="button" onClick={() => step(12)} className="grid h-7 w-7 place-items-center rounded-lg text-mute hover:bg-panel2 hover:text-ink" aria-label="السنة الجاية">«</button>
          </div>
          <div className="grid grid-cols-7 gap-0.5 text-center">
            {DAYS.map((d) => <div key={d} className="pb-1 text-[9.5px] font-bold text-mute">{d}</div>)}
            {grid.map((d, i) => {
              if (!d) return <div key={i} />;
              const v = isoOf(view.y, view.m, d);
              const on = v === sel, isToday = v === today;
              return (
                <button key={i} type="button" onClick={() => pick(d)} data-date-day={v}
                  className={"num grid h-7 place-items-center rounded-lg text-[12px] font-bold transition " +
                    (on ? "bg-accent text-white" : isToday ? "border border-accent/60 text-accent" : "text-ink hover:bg-panel2")}>{d}</button>
              );
            })}
          </div>
          <div className="mt-1.5 flex gap-1.5 border-t border-line pt-1.5">
            <button type="button" onClick={() => { onChange(today); setTxt(show(today)); setOpen(false); }}
              className="flex-1 rounded-lg bg-panel2 px-2 py-1 text-[11px] font-bold text-ink hover:text-accent">النهارده</button>
            <button type="button" onClick={() => { onChange(""); setTxt(""); setOpen(false); }}
              className="flex-1 rounded-lg bg-panel2 px-2 py-1 text-[11px] font-bold text-mute hover:text-bad">امسح</button>
          </div>
        </div>
      )}
    </div>
  );
}
