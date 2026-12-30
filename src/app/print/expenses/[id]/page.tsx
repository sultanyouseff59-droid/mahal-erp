"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { useAsync } from "@/components/ui";
import { PrintBar } from "@/components/InvoiceSheet";
import { day } from "@/lib/format";

/* A4 سند صرف for one expense. A4 is the default and the layout is built for a normal desktop
   printer (his Epson): explicit @page size, no app chrome, no shrink-to-fit. The narrow 48 mm
   receipt is a separate layout for a 58 mm roll, chosen only on purpose. Everything printed is
   the stored row; the tax line is the stored rate applied to the stored amount. */

const nfmt = (x: number | string) => Number(x || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const ST: Record<string, [string, string]> = { paid: ["مدفوع", "Paid"], pending: ["معلق", "Pending"], approved: ["معتمد", "Approved"] };
const KIND: Record<string, [string, string]> = { administrative: ["إدارية", "Administrative"], operational: ["تشغيلية", "Operational"], staff: ["موظفين", "Staff"], other: ["أخرى", "Other"] };

export default function PrintExpense() {
  const { id } = useParams<{ id: string }>();
  const { t, lang } = useApp();
  const [fmt, setFmt] = useState<"a4" | "receipt">("a4");
  const q = useAsync<any>(() => api(`expenses/${id}`), [id]);
  const d = q.data;
  useEffect(() => {
    const v = new URLSearchParams(window.location.search).get("format");
    if (v === "receipt") setFmt("receipt");
  }, []);
  const page = fmt === "a4" ? "@page{size:A4;margin:10mm}" : "@page{size:48mm auto;margin:2mm}";

  if (!d) return <div className="p-8 text-center" data-paper style={{ background: "#fff", minHeight: "100vh" }}>...</div>;
  const status = ST[d.pay_status] ?? ST.paid;
  const kind = KIND[d.kind] ?? KIND.operational;
  const L = (ar: string, en: string) => (lang === "ar" ? ar : en);

  const rows: [string, string][] = [
    [L("رقم المصروف", "Expense no."), String(d.code)],
    [L("التاريخ", "Date"), String(d.date)],
    [L("البند", "Category"), d.category || "—"],
    [L("المستفيد", "Beneficiary"), d.beneficiary || "—"],
    [L("النوع", "Type"), lang === "ar" ? kind[0] : kind[1]],
    [L("طريقة الدفع", "Payment method"), d.payment_method_name || d.payment_method_code || "—"],
    [L("الفرع", "Branch"), d.branch_name || "—"],
    [L("الماركة", "Brand"), d.brand_name || "—"],
    [L("البيان", "Description"), d.title],
    [L("ملاحظات", "Notes"), d.note || "—"],
    [L("الحالة", "Status"), lang === "ar" ? status[0] : status[1]],
  ];
  if (d.due_date) rows.splice(9, 0, [L("تاريخ الاستحقاق", "Due date"), String(d.due_date)]);

  if (fmt === "receipt") {
    return (
      <div data-paper style={{ background: "#fff", minHeight: "100vh" }} dir="rtl">
        <style>{`${page} @media print{ html,body{background:#fff} .noprint{display:none!important} }`}</style>
        <div style={{ width: "44mm", margin: "0 auto", padding: "2mm 0", fontFamily: "Tahoma, Arial, sans-serif", color: "#000" }}>
          <div style={{ textAlign: "center", fontWeight: 700, fontSize: "11pt", lineHeight: 1.3 }}>{d.company_name}</div>
          <div style={{ textAlign: "center", fontSize: "9pt", marginBottom: "1.5mm" }}>{L("سند صرف", "Payment voucher")}</div>
          <div style={{ borderTop: "1px dashed #000", margin: "1mm 0" }} />
          {[
            [L("رقم", "No."), String(d.code)],
            [L("التاريخ", "Date"), String(d.date)],
            [L("البند", "Category"), d.category || "—"],
            [L("المستفيد", "Beneficiary"), d.beneficiary || "—"],
            [L("الدفع", "Method"), d.payment_method_name || "—"],
          ].map(([k, v]) => (
            <div key={k} style={{ display: "flex", justifyContent: "space-between", fontSize: "8pt", lineHeight: 1.5 }}>
              <span style={{ color: "#333" }}>{k}</span><span style={{ fontWeight: 700 }}>{v}</span>
            </div>
          ))}
          <div style={{ borderTop: "1px dashed #000", margin: "1mm 0" }} />
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: "10pt", fontWeight: 700, padding: "0.5mm 0" }}>
            <span>{L("المبلغ", "Amount")}</span><span dir="ltr">{nfmt(d.amount)}</span>
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: "7.5pt", color: "#333" }}>
            <span>{L("ضريبة", "Tax")} {Number(d.tax_rate)}%</span><span dir="ltr">{nfmt(d.tax_amount)}</span>
          </div>
          <div style={{ borderTop: "1px dashed #000", margin: "1mm 0" }} />
          <div style={{ fontSize: "7.5pt", lineHeight: 1.4 }}>{d.title}</div>
          {d.note ? <div style={{ fontSize: "7pt", color: "#333", lineHeight: 1.4 }}>{d.note}</div> : null}
          <div style={{ borderTop: "1px dashed #000", margin: "1.5mm 0 1mm" }} />
          <div style={{ fontSize: "7pt", textAlign: "center", color: "#333" }}>{L("توقيع المستلم", "Received by")}: ................</div>
        </div>
        <PrintBar name={String(d.code)} />
      </div>
    );
  }

  return (
    <div data-paper style={{ background: "#fff", minHeight: "100vh" }} dir="rtl">
      <style>{`${page}
        @media print{ html,body{background:#fff} .noprint{display:none!important}
          .sheet{box-shadow:none!important;margin:0!important;border:0!important} }`}</style>

      <div className="sheet" style={{ width: "190mm", minHeight: "268mm", margin: "8mm auto", padding: "0", background: "#fff", color: "#111", fontFamily: "Tahoma, Arial, sans-serif", display: "flex", flexDirection: "column" }}>
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", borderBottom: "2px solid rgb(var(--mute))", paddingBottom: "4mm" }}>
          <div>
            <div style={{ fontSize: "17pt", fontWeight: 800, color: "rgb(var(--mute))" }}>{d.company_name}</div>
            <div style={{ fontSize: "10pt", color: "#555", marginTop: "1mm" }}>{L("سند صرف مصروف", "Expense payment voucher")}</div>
          </div>
          <div style={{ textAlign: "left", fontSize: "9.5pt", color: "#333", lineHeight: 1.7 }}>
            <div>{L("رقم المصروف", "Expense no.")}: <b dir="ltr">{d.code}</b></div>
            <div>{L("التاريخ", "Date")}: <b dir="ltr">{day(d.date)}</b></div>
          </div>
        </div>

        <div style={{ display: "flex", gap: "5mm", marginTop: "6mm" }}>
          <div style={{ flex: 1, border: "1px solid rgb(var(--mute))", borderRadius: "2mm", padding: "3.5mm" }}>
            <div style={{ fontSize: "8.5pt", color: "#777", marginBottom: "1mm" }}>{L("المستفيد", "Beneficiary")}</div>
            <div style={{ fontSize: "12pt", fontWeight: 700 }}>{d.beneficiary || "—"}</div>
            <div style={{ fontSize: "9pt", color: "#555", marginTop: "2mm" }}>{L("البند", "Category")}: <b>{d.category || "—"}</b></div>
            <div style={{ fontSize: "9pt", color: "#555" }}>{L("طريقة الدفع", "Payment method")}: <b>{d.payment_method_name || d.payment_method_code || "—"}</b></div>
          </div>
          <div style={{ width: "70mm", border: "1px solid rgb(var(--mute))", borderRadius: "2mm", padding: "3.5mm", background: "rgb(var(--panel2))" }}>
            <div style={{ fontSize: "8.5pt", color: "#777", marginBottom: "1mm" }}>{L("المبلغ المسجل", "Recorded amount")}</div>
            <div style={{ fontSize: "20pt", fontWeight: 800, color: "rgb(var(--mute))" }} dir="ltr">{nfmt(d.amount)}</div>
            <div style={{ fontSize: "9pt", color: "#555", marginTop: "1.5mm", display: "flex", justifyContent: "space-between" }}>
              <span>{L("نسبة الضريبة", "Tax rate")}</span><b dir="ltr">{Number(d.tax_rate)}%</b>
            </div>
            <div style={{ fontSize: "9pt", color: "#555", display: "flex", justifyContent: "space-between" }}>
              <span>{L("قيمة الضريبة من النسبة", "Tax at that rate")}</span><b dir="ltr">{nfmt(d.tax_amount)}</b>
            </div>
            <div style={{ fontSize: "8pt", color: "#8b86a3", marginTop: "1mm" }}>
              {L("قيمة الضريبة محسوبة من النسبة المسجلة على المصروف؛ المبلغ المسجل في القيود هو المبلغ أعلاه.",
                 "The tax figure is the stored rate applied to the amount; the amount booked in the ledger is the figure above.")}
            </div>
          </div>
        </div>

        <table style={{ width: "100%", borderCollapse: "collapse", marginTop: "6mm", fontSize: "9.5pt", tableLayout: "fixed" }}>
          <tbody>
            {rows.map(([k, v], i) => (
              <tr key={k} style={{ background: i % 2 ? "rgb(var(--panel2))" : "#fff" }}>
                <td style={{ width: "45mm", padding: "2.2mm 3mm", border: "1px solid rgb(var(--mute))", color: "#666" }}>{k}</td>
                <td style={{ padding: "2.2mm 3mm", border: "1px solid rgb(var(--mute))", fontWeight: 600 }}>{v}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <div style={{ display: "flex", gap: "6mm", marginTop: "16mm" }}>
          {[L("المستلم", "Received by"), L("المحاسب", "Accountant"), L("المدير", "Manager")].map((s) => (
            <div key={s} style={{ flex: 1, textAlign: "center" }}>
              <div style={{ borderTop: "1px solid #333", paddingTop: "2mm", fontSize: "9.5pt", color: "#333" }}>{s}</div>
              <div style={{ fontSize: "8pt", color: "#999", marginTop: "1mm" }}>{L("التوقيع والتاريخ", "Signature & date")}</div>
            </div>
          ))}
        </div>

        <div style={{ marginTop: "auto", paddingTop: "10mm", borderTop: "1px solid rgb(var(--mute))", fontSize: "8pt", color: "#999", display: "flex", justifyContent: "space-between" }}>
          <span>{L("سند صرف داخلي - ليس فاتورة ضريبية", "Internal payment voucher - not a tax invoice")}</span>
          <span dir="ltr">{d.code}</span>
        </div>
      </div>

      <div className="noprint" style={{ maxWidth: "190mm", margin: "0 auto 10mm", display: "flex", gap: 8, justifyContent: "center" }}>
        <button type="button" onClick={() => setFmt("a4")} style={{ padding: "6px 14px", borderRadius: 10, fontWeight: 700, border: "1px solid #bbb", background: fmt === "a4" ? "rgb(var(--mute))" : "#fff", color: fmt === "a4" ? "#fff" : "#333" }}>
          {L("A4 (الافتراضي)", "A4 (default)")}
        </button>
        <button type="button" onClick={() => setFmt("receipt")} style={{ padding: "6px 14px", borderRadius: 10, fontWeight: 700, border: "1px solid #bbb", background: "#fff", color: "#333" }}>
          {L("إيصال 48 مم (طابعة حرارية)", "48 mm receipt (thermal)")}
        </button>
      </div>
      <PrintBar name={String(d.code)} />
    </div>
  );
}
