"use client";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { colorName } from "@/lib/colors";
import { dt, latinDigits, n, num } from "@/lib/format";
import { Btn, Empty, Input, Page, Select, Table, Td, useAsync } from "@/components/ui";

const REASONS: [string, string][] = [["تالف", "Damaged"], ["فقد / سرقة", "Lost / stolen"], ["زيادة لقيتها", "Found extra"], ["هدية / عينة", "Gift / sample"], ["تصحيح خطأ", "Fix a mistake"], ["أخرى", "Other"]];
const REASON_EN: Record<string, string> = Object.fromEntries(REASONS);

export default function Adjust() {
  const { t, can, toast, err, warehouseId } = useApp();
  const cat = useAsync<any[]>(() => api("products/overview", { query: { limit: 1500, warehouse_id: warehouseId ?? undefined } }), [warehouseId]);
  const st = useAsync<any[]>(() => (warehouseId ? api("inventory/stock", { query: { warehouse_id: warehouseId } }) : Promise.resolve([])), [warehouseId]);
  const hist = useAsync<any[]>(() => (warehouseId ? api("inventory/moves", { query: { warehouse_id: warehouseId, limit: 60 } }) : Promise.resolve([])), [warehouseId]);
  const [q, setQ] = useState(""); const [vals, setVals] = useState<Record<number, string>>({}); const [reason, setReason] = useState(REASONS[0][0]); const [busy, setBusy] = useState(false);
  /* The reasons come from the list he owns (Settings); the built-in ones are the fallback. */
  const reasons = useAsync<string[]>(() => api("lists/adjust-reasons").then((x: string[]) => (x?.length ? x : REASONS.map((r) => r[0]))).catch(() => REASONS.map((r) => r[0])), []);
  const onHand = (v: any) => { const r = (st.data ?? []).find((x) => x.variant_id === v.variant_id); return r ? n(r.on_hand) : n(v.on_hand); };
  const rows = useMemo(() => {
    const k = q.trim().toLowerCase(); if (k.length < 2) return [];
    const out: any[] = [];
    for (const p of cat.data ?? []) for (const v of p.variants) if ([p.name, p.code ?? "", v.sku, v.barcode ?? "", p.brand_name].join(" ").toLowerCase().includes(k)) out.push({ p, v });
    return out.slice(0, 80);
  }, [cat.data, q]);
  const changed = Object.entries(vals).filter(([, x]) => x !== "" && x !== "-" && n(x) !== 0);
  const canAdj = can("inventory.adjust");
  async function save() {
    if (busy || !warehouseId) return; setBusy(true);
    try {
      for (const [id, x] of changed) await api("inventory/moves", { method: "POST", body: { warehouse_id: warehouseId, variant_id: Number(id), kind: "adjust", qty: n(x), note: "تسوية: " + reason } });
      toast(t(`تم تسوية ${changed.length} صنف`, `Adjusted ${changed.length} items`)); setVals({}); st.reload(); hist.reload(); cat.reload();
    } catch (e) { err(e); st.reload(); hist.reload(); } finally { setBusy(false); }
  }
  const nameOf = (id: number) => { for (const p of cat.data ?? []) { const v = p.variants.find((x: any) => x.variant_id === id); if (v) return `${p.name} ${[v.size_name, v.color_name ? colorName(v.color_name, "ar") : ""].filter(Boolean).join(" ")}`; } return "#" + id; };
  const adjMoves = (hist.data ?? []).filter((h) => h.kind === "adjust").slice(0, 15);
  return (<Page title={t("تسوية مخزن", "Stock adjustment")} sub={t("زوّد أو نقّص كمية صنف وسجّل السبب. اكتب الفرق: 3 للزيادة أو -2 للنقص.", "Add or remove stock with a reason. Type the difference: 3 to add, -2 to remove.")}>
    <div className="mb-3 grid gap-2 sm:grid-cols-[1fr_14rem]">
      <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("ابحث بالاسم أو الباركود أو الكود (حرفين على الأقل) ...", "Search name, barcode or code (2+ letters) ...")} aria-label="search" />
      <Select value={reason} onChange={(e) => setReason(e.target.value)} aria-label="reason">{(reasons.data ?? REASONS.map((r) => r[0])).map((r) => <option key={r} value={r}>{t(r, REASON_EN[r] ?? r)}</option>)}</Select></div>
    {rows.length === 0 ? <Empty>{q.trim().length < 2 ? t("ابحث عن صنف عشان تسوّي كميته", "Search an item to adjust it") : t("مفيش نتائج", "No results")}</Empty> :
      <Table head={[t("الصنف", "Item"), t("المقاس / اللون", "Size / colour"), t("الباركود", "Barcode"), t("الكمية الحالية", "On hand"), t("الفرق (+/-)", "Difference"), t("بعد التسوية", "After")]}>
        {rows.map(({ p, v }) => { const cur = onHand(v); const d = vals[v.variant_id] ?? ""; const after = cur + (d === "" || d === "-" ? 0 : n(d)); return <tr key={v.variant_id} data-adj-row>
          <Td><b>{p.name}</b></Td><Td>{[v.size_name, v.color_name ? colorName(v.color_name, "ar") : ""].filter(Boolean).join(" · ")}</Td><Td><span className="num" dir="ltr">{v.barcode ?? ""}</span></Td><Td><span className="num font-bold">{num(cur)}</span></Td>
          <Td><Input className="!w-24" dir="ltr" inputMode="decimal" aria-label={"diff-" + v.variant_id} value={d} onChange={(e) => setVals((o) => ({ ...o, [v.variant_id]: latinDigits(e.target.value).replace(/[^0-9.\-]/g, "") }))} /></Td>
          <Td><span className={"num font-bold " + (after < 0 ? "text-bad" : d !== "" && n(d) !== 0 ? "text-accent" : "")}>{num(after)}</span></Td></tr>; })}</Table>}
    <div className="mt-3 flex items-center justify-between gap-3"><span className="text-sm text-mute">{changed.length > 0 ? t(`${changed.length} صنف هيتغير. السبب: ${reason}`, `${changed.length} items will change. Reason: ${reason}`) : ""}</span>
      {canAdj ? <Btn data-adj-save disabled={changed.length === 0 || busy} onClick={save}>{t("حفظ التسوية", "Save adjustment")}</Btn> : <span className="text-sm text-bad">{t("مفيش صلاحية تسوية", "No permission to adjust")}</span>}</div>
    <h2 className="mb-2 mt-6 text-lg font-extrabold">{t("آخر التسويات", "Recent adjustments")}</h2>
    {adjMoves.length === 0 ? <Empty>{t("مفيش تسويات لسه", "No adjustments yet")}</Empty> :
      <Table head={[t("التاريخ", "Date"), t("الصنف", "Item"), t("الفرق", "Change"), t("السبب", "Reason")]}>{adjMoves.map((h) => <tr key={h.id} data-adj-hist><Td>{dt(h.created_at)}</Td><Td>{nameOf(h.variant_id)}</Td><Td><span className={"num font-bold " + (n(h.qty) < 0 ? "text-bad" : "text-ok")} dir="ltr">{n(h.qty) > 0 ? "+" : ""}{num(h.qty)}</span></Td><Td>{(h.note ?? "").replace("stocktake #", "جرد #")}</Td></tr>)}</Table>}
  </Page>);
}
