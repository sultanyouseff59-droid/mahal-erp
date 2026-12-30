"use client";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { num } from "@/lib/format";
import { useModules } from "@/lib/modules";
import { Card, Page, useAsync } from "@/components/ui";

type Item = {
  product_id: number; name: string; code: string; material: string | null; finish: string | null;
  made_to_order: boolean; lead_days: number | null; delivery_required: boolean; install_required: boolean;
  delivery_address: string | null; notes: string | null; on_hand: number;
};

/** وحدة الأثاث: خامة وتشطيب وتفصيل وتوصيل. البيع والمخزون في الأساس. */
export default function FurnitureModule() {
  const { t, can, toast, err } = useApp();
  const { enabled, loading } = useModules();
  const on = enabled("furniture");
  const list = useAsync<{ items: Item[] }>(() => (on ? api("furniture/items") : Promise.resolve({ items: [] })), [on]);
  const cand = useAsync<{ products: { id: number; name: string; code: string }[] }>(() => (on ? api("furniture/candidates") : Promise.resolve({ products: [] })), [on]);
  const [pick, setPick] = useState("");
  const [f, setF] = useState({ material: "", finish: "", made_to_order: false, lead_days: "", delivery_required: false, install_required: false, delivery_address: "", notes: "" });
  const mayEdit = can("furniture.update");

  async function save() {
    if (!mayEdit) { toast(t("محتاج صلاحية تعديل وحدة الأثاث", "You need furniture.update"), "bad"); return; }
    if (!pick) return;
    try {
      await api(`furniture/items/${pick}`, { method: "PUT", body: {
        material: f.material || null, finish: f.finish || null, made_to_order: f.made_to_order,
        lead_days: f.lead_days ? Number(f.lead_days) : null, delivery_required: f.delivery_required,
        install_required: f.install_required, delivery_address: f.delivery_address || null,
        notes: f.notes || null,
      } });
      list.reload(); cand.reload();
      toast(t("اتحفظت بيانات القطعة", "Piece saved"));
    } catch (e) { err(new Error(friendly(e))); }
  }

  return (
    <Page title={t("الأثاث — خامات وتفصيل وتوصيل", "Furniture — materials, made-to-order, delivery")}>
      {!loading && !on && (
        <Card>
          <div className="text-[13px] font-bold text-ink">{t("وحدة الأثاث مقفولة.", "The furniture module is off.")}</div>
          <div className="mt-1 text-[12px] font-bold text-mute">{t("فعّلها من إدارة الوحدات والأنشطة التجارية.", "Turn it on from module management.")}</div>
        </Card>
      )}

      {on && (
        <div className="space-y-3">
          <div className="rounded-2xl border border-line bg-panel p-3" data-fur-add>
            <div className="mb-2 text-[13px] font-black">{t("بيانات قطعة أثاث", "Furniture details")}</div>
            <div className="flex flex-wrap items-end gap-2">
              <select value={pick} onChange={(e) => setPick(e.target.value)} aria-label="fur-product" className="min-w-[200px] rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink">
                <option value="">{t("اختار القطعة", "Pick the piece")}</option>
                {(cand.data?.products ?? []).map((p) => <option key={p.id} value={p.id}>{p.name} · {p.code}</option>)}
              </select>
              <input value={f.material} onChange={(e) => setF({ ...f, material: e.target.value })} placeholder={t("الخامة", "Material")} aria-label="material" className="w-[140px] rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink" />
              <input value={f.finish} onChange={(e) => setF({ ...f, finish: e.target.value })} placeholder={t("التشطيب", "Finish")} aria-label="finish" className="w-[140px] rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink" />
              <input value={f.lead_days} onChange={(e) => setF({ ...f, lead_days: e.target.value })} placeholder={t("مدة التسليم (يوم)", "Lead days")} aria-label="lead" className="num w-[130px] rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink" />
              <input value={f.delivery_address} onChange={(e) => setF({ ...f, delivery_address: e.target.value })} placeholder={t("عنوان التسليم", "Delivery address")} aria-label="address" className="w-[220px] rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink" />
              <label className="flex items-center gap-1 text-[11.5px] font-black text-ink"><input type="checkbox" checked={f.made_to_order} onChange={(e) => setF({ ...f, made_to_order: e.target.checked })} aria-label="mto" />{t("تفصيل", "Made to order")}</label>
              <label className="flex items-center gap-1 text-[11.5px] font-black text-ink"><input type="checkbox" checked={f.delivery_required} onChange={(e) => setF({ ...f, delivery_required: e.target.checked })} aria-label="del" />{t("توصيل", "Delivery")}</label>
              <label className="flex items-center gap-1 text-[11.5px] font-black text-ink"><input type="checkbox" checked={f.install_required} onChange={(e) => setF({ ...f, install_required: e.target.checked })} aria-label="inst" />{t("تركيب", "Installation")}</label>
              <button data-fur-save onClick={save} className="rounded-xl bg-accent px-3 py-1.5 text-[12px] font-black text-accentink">{t("حفظ", "Save")}</button>
            </div>
          </div>

          <div className="overflow-hidden rounded-2xl border border-line bg-panel">
            <table className="w-full text-[11.5px]">
              <thead className="sticky top-0 z-10" style={{ background: "rgb(var(--panel))" }}>
                <tr className="text-[11px] font-black text-mute">
                  <th className="px-2 py-1.5 text-start">{t("القطعة", "Piece")}</th>
                  <th className="px-2 py-1.5">{t("الخامة", "Material")}</th>
                  <th className="px-2 py-1.5">{t("التشطيب", "Finish")}</th>
                  <th className="px-2 py-1.5">{t("تفصيل", "Made to order")}</th>
                  <th className="px-2 py-1.5">{t("التسليم", "Delivery")}</th>
                  <th className="px-2 py-1.5">{t("المتاح", "On hand")}</th>
                </tr>
              </thead>
              <tbody>
                {(list.data?.items ?? []).length === 0 && <tr><td colSpan={6} className="py-6 text-center text-[12px] font-bold text-mute">{t("مفيش قطع مسجّلة بعد.", "No pieces yet.")}</td></tr>}
                {(list.data?.items ?? []).map((it) => (
                  <tr key={it.product_id} className="border-t border-line" data-fur-row={it.product_id}>
                    <td className="px-2 py-1 text-start font-black">{it.name}<span className="num ms-1 text-[10px] font-bold text-mute">{it.code}</span></td>
                    <td className="px-2 py-1 text-center">{it.material ?? "—"}</td>
                    <td className="px-2 py-1 text-center">{it.finish ?? "—"}</td>
                    <td className="num px-2 py-1 text-center">{it.made_to_order ? `${it.lead_days ?? "?"} ${t("يوم", "days")}` : "—"}</td>
                    <td className="px-2 py-1 text-center">{it.delivery_required ? (it.install_required ? t("توصيل وتركيب", "delivery + install") : t("توصيل", "delivery")) : "—"}</td>
                    <td className="num px-2 py-1 text-center font-black">{num(it.on_hand)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </Page>
  );
}
