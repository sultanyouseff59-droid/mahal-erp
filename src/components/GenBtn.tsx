"use client";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";

/** Small "generate" button next to a code / barcode field. One click fills a fresh, unused value (the field stays editable). */
export default function GenBtn({ kind, brand, taken, onValue }: { kind: "code" | "barcode"; brand?: string; taken?: string[]; onValue: (v: string) => void }) {
  const { t, err } = useApp();
  return <button type="button" data-gen={kind} title={kind === "code" ? t("توليد كود تلقائي", "Generate code") : t("توليد باركود تلقائي", "Generate barcode")}
    aria-label={kind === "code" ? "generate code" : "generate barcode"}
    onClick={async () => {
      try {
        const q = new URLSearchParams({ kind, count: "1" }); if (brand) q.set("brand_name", brand); const tk = (taken ?? []).filter(Boolean).join(","); if (tk) q.set("taken", tk);
        const r = await api<{ values: string[] }>(`products/suggest?${q.toString()}`); if (r.values[0]) onValue(r.values[0]);
      } catch (e) { err(e); }
    }}
    className="flex h-10 shrink-0 items-center gap-1.5 rounded-xl border-2 border-accent bg-panel px-3 text-sm font-extrabold text-accent hover:bg-accent hover:text-white">
    <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z" /><path d="M19 15l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z" /></svg><span>{kind === "code" ? t("توليد كود", "Generate") : t("توليد باركود", "Generate")}</span></button>;
}
