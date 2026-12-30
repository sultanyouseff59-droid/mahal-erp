"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { InvoiceSheet, PrintBar } from "@/components/InvoiceSheet";

export default function PrintDraft() {
  const { t } = useApp();
  const [d, setD] = useState<any>(null); const [co, setCo] = useState("");
  useEffect(() => { try { setD(JSON.parse(localStorage.getItem("mam_draft") || "null")); } catch { setD(null); } api("organization/company").then((c: any) => setCo(c?.name ?? "")).catch(() => {}); }, []);
  if (!d) return <div className="p-8 text-center">...</div>;
  return (<div data-paper style={{ background: "#fff", minHeight: "100vh" }}>
    <InvoiceSheet d={{ title: t("فاتورة مبدئية", "Pre-payment invoice"), company: co, customer: d.customer || undefined, customerPhone: d.customerPhone || undefined, vip: !!d.vip, note: d.note || undefined,
      banner: t("فاتورة مبدئية - لم تُدفع بعد", "PRE-PAYMENT INVOICE - NOT PAID YET"),
      lines: d.lines.map((l: any) => ({ name: l.name, color: l.color, size: l.size, qty: l.qty, price: l.price, total: l.qty * l.price, listPrice: l.listPrice, discAmt: l.discAmt, discPct: l.discPct })),
      discount: d.discount, discountPct: d.discountPct, total: d.total, payments: d.payments ?? [], unpaidNote: t("لم تُحدد طريقة الدفع بعد", "Payment method not chosen yet"),
      footer: t("هذه ليست فاتورة نهائية ولا إيصال دفع.", "This is not a final invoice or a payment receipt.") }} />
    <PrintBar name="draft" /></div>);
}
