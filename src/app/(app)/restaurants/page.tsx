"use client";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { num } from "@/lib/format";
import { useModules } from "@/lib/modules";
import { Card, Page, cx, useAsync } from "@/components/ui";

type RestTableRow = {
  id: number; name: string; area: string | null; seats: number | null; status: string;
  open_order_id: number | null; invoice_id: number | null; total: number | null; opened_at: string | null;
};
type Line = { id: number; component_variant_id: number; qty: number; name: string; barcode: string | null; size: string | null; colour: string | null };

/** وحدة المطاعم: طاولات + الطلب المفتوح على كل طاولة + مكونات الأطباق.
 *  الطلب فاتورة بيع من الكاشير — الوحدة بتضيف الطاولة والمكونات بس.
 */
export default function RestaurantsModule() {
  const { t, can, toast, err } = useApp();
  const { enabled, loading } = useModules();
  const on = enabled("restaurants");
  const tables = useAsync<{ tables: RestTableRow[] }>(() => (on ? api("restaurants/tables") : Promise.resolve({ tables: [] })), [on]);
  const ov = useAsync<any[]>(() => (on ? api("products/overview", { query: { limit: 500 } }).catch(() => []) : Promise.resolve([])), [on]);
  const [name, setName] = useState("");
  const [seats, setSeats] = useState("");
  const [dish, setDish] = useState("");
  const [ing, setIng] = useState("");
  const [qty, setQty] = useState("1");
  const recipe = useAsync<{ lines: Line[] }>(() => (on && dish ? api(`restaurants/recipes/${dish}`) : Promise.resolve({ lines: [] })), [on, dish]);
  const mayEdit = can("restaurants.update");

  const products = (ov.data ?? []).map((p: any) => ({ id: p.product_id ?? p.id, name: p.name, code: p.code }));
  const variants: { id: number; label: string }[] = [];
  (ov.data ?? []).forEach((p: any) => (p.variants ?? []).forEach((v: any) => variants.push({
    id: v.variant_id, label: `${p.name} · ${v.size_name ?? "—"} · ${v.color_name ?? "—"}`,
  })));

  async function addTable() {
    if (!mayEdit) { toast(t("محتاج صلاحية تعديل وحدة المطاعم", "You need restaurants.update"), "bad"); return; }
    if (!name.trim()) return;
    try {
      await api("restaurants/tables", { method: "POST", body: { name: name.trim(), seats: seats ? Number(seats) : null } });
      setName(""); setSeats(""); tables.reload();
      toast(t("اتضافت الطاولة", "Table added"));
    } catch (e) { err(new Error(friendly(e))); }
  }

  async function openOrder(row: RestTableRow) {
    if (!mayEdit) return;
    try {
      await api("restaurants/orders", { method: "POST", body: { table_id: row.id } });
      tables.reload();
      toast(t("اتفتح طلب على الطاولة — سجّل الأكل من الكاشير", "Order opened — ring the food on the till"));
    } catch (e) { err(new Error(friendly(e))); }
  }

  async function closeOrder(row: RestTableRow) {
    if (!row.open_order_id) return;
    try {
      await api(`restaurants/orders/${row.open_order_id}/close`, { method: "POST" });
      tables.reload();
      toast(t("اتقفل الطلب", "Order closed"));
    } catch (e) { err(new Error(friendly(e))); }
  }

  async function addLine() {
    if (!dish || !ing) return;
    try {
      const lines = [...(recipe.data?.lines ?? []).map((l) => ({ component_variant_id: l.component_variant_id, qty: l.qty })),
        { component_variant_id: Number(ing), qty: Number(qty) || 1 }];
      await api(`restaurants/recipes/${dish}`, { method: "PUT", body: { lines } });
      setIng(""); setQty("1"); recipe.reload();
      toast(t("اتحفظت المكونات", "Recipe saved"));
    } catch (e) { err(new Error(friendly(e))); }
  }

  return (
    <Page title={t("المطاعم — طاولات وطلبات ومكونات", "Restaurants — tables, orders & recipes")}>
      {!loading && !on && (
        <Card>
          <div className="text-[13px] font-bold text-ink">{t("وحدة المطاعم مقفولة.", "The restaurants module is off.")}</div>
          <div className="mt-1 text-[12px] font-bold text-mute">{t("فعّلها من إدارة الوحدات والأنشطة التجارية.", "Turn it on from module management.")}</div>
        </Card>
      )}

      {on && (
        <div className="space-y-3">
          <div className="rounded-2xl border border-line bg-panel p-3" data-rest-add>
            <div className="mb-2 text-[13px] font-black">{t("أضف طاولة", "Add a table")}</div>
            <div className="flex flex-wrap items-end gap-2">
              <input value={name} onChange={(e) => setName(e.target.value)} placeholder={t("اسم/رقم الطاولة", "Table name/no.")} aria-label="table-name" className="w-[160px] rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink" />
              <input value={seats} onChange={(e) => setSeats(e.target.value)} placeholder={t("عدد الكراسي", "Seats")} aria-label="table-seats" className="num w-[110px] rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink" />
              <button data-rest-save onClick={addTable} className="rounded-xl bg-accent px-3 py-1.5 text-[12px] font-black text-accentink">{t("حفظ", "Save")}</button>
            </div>
          </div>

          <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-4" data-rest-tables>
            {(tables.data?.tables ?? []).length === 0 && <div className="text-[12px] font-bold text-mute">{t("مفيش طاولات بعد.", "No tables yet.")}</div>}
            {(tables.data?.tables ?? []).map((tb) => (
              <div key={tb.id} data-rest-table={tb.id} className={cx("rounded-2xl border p-2.5", tb.open_order_id ? "border-accent/60" : "border-line")} style={{ background: tb.open_order_id ? "rgb(var(--lav))" : "rgb(var(--panel))" }}>
                <div className="flex items-center justify-between gap-1">
                  <span className="truncate text-[13px] font-black">{tb.name}</span>
                  <span className="rounded-md px-1.5 py-[1px] text-[10px] font-black" style={{ background: tb.open_order_id ? "rgb(var(--accent))" : "rgb(var(--soft))", color: tb.open_order_id ? "rgb(var(--accentink))" : "rgb(var(--mute))" }}>
                    {tb.open_order_id ? t("مشغولة", "busy") : t("فاضية", "free")}
                  </span>
                </div>
                <div className="num mt-1 text-[10.5px] font-bold text-mute">{tb.seats ? `${num(tb.seats)} ${t("كرسي", "seats")}` : "—"}{tb.total != null ? ` · ${num(tb.total)}` : ""}</div>
                <div className="mt-1.5 flex gap-1">
                  {tb.open_order_id ? (
                    <button onClick={() => closeOrder(tb)} className="rounded-lg border border-line bg-field px-2 py-[2px] text-[10.5px] font-black text-ink">{t("اقفل الطلب", "Close order")}</button>
                  ) : (
                    <button onClick={() => openOrder(tb)} className="rounded-lg bg-accent px-2 py-[2px] text-[10.5px] font-black text-accentink">{t("افتح طلب", "Open order")}</button>
                  )}
                </div>
              </div>
            ))}
          </div>

          <div className="rounded-2xl border border-line bg-panel p-3" data-rest-recipe>
            <div className="mb-2 text-[13px] font-black">{t("مكونات طبق (ريسيبي)", "Dish recipe")}</div>
            <div className="flex flex-wrap items-end gap-2">
              <select value={dish} onChange={(e) => setDish(e.target.value)} aria-label="dish" className="min-w-[200px] rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink">
                <option value="">{t("اختار الطبق", "Pick the dish")}</option>
                {products.slice(0, 400).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
              <select value={ing} onChange={(e) => setIng(e.target.value)} aria-label="ingredient" className="min-w-[220px] rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink">
                <option value="">{t("اختار المكوّن", "Pick the ingredient")}</option>
                {variants.slice(0, 400).map((v) => <option key={v.id} value={v.id}>{v.label}</option>)}
              </select>
              <input value={qty} onChange={(e) => setQty(e.target.value)} aria-label="ing-qty" className="num w-[80px] rounded-xl border border-line bg-field px-2 py-1.5 text-[12px] font-bold text-ink" />
              <button onClick={addLine} className="rounded-xl bg-accent px-3 py-1.5 text-[12px] font-black text-accentink">{t("أضف مكوّن", "Add")}</button>
            </div>
            <div className="mt-2 space-y-1">
              {(recipe.data?.lines ?? []).length === 0 && <div className="text-[11.5px] font-bold text-mute">{t("مفيش مكونات مسجّلة للطبق ده.", "No ingredients for this dish yet.")}</div>}
              {(recipe.data?.lines ?? []).map((l) => (
                <div key={l.id} className="flex items-center justify-between gap-2 rounded-lg bg-panel2 px-2 py-1 text-[11.5px] font-bold">
                  <span className="min-w-0 flex-1 truncate">{l.name}</span>
                  <span className="num shrink-0 font-black">{num(l.qty)}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </Page>
  );
}
