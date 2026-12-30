"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { money } from "@/lib/format";
import { Btn, Card, useAsync } from "@/components/ui";
import { useRouter } from "next/navigation";
import ExpensesNav from "@/components/ExpensesNav";

/* Payment vouchers: a printable سند صرف for an expense that is already posted. The voucher
   is a view of the posting, never a second transaction. */

const PAY: Record<string, string> = { cash: "نقدي من الخزينة", vodafone_cash: "فودافون كاش", bank_transfer: "تحويل بنكي", card: "بطاقة", other: "أخرى" };
const ST: Record<string, [string, string]> = { pending: ["معلق", "Pending"], approved: ["معتمد", "Approved"], paid: ["مدفوع", "Paid"] };

export default function Vouchers() {
  const { t, company } = useApp();
  const router = useRouter();
  const list = useAsync<any[]>(() => api("expenses", { query: { limit: 200 } }), []);
  const [openId, setOpenId] = useState<number | null>(null);
  useEffect(() => {
    const v = new URLSearchParams(window.location.search).get("open");
    if (v) setOpenId(Number(v));
  }, []);
  const rows: any[] = list.data ?? [];
  const one = rows.find((r) => r.id === openId) ?? null;

  return (
    <div className="flex gap-3 p-3" dir="rtl">
      <style>{`@media print{body *{visibility:hidden!important}#voucher,#voucher *{visibility:visible!important}#voucher{position:absolute;inset:0;margin:0;box-shadow:none;border:1px solid #ddd}}`}</style>
      <ExpensesNav active="voucher" />
      <div className="min-w-0 flex-1">
        <div className="mb-2 flex flex-wrap items-end justify-between gap-2">
          <div>
            <h1 className="text-[22px] font-extrabold text-ink">{t("سندات الصرف", "Payment vouchers")}</h1>
            <p className="text-[12px] text-[#8b86a3]">{t("اختار مصروف واطبع سنده. السند عرض للقيد اللي اتسجل، مش حركة جديدة.", "Pick an expense and print its voucher. The voucher shows the posting that already exists.")}</p>
          </div>
          {one && <div className="flex gap-2">
            <Btn size="sm" onClick={() => window.open(`/print/expenses/${one.id}`, "_blank")}>{t("طباعة السند A4", "Print A4 voucher")}</Btn>
            <Btn size="sm" kind="ghost" onClick={() => router.push(`/expenses/${one.id}/edit`)}>{t("تعديل", "Edit")}</Btn>
          </div>}
        </div>

        <div className="grid gap-3 xl:grid-cols-[1fr_1.1fr]">
          <Card className="p-0">
            <div className="max-h-[520px] overflow-auto">
            <table className="w-full text-[12.5px]">
              <thead className="sticky top-0 z-10 bg-panel2 text-[11px] text-[#8b86a3]"><tr>
                <th className="px-3 py-2 text-start font-bold">{t("رقم المصروف", "No.")}</th>
                <th className="px-2 py-2 text-start font-bold">{t("البيان", "Description")}</th>
                <th className="px-2 py-2 text-end font-bold">{t("المبلغ", "Amount")}</th>
              </tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id} onClick={() => setOpenId(r.id)} className={"cursor-pointer border-t border-line " + (openId === r.id ? "bg-panel2" : "hover:bg-panel2")}>
                    <td className="num px-3 py-1.5 text-[#6b6683]" dir="ltr">{r.code || r.id}</td>
                    <td className="px-2 py-1.5 font-bold text-ink">{r.title}</td>
                    <td className="num px-2 py-1.5 text-end font-extrabold" dir="ltr">{money(r.amount)}</td>
                  </tr>
                ))}
                {rows.length === 0 && <tr><td colSpan={3} className="py-8 text-center text-[12px] text-mute">{t("مفيش مصروفات مسجلة", "No expenses yet")}</td></tr>}
              </tbody>
            </table>
            </div>
          </Card>

          {one ? (
            <div id="voucher" className="rounded-2xl border border-line bg-white p-4">
              <div className="flex items-start justify-between border-b border-line pb-2">
                <div>
                  <div className="text-[17px] font-extrabold text-ink">{t("سند صرف", "Payment voucher")}</div>
                  <div className="text-[11px] text-[#8b86a3]">{company?.name || "Mahal"}</div>
                </div>
                <div className="text-end text-[11px] text-[#6b6683]">
                  <div className="num font-bold text-ink" dir="ltr">{one.code || one.id}</div>
                  <div className="num" dir="ltr">{String(one.created_at || "").slice(0, 10)}</div>
                </div>
              </div>
              <table className="mt-2 w-full text-[12px]">
                <tbody>
                  {[[t("البيان", "Description"), one.title],
                    [t("البند", "Category"), one.category || "—"],
                    [t("المستفيد", "Beneficiary"), one.beneficiary || "—"],
                    [t("طريقة الدفع", "Method"), PAY[one.payment_method_code ?? ""] ?? one.payment_method_code ?? "—"],
                    [t("الضريبة", "Tax"), Number(one.tax_rate ?? 0) + " %"],
                    [t("الحالة", "Status"), t(ST[one.pay_status]?.[0] ?? one.pay_status, ST[one.pay_status]?.[1] ?? one.pay_status)]].map(([k, v]) => (
                    <tr key={String(k)} className="border-b border-line">
                      <td className="w-[38%] py-1.5 font-bold text-[#8b86a3]">{k}</td>
                      <td className="py-1.5 text-ink">{v}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="mt-3 flex items-center justify-between rounded-xl bg-panel2 px-3 py-2">
                <span className="text-[12px] font-bold text-ink">{t("المبلغ", "Amount")}</span>
                <span className="num text-[16px] font-extrabold text-ink" dir="ltr">{money(one.amount)}</span>
              </div>
              <div className="mt-6 flex justify-between text-[10.5px] text-[#8b86a3]">
                <div className="border-t border-dashed border-line px-6 pt-1">{t("توقيع المستلم", "Received by")}</div>
                <div className="border-t border-dashed border-line px-6 pt-1">{t("توقيع أمين الخزينة", "Cashier")}</div>
              </div>
            </div>
          ) : (
            <Card className="grid place-items-center p-8 text-center text-[12px] text-mute">{t("اختار مصروف من القائمة لعرض سنده", "Pick an expense to see its voucher")}</Card>
          )}
        </div>
      </div>
    </div>
  );
}
