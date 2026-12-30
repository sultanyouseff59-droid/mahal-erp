"use client";
import { useEffect, useState } from "react";

/** Mahal wordmark lockup: the M mark + the name set in a heavy geometric weight with open tracking. */
export function Wordmark({ height = 40, tone = "light", sub }: { height?: number; tone?: "light" | "dark" | "ink"; sub?: boolean }) {
  const fill = tone === "light" ? "#ffffff" : tone === "dark" ? "#111111" : "rgb(var(--ink))";
  const id = "wm" + tone;
  const w = sub ? 168 : 160, h = sub ? 52 : 44;
  return (
    <svg viewBox={`0 0 ${w} ${h}`} style={{ height, width: (height * w) / h }} role="img" aria-label="Mahal" className="shrink-0">
      <defs><linearGradient id={id} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor={tone === "dark" ? "rgb(var(--accent))" : "rgb(var(--mute))"} /><stop offset="1" stopColor={tone === "dark" ? "rgb(var(--accent))" : "rgb(var(--accent))"} /></linearGradient></defs>
      <g transform="translate(0 2) scale(.86)"><path d="M5 40V10l9-5 10 17L34 5l9 5v30h-9V20L24 36 14 20v20z" fill={`url(#${id})`} /></g>
      <text x="46" y="31" fontSize="30" fontWeight="800" letterSpacing="1.2" fill={fill} direction="ltr" style={{ fontFamily: '"Segoe UI","Helvetica Neue",Arial,sans-serif' }}>Mahal</text>
      <rect x="47" y="35.5" width="18" height="2.6" rx="1.3" fill={tone === "dark" ? "rgb(var(--accent))" : "rgb(var(--mute))"} />
      {sub && <text x="47" y="49" fontSize="7.6" fontWeight="700" letterSpacing="3.2" fill={fill} opacity=".6" direction="ltr" style={{ fontFamily: '"Segoe UI",Arial,sans-serif' }}>ERP SYSTEM</text>}
    </svg>);
}


/** His logo mark, cut from the artwork he sent at 01:12 (bag with the white M and the violet ribbon). */
export function MahalMark({ height = 34, className = "" }: { height?: number; className?: string }) {
  return <img src="/brand/brand_mark_orange.png" alt="Mahal" draggable={false} className={"shrink-0 select-none " + className} style={{ height, width: height }} />;
}

/** The identity lockup: mark + MAHAL wordmark (with the violet A), both cut from his artwork.
 *  Sized to the footprint of the old wordmark so nothing in the header moves. */
export function MahalLockup({ height = 34, dark = true }: { height?: number; dark?: boolean }) {
  const wmH = Math.round(height * 0.5);
  return (
    <span className="inline-flex shrink-0 items-center" style={{ gap: 5 }}>
      <MahalMark height={height} />
      <img src={dark ? "/brand/brand_wordmark_orange.png" : "/brand/brand_wordmark_ink.png"} alt="MAHAL" draggable={false} className="shrink-0 select-none" style={{ height: wmH, width: "auto" }} />
    </span>);
}

/** Print-safe identity: ink wordmark + violet rule, no filled gradient band and no dark block. */
export function MahalPrintMark({ height = 26 }: { height?: number }) {
  return (
    <span className="inline-flex items-center" style={{ gap: 6 }}>
      <img src="/brand/brand_mark_print_orange.png" alt="" draggable={false} style={{ height, width: height }} />
      {/* the ink wordmark, not the orange one: on white paper the orange lockup's light letters vanish */}
      <img src="/brand/brand_wordmark_ink.png" alt="MAHAL" draggable={false} style={{ height: Math.round(height * 0.52), width: "auto" }} />
    </span>);
}


type Brand = { name: string; developer: string };
let cache: Brand | null = null; let inflight: Promise<Brand> | null = null;
export function loadBrand(force = false): Promise<Brand> {
  if (cache && !force) return Promise.resolve(cache);
  if (!inflight || force) inflight = fetch("/api/branding", { cache: "no-store" }).then((r) => r.json()).then((d) => (cache = { name: d.name || "", developer: d.developer || "Mahmoud Hagag" })).catch(() => (cache = { name: "", developer: "Mahmoud Hagag" })).finally(() => { inflight = null; });
  return inflight;
}
export function setBrandCache(b: Brand) { cache = b; }
export function useBrand() {
  const [b, setB] = useState<Brand>(cache ?? { name: "", developer: "Mahmoud Hagag" });
  useEffect(() => { let on = true; loadBrand().then((x) => on && setB(x)); return () => { on = false; }; }, []);
  return b;
}
/** Developer credit line: "Developed by <name> · جميع الحقوق محفوظة © year" */
export function DevCredit({ className = "", dark = false }: { className?: string; dark?: boolean }) {
  const b = useBrand(); const year = 2027;
  return <div data-dev-credit className={className} style={{ lineHeight: 1.5 }}>
    <div dir="ltr">Developed by <b>{b.developer}</b></div>
    <div>جميع الحقوق محفوظة © <span dir="ltr">{year}</span></div></div>;
}

/** Display name + Arabic role for the logged-in person. The seeded placeholder name never shows. */
export function whoAmI(me: { username?: string; full_name?: string; is_superuser?: boolean; role_assignments?: { role_code: string }[] } | null | undefined, lang: string) {
  const codes = (me?.role_assignments ?? []).map((r) => (r.role_code || "").toLowerCase());
  const isMgr = !!me?.is_superuser || codes.some((c) => c === "admin" || c.includes("manager") || c.includes("owner"));
  const raw = (me?.full_name || "").trim();
  const placeholder = !raw || /^system\s*administrator$/i.test(raw) || /^administrator$/i.test(raw);
  const name = placeholder ? (isMgr ? (lang === "ar" ? "المدير" : "Manager") : me?.username || "") : raw;
  const isCashier = codes.some((c) => c.includes("cashier") || c.includes("pos") || c.includes("seller"));
  const ar = isMgr ? "مدير" : isCashier ? "كاشير" : codes.some((c) => c === "viewer") ? "مشاهدة فقط" : "عامل";
  const en = isMgr ? "Manager" : isCashier ? "Cashier" : codes.some((c) => c === "viewer") ? "View only" : "Worker";
  return { name, role: lang === "ar" ? ar : en };
}
