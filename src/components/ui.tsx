"use client";
import { useRowListNav } from "@/lib/rowNav";
import { useEffect, useLayoutEffect, useRef, useState, type ButtonHTMLAttributes, type ChangeEvent, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useApp } from "@/lib/ctx";
import { DateInput } from "@/components/DateInput";
import { StatTile } from "@/components/StatTile";
import { DATA_EVENT } from "@/lib/api";

export const cx = (...a: (string | false | null | undefined)[]) => a.filter(Boolean).join(" ");

export function Btn({ kind = "primary", size = "md", className, ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: "primary" | "accent" | "ghost" | "danger" | "soft"; size?: "sm" | "md" | "lg" }) {
  const k = { primary: "bg-accent text-accentink hover:brightness-110", accent: "bg-accent text-accentink hover:brightness-110", ghost: "border border-line text-ink hover:bg-panel2",
    danger: "bg-bad/15 text-bad border border-bad/40 hover:bg-bad/25", soft: "bg-panel2 text-ink hover:brightness-125" }[kind];
  const s = { sm: "px-3 py-1.5 text-sm", md: "px-4 py-2.5 text-sm", lg: "px-6 py-3.5 text-base" }[size];
  return <button type="button" {...p} className={cx("rounded-xl font-bold transition disabled:opacity-40 disabled:cursor-not-allowed", k, s, className)} />;
}
export function Card({ className, children, title, action }: { className?: string; children: ReactNode; title?: ReactNode; action?: ReactNode }) {
  return <section className={cx("rounded-2xl border border-line bg-panel p-4 shadow-card", className)}>
    {(title || action) && <div className="mb-3 flex items-center justify-between gap-2"><h2 className="font-bold">{title}</h2>{action}</div>}
    {children}</section>;
}
const fmtNum = (v: string) => {
  const d = String(v ?? "").replace(/[^\d.]/g, "");
  if (!d) return "";
  const [i, dec] = d.split(".");
  return i.replace(/\B(?=(\d{3})+(?!\d))/g, ",") + (dec !== undefined ? "." + dec : "");
};
const cleanNum = (v: string) => String(v ?? "").replace(/,/g, "").replace(/[^\d.]/g, "");
export const inputCls = "w-full rounded-xl border border-line bg-bg px-3 py-2.5 text-start text-sm text-ink placeholder:text-mute outline-none focus:border-accent";
export function Input(p: InputHTMLAttributes<HTMLInputElement>) {
  const own = /(^|\s)!?(w|min-w|max-w)-/.test(p.className ?? "");
  // كل خانة تاريخ في البرنامج بتتعرض يوم/شهر/سنة بأرقام لاتينية. نوع date بتاع المتصفح
  // بيطلع الشكل حسب لغة الجهاز (12/24/2026 على ويندوز الإنجليزي) وبيتلغبط في العربي.
  if (p.type === "date") {
    const { type: _t, value, onChange, className, ...rest } = p;
    // خانة التاريخ ليها شكلها الخاص (خانة واحدة نضيفة وزرار تقويم جواها)، فبناخد منها العرض بس
    const widthOnly = [className ?? ""].join(" ").split(/\s+/).filter((c) => /^!?(w|min-w|max-w)-/.test(c)).join(" ");
    return <DateInput {...rest} value={String(value ?? "")}
      onChange={(v) => onChange?.({ target: { value: v } } as unknown as ChangeEvent<HTMLInputElement>)}
      className={widthOnly || "w-full"} />;
  }
  // أي خانة أرقام (inputMode=decimal أو كلاس num) بتتعرض بفواصل الآلاف، واللي بيطلع للسيرفر
  // رقم صافي من غير فواصل. قاعدة واحدة هنا بتغطي كل شاشات البرنامج.
  const isMoney = p.inputMode === "decimal" || /(^|\s)!?num(\s|$)/.test(p.className ?? "");
  if (isMoney && p.type !== "date") {
    const { onChange, value, ...rest } = p;
    return <input {...rest} value={fmtNum(String(value ?? ""))} inputMode="decimal"
      onChange={(e) => onChange?.({ ...e, target: { ...e.target, value: cleanNum(e.target.value) } } as unknown as ChangeEvent<HTMLInputElement>)}
      className={cx(own ? inputCls.replace("w-full ", "") : inputCls, "num", p.className)} />;
  }
  return <input {...p} className={cx(own ? inputCls.replace("w-full ", "") : inputCls, p.className)} />;
}
export function Select(p: SelectHTMLAttributes<HTMLSelectElement>) { return <select {...p} className={cx(inputCls, p.className)} />; }
export function Field({ label, hint, children, className }: { label: string; hint?: string; children: ReactNode; className?: string }) {
  return <label className={cx("block", className)}><span className="mb-1 block px-3 text-xs font-semibold text-mute">{label}</span>{children}{hint && <span className="mt-1 block text-xs text-mute">{hint}</span>}</label>;
}
/** خانة رقم بفواصل الآلاف (NumInput) — بتستخدم نفس التنسيق. */
export function NumInput({ value, onChange, className, ...rest }:
  { value: string; onChange: (v: string) => void; className?: string } & Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange">) {
  return <input {...rest} value={fmtNum(value)} inputMode="decimal"
    onChange={(e) => onChange(cleanNum(e.target.value))}
    className={cx(inputCls, "num text-center", className)} />;
}
export function Badge({ kind = "mute", children }: { kind?: "ok" | "warn" | "bad" | "mute" | "accent"; children: ReactNode }) {
  const k = { ok: "bg-ok/15 text-ok", warn: "bg-warn/15 text-warn", bad: "bg-bad/15 text-bad", mute: "bg-panel2 text-mute", accent: "bg-accent/20 text-accent" }[kind];
  return <span className={cx("inline-block rounded-full px-2.5 py-0.5 text-xs font-bold", k)}>{children}</span>;
}
export function Spinner() { return <div className="p-8 text-center text-mute">...</div>; }
export function Empty({ children }: { children: ReactNode }) { return <div className="rounded-xl border border-dashed border-line p-8 text-center text-mute">{children}</div>; }
const SALES_AREA = ["/invoices", "/exchange", "/returns", "/shift", "/credit", "/orders"];
function SalesBack() {
  const { t, lang } = useApp(); const router = useRouter();
  return <button data-sales-back onClick={() => { if (window.history.length > 1) router.back(); else router.push("/sales"); }} aria-label="back"
    className="mb-3 inline-flex h-11 items-center gap-2 rounded-full bg-accent px-5 text-base font-extrabold text-white shadow hover:opacity-90">
    <span className="text-xl leading-none">{lang === "ar" ? "→" : "←"}</span><span>{t("رجوع", "Back")}</span></button>;
}
export function Page({ title, sub, action, children, fill }: { title: string; sub?: string; action?: ReactNode; children: ReactNode; fill?: boolean }) {
  const path = usePathname();
  /* fill: الشاشة تاخد طول النافذة، وآخر كارت فيها (الجدول) يتمدد لآخرها — الفراغ يبقى جوه
     الكارت الزجاجي مش تحته على الخلفية. الشاشات القصيرة (٣ صفوف) كانت بتخلص في نص الشاشة. */
  return <div className={cx("mx-auto w-full max-w-7xl p-4 sm:p-6", fill && "flex min-h-[calc(100dvh-24px)] flex-col")}>
    {SALES_AREA.some((x) => path === x || path.startsWith(x + "/")) && <SalesBack />}
    <div className="mb-5 flex flex-wrap items-center justify-between gap-3"><div><h1 className="text-2xl font-extrabold">{title}</h1>{sub && <p className="mt-1 text-sm text-mute">{sub}</p>}</div>{action}</div>
    {fill ? <div className="flex flex-1 flex-col">{children}</div> : children}</div>;
}
export function Modal({ open, onClose, title, children, wide, center, tone, glass, dismissable = true }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean; center?: boolean; tone?: "bad"; glass?: boolean; dismissable?: boolean }) {
  const { t } = useApp();
  useEffect(() => { if (!open) return; const f = (e: KeyboardEvent) => e.key === "Escape" && onClose(); window.addEventListener("keydown", f); return () => window.removeEventListener("keydown", f); }, [open, onClose]);
  if (!open) return null;
  return <div className={cx("fixed inset-0 z-[70] flex justify-center overflow-y-auto bg-black/60 p-4", center ? "items-center" : "items-start")} onMouseDown={(e) => { if (dismissable && e.target === e.currentTarget) onClose(); }}>
    <div role="dialog" data-glass-panel aria-label={title} className={cx("w-full rounded-2xl p-5 shadow-card", glass ? "bg-[rgb(var(--panel)/0.92)] " : "bg-panel", center ? "my-0" : "my-8", tone === "bad" ? "border-2 border-bad" : "border border-line", wide ? "max-w-3xl" : "max-w-lg")}>
      <div className="mb-4 flex items-center justify-between"><h3 className="text-lg font-extrabold">{title}</h3><button aria-label={t("إغلاق", "Close")} onClick={onClose} className="rounded-lg px-2 text-2xl leading-none text-mute hover:text-ink">×</button></div>
      {children}</div></div>;
}
export function Toasts() {
  const { toasts } = useApp();
  return <div className="pointer-events-none fixed left-1/2 top-20 z-[60] flex -translate-x-1/2 flex-col gap-2">
    {toasts.map((x) => <div key={x.id} className={cx("pointer-events-auto max-w-sm rounded-xl border px-4 py-3 text-sm font-semibold shadow-card", x.kind === "ok" ? "border-ok/40 bg-panel text-ok" : "border-bad/40 bg-panel text-bad")}>{x.text}</div>)}</div>;
}
/* رفض السيرفر بيفضل على الشاشة (مش توست بيطير) لحد ما المستخدم يقفله أو يغيّر الشاشة. */
export function ActionErrorBanner() {
  const { lastError, clearError, t } = useApp();
  const path = usePathname();
  useEffect(() => { clearError(); }, [path, clearError]);
  if (!lastError) return null;
  return <div className="fixed inset-x-0 top-2 z-[65] mx-auto w-[min(94vw,880px)]" data-action-error>
    <div className="flex items-start justify-between gap-3 rounded-xl border-2 border-bad/50 bg-panel px-4 py-2 text-[13px] font-bold text-bad shadow-card">
      <span className="whitespace-pre-wrap">{lastError.text}</span>
      <button onClick={clearError} className="rounded-lg px-2 text-lg leading-none text-bad/80 hover:text-bad"
        aria-label={t("إغلاق", "Dismiss")} data-action-error-close>×</button>
    </div>
  </div>;
}

export function Table({ head, children, widths, wrap }: { head: string[]; children: ReactNode; widths?: (string | number)[]; wrap?: number[] }) {
  const ref = useRef<HTMLTableElement>(null);
  const wrapRef = useRef<HTMLDivElement>(null);
  useRowListNav(wrapRef);
  // Columns whose cells are all numbers/amounts get the header AND the values centered, so each header sits right over its figures.
  useLayoutEffect(() => {
    const t = ref.current; if (!t) return;
    const ths = Array.from(t.querySelectorAll("thead th")) as HTMLElement[];
    const rows = (Array.from(t.querySelectorAll("tbody > tr")) as HTMLElement[]).filter((r) => r.children.length === ths.length && !r.querySelector("[colspan]"));
    ths.forEach((th, j) => {
      const cells = rows.map((r) => r.children[j] as HTMLElement);
      // Zero-width marks are invisible but they are characters: strip them before deciding
      // whether a cell is a number, or one negative amount un-centres the whole column.
      const clean = (el: HTMLElement) => (el.textContent ?? "").replace(/[\u200e\u200f\u061c]/g, "");
      const isN = (c: HTMLElement) => /^[\s\d.,+\-−–%/:()٠-٩]*\d[\s\d.,+\-−–%/:()٠-٩]*(ج\.م|EGP|L\.E)?\s*$/.test(clean(c));
      // Td بيعلّم الخلية بـdata-num؛ العلامة دي أصدق من تخمين النص (خلية فيها «ج.م» أو شرطة)
      const isNumCell = (c: HTMLElement) => c.getAttribute("data-num") === "1" || isN(c);
      const empty = (c: HTMLElement) => ["", "-", "—"].includes(clean(c).trim());
      const numeric = cells.length > 0 && cells.every((c) => isNumCell(c) || empty(c));
      // أعمدة الأرقام: الرأس والخلية على نفس الحافة اليمين (بداية القراءة) — الرقم بيتقرا من اليمين،
      // فالرأس بيقعد فوق أول خانة من الرقم. أعمدة النص: على حافة البداية برضه، بنفس الحشو.
      const v = numeric && cells.some(isNumCell) ? "right" : "start";
      // الرأس والخلية على نفس الحافة دايمًا: أرقام في النص الاتنين، وغير الأرقام على حافة البداية.
      th.style.textAlign = v;
      cells.forEach((c) => {
        c.style.textAlign = v;
        if (numeric) c.style.fontVariantNumeric = "tabular-nums";   // الأرقام تتراصّ تحت بعض
      });
    });
  });
  /* عرض الأعمدة بيتحدد مرة واحدة (colgroup) والجدول table-layout:fixed، فالرأس وكل الصفوف
     بياخدوا نفس عرض العمود بالظبط — مستحيل الرأس يزحلق عن أرقامه. من غير widths بيفضل تلقائي. */
  /* أعمدة نص طويلة (البيان، اسم المستخدم، الحساب) بتتلخّص بـ«...» فيضيع الكلام. العمود اللي
     بيتعلّم في wrap بيلفّ على سطرين بدل ما يتقص — التخطيط نفسه لسه من colgroup، فالرأس ما بيزحلقش. */
  useLayoutEffect(() => {
    const t = ref.current; if (!t || !wrap?.length) return;
    const ths = Array.from(t.querySelectorAll("thead th")) as HTMLElement[];
    const rows = Array.from(t.querySelectorAll("tbody > tr")) as HTMLElement[];
    for (const j of wrap) {
      ths[j]?.classList.add("mam-wrap");
      rows.forEach((r) => (r.children[j] as HTMLElement | undefined)?.classList.add("mam-wrap"));
    }
  });
  const fixed = Array.isArray(widths) && widths.length === head.length;
  return <div ref={wrapRef} className="overflow-x-auto rounded-xl border border-line">
    <table ref={ref} className="mam-table w-full text-sm" style={fixed ? { tableLayout: "fixed" } : undefined}>
      {fixed && <colgroup>{widths!.map((w, i) => <col key={i} style={{ width: typeof w === "number" ? `${w}px` : w }} />)}</colgroup>}
      <thead className="sticky top-0 z-10 bg-panel2 text-mute"><tr>{head.map((h, i) => <th key={i} className="whitespace-nowrap px-3 py-2.5 text-start font-semibold">{h}</th>)}</tr></thead>
      <tbody className="divide-y divide-line">{children}</tbody></table></div>;
}
const isNum = (c: ReactNode): boolean => (typeof c === "number" ? true : typeof c === "string" ? /^[\s\d.,+\-−–%/:()٠-٩]*\d[\s\d.,+\-−–%/:()٠-٩]*(ج\.م|EGP|L\.E)?\s*$/.test(c) : Array.isArray(c) ? c.length > 0 && c.every((x) => typeof x === "string" || typeof x === "number") && isNum(c.join("")) : false);
/** Table cell. Numbers and amounts are bold and sit at the start edge, under their header (the digits themselves stay left-to-right). */
export const Td = ({ children, className }: { children?: ReactNode; className?: string }) => {
  const num = /(^|\s)num(\s|$)/.test(className ?? "") || isNum(children);
  const cls = (className ?? "").replace(/(^|\s)num(?=\s|$)/g, " ");
  return <td data-num={num ? "1" : undefined} className={cx("px-3 py-2.5 align-middle", num && "font-bold", cls)}>{num ? <span className="num inline-block">{children}</span> : children}</td>;
};

/** Stat tile */
export function Stat({ label, value, sub, tone, id }: { label: string; value: ReactNode; sub?: ReactNode; tone?: "ok" | "bad" | "warn"; id?: string }) {
  return <StatTile label={label} value={value} sub={sub} tone={tone} id={id} />;
}

/** The availability badge: a raised 3D tile — gradient face, lit top edge, shaded base, soft cast shadow. */
export function AvailPill({ qty, compact, label, min }: { qty: number; compact?: boolean; label?: string; min?: number | null }) {
  const q = Number(qty ?? 0);
  // "low" means at or under the minimum somebody configured for this size; no minimum, no low.
  const zero = q <= 0, low = !zero && min !== null && min !== undefined && q <= Number(min);
  const t = zero
    ? { edge: "#e9a6a6", top: "#fff4f4", face: "#ffd9d9", base: "#f6bcbc", ink: "#b42323", sh: "rgba(150,30,30,.34)" }
    : low
      ? { edge: "#e8c27a", top: "#fffaf0", face: "#ffeec7", base: "#f7d79a", ink: "#8a5a00", sh: "rgba(138,90,0,.32)" }
      : { edge: "#93d3aa", top: "#f7fffa", face: "#d9f4e2", base: "#b7e6c7", ink: "#1c6b3c", sh: "rgba(24,100,56,.32)" };
  return <span data-avail-pill={q}
    className={cx("inline-flex shrink-0 flex-col items-center justify-center rounded-[11px] border leading-none",
      compact ? "h-[36px] w-[58px]" : "h-[40px] w-[66px]")}
    style={{ borderColor: t.edge,
      background: `linear-gradient(180deg, ${t.top} 0%, ${t.face} 58%, ${t.base} 100%)`,
      boxShadow: `inset 0 1px 0 rgba(255,255,255,1), inset 0 -3px 0 ${t.base}, inset 0 -4px 0 rgba(0,0,0,.06), 0 3px 4px -2px ${t.sh}, 0 1px 0 ${t.sh}` }}>
    <span className="num font-black" style={{ color: "#12161c", fontSize: compact ? 17 : 18, textShadow: "0 1px 0 rgba(255,255,255,.9)" }}>{q > 0 ? q.toLocaleString("en-US") : "0"}</span>
    <span className="mt-[1px] font-bold" style={{ color: t.ink, fontSize: compact ? 8.5 : 9 }}>{label ?? (zero ? "خلص" : low ? "قليل" : "متاح")}</span></span>;
}

/** A text box that suggests names already used, but accepts anything typed (no fixed pick-lists). */
export function Suggest({ value, onChange, options, placeholder, listId }: { value: string; onChange: (v: string) => void; options: string[]; placeholder?: string; listId: string }) {
  return <><input list={listId} value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} className={inputCls} />
    <datalist id={listId}>{options.map((o) => <option key={o} value={o} />)}</datalist></>;
}
/* أي قراءة بتفشل لازم تبان. useAsync بيبلّغ هنا، والشل بيعرض شريط أحمر فيه زر إعادة محاولة —
   عشان مفيش شاشة تعرض صفر أو «مفيش بيانات» لما القراءة نفسها فشلت. */
export const READ_ERROR_EVENT = "mam:read-error";
export function reportReadError(message: string) {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent(READ_ERROR_EVENT, { detail: message }));
}
export function LoadError({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return <div data-load-error className="rounded-xl border border-bad/40 bg-panel px-3 py-3 text-[12px] font-bold text-bad">
    الجزء ده مقدرتش أقراه: {message} — مش معناها إن مفيش بيانات، والباقي شغال.
    {onRetry && <button onClick={onRetry} className="ms-2 rounded-full border border-bad/40 px-2 py-0.5 text-[11px]">إعادة المحاولة</button>}
  </div>;
}

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null); const [loading, setLoading] = useState(true); const [error, setError] = useState<string>("");
  const tick = useRef(0); const [bump, setBump] = useState(0);
  useEffect(() => { let on = true; const id = ++tick.current; setLoading(true);
    fn().then((d) => { if (on && id === tick.current) { setData(d); setError(""); } })
      .catch((e) => { if (on) { const msg = e?.message || "error"; setError(msg); reportReadError(msg); } })
      .finally(() => on && setLoading(false));
    return () => { on = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, bump]);
  // تحديث صامت: لما الكاش يتحدّث في الخلفية، الشاشة بتاخد البيانات الجديدة من غير سبينر
  useEffect(() => {
    if (typeof window === "undefined") return;
    let on = true;
    const h = () => { fn().then((d) => { if (on) { setData(d); setError(""); } })
      .catch((e) => { if (on) { const m = e?.message || "error"; setError(m); reportReadError(m); } }); };
    window.addEventListener(DATA_EVENT, h);
    return () => { on = false; window.removeEventListener(DATA_EVENT, h); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return { data, loading, error, reload: () => setBump((x) => x + 1), setData };
}

/** كل خانة رقم في البرنامج بتتحدد كلها أول ما تتفتح — زي شاشة البيع.
 *  من غير كده كتابة «800» فوق «900» بتطلع 908000 بدل 800، وده بيضرب متوسط التكلفة. */
export function AutoSelectOnFocus() {
  useEffect(() => {
    const handler = (e: Event) => {
      const el = e.target as HTMLInputElement | null;
      if (!el || el.tagName !== "INPUT") return;
      const t = el.type;
      if (t === "checkbox" || t === "radio" || t === "file" || t === "color" || t === "date") return;
      const numeric = el.inputMode === "decimal" || el.inputMode === "numeric" || t === "number"
        || el.classList.contains("num");
      if (!numeric) return;
      try { el.select(); } catch { /* بعض المتصفحات بترفض التحديد قبل ما الخانة تكون جاهزة */ }
    };
    document.addEventListener("focusin", handler, true);
    return () => document.removeEventListener("focusin", handler, true);
  }, []);
  return null;
}

/** بدل ما الشاشة تعرض أصفار لما النداء يترفض: بنقول إن الرقم مش صفر، انت مش مسموح تشوفه. */
export function NoAccessNote({ message, testid }: { message: string; testid?: string }) {
  return (
    <div data-no-access={testid ?? "1"}
      className="mb-3 rounded-xl border border-line bg-panel2 px-3 py-2 text-[12.5px] font-bold text-mute">
      {message}
    </div>
  );
}
