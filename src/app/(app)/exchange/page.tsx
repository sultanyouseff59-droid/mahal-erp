"use client";
import { WalletPick, useWallets, walletOf } from "@/components/WalletPick";
import { WithIcon } from "@/components/PayIcon";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { colorName } from "@/lib/colors";
import { dt, money, n, num } from "@/lib/format";
import { Btn, Card, Empty, Input, Page, Select, Table, Td, useAsync } from "@/components/ui";

export default function Exchange() {
  const { t, lang, warehouseId, toast } = useApp();
  const list = useAsync<any[]>(() => (warehouseId ? api("sales/invoices", { query: { limit: 60, warehouse_id: warehouseId } }) : Promise.resolve([])), [warehouseId]);
  const stock = useAsync<any[]>(() => (warehouseId ? api("inventory/stock", { query: { warehouse_id: warehouseId } }) : Promise.resolve([])), [warehouseId]);
  const catalog = useAsync<any[]>(() => (warehouseId ? api("sales/catalog", { query: { warehouse_id: warehouseId } }) : Promise.resolve([])), [warehouseId]);
  const methods = useAsync<any[]>(() => api("payment-methods"), []);
  const [q, setQ] = useState(""); const [sel, setSel] = useState<any>(null); const [back, setBack] = useState<Record<number, string>>({});
  const [nq, setNq] = useState(""); const [items, setItems] = useState<{ v: any; name: string; qty: number; price: string }[]>([]);
  const [refundM, setRefundM] = useState("cash"); const [payM, setPayM] = useState("cash"); const [wR, setWR] = useState(""); const [wP, setWP] = useState(""); const wl = useWallets(); const [busy, setBusy] = useState(false); const [done, setDone] = useState<any>(null);
  const vname = (id: number) => { const r = (stock.data ?? []).find((x) => x.variant_id === id); if (r) return [r.product_name, r.size_name, r.color_name && colorName(r.color_name, lang)].filter(Boolean).join(" / "); for (const p of catalog.data ?? []) { const v = p.variants.find((x: any) => x.variant_id === id); if (v) return [p.name, v.size_name, v.color_name && colorName(v.color_name, lang)].filter(Boolean).join(" / "); } return `#${id}`; };
  const price = (l: any) => n(l.unit_price);
  const refund = sel ? (sel.lines ?? []).reduce((s: number, l: any) => s + n(back[l.id]) * price(l), 0) : 0;
  const newTotal = items.reduce((s, i) => s + i.qty * n(i.price), 0);
  const flat = (catalog.data ?? []).flatMap((p: any) => p.variants.map((v: any) => ({ v, name: p.name }))).filter((x: any) => { const s = nq.trim().toLowerCase(); return !s || x.name.toLowerCase().includes(s) || (x.v.barcode ?? "").includes(s); }).slice(0, 40);
  const rows = (list.data ?? []).filter((i) => !q.trim() || String(i.number).toLowerCase().includes(q.trim().toLowerCase()) || (i.customer_name ?? "").toLowerCase().includes(q.trim().toLowerCase()));
  const lines = sel ? (sel.lines ?? []).filter((l: any) => n(back[l.id]) > 0) : [];
  async function open(i: any) { try { setSel(await api(`sales/invoices/${i.id}`)); } catch (e) { toast(friendly(e), "bad"); } setBack({}); setItems([]); setDone(null); }
  function add(x: any) { setItems((is) => { const k = is.findIndex((i) => i.v.variant_id === x.v.variant_id); if (k >= 0) { const c = [...is]; c[k] = { ...c[k], qty: c[k].qty + 1 }; return c; } return [...is, { v: x.v, name: x.name, qty: 1, price: String(n(x.v.retail_price)) }]; }); }
  async function submit() {
    if (!confirm(t("تأكيد الاستبدال؟ هيتسجل مرتجع وبيع جديد مع بعض.", "Confirm exchange? A return and a new sale will be recorded together."))) return;
    setBusy(true);
    try {
      const r = await api("sales/exchange", { method: "POST", body: { invoice_id: sel.id,
        returned: { lines: lines.map((l: any) => ({ invoice_line_id: l.id, qty: back[l.id] })), method_code: refundM, ...walletOf(refundM, wR, wl.defId), note: "exchange" },
        new_sale: { warehouse_id: warehouseId, customer_id: sel.customer_id ?? null, customer_name: sel.customer_name ?? null, discount: "0", note: "exchange",
          payments: [{ method_code: payM, amount: newTotal.toFixed(2), ...walletOf(payM, wP, wl.defId) }], lines: items.map((i) => ({ variant_id: i.v.variant_id, qty: i.qty, unit_price: n(i.price).toFixed(2) })) } } });
      setDone(r); toast(t("تم الاستبدال", "Exchange saved")); stock.reload(); catalog.reload();
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }
  return (
    <Page title={t("استبدال", "Exchange")} sub={t("رجّع صنف من فاتورة قديمة وخد صنف جديد في نفس الخطوة.", "Take back an item from an old invoice and sell a new one in one step.")}>
      {done ? <Card title={t("تم", "Done")}><div className="space-y-2 text-center"><div className="text-4xl">✓</div><div className="font-bold">{t("فاتورة جديدة", "New invoice")} {done.invoice?.number}</div><div className="flex justify-center gap-2"><Btn onClick={() => window.open(`/print/sales/${done.invoice.id}`, "_blank")}>{t("طباعة الفاتورة الجديدة", "Print new invoice")}</Btn><Btn kind="ghost" onClick={() => { setDone(null); setSel(null); list.reload(); }}>{t("استبدال جديد", "New exchange")}</Btn></div></div></Card>
        : !sel ? <>
          <div className="mb-3"><Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("رقم الفاتورة أو اسم العميل...", "Invoice number or customer...")} /></div>
          {rows.length === 0 ? <Empty>{t("لا توجد فواتير", "No invoices")}</Empty> : <Table head={[t("الفاتورة", "Invoice"), t("التاريخ", "Date"), t("العميل", "Customer"), t("الإجمالي", "Total"), ""]}>{rows.map((i) => <tr key={i.id}><Td className="num font-bold">{i.number}</Td><Td>{dt(i.created_at)}</Td><Td>{i.customer_name ?? "-"}</Td><Td className="num">{money(i.total)}</Td><Td><Btn size="sm" kind="soft" onClick={() => open(i)}>{t("استبدال", "Exchange")}</Btn></Td></tr>)}</Table>}
        </> : <div className="space-y-4">
          <Card title={<span>{t("1) الأصناف المرتجعة من", "1) Items coming back from")} <span className="num">{sel.number}</span></span>} action={<Btn size="sm" kind="ghost" onClick={() => setSel(null)}>{t("رجوع", "Back")}</Btn>}>
            <Table head={[t("الصنف", "Item"), t("الكمية", "Qty"), t("السعر", "Price"), t("المرتجع", "Return")]}>{(sel.lines ?? []).map((l: any) => <tr key={l.id}><Td>{vname(l.variant_id)}</Td><Td className="num">{num(l.qty)}</Td><Td className="num">{money(l.unit_price)}</Td><Td><Input className="w-24" inputMode="decimal" value={back[l.id] ?? ""} onChange={(e) => setBack({ ...back, [l.id]: e.target.value.replace(/[^0-9.]/g, "") })} /></Td></tr>)}</Table>
            <div className="mt-2 text-sm">{t("قيمة المرتجع: ", "Refund value: ")}<b className="num">{money(refund)}</b></div></Card>
          <Card title={t("2) الأصناف الجديدة", "2) New items")}>
            <Input className="mb-2" value={nq} onChange={(e) => setNq(e.target.value)} placeholder={t("ابحث أو امسح باركود...", "Search or scan...")} />
            <div className="max-h-56 overflow-y-auto rounded-xl border border-line">{flat.map((x: any) => <button key={x.v.variant_id} disabled={n(x.v.on_hand) <= 0} onClick={() => add(x)} className="flex w-full items-center gap-3 border-b border-line px-3 py-2 text-start text-sm last:border-b-0 hover:bg-panel2 disabled:opacity-40"><span className="flex-1">{x.name} <span className="text-mute">{[x.v.size_name, x.v.color_name && colorName(x.v.color_name, lang)].filter(Boolean).join(" · ")}</span></span><span className="num font-bold text-accent">{num(x.v.retail_price)}</span><span className="num text-xs text-mute">{num(x.v.on_hand)}</span><span className="grid h-6 w-6 place-items-center rounded bg-accent font-black text-accentink">+</span></button>)}</div>
            {items.length > 0 && <Table head={[t("الصنف", "Item"), t("الكمية", "Qty"), t("السعر", "Price"), ""]}>{items.map((i, k) => <tr key={i.v.variant_id}><Td>{i.name} {[i.v.size_name, i.v.color_name && colorName(i.v.color_name, lang)].filter(Boolean).join(" ")}</Td><Td className="num">{i.qty}</Td><Td><Input className="w-24" inputMode="decimal" value={i.price} onChange={(e) => setItems(items.map((x, j) => j === k ? { ...x, price: e.target.value.replace(/[^0-9.]/g, "") } : x))} /></Td><Td><button className="text-bad" onClick={() => setItems(items.filter((_, j) => j !== k))}>×</button></Td></tr>)}</Table>}</Card>
          <Card title={t("3) الحساب", "3) Settlement")}>
            <div className="mb-3 grid gap-2 sm:grid-cols-2"><label className="text-sm">{t("رد قيمة المرتجع بـ", "Refund by")}<WithIcon code={refundM}><Select value={refundM} onChange={(e) => setRefundM(e.target.value)}>{(methods.data ?? []).map((m) => <option key={m.code} value={m.code}>{m.name_ar}</option>)}</Select></WithIcon>{refundM === "vodafone_cash" && <WalletPick list={wl.list} defId={wl.defId} value={wR} onChange={setWR} className="mt-1 w-full" />}</label>
              <label className="text-sm">{t("دفع الصنف الجديد بـ", "New items paid by")}<WithIcon code={payM}><Select value={payM} onChange={(e) => setPayM(e.target.value)}>{(methods.data ?? []).map((m) => <option key={m.code} value={m.code}>{m.name_ar}</option>)}</Select></WithIcon>{payM === "vodafone_cash" && <WalletPick list={wl.list} defId={wl.defId} value={wP} onChange={setWP} className="mt-1 w-full" />}</label></div>
            <div className="rounded-xl bg-panel2 p-3 text-sm">{t(`مرتجع ${money(refund)} · جديد ${money(newTotal)} · `, `Return ${money(refund)} · new ${money(newTotal)} · `)}<b className={newTotal - refund > 0 ? "text-accent" : "text-ok"}>{newTotal - refund >= 0 ? t(`العميل يدفع فرق ${money(newTotal - refund)}`, `Customer pays the difference ${money(newTotal - refund)}`) : t(`العميل يستلم فرق ${money(refund - newTotal)}`, `Customer gets back ${money(refund - newTotal)}`)}</b></div>
            <p className="mt-2 text-xs text-mute">{t("بيتسجل مرتجع بقيمته وبيع جديد بقيمته كاملة (حركة الفلوس في الاتجاهين، والصافي هو الفرق).", "Recorded as a return plus a full new sale (money moves both ways; the net is the difference).")}</p>
            <div className="mt-3">
              <Btn disabled={busy || lines.length === 0 || items.length === 0} onClick={submit}>{t("تنفيذ الاستبدال", "Do the exchange")}</Btn>
              {/* الزر كان بيبان ساكت لما مفيش كمية مرتجعة أو أصناف جديدة — بنقول السبب */}
              {!busy && lines.length === 0 && (
                <div data-exchange-hint className="mt-2 text-[12px] font-bold text-mute">
                  {t("اختار الكمية الأول: حدد الكمية المرتجعة من الفاتورة القديمة.", "Pick the quantity first: set the returned quantity from the old invoice.")}
                </div>
              )}
              {!busy && lines.length > 0 && items.length === 0 && (
                <div data-exchange-hint className="mt-2 text-[12px] font-bold text-mute">
                  {t("ضيف الأصناف الجديدة اللي هتخرج للعميل.", "Add the new items the customer takes.")}
                </div>
              )}
            </div></Card>
        </div>}
    </Page>);
}
