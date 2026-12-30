"use client";
/* أيقونة تطبيق: مربع squircle، جواه تدرّج لوني هادي خاص بكل شاشة، والشكل أبيض نضيف جواه.
   ومعاها تحكم كامل لكل أيقونة: لون حر، شفافية، وستايل (ملوّنة / شفافة زجاج / خط). */
import { GLYPH, GLYPH_LINE } from "@/components/appGlyphs";

type Tone = [string, string];
export type IconStyle = { c?: string; a?: number; s?: "solid" | "glass" | "line" };

const BY_HREF: Record<string, { g: string; t: Tone }> = {
  "/cars":             { g: "car",               t: ["#FB923C", "#EA580C"] },
  "/cars/purchase":    { g: "shopping-cart",     t: ["#60A5FA", "#2563EB"] },
  "/cars/batches":     { g: "truck",             t: ["#FB923C", "#EA580C"] },
  "/cars/sell":        { g: "car-sell",          t: ["#FB923C", "#EA580C"] },
  "/cars/quotes":      { g: "file-text",         t: ["#94A3B8", "#475569"] },
  "/cars/brokers":     { g: "users",             t: ["#2DD4BF", "#0F766E"] },
  "/cars/commissions": { g: "percent",           t: ["#FBBF24", "#D97706"] },
  "/cars/returns":     { g: "arrow-u-left-down", t: ["#FB7185", "#E11D48"] },
  "/cars/reserve":     { g: "calendar-check",    t: ["#5EEAD4", "#0D9488"] },
  "/cars/tradein":     { g: "arrows-left-right", t: ["#67E8F9", "#0891B2"] },
  "/cars/jobs":        { g: "clipboard-text",    t: ["#60A5FA", "#1D4ED8"] },
  "/cars/report":      { g: "chart-bar",         t: ["#60A5FA", "#1D4ED8"] },
  "/cars/customers":   { g: "user",              t: ["#F472B6", "#DB2777"] },
  "/cars/stocktake":   { g: "clipboard-text",    t: ["#A3E635", "#65A30D"] },
  "/cars/import":      { g: "file-text",         t: ["#4ADE80", "#16A34A"] },
  "/treasury":         { g: "wallet",            t: ["#34D399", "#0F9D6E"] },
  "/sales":            { g: "shopping-cart",     t: ["#FB923C", "#EA580C"] },
  "/invoices":         { g: "receipt",           t: ["#FBBF24", "#D97706"] },
  "/reports":          { g: "chart-bar",         t: ["#60A5FA", "#1D4ED8"] },
  "/people":           { g: "users",             t: ["#F472B6", "#DB2777"] },
  "/accounting":       { g: "book-open",         t: ["#5EEAD4", "#0D9488"] },
  "/ask":              { g: "magnifying-glass",  t: ["#60A5FA", "#1D4ED8"] },
  "/settings":         { g: "gear-six",          t: ["#94A3B8", "#475569"] },
};

const BY_ICON: Record<string, { g: string; t: Tone }> = {
  car: { g: "car", t: ["#FB923C", "#EA580C"] },
  cart: { g: "shopping-cart", t: ["#FB923C", "#EA580C"] },
  truck: { g: "truck", t: ["#60A5FA", "#2563EB"] },
  box: { g: "package", t: ["#FBBF24", "#D97706"] },
  doc: { g: "file-text", t: ["#94A3B8", "#475569"] },
  stock: { g: "warehouse", t: ["#A3E635", "#65A30D"] },
  scan: { g: "barcode", t: ["#67E8F9", "#0891B2"] },
  wallet: { g: "wallet", t: ["#34D399", "#0F9D6E"] },
  swap: { g: "arrows-left-right", t: ["#67E8F9", "#0891B2"] },
  ret: { g: "arrow-u-left-down", t: ["#FB7185", "#E11D48"] },
  people: { g: "users", t: ["#F472B6", "#DB2777"] },
  clock: { g: "clock", t: ["#FBBF24", "#D97706"] },
  chart: { g: "chart-bar", t: ["#60A5FA", "#1D4ED8"] },
  clip: { g: "clipboard-text", t: ["#60A5FA", "#1D4ED8"] },
  search: { g: "magnifying-glass", t: ["#60A5FA", "#1D4ED8"] },
  book: { g: "book-open", t: ["#5EEAD4", "#0D9488"] },
  gem: { g: "diamond", t: ["#67E8F9", "#0891B2"] },
  id: { g: "identification-card", t: ["#94A3B8", "#475569"] },
  gear: { g: "gear-six", t: ["#94A3B8", "#475569"] },
  out: { g: "sign-out", t: ["#FB7185", "#E11D48"] },
  phone: { g: "device-mobile", t: ["#60A5FA", "#2563EB"] },
  cup: { g: "coffee", t: ["#FBBF24", "#D97706"] },
  coin: { g: "coins", t: ["#FBBF24", "#D97706"] },
  home: { g: "house", t: ["#FB923C", "#EA580C"] },
};

function hexToRgb(h: string) {
  const m = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(h.trim());
  if (!m) return [249, 115, 22];
  return [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)];
}
const rgba = (h: string, a: number) => { const [r, g, b] = hexToRgb(h); return `rgba(${r},${g},${b},${a})`; };

export function AppIcon({ href, name, size = 34, style: st, className = "" }: {
  href?: string; name?: string; size?: number; style?: IconStyle; className?: string;
}) {
  const base = (href && BY_HREF[href]) || (name && BY_ICON[name]) || { g: "cube", t: ["#94A3B8", "#475569"] as Tone };
  const c1 = st?.c || base.t[0];
  const c2 = st?.c ? base.t[1] : base.t[1];
  const variant = st?.s || "solid";
  const alpha = st?.a === undefined ? 1 : Math.max(0, Math.min(1, st.a));
  const r = Math.round(size * 0.34);
  const glyph = (variant === "line" ? (GLYPH_LINE[base.g] ?? GLYPH[base.g]) : GLYPH[base.g]) ?? "";

  let bg: string, color: string, border = "none", extra: Record<string, string> = {};
  // الستايل الافتراضي: شكل مليان بلون النظام (accent) من غير مربع، بتدرّج خفيف وظل ناعم تحته.
  // أي أيقونة ليها ستايل محفوظ من لوحة التخصيص (لون/شفافية/نوع) بتكمل على نفس المسار القديم.
  if (!st?.s) {
    const acc = st?.c || "rgb(var(--accent))";
    const gid = "ai" + String(base.g).replace(/[^a-z0-9]/gi, "");
    return (<span className={"inline-grid shrink-0 place-items-center " + className}
      style={{ width: size, height: size, opacity: st?.a === undefined ? 1 : Math.max(0.15, Math.min(1, st.a)) }}>
      <svg viewBox="0 0 256 256" width={Math.round(size * 0.92)} height={Math.round(size * 0.92)} aria-hidden
        style={{ filter: "drop-shadow(0 1.5px 1.6px rgba(0,0,0,.35))" }}>
        <defs><linearGradient id={gid} x1="0" y1="0" x2="0.35" y2="1">
          <stop offset="0" stopColor={acc} stopOpacity="0.92" /><stop offset="1" stopColor={acc} /></linearGradient></defs>
        <g fill={`url(#${gid})`} dangerouslySetInnerHTML={{ __html: glyph }} />
      </svg></span>);
  }
  if (variant === "solid") {
    bg = `linear-gradient(150deg, ${c1} 0%, ${c2} 100%)`;
    color = "#fff";
    extra.boxShadow = `0 2px 6px -2px ${rgba(c2, 0.5)}, inset 0 1px 0 ${rgba("#ffffff", 0.42)}, inset 0 -1px 0 ${rgba("#000000", 0.12)}`;
    extra.opacity = String(0.35 + 0.65 * alpha);
  } else if (variant === "glass") {
    bg = `linear-gradient(150deg, ${rgba(c1, 0.30 * alpha + 0.06)} 0%, ${rgba(c2, 0.22 * alpha + 0.04)} 100%)`;
    color = c1;
    border = `1px solid ${rgba(c1, 0.34 * alpha + 0.08)}`;
    extra.boxShadow = `inset 0 1px 0 ${rgba("#ffffff", 0.22)}, 0 1px 4px -2px ${rgba("#000000", 0.35)}`;
    extra.backdropFilter = "blur(6px)";
  } else {
    bg = "transparent";
    color = c1;
    extra.opacity = String(0.45 + 0.55 * alpha);
  }
  return (
    <span className={"inline-grid shrink-0 place-items-center " + className}
      style={{ width: size, height: size, borderRadius: r, background: bg, border, ...extra }}>
      <svg viewBox="0 0 256 256" width={Math.round(size * 0.56)} height={Math.round(size * 0.56)}
        fill="currentColor" style={{ color }} aria-hidden dangerouslySetInnerHTML={{ __html: glyph }} />
    </span>
  );
}
