"use client";
import { useApp } from "@/lib/ctx";
import { colorName } from "@/lib/colors";
import { swatchColour, isDarkColour, tint } from "@/lib/colorswatch";
import { n, num } from "@/lib/format";
import { AvailPill, cx } from "./ui";

const ORDER = ["XXXS", "XXS", "XS", "S", "M", "L", "XL", "XXL", "2XL", "XXXL", "3XL", "4XL", "5XL"];
export function sizeRank(s: string | null | undefined): [number, number, string] {
  const k = (s ?? "").trim().toUpperCase(); if (!k) return [3, 0, ""];
  const i = ORDER.indexOf(k); if (i >= 0) return [0, i, k];
  const x = parseFloat(k.replace(/[^0-9.]/g, "")); if (!isNaN(x) && /\d/.test(k)) return [1, x, k];
  return [2, 0, k];
}
const cmp = (a: [number, number, string], b: [number, number, string]) => a[0] - b[0] || a[1] - b[1] || a[2].localeCompare(b[2]);

/** Colour x size grid for one style. Every cell is one variant (its own barcode) with its stock; 0 is shown clearly.
 *  Header carries the size labels only, the per-column totals sit in the footer under their own column,
 *  and each colour row wears the same swatch and light tint the rest of the app uses for that colour. */
export default function StyleMatrix({ variants, stockOf, onPick, selected, picked, allowZero }: { variants: any[]; stockOf?: (v: any) => number; onPick?: (v: any) => void; selected?: number | null; picked?: number[]; allowZero?: boolean }) {
  const { t, lang } = useApp();
  const stock = (v: any) => (stockOf ? stockOf(v) : n(v.on_hand));
  const sizes = Array.from(new Set(variants.map((v) => v.size_name ?? ""))).sort((a, b) => cmp(sizeRank(a), sizeRank(b)));
  const colors = Array.from(new Set(variants.map((v) => v.color_name ?? "")));
  const cell = (c: string, s: string) => variants.find((v) => (v.color_name ?? "") === c && (v.size_name ?? "") === s);
  const rowTotal = (c: string) => variants.filter((v) => (v.color_name ?? "") === c).reduce((a, v) => a + stock(v), 0);
  const colTotal = (s: string) => variants.filter((v) => (v.size_name ?? "") === s).reduce((a, v) => a + stock(v), 0);
  const grand = variants.reduce((a, v) => a + stock(v), 0);
  return (
    <div className="overflow-x-auto rounded-2xl border border-line bg-panel" style={{ scrollbarGutter: "stable" }}>
      <table className="w-full border-collapse text-center text-sm" data-matrix>
        <thead><tr className="bg-panel2 text-xs font-bold text-mute">
          <th className="px-3 py-2 text-start">{t("اللون / المقاس", "Colour / size")}</th>
          {sizes.map((s) => <th key={s} className="px-2 py-2 text-center text-sm font-black text-ink">{(s || "—").toUpperCase()}</th>)}
          <th className="px-3 py-2 text-center">{t("الإجمالي", "Total")}</th></tr></thead>
        <tbody>{colors.map((c) => {
          const hex = swatchColour(c); const dark = isDarkColour(hex);
          return (
            <tr key={c} data-row={c} data-hex={hex} className="border-t border-line" style={{ background: tint(hex, dark ? 0.88 : 0.68) }}>
              <th className="whitespace-nowrap px-3 py-2 text-start font-bold" style={{ color: dark ? "#fff" : "#20242e" }}>
                <span className="flex items-center gap-2"><span className="h-3.5 w-3.5 shrink-0 rounded-full border border-black/15" style={{ background: hex, boxShadow: "inset 0 1px 0 rgba(255,255,255,.6)" }} />{c ? colorName(c, lang) : "—"}</span>
              </th>
              {sizes.map((s) => {
                const v = cell(c, s); if (!v) return <td key={s} className="px-1 py-1 text-mute">·</td>;
                const q = stock(v); const zero = q <= 0;
                const vmin = (v as any).min_stock === null || (v as any).min_stock === undefined ? null : Number((v as any).min_stock);
                const low = !zero && vmin !== null && q <= vmin;
                return <td key={s} className="px-1 py-1 align-middle"><button type="button" data-cell data-stock={q} data-variant={v.variant_id} disabled={!onPick || (zero && !allowZero)} onClick={() => onPick?.(v)}
                  title={`${s} · ${c ? colorName(c, lang) : ""} · ${v.barcode ?? ""}`}
                  className={cx("mx-auto flex h-[62px] w-full min-w-[3.05rem] flex-col items-center justify-center rounded-xl border px-1 py-1 leading-tight transition",
                    zero ? "border-[#e9a6a6] bg-[#fff6f6]" : low ? "border-[#e8c27a] bg-[#fffdf5]" : "border-[#c9cfda] bg-white",
                    onPick && (!zero || allowZero) && "hover:-translate-y-0.5 hover:shadow-md", (selected === v.variant_id || picked?.includes(v.variant_id)) && "ring-2 ring-accent", (!onPick || (zero && !allowZero)) && "cursor-default")}>
                  <span className="sr-only">{`${t("المقاس", "Size")} ${s} · ${t("اللون", "Colour")} ${c ? colorName(c, lang) : ""}`}</span>
                  <AvailPill qty={q} min={vmin} compact label={zero ? t("خلص", "out") : low ? t("قليل", "low") : t("المتاح", "available")} /></button></td>;
              })}
              <td className="num px-3 py-2 text-center font-extrabold">{num(rowTotal(c))}</td>
            </tr>);
        })}</tbody>
        <tfoot><tr className="border-t-2 border-line bg-panel2 font-bold">
          <td className="px-3 py-2 text-start text-xs text-mute">{t("إجمالي الموديل", "Style total")}</td>
          {sizes.map((s) => <td key={s} className="num px-2 py-2 text-center text-sm font-black text-ink">{num(colTotal(s))}</td>)}
          <td className={cx("num px-3 py-2 text-center text-base font-black", grand <= 0 && "text-bad")}>{num(grand)}</td></tr></tfoot>
      </table>
    </div>);
}
