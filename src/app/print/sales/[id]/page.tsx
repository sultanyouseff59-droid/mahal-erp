"use client";
// الاسم اللي بيطبع على الفاتورة عربي واحد زي باقي الشاشات — الترجمة في lib/names
import { personAr } from "@/lib/names";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { colorName } from "@/lib/colors";
import { useAsync } from "@/components/ui";
import { InvoiceSheet, PrintBar } from "@/components/InvoiceSheet";

export default function PrintSale() {
  const { id } = useParams<{ id: string }>(); const { t, lang } = useApp();
  const d = useAsync<any>(() => api(`sales/invoices/${id}/document`), [id]);
  const inv = useAsync<any>(() => api(`sales/invoices/${id}`), [id]);
  // عقد البيع بيقول لو فيه استبدال عربية — الاستبدال بيقلّل المطلوب زي الدفع بالظبط،
  // فمن غير سطره الفاتورة بتبان ناقصة والمتبقي غلط.
  const ct = useAsync<any>(() => api(`sales/invoices/${id}/contract`).catch(() => null), [id]);
  const x = d.data; if (!x) return <div className="p-8 text-center">...</div>;
  return (<div data-paper style={{ background: "#fff", minHeight: "100vh" }}>
    <InvoiceSheet d={{ title: t("فاتورة بيع", "Sales invoice"), cashier: (typeof localStorage !== "undefined" && localStorage.getItem("mam_print_cashier") === "0") ? undefined
      : ((x.salesperson || inv.data?.sold_by_name) ? `${personAr(String(x.salesperson || inv.data?.sold_by_name))}${!x.salesperson && inv.data?.sold_by_role && personAr(String(inv.data.sold_by_role)) !== personAr(String(inv.data.sold_by_name)) ? " — " + personAr(String(inv.data.sold_by_role)) : ""}` : undefined), number: x.number, company: x.company?.name ?? "", date: x.created_at, customer: x.party || undefined, customerPhone: x.party_phone || undefined, vip: !!x.party_vip, note: x.note || undefined,
      lines: x.lines.map((l: any) => ({ name: l.product, color: colorName(l.color, lang), size: l.size, sku: l.sku, qty: Number(l.qty), price: Number(l.unit_price), total: Number(l.line_total), listPrice: l.list_price != null ? Number(l.list_price) : undefined, discAmt: Number(l.discount_amount ?? 0), discPct: l.discount_pct != null ? Number(l.discount_pct) : undefined })),
      discount: Number(x.discount ?? 0), discountPct: x.discount_pct != null ? Number(x.discount_pct) : undefined, dueDate: x.due_date || undefined, total: Number(x.total),
      payments: [
        ...(x.payments ?? []).map((p: any) => ({ label: (lang === "ar" ? p.method_ar : p.method_en) || p.method || "", code: p.method, amount: Number(p.amount) })),
        ...(Number(ct.data?.terms?.tradein_value ?? 0) > 0
          ? [{ label: t("استبدال عربية العميل", "Customer trade-in"), code: "tradein", amount: Number(ct.data.terms.tradein_value) }]
          : []),
      ],
      // المرتجع بيتعرض على الفاتورة: مدفوع ومتبقي وحالة من نفس حساب الباك إند (بعد المرتجع)،
      // مش مجموع المدفوعات اللي كان بيطلّع فاتورة مرتجعة «مدفوعة بالكامل».
      returns: (x.returns ?? []).map((r: any) => ({
        label: `${t("مرتجع", "Return")} ${r.number}${r.to_account ? t(" (على الحساب)", " (on account)") : ""}`,
        amount: Number(r.amount ?? 0) })),
      returnsTotal: Number(x.returns_total ?? 0),
      paidNet: Number(x.amount_paid ?? 0), balanceDue: Number(x.balance_due ?? 0),
      unpaidNote: t("على الحساب (آجل)", "On account (credit)"), footer: t("شكراً لتعاملكم معنا", "Thank you for your business") }} />
    <PrintBar name={x.number} /></div>);
}
