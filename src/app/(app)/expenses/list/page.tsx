"use client";
import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { useAsync } from "@/components/ui";
import ExpensesNav from "@/components/ExpensesNav";

/* Every recorded expense in one list - the target of «عرض الكل» on the dashboard. The count,
   the sum and each row come straight from GET /expenses; the filter is client-side over the
   rows that came back, so the numbers always add up to what is on screen. */

const ST_AR: Record<string, string> = { approved: "معتمد", pending: "معلق", paid: "مدفوع" };
const ST_EN: Record<string, string> = { approved: "Approved", pending: "Pending", paid: "Paid" };
const ST_CLS: Record<string, string> = { approved: "bg-[#e7f7ee] text-[#1a9e5f]", paid: "bg-[#e7f7ee] text-[#1a9e5f]", pending: "bg-[#fdf1e3] text-[#e08a1e]" };
const nfmt = (x: number | string) => Number(x || 0).toLocaleString("en-US", { maximumFractionDigits: 2 });

export default function ExpensesList() {
  const { t } = useApp();
  const router = useRouter();
  const q = useAsync<any[]>(() => api("expenses", { query: { limit: 500 } }), []);
  const can = useAsync<any>(() => api("corrections/can").catch(() => ({ admin: false })), []);
  const admin = !!can.data?.admin;
  const [st, setSt] = useState("all");
  const [txt, setTxt] = useState("");
  const rows: any[] = q.data ?? [];

  const shown = useMemo(() => rows.filter((r) => {
    if (st !== "all" && r.pay_status !== st) return false;
    const s = txt.trim();
    if (!s) return true;
    return [r.code, r.title, r.beneficiary, r.category].some((v) => String(v ?? "").toLowerCase().includes(s.toLowerCase()));
  }), [rows, st, txt]);

  const sum = shown.reduce((a, r) => a + Number(r.amount || 0), 0);
  const tabs = [
    ["all", t("الكل", "All")],
    ["paid", t("مدفوع", "Paid")],
    ["approved", t("معتمد", "Approved")],
    ["pending", t("معلق", "Pending")],
  ] as const;

  return (
    <div className="flex gap-3 p-3" dir="rtl">
      <ExpensesNav active="dash" />
      <div className="min-w-0 flex-1">
        <div className="mb-2 flex flex-wrap items-end justify-between gap-2">
          <div>
            <h1 className="text-[22px] font-extrabold text-ink">{t("كل حركات المصروفات", "All expense movements")}</h1>
            <p className="text-[12px] text-[#8b86a3]">{t("كل مصروف مسجل بالتفصيل. دوس على أي سطر تفتح سنده.", "Every recorded expense. Click a row to open its voucher.")}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input value={txt} onChange={(e) => setTxt(e.target.value)} placeholder={t("دوّر برقم أو مستفيد أو بند", "Search code, beneficiary or category")}
              className="h-9 w-[240px] rounded-xl border border-line bg-white px-3 text-[12px] text-ink outline-none focus:border-accent" />
            <div className="flex overflow-hidden rounded-xl border border-line bg-white">
              {tabs.map(([k, label]) => (
                <button key={k} type="button" onClick={() => setSt(k)}
                  className={"px-3 py-1.5 text-[12px] font-bold " + (st === k ? "bg-accent text-white" : "text-ink hover:bg-panel2")}>{label}</button>
              ))}
            </div>
          </div>
        </div>

        <div className="mb-2 grid grid-cols-3 gap-2">
          <div className="rounded-2xl bg-panel2 px-3 py-2">
            <div className="text-[10.5px] font-bold text-ink">{t("عدد الحركات", "Movements")}</div>
            <div className="num text-[19px] font-extrabold text-ink" dir="ltr">{nfmt(shown.length)}</div>
          </div>
          <div className="rounded-2xl bg-[#fcedec] px-3 py-2">
            <div className="text-[10.5px] font-bold text-ink">{t("إجمالي المعروض", "Total shown")}</div>
            <div className="num text-[19px] font-extrabold text-ink" dir="ltr">{nfmt(sum)}</div>
          </div>
          <div className="rounded-2xl bg-[#e8f6ec] px-3 py-2">
            <div className="text-[10.5px] font-bold text-ink">{t("مسجل في النظام", "Recorded in the app")}</div>
            <div className="num text-[19px] font-extrabold text-[#1a9e5f]" dir="ltr">{nfmt(rows.length)}</div>
          </div>
        </div>

        <div className="overflow-hidden rounded-2xl border border-line bg-white">
          <table className="w-full text-[12px]">
            <thead className="bg-panel2 text-[10.5px] text-[#8b86a3]">
              <tr>
                <th className="px-3 py-2 text-start font-bold">{t("رقم المصروف", "Code")}</th>
                <th className="px-2 py-2 text-start font-bold">{t("التاريخ", "Date")}</th>
                <th className="px-2 py-2 text-start font-bold">{t("المستفيد", "Beneficiary")}</th>
                <th className="px-2 py-2 text-start font-bold">{t("البند", "Category")}</th>
                <th className="px-2 py-2 text-start font-bold">{t("البيان", "Description")}</th>
                <th className="px-2 py-2 text-end font-bold">{t("المبلغ", "Amount")}</th>
                <th className="px-2 py-2 text-center font-bold">{t("الحالة", "Status")}</th>
                <th className="px-2 py-2 text-center font-bold">{t("طباعة / تعديل", "Print / edit")}</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.id} onClick={() => router.push("/expenses/vouchers?open=" + r.id)} className="cursor-pointer border-t border-line hover:bg-panel2">
                  <td className="num px-3 py-1.5 text-[#6b6683]" dir="ltr">{r.code || r.id}</td>
                  <td className="num px-2 py-1.5 text-[#6b6683]" dir="ltr">{String(r.created_at || "").slice(0, 10)}</td>
                  <td className="px-2 py-1.5 text-[#6b6683]">{r.beneficiary || "—"}</td>
                  <td className="px-2 py-1.5 font-bold text-ink">{r.category || "—"}</td>
                  <td className="px-2 py-1.5 text-[#6b6683]"><div className="max-w-[280px] truncate">{r.title}</div></td>
                  <td className="num px-2 py-1.5 text-end font-extrabold text-ink" dir="ltr">{nfmt(r.amount)}</td>
                  <td className="px-2 py-1.5 text-center">
                    <span className={"inline-block rounded-md px-2 py-[2px] text-[10px] font-bold " + (ST_CLS[r.pay_status] ?? ST_CLS.paid)}>{t(ST_AR[r.pay_status] ?? "مدفوع", ST_EN[r.pay_status] ?? "Paid")}</span>
                  </td>
                  <td className="px-2 py-1.5">
                    <div className="flex items-center justify-center gap-1">
                      <button type="button" title={t("طباعة سند A4", "Print A4 voucher")}
                        onClick={(e) => { e.stopPropagation(); window.open(`/print/expenses/${r.id}`, "_blank"); }}
                        className="grid h-6 w-6 place-items-center rounded-md border border-line text-ink hover:bg-panel2">
                        <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M7 9V4h10v5M7 19h10v-5H7zM5 9h14a2 2 0 012 2v5h-4" /></svg>
                      </button>
                      {admin && (
                        <button type="button" title={t("تعديل المصروف", "Edit expense")}
                          onClick={(e) => { e.stopPropagation(); router.push(`/expenses/${r.id}/edit`); }}
                          className="grid h-6 w-6 place-items-center rounded-md border border-line text-ink hover:bg-panel2">
                          <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M4 20h4l10-10-4-4L4 16zM14 6l4 4" /></svg>
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
              {shown.length === 0 && <tr><td colSpan={8} className="py-10 text-center text-[12px] text-mute">{rows.length === 0 ? t("مفيش مصروفات مسجلة بعد", "No expenses recorded yet") : t("مفيش نتائج مطابقة للفلتر", "Nothing matches this filter")}</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
