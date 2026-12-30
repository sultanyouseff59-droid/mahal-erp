"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useApp } from "@/lib/ctx";
import { clearLayout, loadLayout, saveLayout } from "@/lib/layouts";

/**
 * Arrange any screen («تخصيص» / F1).
 *
 * F1 (or the header button) turns what is on screen into movable blocks. A block moves when you drag
 * it from anywhere on it, not from a small handle: the whole block is the target, the corners resize
 * it, and a bar on the block carries «جوّه» (arrange what is inside it) and ✕ (hide it).
 *
 * «فضّي الشاشة» hides everything on the screen and leaves it empty; the add panel then lists
 * everything that can be put back, and each item you pick appears at a free spot, ready to move,
 * resize and pin. «رجّع كل حاجة» brings the whole screen back in one press.
 *
 * The default look never changes on its own: nothing is touched until the user moves something, and an
 * arrangement that no longer matches the screen (the page changed in an update) is ignored rather than
 * applied to the wrong element. Arrangements are stored per user, per screen and per window size, in the
 * database, in percentages, so a different window size or a maximise keeps them usable.
 */
type Geo = { x: number; y: number; w: number; h: number };
type Level = { sig: string[]; boxes: Record<string, Geo>; hidden: number[] };
type Blob = Record<string, Level>;
type CatItem = { path: number[]; label: string; depth: number };

const MOVE_PROPS = ["position", "left", "top", "width", "height", "zIndex", "minHeight", "minWidth"];
const bucketOf = (w: number, h: number) => `${Math.round(w / 120) * 120}x${Math.round(h / 120) * 120}`;
const emptyLevel = (): Level => ({ sig: [], boxes: {}, hidden: [] });

function kidsOf(el: Element | null): HTMLElement[] {
  if (!el) return [];
  return Array.from(el.children).filter((n) => {
    const h = n as HTMLElement;
    return !h.hasAttribute("data-cf-skip") && h.tagName !== "SCRIPT" && h.tagName !== "STYLE";
  }) as HTMLElement[];
}
function arrangeRoot(): HTMLElement | null {
  return (document.querySelector("[data-arrange-root]") as HTMLElement | null) ?? (document.querySelector("main") as HTMLElement | null);
}
function walk(root: HTMLElement, path: number[]): HTMLElement | null {
  let cur: HTMLElement | null = root;
  for (const i of path) { cur = kidsOf(cur)[i] ?? null; if (!cur) return null; }
  return cur;
}
/** A short human name for a block, or "" when the element has nothing worth showing. */
function labelOf(el: HTMLElement): string {
  const named = (el.getAttribute("aria-label") || el.getAttribute("title") || "").replace(/\s+/g, " ").trim();
  if (named) return named.slice(0, 30);
  const img = Array.from(el.children).find((c) => c.tagName === "IMG" && (c.getAttribute("alt") || "").trim());
  const alt = (img?.getAttribute("alt") || "").replace(/\s+/g, " ").trim();
  if (alt) return alt.slice(0, 30);
  const txt = (el.innerText || "").replace(/\s+/g, " ").trim();
  if (txt && txt.length <= 34) return txt;
  // a block with no words of its own is usually one field: name it by that field
  if (!txt) {
    const field = el.querySelector("input[placeholder],textarea[placeholder]");
    const ph = (field?.getAttribute("placeholder") || "").replace(/\s+/g, " ").trim();
    if (ph) return ph.slice(0, 30);
  }
  return "";
}

export default function ScreenArrange({ screen, hostId }: { screen: string; hostId?: string }) {
  const { t } = useApp();
  const [, bump] = useState(0);
  const rerender = useCallback(() => bump((x) => x + 1), []);
  const [mode, setMode] = useState(false);
  const path = useRef<number[]>([]);
  const geo = useRef<Geo[]>([]);
  const blob = useRef<Blob>({});
  const drag = useRef<{ i: number; mode: string; sx: number; sy: number; g: Geo; cr: DOMRect } | null>(null);
  const [container, setContainer] = useState<HTMLElement | null>(null);
  const [host, setHost] = useState<HTMLElement | null>(null);
  const [busy, setBusy] = useState(false);
  const [mounted, setMounted] = useState(false);
  useEffect(() => { setMounted(true); }, []);
  const [moving, setMoving] = useState<{ i: number; mode: string } | null>(null);
  const [sel, setSel] = useState(-1);
  const [panel, setPanel] = useState(false);
  // the level being arranged, in state as well as in the ref: the render has to see the same path
  const [pathState, setPathState] = useState<number[]>([]);
  const [catTick, setCatTick] = useState(0);

  const levelKey = useCallback((p: number[]) => {
    const root = arrangeRoot(); if (!root) return "";
    const r = root.getBoundingClientRect();
    return `${screen}|${bucketOf(r.width, r.height)}|${p.join(".")}`;
  }, [screen]);

  const measure = useCallback((cont: HTMLElement): Geo[] => {
    const cr = cont.getBoundingClientRect();
    return kidsOf(cont).map((k) => {
      const r = k.getBoundingClientRect();
      return { x: ((r.left - cr.left) / cr.width) * 100, y: ((r.top - cr.top) / cr.height) * 100, w: (r.width / cr.width) * 100, h: (r.height / cr.height) * 100 };
    });
  }, []);

  const paintOne = useCallback((el: HTMLElement, g: Geo) => {
    el.dataset.cfMoved = "1";
    el.style.position = "absolute";
    el.style.left = g.x + "%"; el.style.top = g.y + "%";
    el.style.width = g.w + "%"; el.style.height = g.h + "%";
    el.style.minHeight = "0"; el.style.minWidth = "0";
    el.style.zIndex = "1";
  }, []);

  const paintLevel = useCallback((cont: HTMLElement, lv: Level | undefined) => {
    const kids = kidsOf(cont);
    if (lv && lv.sig.length === kids.length && kids.every((k, i) => k.tagName.toLowerCase() === lv.sig[i])) {
      if (Object.keys(lv.boxes).length) cont.style.position = "relative";
      kids.forEach((k, i) => {
        const g = lv.boxes[String(i)];
        if (g) paintOne(k, g);
        if (lv.hidden.includes(i)) { k.style.display = "none"; k.dataset.cfHidden = "1"; }
      });
      // a level the user emptied keeps the size of the screen, so the empty canvas is still usable
      if (kids.length > 0 && lv.hidden.length >= kids.length) {
        const h = arrangeRoot()?.getBoundingClientRect().height ?? 520;
        cont.style.position = "relative";
        cont.style.minHeight = Math.round(h * 0.6) + "px";
        cont.dataset.cfMin = "1";
      } else if (cont.dataset.cfMin) {
        cont.style.minHeight = ""; delete cont.dataset.cfMin;
      }
      return true;
    }
    return false;
  }, [paintOne]);

  const applyAll = useCallback(() => {
    const root = arrangeRoot(); if (!root) return;
    const r = root.getBoundingClientRect();
    const prefix = `${screen}|${bucketOf(r.width, r.height)}|`;
    Object.keys(blob.current).filter((k) => k.startsWith(prefix)).sort((a, b) => a.length - b.length).forEach((k) => {
      const cont = walk(root, k.slice(prefix.length).split(".").filter((s) => s !== "").map(Number)) ?? (k.slice(prefix.length) === "" ? root : null);
      if (cont) paintLevel(cont, blob.current[k]);
    });
  }, [paintLevel, screen]);

  const resetPainted = useCallback(() => {
    document.querySelectorAll<HTMLElement>("[data-cf-moved]").forEach((el) => {
      MOVE_PROPS.forEach((p) => { (el.style as any)[p] = ""; });
      delete el.dataset.cfMoved;
    });
    document.querySelectorAll<HTMLElement>("[data-cf-hidden]").forEach((el) => { el.style.display = ""; delete el.dataset.cfHidden; });
    document.querySelectorAll<HTMLElement>("[data-cf-min]").forEach((el) => { el.style.minHeight = ""; delete el.dataset.cfMin; });
  }, []);

  // load the stored arrangement once, then paint it
  useEffect(() => {
    let alive = true;
    loadLayout().then((raw) => {
      if (!alive) return;
      try { const p = JSON.parse(raw); if (p && typeof p === "object") blob.current = p as Blob; } catch {}
      applyAll();
    });
    return () => { alive = false; };
  }, [applyAll]);

  // the screen mounts in stages (data arrives after the first paint), so paint the stored arrangement
  // a few times as the page settles; painting the same values twice changes nothing
  useEffect(() => {
    const paint = () => { if (!mode) { try { applyAll(); } catch {} } };
    const ids = [120, 500, 1200, 2400, 4000].map((ms) => setTimeout(paint, ms));
    return () => ids.forEach(clearTimeout);
  }, [applyAll, mode]);

  // the screen mounts in stages (data arrives after the first paint), so paint the stored arrangement
  // a few times as the page settles; painting the same values twice changes nothing
  useEffect(() => {
    const paint = () => { if (!mode) { try { applyAll(); } catch {} } };
    const ids = [120, 500, 1200, 2400, 4000].map((ms) => setTimeout(paint, ms));
    return () => ids.forEach(clearTimeout);
  }, [applyAll, mode]);

  // re-apply after a window resize (a different size has its own arrangement)
  useEffect(() => {
    let timer: any = null;
    const f = () => { clearTimeout(timer); timer = setTimeout(() => { if (!mode) { resetPainted(); applyAll(); } }, 250); };
    window.addEventListener("resize", f);
    return () => { window.removeEventListener("resize", f); clearTimeout(timer); };
  }, [applyAll, resetPainted, mode]);

  useEffect(() => {
    const find = () => {
      setContainer(arrangeRoot());
      setHost(hostId ? document.getElementById(hostId) : document.getElementById("cf-controls-host"));
    };
    find();
    const id = setTimeout(find, 400);
    return () => clearTimeout(id);
  }, [hostId, screen]);

  const enterLevel = useCallback((p: number[]) => {
    const root = arrangeRoot(); if (!root) return;
    let q = [...p];
    let cont = walk(root, q);
    // a screen is usually wrapped in one full-size div; skip those pass-through levels so F1 lands on
    // the blocks that actually make up the screen instead of on one block that fills it
    for (let guard = 0; guard < 6 && cont; guard++) {
      const kids = kidsOf(cont);
      if (kids.length !== 1) break;
      const inner = kidsOf(kids[0]);
      if (inner.length < 2) break;
      q = [...q, 0];
      cont = kids[0];
    }
    if (!cont) return;
    path.current = q;
    setPathState(q);
    try { if (cont !== document.body && getComputedStyle(cont).position === "static") cont.style.position = "relative"; } catch {}
    setContainer(cont);
    geo.current = measure(cont);
    setMode(true);
    setSel(-1);
    rerender();
  }, [measure, rerender]);

  const start = useCallback(() => { enterLevel([]); }, [enterLevel]);

  const save = useCallback(async () => {
    setMode(false);
    drag.current = null;
    setMoving(null);
    setPanel(false);
    setSel(-1);
    setBusy(true);
    const ok = await saveLayout(JSON.stringify(blob.current));
    setBusy(false);
    if (!ok) { /* the browser copy already holds it; the next save retries */ }
    rerender();
  }, [rerender]);

  const resetScreen = useCallback(async () => {
    const root = arrangeRoot(); if (!root) return;
    // the whole screen goes back, at every window size, not only the one on screen now
    const prefix = `${screen}|`;
    Object.keys(blob.current).forEach((k) => { if (k.startsWith(prefix)) delete blob.current[k]; });
    resetPainted();
    setMode(false); path.current = []; setPathState([]); geo.current = []; setPanel(false); setSel(-1);
    setContainer(root);
    await saveLayout(JSON.stringify(blob.current));
    rerender();
  }, [resetPainted, rerender, screen]);

  const resetAll = useCallback(async () => {
    blob.current = {};
    resetPainted();
    setMode(false); path.current = []; geo.current = []; setPanel(false); setSel(-1);
    await clearLayout();
    rerender();
  }, [resetPainted, rerender]);

  const up = useCallback(() => {
    if (!path.current.length) return;
    enterLevel(path.current.slice(0, -1));
  }, [enterLevel]);

  const levelNow = useCallback((): Level => {
    const k = levelKey(path.current);
    const sig = container ? kidsOf(container).map((x) => x.tagName.toLowerCase()) : [];
    const lv = (k && blob.current[k]) || emptyLevel();
    lv.sig = sig;
    if (k) blob.current[k] = lv;
    return lv;
  }, [container, levelKey]);

  const toggleHidden = useCallback((i: number) => {
    if (!container) return;
    const lv = levelNow();
    lv.hidden = lv.hidden.includes(i) ? lv.hidden.filter((x) => x !== i) : [...lv.hidden, i];
    const kid = kidsOf(container)[i];
    if (kid) {
      if (lv.hidden.includes(i)) { kid.style.display = "none"; kid.dataset.cfHidden = "1"; }
      else { kid.style.display = ""; delete kid.dataset.cfHidden; }
    }
    geo.current = measure(container);
    setCatTick((x) => x + 1);
    rerender();
  }, [container, levelNow, measure, rerender]);

  /** Hide everything on this screen and keep the canvas its own size, so the empty screen is usable. */
  const emptyScreen = useCallback(() => {
    if (!container) return;
    const kids = kidsOf(container);
    const cr = container.getBoundingClientRect();
    const lv = levelNow();
    lv.boxes = {};
    lv.hidden = kids.map((_, i) => i);
    container.style.position = "relative";
    if (cr.height > 60) { container.style.minHeight = Math.round(cr.height) + "px"; container.dataset.cfMin = "1"; }
    kids.forEach((k) => { k.style.display = "none"; k.dataset.cfHidden = "1"; });
    geo.current = measure(container);
    setPanel(true);
    setSel(-1);
    setCatTick((x) => x + 1);
    rerender();
  }, [container, levelNow, measure, rerender]);

  /** Everything on this screen comes back in its own place, at every level, and the mode stays on. */
  const showAll = useCallback(() => {
    Object.keys(blob.current).forEach((k) => { if (k.startsWith(`${screen}|`)) delete blob.current[k]; });
    resetPainted();
    setPanel(false);
    setSel(-1);
    path.current = [];
    setPathState([]);
    enterLevel([]);
  }, [enterLevel, resetPainted, screen]);

  /** Add one element back: its whole chain becomes visible and it lands on a free spot. */
  const addItem = useCallback((item: CatItem) => {
    const root = arrangeRoot(); if (!root) return;
    const r0 = root.getBoundingClientRect();
    const bucket = bucketOf(r0.width, r0.height);
    const keyOf = (p: number[]) => `${screen}|${bucket}|${p.join(".")}`;
    // the element's real path in the page, whatever level the user happens to be arranging
    const pathOf = (el: HTMLElement): number[] | null => {
      const p: number[] = [];
      let cur: HTMLElement | null = el;
      while (cur && cur !== root) {
        const par: HTMLElement | null = cur.parentElement;
        if (!par) return null;
        const idx = kidsOf(par).indexOf(cur);
        if (idx < 0) return null;
        p.unshift(idx);
        cur = par;
      }
      return cur === root ? p : null;
    };
    // walk down the chain, making every parent visible on the way, or the item would land inside
    // something that is still hidden and the user would see nothing
    let cont: HTMLElement = root;
    let kid: HTMLElement | null = null;
    for (let d = 0; d < item.path.length; d++) {
      kid = kidsOf(cont)[item.path[d]] ?? null;
      if (!kid) return;
      if (kid.dataset.cfHidden === "1") {
        kid.style.display = "";
        delete kid.dataset.cfHidden;
        const pp = pathOf(cont);
        const k = pp ? keyOf(pp) : "";
        const lv = k ? blob.current[k] : undefined;
        if (lv) { lv.hidden = lv.hidden.filter((x) => x !== item.path[d]); blob.current[k] = lv; }
      }
      if (d < item.path.length - 1) cont = kid;
    }
    if (!kid) return;
    // the element goes absolute, which can collapse the block it sits in, so give this level a floor
    // height first; the box is then measured against the height the user will actually see
    const natRect = kid.getBoundingClientRect();
    const cr0 = cont.getBoundingClientRect();
    const wantH = Math.max(cr0.height, natRect.height + 90, 240);
    if (cr0.height < wantH - 1) { cont.style.minHeight = Math.round(wantH) + "px"; cont.dataset.cfMin = "1"; }
    try { if (getComputedStyle(cont).position === "static") cont.style.position = "relative"; } catch {}
    const cr2 = cont.getBoundingClientRect();
    const pp = pathOf(cont) ?? [];
    const k = keyOf(pp);
    const sig = kidsOf(cont).map((x) => x.tagName.toLowerCase());
    const lv = blob.current[k] ?? { sig, boxes: {}, hidden: [] };
    lv.sig = sig;
    const idx = item.path[item.path.length - 1];
    const w = Math.min(Math.max(16, cr2.width ? (natRect.width / cr2.width) * 100 : 34), 92);
    const h = Math.min(Math.max(9, cr2.height ? (natRect.height / cr2.height) * 100 : 14), 92);
    const n = Object.keys(lv.boxes).length;
    // land away from the add panel (it sits on the end side), so what he picked is right there in view
    const rtl = typeof document !== "undefined" && document.documentElement.dir === "rtl";
    const x0 = rtl ? 96 - w - (n % 3) * 30 : 4 + (n % 3) * 30;
    const g: Geo = { x: Math.min(Math.max(2, x0), 100 - w), y: Math.min(4 + (Math.floor(n / 3) % 4) * 20, 100 - h), w, h };
    lv.boxes[String(idx)] = g;
    blob.current[k] = lv;
    kid.style.display = "";
    delete kid.dataset.cfHidden;
    paintOne(kid, g);
    // show the level that holds it, so it is right there to grab
    path.current = pp;
    setPathState(pp);
    setContainer(cont);
    geo.current = measure(cont);
    setSel(idx);
    // close the list so the element he picked is in plain view, ready to drag; «أضف عنصر» reopens it
    setPanel(false);
    setCatTick((x) => x + 1);
    rerender();
  }, [measure, paintOne, rerender, screen]);

  /** Show a hidden element again: back in its own place when it has one, on a free spot otherwise. */
  const showOne = useCallback((i: number) => {
    const k = levelKey(path.current);
    const lv = k ? blob.current[k] : undefined;
    if (lv && lv.boxes[String(i)]) toggleHidden(i);
    else addItem({ path: [...path.current, i], label: labelOf(kidsOf(container)[i] ?? document.createElement("div")), depth: 0 });
  }, [addItem, container, levelKey, toggleHidden]);

  const catalog = useCallback((): CatItem[] => {
    const root = arrangeRoot(); if (!root) return [];
    const out: CatItem[] = [];
    const visit = (el: HTMLElement, p: number[], depth: number) => {
      if (depth > 3 || out.length >= 140) return;
      kidsOf(el).forEach((k, i) => {
        const q = [...p, i];
        const label = labelOf(k);
        if (label) out.push({ path: q, label, depth });
        visit(k, q, depth + 1);
      });
    };
    visit(root, [], 0);
    return out;
  }, []);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const cat = useMemo(() => (panel ? catalog() : []), [panel, catalog, container, catTick]);

  // F1 enters and leaves the mode; capture phase so no browser/Electron default or screen shortcut sees it
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if (e.key !== "F1") return;
      e.preventDefault(); e.stopPropagation();
      if (mode) save(); else start();
    };
    window.addEventListener("keydown", k, true);
    return () => window.removeEventListener("keydown", k, true);
  }, [mode, save, start]);

  // dragging and resizing: the whole block is the target, the corners resize it
  useEffect(() => {
    if (!mode || !container) return;
    const clamp = (g: Geo): Geo => {
      const w = Math.min(Math.max(4, g.w), 100), h = Math.min(Math.max(3, g.h), 100);
      return { x: Math.min(Math.max(0, g.x), 100 - w), y: Math.min(Math.max(0, g.y), 100 - h), w, h };
    };
    const down = (e: PointerEvent) => {
      const el = e.target as HTMLElement;
      if (!el || el.closest("[data-cf-panel]") || el.closest("[data-cf-tb]")) return;
      const box = el.closest("[data-cf-box]") as HTMLElement | null;
      if (!box) return;
      const i = Number(box.dataset.cfBox);
      if (!geo.current[i]) return;
      const handle = el.closest("[data-cf-handle]") as HTMLElement | null;
      drag.current = { i, mode: handle?.dataset.cfHandle || "move", sx: e.clientX, sy: e.clientY, g: { ...geo.current[i] }, cr: container.getBoundingClientRect() };
      setSel(i);
      setMoving({ i, mode: drag.current.mode });
      e.preventDefault();
      e.stopPropagation();
    };
    const move = (e: PointerEvent) => {
      const d = drag.current; if (!d) return;
      const dx = ((e.clientX - d.sx) / d.cr.width) * 100, dy = ((e.clientY - d.sy) / d.cr.height) * 100;
      const g = { ...d.g };
      if (d.mode === "move") { g.x += dx; g.y += dy; }
      else {
        if (d.mode.includes("e")) g.w += dx;
        if (d.mode.includes("s")) g.h += dy;
        if (d.mode.includes("w")) { g.x += dx; g.w -= dx; }
        if (d.mode.includes("n")) { g.y += dy; g.h -= dy; }
      }
      const next = [...geo.current]; next[d.i] = clamp(g); geo.current = next;
      const lv = levelNow();
      lv.boxes[String(d.i)] = next[d.i];
      const kid = kidsOf(container)[d.i];
      if (kid) { paintOne(kid, next[d.i]); kid.style.zIndex = "5"; }
      rerender();
    };
    const up2 = () => {
      if (!drag.current) return;
      const i = drag.current.i;
      drag.current = null;
      setMoving(null);
      const kid = kidsOf(container)[i];
      if (kid) kid.style.zIndex = "1";
      rerender();
    };
    const dbl = (e: MouseEvent) => {
      const el = e.target as HTMLElement;
      if (!el || el.closest("[data-cf-panel]") || el.closest("[data-cf-tb]")) return;
      const box = el.closest("[data-cf-box]") as HTMLElement | null; if (!box) return;
      const i = Number(box.dataset.cfBox);
      e.preventDefault(); e.stopPropagation();
      enterLevel([...path.current, i]);
    };
    container.addEventListener("pointerdown", down);
    container.addEventListener("dblclick", dbl);
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up2);
    window.addEventListener("pointercancel", up2);
    return () => {
      container.removeEventListener("pointerdown", down); container.removeEventListener("dblclick", dbl);
      window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up2); window.removeEventListener("pointercancel", up2);
    };
  }, [mode, container, enterLevel, levelNow, paintOne, rerender]);

  // what is hidden is read from the elements themselves, so the panel always matches the screen
  const hiddenHere = kidsOf(container)
    .map((k, i) => ({ k, i }))
    .filter((x) => x.k.dataset.cfHidden === "1")
    .map((x) => ({ i: x.i, label: labelOf(x.k) || `${x.i + 1}` }));

  const btn = "shrink-0 whitespace-nowrap rounded-full border border-line bg-panel px-3 py-1.5 text-xs font-black text-ink shadow-sm hover:border-accent";
  const controls = (
    <div data-cf-controls className="flex shrink-0 flex-wrap items-center gap-1.5">
      {!mode ? null : (<>
        {pathState.length > 0 && (
          <button type="button" data-custom-up onClick={up} className={btn}>{t("رجوع", "Back")}</button>
        )}
        <button type="button" data-custom-empty onClick={emptyScreen} title={t("اخفي كل حاجة وابدأ شاشة فاضية", "Hide everything and start empty")} className={btn}>{t("فضّي الشاشة", "Empty the screen")}</button>
        <button type="button" data-custom-add onClick={() => { setPanel((v) => !v); setCatTick((x) => x + 1); }} className={btn}>{t("أضف عنصر", "Add an element")}</button>
        <button type="button" data-custom-showall onClick={showAll} className={btn}>{t("رجّع كل حاجة", "Put it all back")}</button>
        <button type="button" data-custom-save onClick={save} title={t("ثبّت الترتيب (F1)", "Save the layout (F1)")} className="flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full bg-accent px-3 py-1.5 text-xs font-black text-white shadow">
          <span className="hidden lg:inline">{busy ? t("بيحفظ…", "Saving…") : t("تثبيت", "Save layout")}</span><span className="rounded bg-white/20 px-1 text-[10px] leading-4">F1</span>
        </button>
        <button type="button" data-custom-reset onClick={resetScreen} className={btn}>{t("استرجاع", "Restore")}</button>
        <button type="button" data-custom-reset-all onClick={resetAll} className={btn}>{t("رجّع كل الشاشات", "Reset all screens")}</button>
      </>)}
    </div>
  );

  const handles = ["nw", "n", "ne", "e", "se", "s", "sw", "w"];
  // every block gets a few pixels of extra hit area around it, so small icons are easy to grab
  const PAD = 7;
  const crect = container ? container.getBoundingClientRect() : null;
  const padX = crect && crect.width ? (PAD / crect.width) * 100 : 0;
  const padY = crect && crect.height ? (PAD / crect.height) * 100 : 0;
  return (<>
    {/* The fallback portal may only appear after mount: on the server `document` does not exist and
        nothing is rendered, so rendering it during hydration made the two sides disagree
        (React #418/#423). `mounted` starts false on both sides and flips in an effect. */}
    {controls && (host ? createPortal(controls, host)
      : (mounted ? createPortal(<div data-cf-skip className="fixed z-[60]" style={{ top: 70, insetInlineStart: 12 }}>{controls}</div>, document.body) : null))}
    {mode && container && createPortal(
      <div data-cf-skip className="pointer-events-none absolute inset-0 z-30">
        {sel < 0 && <div data-cf-panel className="pointer-events-none absolute inset-x-0 top-0 z-40 flex justify-center pt-1">
          <div className="max-w-[92%] rounded-full bg-ink/85 px-3 py-1 text-center text-[11px] font-bold text-white shadow-lg">
            {t("دوس على أي بلوك يطلع شريطه • اسحبه من أي مكان فيه • اسحب الأركان لتكبّره • ⤵ ترتّب اللي جواه • ✕ تخفيه", "Tap a block to show its bar • drag it from anywhere • drag a corner to resize • ⤵ arranges inside • ✕ hides it")}
          </div>
        </div>}
        {kidsOf(container).map((k, i) => {
          const g = geo.current[i]; if (!g) return null;
          if (k.dataset.cfHidden === "1") return null;
          const isMoving = moving?.i === i;
          return (
            <div key={i} data-cf-box={i} data-cf-grip className="pointer-events-auto absolute"
              style={{ left: g.x - padX + "%", top: g.y - padY + "%", width: g.w + padX * 2 + "%", height: g.h + padY * 2 + "%", touchAction: "none", cursor: isMoving ? "grabbing" : "grab" }}>
              <div className="pointer-events-none absolute" style={{ inset: PAD }}>
              <span className={`pointer-events-none absolute inset-0 rounded-md border-2 ${isMoving ? "border-accent bg-accent/10" : sel === i ? "border-accent" : "border-dashed border-accent/60"}`} />
              {sel === i && (
                <div data-cf-tb className="pointer-events-auto absolute z-20 flex items-center gap-1 whitespace-nowrap"
                  style={{ left: "50%", transform: "translateX(-50%)", top: g.y < 9 ? "100%" : -34, marginTop: g.y < 9 ? 6 : 0 }}>
                  <span className="max-w-[170px] truncate rounded-full bg-ink/90 px-2.5 py-1 text-[11px] font-bold text-white shadow">{labelOf(k) || `${i + 1}`}</span>
                  <button type="button" data-cf-in={i} title={t("افتح البلوك وارتّب اللي جواه", "Arrange inside this block")} onClick={() => enterLevel([...path.current, i])}
                    className="grid h-8 w-8 place-items-center rounded-full bg-accent text-[14px] font-black leading-none text-white shadow-lg">⤵</button>
                  <button type="button" data-cf-hide={i} title={t("إخفاء", "Hide")} onClick={() => toggleHidden(i)}
                    className="grid h-8 w-8 place-items-center rounded-full bg-rose-600 text-[14px] font-black leading-none text-white shadow-lg">✕</button>
                </div>
              )}
              {handles.map((h) => {
                const big = h.length === 2;
                const s = big ? 20 : 14;
                return (
                  <span key={h} data-cf-handle={h} title={t("اسحب للتكبير", "Drag to resize")}
                    className={`pointer-events-auto absolute rounded-md border-2 border-white bg-accent shadow ${big ? "z-10" : ""}`}
                    style={{
                      width: s, height: s,
                      ...(h.includes("n") ? { top: -(s / 2) } : h.includes("s") ? { bottom: -(s / 2) } : { top: "50%", marginTop: -(s / 2) }),
                      ...(h.includes("w") ? { left: -(s / 2) } : h.includes("e") ? { right: -(s / 2) } : { left: "50%", marginLeft: -(s / 2) }),
                      cursor: h === "n" || h === "s" ? "ns-resize" : h === "e" || h === "w" ? "ew-resize" : "nwse-resize",
                    }} />
                );
              })}
              </div>
            </div>
          );
        })}
        {panel && (
          <div data-cf-panel className="pointer-events-auto absolute bottom-3 end-3 z-50 flex max-h-[78%] w-[280px] flex-col overflow-hidden rounded-xl border border-line bg-panel shadow-2xl">
            <div className="flex items-center justify-between gap-2 border-b border-line px-2.5 py-2">
              <span className="text-[11px] font-black text-accent">{t("اضغط عنصر ينزل على الشاشة", "Tap an element to place it")}</span>
              <button type="button" data-cf-close onClick={() => setPanel(false)} className="grid h-6 w-6 place-items-center rounded-full bg-panel2 text-[12px] font-black text-ink">✕</button>
            </div>
            <div className="overflow-auto p-1">
              {cat.length === 0 && <div className="p-2 text-[11px] font-bold text-muted">{t("مفيش عناصر هنا", "Nothing here")}</div>}
              {cat.map((it) => (
                <button key={it.path.join(".")} type="button" data-cf-add={it.path.join(".")} onClick={() => addItem(it)}
                  className="flex w-full items-center rounded-lg py-1.5 pe-2 text-start text-[11px] font-bold text-ink hover:bg-accent/10"
                  style={{ paddingInlineStart: 8 + it.depth * 12 }}>
                  <span className="truncate">{it.label}</span>
                </button>
              ))}
            </div>
          </div>
        )}
        {hiddenHere.length > 0 && (
          <div data-cf-panel className="pointer-events-auto absolute bottom-3 start-3 z-40 max-w-[320px] rounded-xl border border-line bg-panel p-2 text-[11px] font-bold text-ink shadow-xl">
            <div className="mb-1 flex items-center justify-between gap-2 px-1">
              <span className="text-[11px] font-black text-accent">{t("مخفي هنا — دوس يظهر", "Hidden here - tap to show")}</span>
              <button type="button" data-cf-showall onClick={showAll} className="rounded-full border border-line px-2 py-0.5 text-[10px]">{t("رجّع الكل", "All back")}</button>
            </div>
            <div className="flex flex-wrap gap-1">
              {hiddenHere.map((h) => (
                <button key={h.i} type="button" data-cf-unhide={h.i} onClick={() => showOne(h.i)}
                  className="rounded-full border border-line bg-panel2 px-2.5 py-1 text-[11px] hover:border-accent">{t("إظهار", "Show")} {h.label}</button>
              ))}
            </div>
          </div>
        )}
      </div>, container)}
  </>);
}
