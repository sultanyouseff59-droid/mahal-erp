"use client";
/* الرئيسية كساحة بلوكات: كل بلوك بيقدر يتقفل ويفتح ويترتب بالسحب،
   والترتيب والحالة بيتحفظوا لكل مستخدم في /ui/layout — بيفضلوا بعد التحديث.
   مفيش زرار حفظ: أي تغيير بيتحفظ في لحظته. ولو قفل كل حاجة، الرئيسية بتفضل شاشة هادية
   فيها «ضيف بلوك» بس — دي حالة صحيحة مش خطأ. */
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { num } from "@/lib/format";
import { KpiCard } from "@/components/KpiCard";
import { AppIcon, type IconStyle } from "@/components/AppIcon";
import IndustryCards from "@/components/IndustryCards";
import { HomeChart } from "@/components/HomeDash";
import { isBlankCard } from "@/components/IndustryCards";
import { useAsync } from "@/components/ui";
import { loadLayout, saveLayout } from "@/lib/layouts";
import { Icon, NAV, navForProfile, useModuleProfile } from "@/components/Shell";
import { useModules } from "@/lib/modules";
import { useFeatures } from "@/lib/features";

const KEY = "homeBlocks2";
const KEY_OV = "overviewBlocks1";   // v2: تقسيمة r288/r293b الرسمية — أي ترتيب قديم محفوظ بيتجاهل مرة واحدة
const DEFAULTS = ["shortcuts", "kpis", "chart", "carCards"];
const HOME_ONLY = ["shortcuts", "chart"];
const SHORT_ORDER = ["/cars/sell","/cars/purchase","/cars","/cars/reserve","/cars/tradein","/cars/returns",
  "/cars/stocktake","/cars/import","/cars/customers","/cars/brokers","/cars/commissions",
  "/treasury","/credit","/expenses","/accounting","/reports","/cars/report","/cars/profit","/cars/quotes",
  "/cars/jobs","/invoices","/ask","/overview","/settings"];
   // الرئيسية = أيقونات + رسم المبيعات بس

type State = { order: string[]; off: string[]; shortcuts?: string[]; shortCols?: number; shortIcon?: number; iconStyles?: Record<string, IconStyle> };
let cache: State | null = null;
const subs = new Set<() => void>();

async function readBlob(): Promise<Record<string, unknown>> {
  try {
    const raw = await loadLayout();
    const b = JSON.parse(raw || "{}");
    return b && typeof b === "object" && !Array.isArray(b) ? (b as Record<string, unknown>) : {};
  } catch { return {}; }
}

function normalise(v: unknown): State {
  const o = (v && typeof v === "object" ? v : {}) as Partial<State>;
  const order = Array.isArray(o.order) ? o.order.filter((x) => typeof x === "string") : [];
  const off = Array.isArray(o.off) ? o.off.filter((x) => typeof x === "string") : [];
  const styles = (o as any).iconStyles;
  return { order, off, shortcuts: Array.isArray(o.shortcuts) ? o.shortcuts : undefined, shortCols: o.shortCols,
    shortIcon: typeof (o as any).shortIcon === "number" ? (o as any).shortIcon : undefined,
    iconStyles: styles && typeof styles === "object" && !Array.isArray(styles) ? (styles as Record<string, IconStyle>) : undefined };
}

async function load(): Promise<State> {
  if (cache) return cache;
  const b = await readBlob();
  const s = normalise(b[KEY]);
  cache = { order: s.order.length ? s.order : DEFAULTS, off: s.off, shortcuts: s.shortcuts, shortCols: s.shortCols, shortIcon: s.shortIcon, iconStyles: s.iconStyles };
  return cache;
}

async function save(next: State) {
  cache = next;
  subs.forEach((f) => f());
  const b = await readBlob();
  await saveLayout(JSON.stringify({ ...b, [KEY]: next }));
}

const BLOCKS: { id: string; ar: string; en: string }[] = [
  { id: "kpis", ar: "كروت الأرقام", en: "Number cards" },
  { id: "carCards", ar: "كروت المعرض", en: "Showroom cards" },
  { id: "chart", ar: "حركة المبيعات", en: "Sales movement" },
  { id: "shortcuts", ar: "الوصول السريع", en: "Quick access" },
  { id: "recent", ar: "آخر الحركة", en: "Recent activity" },
  { id: "quickadd", ar: "إضافة سريعة", en: "Quick add" },
  { id: "receivables", ar: "اللي ليه عندنا", en: "Owed to us" },
  { id: "expenses", ar: "مصروفات الشهر", en: "Month expenses" },
  { id: "stagnant", ar: "الراكد", en: "Stagnant" },
  { id: "stock", ar: "تنبيهات المخزون", en: "Stock alerts" },
];
const TITLE = Object.fromEntries(BLOCKS.map((b) => [b.id, b]));

const PANEL = "rounded-[20px] border border-line bg-panel p-3";
const ROW = "flex h-[44px] items-center gap-2.5 rounded-[13px] px-2 hover:bg-panel2";
const DASH = "—";
const money = (v: unknown) => (v === null || v === undefined || Number.isNaN(Number(v)) ? DASH : num(Number(v)));

export default function HomeBoard({ view = "home" }: { view?: "home" | "overview" } = {}) {
  const { t, lang, me, can } = useApp();
  const ar = lang === "ar";
  const [state, setState] = useState<State>({ order: DEFAULTS, off: [] });
  const [ready, setReady] = useState(false);
  const [editing, setEditing] = useState(false);
  const dragFrom = useRef<string | null>(null);
  const tz = useMemo(() => -new Date().getTimezoneOffset(), []);

  useEffect(() => {
    load().then((s) => { setState(s); setReady(true); });
    const f = () => cache && setState({ ...cache });
    subs.add(f);
    return () => { subs.delete(f); };
  }, []);

  const patch = useCallback((p: Partial<State>) => {
    setState((cur) => {
      const next = { ...cur, ...p };
      save(next);
      return next;
    });
  }, []);

  // النظرة العامة: كل البلوكات ما عدا بلوكات الرئيسية، بترتيب ثابت مفهوم
  const OV_ORDER = ["kpis", "carCards", "recent", "receivables", "expenses", "stagnant", "stock", "quickadd"];
  const shown = view === "home"
    ? state.order.filter((id) => !state.off.includes(id) && HOME_ONLY.includes(id))
    : OV_ORDER.filter((id) => !state.off.includes(id));
  const hidden = BLOCKS.filter((b) => state.off.includes(b.id) || !state.order.includes(b.id));

  const move = (id: string, before: string | null) => {
    const order = state.order.filter((x) => x !== id);
    const at = before ? order.indexOf(before) : order.length;
    order.splice(at < 0 ? order.length : at, 0, id);
    patch({ order });
  };

  const data = useAsync<any>(() => api("reports/dashboard", { query: { period: "today", tz } }), [me?.id]);
  const ind = useAsync<any>(() => api("industry"), [me?.id]);
  /* كروت المعرض: لو مفيش ولا كارت فيه بيانات، القسم كله (بالعنوان) مابيتعرضش — مفيش عنوان فوق فراغ */
  const restHasCards = useMemo(() => {
    const stripKeys = ["cars_available", "cars_reserved", "cars_sold"];
    return ((ind.data?.cards ?? []) as { key: string }[]).some((c) => !stripKeys.includes(c.key) && !isBlankCard(c as never));
  }, [ind.data]);

  const week: any[] = data.data?.week ?? [];
  const dash = data.data ?? null;

  return (
    <div dir={ar ? "rtl" : "ltr"} className="mx-auto w-full max-w-[1180px] space-y-4 p-4 lg:p-5">
      <header className="flex flex-wrap items-end justify-between gap-2 px-1">
        <div>
          <h1 className="text-[22px] font-black leading-tight">{view === "overview" ? t("النظرة العامة", "Overview") : t("الرئيسية", "Home")}</h1>
          <p className="mt-0.5 text-[11.5px] font-semibold text-mute">{view === "overview" ? t("أرقام المعرض والتنبيهات والحركة الأخيرة", "Showroom numbers, alerts and recent activity") : t("نظرة سريعة على المحل النهاردة", "A quick look at the shop today")}</p>
        </div>
        <div className="flex items-center gap-1.5">
          {editing && <button onClick={() => { patch({ order: DEFAULTS, off: [], shortcuts: undefined, shortCols: undefined }); setEditing(false); }}
            data-home-reset className="h-9 rounded-full border border-line px-3 text-[11.5px] font-bold text-mute hover:border-accent hover:text-accent">
            {t("رجّع الافتراضي", "Reset")}</button>}
          <button onClick={() => setEditing((v) => !v)} data-home-customize
            className={"h-9 rounded-full px-3.5 text-[11.5px] font-extrabold transition " + (editing ? "bg-accent text-white" : "border border-line text-mute hover:border-accent hover:text-accent")}>
            {editing ? t("تم", "Done") : (view === "overview" ? t("تخصيص النظرة", "Customise overview") : t("تخصيص الرئيسية", "Customise home"))}
          </button>
        </div>
      </header>

      {!ready ? <div className="h-40 animate-pulse rounded-[20px] border border-line bg-panel" /> : null}

      {ready && shown.length === 0 && (
        <div data-home-empty className="rounded-[20px] border border-dashed border-line bg-panel/60 p-10 text-center">
          <div className="text-[13px] font-bold text-mute">{t("الرئيسية فاضية — ضيف اللي تحبه.", "Home is empty - add what you like.")}</div>
          <button onClick={() => setEditing(true)} className="mt-3 rounded-full bg-accent px-4 py-2 text-[12px] font-extrabold text-white">
            {t("ضيف بلوك", "Add a block")}
          </button>
        </div>
      )}

      {ready && shown.filter((id) => id !== "carCards" || restHasCards).map((id) => (
        <section key={id} data-home-block={id}
          draggable={editing}
          onDragStart={() => { dragFrom.current = id; }}
          onDragOver={(e) => { if (editing) e.preventDefault(); }}
          onDrop={(e) => { e.preventDefault(); if (dragFrom.current && dragFrom.current !== id) move(dragFrom.current, id); dragFrom.current = null; }}
          className={editing ? "rounded-[22px] ring-2 ring-accent/40" : ""}>
          <div className="mb-1 flex items-center justify-between px-1">
            <h2 className="mb-1.5 text-[12.5px] font-extrabold tracking-tight text-mute">{ar ? TITLE[id]?.ar : TITLE[id]?.en}</h2>
            {editing && (
              <div className="flex items-center gap-1.5">
                <span className="cursor-grab select-none rounded-full border border-line px-2 py-0.5 text-[10px] font-bold text-mute">⋮⋮</span>
                <button onClick={() => patch({ off: [...state.off, id] })} data-home-hide={id}
                  className="rounded-full border border-line px-2 py-0.5 text-[10px] font-bold text-mute hover:border-red hover:text-red">
                  {t("شيله", "Hide")}
                </button>
              </div>
            )}
          </div>
          {id === "kpis" && (ind.data?.cards?.length
            ? <IndustryCards bundle={ind.data} part="stats" keys={["cars_available", "cars_reserved", "cars_sold"]} />
            : <Kpis d={dash} editing={editing} />)}
          {id === "carCards" && (ind.data?.cards?.length
            ? <IndustryCards bundle={ind.data} part="rest" />
            : null)}
          {id === "chart" && <div className={PANEL}><HomeChart data={week} tab="week" lang={ar ? "ar" : "en"} /></div>}
          {id === "shortcuts" && <Shortcuts state={state} patch={patch} editing={editing} onEdit={setEditing} />}
          {id === "recent" && <Recent ar={ar} />}
          {id === "quickadd" && <QuickAdd />}
          {id === "receivables" && <Receivables />}
          {id === "expenses" && <Expenses />}
          {id === "stagnant" && <Stagnant />}
          {id === "stock" && <StockAlerts />}
        </section>
      ))}

      {editing && hidden.length > 0 && (
        <div className="rounded-[20px] border border-dashed border-line p-3">
          <div className="mb-2 text-[12px] font-black text-mute">{t("بلوكات مقفولة — اضغط تضيفها", "Hidden blocks - tap to add")}</div>
          <div className="flex flex-wrap gap-1.5">
            {hidden.map((b) => (
              <button key={b.id} data-home-add={b.id} onClick={() => patch({ off: state.off.filter((x) => x !== b.id), order: state.order.includes(b.id) ? state.order : [...state.order, b.id] })}
                className="rounded-full border border-line px-3 py-1.5 text-[11.5px] font-bold text-mute hover:border-accent hover:text-accent">
                + {ar ? b.ar : b.en}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- البلوكات */
function Kpis({ d, editing }: { d: any; editing: boolean }) {
  const { t } = useApp();
  const s = d ?? {};
  return (
    <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
      <KpiCard soft editing={editing} id="home.sales" tone="accent" label={t("مبيعات النهاردة", "Sales today")} value={money(s.net_sales)} />
      <KpiCard soft editing={editing} id="home.profit" tone="amber" label={t("ربح النهاردة", "Profit today")} value={money(s.profit)} />
      <KpiCard soft editing={editing} id="home.invoices" tone="charcoal" label={t("فواتير النهاردة", "Invoices today")} value={money(s.invoices)} unit={t("فاتورة", "inv.")} />
      <KpiCard soft editing={editing} id="home.avg" tone="red" label={t("متوسط الفاتورة", "Average invoice")}
        value={money(Number(s.net_sales ?? 0) / Math.max(1, Number(s.invoices ?? 0)))} />
    </div>
  );
}

function Chart({ week, ar }: { week: any[]; ar: boolean }) {
  const { t } = useApp();
  const pts = week.slice(-7);
  const max = Math.max(1, ...pts.map((p) => Math.abs(Number(p.net ?? 0))));
  return (
    <div className={PANEL}>
      {pts.length === 0 ? <div className="py-8 text-center text-[12px] text-mute">{t("مفيش بيانات لسه", "No data yet")}</div> : (
        <div className="flex h-[140px] items-stretch gap-2">
          {pts.map((p, i) => {
            const v = Math.abs(Number(p.net ?? 0));
            const h = Math.max(2, (v / max) * 100);
            return (
              <div key={i} className="flex h-full flex-1 flex-col items-center justify-end gap-1">
                <span className="num text-[9px] font-bold text-mute" dir="ltr">{v ? money(v) : ""}</span>
                <div className="w-full rounded-t-md bg-accent/85" style={{ height: `${h}%`, minHeight: 3 }} title={`${p.day}: ${money(p.net)}`} />
                <span className="text-[9.5px] font-bold text-mute" dir="ltr">{String(p.day ?? "").slice(5)}</span>
              </div>
            );
          })}
        </div>
      )}
      <div className="mt-2 text-[10.5px] font-bold text-mute">{ar ? "صافي المبيعات آخر ٧ أيام" : "Net sales, last 7 days"}</div>
    </div>
  );
}

function Shortcuts({ state, patch, editing, onEdit }: { state: State; patch: (p: Partial<State>) => void; editing: boolean; onEdit: (v: boolean) => void }) {
  const { t, can, lang } = useApp();
  const ar = lang === "ar";
  const mods = useModules(); const feats = useFeatures(); const profile = useModuleProfile();
  const all = useMemo(() => navForProfile(NAV, mods, profile, can, feats).filter((i) => i.href !== "/"), [mods, profile, can, feats]);
  const def = useMemo(() => all.slice(0, 8).map((i) => i.href), [all]);
  // ترتيب وظيفي بقرار سلطان (٢٦ ديسمبر): بيع وشرا مع بعض، بعدهم مخزون، ناس، فلوس، تقارير، والباقي
  const rank = (h: string) => { const i = SHORT_ORDER.indexOf(h); return i < 0 ? 999 : i; };
  // الترتيب الوظيفي هو الافتراضي بس؛ أول ما المستخدم يرتّب بنفسه (سحب) بنحترم ترتيبه
  const list = state.shortcuts ?? [...def].sort((a, b) => rank(a) - rank(b));
  const [adding, setAdding] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const dragI = useRef<number | null>(null);
  const gridRef = useRef<HTMLDivElement | null>(null);
  const listRef = useRef<string[]>([]);
  const [dropAt, setDropAt] = useState<number | null>(null);
  const dragSnapshot = useRef<string[] | null>(null);   // نرجّع الترتيب لو السحب اتلغى (Esc)
  // الخلية اللي تحت المؤشر بالظبط: لو المؤشر جوّاها ناخدها، ولو في الفراغ بناخد أقرب خلية
  const cellAt = (x: number, y: number) => {
    const g = gridRef.current; if (!g) return null;
    const cells = Array.from(g.querySelectorAll<HTMLElement>("[data-short-cell]"));
    let best: { i: number; d: number } | null = null;
    for (let i = 0; i < cells.length; i++) {
      const r = cells[i].getBoundingClientRect();
      if (x >= r.left && x <= r.right && y >= r.top && y <= r.bottom) return i;
      const dx = Math.max(r.left - x, 0, x - r.right), dy = Math.max(r.top - y, 0, y - r.bottom);
      const d = Math.hypot(dx, dy);
      if (!best || d < best.d) best = { i, d };
    }
    return best ? best.i : null;
  };
  const move = (from: number, to: number) => {
    const c = [...listRef.current];
    if (from < 0 || from >= c.length || to < 0 || to >= c.length || from === to) return false;
    const [m] = c.splice(from, 1);
    c.splice(to, 0, m);
    listRef.current = c;          // نحدّث فورًا عشان السحب المتواصل ما يتحركش بترتيب قديم
    setList(c);
    return true;
  };
  const hits = useMemo(() => {
    const k = q.trim().toLowerCase();
    if (!k) return [];
    return all.filter((i) => (ar ? i.ar : i.en).toLowerCase().includes(k) || i.href.toLowerCase().includes(k)).slice(0, 7);
  }, [q, all, ar]);
  const setIconStyle = (href: string, p: Partial<IconStyle>) =>
    patch({ iconStyles: { ...(state.iconStyles ?? {}), [href]: { ...(state.iconStyles?.[href] ?? {}), ...p } } });
  const cols = state.shortCols ?? 6;
  const isz = state.shortIcon ?? 26;
  const setList = (next: string[]) => patch({ shortcuts: next });
  listRef.current = list;

  return (
    <div className={PANEL}>
      {/* شريط الوصول السريع: بحث + «+٣٠ يوم» + «ترتيب» فوق صف الأيقونات */}
      <div className="mb-2 flex items-center gap-1.5">
        <div className="relative w-full max-w-[320px] flex-1">
          <input data-short-search value={q} onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && hits[0]) { location.assign(hits[0].href); } if (e.key === "Escape") setQ(""); }}
            placeholder={t("دوّر على شاشة…", "Search a screen…")}
            className="h-8 w-full rounded-full border border-line bg-panel2/50 px-3 text-[12px] font-bold text-ink placeholder:text-mute/80" />
          {q.trim() !== "" && (
            <div data-short-hits className="absolute inset-x-0 top-full z-40 mt-1 overflow-hidden rounded-xl border border-line bg-panel shadow-[0_18px_40px_-18px_rgba(0,0,0,.7)]">
              {hits.length === 0
                ? <div className="px-3 py-2 text-[11.5px] font-bold text-mute">{t("مفيش شاشة بالاسم ده", "No screen with that name")}</div>
                : hits.map((i) => (
                  <Link key={i.href} href={i.href} onClick={() => setQ("")}
                    className="flex items-center gap-2 px-2.5 py-1.5 text-[12px] font-bold text-ink hover:bg-panel2">
                    <AppIcon href={i.href} name={i.icon} size={18} style={state.iconStyles?.[i.href]} />
                    {ar ? i.ar : i.en}
                  </Link>
                ))}
            </div>
          )}
        </div>
        <Link href="/cars?old=30" data-short-old
          className="h-8 shrink-0 rounded-full border border-line px-2.5 text-[11.5px] font-extrabold text-mute hover:border-accent hover:text-accent">
          <span className="flex h-full items-center gap-1">+ ٣٠ يوم</span>
        </Link>
        <button data-short-arrange onClick={() => onEdit(!editing)}
          className={"h-8 shrink-0 rounded-full px-3 text-[11.5px] font-extrabold " + (editing ? "bg-accent text-white" : "border border-line text-mute hover:border-accent hover:text-accent")}>
          {editing ? t("تم", "Done") : t("ترتيب", "Arrange")}
        </button>
      </div>
      {editing && (
        <div className="mb-2 flex items-center gap-2 rounded-xl border border-line bg-panel2/40 px-2.5 py-1.5">
          <span className="text-[11px] font-black text-mute">{t("حجم الأيقونات", "Icon size")}</span>
          <input type="range" min={20} max={56} step={2} data-short-iconsize value={isz}
            onChange={(e) => patch({ shortIcon: Number(e.target.value) })}
            className="h-1.5 flex-1 cursor-pointer accent-[rgb(var(--accent))]" />
          <span className="num w-6 text-center text-[11px] font-bold">{isz}</span>
        </div>
      )}
      <div ref={gridRef} className="grid items-start gap-x-2 gap-y-2" data-short-grid
        onDragEnter={(e) => {
          if (!editing) return;
          const i = cellAt(e.clientX, e.clientY);
          if (i !== null && i !== dropAt) setDropAt(i);
        }}
        onDragOver={(e) => {
          if (!editing) return;
          e.preventDefault();
          const i = cellAt(e.clientX, e.clientY);
          if (i === null) return;
          // الخلية اللي المؤشر فوقها هي اللي الأيقونة بتنزل فيها بالظبط (نفس حساب الإفلات)
          if (i !== dropAt) setDropAt(i);
        }}
        onDragLeave={(e) => { if (!(e.currentTarget as HTMLElement).contains(e.relatedTarget as Node)) setDropAt(null); }}
        onDrop={(e) => {
          if (!editing) return;
          e.preventDefault();
          const from = dragI.current; dragI.current = null; setDropAt(null);
          if (from === null) return;
          dragSnapshot.current = null;
          const to = cellAt(e.clientX, e.clientY);
          if (to === null || to === from) return;
          move(from, to);   // المعاينة الحيّة بتكون خلّصت التحريك؛ ده احتياطي لو المؤشر اتحرك لحظة الإفلات
        }}
        style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
        {list.map((href, i) => {
          const n = all.find((x) => x.href === href);
          if (!n) return null;
          return (
            <div key={href} className={"relative rounded-[16px] transition " + (editing && dropAt === i ? "bg-accent/15 ring-2 ring-accent/80" : "")} data-short-cell={href}
              data-drop-at={editing && dropAt === i ? "1" : undefined}
              draggable={editing}
              onDragStart={() => { dragI.current = i; dragSnapshot.current = [...listRef.current]; }}
              onDragEnd={() => {
                // لو السحب اتلغى من غير إفلات، نرجّع الترتيب زي ما كان
                if (dragSnapshot.current) { setList(dragSnapshot.current); }
                dragSnapshot.current = null; dragI.current = null; setDropAt(null);
              }}>
              {/* ارتفاع البلاطة بيتحسب من حجم الأيقونة نفسه — الليبل بياخد سطره كامل مهما كان المقاس */}
              <Link href={href} data-home-tile={href}
                onClick={(e) => { if (editing) { e.preventDefault(); setOpen(open === href ? null : href); } }}
                style={{ minHeight: isz + 34 }}
                className="flex w-full flex-col items-center justify-center gap-1.5 rounded-[14px] border border-transparent px-1 py-1.5 text-center transition hover:bg-panel2">
                <AppIcon href={href} name={n.icon} size={isz} style={state.iconStyles?.[href]} />
                <span className="block w-full text-[10.5px] font-bold leading-[1.35] text-ink" data-home-label>{ar ? n.ar : n.en}</span>
              </Link>
              {editing && open === href && (
                <div data-icon-panel={href}
                  className="absolute top-full z-30 mt-1 w-[228px] rounded-2xl border border-line bg-panel p-2 shadow-[0_18px_40px_-18px_rgba(0,0,0,.7)]"
                  style={{ insetInlineStart: 0 }}>
                  <div className="mb-1.5 text-[11px] font-black text-ink">{ar ? n.ar : n.en}</div>
                  <label className="flex items-center gap-2 text-[11px] font-bold text-mute">
                    <span className="w-10">{t("لون", "Colour")}</span>
                    <input type="color" data-icon-color value={(state.iconStyles?.[href]?.c) || "#FB923C"}
                      onChange={(e) => setIconStyle(href, { c: e.target.value })}
                      className="h-6 w-9 cursor-pointer rounded border border-line bg-transparent p-0" />
                  </label>
                  <label className="mt-1.5 flex items-center gap-2 text-[11px] font-bold text-mute">
                    <span className="w-10">{t("شفافية", "Alpha")}</span>
                    <input type="range" min={0} max={100} step={5} data-icon-alpha
                      value={Math.round(((state.iconStyles?.[href]?.a ?? 1) as number) * 100)}
                      onChange={(e) => setIconStyle(href, { a: Number(e.target.value) / 100 })}
                      className="h-1.5 flex-1 cursor-pointer accent-[rgb(var(--accent))]" />
                    <span className="num w-6 text-center">{Math.round(((state.iconStyles?.[href]?.a ?? 1) as number) * 100)}</span>
                  </label>
                  <div className="mt-1.5 grid grid-cols-3 gap-1">
                    {([["solid", "ملوّنة", "Filled"], ["glass", "شفافة", "Glass"], ["line", "خط", "Line"]] as const).map((x) => {
                      const on = (state.iconStyles?.[href]?.s || "solid") === x[0];
                      return <button key={x[0]} data-icon-style={x[0]} onClick={() => setIconStyle(href, { s: x[0] })}
                        className={"rounded-lg px-1 py-1 text-[10.5px] font-bold " + (on ? "bg-accent text-white" : "bg-panel2 text-mute")}>{t(x[1], x[2])}</button>;
                    })}
                  </div>
                </div>
              )}
              {editing && (
                <div className="absolute inset-x-1 top-1 flex justify-between">
                  <button onClick={() => setList(list.filter((x) => x !== href))} className="rounded-full bg-red px-1.5 text-[10px] font-black text-white">×</button>
                  <button onClick={() => { if (i > 0) { const c = [...list]; [c[i - 1], c[i]] = [c[i], c[i - 1]]; setList(c); } }}
                    className="rounded-full bg-panel2 px-1.5 text-[10px] font-black text-mute">←</button>
                </div>
              )}
            </div>
          );
        })}
      </div>
      {editing && (
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          <button onClick={() => setAdding((v) => !v)} className="rounded-full border border-line px-3 py-1 text-[11px] font-bold text-mute hover:border-accent hover:text-accent">
            + {t("ضيف اختصار", "Add shortcut")}
          </button>
          {adding && all.filter((x) => !list.includes(x.href)).length === 0 && (
            <span className="rounded-full border border-line px-2.5 py-1 text-[11px] font-bold text-mute">
              {t("كل الشاشات مضافة خلاص", "Every screen is already added")}</span>
          )}
          {adding && all.filter((x) => !list.includes(x.href)).map((x) => (
            <button key={x.href} onClick={() => { setList([...list, x.href]); setAdding(false); }}
              className="rounded-full border border-accent/50 bg-accent/10 px-2.5 py-1 text-[11px] font-bold text-accent">
              + {ar ? x.ar : x.en}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function Recent({ ar }: { ar: boolean }) {
  const { t } = useApp();
  const invs = useAsync<any>(() => api("sales/invoices", { query: { limit: 6 } }), []);
  const rows = (invs.data?.invoices ?? invs.data ?? []).slice?.(0, 6) ?? [];
  return (
    <div className={PANEL}>
      {rows.length === 0 ? <div className="py-8 text-center text-[12px] text-mute">{t("مفيش حركات لسه", "No activity yet")}</div> : (
        <ul>{rows.map((x: any) => (
          <li key={x.id}><Link href="/invoices" className={ROW}>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-[12px] font-bold text-ink">{t("فاتورة", "Invoice")} <span className="num" dir="ltr">#{x.number}</span></span>
              <span className="block truncate text-[10px] font-semibold text-mute">{String(x.created_at ?? "").slice(0, 16).replace("T", " ")}</span>
            </span>
            <span className="num shrink-0 text-[12.5px] font-black" dir="ltr">{money(x.total)}</span>
          </Link></li>
        ))}</ul>
      )}
    </div>
  );
}

function QuickAdd() {
  const { t } = useApp();
  const items = [
    { href: "/sales", ar: "فاتورة بيع", en: "Sales invoice" },
    { href: "/expenses", ar: "مصروف", en: "Expense" },
    { href: "/cars/sell", ar: "بيع عربية", en: "Sell a car" },
    { href: "/treasury", ar: "قبض من عميل", en: "Collect payment" },
  ];
  return (
    <div className={PANEL}>
      <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4">
        {items.map((i) => (
          <Link key={i.href} href={i.href} className="flex h-[52px] items-center justify-center rounded-[14px] border border-line bg-bg text-[12px] font-extrabold hover:border-accent hover:text-accent">
            + {t(i.ar, i.en)}
          </Link>
        ))}
      </div>
    </div>
  );
}

function Receivables() {
  const { t } = useApp();
  const d = useAsync<any>(() => api("accounting/receivables-aging").catch(() => null), []);
  const rows = (d.data?.rows ?? []).filter((r: any) => Number(r.total) > 0).sort((a: any, b: any) => Number(b.total) - Number(a.total));
  return (
    <div className={PANEL}>
      <div className="mb-1 flex items-baseline justify-between">
        <span className="text-[11.5px] font-bold text-mute">{t("الإجمالي", "Total")}</span>
        <span className="num text-[18px] font-black" dir="ltr">{money(d.data?.total)}</span>
      </div>
      {rows.length === 0 ? <div className="py-4 text-center text-[11.5px] text-mute">{t("مفيش حد عليه فلوس", "Nobody owes you")}</div> : (
        <ul>{rows.slice(0, 5).map((r: any) => (
          <li key={r.party_id} className="flex items-center justify-between border-b border-line/60 py-1.5 text-[12px]">
            <span className="truncate font-bold">{r.name}</span>
            <span className="num shrink-0 font-black" dir="ltr">{money(r.total)}</span>
          </li>
        ))}</ul>
      )}
    </div>
  );
}

function Expenses() {
  const { t } = useApp();
  const d = useAsync<any>(() => api("accounting/income-statement").catch(() => null), []);
  const s = d.data ?? {};
  return (
    <div className={PANEL}>
      <div className="flex items-baseline justify-between">
        <span className="text-[11.5px] font-bold text-mute">{t("مصاريف الشهر لحد النهاردة", "Expenses month to date")}</span>
        <span className="num text-[18px] font-black" dir="ltr">{money(s.operating_expenses ?? s.expenses)}</span>
      </div>
      <div className="mt-1 flex items-baseline justify-between text-[11px] font-bold text-mute">
        <span>{t("صافي الربح", "Net profit")}</span>
        <span className="num" dir="ltr">{money(s.net_profit)}</span>
      </div>
    </div>
  );
}

function Stagnant() {
  const { t } = useApp();
  const d = useAsync<any>(() => api("cars/vehicles").catch(() => null), []);
  const cars = (d.data?.vehicles ?? []).filter((v: any) => (v.status === "ready" || v.status === "available") && (v.days_in_showroom ?? 0) >= 45)
    .sort((a: any, b: any) => Number(b.real_cost) - Number(a.real_cost));
  const cap = cars.reduce((s: number, v: any) => s + Number(v.real_cost ?? 0), 0);
  return (
    <div className={PANEL}>
      <div className="flex items-baseline justify-between">
        <span className="text-[11.5px] font-bold text-mute">{cars.length} {t("عربية راكدة ٤٥ يوم أو أكتر", "cars standing 45+ days")}</span>
        <span className="num text-[18px] font-black" dir="ltr">{money(cap)}</span>
      </div>
      {cars.length === 0 ? <div className="py-4 text-center text-[11.5px] text-mute">{t("مفيش راكد دلوقتي", "Nothing stagnant")}</div> : (
        <ul>{cars.slice(0, 4).map((v: any) => (
          <li key={v.product_id} className="flex items-center justify-between border-b border-line/60 py-1.5 text-[12px]">
            <span className="truncate font-bold">{v.display_name || v.name}</span>
            <span className="shrink-0 text-[11px] font-bold text-mute">{v.days_in_showroom} {t("يوم", "d")}</span>
          </li>
        ))}</ul>
      )}
    </div>
  );
}

function StockAlerts() {
  const { t } = useApp();
  const d = useAsync<any>(() => api("reports/low-stock").catch(() => null), []);
  const items = d.data?.items ?? [];
  return (
    <div className={PANEL}>
      <div className="flex items-baseline justify-between">
        <span className="text-[11.5px] font-bold text-mute">{t("أصناف عند الحد الأدنى", "Items at minimum")}</span>
        <span className="num text-[18px] font-black" dir="ltr">{num(items.length)}</span>
      </div>
      {items.length === 0 ? <div className="py-4 text-center text-[11.5px] text-mute">{t("المخزون تمام", "Stock is fine")}</div> : (
        <ul>{items.slice(0, 5).map((i: any) => (
          <li key={i.variant_id ?? i.sku} className="flex items-center justify-between border-b border-line/60 py-1.5 text-[12px]">
            <span className="truncate font-bold">{i.name || i.sku}</span>
            <span className="num shrink-0 font-black" dir="ltr">{money(i.on_hand)}</span>
          </li>
        ))}</ul>
      )}
    </div>
  );
}
