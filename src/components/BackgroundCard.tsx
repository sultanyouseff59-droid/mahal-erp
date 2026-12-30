"use client";
// كارت «صورة الخلفية» في الإعدادات: جاليري الصور اللي جوه البرنامج، والمختارة باينة،
// والخيار بيتحفظ ويفضل بعد إعادة التشغيل. ولو حب يجيب صورة من جهازه برضه ينفع.
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, cx } from "@/components/ui";
import { BACKGROUNDS, DEFAULT_BACKGROUND_ID, applyBackground, fileToDataUrl } from "@/lib/backgrounds";

export function BackgroundCard() {
  const { t, toast, err } = useApp();
  const [cur, setCur] = useState("preset:" + DEFAULT_BACKGROUND_ID);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetch("/api/branding", { cache: "no-store" }).then((r) => r.json())
      .then((d) => setCur(d?.background || "preset:" + DEFAULT_BACKGROUND_ID)).catch(() => {});
  }, []);

  async function save(value: string) {
    setBusy(true);
    try {
      if (value === "") await api("settings/background", { method: "DELETE" });
      else await api("settings/background", { method: "PUT", body: { image: value } });
      setCur(value === "" ? "preset:" + DEFAULT_BACKGROUND_ID : value);
      applyBackground(value);
      toast(t("اتحفظت صورة الخلفية", "Background saved"));
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  return (
    <Card title={t("صورة الخلفية", "Background picture")}>
      <p className="mb-3 text-sm text-mute">{t("اختار صورة تبان ورا كل الشاشات. التعتيم والبلور مضبوطين لكل صورة عشان الأرقام تفضل مقروة.",
        "Pick a picture that sits behind every screen. Dim and blur are tuned per picture so the numbers stay readable.")}</p>
      <div data-bg-gallery className="grid grid-cols-4 gap-2">
        {BACKGROUNDS.map((b) => {
          const on = cur === "preset:" + b.id;
          return (
            <button key={b.id} data-bg-pick={b.id} disabled={busy} onClick={() => save("preset:" + b.id)}
              className={cx("group relative overflow-hidden rounded-xl border-2", on ? "border-accent" : "border-line hover:border-accent/60")}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={`/bg/thumbs/${b.id}.jpg`} alt={b.label} className="h-16 w-full object-cover" />
              <span className="block truncate px-1 py-1 text-[11px] font-bold text-mute">{b.label}</span>
              {on && <span className="absolute end-1 top-1 rounded-md bg-accent px-1.5 py-0.5 text-[10px] font-black text-white">✓</span>}
            </button>
          );
        })}
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <label className="cursor-pointer rounded-xl border border-line px-3 py-2 text-sm font-bold hover:border-accent">
          <span>{t("صورة من جهازك", "Picture from this PC")}</span>
          <input data-bg-file type="file" accept="image/*" className="hidden" disabled={busy}
            onChange={async (e) => {
              const f = e.target.files?.[0];
              if (!f) return;
              try { await save(await fileToDataUrl(f)); } catch (x) { err(x as Error); }
              e.currentTarget.value = "";
            }} />
        </label>
        <Btn data-bg-reset disabled={busy} onClick={() => save("")}>{t("الافتراضية", "Default")}</Btn>
        {cur.startsWith("data:image/") && <span className="text-xs font-bold text-accent">{t("مستخدم صورة من جهازك", "Using your own picture")}</span>}
      </div>
    </Card>
  );
}
