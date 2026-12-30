"use client";
// استيراد وتصدير عربيات المعرض: ملف Excel واحد بيطلع ويدخل، والمعاينة قبل الحفظ إجبارية.
import Link from "next/link";
import { useState } from "react";
import { api, download, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { moneyInt as money, num } from "@/lib/format";
import { Card, Page, Table, Td, useAsync } from "@/components/ui";

const ORANGE = { "--accent": "249 115 22" } as React.CSSProperties;
const b64 = (f: File) => new Promise<string>((res, rej) => {
  const r = new FileReader();
  r.onload = () => res(String(r.result).split(",")[1] ?? "");
  r.onerror = rej;
  r.readAsDataURL(f);
});

type Row = { row: number; brand: string; model: string; year: number | null; vin: string; plate_no: string;
  purchase_price: number | null; asking_price: number | null; status: string;
  action: "new" | "exists" | "error"; reason: string };
type Preview = { count: number; new: number; exists: number; errors: number; rows: Row[] };
type Saved = { created: number; skipped: number; rows: { row: number; product_id: number; name: string }[];
  skipped_rows: { row: number; reason: string }[] };

export default function CarsImport() {
  const { t, err, toast } = useApp();
  const [file, setFile] = useState<File | null>(null);
  const [prev, setPrev] = useState<Preview | null>(null);
  const [saved, setSaved] = useState<Saved | null>(null);
  const [busy, setBusy] = useState(false);
  const cars = useAsync<{ count?: number; vehicles?: unknown[] }>(() => api("cars/vehicles"), []);

  async function preview() {
    if (!file || busy) return;
    setBusy(true); setSaved(null);
    try {
      setPrev(await api("cars/import/preview", { method: "POST",
        body: { filename: file.name, content_b64: await b64(file) } }));
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }
  async function save() {
    if (!file || busy) return;
    setBusy(true);
    try {
      const out = await api<Saved>("cars/import", { method: "POST",
        body: { filename: file.name, content_b64: await b64(file), confirm: true } });
      setSaved(out); setPrev(null); setFile(null);
      toast(t(`تم حفظ ${out.created} عربية`, `${out.created} cars saved`));
      cars.reload();
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }

  const chip = (a: Row["action"]) => a === "new" ? "text-accent" : a === "exists" ? "text-warn" : "text-bad";
  const label = (a: Row["action"]) => a === "new" ? t("جديد", "New") : a === "exists" ? t("مسجلة قبل كده", "Already there") : t("فيه خطأ", "Error");

  return (
    <div style={ORANGE}>
      <Page title={t("استيراد وتصدير Excel", "Excel import & export")}
        sub={t("صدّر القايمة، عدّلها في Excel، وارجع ارفعها — والمعاينة بتوريك كل صف قبل الحفظ", "Export the list, edit it in Excel, upload it back — preview every row before saving")}
        action={<Link href="/cars" className="rounded-xl border border-line px-4 py-2.5 text-sm font-bold hover:bg-panel2">
          → {t("قايمة العربيات", "Cars list")}</Link>}>
        <Card className="mb-4" title={t("تصدير", "Export")}>
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" onClick={() => download("cars/export.xlsx", "cars.xlsx").catch(err)}
              className="rounded-xl border border-line px-4 py-2.5 text-sm font-bold hover:bg-panel2">
              ⤓ {t("كل العربيات (Excel)", "All cars (Excel)")}
            </button>
            <button type="button" onClick={() => download("cars/import-template.xlsx", "cars-template.xlsx").catch(err)}
              className="rounded-xl border border-line px-4 py-2.5 text-sm font-bold hover:bg-panel2">
              ⤓ {t("نموذج فاضي للاستيراد", "Blank import template")}
            </button>
            <span className="text-sm text-mute">{t("العربيات المسجلة:", "Cars on record:")} {num(cars.data?.count ?? cars.data?.vehicles?.length ?? 0)}</span>
          </div>
        </Card>

        <Card className="mb-4" title={t("استيراد من Excel", "Import from Excel")}>
          <input type="file" accept=".xlsx,.csv" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setPrev(null); setSaved(null); }} />
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" disabled={!file || busy} onClick={preview}
              className="rounded-xl bg-accent px-4 py-2.5 text-sm font-bold text-white disabled:opacity-50">
              {t("معاينة الملف", "Preview file")}
            </button>
            <button type="button" disabled={!file || busy || !prev || prev.new === 0} onClick={save}
              className="rounded-xl border border-line px-4 py-2.5 text-sm font-bold hover:bg-panel2 disabled:opacity-50">
              {t("حفظ الصفوف الجديدة", "Save new rows")} {prev ? `(${num(prev.new)})` : ""}
            </button>
          </div>
          <p className="mt-2 text-xs text-mute">{t("المعاينة مش بتحفظ حاجة. الصفوف اللي فيها خطأ أو مسجلة قبل كده مش بتتحفظ، ومفيش صف بيتعدل أو بيتحذف.",
            "Preview saves nothing. Rows with errors or already on record are skipped; nothing is edited or deleted.")}</p>
        </Card>

        {prev && (
          <Card className="mb-4" title={t("معاينة", "Preview")}
            action={<div className="flex gap-3 text-sm">
              <span className="text-accent">{t("جديد", "New")}: {num(prev.new)}</span>
              <span className="text-warn">{t("موجود", "Exists")}: {num(prev.exists)}</span>
              <span className="text-bad">{t("خطأ", "Error")}: {num(prev.errors)}</span>
            </div>}>
            <Table head={["#", t("الماركة", "Brand"), t("الموديل", "Model"), t("السنة", "Year"),
              t("الشاسيه", "VIN"), t("اللوحة", "Plate"), t("سعر الشراء", "Purchase"),
              t("سعر البيع", "Asking"), t("الحالة", "Status"), t("النتيجة", "Result"), t("السبب", "Reason")]}>
              {prev.rows.map((r) => (
                <tr key={r.row} className={r.action === "error" ? "bg-bad/5" : ""}>
                  <Td className="num">{num(r.row)}</Td><Td>{r.brand || "—"}</Td><Td>{r.model || "—"}</Td>
                  <Td className="num">{r.year ?? "—"}</Td><Td className="num">{r.vin || "—"}</Td>
                  <Td>{r.plate_no || ""}</Td>
                  <Td className="num">{r.purchase_price !== null ? money(r.purchase_price) : "—"}</Td>
                  <Td className="num">{r.asking_price !== null ? money(r.asking_price) : "—"}</Td>
                  <Td>{r.status || "—"}</Td>
                  <Td className={chip(r.action)}>{label(r.action)}</Td>
                  <Td className="text-xs text-mute">{r.reason || "—"}</Td>
                </tr>
              ))}
            </Table>
          </Card>
        )}

        {saved && (
          <Card title={t("تم الحفظ", "Saved")}>
            <p className="mb-2 text-sm">
              {t(`اتحفظت ${saved.created} عربية، و${saved.skipped} صف اتخطى.`, `${saved.created} cars saved, ${saved.skipped} rows skipped.`)}
            </p>
            {saved.rows.length > 0 && (
              <Table head={["#", t("العربية", "Car"), t("رقم الملف", "File id")]}>
                {saved.rows.map((r) => (
                  <tr key={r.row}><Td className="num">{num(r.row)}</Td>
                    <Td><Link className="font-bold hover:underline" href={`/cars/${r.product_id}`}>{r.name}</Link></Td>
                    <Td className="num">{num(r.product_id)}</Td></tr>
                ))}
              </Table>
            )}
            {saved.skipped_rows.length > 0 && (
              <div className="mt-3">
                <div className="mb-1 text-sm font-bold text-warn">{t("صفوف اتخطت", "Skipped rows")}</div>
                <Table head={["#", t("السبب", "Reason")]}>
                  {saved.skipped_rows.map((r) => (
                    <tr key={r.row}><Td className="num">{num(r.row)}</Td><Td className="text-xs">{r.reason}</Td></tr>
                  ))}
                </Table>
              </div>
            )}
          </Card>
        )}
      </Page>
    </div>
  );
}
