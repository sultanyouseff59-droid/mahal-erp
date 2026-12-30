"use client";
import { useMemo, useState } from "react";
import { useApp } from "@/lib/ctx";
import { colorName } from "@/lib/colors";
import { isDarkColour, swatchColour, tint } from "@/lib/colorswatch";
import { n, num } from "@/lib/format";
import { AvailPill, cx } from "@/components/ui";

type V = { variant_id: number; sku: string; barcode: string | null; size_name: string | null; color_name: string | null; retail_price: string; min_price: string | null; wholesale_price?: string | null; on_hand: string };
type P = { product_id: number; code?: string; name: string; brand_name: string; category_name: string | null; image?: string | null; variants: V[] };

const swatchOf = (name: string | null) => swatchColour(name);
const sizeRank = (s: string) => {
  const m: Record<string, number> = { xxs: 1, xs: 2, s: 3, m: 4, l: 5, xl: 6, xxl: 7, "2xl": 7, xxxl: 8, "3xl": 8 };
  const k = s.trim().toLowerCase();
  return m[k] ?? (/^\d+(\.\d+)?$/.test(k) ? 20 + parseFloat(k) : 100);
};

/**
 * Colours-and-sizes picker for the POS, drawn to the owner's reference:
 * header, product code and name, stock available, colour swatches, a size x colour grid
 * of selectable tiles (no quantity here — the invoice line owns the quantity),
 * selected count, add to cart and cancel.
 */
export default function VariantPicker({ product, cartQty, onCancel, onAdd, unlimited }: {
  product: P; cartQty: (variantId: number) => number;
  onCancel: () => void; onAdd: (picks: { v: V; qty: number }[]) => void; unlimited?: boolean;
}) {
  const { t, lang } = useApp();
  const sizes = useMemo(() => Array.from(new Set(product.variants.map((v) => v.size_name ?? ""))).sort((a, b) => sizeRank(a) - sizeRank(b)), [product]);
  const colors = useMemo(() => Array.from(new Set(product.variants.map((v) => v.color_name ?? ""))), [product]);
  const [picked, setPicked] = useState<number[]>([]);
  const [sel, setSel] = useState<string>(colors[0] ?? "");
  const cellOf = (c: string, s: string) => product.variants.find((v) => (v.color_name ?? "") === c && (v.size_name ?? "") === s);
  const room = (v: V) => (unlimited ? 999999 : Math.max(0, n(v.on_hand) - cartQty(v.variant_id)));
  const totalStock = product.variants.reduce((a, v) => a + n(v.on_hand), 0);
  const total = picked.length;
  const isPicked = (id: number) => picked.includes(id);
  const toggle = (v: V) => setPicked((x) => (x.includes(v.variant_id) ? x.filter((i) => i !== v.variant_id) : [...x, v.variant_id]));
  const perColor = (c: string) => product.variants.filter((v) => (v.color_name ?? "") === c && isPicked(v.variant_id)).length;
  const add = () => {
    const picks = product.variants.filter((v) => isPicked(v.variant_id)).map((v) => ({ v, qty: 1 }));
    if (picks.length) onAdd(picks);
  };
  const colLabel = (c: string) => (c ? colorName(c, lang) : t("بدون لون", "No colour"));

  return <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/60 p-4"
    onMouseDown={(e) => e.target === e.currentTarget && onCancel()}>
    <div role="dialog" aria-label={t("اختيار المقاسات والألوان", "Pick sizes and colours")}
      className="my-6 w-full max-w-5xl overflow-hidden rounded-3xl border border-line bg-bg shadow-card">
      {/* header */}
      <div className="flex items-center gap-3 bg-accent px-5 py-4 text-white">
        <div className="flex flex-1 items-center justify-end gap-2">
          <span className="text-lg font-black">{t("اختيار المقاسات والألوان", "Pick sizes and colours")}</span>
          <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M8 4l4 2 4-2 4 3-2 3-2-1v11H8V9L6 10 4 7z" /></svg>
        </div>
        <button aria-label={t("إغلاق", "Close")} onClick={onCancel} className="rounded-lg px-1 text-3xl leading-none text-white/90 hover:text-white">×</button>
      </div>

      <div className="space-y-4 p-5">
        {/* code, name, stock */}
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="rounded-xl border border-line bg-panel px-3 py-1.5 text-center">
              <div className="text-[11px] font-bold text-mute">{t("كود المنتج", "Product code")}</div>
              <div className="num text-lg font-black text-ink" data-picker-code>{product.code ?? "-"}</div>
            </div>
            <div>
              <div className="text-xl font-black text-ink" data-picker-name>{product.name}</div>
              <div className="text-sm font-semibold text-mute">{[product.brand_name, product.category_name].filter(Boolean).join(" · ")}</div>
            </div>
          </div>
          <div className="flex items-center gap-2 rounded-xl bg-accent/10 px-4 py-2">
            <svg viewBox="0 0 24 24" className="h-6 w-6 text-accent" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M3 8l9-5 9 5v8l-9 5-9-5z" /><path d="M3 8l9 5 9-5M12 13v8" /></svg>
            <div>
              <div className="text-[11px] font-bold text-mute">{t("المتاح في المخزون", "Available in stock")}</div>
              <div className="num text-xl font-black text-ink" data-picker-stock>{num(totalStock)}</div>
            </div>
          </div>
        </div>

        {/* colour swatches */}
        {colors.some((c) => c) && <div>
          <div className="mb-2 text-sm font-black text-ink">{t("الألوان المتاحة", "Available colours")}</div>
          <div className="flex flex-wrap gap-2">
            {colors.map((c) => {
              const hex = swatchOf(c); const dark = isDarkColour(hex); const on = sel === c;
              return <button key={c} type="button" onClick={() => setSel(c)} aria-label={`colour ${c || "-"}`} data-swatch={c} data-hex={hex}
                className={cx("flex w-[92px] flex-col items-center gap-1 rounded-xl border px-2 py-2", on ? "border-accent ring-2 ring-accent/40" : "border-line")}
                style={on ? { background: hex, borderColor: hex } : undefined}>
                <span className="grid h-9 w-9 place-items-center rounded-full border border-black/10" style={{ background: hex }}>
                  {on && <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke={dark ? "#fff" : "#20242e"} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12l5 5 9-10" /></svg>}
                </span>
                <span className={cx("truncate text-xs font-bold", on && dark ? "text-white" : "text-ink")}>{colLabel(c)}</span>
              </button>;
            })}
          </div>
        </div>}

        {/* size x colour grid */}
        <div data-matrix className="overflow-x-auto rounded-2xl border border-line bg-panel">
          <table className="w-full table-fixed border-collapse text-center">
            <colgroup><col style={{ width: 120 }} />{sizes.map((s) => <col key={s} />)}</colgroup>
            <thead><tr className="bg-panel2">
              <th className="px-3 py-2 text-start text-sm font-black text-ink">{t("اللون", "Colour")}</th>
              {sizes.map((s) => <th key={s} className="px-2 py-2 text-center text-base font-black text-ink">{(s || "—").toUpperCase()}</th>)}
            </tr></thead>
            <tbody>{(sel ? colors.filter((c) => c === sel) : colors).map((c) => { const hex = swatchOf(c); const dark = isDarkColour(hex);
              return <tr key={c} data-row={c} data-hex={hex}
              className={cx("border-t border-line", sel === c && "outline outline-2 -outline-offset-2 outline-accent")}
              style={{ background: tint(hex, dark ? 0.88 : 0.68) }}>
              <th className="whitespace-nowrap px-3 py-2 text-start text-sm font-black" style={{ color: dark ? "#fff" : "#20242e" }}>
                <span className="flex items-center gap-2"><span className="h-3.5 w-3.5 rounded-full border border-black/10" style={{ background: hex }} />{colLabel(c)}</span>
              </th>
              {sizes.map((s) => {
                const v = cellOf(c, s);
                if (!v) return <td key={s} className="px-1 py-1 text-mute">·</td>;
                const cap = room(v); const on = isPicked(v.variant_id); const out = cap <= 0;
                return <td key={s} className="px-1 py-1 align-top">
                  <button type="button" data-cell data-stock={cap} data-variant={v.variant_id} data-qty={on ? 1 : 0}
                    data-selected={on ? "1" : "0"} aria-pressed={on} aria-label={`select ${s} ${c}`} disabled={out}
                    onClick={() => toggle(v)}
                    className={cx("mx-auto flex h-[86px] w-full max-w-[118px] flex-col items-center justify-between rounded-xl border px-1.5 py-1.5",
                      out ? "border-[#d9dde4] bg-[#f4f5f7]" : on ? "border-accent bg-panel2 ring-2 ring-accent/45" : "border-[#c9cfda] bg-white hover:border-accent/60")}>
                    <span className="flex h-[18px] items-center gap-1" style={{ color: out ? "#8a909c" : "#20242e" }}>
                      {on && <svg viewBox="0 0 24 24" className="h-4 w-4 text-accent" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12l5 5 9-10" /></svg>}
                      <span className="text-base font-black leading-none">{(s || "—").toUpperCase()}</span>
                    </span>
                    <span data-avail={cap} style={out ? { opacity: .55 } : undefined}>
                      <AvailPill qty={n(v.on_hand)} compact label={unlimited ? t("في المخزن", "in stock") : t("المتاح", "available")} /></span>
                  </button></td>;
              })}
            </tr>; })}</tbody>
          </table>
        </div>

        {/* totals + actions */}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-line bg-panel px-4 py-3">
          <div className="flex items-center gap-3">
            <svg viewBox="0 0 24 24" className="h-7 w-7 text-accent" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M6 7h12l-1.5 13h-9z" /><path d="M9 7a3 3 0 016 0" /></svg>
            <div><div className="text-xs font-bold text-mute">{t("المقاسات المختارة", "Selected sizes")}</div><div className="num text-2xl font-black text-ink" data-picker-total>{num(total)}</div></div>
          </div>
          <div className="flex flex-wrap items-center gap-2" data-picker-percolor>
            {colors.filter((c) => perColor(c) > 0).map((c) => <span key={c} className="flex items-center gap-2 rounded-xl bg-panel2 px-3 py-1.5 text-sm font-bold text-ink">
              <span className="h-3 w-3 rounded-full border border-black/10" style={{ background: swatchOf(c) }} />{colLabel(c)}
              <span className="num text-accent">{t(`${num(perColor(c))} مختار`, `${num(perColor(c))} selected`)}</span></span>)}
          </div>
          <div className="flex items-center gap-2">
            <button type="button" data-add-cart disabled={total <= 0} onClick={add}
              className="flex items-center gap-2 rounded-xl bg-accent px-5 py-2.5 text-base font-black text-white disabled:opacity-40">
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M3 4h2l2.4 11h10.2L20 7H6" /><circle cx="9" cy="19" r="1" /><circle cx="17" cy="19" r="1" /></svg>
              {t("إضافة إلى السلة", "Add to cart")}
            </button>
            <button type="button" onClick={onCancel} className="rounded-xl border border-line bg-panel px-4 py-2 text-sm font-black text-ink">{t("إلغاء", "Cancel")}</button>
          </div>
        </div>
      </div>
    </div>
  </div>;
}
