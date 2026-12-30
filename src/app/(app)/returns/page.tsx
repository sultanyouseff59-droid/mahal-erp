"use client";
import { WalletPick, useWallets, walletOf } from "@/components/WalletPick";
import { WithIcon } from "@/components/PayIcon";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { dt, money, n, num } from "@/lib/format";
import { Badge, Btn, Card, Empty, Input, Page, Select, Table, Td, useAsync } from "@/components/ui";

export default function Returns() {
  const { t, toast, warehouseId } = useApp();
  const [kind, setKind] = useState<"sales" | "purchases">("sales");
  const [q, setQ] = useState(""); const [sel, setSel] = useState<any>(null);
  const [qty, setQty] = useState<Record<number, string>>({}); const [method, setMethod] = useState(""); const [wsel, setWsel] = useState(""); const wl = useWallets(); const [busy, setBusy] = useState(false);
  const list = useAsync<any[]>(() => api(`${kind}/invoices`, { query: { limit: 60, warehouse_id: warehouseId ?? undefined } }), [kind, warehouseId]);
  const methods = useAsync<any[]>(() => api("payment-methods"), []);
  const stock = useAsync<any[]>(() => { const w = sel?.warehouse_id ?? warehouseId; return w ? api("inventory/stock", { query: { warehouse_id: w } }) : Promise.resolve([]); }, [sel?.warehouse_id, warehouseId]);
  const vname = (id: number) => { const r = (stock.data ?? []).find((x) => x.variant_id === id); return r ? [r.product_name, r.size_name, r.color_name].filter(Boolean).join(" / ") : `#${id}`; };
  const prev = useAsync<any[]>(() => (sel ? api(`${kind}/invoices/${sel.id}/returns`) : Promise.resolve([])), [sel?.id, kind]);
  const rows = (list.data ?? []).filter((i) => !q.trim() || String(i.number).toLowerCase().includes(q.trim().toLowerCase()) || (i.customer_name ?? i.supplier_name ?? "").toLowerCase().includes(q.trim().toLowerCase()));
  const lines = Object.entries(qty).filter(([, v]) => Number(v) > 0);
  async function open(i: any) { try { setSel(await api(`${kind}/invoices/${i.id}`)); } catch { setSel(i); } setQty({}); }
  async function submit() {
    setBusy(true);
    try {
      await api(`${kind}/invoices/${sel.id}/returns`, { method: "POST", body: { method_code: method || null, ...(method ? walletOf(method, wsel, wl.defId) : {}), lines: lines.map(([id, v]) => ({ invoice_line_id: Number(id), qty: v })) } });
      toast(t("تم تسجيل المرتجع", "Return saved")); setQty({}); prev.reload(); list.reload();
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }
  const k = (a: "sales" | "purchases", l: string) => <Btn kind={kind === a ? "primary" : "soft"} onClick={() => { setKind(a); setSel(null); }}>{l}</Btn>;
  return (
    <Page title={t("المرتجعات", "Returns")} sub={t("اختر الفاتورة ثم الكمية المرتجعة من كل صنف.", "Pick the invoice, then the quantity returned per item.")}>
      <div className="mb-4 flex gap-2">{k("sales", t("مرتجع مبيعات", "Sales return"))}{k("purchases", t("مرتجع مشتريات", "Purchase return"))}</div>
      {!sel ? <>
        <div className="mb-3"><Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("رقم الفاتورة أو الاسم...", "Invoice number or name...")} /></div>
        {rows.length === 0 ? <Empty>{t("لا توجد فواتير", "No invoices")}</Empty> :
          <Table head={[t("الفاتورة", "Invoice"), t("التاريخ", "Date"), t("الاسم", "Name"), t("الإجمالي", "Total"), ""]}>
            {rows.map((i) => <tr key={i.id}><Td><span className="num font-bold">{i.number}</span></Td><Td>{dt(i.created_at)}</Td><Td>{i.customer_name ?? i.supplier_name ?? "-"}</Td><Td><span className="num">{i.total != null ? money(i.total) : "-"}</span></Td><Td><Btn size="sm" kind="soft" onClick={() => open(i)}>{t("إرجاع", "Return")}</Btn></Td></tr>)}</Table>}
      </> : <Card title={<span>{t("فاتورة", "Invoice")} <span className="num">{sel.number}</span></span>} action={<Btn kind="ghost" size="sm" onClick={() => setSel(null)}>{t("رجوع", "Back")}</Btn>}>
        {(sel.lines ?? []).length === 0 ? <Empty>{t("لا توجد تفاصيل متاحة لهذه الفاتورة", "No line details available")}</Empty> :
          <Table head={[t("الصنف", "Item"), t("الكمية", "Qty"), t("السعر", "Price"), t("كمية المرتجع", "Return qty")]}>
            {sel.lines.map((l: any) => <tr key={l.id}><Td>{vname(l.variant_id)}</Td><Td><span className="num">{num(l.qty)}</span></Td><Td><span className="num">{money(l.unit_price ?? l.unit_cost ?? 0)}</span></Td>
              <Td><input inputMode="decimal" className="num w-24 rounded-lg border border-line bg-bg px-2 py-1.5 text-center" value={qty[l.id] ?? ""} onChange={(e) => setQty({ ...qty, [l.id]: e.target.value.replace(/[^0-9.]/g, "") })} /></Td></tr>)}</Table>}
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <WithIcon code={method}><Select className="max-w-xs" value={method} onChange={(e) => setMethod(e.target.value)}><option value="">{t("رد المبلغ: تلقائي", "Refund: automatic")}</option>{(methods.data ?? []).map((m) => <option key={m.code} value={m.code}>{m.name_ar}</option>)}</Select></WithIcon>
          {method === "vodafone_cash" && <WalletPick list={wl.list} defId={wl.defId} value={wsel} onChange={setWsel} className="w-52" />}
          <Btn disabled={busy || lines.length === 0} onClick={submit}>{t("سجّل المرتجع", "Save return")}</Btn></div>
        {(prev.data ?? []).length > 0 && <div className="mt-6"><h3 className="mb-2 font-bold">{t("مرتجعات سابقة", "Previous returns")}</h3>
          {(prev.data ?? []).map((r: any) => <div key={r.id} className="flex gap-3 border-b border-line py-1.5 text-sm"><span className="num font-bold">{r.number}</span><span>{dt(r.created_at)}</span><Badge kind="warn">{money(r.total)}</Badge></div>)}</div>}
      </Card>}
    </Page>);
}
