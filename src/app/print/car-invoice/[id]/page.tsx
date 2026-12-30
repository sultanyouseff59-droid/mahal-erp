"use client";
// فاتورة عربية: نفس فاتورة البيع بس ببيانات العربية (شاسيه، موتور، لوحة، سنة، موديل)
// وبيانات المشتري — دي الورقة اللي بتتطبع وتتسلّم لصاحب العربية.
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { PrintBar, fdate, fx } from "@/components/InvoiceSheet";
import { MahalPrintMark } from "@/components/Brand";

type Car = { code?: string; name?: string; display_name?: string; brand?: string; model?: string; trim?: string;
  model_year?: number; chassis_no?: string; engine_no?: string; plate_no?: string; car_type?: string; color?: string };

export default function CarInvoice() {
  const { id } = useParams<{ id: string }>();
  const { t, lang } = useApp();
  const [inv, setInv] = useState<any>(null);
  const [doc, setDoc] = useState<any>(null);
  const [cars, setCars] = useState<Car[]>([]);
  const [err, setErr] = useState("");

  useEffect(() => {
    let live = true;
    Promise.all([
      api<any>(`sales/invoices/${id}`).catch(() => null),
      api<any>(`sales/invoices/${id}/document`).catch(() => null),
      api<{ vehicles: Car[] }>("cars/vehicles").catch(() => ({ vehicles: [] })),
    ]).then(([i, d, v]) => {
      if (!live) return;
      setInv(i); setDoc(d); setCars(v?.vehicles ?? []);
      if (!d) setErr(t("مش قادر أقرا الفاتورة دي.", "Could not read this invoice."));
    }).catch(() => live && setErr(t("مش قادر أقرا الفاتورة دي.", "Could not read this invoice.")));
    return () => { live = false; };
  }, [id]);

  const lines = doc?.lines ?? [];
  const car: Car | undefined = cars.find((c) => lines.some((l: any) => (l.sku && c.code && l.sku === c.code))) ||
    cars.find((c) => lines.some((l: any) => c.name && (l.product === c.name || l.product === c.display_name)));
  const paid = (doc?.payments ?? []).reduce((s: number, p: any) => s + Number(p.amount || 0), 0);
  const total = Number(doc?.total ?? 0);

  if (err) return <div className="p-10 text-center font-bold">{err}</div>;
  if (!doc) return <div className="p-10 text-center">…</div>;

  const row = (label: string, value?: string | number | null) => (
    <div className="flex items-baseline justify-between gap-3 border-b border-dashed border-neutral-300 py-1.5">
      <span className="text-[12px] font-bold text-neutral-500">{label}</span>
      <span className="text-[13px] font-black" dir="auto">{value === null || value === undefined || value === "" ? "—" : String(value)}</span>
    </div>
  );

  return (
    <div data-paper style={{ background: "#fff", minHeight: "100vh" }}>
      <div dir="rtl" className="mx-auto bg-white text-black" style={{ maxWidth: 780, padding: "32px 36px" }}>
        <div className="mb-4 flex items-end justify-between border-b-2 pb-3" style={{ borderBottomColor: "rgb(var(--accent))" }}>
          <MahalPrintMark height={30} />
          <div className="text-right">
            <div className="text-[20px] font-black">{t("فاتورة بيع عربية", "Car sale invoice")}</div>
            <div className="text-[12px] font-bold text-neutral-500" dir="ltr">{doc.number}</div>
            <div className="text-[11px] font-bold text-neutral-500">{fdate(doc.created_at)}</div>
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <div className="mb-1 text-[11px] font-black text-neutral-500">{t("المشتري", "Buyer")}</div>
            {row(t("الاسم", "Name"), doc.party)}
            {row(t("التليفون", "Phone"), doc.party_phone)}
          </div>
          <div>
            <div className="mb-1 text-[11px] font-black text-neutral-500">{t("العربية", "Car")}</div>
            {row(t("الماركة والموديل", "Make & model"),
              (car ? [car.brand, car.model, car.trim].filter(Boolean).join(" ") : "") || car?.display_name || car?.name || lines[0]?.product)}
            {row(t("سنة الموديل", "Model year"),
              car?.model_year || (car?.display_name || car?.name || "").match(/\b(19\d{2}|20\d{2})\b/)?.[0])}
            {row(t("النوع", "Type"), car?.car_type)}
          </div>
        </div>

        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <div>{row(t("رقم الشاسيه", "Chassis"), car?.chassis_no)}{row(t("رقم الموتور", "Engine"), car?.engine_no)}</div>
          <div>{car?.plate_no ? row(t("رقم اللوحة", "Plate"), car.plate_no) : null}{row(t("كود العربية", "Code"), car?.code || lines[0]?.sku)}</div>
        </div>

        <table className="mt-5 w-full border-collapse">
          <thead>
            <tr className="bg-neutral-100">
              <th className="px-2 py-2 text-right text-[12px] font-black">{t("البيان", "Description")}</th>
              <th className="px-2 py-2 text-center text-[12px] font-black">{t("الكمية", "Qty")}</th>
              <th className="px-2 py-2 text-center text-[12px] font-black">{t("السعر", "Price")}</th>
              <th className="px-2 py-2 text-center text-[12px] font-black">{t("الإجمالي", "Total")}</th>
            </tr>
          </thead>
          <tbody>
            {lines.map((l: any, i: number) => (
              <tr key={i} className="border-b border-neutral-200">
                <td className="px-2 py-2 text-[13px] font-bold">{l.product}{l.color ? ` · ${l.color}` : ""}</td>
                <td className="px-2 py-2 text-center text-[13px]">{fx(l.qty)}</td>
                <td className="px-2 py-2 text-center text-[13px]">{fx(l.unit_price)}</td>
                <td className="px-2 py-2 text-center text-[13px] font-bold">{fx(l.line_total)}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <div className="mt-4 flex justify-end">
          <div className="w-full sm:w-[320px]">
            {row(t("الإجمالي", "Total"), fx(total))}
            {Number(doc.discount || 0) > 0 ? row(t("الخصم", "Discount"), fx(doc.discount)) : null}
            {row(t("المدفوع", "Paid"), fx(paid))}
            <div className="mt-2 flex items-baseline justify-between rounded-lg bg-neutral-900 px-3 py-2 text-white">
              <span className="text-[12px] font-bold">{t("المتبقي", "Remaining")}</span>
              <span className="text-[18px] font-black" dir="ltr">{fx(total - paid)}</span>
            </div>
          </div>
        </div>

        {(doc.payments ?? []).length > 0 && (
          <div className="mt-4">
            <div className="mb-1 text-[11px] font-black text-neutral-500">{t("طريقة الدفع", "Payment")}</div>
            {(doc.payments ?? []).map((p: any, i: number) => row((lang === "ar" ? p.method_ar : p.method_en) || p.method || "", fx(p.amount)))}
          </div>
        )}

        <div className="mt-6 flex items-baseline justify-between border-t border-dashed border-neutral-300 py-1.5">
          <span className="text-[12px] font-bold text-neutral-500">{t("الموظف", "Employee")}</span>
          <span className="text-[13px] font-black" data-invoice-employee dir="auto">{doc.salesperson || "—"}</span>
        </div>
        <div className="mt-6 grid grid-cols-2 gap-8 text-center text-[11px] font-bold text-neutral-500">
          <div>
            <div className="mx-auto w-full border-t border-neutral-400" />
            <div className="mt-1 min-h-[16px] text-[12px] font-black text-neutral-800" data-seller-name>{doc.salesperson || ""}</div>
            <div className="mt-0.5">{t("توقيع البائع", "Seller signature")}</div>
          </div>
          <div>
            <div className="mx-auto w-full border-t border-neutral-400" />
            <div className="mt-1 min-h-[16px] text-[12px] font-black text-neutral-800">&nbsp;</div>
            <div className="mt-0.5">{t("توقيع المشتري", "Buyer signature")}</div>
          </div>
        </div>
        <div className="mt-6 text-center text-[10.5px] font-bold text-neutral-400">{t("شكراً لتعاملكم معنا", "Thank you for your business")}</div>
      </div>
      <PrintBar name={doc.number} />
    </div>
  );
}
