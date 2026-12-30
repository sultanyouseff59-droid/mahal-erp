"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { money } from "@/lib/format";
import { Btn, Card, useAsync } from "@/components/ui";
import ExpensesNav from "@/components/ExpensesNav";

/* Expenses still owed to their beneficiary. Paying one posts payable -> cash/bank/wallet,
   so the treasury moves only at the moment of payment. */

const ST: Record<string, [string, string]> = { pending: ["معلق", "Pending"], approved: ["معتمد", "Approved"], paid: ["مدفوع", "Paid"] };

export default function DueExpenses() {
  const { t, toast, err } = useApp();
  const router = useRouter();
  // a staff claim is not a payable until it is approved: it lives on its own screen until then
  const list = useAsync<any[]>(() => api("expenses", { query: { pay_status: "pending,approved", limit: 200 } })
    .then((rows: any[]) => rows.filter((r) => !(r.staff_user_id && r.pay_status === "pending"))), []);
  const [busy, setBusy] = useState<number | null>(null);
  const rows: any[] = list.data ?? [];
  const total = rows.reduce((s, r) => s + Number(r.amount || 0), 0);

  async function pay(r: any) {
    setBusy(r.id);
    try { await api(`expenses/${r.id}/pay`, { method: "POST" }); toast(t("تم سداد المصروف", "Expense paid")); list.reload(); }
    catch (e) { err(e); } finally { setBusy(null); }
  }

  return (
    <div className="flex gap-3 p-3" dir="rtl">
      <ExpensesNav active="due" />
      <div className="min-w-0 flex-1">
        <div className="mb-2 flex flex-wrap items-end justify-between gap-2">
          <div>
            <h1 className="text-[22px] font-extrabold text-ink">{t("المصروفات المستحقة", "Due expenses")}</h1>
            <p className="text-[12px] text-[#8b86a3]">{t("مصروفات متسجلة ومستحقة للمستفيد. لحد ما تسددها مش بتتخصم من الخزينة.", "Expenses booked and owed to a beneficiary. They do not touch the treasury until you pay them.")}</p>
          </div>
          <div className="rounded-2xl bg-panel2 px-3 py-1.5 text-[12px] font-bold text-ink">
            {t("الإجمالي المستحق", "Total due")}: <span className="num text-[14px] font-extrabold text-ink" dir="ltr">{money(total)}</span>
          </div>
        </div>
        <Card className="p-0">
          <div className="max-h-[600px] overflow-auto">
          <table className="w-full text-[12.5px]">
            <thead className="sticky top-0 z-10 bg-panel2 text-[11px] text-[#8b86a3]"><tr>
              <th className="px-3 py-2 text-start font-bold">{t("رقم المصروف", "No.")}</th>
              <th className="px-2 py-2 text-start font-bold">{t("البيان", "Description")}</th>
              <th className="px-2 py-2 text-start font-bold">{t("البند", "Category")}</th>
              <th className="px-2 py-2 text-start font-bold">{t("المستفيد", "Beneficiary")}</th>
              <th className="px-2 py-2 text-center font-bold">{t("الحالة", "Status")}</th>
              <th className="px-2 py-2 text-end font-bold">{t("المبلغ", "Amount")}</th>
              <th className="px-3 py-2 text-end font-bold">{t("إجراء", "Action")}</th>
            </tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="border-t border-line">
                  <td className="num px-3 py-1.5 text-[#6b6683]" dir="ltr">{r.code || r.id}</td>
                  <td className="px-2 py-1.5 font-bold text-ink">{r.title}</td>
                  <td className="px-2 py-1.5 text-[#6b6683]">{r.category || "—"}</td>
                  <td className="px-2 py-1.5 text-[#6b6683]">{r.beneficiary || "—"}</td>
                  <td className="px-2 py-1.5 text-center"><span className="inline-block rounded-md bg-[#fdf1e3] px-2 py-[2px] text-[10px] font-bold text-[#e08a1e]">{t(ST[r.pay_status]?.[0] ?? r.pay_status, ST[r.pay_status]?.[1] ?? r.pay_status)}</span></td>
                  <td className="num px-2 py-1.5 text-end font-extrabold" dir="ltr">{money(r.amount)}</td>
                  <td className="px-3 py-1.5 text-end">
                    <div className="flex items-center justify-end gap-2">
                      <button type="button" onClick={() => router.push(`/expenses/vouchers?open=${r.id}`)} className="text-[11px] font-bold text-ink">{t("سند", "Voucher")}</button>
                      <Btn size="sm" disabled={busy === r.id} onClick={() => pay(r)}>{t("سداد", "Pay")}</Btn>
                    </div>
                  </td>
                </tr>
              ))}
              {rows.length === 0 && <tr><td colSpan={7} className="py-8 text-center text-[12px] text-mute">{t("مفيش مصروفات مستحقة. كل حاجة مسددة.", "Nothing due - everything is paid.")}</td></tr>}
            </tbody>
          </table>
          </div>
        </Card>
      </div>
    </div>
  );
}
