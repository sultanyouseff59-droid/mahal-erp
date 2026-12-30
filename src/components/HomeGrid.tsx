"use client";
/* The arrangeable home grid: every screen can be added as a tile, tiles can be dragged into any
   order, and the arrangement is written to the database per user (the «تخصيص» row behind
   /ui/layout), so it survives a restart, an update and a reinstall. The browser keeps a copy as a
   cache only: if the server cannot be reached the grid opens at the last arrangement it knew.

   Nothing here is business data. An unreadable or unknown arrangement falls back to the default
   order instead of breaking the screen. */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Icon } from "@/components/Shell";
import { useApp } from "@/lib/ctx";
import { loadLayout, saveLayout } from "@/lib/layouts";

export type GridItem = { href: string; ar: string; en: string; icon: string; perm: string };
const KEY = "home";

type Blob = Record<string, unknown>;

/** Tile edge in px: the default is what the grid has always looked like, and the range keeps every
 *  glyph inside its square with room to breathe. */
const TILE_DEFAULT = 30, TILE_MIN = 24, TILE_MAX = 46, TILE_STEP = 4;
const clampTile = (v: unknown) => {
  const n = typeof v === "number" ? v : Number(v);
  if (!isFinite(n)) return TILE_DEFAULT;
  return Math.min(TILE_MAX, Math.max(TILE_MIN, Math.round(n)));
};

/** The hrefs stored for the home grid, or null when the blob holds nothing usable. */
function readOrder(blob: Blob): string[] | null {
  const home = blob[KEY];
  if (!home || typeof home !== "object") return null;
  const order = (home as { order?: unknown }).order;
  if (!Array.isArray(order)) return null;
  return order.filter((x): x is string => typeof x === "string");
}

export default function HomeGrid({ items, defaults, columns = 6 }: { items: GridItem[]; defaults: string[]; columns?: number }) {
  const { t, lang } = useApp();
  const ar = lang === "ar";
  const byHref = useMemo(() => new Map(items.map((i) => [i.href, i])), [items]);
  const fallback = useMemo(() => defaults.filter((h) => byHref.has(h)), [defaults, byHref]);

  const [order, setOrder] = useState<string[]>(fallback);
  const [tile, setTile] = useState<number>(TILE_DEFAULT);
  const [loaded, setLoaded] = useState(false);
  const [arranging, setArranging] = useState(false);
  const [picker, setPicker] = useState(false);
  const [saved, setSaved] = useState<"idle" | "saving" | "saved" | "offline">("idle");
  const dragFrom = useRef<number | null>(null);
  const [over, setOver] = useState<number | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const blob = useRef<Blob>({});

  useEffect(() => {
    let alive = true;
    loadLayout().then((raw) => {
      if (!alive) return;
      let parsed: Blob = {};
      try { const v = JSON.parse(raw); if (v && typeof v === "object" && !Array.isArray(v)) parsed = v as Blob; } catch { parsed = {}; }
      blob.current = parsed;
      const stored = readOrder(parsed);
      const clean = (stored ?? fallback).filter((h) => byHref.has(h));
      setOrder(clean.length ? clean : fallback);
      const home = parsed[KEY] as { tile?: unknown } | undefined;
      setTile(clampTile(home?.tile));
      setLoaded(true);
    });
    return () => { alive = false; };
  }, [fallback, byHref]);

  const persist = useCallback((next: string[], size: number) => {
    setSaved("saving");
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(async () => {
      const data = JSON.stringify({ ...blob.current, [KEY]: { order: next, tile: size } });
      const ok = await saveLayout(data);
      setSaved(ok ? "saved" : "offline");
      if (ok) setTimeout(() => setSaved("idle"), 1600);
    }, 350);
  }, []);

  const change = useCallback((next: string[]) => {
    setOrder(next);
    persist(next, tile);
  }, [persist, tile]);

  const resize = (delta: number) => {
    const next = clampTile(tile + delta);
    if (next === tile) return;
    setTile(next);
    persist(order, next);
  };

  const move = (from: number, to: number) => {
    if (from === to || from < 0 || to < 0) return;
    const next = [...order];
    const [moved] = next.splice(from, 1);
    next.splice(to, 0, moved);
    change(next);
  };

  const add = (href: string) => { if (!order.includes(href)) change([...order, href]); };
  const remove = (href: string) => { if (order.length > 1) change(order.filter((h) => h !== href)); };

  /* الأعمدة بتتحسب من عرض البانل الحقيقي: أكبر عدد أعمدة يقدر يستوعب الأيقونات من غير ما
     تقل عن ٩٨px، وبعدها الصفوف بتتوزّع بالتساوي — ٩ أيقونات على ٨ أعمدة بتطلع ٥+٤ مش ٨+١
     (الأيقونة اليتيمة في سطر لوحدها كانت بتسيب فراغ ميت تحت البانل على ١٢٨٠). */
  const wrap = useRef<HTMLDivElement>(null);
  const [cols, setCols] = useState(columns);
  const count = order.length;

  const unused = items.filter((i) => !order.includes(i.href));
  const shown = order.map((h) => byHref.get(h)).filter(Boolean) as GridItem[];

  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const MIN = 98, GAP = 6;
    const fit = () => {
      const w = el.clientWidth;
      const n = Math.max(1, count);
      const most = Math.max(1, Math.min(n, Math.floor((w + GAP) / (MIN + GAP))));
      const rows = Math.ceil(n / most);
      setCols(Math.max(1, Math.ceil(n / rows)));
    };
    fit();
    let ro: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined") { ro = new ResizeObserver(fit); ro.observe(el); }
    else window.addEventListener("resize", fit);
    return () => { ro?.disconnect(); window.removeEventListener("resize", fit); };
  }, [count]);

  return (
    <div>
      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-[10.5px] font-bold text-mute">
            {saved === "saving" ? t("بيتحفظ...", "Saving...")
              : saved === "saved" ? t("الترتيب اتحفظ", "Arrangement saved")
              : saved === "offline" ? t("مقدرتش احفظ دلوقتي", "Could not save just now")
              : t("اسحب أي أيقونة لترتيبها زي ما تحب", "Drag any tile to arrange it your way")}
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="flex h-7 items-center gap-1 rounded-full border border-line px-1" title={t("حجم الأيقونات", "Icon size")}>
            <button onClick={() => resize(-TILE_STEP)} disabled={tile <= TILE_MIN} aria-label="smaller icons" title={t("صغّر", "Smaller")}
              className="grid h-5 w-5 place-items-center rounded-full text-[13px] font-black text-mute transition enabled:hover:text-accent disabled:opacity-30">−</button>
            <span className="text-[10px] font-bold text-mute">{t("حجم", "Size")} <span className="num" dir="ltr">{tile}</span></span>
            <button onClick={() => resize(TILE_STEP)} disabled={tile >= TILE_MAX} aria-label="bigger icons" title={t("كبّر", "Bigger")}
              className="grid h-5 w-5 place-items-center rounded-full text-[13px] font-black text-mute transition enabled:hover:text-accent disabled:opacity-30">+</button>
          </span>
          <button onClick={() => { setPicker(!picker); setArranging(true); }} aria-label="add tile"
            className="flex h-7 items-center gap-1 rounded-full border border-line px-2.5 text-[10.5px] font-bold text-mute hover:border-accent hover:text-accent">
            <span className="text-[13px] leading-none">+</span>{t("ضيف أيقونة", "Add tile")}
          </button>
          <button onClick={() => { setArranging(!arranging); setPicker(false); }} aria-label="arrange"
            className={"flex h-7 items-center gap-1 rounded-full border px-2.5 text-[10.5px] font-bold " + (arranging ? "border-accent text-accent" : "border-line text-mute hover:text-accent")}>
            <Icon name="tune" className="h-[13px] w-[13px]" />{t("ترتيب", "Arrange")}
          </button>
        </div>
      </div>

      {picker && (
        <div className="mb-2 rounded-[16px] border border-line bg-bg p-2.5">
          <div className="mb-1.5 flex items-center justify-between">
            <span className="text-[10.5px] font-bold text-mute">{t("اختار شاشة تضيفها للشبكة", "Pick a screen to add to the grid")}</span>
            <button onClick={() => setPicker(false)} className="text-[10.5px] font-bold text-mute hover:text-accent">{t("قفل", "Close")}</button>
          </div>
          {unused.length === 0 && <div className="py-2 text-[11px] text-mute">{t("كل الشاشات مضافة", "Every screen is already in the grid")}</div>}
          <div className="grid gap-1 sm:grid-cols-2 lg:grid-cols-3">
            {unused.map((i) => (
              <button key={i.href} onClick={() => add(i.href)}
                className="flex items-center gap-2 rounded-[10px] border border-line px-2 py-1 text-start text-[11px] font-bold hover:border-accent/60 hover:bg-panel2">
                <Icon name={i.icon} className="h-[14px] w-[14px] text-accent" />
                <span className="flex-1 truncate">{ar ? i.ar : i.en}</span>
                <span className="text-accent">+</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* auto-fit: الأيقونات بتتقفل على قد عددها — 9 أيقونات = 9 أعمدة على الشاشة الواسعة،
          مش صف كامل وصف نص فاضي (الفراغ اللي كان تحت بانل الاختصارات) */}
      <div ref={wrap} className="grid gap-1.5" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
        {shown.map((i, idx) => (
          <div key={i.href}
            draggable={arranging}
            onDragStart={() => { dragFrom.current = idx; }}
            onDragEnd={() => { dragFrom.current = null; setOver(null); }}
            onDragOver={(e) => { if (dragFrom.current === null) return; e.preventDefault(); setOver(idx); }}
            onDragLeave={() => setOver((v) => (v === idx ? null : v))}
            onDrop={(e) => { e.preventDefault(); const from = dragFrom.current; dragFrom.current = null; setOver(null); if (from !== null) move(from, idx); }}
            className={"group relative flex flex-col items-center gap-1 rounded-[14px] px-1 py-1 transition "
              + (arranging ? "cursor-grab border border-dashed border-line/80 active:cursor-grabbing " : "hover:bg-panel2 ")
              + (over === idx && dragFrom.current !== null ? "ring-2 ring-accent/70 " : "")}>
            {arranging && order.length > 1 && (
              <button onClick={() => remove(i.href)} aria-label="remove tile" title={t("شيلها", "Remove")}
                className="absolute end-0 top-0 z-10 grid h-[15px] w-[15px] place-items-center rounded-full border border-line bg-bg text-[10px] font-black text-mute hover:border-warn hover:text-warn">×</button>
            )}
            <Link href={i.href} draggable={false} className="flex w-full flex-col items-center gap-1">
              <span className="icon-tile grid place-items-center text-accent transition group-hover:-translate-y-0.5"
                style={{ width: tile, height: tile, borderRadius: Math.round(tile * 0.33) }}>
                <Icon name={i.icon} weight={2.6}  style={{ width: Math.round(tile * 0.8), height: Math.round(tile * 0.8) }} />
              </span>
              <span className="text-center text-[11.5px] font-bold leading-tight text-ink/90">{ar ? i.ar : i.en}</span>
            </Link>
          </div>
        ))}
      </div>

      {!loaded && <div className="mt-1 text-[10px] text-mute">{t("بيتم التحميل...", "Loading...")}</div>}
    </div>
  );
}
