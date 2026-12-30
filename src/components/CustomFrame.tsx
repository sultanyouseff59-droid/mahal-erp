"use client";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useApp } from "@/lib/ctx";

/**
 * Arrange-a-screen frame: «تخصيص» turns the direct children of the frame into free blocks you can
 * drag by their grip and resize from their eight handles, «تثبيت» saves the layout, «استرجاع» puts
 * the original one back. A layout is stored per user and per window size (rounded to 120px), in
 * percentages, so a resize or maximise keeps it usable; anything that would leave the frame is
 * clamped back in. The blocks keep working while you arrange them: only the grip and the handles
 * take the pointer.
 */
type Geo = { x: number; y: number; w: number; h: number };
const bucketOf = (w: number, h: number) => `${Math.round(w / 120) * 120}x${Math.round(h / 120) * 120}`;
const keyOf = (id: string, uid: unknown, b: string) => `mam_layout_${id}_${uid ?? "anon"}_${b}`;

export default function CustomFrame({ id, className = "", style, nested = false, children }: { id: string; className?: string; style?: React.CSSProperties; nested?: boolean; children: React.ReactNode }) {
  const { t, me } = useApp();
  const ref = useRef<HTMLDivElement>(null);
  const [on, setOn] = useState(false);
  const fire = (ev: string) => { if (!nested) window.dispatchEvent(new CustomEvent("mam-cf-" + ev)); };
  const [geo, setGeo] = useState<Geo[] | null>(null);
  const geoRef = useRef<Geo[] | null>(null);
  const drag = useRef<{ i: number; mode: string; sx: number; sy: number; g: Geo; cr: DOMRect } | null>(null);

  const blocks = () => Array.from(ref.current?.children ?? []).filter((n) => !(n as HTMLElement).dataset.cfSkip) as HTMLElement[];

  const measure = (): Geo[] => {
    const c = ref.current; if (!c) return [];
    const cr = c.getBoundingClientRect();
    return blocks().map((k) => { const r = k.getBoundingClientRect(); return { x: (r.left - cr.left) / cr.width * 100, y: (r.top - cr.top) / cr.height * 100, w: (r.width / cr.width) * 100, h: (r.height / cr.height) * 100 }; });
  };

  const paint = (g: Geo[]) => {
    blocks().forEach((k, i) => {
      const q = g[i]; if (!q) return;
      k.style.position = "absolute";
      k.style.left = q.x + "%"; k.style.top = q.y + "%";
      k.style.width = q.w + "%"; k.style.height = q.h + "%";
      k.style.minHeight = "0"; k.style.zIndex = "1";
    });
  };
  const unpaint = () => {
    blocks().forEach((k) => { k.style.position = ""; k.style.left = ""; k.style.top = ""; k.style.width = ""; k.style.height = ""; k.style.minHeight = ""; k.style.zIndex = ""; });
  };

  const load = useCallback(() => {
    const c = ref.current; if (!c) return;
    const cr = c.getBoundingClientRect();
    let saved: Geo[] | null = null;
    try { saved = JSON.parse(localStorage.getItem(keyOf(id, me?.id, bucketOf(cr.width, cr.height))) || "null"); } catch {}
    if (saved && saved.length) { geoRef.current = saved; setGeo(saved); paint(saved); }
    else { geoRef.current = null; setGeo(null); unpaint(); }
  }, [id, me?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useLayoutEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (!nested) return;
    const a = () => start(), b = () => { if (geoRef.current) { try { const c = ref.current!; const cr = c.getBoundingClientRect(); localStorage.setItem(keyOf(id, me?.id, bucketOf(cr.width, cr.height)), JSON.stringify(geoRef.current)); } catch {} } setOn(false); }, d = () => reset();
    window.addEventListener("mam-cf-start", a); window.addEventListener("mam-cf-save", b); window.addEventListener("mam-cf-reset", d);
    return () => { window.removeEventListener("mam-cf-start", a); window.removeEventListener("mam-cf-save", b); window.removeEventListener("mam-cf-reset", d); };
  }, [nested, id, me?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!nested) return;
    const a = () => start(), b = () => { if (geoRef.current) { try { const c = ref.current!; const cr = c.getBoundingClientRect(); localStorage.setItem(keyOf(id, me?.id, bucketOf(cr.width, cr.height)), JSON.stringify(geoRef.current)); } catch {} } setOn(false); }, d = () => reset();
    window.addEventListener("mam-cf-start", a); window.addEventListener("mam-cf-save", b); window.addEventListener("mam-cf-reset", d);
    return () => { window.removeEventListener("mam-cf-start", a); window.removeEventListener("mam-cf-save", b); window.removeEventListener("mam-cf-reset", d); };
  }, [nested, id, me?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const f = () => { if (!on) load(); };
    window.addEventListener("resize", f);
    return () => window.removeEventListener("resize", f);
  }, [load, on]);

  const start = () => { const g = geoRef.current ?? measure(); geoRef.current = g; setGeo(g); paint(g); setOn(true); fire("start"); };
  const save = () => {
    const c = ref.current; if (!c) return;
    const cr = c.getBoundingClientRect();
    try { localStorage.setItem(keyOf(id, me?.id, bucketOf(cr.width, cr.height)), JSON.stringify(geoRef.current ?? [])); } catch {}
    setOn(false); fire("save");
  };
  const reset = () => {
    const c = ref.current; if (!c) return;
    const cr = c.getBoundingClientRect();
    try { localStorage.removeItem(keyOf(id, me?.id, bucketOf(cr.width, cr.height))); } catch {}
    geoRef.current = null; setGeo(null); unpaint(); setOn(false); fire("reset");
  };

  useEffect(() => {
    if (!on) return;
    const c = ref.current; if (!c) return;
    const clamp = (g: Geo): Geo => {
      const w = Math.min(Math.max(6, g.w), 100), h = Math.min(Math.max(4, g.h), 100);
      return { x: Math.min(Math.max(0, g.x), 100 - w), y: Math.min(Math.max(0, g.y), 100 - h), w, h };
    };
    const down = (e: PointerEvent) => {
      const el = (e.target as HTMLElement).closest("[data-cf-grip],[data-cf-handle]") as HTMLElement | null;
      if (!el) return;
      const box = el.closest("[data-cf-box]") as HTMLElement | null; if (!box) return;
      const i = Number(box.dataset.cfBox);
      const list = geoRef.current; if (!list) return;
      drag.current = { i, mode: el.dataset.cfHandle || "move", sx: e.clientX, sy: e.clientY, g: { ...list[i] }, cr: c.getBoundingClientRect() };
      e.preventDefault();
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
      const list = [...(geoRef.current as Geo[])];
      list[d.i] = clamp(g);
      geoRef.current = list; setGeo(list); paint(list);
    };
    const up = () => { drag.current = null; };
    c.addEventListener("pointerdown", down);
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    return () => { c.removeEventListener("pointerdown", down); window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); };
  }, [on]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div ref={ref} className={className} style={{ ...style, position: "relative" }} data-cf-root={id}>
      {children}

      <div data-cf-skip className="absolute z-40 flex items-center gap-1.5" style={{ top: 4, insetInlineEnd: 6, display: nested ? "none" : undefined }}>
        {!on ? (
          <button type="button" data-custom-toggle onClick={start}
            className="flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border border-accent bg-panel px-2.5 py-1.5 text-xs font-black text-accent shadow-sm hover:bg-accent/10">
            <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M4 7h10M18 7h2M4 17h2M10 17h10" /><circle cx="16" cy="7" r="2" /><circle cx="8" cy="17" r="2" /></svg>
            {t("تخصيص", "Customize")}
          </button>
        ) : (<>
          <button type="button" data-custom-save onClick={save} className="rounded-full bg-accent px-3 py-1.5 text-xs font-black text-white shadow">{t("تثبيت", "Save layout")}</button>
          <button type="button" data-custom-reset onClick={reset} className="shrink-0 whitespace-nowrap rounded-full border border-line bg-panel px-2.5 py-1.5 text-xs font-black text-ink shadow">{t("استرجاع", "Restore")}</button>
        </>)}
      </div>

      {geo && (
        <div data-cf-skip className="pointer-events-none absolute inset-0 z-30">
          {geo.map((g, i) => (
            <div key={i} data-cf-box={i} className="absolute" style={{ left: g.x + "%", top: g.y + "%", width: g.w + "%", height: g.h + "%" }}>
              {on && (<>
                <span data-cf-grip title={t("اسحب", "Drag")} className="pointer-events-auto absolute -top-2.5 start-1/2 grid h-5 w-10 -translate-x-1/2 cursor-move place-items-center rounded-full bg-accent text-[10px] font-black leading-none text-white shadow">⋮⋮</span>
                {["nw", "n", "ne", "e", "se", "s", "sw", "w"].map((h) => (
                  <span key={h} data-cf-handle={h} className="pointer-events-auto absolute h-3 w-3 rounded-sm border border-white bg-accent shadow"
                    style={{
                      ...(h.includes("n") ? { top: -6 } : h.includes("s") ? { bottom: -6 } : { top: "50%", marginTop: -6 }),
                      ...(h.includes("w") ? { left: -6 } : h.includes("e") ? { right: -6 } : { left: "50%", marginLeft: -6 }),
                      cursor: h === "n" || h === "s" ? "ns-resize" : h === "e" || h === "w" ? "ew-resize" : "nwse-resize",
                    }} />
                ))}
                <span className="pointer-events-none absolute inset-0 rounded-sm border-2 border-dashed border-accent/70" />
              </>)}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
