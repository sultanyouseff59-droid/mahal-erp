"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { InvoiceSheet, PrintBar, type SheetData } from "@/components/InvoiceSheet";

/* An unsaved purchase invoice on paper. The form writes the sheet it is showing into localStorage
   and opens this page, so the paper always matches the screen even before the invoice is saved —
   the same sheet the saved purchase invoice prints on. */
export default function PrintPurchaseDraft() {
  const { t } = useApp();
  const [d, setD] = useState<SheetData | null>(null);
  useEffect(() => {
    try {
      const raw = localStorage.getItem("mam_purchase_sheet");
      if (raw) setD(JSON.parse(raw) as SheetData);
    } catch { /* nothing to print */ }
    api<any>("organization/company").then((c) => setD((x) => (x ? { ...x, company: c?.name ?? x.company } : x))).catch(() => {});
  }, []);
  if (!d) return <div className="p-8 text-center">{t("مفيش فاتورة جاهزة للطباعة", "Nothing to print")}</div>;
  return (<div data-paper style={{ background: "#fff", minHeight: "100vh" }}>
    <InvoiceSheet d={d} />
    <PrintBar name={d.number ?? "purchase"} /></div>);
}
