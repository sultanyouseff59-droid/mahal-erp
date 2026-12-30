"use client";
import { ICONS3D_SVG } from "@/lib/icons3dsvg";
import { ICONS3D } from "@/lib/icons3d";
import type { ReactNode } from "react";
const N = "#2a3a6b", T = "#19b79f", C = "#ff6f61", A = "#ffb347", P = "#8a3f78", B = "#3d8bfd";
const G: Record<string, ReactNode> = {
  "/sales": <><path d="M10 17h28l-3 22a3 3 0 01-3 2H16a3 3 0 01-3-2z" fill={C} /><path d="M17 17a7 7 0 0114 0" stroke={N} strokeWidth="3.5" fill="none" strokeLinecap="round" /><circle cx="24" cy="29" r="5" fill="#fff" /><circle cx="24" cy="29" r="2.2" fill={A} /></>,
  "/purchases": <><rect x="5" y="14" width="24" height="19" rx="3" fill={N} /><path d="M29 20h8l6 7v6H29z" fill={T} /><rect x="9" y="18" width="10" height="7" rx="1.5" fill={A} /><circle cx="14" cy="35" r="4.5" fill={C} stroke="#fff" strokeWidth="2" /><circle cx="35" cy="35" r="4.5" fill={C} stroke="#fff" strokeWidth="2" /></>,
  "/products": <><path d="M24 6l15 8v18l-15 9-15-9V14z" fill={A} /><path d="M24 24l15-10v18l-15 9z" fill={P} /><path d="M24 24L9 14l15-8 15 8z" fill={T} opacity=".95" /><path d="M24 24v17" stroke="#fff" strokeWidth="2" /></>,
  "/barcodes": <><rect x="6" y="8" width="36" height="32" rx="4" fill="#eef0fa" /><path d="M12 15v18M16 15v18M21 15v18M25 15v18M30 15v18M34 15v18M38 15v18" stroke="rgb(var(--accent))" strokeWidth="2.2" /><rect x="10" y="35" width="28" height="3" rx="1.5" fill="#f5b700" /></>,
  "/inventory": <><rect x="6" y="8" width="36" height="32" rx="4" fill="#eef0fa" /><rect x="11" y="24" width="7" height="12" rx="2" fill={B} /><rect x="21" y="14" width="7" height="22" rx="2" fill={T} /><rect x="31" y="19" width="7" height="17" rx="2" fill={C} /></>,
  "/invoices": <><path d="M12 6h18l8 8v26a2 2 0 01-2 2H12a2 2 0 01-2-2V8a2 2 0 012-2z" fill={N} /><path d="M30 6l8 8h-6a2 2 0 01-2-2z" fill={C} /><rect x="16" y="22" width="16" height="3" rx="1.5" fill="#fff" /><rect x="16" y="29" width="16" height="3" rx="1.5" fill={T} /><rect x="16" y="36" width="9" height="3" rx="1.5" fill={A} /></>,
  "/exchange": <><path d="M10 20a14 14 0 0124-6" stroke={T} strokeWidth="5" fill="none" strokeLinecap="round" /><path d="M38 28a14 14 0 01-24 6" stroke={C} strokeWidth="5" fill="none" strokeLinecap="round" /><path d="M36 6v10H26z" fill={T} /><path d="M12 42V32h10z" fill={C} /></>,
  "/returns": <><circle cx="26" cy="26" r="16" fill={A} /><path d="M22 14L12 24l10 10" stroke={P} strokeWidth="5" fill="none" strokeLinecap="round" strokeLinejoin="round" /><path d="M13 24h14a8 8 0 010 16" stroke={P} strokeWidth="5" fill="none" strokeLinecap="round" /></>,
  "/people": <><circle cx="17" cy="16" r="7" fill={C} /><path d="M4 38a13 13 0 0126 0z" fill={C} /><circle cx="32" cy="19" r="6" fill={T} /><path d="M21 40a11 11 0 0122 0z" fill={N} /></>,
  "/wallets": <><rect x="4" y="4" width="40" height="40" rx="11" fill="#e60000" /><path transform="translate(24 24) scale(1.45) translate(-12 -12)" fill="#fff" d="M16.25 1.12C16.57 1.12 16.9 1.15 17.11 1.22C14.94 1.67 13.21 3.69 13.22 6C13.22 6.05 13.22 6.11 13.23 6.17C16.87 7.06 18.5 9.25 18.5 12.28C18.54 15.31 16.14 18.64 12.09 18.65C8.82 18.66 5.41 15.86 5.39 11.37C5.38 8.4 7 5.54 9.04 3.85C11.04 2.19 13.77 1.13 16.25 1.12Z" /></>,
  "/credit": <><rect x="6" y="8" width="36" height="32" rx="6" fill={N} /><circle cx="24" cy="24" r="11" fill="#fff" /><path d="M24 17v7l5 3" stroke={C} strokeWidth="3.5" fill="none" strokeLinecap="round" strokeLinejoin="round" /><circle cx="37" cy="12" r="6" fill={A} /></>,
  "/expenses": <><rect x="6" y="14" width="34" height="26" rx="5" fill={P} /><rect x="6" y="14" width="34" height="9" rx="4" fill={N} /><circle cx="34" cy="30" r="8" fill={A} /><circle cx="34" cy="30" r="3" fill="#fff" /></>,
  "/reports": <><rect x="6" y="6" width="36" height="36" rx="6" fill="#eef0fa" /><rect x="12" y="24" width="6" height="12" rx="2" fill={B} /><rect x="21" y="16" width="6" height="20" rx="2" fill={N} /><rect x="30" y="20" width="6" height="16" rx="2" fill={C} /><path d="M12 15l9-4 8 5 8-6" stroke={T} strokeWidth="3" fill="none" strokeLinecap="round" strokeLinejoin="round" /></>,
  "/sales-report": <><rect x="6" y="6" width="36" height="36" rx="6" fill="#eef0fa" /><rect x="12" y="24" width="6" height="12" rx="2" fill={B} /><rect x="21" y="16" width="6" height="20" rx="2" fill={N} /><rect x="30" y="20" width="6" height="16" rx="2" fill={C} /><path d="M12 15l9-4 8 5 8-6" stroke={T} strokeWidth="3" fill="none" strokeLinecap="round" strokeLinejoin="round" /></>,
  "/orders": <><rect x="9" y="9" width="30" height="34" rx="5" fill={B} /><rect x="17" y="5" width="14" height="9" rx="3" fill={N} /><path d="M16 26l5 5 11-11" stroke="#fff" strokeWidth="4" fill="none" strokeLinecap="round" strokeLinejoin="round" /><rect x="16" y="36" width="16" height="3" rx="1.5" fill={A} /></>,
  "/shift": <><circle cx="24" cy="25" r="18" fill={N} /><circle cx="24" cy="25" r="13" fill="#fff" /><path d="M24 16v10l7 4" stroke={C} strokeWidth="4" fill="none" strokeLinecap="round" strokeLinejoin="round" /><rect x="19" y="3" width="10" height="5" rx="2" fill={T} /></>,
  "/accounting": <><path d="M8 10a4 4 0 014-4h26v34H12a4 4 0 00-4 4z" fill={P} /><rect x="8" y="38" width="30" height="6" rx="2" fill={N} /><rect x="16" y="13" width="16" height="6" rx="2" fill="#fff" /><circle cx="19" cy="28" r="2.5" fill={A} /><circle cx="26" cy="28" r="2.5" fill={T} /><circle cx="33" cy="28" r="2.5" fill={C} /></>,
  "/assets": <><path d="M24 4l16 14-16 26L8 18z" fill={A} /><path d="M24 4l16 14H8z" fill={C} /><path d="M24 44L8 18h32z" fill={P} opacity=".9" /><path d="M24 18l-6 0 6 26 6-26z" fill={A} /></>,
  "/hrx": <><rect x="4" y="10" width="40" height="28" rx="5" fill={T} /><circle cx="17" cy="23" r="5" fill="#fff" /><path d="M9 34a8 8 0 0116 0z" fill="#fff" /><rect x="28" y="18" width="12" height="3.5" rx="1.7" fill={N} /><rect x="28" y="26" width="9" height="3.5" rx="1.7" fill={N} /></>,
  "/import-export": <><path d="M17 6v22M17 6l-8 9M17 6l8 9" stroke={T} strokeWidth="5" fill="none" strokeLinecap="round" strokeLinejoin="round" /><path d="M31 42V20M31 42l-8-9M31 42l8-9" stroke={C} strokeWidth="5" fill="none" strokeLinecap="round" strokeLinejoin="round" /></>,
  "/admin": <><path d="M24 4l16 6v12c0 10-7 17-16 21C15 39 8 32 8 22V10z" fill={N} /><path d="M24 10l10 4v8c0 7-4 12-10 15z" fill={T} /><path d="M18 23l5 5 8-9" stroke="#fff" strokeWidth="3.5" fill="none" strokeLinecap="round" strokeLinejoin="round" /></>,
  "/hr": <><circle cx="24" cy="15" r="9" fill={P} /><path d="M7 42a17 17 0 0134 0z" fill={C} /><path d="M24 30l-4 5 4 7 4-7z" fill="#fff" /></>,
  "/settings": <><circle cx="24" cy="24" r="17" fill={N} /><circle cx="24" cy="24" r="11" fill={A} /><circle cx="24" cy="24" r="5" fill="#fff" /><rect x="21" y="2" width="6" height="8" rx="2" fill={N} /><rect x="21" y="38" width="6" height="8" rx="2" fill={N} /><rect x="2" y="21" width="8" height="6" rx="2" fill={N} /><rect x="38" y="21" width="8" height="6" rx="2" fill={N} /></>,
};
export function AppTile({ href, size = 64 }: { href: string; size?: number }) {
  return (
    <span data-launch-tile className="inline-grid place-items-center bg-white" style={{ width: size, height: size, borderRadius: size * 0.22, boxShadow: "0 1px 2px rgba(60,60,110,.12), 0 6px 16px -6px rgba(60,60,110,.25)" }}>
      <svg viewBox="0 0 48 48" style={{ width: size * 0.64, height: size * 0.64 }}>{G[href] ?? G["/products"]}</svg>
    </span>);
}

/** Colourful glyph alone (no tile), for use inside cards. */
const G3D: Record<string, string> = {
  "/sales": "cart", "/wallets": "vodafone", "/purchases": "store", "/products": "tag", "/barcodes": "printer", "/inventory": "boxes",
  "/reports": "docs", "/sales-report": "profit", "/people": "people", "/orders": "scroll", "/invoices": "invoice", "/exchange": "swap", "/returns": "ret",
  "/shift": "stopwatch", "/credit": "ledger", "/accounting": "calc", "/assets": "inbox", "/expenses": "coins", "/import-export": "excel",
  "/treasury": "coins", "/collect": "collect", "/adjust": "adjust", "/quote": "quote", "/admin": "shield", "/hr": "suit", "/hrx": "idbadge", "/settings": "gear",
  // شاشات المعرض: نفس عيلة الأيقونات المجسمة، وأيقونة مختلفة لكل شاشة جوه نفس القايمة
  "/": "store", "/cars": "tag", "/cars/purchase": "cart", "/cars/sell": "profit", "/cars/reserve": "stopwatch",
  "/cars/tradein": "swap", "/cars/jobs": "headset", "/cars/report": "charts", "/cars/customers": "people",
  "/cars/stocktake": "scroll", "/cars/import": "excel", "/electronics": "shield", "/furniture": "tag",
  "/restaurants": "headset", "/clothing": "tag", "/stocktake": "scroll",
};
/* His own artwork, used exactly as supplied: the expenses plate. Cropped square to the tile, never redrawn. */
const TILE_ART: Record<string, string> = {}; // r125: no 3-D artwork tiles, the flat line icons are used everywhere
/* how much of the slot each piece of his artwork takes: the stocktake tile is cut to its own rounded
   square and should reach the tile edge like the other 3D icons, the expenses plate stays inset */
const ART_SCALE: Record<string, number> = { "/stocktake": 1.12 };
/** أيقونة مجسمة بالاسم المباشر (من غير ربطها بشاشة) — لكروت اختيار النشاط. */
export function Icon3D({ name, size = 48 }: { name: string; size?: number }) {
  const src = ICONS3D_SVG[name] ?? ICONS3D[name];
  if (src) return <img src={src} alt="" draggable={false}
    style={{ width: size * 1.3, height: size * 1.3 * 0.5397727272727273, objectFit: "contain", filter: "drop-shadow(0 7px 7px rgba(60,40,140,.30))" }} />;
  return <svg viewBox="0 0 48 48" style={{ width: size, height: size }}>{G["/products"]}</svg>;
}

export function Glyph({ href, size = 48 }: { href: string; size?: number }) {
  const art = TILE_ART[href];
  if (art) { const sc = ART_SCALE[href] ?? 0.95; return <img src={art} alt="" draggable={false} style={{ width: size * sc, height: size * sc, objectFit: "contain", borderRadius: size * sc * 0.22 }} />; }
  const k = G3D[href];
  const src = k ? (ICONS3D_SVG[k] ?? ICONS3D[k]) : undefined;
  if (k && src) return <img src={src} alt="" draggable={false} style={{ width: size * 1.3, height: size * 1.3 * 0.5397727272727273, objectFit: "contain", filter: "drop-shadow(0 7px 7px rgba(60,40,140,.30))" }} />;
  return <svg viewBox="0 0 48 48" style={{ width: size, height: size, filter: "drop-shadow(0 4px 5px rgba(60,40,120,.22))" }}>{G[href] ?? G["/products"]}</svg>;
}
