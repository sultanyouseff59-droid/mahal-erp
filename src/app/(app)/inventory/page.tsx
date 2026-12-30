"use client";
import StyleMatrix from "@/components/StyleMatrix";
import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import InventoryStock from "@/components/InventoryStock";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { colorName } from "@/lib/colors";
import { dt, n, num } from "@/lib/format";
import { Btn, Empty, Input, NoAccessNote, Page, Select, Table, Td, cx, useAsync } from "@/components/ui";

type Mode = "stock" | "count" | "transfer";
export default function Inventory() {
  const { t, lang, warehouseId, warehouses, toast, can } = useApp();
  const sp = useSearchParams();
  const mode: string = sp.get("mode") || "stock";
  // counting has its own screen now: /stocktake. An old link to ?mode=count goes there.
  if (mode === "count") { if (typeof window !== "undefined") location.replace("/stocktake"); return null; }
  // المخزون شغل المخزن والمبيعات مش المحاسبة: من غير inventory.view الشاشة مقفولة برسالة —
  // والحاجز قبل أي return، عشان تاب «الكميات» الافتراضي (InventoryStock) يبقى مقفول كمان.
  if (!can("inventory.view")) {
    return (
      <Page title={t("المخزون", "Inventory")}>
        <NoAccessNote testid="inventory-no-access"
          message={t("مالكش صلاحية على أرقام المخزون — مش صفر، انت مش مسموح لك تشوفها.",
                     "You don't have permission for inventory figures - they are not zero, you are just not allowed to see them.")} />
      </Page>
    );
  }
  // مفيش مخزن متحدد: نقولها بالاسم بدل ما نعرض أصفار.
  if (!warehouseId) {
    return (
      <Page title={t("المخزون", "Inventory")}>
        <NoAccessNote testid="inventory-need-warehouse"
          message={t("اختار المخزن الأول من القائمة فوق — الأرقام مش محسوبة على مخزن دلوقتي، فمش هنعرض صفر.",
                     "Pick a warehouse from the top bar first - the figures are not counted for any warehouse yet, so we will not show zero.")} />
      </Page>
    );
  }
  if (mode === "stock") return <InventoryStock />;
  const [q, setQ] = useState("");
  const [vals, setVals] = useState<Record<number, string>>({});
  const [toWh, setToWh] = useState(""); const [note, setNote] = useState(""); const [busy, setBusy] = useState(false);
  const st = useAsync<any[]>(() => (warehouseId ? api("inventory/stock", { query: { warehouse_id: warehouseId } }) : Promise.resolve([])), [warehouseId]);
  const hist = useAsync<any[]>(() => (warehouseId && mode !== "stock" ? api(mode === "count" ? "inventory/stocktakes" : "inventory/transfers", { query: { warehouse_id: warehouseId, limit: 15 } }) : Promise.resolve([])), [warehouseId, mode]);
  const s = q.trim().toLowerCase();
  const toks = s.split(/\s+/).filter(Boolean);
  const rows = (st.data ?? []).filter((r) => { const h = `${r.product_name} ${r.product_code ?? ""} ${r.sku} ${r.barcode ?? ""} ${r.size_name ?? ""} ${colorName(r.color_name, lang)}`.toLowerCase(); return toks.every((k) => h.includes(k)); }).slice(0, 500);
  const [styles, setStyles] = useState<any[]>([]);
  useEffect(() => { const k = q.trim(); if (k.length < 2 || mode !== "stock") { setStyles([]); return; } const id = setTimeout(() => api<any[]>("products/overview", { query: { q: k, limit: 4 } }).then(setStyles).catch(() => {}), 250); return () => clearTimeout(id); }, [q, mode]);
  const whQty = (v: any) => n((st.data ?? []).find((r) => r.variant_id === v.variant_id)?.on_hand ?? 0);
  const filled = Object.entries(vals).filter(([, v]) => v !== "" && !isNaN(Number(v)));
  const whName = (id: number) => warehouses.find((w) => w.id === id)?.name ?? String(id);
  function scanEnter(code: string) { const r = (st.data ?? []).find((x) => x.barcode === code); if (r) { setVals((v) => ({ ...v, [r.variant_id]: String(Number(v[r.variant_id] || 0) + (mode === "count" ? 0 : 1)) })); setQ(""); } }
  async function submit() {
    if (!warehouseId || filled.length === 0) return;
    setBusy(true);
    try {
      if (mode === "count") await api("inventory/stocktakes", { method: "POST", body: { warehouse_id: warehouseId, note: note || null, lines: filled.map(([id, v]) => ({ variant_id: Number(id), counted_qty: v })) } });
      else {
        if (!toWh) { toast(t("اختر المخزن المنقول إليه", "Pick the destination warehouse"), "bad"); setBusy(false); return; }
        await api("inventory/transfers", { method: "POST", body: { from_warehouse_id: warehouseId, to_warehouse_id: Number(toWh), note: note || null, lines: filled.map(([id, v]) => ({ variant_id: Number(id), qty: v })) } });
        toast(t("التحويل اتسجل والبضاعة في الطريق. الفرع يعمل «استلام» لما توصل.", "Transfer recorded, the goods are on the way. The branch presses Receive when they arrive."));
      }
      if (mode === "count") toast(t("تم الحفظ", "Saved")); setVals({}); setNote(""); st.reload(); hist.reload();
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }
  /** The receiving side confirms a transfer: only then do the units enter its warehouse. */
  async function trAct(id: number, action: "receive" | "cancel") {
    setBusy(true);
    try {
      await api(`inventory/transfers/${id}/${action}`, { method: "POST", body: {} });
      toast(action === "receive" ? t("تم استلام التحويل ودخل المخزن", "Transfer received into the warehouse") : t("التحويل اتلغى ورجعت الكميات للمخزن المرسل", "Transfer cancelled, units went back to the sender"));
      st.reload(); hist.reload();
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }
  const tab = (m: Mode, a: string, e: string) => <a href={`/inventory?mode=${m}`} className={cx("rounded-xl px-4 py-2 text-sm font-bold", mode === m ? "bg-accent text-accentink" : "bg-panel2 text-ink")}>{t(a, e)}</a>;
  return (
    <Page title={t("المخزون", "Inventory")} sub={t("الكميات في المخزن المختار (من القائمة أعلى الشاشة).", "Quantities in the selected warehouse (top bar).")}>
      <div className="mb-4 flex flex-wrap gap-2">{tab("stock", "الكميات", "Stock")}{tab("transfer", "تحويل بين المخازن", "Transfer")}</div>
      {mode === "transfer" && <div className="mb-3 grid gap-2 sm:grid-cols-2">
        <Select value={toWh} onChange={(e) => setToWh(e.target.value)}><option value="">{t("انقل إلى مخزن...", "Move to warehouse...")}</option>{warehouses.filter((w) => w.id !== warehouseId).map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}</Select>
        <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder={t("ملاحظة (اختياري)", "Note (optional)")} /></div>}
      {mode === "count" && <div className="mb-3"><Input value={note} onChange={(e) => setNote(e.target.value)} placeholder={t("ملاحظة (اختياري)", "Note (optional)")} /></div>}
      <div className="mb-4"><Input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") scanEnter(q.trim()); }} placeholder={t("ابحث أو امسح الباركود...", "Search or scan barcode...")} /></div>
      {mode === "stock" && styles.filter((p) => p.variants.length > 0).slice(0, 3).map((p) => <div key={p.product_id} className="mb-3 space-y-2 rounded-2xl border border-line bg-panel p-3"><div className="font-black">{p.name} <span className="num rounded-full bg-accent/15 px-2 py-0.5 text-xs text-accent">{p.code}</span> <span className="text-xs font-normal text-mute">{t("كمية المخزن المختار", "selected warehouse")}</span></div><StyleMatrix variants={p.variants} stockOf={whQty} /></div>)}
      {rows.length === 0 ? <Empty>{t("لا توجد بيانات", "No data")}</Empty> :
        <Table head={[t("الصنف", "Item"), t("المقاس", "Size"), t("اللون", "Colour"), t("الباركود", "Barcode"), t("الكمية", "Qty"), ...(mode === "stock" ? [] : [mode === "count" ? t("الكمية المعدودة", "Counted") : t("كمية النقل", "Move qty")]), ...(mode === "count" ? [t("الفرق", "Difference")] : [])]}>
          {rows.map((r) => <tr key={r.variant_id}><Td className="font-bold">{r.product_name}</Td><Td>{r.size_name ?? "-"}</Td><Td>{colorName(r.color_name, lang) || "-"}</Td><Td><span className="num text-xs text-mute">{r.barcode}</span></Td>
            <Td><span className={cx("num font-bold", n(r.on_hand) <= 0 && "text-bad")}>{num(r.on_hand)}</span></Td>
            {mode !== "stock" && <Td><input inputMode="decimal" className="num w-24 rounded-lg border border-line bg-bg px-2 py-1.5 text-center" value={vals[r.variant_id] ?? ""} onChange={(e) => setVals({ ...vals, [r.variant_id]: e.target.value.replace(/[^0-9.]/g, "") })} /></Td>}
            {mode === "count" && <Td>{(vals[r.variant_id] ?? "") === "" ? "" : (() => { const d = n(vals[r.variant_id]) - n(r.on_hand); return <span className={cx("num font-bold", d < 0 ? "text-bad" : d > 0 ? "text-ok" : "text-mute")}>{d > 0 ? "+" : ""}{num(d)}</span>; })()}</Td>}</tr>)}</Table>}
      {mode === "count" && filled.length > 0 && (() => { const diffs = (st.data ?? []).filter((r) => (vals[r.variant_id] ?? "") !== "").map((r) => n(vals[r.variant_id]) - n(r.on_hand)); const sh = diffs.filter((d) => d < 0).reduce((a, b) => a + b, 0), ov = diffs.filter((d) => d > 0).reduce((a, b) => a + b, 0); return <div className="mt-4 rounded-xl bg-panel2 p-3 text-sm">{t(`ملخص الجرد: ${filled.length} صنف، عجز ${num(sh)}، زيادة +${num(ov)}، مطابق ${diffs.filter((d) => d === 0).length}`, `Count summary: ${filled.length} items, shortage ${num(sh)}, surplus +${num(ov)}, matching ${diffs.filter((d) => d === 0).length}`)}</div>; })()}
      {mode !== "stock" && <div className="mt-4 flex items-center gap-3"><Btn disabled={busy || filled.length === 0} onClick={() => { if (mode === "count" && !confirm(t("الجرد هيضبط الكميات على الأعداد اللي كتبتها. تأكيد؟", "This sets stock to the counted numbers. Confirm?"))) return; submit(); }}>{mode === "count" ? t(`حفظ الجرد (${filled.length})`, `Save count (${filled.length})`) : t(`نفّذ التحويل (${filled.length})`, `Transfer (${filled.length})`)}</Btn>
        <span className="text-xs text-mute">{mode === "count" ? t("الأصناف الفاضية لا تتغير. الجرد يضبط الكمية على العدد اللي كتبته.", "Blank items are untouched. Saving sets stock to the counted number.") : t("الأصناف الفاضية لا تُنقل.", "Blank items are not moved.")}</span></div>}
      {mode !== "stock" && (hist.data ?? []).length > 0 && <div className="mt-8"><h3 className="mb-2 font-bold">{t("آخر العمليات", "Recent")}</h3>
        <Table head={["#", t("التاريخ", "Date"), mode === "transfer" ? t("من / إلى", "From / to") : t("المخزن", "Warehouse"), t("ملاحظة", "Note"), ...(mode === "transfer" ? [t("الحالة", "Status"), ""] : [])]}>
          {(hist.data ?? []).map((h) => <tr key={h.id}><Td><span className="num">{h.id}</span></Td><Td>{dt(h.created_at)}</Td><Td>{mode === "transfer" ? `${whName(h.from_warehouse_id)} ← ${whName(h.to_warehouse_id)}` : whName(h.warehouse_id)}</Td><Td>{h.note ?? ""}</Td>
            {mode === "transfer" && <Td>{h.status === "received" ? <span className="font-bold text-ok">{t("تم الاستلام", "Received")}</span> : h.status === "cancelled" ? <span className="text-mute">{t("ملغي", "Cancelled")}</span> : <span className="font-bold text-warn">{t("في الطريق", "On the way")}</span>}</Td>}
            {mode === "transfer" && <Td>{h.status === "in_transit" ? <div className="flex gap-1"><Btn size="sm" kind="soft" disabled={busy} onClick={() => trAct(h.id, "receive")}>{t("استلام", "Receive")}</Btn><Btn size="sm" kind="ghost" disabled={busy} onClick={() => trAct(h.id, "cancel")}>{t("إلغاء", "Cancel")}</Btn></div> : null}</Td>}
          </tr>)}</Table></div>}
    </Page>);
}
