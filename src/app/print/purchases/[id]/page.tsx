"use client";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { colorName } from "@/lib/colors";
import { useAsync } from "@/components/ui";
import { InvoiceSheet, PrintBar, type SheetLine } from "@/components/InvoiceSheet";

/* The purchase invoice on paper: the same sheet as the sales invoice (one component, one design),
   with the purchase side's own words — supplier instead of customer, purchase number and date,
   purchase prices, and the payment made at purchase. The unpaid rest is owed to the supplier.

   PREVIEW FIRST: the paper shows before anything prints, and the supplier, the note and every
   line's quantity and price can be corrected here. Those corrections are PAPER ONLY — the saved
   invoice, its stock and its cost do not move from this screen. To make a correction stick he
   presses «احفظ التعديل على الفاتورة», which opens the invoice in the normal correction flow
   (the one that reverses and reposts, with its own confirmations). */
export default function PrintPurchase() {
  const { id } = useParams<{ id: string }>();
  const { t, lang } = useApp();
  const router = useRouter();
  const d = useAsync<any>(() => api(`purchases/invoices/${id}/document`), [id]);
  const x = d.data;
  const [supplier, setSupplier] = useState("");
  const [note, setNote] = useState("");
  const [comment, setComment] = useState("");
  const [lines, setLines] = useState<SheetLine[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [askSave, setAskSave] = useState(false);

  useEffect(() => {
    if (!x || loaded) return;
    setSupplier(x.party ?? "");
    setNote(x.note ?? "");
    setComment(x.comment ?? "");
    setLines((x.lines ?? []).map((l: any) => ({ name: l.product, color: colorName(l.color, lang), size: l.size, sku: l.sku,
      qty: Number(l.qty), price: Number(l.unit_price), total: Number(l.line_total) })));
    setLoaded(true);
  }, [x, loaded, lang]);

  if (!x) return <div className="p-8 text-center">...</div>;

  const num = (v: unknown) => { const n = Number(String(v ?? "").replace(/[^\d.-]/g, "")); return isFinite(n) ? n : 0; };
  const setQty = (i: number, v: string) => setLines((ls) => ls.map((l, j) => (j === i ? { ...l, qty: num(v), total: Math.round(num(v) * l.price * 100) / 100 } : l)));
  const setPrice = (i: number, v: string) => setLines((ls) => ls.map((l, j) => (j === i ? { ...l, price: num(v), total: Math.round(l.qty * num(v) * 100) / 100 } : l)));
  const total = Math.round(lines.reduce((s, l) => s + l.total, 0) * 100) / 100;
  const reset = () => { setSupplier(x.party ?? ""); setNote(x.note ?? ""); setLines((x.lines ?? []).map((l: any) => ({ name: l.product, color: colorName(l.color, lang), size: l.size, sku: l.sku, qty: Number(l.qty), price: Number(l.unit_price), total: Number(l.line_total) }))); };
  const dirty = supplier !== (x.party ?? "") || note !== (x.note ?? "") || lines.some((l, i) => l.qty !== Number(x.lines[i]?.qty) || l.price !== Number(x.lines[i]?.unit_price));

  const inp = "num w-full rounded-md border border-neutral-400 bg-white px-2 py-1 text-center text-[13px] font-bold text-black outline-none focus:border-black";

  return (
    <div data-paper style={{ background: "#fff", minHeight: "100vh" }}>
      <div className="noprint mx-auto mt-4 max-w-[780px] rounded-xl border-2 border-neutral-800 bg-neutral-100 p-3 text-black" dir="rtl" data-pur-preview>
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <span className="rounded-md bg-black px-2 py-0.5 text-[11px] font-black text-white">{t("معاينة قبل الطباعة", "Preview before printing")}</span>
          <span className="text-[11.5px] font-bold text-neutral-700">{t("أي تعديل هنا على الورق بس — الفاتورة المحفوظة والمخزون مش بيتغيروا.", "Anything you change here is on the paper only — the saved invoice and stock do not change.")}</span>
        </div>
        <div className="grid gap-2 sm:grid-cols-2">
          <label className="text-[11.5px] font-bold text-neutral-700">{t("اسم المورد على الورق", "Supplier name on the paper")}
            <input value={supplier} onChange={(e) => setSupplier(e.target.value)} aria-label="preview-supplier" className="mt-1 w-full rounded-md border border-neutral-400 bg-white px-2 py-1 text-[13px] font-bold text-black outline-none focus:border-black" /></label>
          <label className="text-[11.5px] font-bold text-neutral-700">{t("ملاحظة على الفاتورة", "Note on the invoice")}
            <input value={note} onChange={(e) => setNote(e.target.value)} aria-label="preview-note" className="mt-1 w-full rounded-md border border-neutral-400 bg-white px-2 py-1 text-[13px] font-bold text-black outline-none focus:border-black" /></label>
        </div>
        <table className="mt-2 w-full table-fixed text-[12px]">
          <thead><tr className="border-b border-neutral-400 text-neutral-600">
            <th className="py-1 text-start font-bold">{t("الصنف", "Item")}</th>
            <th className="w-16 py-1 font-bold">{t("الكمية", "Qty")}</th>
            <th className="w-24 py-1 font-bold">{t("سعر الشراء", "Cost")}</th>
            <th className="w-24 py-1 font-bold">{t("الإجمالي", "Total")}</th>
          </tr></thead>
          <tbody>
            {lines.map((l, i) => <tr key={i} className="border-b border-neutral-200" data-preview-line>
              <td className="truncate py-1 font-bold">{[l.name, l.size, l.color].filter(Boolean).join(" · ")}</td>
              <td className="py-1 px-1"><input value={String(l.qty)} onChange={(e) => setQty(i, e.target.value)} inputMode="decimal" dir="ltr" aria-label="preview-qty" className={inp} /></td>
              <td className="py-1 px-1"><input value={String(l.price)} onChange={(e) => setPrice(i, e.target.value)} inputMode="decimal" dir="ltr" aria-label="preview-price" className={inp} /></td>
              <td className="num py-1 text-center font-black">{l.total.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</td>
            </tr>)}
          </tbody>
          <tfoot><tr><td className="py-1 text-end font-black" colSpan={3}>{t("الإجمالي", "Total")}</td><td className="num py-1 text-center font-black" data-preview-total>{total.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</td></tr></tfoot>
        </table>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <button type="button" onClick={reset} disabled={!dirty} className="rounded-lg border border-neutral-500 px-3 py-1.5 text-[12px] font-bold disabled:opacity-40">{t("رجّع زي ما كانت", "Undo my edits")}</button>
          <button type="button" onClick={() => setAskSave(true)} className="rounded-lg border-2 border-neutral-800 px-3 py-1.5 text-[12px] font-black">{t("احفظ التعديل على الفاتورة", "Save the change to the invoice")}</button>
          <button type="button" onClick={() => router.push("/purchases")} className="ms-auto rounded-lg px-3 py-1.5 text-[12px] font-bold text-neutral-600 underline">{t("رجوع للمشتريات", "Back to purchases")}</button>
        </div>
        {askSave && <div className="mt-2 rounded-lg border-2 border-amber-600 bg-amber-50 p-2 text-[12px] font-bold text-amber-900" data-save-confirm>
          {t("التعديل على الفاتورة نفسها بيمشي على المخزون والتكلفة والقيد. هيفتحلك الفاتورة في شاشة التعديل اللي بتعكس القديمة وتسجل الجديدة — تراجعها وتوافق هناك.",
             "Changing the invoice itself moves stock, cost and the journal entry. It opens the invoice in the correction screen (reverses the old one and posts the new one) so you review and confirm there.")}
          <div className="mt-2 flex gap-2">
            <button type="button" data-save-yes onClick={() => router.push(`/purchases?edit=${id}`)} className="rounded-lg bg-neutral-900 px-3 py-1.5 text-[12px] font-black text-white">{t("افتح شاشة التعديل", "Open the correction screen")}</button>
            <button type="button" onClick={() => setAskSave(false)} className="rounded-lg border border-neutral-500 px-3 py-1.5 text-[12px] font-bold">{t("لأ، سيبها", "No, leave it")}</button>
          </div>
        </div>}
      </div>

      <InvoiceSheet d={{ title: t("فاتورة شراء", "Purchase invoice"), number: x.number, company: x.company?.name ?? "", date: x.created_at, customer: supplier.trim() || undefined,
        partyLabel: { name: t("اسم المورد", "Supplier name"), phone: t("تليفون المورد", "Supplier phone") },
        note: [comment.trim() ? `${t("تعليق", "Comment")}: ${comment.trim()}` : "", note.trim()].filter(Boolean).join(" · ") || undefined,
        lines,
        dueDate: x.due_date || undefined, total,
        payments: (x.payments ?? []).map((p: any) => ({ label: (lang === "ar" ? p.method_ar : p.method_en) || p.method || "", code: p.method, amount: Number(p.amount) })),
        unpaidNote: t("الباقي على الحساب (مستحق للمورد)", "Remaining on account (owed to supplier)"), footer: t("شكراً لتعاملكم معنا", "Thank you for your business") }} />
      <PrintBar name={x.number} />
    </div>);
}
