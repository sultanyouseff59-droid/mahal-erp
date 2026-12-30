"use client";
// هوية المعرض على أي ورقة بتتطبع: اللوجو اللي رفعه + اسم المعرض. مصدر واحد: /api/branding.
// لو مفيش لوجو، الاسم لوحده بيظهر. اللوجو بيتقص بـcontain جوه ارتفاع ثابت، فما بيمدش الورقة.
import { useEffect, useState } from "react";
import { MahalLockup } from "./Brand";
import { applyBackground } from "@/lib/backgrounds";

export function useBranding() {
  const [b, setB] = useState<{ name: string; logo: string; tagline: string; background: string }>(
    { name: "", logo: "", tagline: "", background: "" });
  useEffect(() => {
    let alive = true;
    fetch("/api/branding", { cache: "no-store" })
      .then((r) => r.json())
      .then((d) => {
        if (!alive) return;
        setB({ name: d?.name || "", logo: d?.logo || "", tagline: d?.tagline || "",
               background: d?.background || "" });
        // شفافية الزجاج وقوة التمويه من إعدادات المعرض — بتتطبق على كل الشاشات فورًا
        const st = document.documentElement.style;
        const alpha = Number(d?.glass_alpha);
        const blur = Number(d?.glass_blur);
        if (Number.isFinite(alpha)) st.setProperty("--glass", String(Math.max(0, Math.min(100, alpha)) / 100));
        if (Number.isFinite(blur)) st.setProperty("--glass-blur", `${Math.max(0, Math.min(24, blur))}px`);
        // شكل الزجاج: اللمعة، شفافية الخلفية وتعتيمها، وجودة الزجاج (حقيقي/سريع)
        const sheen = Number(d?.glass_sheen), bgop = Number(d?.bg_opacity), bgdim = Number(d?.bg_dim);
        if (Number.isFinite(sheen)) st.setProperty("--glass-sheen", String(Math.max(0, Math.min(100, sheen)) / 100));
        if (Number.isFinite(bgop)) st.setProperty("--bg-opacity", String(Math.max(0, Math.min(100, bgop)) / 100));
        if (Number.isFinite(bgdim)) st.setProperty("--bg-dim-scale", String(Math.max(0, Math.min(100, bgdim)) / 100));
        document.documentElement.setAttribute("data-glass", d?.glass_quality === "fast" ? "fast" : "real");
        // صورة الخلفية: اللي اختارها من الجاليري أو صورة من جهازه — والافتراضية جوه البرنامج
        applyBackground(d?.background || "");
      })
      .catch(() => {});
    return () => { alive = false; };
  }, []);
  return b;
}

/** ترويسة الطباعة: اللوجو + اسم المعرض. */
export function PrintBrand({ height = 46, align = "flex-start" }: { height?: number; align?: string }) {
  const b = useBranding();
  if (!b.name && !b.logo) return null;
  return (
    <div data-print-brand style={{ display: "flex", alignItems: "center", gap: 10, justifyContent: align, marginBottom: 10 }}>
      {b.logo ? <img src={b.logo} alt="" style={{ height, width: "auto", maxWidth: 200, objectFit: "contain" }} /> : null}
      {b.name ? <div style={{ fontSize: height * 0.42, fontWeight: 900, lineHeight: 1.1 }}>{b.name}</div> : null}
    </div>
  );
}

/** هيدر البرنامج: لوجو المعرض واسمه لو موجودين، وإلا علامة ماهال زي ما هي. */
export function HeaderBrand({ height = 34, dark = true }: { height?: number; dark?: boolean }) {
  const b = useBranding();
  if (!b.logo && !b.name) return <MahalLockup height={height} dark={dark} />;
  return (
    <span data-header-brand className="inline-flex shrink-0 items-center" style={{ gap: 8 }}>
      {b.logo ? <img src={b.logo} alt={b.name || "logo"} draggable={false} style={{ height, width: "auto", maxWidth: height * 4, objectFit: "contain" }} /> : null}
      {b.name ? <span className="font-black" style={{ fontSize: Math.round(height * 0.46) }}>{b.name}</span> : null}
    </span>
  );
}
