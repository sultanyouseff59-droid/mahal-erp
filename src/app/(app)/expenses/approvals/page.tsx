"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, useAsync } from "@/components/ui";
import ExpensesNav from "@/components/ExpensesNav";

/* دورة الموافقات: one approval step, not a chain. An expense recorded with «يحتاج موافقة» waits
   here; approving it only changes its state — paying stays the separate treasury action — and
   rejecting keeps the row with its reason, never deleting it. Waiting is every pending expense
   whatever its date; the decided list is one month, the month of the decision. Both windows are
   written on the screen, and every total is the sum of the list it names. */

const nfmt = (x: number | string) => Number(x || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"];
const monthKey = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
const monthName = (m: string) => { const [y, mo] = m.split("-").map(Number); return `${AR_MONTHS[(mo || 1) - 1]} ${y}`; };
const shift = (m: string, by: number) => { const [y, mo] = m.split("-").map(Number); return monthKey(new Date(y, mo - 1 + by, 1)); };
const dmy = (s: string | null) => { if (!s) return "—"; const [y, m, d] = s.slice(0, 10).split("-"); return `${d}/${m}/${y}`; };

function useFit() {
  const [fit, setFit] = useState({ z: 1, h: 706 });
  useEffect(() => {
    const f = () => {
      const z = Math.min(1.35, Math.max(0.8, window.innerWidth / 1366));
      setFit({ z, h: Math.round((window.innerHeight - 62) / z) });
    };
    f();
    window.addEventListener("resize", f);
    return () => window.removeEventListener("resize", f);
  }, []);
  return fit;
}

export default function ExpenseApprovals() {
  const { t, toast, err } = useApp();
  const { z, h } = useFit();
  const [month, setMonth] = useState(monthKey(new Date()));
  const data = useAsync<any>(() => api("expense-approvals", { query: { month } }), [month]);
  const [notes, setNotes] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false);

  const waiting: any[] = data.data?.waiting ?? [];
  const decided: any[] = data.data?.decided ?? [];
  const waitingTotal = Number(data.data?.waiting_total ?? 0);
  const approvedMonth = Number(data.data?.approved_month ?? 0);
  const rejectedMonth = Number(data.data?.rejected_month ?? 0);
  const canApprove = data.data?.can_approve !== false;

  async function decide(row: any, approve: boolean) {
    setBusy(true);
    try {
      await api(`expenses/${row.id}/${approve ? "approve" : "reject"}`, {
        method: "POST", body: { note: (notes[row.id] || "").trim() || null },
      });
      setNotes((n) => ({ ...n, [row.id]: "" }));
      data.reload();
      toast(approve ? t("تم اعتماد المصروف", "Expense approved") : t("تم رفض المصروف", "Expense rejected"));
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  const CIN = "h-[32px] w-full min-w-0 rounded-xl border border-line bg-bg px-2 py-0 text-[12px] text-ink outline-none focus:border-accent";
  const LBL = "block text-[10px] font-bold text-[#8b86a3]";

  return (
    <div dir="rtl" style={{ zoom: z, height: h }} className="flex gap-2.5 overflow-hidden p-2.5">
      <ExpensesNav active="approve" />
      <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-2">
        <div className="flex flex-none flex-wrap items-end justify-between gap-2">
          <div>
            <h1 className="text-[22px] font-extrabold text-ink">{t("دورة الموافقات", "Approval cycle")}</h1>
            <p className="text-[12px] text-[#8b86a3]">{t("المصروف اللي بيتسجل بعلامة «يحتاج موافقة» بيستنى هنا. الاعتماد مش سداد — السداد بيفضل من الخزينة أو المصروفات المستحقة.",
              "An expense recorded with «needs approval» waits here. Approving is not paying - paying stays the treasury or due-expenses action.")}</p>
          </div>
          <div className="flex items-center gap-1.5">
            <div className="rounded-xl border border-[#f3e2c7] bg-[#fdf8ee] px-3 py-1 text-center">
              <div className="text-[10px] font-bold text-[#a97a12]">{t("مستني موافقة (كل التواريخ)", "Waiting (all dates)")}</div>
              <div className="num text-[15px] font-extrabold text-[#8a6110]" dir="ltr">{waiting.length} — {nfmt(waitingTotal)}</div>
            </div>
            <div className="rounded-xl border border-[#d7ecdd] bg-[#f3faf5] px-3 py-1 text-center">
              <div className="text-[10px] font-bold text-[#2e7d4f]">{t(`معتمد في ${monthName(month)}`, `Approved in ${monthName(month)}`)}</div>
              <div className="num text-[15px] font-extrabold text-[#256b42]" dir="ltr">{nfmt(approvedMonth)}</div>
            </div>
            <div className="rounded-xl border border-[#f0d0d0] bg-[#fdf5f5] px-3 py-1 text-center">
              <div className="text-[10px] font-bold text-[#a23b3b]">{t(`مرفوض في ${monthName(month)}`, `Rejected in ${monthName(month)}`)}</div>
              <div className="num text-[15px] font-extrabold text-[#8f2f2f]" dir="ltr">{nfmt(rejectedMonth)}</div>
            </div>
            <div className="flex items-center gap-1">
              <button type="button" onClick={() => setMonth(shift(month, -1))} className="grid h-[30px] w-[30px] place-items-center rounded-lg border border-line bg-white text-ink hover:bg-panel2">›</button>
              <span className="text-[12px] font-extrabold text-ink">{monthName(month)}</span>
              <button type="button" onClick={() => setMonth(shift(month, 1))} className="grid h-[30px] w-[30px] place-items-center rounded-lg border border-line bg-white text-ink hover:bg-panel2">‹</button>
            </div>
          </div>
        </div>

        <Card className="flex min-h-0 flex-1 flex-col overflow-hidden p-0">
          <div className="flex flex-none items-center justify-between border-b border-line bg-panel2 px-3 py-1.5">
            <span className="text-[12.5px] font-extrabold text-ink">{t("مستني الموافقة", "Waiting for approval")}</span>
            <span className="text-[10.5px] font-bold text-[#8b86a3]">{t("كل المصروفات المعلّقة مهما كان تاريخها", "Every pending expense, whatever its date")}</span>
          </div>
          <div className="min-h-0 flex-1 overflow-auto">
            <table className="w-full border-collapse text-[11.5px]">
              <thead className="sticky top-0 z-10 bg-white">
                <tr className="border-b border-line text-[#8b86a3]">
                  {[t("البيان", "Description"), t("البند", "Category"), t("المبلغ", "Amount"),
                    t("اللي طلبه", "Requested by"), t("تاريخ الطلب", "Requested"), t("ملاحظة القرار (اختياري)", "Decision note (optional)"),
                    t("اعتماد", "Approve"), t("رفض", "Reject")].map((x) => (
                    <th key={x} className="px-2 py-2 text-start font-bold">{x}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {waiting.map((r) => (
                  <tr key={r.id} className="border-b border-line hover:bg-panel2">
                    <td className="max-w-[240px] px-2 py-2" title={r.title}>
                      <span className="block truncate font-bold text-ink">{r.title}</span>
                      {r.staff_name && <span className="mt-[2px] inline-block rounded bg-[#eef3fd] px-1.5 py-[1px] text-[9px] font-bold text-ink">{t("مصروف موظف", "Staff claim")} · {r.staff_name}</span>}
                    </td>
                    <td className="px-2 py-2 text-ink">{r.category || "—"}</td>
                    <td className="num px-2 py-2 font-extrabold text-ink" dir="ltr">{nfmt(r.amount)}</td>
                    <td className="px-2 py-2 text-ink">{r.requester}</td>
                    <td className="num px-2 py-2 text-ink" dir="ltr">{dmy(r.requested_at)}</td>
                    <td className="px-2 py-2">
                      <input value={notes[r.id] ?? ""} onChange={(e) => setNotes({ ...notes, [r.id]: e.target.value })}
                        placeholder={t("سبب الرفض أو ملاحظة", "Reason or note")} className={CIN} />
                    </td>
                    <td className="px-2 py-2 text-center">
                      <button type="button" disabled={busy || !canApprove} onClick={() => decide(r, true)}
                        title={canApprove ? t("اعتماد", "Approve") : t("مش من صلاحيتك", "No approval permission")}
                        className={"rounded-lg px-2.5 py-1 text-[10.5px] font-bold " + (canApprove
                          ? "bg-[#2e7d4f] text-white hover:bg-[#266a43]" : "cursor-not-allowed bg-panel2 text-[#a9a5bd]")}>
                        {t("اعتمد", "Approve")}
                      </button>
                    </td>
                    <td className="px-2 py-2 text-center">
                      <button type="button" disabled={busy || !canApprove} onClick={() => decide(r, false)}
                        title={canApprove ? t("رفض", "Reject") : t("مش من صلاحيتك", "No approval permission")}
                        className={"rounded-lg px-2.5 py-1 text-[10.5px] font-bold " + (canApprove
                          ? "bg-[#a23b3b] text-white hover:bg-[#8f2f2f]" : "cursor-not-allowed bg-panel2 text-[#a9a5bd]")}>
                        {t("ارفض", "Reject")}
                      </button>
                    </td>
                  </tr>
                ))}
                {waiting.length === 0 && (
                  <tr><td colSpan={8} className="h-[150px] px-3 text-center align-middle text-[12px] text-[#8b86a3]">
                    {data.loading ? t("جاري التحميل…", "Loading…") : t("مفيش حاجة مستنية موافقة دلوقتي.", "Nothing is waiting for approval.")}
                  </td></tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="flex flex-none flex-wrap items-center justify-between gap-3 border-t border-line bg-panel2 px-3 py-2">
            <span className="text-[11px] font-extrabold text-[#8b86a3]">{t(`مستني الموافقة — ${waiting.length} طلب (كل التواريخ)`, `Waiting - ${waiting.length} requests (all dates)`)}</span>
            <div className="flex flex-wrap items-center gap-4">
              {[[t("مستني موافقة", "Waiting"), nfmt(waitingTotal), "#a97a12"],
                [t(`معتمد في ${monthName(month)}`, `Approved in ${monthName(month)}`), nfmt(approvedMonth), "#2e7d4f"],
                [t(`مرفوض في ${monthName(month)}`, `Rejected in ${monthName(month)}`), nfmt(rejectedMonth), "#a23b3b"]].map(([k, v, c]) => (
                <span key={k as string} className="flex items-baseline gap-1.5">
                  <span className="text-[10.5px] font-bold text-[#8b86a3]">{k}</span>
                  <span className="num text-[13px] font-extrabold" style={{ color: c as string }} dir="ltr">{v}</span>
                </span>
              ))}
            </div>
          </div>
        </Card>

        <Card className="flex max-h-[34%] min-h-0 flex-none flex-col overflow-hidden p-0">
          <div className="flex flex-none items-center justify-between border-b border-line bg-panel2 px-3 py-1.5">
            <span className="text-[12.5px] font-extrabold text-ink">{t(`قرارات ${monthName(month)}`, `Decisions of ${monthName(month)}`)}</span>
            <span className="text-[10.5px] font-bold text-[#8b86a3]">{t("المرفوض بيفضل ظاهر بسبب الرفض — مش بيتحذف", "A rejected expense stays, with its reason - it is never deleted")}</span>
          </div>
          <div className="min-h-0 flex-1 overflow-auto">
            <table className="w-full border-collapse text-[11.5px]">
              <thead className="sticky top-0 z-10 bg-white">
                <tr className="border-b border-line text-[#8b86a3]">
                  {[t("البيان", "Description"), t("المبلغ", "Amount"), t("القرار", "Decision"),
                    t("اللي قرر", "Decided by"), t("تاريخ القرار", "Decided"), t("السبب", "Reason")].map((x) => (
                    <th key={x} className="px-2 py-1.5 text-start font-bold">{x}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {decided.map((r) => (
                  <tr key={r.id} className="border-b border-line">
                    <td className="max-w-[240px] truncate px-2 py-1.5 font-bold text-ink" title={r.title}>{r.title}</td>
                    <td className="num px-2 py-1.5 font-extrabold text-ink" dir="ltr">{nfmt(r.amount)}</td>
                    <td className="px-2 py-1.5">
                      {r.pay_status === "rejected"
                        ? <span className="rounded-md bg-[#fdecec] px-2 py-[2px] text-[10px] font-bold text-[#a23b3b]">{t("مرفوض", "Rejected")}</span>
                        : <span className="rounded-md bg-[#eaf6ee] px-2 py-[2px] text-[10px] font-bold text-[#2e7d4f]">{r.pay_status === "paid" ? t("معتمد ومدفوع", "Approved & paid") : t("معتمد", "Approved")}</span>}
                    </td>
                    <td className="px-2 py-1.5 text-ink">{r.decider || "—"}</td>
                    <td className="num px-2 py-1.5 text-ink" dir="ltr">{dmy(r.decided_at)}</td>
                    <td className="max-w-[260px] truncate px-2 py-1.5 text-ink" title={r.decision_note || ""}>{r.decision_note || "—"}</td>
                  </tr>
                ))}
                {decided.length === 0 && (
                  <tr><td colSpan={6} className="h-[80px] px-3 text-center align-middle text-[12px] text-[#8b86a3]">
                    {t(`مفيش قرارات في ${monthName(month)}.`, `No decisions in ${monthName(month)}.`)}
                  </td></tr>
                )}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </div>
  );
}
