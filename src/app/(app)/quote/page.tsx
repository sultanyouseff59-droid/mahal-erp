"use client";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { colorName } from "@/lib/colors";
import { latinDigits, money, n, num } from "@/lib/format";
import { PrintDoc } from "@/components/PrintDoc";
import { Btn, Empty, Input, Page, Table, Td, useAsync } from "@/components/ui";

export default function Quote() {
  const { t, company, warehouseId } = useApp();
  const cat = useAsync<any[]>(() => api("products/overview", { query: { limit: 1500, warehouse_id: warehouseId ?? undefined } }), [warehouseId]);
  const [q, setQ] = useState(""); const [qty, setQty] = useState<Record<number, string>>({}); const [who, setWho] = useState(""); const [doc, setDoc] = useState<"" | "quote" | "list">("");
  const rows = useMemo(() => {
    const k = q.trim().toLowerCase(); const out: any[] = [];
    for (const p of cat.data ?? []) for (const v of p.variants) if (!k || [p.name, p.code ?? "", v.sku, v.barcode ?? "", p.brand_name].join(" ").toLowerCase().includes(k)) out.push({ p, v });
    return out.slice(0, 200);
  }, [cat.data, q]);
  const picked = useMemo(() => { const out: { p: any; v: any; n: number }[] = []; for (const p of cat.data ?? []) for (const v of p.variants) { const c = parseInt(latinDigits(qty[v.variant_id] ?? ""), 10); if (c > 0) out.push({ p, v, n: c }); } return out; }, [cat.data, qty]);
  const total = picked.reduce((a, x) => a + x.n * n(x.v.retail_price), 0);
  const lbl = (v: any) => [v.size_name, v.color_name ? colorName(v.color_name, "ar") : ""].filter(Boolean).join(" · ");
  const print = (k: "quote" | "list") => { setDoc(k); setTimeout(() => window.print(), 150); };
  const today = new Date().toLocaleDateString("en-GB");
  const th = { border: "1px solid #000", padding: "1.5mm 2mm", background: "#eee", textAlign: "center" as const }, td = { border: "1px solid #000", padding: "1.5mm 2mm", textAlign: "center" as const };
  return (<Page title={t("عرض أسعار", "Price list & quotation")} sub={t("شوف سعر أي صنف، أو اكتب كميات واطبع عرض سعر للعميل. مفيش أي تأثير على المخزن أو الحسابات.", "Look up any price, or enter quantities and print a quotation. No effect on stock or accounts.")}
    action={<div className="flex gap-2"><Btn kind="ghost" data-print-list onClick={() => print("list")} disabled={rows.length === 0}>{t("طباعة قائمة الأسعار", "Print price list")}</Btn><Btn data-print-quote onClick={() => print("quote")} disabled={picked.length === 0}>{t("طباعة عرض سعر", "Print quotation")}</Btn></div>}>
    <div className="mb-3 grid gap-2 sm:grid-cols-[1fr_16rem]"><Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("ابحث بالاسم أو الباركود أو الكود ...", "Search name, barcode or code ...")} aria-label="search" />
      <Input value={who} onChange={(e) => setWho(e.target.value)} placeholder={t("اسم العميل (للعرض)", "Customer name (for the quotation)")} aria-label="customer" /></div>
    {rows.length === 0 ? <Empty>{t("مفيش أصناف", "No items")}</Empty> :
      <Table head={[t("الصنف", "Item"), t("المقاس / اللون", "Size / colour"), t("الباركود", "Barcode"), t("السعر", "Price"), t("المتاح", "In stock"), t("الكمية للعرض", "Quote qty")]}>
        {rows.map(({ p, v }) => <tr key={v.variant_id} data-price-row><Td><b>{p.name}</b></Td><Td>{lbl(v)}</Td><Td><span className="num" dir="ltr">{v.barcode ?? ""}</span></Td><Td><span className="num font-extrabold">{money(v.retail_price)}</span></Td><Td><span className={"num " + (n(v.on_hand) <= 0 ? "text-bad" : "")}>{num(v.on_hand)}</span></Td>
          <Td><Input className="!w-20" dir="ltr" inputMode="numeric" aria-label={"q-" + v.variant_id} value={qty[v.variant_id] ?? ""} onChange={(e) => setQty((o) => ({ ...o, [v.variant_id]: latinDigits(e.target.value).replace(/\D/g, "") }))} /></Td></tr>)}</Table>}
    {picked.length > 0 && <div data-quote-total className="mt-3 rounded-2xl border border-line bg-panel p-4 text-lg font-extrabold">{t(`إجمالي عرض السعر (${picked.length} صنف)`, `Quotation total (${picked.length} items)`)}: <span className="num">{money(total)}</span></div>}
    <PrintDoc size="A4"><div data-quote-doc style={{ padding: "4mm", fontSize: "11pt" }}>
      <div style={{ textAlign: "center", fontWeight: 900, fontSize: "20pt" }}>{company?.name ?? ""}</div>
      <div style={{ textAlign: "center", fontWeight: 800, fontSize: "15pt", margin: "2mm 0 4mm" }}>{doc === "list" ? t("قائمة الأسعار", "Price list") : t("عرض أسعار", "Price quotation")}</div>
      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "3mm" }}><span>{t("التاريخ", "Date")}: <b dir="ltr">{today}</b></span>{doc === "quote" && <span>{t("السيد / السادة", "To")}: <b>{who || "........"}</b></span>}</div>
      <table style={{ width: "100%", borderCollapse: "collapse" }}><thead><tr><th style={th}>#</th><th style={th}>{t("الصنف", "Item")}</th><th style={th}>{t("المقاس / اللون", "Size / colour")}</th>{doc === "quote" && <th style={th}>{t("الكمية", "Qty")}</th>}<th style={th}>{t("السعر", "Price")}</th>{doc === "quote" && <th style={th}>{t("الإجمالي", "Total")}</th>}</tr></thead>
        <tbody>{(doc === "quote" ? picked : rows.map((r) => ({ ...r, n: 1 }))).map((x, i) => <tr key={x.v.variant_id}><td style={td}>{i + 1}</td><td style={{ ...td, textAlign: "start" }}>{x.p.name}</td><td style={td}>{lbl(x.v)}</td>{doc === "quote" && <td style={td}>{x.n}</td>}<td style={td}>{money(x.v.retail_price)}</td>{doc === "quote" && <td style={td}>{money(x.n * n(x.v.retail_price))}</td>}</tr>)}</tbody></table>
      {doc === "quote" && <div style={{ marginTop: "4mm", textAlign: "end", fontWeight: 900, fontSize: "14pt" }}>{t("الإجمالي", "Total")}: {money(total)}</div>}
      <div style={{ marginTop: "6mm", fontSize: "9pt", color: "#444" }}>{doc === "quote" ? t("هذا عرض أسعار وليس فاتورة. الأسعار قابلة للتغيير حسب توفر الأصناف.", "This is a quotation, not an invoice. Prices may change with availability.") : t("الأسعار قابلة للتغيير.", "Prices may change.")}</div></div></PrintDoc>
  </Page>);
}
