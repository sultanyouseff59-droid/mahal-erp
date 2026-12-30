"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { useAsync } from "@/components/ui";
import ExpensesNav from "@/components/ExpensesNav";

/* مصروفات الفروع: this month's real expenses grouped by branch. The line totals always add
   up to the month total (a «بدون فرع» line carries the rows that were never assigned), and
   picking a branch shows exactly those expense rows underneath. */

const ST_AR: Record<string, string> = { approved: "معتمد", pending: "معلق", paid: "مدفوع" };
const ST_EN: Record<string, string> = { approved: "Approved", pending: "Pending", paid: "Paid" };
const ST_CLS: Record<string, string> = { approved: "bg-[#e7f7ee] text-[#1a9e5f]", paid: "bg-[#e7f7ee] text-[#1a9e5f]", pending: "bg-[#fdf1e3] text-[#e08a1e]" };
const nfmt = (x: number | string) => Number(x || 0).toLocaleString("en-US", { maximumFractionDigits: 2 });
const MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"];
const monthName = (ym: string) => `${MONTHS_AR[Number(ym.slice(5, 7)) - 1]} ${ym.slice(0, 4)}`;

export default function BranchExpenses() {
  const { t } = useApp();
  const router = useRouter();
  const branchList = useAsync<any[]>(() => api("organization/branches").catch(() => []), []);
  const agg = useAsync<any>(() => api("expenses/by-branch"), []);
  const [sel, setSel] = useState<number | null>(null);
  const list = useAsync<any[]>(
    () => (sel === null ? Promise.resolve([]) : api("expenses", { query: { limit: 300, branch_id: sel } })),
    [sel]);
  const data = agg.data;
  const branches: any[] = data?.branches ?? [];
  // the table above is this month only, so the detail is too: its rows add up to the clicked line
  const rows: any[] = (list.data ?? []).filter((r) => String(r.created_at || "").slice(0, 7) === data?.period);
  const selName = branches.find((b) => (b.branch_id ?? 0) === sel)?.name ?? "";

  return (
    <div className="flex gap-3 p-3" dir="rtl">
      <ExpensesNav active="branches" />
      <div className="min-w-0 flex-1">
        <div className="mb-2 flex flex-wrap items-end justify-between gap-2">
          <div>
            <h1 className="text-[22px] font-extrabold text-ink">{t("مصروفات الفروع", "Branch expenses")}</h1>
            <p className="text-[12px] text-[#8b86a3]">
              {data ? `${t("مصروفات", "Expenses for")} ${monthName(data.period)} ${t("مقسّمة على الفروع. دوس على فرع تشوف مصروفاته.", "split by branch. Pick a branch to see its expenses.")}`
                    : t("بيتم التحميل...", "Loading...")}
            </p>
          </div>
          {sel !== null && <button type="button" onClick={() => setSel(null)} className="rounded-xl border border-line bg-white px-3 py-1.5 text-[12px] font-bold text-ink hover:bg-panel2">{t("إلغاء الفلتر", "Clear filter")}</button>}
        </div>

        <div className="mb-2 grid grid-cols-3 gap-2">
          <div className="rounded-2xl bg-panel2 px-3 py-2">
            <div className="text-[10.5px] font-bold text-ink">{t("إجمالي مصروفات الشهر", "This month's expenses")}</div>
            <div className="num text-[19px] font-extrabold text-ink" dir="ltr">{nfmt(data?.total ?? 0)}</div>
          </div>
          <div className="rounded-2xl bg-[#fcedec] px-3 py-2">
            <div className="text-[10.5px] font-bold text-ink">{t("عدد الحركات", "Movements")}</div>
            <div className="num text-[19px] font-extrabold text-ink" dir="ltr">{nfmt(data?.count ?? 0)}</div>
          </div>
          <div className="rounded-2xl bg-[#e8f6ec] px-3 py-2">
            <div className="text-[10.5px] font-bold text-ink">{t("عدد الفروع اللي ليها مصروفات", "Branches with expenses")}</div>
            <div className="num text-[19px] font-extrabold text-[#1a9e5f]" dir="ltr">{nfmt(branches.filter((b) => b.branch_id).length)}</div>
          </div>
        </div>

        {(branchList.data ?? []).length === 0 && (
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-line bg-panel2 px-4 py-2.5">
            <div className="text-[12px] font-bold text-ink">
              {t("لسه مفيش فروع معرّفة، فكل المصروفات بتتحسب «بدون فرع». ضيف فروعك الأول عشان التقسيم يبان.",
                 "No branches are defined yet, so every expense counts as «بدون فرع». Add your branches first so the split shows.")}
            </div>
            <button type="button" onClick={() => router.push("/admin")} className="rounded-xl bg-accent px-3 py-1.5 text-[12px] font-bold text-white hover:bg-accent">
              {t("إدارة الفروع", "Manage branches")}
            </button>
          </div>
        )}

        <div className="overflow-hidden rounded-2xl border border-line bg-white">
          <table className="w-full text-[12.5px]">
            <thead className="bg-panel2 text-[10.5px] text-[#8b86a3]">
              <tr>
                <th className="px-3 py-2 text-start font-bold">{t("الفرع", "Branch")}</th>
                <th className="px-2 py-2 text-center font-bold">{t("عدد الحركات", "Movements")}</th>
                <th className="px-2 py-2 text-end font-bold">{t("المعلق", "Pending")}</th>
                <th className="px-2 py-2 text-end font-bold">{t("الإجمالي", "Total")}</th>
                <th className="px-2 py-2 text-start font-bold">{t("النسبة من الشهر", "Share of month")}</th>
              </tr>
            </thead>
            <tbody>
              {branches.map((b) => {
                const key = b.branch_id ?? 0;
                return (
                  <tr key={key} onClick={() => setSel(key)}
                    className={"cursor-pointer border-t border-line hover:bg-panel2 " + (sel === key ? "bg-panel2" : "")}>
                    <td className="px-3 py-2 font-bold text-ink">{b.name}</td>
                    <td className="num px-2 py-2 text-center text-[#6b6683]" dir="ltr">{nfmt(b.count)}</td>
                    <td className="num px-2 py-2 text-end text-[#c9483a]" dir="ltr">{nfmt(b.pending)}</td>
                    <td className="num px-2 py-2 text-end font-extrabold text-ink" dir="ltr">{nfmt(b.total)}</td>
                    <td className="px-2 py-2">
                      <div className="flex items-center gap-2">
                        <div className="h-[7px] min-w-0 flex-1 overflow-hidden rounded-full bg-panel2">
                          <div className="h-full rounded-full bg-accent" style={{ width: `${Math.max(2, Number(b.pct))}%` }} />
                        </div>
                        <span className="num w-[46px] shrink-0 text-[11px] font-bold text-ink" dir="ltr">{b.pct}%</span>
                      </div>
                    </td>
                  </tr>
                );
              })}
              {branches.length === 0 && <tr><td colSpan={5} className="py-10 text-center text-[12px] text-mute">{t("مفيش مصروفات مسجلة الشهر ده", "No expenses recorded this month")}</td></tr>}
            </tbody>
            {branches.length > 0 && (
              <tfoot>
                <tr className="border-t-2 border-line bg-panel2">
                  <td className="px-3 py-2 font-extrabold text-ink">{t("الإجمالي", "Total")}</td>
                  <td className="num px-2 py-2 text-center font-bold" dir="ltr">{nfmt(data?.count ?? 0)}</td>
                  <td className="px-2 py-2" />
                  <td className="num px-2 py-2 text-end font-extrabold text-ink" dir="ltr">{nfmt(data?.total ?? 0)}</td>
                  <td className="px-2 py-2" />
                </tr>
              </tfoot>
            )}
          </table>
        </div>

        {sel !== null && (
          <div className="mt-3 overflow-hidden rounded-2xl border border-line bg-white">
            <div className="flex items-center justify-between border-b border-line bg-panel2 px-3 py-2">
              <h2 className="text-[13px] font-extrabold text-ink">{t("مصروفات", "Expenses of")} {selName}</h2>
              <span className="text-[11px] text-[#8b86a3]">{rows.length} {t("حركة", "rows")}</span>
            </div>
            <table className="w-full text-[12px]">
              <thead className="text-[10.5px] text-[#8b86a3]">
                <tr>
                  <th className="px-3 py-1.5 text-start font-bold">{t("رقم المصروف", "Code")}</th>
                  <th className="px-2 py-1.5 text-start font-bold">{t("التاريخ", "Date")}</th>
                  <th className="px-2 py-1.5 text-start font-bold">{t("البيان", "Description")}</th>
                  <th className="px-2 py-1.5 text-start font-bold">{t("البند", "Category")}</th>
                  <th className="px-2 py-1.5 text-end font-bold">{t("المبلغ", "Amount")}</th>
                  <th className="px-2 py-1.5 text-center font-bold">{t("الحالة", "Status")}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id} className="border-t border-line">
                    <td className="num px-3 py-1.5 text-[#6b6683]" dir="ltr">{r.code || r.id}</td>
                    <td className="num px-2 py-1.5 text-[#6b6683]" dir="ltr">{String(r.created_at || "").slice(0, 10)}</td>
                    <td className="px-2 py-1.5 text-[#6b6683]"><div className="max-w-[300px] truncate">{r.title}</div></td>
                    <td className="px-2 py-1.5 font-bold text-ink">{r.category || "—"}</td>
                    <td className="num px-2 py-1.5 text-end font-extrabold text-ink" dir="ltr">{nfmt(r.amount)}</td>
                    <td className="px-2 py-1.5 text-center">
                      <span className={"inline-block rounded-md px-2 py-[2px] text-[10px] font-bold " + (ST_CLS[r.pay_status] ?? ST_CLS.paid)}>{t(ST_AR[r.pay_status] ?? "مدفوع", ST_EN[r.pay_status] ?? "Paid")}</span>
                    </td>
                  </tr>
                ))}
                {rows.length === 0 && <tr><td colSpan={6} className="py-8 text-center text-[12px] text-mute">{t("مفيش مصروفات للفرع ده", "No expenses for this branch")}</td></tr>}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
