"use client";
// صور خلفية البرنامج: ٨ صور مجانية الترخيص (Pexels) جوه البرنامج، كل واحدة معمول لها تعتيم
// محسوب عشان الأرقام تفضل مقروة فوق الزجاج — في الوضع الداكن وفي النهاري كمان.

export type Background = { id: string; label: string; dim: number; veil: number };

export const BACKGROUNDS: Background[] = [
  { id: "bg1", label: "لمبة دافية", dim: 0.50, veil: 0.80 },
  { id: "bg2", label: "محل ملابس", dim: 0.46, veil: 0.72 },
  { id: "bg3", label: "خشب داكن", dim: 0.32, veil: 0.58 },
  { id: "bg4", label: "ليل ونجوم", dim: 0.34, veil: 0.60 },
  { id: "bg5", label: "رخام داكن", dim: 0.50, veil: 0.72 },
  { id: "bg6", label: "قماش دافئ", dim: 0.38, veil: 0.62 },
  { id: "bg7", label: "أنوار بوكيه", dim: 0.46, veil: 0.68 },
  { id: "bg8", label: "غابة بضباب", dim: 0.38, veil: 0.70 },
];

export const DEFAULT_BACKGROUND_ID = "bg8";

/** القيمة اللي بتتخزن في الإعدادات: "preset:bg3" لصورة من الجاليري، أو data:image/... لصورة من جهازه. */
export function backgroundUrl(value: string): { url: string; dim: number; veil: number } {
  const v = (value || "").trim();
  if (v.startsWith("data:image/")) {
    const d = BACKGROUNDS.find((b) => b.id === DEFAULT_BACKGROUND_ID)!;
    return { url: v, dim: 0.52, veil: 0.66 };
  }
  const id = v.startsWith("preset:") ? v.slice(7) : v;
  const found = BACKGROUNDS.find((b) => b.id === id) || BACKGROUNDS.find((b) => b.id === DEFAULT_BACKGROUND_ID)!;
  return { url: `/bg/${found.id}.jpg`, dim: found.dim, veil: found.veil };
}

/** بتحط الصورة والتعتيم على الصفحة كلها فورًا. */
export function applyBackground(value: string) {
  const { url, dim, veil } = backgroundUrl(value);
  const st = document.documentElement.style;
  st.setProperty("--app-bg", `url("${url}")`);
  st.setProperty("--dim", String(dim));
  st.setProperty("--veil", String(veil));
}

/** صورة من جهازه: بتتصغّر لـ1920 قبل ما تتحول data URL، عشان الحجم يفضل معقول. */
export function fileToDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const fr = new FileReader();
    fr.onerror = () => reject(new Error("read failed"));
    fr.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error("image failed"));
      img.onload = () => {
        const max = 1920;
        const s = Math.min(1, max / Math.max(img.width, img.height));
        const c = document.createElement("canvas");
        c.width = Math.round(img.width * s);
        c.height = Math.round(img.height * s);
        const ctx = c.getContext("2d");
        if (!ctx) return reject(new Error("canvas failed"));
        ctx.drawImage(img, 0, 0, c.width, c.height);
        resolve(c.toDataURL("image/jpeg", 0.85));
      };
      img.src = String(fr.result);
    };
    fr.readAsDataURL(file);
  });
}
