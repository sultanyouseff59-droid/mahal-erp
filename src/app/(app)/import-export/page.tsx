"use client";
import { useState } from "react";
import { api, download, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, Page, useAsync } from "@/components/ui";
import { Auto } from "@/components/Auto";

const b64 = (f: File) => new Promise<string>((res, rej) => { const r = new FileReader(); r.onload = () => res(String(r.result).split(",")[1] ?? ""); r.onerror = rej; r.readAsDataURL(f); });
const csvCell = (v: any) => `"${String(v ?? "").replace(/"/g, '""')}"`;

export default function ImportExport() {
  const { t, err, toast, warehouseId } = useApp();
  const [file, setFile] = useState<File | null>(null); const [prev, setPrev] = useState<any>(null); const [busy, setBusy] = useState(false);
  const [sfile, setSfile] = useState<File | null>(null); const [sres, setSres] = useState<any>(null);
  const stock = useAsync<any[]>(() => (warehouseId ? api("inventory/stock", { query: { warehouse_id: warehouseId } }) : Promise.resolve([])), [warehouseId]);
  async function imp(confirm: boolean) {
    if (!file) return; setBusy(true);
    try { setPrev(await api("products/import", { method: "POST", body: { filename: file.name, content_b64: await b64(file), confirm } })); if (confirm) toast(t("تم الاستيراد", "Imported")); } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }
  function stockCsv() {
    const head = ["barcode", "sku", "product", "size", "colour", "on_hand", "counted"];
    const lines = [head.join(",")].concat((stock.data ?? []).map((r) => [r.barcode, r.sku, r.product_name, r.size_name, r.color_name, r.on_hand, ""].map(csvCell).join(",")));
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(["\ufeff" + lines.join("\n")], { type: "text/csv;charset=utf-8" })); a.download = "stock-count-sheet.csv"; a.click();
  }
  async function stocktakeImport() {
    if (!sfile || !warehouseId) return;
    const rows = (await sfile.text()).replace(/^\ufeff/, "").split(/\r?\n/).filter(Boolean).slice(1).map((l) => l.split(",").map((x) => x.replace(/^"|"$/g, "").replace(/""/g, '"')));
    const lines = rows.filter((r) => r[0] && r[6] !== undefined && r[6].trim() !== "" && !isNaN(Number(r[6]))).map((r) => ({ barcode: r[0], counted_qty: Number(r[6]) }));
    if (!lines.length) { toast(t("لا توجد أعداد في عمود counted", "No counted values found"), "bad"); return; }
    if (!confirm(t(`تطبيق جرد ${lines.length} صنف؟ الكميات هتتضبط على الأعداد دي.`, `Apply a count for ${lines.length} items?`))) return;
    try { setSres(await api("inventory/stocktakes", { method: "POST", body: { warehouse_id: warehouseId, note: "csv import", lines } })); toast(t("تم الجرد", "Count saved")); stock.reload(); } catch (e) { toast(friendly(e), "bad"); }
  }
  return (
    <Page title={t("استيراد وتصدير Excel", "Excel import & export")} sub={t("ملفات Excel و CSV بتفتح في Excel.", "Excel and CSV files open in Excel.")}>
      <div className="space-y-4">
        <Card title={t("تصدير", "Export")}><div className="flex flex-wrap gap-2">
          <Btn kind="soft" onClick={() => download("exports/sales-invoices.xlsx", "sales-invoices.xlsx").catch(err)}>{t("فواتير المبيعات", "Sales invoices")}</Btn>
          <Btn kind="soft" onClick={() => download("exports/purchase-invoices.xlsx", "purchase-invoices.xlsx").catch(err)}>{t("فواتير المشتريات", "Purchase invoices")}</Btn>
          <Btn kind="soft" onClick={() => download("exports/products.xlsx", "products.xlsx").catch(err)}>{t("الأصناف والأسعار والمخزون", "Products, prices & stock")}</Btn>
          <Btn kind="soft" onClick={() => download("hr/exports/employees.xlsx", "employees.xlsx").catch(err)}>{t("الموظفين", "Employees")}</Btn>
          <Btn kind="soft" onClick={() => download("exports/journal.xlsx", "journal.xlsx").catch(err)}>{t("اليومية", "Journal")}</Btn>
          <Btn kind="soft" onClick={() => download("exports/trial-balance.xlsx", "trial-balance.xlsx").catch(err)}>{t("ميزان المراجعة", "Trial balance")}</Btn>
          <Btn kind="soft" onClick={stockCsv}>{t("كشف الجرد (CSV)", "Stock count sheet (CSV)")}</Btn></div></Card>
        <Card title={t("استيراد الأصناف من Excel", "Import products from Excel")}>
          <div className="mb-3"><Btn kind="ghost" size="sm" onClick={() => download("products/import-template.xlsx", "products-template.xlsx").catch(err)}>{t("حمّل النموذج", "Download template")}</Btn></div>
          <input type="file" accept=".xlsx" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setPrev(null); }} />
          <div className="mt-3 flex gap-2"><Btn disabled={!file || busy} onClick={() => imp(false)}>{t("معاينة", "Preview")}</Btn><Btn disabled={!file || busy || !prev} kind="soft" onClick={() => imp(true)}>{t("استيراد فعلي", "Import for real")}</Btn></div>
          {prev && <div className="mt-3"><Auto data={prev} /></div>}</Card>
        <Card title={t("الجرد من ملف", "Stock count from a file")}>
          <p className="mb-2 text-sm text-mute">{t("نزّل كشف الجرد، املأ عمود counted، احفظه CSV، وارفعه هنا. الأصناف الفاضية لا تتغير.", "Download the sheet, fill the counted column, save as CSV, upload it here. Blank rows are untouched.")}</p>
          <input type="file" accept=".csv" onChange={(e) => setSfile(e.target.files?.[0] ?? null)} /><div className="mt-3"><Btn disabled={!sfile} onClick={stocktakeImport}>{t("طبّق الجرد", "Apply count")}</Btn></div>
          {sres && <div className="mt-3"><Auto data={sres} /></div>}</Card>
      </div></Page>);
}
