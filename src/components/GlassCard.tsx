"use client";
// «شكل الزجاج»: صاحب المعرض بيتحكم بنفسه في شفافية البانلات، قوة التمويه، اللمعة،
// شفافية صورة الخلفية وتعتيمها، وجودة الزجاج. المعاينة حية على الشاشة نفسها قبل الحفظ.
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, cx } from "@/components/ui";

type Glass = { glass_alpha: number; glass_blur: number; glass_sheen: number;
  bg_opacity: number; bg_dim: number; glass_quality: "real" | "fast" };

const DEFAULT: Glass = { glass_alpha: 82, glass_blur: 8, glass_sheen: 55, bg_opacity: 100, bg_dim: 100, glass_quality: "real" };

function apply(g: Glass) {
  const st = document.documentElement.style;
  st.setProperty("--glass", String(Math.max(0, Math.min(100, g.glass_alpha)) / 100));
  st.setProperty("--glass-blur", `${Math.max(0, Math.min(24, g.glass_blur))}px`);
  st.setProperty("--glass-sheen", String(Math.max(0, Math.min(100, g.glass_sheen)) / 100));
  st.setProperty("--bg-opacity", String(Math.max(0, Math.min(100, g.bg_opacity)) / 100));
  st.setProperty("--bg-dim-scale", String(Math.max(0, Math.min(100, g.bg_dim)) / 100));
  document.documentElement.setAttribute("data-glass", g.glass_quality === "fast" ? "fast" : "real");
}

export function GlassCard() {
  const { t, toast, err } = useApp();
  const [g, setG] = useState<Glass>(DEFAULT);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetch("/api/branding", { cache: "no-store" }).then((r) => r.json()).then((d) => {
      const next: Glass = {
        glass_alpha: Number.isFinite(Number(d?.glass_alpha)) ? Number(d.glass_alpha) : DEFAULT.glass_alpha,
        glass_blur: Number.isFinite(Number(d?.glass_blur)) ? Number(d.glass_blur) : DEFAULT.glass_blur,
        glass_sheen: Number.isFinite(Number(d?.glass_sheen)) ? Number(d.glass_sheen) : DEFAULT.glass_sheen,
        bg_opacity: Number.isFinite(Number(d?.bg_opacity)) ? Number(d.bg_opacity) : DEFAULT.bg_opacity,
        bg_dim: Number.isFinite(Number(d?.bg_dim)) ? Number(d.bg_dim) : DEFAULT.bg_dim,
        glass_quality: d?.glass_quality === "fast" ? "fast" : "real",
      };
      setG(next);
    }).catch(() => {});
  }, []);

  const set = (k: keyof Glass, v: number | string) => {
    const next = { ...g, [k]: v } as Glass;
    setG(next); apply(next);       // معاينة حية من غير حفظ
  };

  async function save() {
    setBusy(true);
    try {
      await api("settings/glass", { method: "PUT", body: g });
      apply(g); toast(t("اتحفظ شكل الزجاج", "Glass saved"));
    } catch (e) { err(e); } finally { setBusy(false); }
  }
  function reset() { setG(DEFAULT); apply(DEFAULT); toast(t("رجعنا للافتراضي — دوس حفظ", "Back to default — press save")); }

  const heavy = g.glass_blur >= 14 || (g.glass_alpha < 55 && g.glass_blur >= 10);

  return (
    <Card title={t("شكل الزجاج", "Glass style")} action={<span className="text-[11px] text-mute">{t("المعاينة بتتغير وانت بتسحب", "Preview changes as you drag")}</span>}>
      <p className="mb-3 text-sm text-mute">{t("الزجاج الحقيقي هو الافتراضي. لو اللابتوب تقل، اختار «سريع» أو قلّل التمويه.",
        "Real glass is the default. If the laptop slows down, pick Fast or lower the blur.")}</p>

      {/* معاينة حقيقية: صور ملوّنة في الخلف وبانل زجاج فوقها — الشفافية والبلور بيبانوا هنا */}
      <div data-glass-preview className="relative mb-4 overflow-hidden rounded-2xl border border-line">
        <div className="grid gap-2 p-3 sm:grid-cols-3"
          style={{ backgroundImage: "linear-gradient(rgba(0,0,0,.25),rgba(0,0,0,.25)), url(/bg/bg3.jpg)",
                   backgroundSize: "cover", backgroundPosition: "center" }}>
          {[
            { key: "dark", label: t("بانل على خلفية غامقة", "Panel on a dark background"), img: "/bg/bg4.jpg" },
            { key: "light", label: t("بانل على خلفية فاتحة", "Panel on a light background"), img: "/bg/bg5.jpg" },
            { key: "modal", label: t("نافذة منبثقة", "Pop-up window"), img: "/bg/bg1.jpg" },
          ].map((v) => (
            <div key={v.key} data-glass-sample={v.key} className="relative h-24 overflow-hidden rounded-xl"
              style={{ backgroundImage: `url(${v.img})`, backgroundSize: "cover", backgroundPosition: "center" }}>
              <div className={cx("absolute inset-2 rounded-lg border border-white/25 p-2",
                v.key === "modal" && "inset-3 shadow-lg")}
                style={{ background: "rgb(var(--panel) / var(--glass, .82))",
                         backdropFilter: "blur(var(--glass-blur, 8px)) saturate(1.12)",
                         WebkitBackdropFilter: "blur(var(--glass-blur, 8px)) saturate(1.12)" }}>
                <div className="text-[11px] font-extrabold text-ink">{v.label}</div>
                <div className="num text-[13px] font-black text-accent">1,250,000</div>
                <div className="mt-1 h-1.5 w-2/3 rounded bg-ink/20" />
                <div className="mt-1 h-1.5 w-1/2 rounded bg-ink/15" />
              </div>
            </div>))}
        </div>
        <div className="bg-panel px-3 py-1.5 text-[11px] font-bold text-mute">
          {t("السحب بيغيّر التلات بانلات فوق على طول — من غير حفظ.", "Dragging changes the three panels above live, no save needed.")}
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <Slider label={t("شفافية البانلات", "Panel transparency")} value={g.glass_alpha} min={20} max={100}
          unit={t("٪ معتم", "% opaque")}
          hint={t("٨٢٪ معتم = شفاف شوية. ٢٠٪ = صلب تقريبًا، ١٠٠٪ = شفاف تمامًا", "82% opaque = slightly see-through. 20% = nearly solid, 100% = fully clear")}
          onChange={(v) => set("glass_alpha", v)} name="alpha" />
        <Slider label={t("قوة التمويه", "Blur strength")} value={g.glass_blur} min={0} max={24}
          unit={t("بكسل", "px")}
          hint={t("٠ = بدون تمويه، ٨ = الافتراضي، ٢٤ = تمويه قوي جدًا", "0 = none, 8 = default, 24 = very heavy")} onChange={(v) => set("glass_blur", v)} name="blur" />
        <Slider label={t("شدة اللمعة", "Sheen")} value={g.glass_sheen} min={0} max={100} unit={t("٪", "%")}
          hint={t("لمعة الضوء أعلى الزجاج", "Light sheen at the top of the glass")} onChange={(v) => set("glass_sheen", v)} name="sheen" />
        <Slider label={t("شفافية صورة الخلفية", "Background picture transparency")} value={g.bg_opacity} min={0} max={100} unit={t("٪ ظاهرة", "% visible")}
          hint={t("الخلفية نفسها مش البانلات", "The picture itself, not the panels")} onChange={(v) => set("bg_opacity", v)} name="bgop" />
        <Slider label={t("تعتيم الخلفية", "Background dim")} value={g.bg_dim} min={0} max={100} unit={t("٪", "%")}
          hint={t("١٠٠ = تعتيم الصورة الافتراضي", "100 = the picture's own dim")} onChange={(v) => set("bg_dim", v)} name="bgdim" />
        <div>
          <div className="mb-1 text-xs font-semibold text-mute">{t("جودة الزجاج", "Glass quality")}</div>
          <div className="flex gap-2">
            {[["real", t("زجاج حقيقي", "Real glass")], ["fast", t("سريع", "Fast")]].map(([v, l]) => (
              <button key={v} data-glass-quality={v} onClick={() => set("glass_quality", v)}
                className={cx("rounded-xl border px-4 py-2 text-sm font-bold",
                  g.glass_quality === v ? "border-accent bg-accent text-accentink" : "border-line text-mute hover:bg-panel2")}>{l}</button>))}
          </div>
        </div>
      </div>

      <div className={cx("mt-3 rounded-xl px-3 py-2 text-xs font-bold", heavy ? "bg-warn/15 text-warn" : "bg-panel2 text-mute")}>
        {heavy ? t("تمويه قوي — أبطأ على الأجهزة الضعيفة. لو حسّيت بتقل، قلّل التمويه أو اختار «سريع».",
                    "Heavy blur — slower on weak machines. If it feels slow, lower the blur or pick Fast.")
               : t("الإعداد ده خفيف على الجهاز.", "This setting is light on the machine.")}
      </div>

      <div className="mt-3 flex justify-end gap-2">
        <Btn kind="ghost" onClick={reset} data-glass-reset>{t("رجّع الافتراضي", "Reset to default")}</Btn>
        <Btn onClick={save} disabled={busy} data-glass-save>{t("حفظ", "Save")}</Btn>
      </div>
    </Card>
  );
}

function Slider({ label, hint, value, min, max, onChange, name, unit }: {
  label: string; hint: string; value: number; min: number; max: number; onChange: (v: number) => void; name: string; unit?: string;
}) {
  return <label className="block">
    <span className="mb-1 flex items-center justify-between text-xs font-semibold text-mute"><span>{label}</span><span className="num text-ink">{value}{unit ? ` ${unit}` : ""}</span></span>
    <input type="range" data-glass-slider={name} min={min} max={max} value={value}
      onChange={(e) => onChange(Number(e.target.value))} className="w-full accent-[rgb(var(--accent))]" />
    <span className="mt-1 block text-[11px] text-mute">{hint}</span>
  </label>;
}
