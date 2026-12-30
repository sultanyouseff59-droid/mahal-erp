"use client";
import Link from "next/link";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { num } from "@/lib/format";
import { useModules } from "@/lib/modules";
import { Card, Page, cx, useAsync } from "@/components/ui";

type Cell = { variant_id: number; size: string; colour: string; qty: number; barcode: string | null; min_stock: number | null; low: boolean };
type Item = { product_id: number; name: string; code: string; season: string | null; sizes: string[]; colours: string[]; cells: Cell[]; total: number; low_count: number };

const SEASONS: [string, string, string][] = [["", "الكل", "All"], ["summer", "صيفي", "Summer"], ["winter", "شتوي", "Winter"], ["all", "طول السنة", "All year"]];
const seasonLabel = (s: string | null) => (s === "summer" ? "صيفي" : s === "winter" ? "شتوي" : s === "all" ? "طول السنة" : "مش محدد");

/** وحدة الملابس: مصفوفة المقاسات والألوان + الموسم + الحد الأدنى لكل مقاس.
 *
 * Reads the same stock balances the stock screen prints — no second stock system.
 */
export default function ClothingModule() {
  const { t, warehouseId, can, toast, err } = useApp();
  const { enabled, loading } = useModules();
  const [season, setSeason] = useState("");
  const on = enabled("clothing");
  const data = useAsync<{ items: Item[] }>(
    () => (on ? api("clothing/matrix", { query: { warehouse_id: warehouseId || undefined, season: season || undefined } }) : Promise.resolve({ items: [] })),
    [warehouseId, on, season]);
  const items = data.data?.items ?? [];
  const mayEdit = can("clothing.update");

  async function saveSeason(productId: number, value: string) {
    if (!mayEdit) { toast(t("محتاج صلاحية تعديل وحدة الملابس", "You need clothing.update"), "bad"); return; }
    try {
      await api(`clothing/season/${productId}`, { method: "POST", body: { season: value || null } });
      await data.reload?.();
      toast(t("اتحفظ الموسم", "Season saved"));
    } catch (e) { err(new Error(friendly(e))); }
  }

  return (
    <Page title={t("الملابس — المقاسات والألوان", "Clothing — sizes & colours")}>
      {!loading && !on && (
        <Card>
          <div className="text-[13px] font-bold text-ink">{t("وحدة الملابس مقفولة.", "The clothing module is off.")}</div>
          <div className="mt-1 text-[12px] font-bold text-mute">{t("فعّلها من إدارة الوحدات والأنشطة التجارية في الإعدادات.", "Turn it on from Modules & business activities in Settings.")}</div>
          <span className="mt-2 inline-block text-[12px] font-bold text-mute">{t("الوحدة بتتفعّل من نوع النشاط اللي اخترته أول تشغيل.", "The module follows the activity type you chose on first run.")}</span>
        </Card>
      )}

      {on && (
        <div className="mb-2 flex flex-wrap items-center gap-1.5" data-season-filter>
          <span className="text-[11.5px] font-black text-mute">{t("الموسم", "Season")}</span>
          {SEASONS.map(([v, ar]) => (
            <button key={v} onClick={() => setSeason(v)} data-season={v || "all"}
              className={cx("rounded-lg px-2.5 py-1 text-[11.5px] font-black", season === v ? "bg-accent text-accentink" : "border border-line bg-field text-ink")}>
              {t(ar, v || "all")}
            </button>
          ))}
        </div>
      )}

      {on && data.loading && <Card><div className="text-[13px] font-bold text-mute">{t("بتحميل المقاسات…", "Loading…")}</div></Card>}

      {on && !data.loading && (
        <div className="space-y-3" data-clothing-list>
          {items.length === 0 && <Card><div className="text-[13px] font-bold text-mute">{t("مفيش مخزون مسجّل في المخزن ده.", "No stock recorded in this warehouse.")}</div></Card>}
          {items.map((it) => (
            <div key={it.product_id} className="rounded-2xl border border-line bg-panel p-3" data-clothing-item={it.product_id}>
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <div className="flex min-w-0 items-center gap-2">
                  <span className="truncate text-[14px] font-black">{it.name}</span>
                  <span className="num text-[11px] font-bold text-mute" dir="ltr">{it.code}</span>
                  <span className="rounded-md px-1.5 py-[1px] text-[10.5px] font-black" style={{ background: it.season ? "rgb(var(--lav))" : "rgb(var(--soft))", color: it.season ? "rgb(var(--accent))" : "rgb(var(--mute))" }} data-season-chip={it.product_id}>
                    {seasonLabel(it.season)}
                  </span>
                  {mayEdit && (
                    <select value={it.season ?? ""} onChange={(e) => saveSeason(it.product_id, e.target.value)} aria-label="set-season"
                      className="rounded-lg border border-line bg-field px-1.5 py-[2px] text-[10.5px] font-black text-ink">
                      <option value="">{t("حدد الموسم", "Set season")}</option>
                      <option value="summer">{t("صيفي", "Summer")}</option>
                      <option value="winter">{t("شتوي", "Winter")}</option>
                      <option value="all">{t("طول السنة", "All year")}</option>
                    </select>
                  )}
                </div>
                <div className="flex items-center gap-1.5">
                  {it.low_count > 0 && <span className="rounded-lg px-2 py-[3px] text-[11px] font-black" style={{ background: "rgb(var(--warnbg))", color: "rgb(var(--warntx))" }} data-low-count={it.product_id}>{t(`${num(it.low_count)} مقاس قرب يخلص`, `${num(it.low_count)} sizes low`)}</span>}
                  <span className="num rounded-lg px-2 py-[3px] text-[11.5px] font-black" style={{ background: "rgb(var(--lav))", color: "rgb(var(--accent))" }}>{num(it.total)} {t("قطعة", "pcs")}</span>
                </div>
              </div>
              <div className="overflow-auto">
                <table className="w-full border-collapse text-[11.5px]">
                  <thead>
                    <tr>
                      <th className="border border-line bg-panel2 px-2 py-1 text-start font-black">{t("المقاس", "Size")}</th>
                      {it.colours.map((c) => <th key={c} className="border border-line bg-panel2 px-2 py-1 font-black">{c}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {it.sizes.map((s) => (
                      <tr key={s}>
                        <td className="num border border-line px-2 py-1 font-black">{s}</td>
                        {it.colours.map((c) => {
                          const cell = it.cells.find((x) => x.size === s && x.colour === c);
                          const q = cell?.qty ?? 0;
                          return (
                            <td key={c} data-cell={cell ? cell.variant_id : undefined}
                              className={cx("num border border-line px-2 py-1 text-center font-black", !cell ? "text-mute" : cell.low ? "text-warn" : q <= 0 ? "text-mute" : "text-ink")}
                              style={cell?.low ? { background: "rgb(var(--warnbg))" } : undefined}>
                              {cell ? num(q) : "—"}
                              {cell?.min_stock != null && <span className="ms-1 text-[9.5px] font-bold text-mute">/ {num(cell.min_stock)}</span>}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </div>
      )}
    </Page>
  );
}
