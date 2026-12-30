export type Theme = { bg: string; accent: string };
/** r124: the approved dark skin — charcoal page, one orange accent. It is the default now. */
export const REF: Theme = { bg: "#111112", accent: "#f97316" };
export const LIGHT: Theme = { bg: "#f4f5f8", accent: "#f97316" }; // his light mode: same orange, light page
export const PRESETS: { name: string; theme: Theme }[] = [
  { name: "Mahal غامق", theme: REF },
  { name: "Mahal فاتح", theme: LIGHT },
  { name: "Mahal غامق ٢", theme: { bg: "#141416", accent: "#f97316" } },
];
export const DEFAULT_THEME: Theme = REF;
const KEY = "mam_theme2";

const clamp = (n: number) => Math.max(0, Math.min(255, Math.round(n)));
function rgb(hex: string): [number, number, number] {
  const h = /^#[0-9a-f]{6}$/i.test(hex) ? hex.slice(1) : "14161b";
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
}
const mix = (a: number[], b: number[], t: number) => a.map((x, i) => clamp(x + (b[i] - x) * t));
const lum = (c: number[]) => (0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]) / 255;
/** WCAG relative luminance and contrast ratio: pick the readable text colour on an accent fill. */
const rel = (c: number[]) => { const f = (v: number) => { const x = v / 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
const contrast = (a: number[], b: number[]) => { const x = rel(a), y = rel(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
const str = (c: number[]) => c.join(" ");

export function themeVars(t: Theme): Record<string, string> {
  const bg = rgb(t.bg), ac = rgb(t.accent), dark = lum(bg) < 0.5;
  const W = [255, 255, 255], K = [0, 0, 0];
  const v: Record<string, string> = { "--bg": str(bg), "--accent": str(ac),
    "--accentink": str(contrast([255, 255, 255], ac) >= contrast([20, 20, 24], ac) ? [255, 255, 255] : [20, 20, 24]) };
  if (dark) {
    Object.assign(v, { "--panel": str(mix(bg, W, 0.10)), "--panel2": str(mix(bg, W, 0.17)), "--line": str(mix(bg, W, 0.27)),
      "--ink": "255 255 255", "--mute": "205 209 220", "--ok": "74 222 128", "--warn": "251 191 36", "--bad": "248 113 113",
      "--field": str(mix(bg, W, 0.12)), "--soft": str(mix(bg, W, 0.16)), "--lav": str(mix(bg, ac, 0.16)), "--lav2": str(mix(bg, ac, 0.28)),
      "--hot": str(mix(bg, ac, 0.10)), "--warnbg": str(mix(bg, [251, 191, 36], 0.20)), "--warntx": "251 191 36",
      "--okbg": str(mix(bg, [74, 222, 128], 0.16)), "--badbg": str(mix(bg, [248, 113, 113], 0.16)), "--orgbg": str(mix(bg, [251, 191, 36], 0.16)), "--overbg": str(mix(bg, [251, 191, 36], 0.12)) });
  } else {
    Object.assign(v, { "--panel": "255 255 255", "--panel2": "244 246 250", "--line": "210 214 224",
      "--ink": "8 10 22", "--mute": "58 66 84", "--ok": "22 163 74", "--warn": "180 110 0", "--bad": "220 38 38",
      "--field": "255 255 255", "--soft": str(mix(bg, K, 0.09)), "--lav": str(mix(bg, ac, 0.09)), "--lav2": str(mix(bg, ac, 0.17)),
      "--hot": str(mix(bg, ac, 0.04)), "--warnbg": str(mix(W, [251, 191, 36], 0.24)), "--warntx": "138 109 0",
      "--okbg": str(mix(W, [22, 163, 74], 0.12)), "--badbg": str(mix(W, [220, 38, 38], 0.10)), "--orgbg": str(mix(W, [245, 158, 11], 0.14)), "--overbg": "253 250 240" });
  }
  return v;
}
export function applyTheme(t: Theme) {
  const v = themeVars(t), el = document.documentElement;
  for (const k in v) el.style.setProperty(k, v[k]);
  const dark = lum(rgb(t.bg)) < 0.5;
  el.style.colorScheme = dark ? "dark" : "light";
  el.dataset.dark = dark ? "1" : "0"; // older screens key their dark fixes off this
}
export type Mode = "dark" | "light";
const MODE_KEY = "mam_mode";
export function savedMode(): Mode { try { return localStorage.getItem(MODE_KEY) === "light" ? "light" : "dark"; } catch { return "dark"; } }
export function themeFor(mode: Mode): Theme { return mode === "light" ? LIGHT : REF; }
/** The saved mode decides the palette; dark stays the default for a fresh install. */
export function loadTheme(): Theme { return themeFor(savedMode()); }
export function saveMode(mode: Mode) { try { localStorage.setItem(MODE_KEY, mode); } catch {} saveTheme(themeFor(mode)); }
export function saveTheme(t: Theme) { localStorage.setItem(KEY, JSON.stringify(t)); applyTheme(t); }
/** Inline script run before paint so the saved colours show with no flash. */
export const THEME_BOOT = `try{var t=JSON.parse(localStorage.getItem("${KEY}")||"null");if(t&&t.bg&&t.accent){window.__mamTheme=t}var m=localStorage.getItem("${MODE_KEY}")==="light"?"light":"dark";document.documentElement.dataset.mode=m;}catch(e){}`;
