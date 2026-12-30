"use client";
import { useState } from "react";
import { api, download, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { colorName } from "@/lib/colors";
import { Btn, Card, Input, Page, Table, Td, Badge, Empty, useAsync } from "@/components/ui";

export default function Orders() {
  const { t, lang, warehouseId, toast, err } = useApp();
  const orders = useAsync<any[]>(() => api("purchases/orders"), []);
  const stock = useAsync<any[]>(() => (warehouseId ? api("inventory/stock", { query: { warehouse_id: warehouseId } }) : Promise.resolve([])), [warehouseId]);
  const [q, setQ] = useState(""); const [qty, setQty] = useState<Record<number, string>>({}); const [supplier, setSupplier] = useState(""); const [note, setNote] = useState("");
  const [rec, setRec] = useState<any>(null); const [cost, setCost] = useState<Record<number, string>>({}); const [rq, setRq] = useState<Record<number, string>>({});
  const s = q.trim().toLowerCase();
  const rows = (stock.data ?? []).filter((r) => !s || r.product_name.toLowerCase().includes(s) || (r.barcode ?? "").includes(s)).slice(0, 60);
  const filled = Object.entries(qty).filter(([, v]) => Number(v) > 0);
  async function create() {
    try { await api("purchases/orders", { method: "POST", body: { warehouse_id: warehouseId, supplier_name: supplier || null, note: note || null, lines: filled.map(([id, v]) => ({ variant_id: Number(id), qty: Number(v) })) } }); toast(t("تم إنشاء أمر الشراء", "Order created")); setQty({}); orders.reload(); } catch (e) { toast(friendly(e), "bad"); }
  }
  async function act(id: number, a: string) { try { await api(`purchases/orders/${id}/${a}`, { method: "POST" }); orders.reload(); } catch (e) { err(e); } }
  async function openRec(o: any) { try { const d = await api(`purchases/orders/${o.id}`); setRec(d); setCost({}); setRq(Object.fromEntries(d.lines.map((l: any) => [l.id, String(Math.max(0, Number(l.qty_ordered) - Number(l.qty_received)))]))); } catch (e) { err(e); } }
  async function receive() {
    const lines = rec.lines.filter((l: any) => Number(rq[l.id]) > 0).map((l: any) => ({ line_id: l.id, qty: Number(rq[l.id]), unit_cost: Number(cost[l.id] || 0) }));
    try { await api(`purchases/orders/${rec.id}/receive`, { method: "POST", body: { lines } }); toast(t("تم الاستلام", "Received")); setRec(null); orders.reload(); stock.reload(); } catch (e) { toast(friendly(e), "bad"); }
  }
  return (
    <Page title={t("أوامر الشراء", "Purchase orders")} sub={t("اطلب من المورد ثم استلم البضاعة لما توصل.", "Order from the supplier, then receive when it arrives.")}
      action={<Btn kind="soft" onClick={() => download("exports/purchase-order-draft.xlsx", "po-draft.xlsx", { warehouse_id: warehouseId ?? undefined }).catch(err)}>{t("مسودة من النواقص (Excel)", "Low-stock draft (Excel)")}</Btn>}>
      {rec ? <Card title={`${t("استلام", "Receive")} ${rec.number}`} action={<Btn kind="ghost" size="sm" onClick={() => setRec(null)}>{t("رجوع", "Back")}</Btn>}>
        <Table head={[t("الصنف", "Item"), t("المطلوب", "Ordered"), t("المستلم", "Received"), t("استلم الآن", "Receive now"), t("سعر الشراء", "Unit cost")]}>{rec.lines.map((l: any) => <tr key={l.id}><Td>{l.sku}</Td><Td className="num">{l.qty_ordered}</Td><Td className="num">{l.qty_received}</Td>
          <Td><Input className="!w-24" inputMode="decimal" value={rq[l.id] ?? ""} onChange={(e) => setRq({ ...rq, [l.id]: e.target.value.replace(/[^0-9.]/g, "") })} /></Td><Td><Input className="!w-28" inputMode="decimal" value={cost[l.id] ?? ""} onChange={(e) => setCost({ ...cost, [l.id]: e.target.value.replace(/[^0-9.]/g, "") })} /></Td></tr>)}</Table>
        <div className="mt-3"><Btn onClick={receive}>{t("تأكيد الاستلام", "Confirm receipt")}</Btn> <span className="text-xs text-mute">{t("الدفع للمورد يتسجل كآجل. سدده من «العملاء والموردين».", "Supplier balance is recorded as due. Pay it from Customers & suppliers.")}</span></div></Card> : <>
        <Card title={t("أمر جديد", "New order")}>
          <div className="mb-3 grid gap-2 sm:grid-cols-3"><Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("ابحث عن صنف...", "Search item...")} /><Input value={supplier} onChange={(e) => setSupplier(e.target.value)} placeholder={t("اسم المورد", "Supplier")} /><Input value={note} onChange={(e) => setNote(e.target.value)} placeholder={t("ملاحظة", "Note")} /></div>
          <div className="max-h-72 overflow-y-auto"><Table head={[t("الصنف", "Item"), t("المقاس", "Size"), t("اللون", "Colour"), t("المتاح", "Stock"), t("اطلب", "Order")]}>{rows.map((r) => <tr key={r.variant_id}><Td>{r.product_name}</Td><Td>{r.size_name ?? "-"}</Td><Td>{colorName(r.color_name, lang) || "-"}</Td><Td className="num">{r.on_hand}</Td><Td><Input className="!w-24" inputMode="decimal" value={qty[r.variant_id] ?? ""} onChange={(e) => setQty({ ...qty, [r.variant_id]: e.target.value.replace(/[^0-9.]/g, "") })} /></Td></tr>)}</Table></div>
          <div className="mt-3"><Btn disabled={!filled.length} onClick={create}>{t(`إنشاء الأمر (${filled.length})`, `Create order (${filled.length})`)}</Btn></div></Card>
        <div className="mt-6">{(orders.data ?? []).length === 0 ? <Empty>{t("لا توجد أوامر", "No orders")}</Empty> : <Table head={["#", t("المورد", "Supplier"), t("الحالة", "Status"), ""]}>{(orders.data ?? []).map((o) => <tr key={o.id}><Td className="num font-bold">{o.number}</Td><Td>{o.supplier_name ?? "-"}</Td><Td><Badge kind={o.status === "received" ? "ok" : o.status === "cancelled" ? "bad" : "warn"}>{o.status}</Badge></Td>
          <Td><div className="flex gap-1">{o.status === "draft" && <Btn size="sm" kind="soft" onClick={() => act(o.id, "mark-ordered")}>{t("تم الطلب", "Mark ordered")}</Btn>}{["draft", "ordered", "partial"].includes(o.status) && <Btn size="sm" onClick={() => openRec(o)}>{t("استلام", "Receive")}</Btn>}{["draft", "ordered"].includes(o.status) && <Btn size="sm" kind="danger" onClick={() => act(o.id, "cancel")}>{t("إلغاء", "Cancel")}</Btn>}</div></Td></tr>)}</Table>}</div></>}
    </Page>);
}
