import { NextResponse } from "next/server";
import { API_URL } from "@/lib/server";
export const dynamic = "force-dynamic";
export async function GET() {
  try {
    const r = await fetch(`${API_URL}/api/v1/branding`, { cache: "no-store", signal: AbortSignal.timeout(5000) });
    const d = await r.json();
    // اللوجو بيمر كمان: الهيدر وورق العقد وشاشة الدخول كلهم بياخدوه من هنا
    const logo = typeof d.logo === "string" ? d.logo : "";
    const tagline = typeof d.tagline === "string" ? d.tagline : "";
    // صورة الخلفية كمان: "preset:bg3" من الجاليري، أو data:image/... لصورة من جهازه
    const background = typeof d.background === "string" ? d.background : "";
    // زجاج الواجهة: الشفافية وقوة التمويه من إعدادات المعرض — بيتطبقوا على كل الشاشات
    const glassAlpha = Number.isFinite(Number(d.glass_alpha)) ? Number(d.glass_alpha) : 82;
    const glassBlur = Number.isFinite(Number(d.glass_blur)) ? Number(d.glass_blur) : 8;
    // شكل الزجاج: اللمعة، شفافية الخلفية وتعتيمها، والجودة (حقيقي/سريع)
    const num = (v: unknown, def: number) => (Number.isFinite(Number(v)) ? Number(v) : def);
    const glassSheen = num(d.glass_sheen, 55);
    const bgOpacity = num(d.bg_opacity, 100);
    const bgDim = num(d.bg_dim, 100);
    const glassQuality = d.glass_quality === "fast" ? "fast" : "real";
    return NextResponse.json({ name: String(d.name ?? ""), developer: String(d.developer ?? "Mahmoud Hagag"),
      logo, tagline, background, glass_alpha: glassAlpha, glass_blur: glassBlur,
      glass_sheen: glassSheen, bg_opacity: bgOpacity, bg_dim: bgDim, glass_quality: glassQuality },
      { headers: { "Cache-Control": "no-store" } });
  } catch { return NextResponse.json({ name: "", developer: "Mahmoud Hagag", logo: "", tagline: "", background: "" }, { headers: { "Cache-Control": "no-store" } }); }
}
