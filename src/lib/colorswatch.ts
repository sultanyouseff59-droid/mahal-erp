/**
 * Turns whatever colour name the owner typed into a swatch colour.
 * Arabic is normalised first (hamza forms, ta marbuta, alef maqsura, diacritics, tatweel),
 * then English/Arabic synonyms are tried, then a one-letter typo tolerance, then neutral grey.
 */

const NEUTRAL = "#c9cede";

const TABLE: Record<string, string> = {
  // Arabic (already normalised spelling on the left)
  "اسود": "#111318", "سود": "#111318", "سودا": "#111318",
  "ابيض": "#ffffff", "بيض": "#ffffff",
  "احمر": "#d21f26", "حمر": "#d21f26",
  "ازرق": "#0f52d9", "زرقه": "#0f52d9",
  "سماوي": "#25a7ea", "لبني": "#25a7ea", "تركواز": "#17a2a2", "فيروزي": "#17a2a2",
  "اخضر": "#1f8b28", "خضر": "#1f8b28",
  "زيتي": "#6f8018", "اوليف": "#6f8018",
  "كاكي": "#c2a96a", "بيج": "#e8d0a6", "كريمي": "#f7edd2", "لبني فاتح": "#bfdcf7",
  "بني": "#7a3f1d", "بني غامق": "#452612",
  "رمادي": "#8b94a3", "رصاصي": "#666e7b", "فضي": "#c3c9d4",
  "كحلي": "#0f2350", "نيلي": "#1b3a8a",
  "خمري": "#7d1030", "عنابي": "#7d1030", "برجندي": "#7d1030", "بورجوندي": "#7d1030", "مارون": "#7d1030",
  "وردي": "#ec5c97", "زهري": "#ec5c97", "بينك": "#ec5c97",
  "بنفسجي": "#6f2be0", "موف": "#9152d6", "ليلكي": "#a97fe0",
  "برتقالي": "#f5710a", "اورنج": "#f5710a",
  "اصفر": "#f5c800", "خردلي": "#c08a00", "ذهبي": "#d4a413",
  "بترولي": "#0a7a76", "نعناعي": "#7ee3bd",
  // English
  black: "#111318", white: "#ffffff", red: "#d21f26", blue: "#0f52d9", sky: "#25a7ea",
  green: "#1f8b28", olive: "#6f8018", khaki: "#c2a96a", beige: "#e8d0a6", cream: "#f7edd2",
  brown: "#7a3f1d", grey: "#8b94a3", gray: "#8b94a3", silver: "#c3c9d4", navy: "#0f2350",
  burgundy: "#7d1030", maroon: "#7d1030", wine: "#7d1030", pink: "#ec5c97", rose: "#ec5c97",
  purple: "#6f2be0", violet: "#6f2be0", lilac: "#a97fe0", orange: "#f5710a", yellow: "#f5c800",
  gold: "#d4a413", mustard: "#c08a00", turquoise: "#17a2a2", teal: "#0a7a76", petrol: "#0a7a76",
  mint: "#7ee3bd", charcoal: "#2b3038", "off white": "#fbf7ee", ivory: "#f7edd2",
};

/** Arabic normalisation: unify hamza/alef forms, ta marbuta, alef maqsura, drop diacritics and tatweel. */
export function normaliseColour(name: string | null | undefined): string {
  if (!name) return "";
  return name
    .normalize("NFKC")
    .replace(/[\u064B-\u0652\u0670\u0640]/g, "")
    .replace(/[أإآٱ]/g, "ا")
    .replace(/ى/g, "ي")
    .replace(/ؤ/g, "و")
    .replace(/ئ/g, "ي")
    .replace(/ة/g, "ه")
    .replace(/[^\p{L}\p{N} ]/gu, " ")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

function distance(a: string, b: string): number {
  if (a === b) return 0;
  const m = a.length, n = b.length;
  if (Math.abs(m - n) > 2) return 99;
  const prev = new Array(n + 1).fill(0).map((_, j) => j);
  for (let i = 1; i <= m; i++) {
    let last = prev[0];
    prev[0] = i;
    for (let j = 1; j <= n; j++) {
      const tmp = prev[j];
      prev[j] = Math.min(prev[j] + 1, prev[j - 1] + 1, last + (a[i - 1] === b[j - 1] ? 0 : 1));
      last = tmp;
    }
  }
  return prev[n];
}

/** The swatch colour for a typed colour name, or a neutral chip when it is not recognised. */
export function swatchColour(name: string | null | undefined): string {
  const k = normaliseColour(name);
  if (!k) return NEUTRAL;
  if (TABLE[k]) return TABLE[k];
  // "اسود غامق" / "black dark" style names: try the longest word we know
  const words = k.split(" ").filter(Boolean);
  for (const w of [...words].sort((a, b) => b.length - a.length)) if (TABLE[w]) return TABLE[w];
  // one-letter typo tolerance on the whole name, then on single words
  const keys = Object.keys(TABLE);
  let best = "", bestD = 99;
  for (const key of keys) {
    const d = distance(k, key);
    if (d < bestD) { bestD = d; best = key; }
  }
  if (bestD <= 1 && k.length >= 4) return TABLE[best];
  bestD = 99;
  for (const w of words) {
    if (w.length < 4) continue;
    for (const key of keys) {
      const d = distance(w, key);
      if (d < bestD) { bestD = d; best = key; }
    }
  }
  return bestD <= 1 ? TABLE[best] : NEUTRAL;
}

/** True when text on this background should be white. */
export function isDarkColour(hex: string): boolean {
  const h = hex.replace("#", "");
  const full = h.length === 3 ? h.split("").map((c) => c + c).join("") : h;
  const r = parseInt(full.slice(0, 2), 16) / 255, g = parseInt(full.slice(2, 4), 16) / 255, b = parseInt(full.slice(4, 6), 16) / 255;
  const lin = (c: number) => (c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4));
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b) < 0.45;
}

/** A translucent tint of a swatch for row backgrounds. */
export function tint(hex: string, alpha: number): string {
  const h = hex.replace("#", "");
  const full = h.length === 3 ? h.split("").map((c) => c + c).join("") : h;
  const r = parseInt(full.slice(0, 2), 16), g = parseInt(full.slice(2, 4), 16), b = parseInt(full.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

export const NEUTRAL_SWATCH = NEUTRAL;
