"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, useAsync } from "@/components/ui";
import ExpensesNav from "@/components/ExpensesNav";

/* مصروفات الموظفين: a claim is an ordinary expense marked with the employee, so it rides the SAME
   approval step (دورة الموافقات) - there is no second approval mechanism. Approved + paid becomes a
   real expense through the existing path with the employee as beneficiary. Two different numbers are
   shown apart and labelled: what the shop OWES the employee (approved, not paid) and what the employee
   OWES the shop (custody still open). They are never added together. */

const nfmt = (x: number | string) => Number(x || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"];
const monthKey = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
const monthName = (m: string) => { const [y, mo] = m.split("-").map(Number); return `${AR_MONTHS[(mo || 1) - 1]} ${y}`; };
const shift = (m: string, by: number) => { const [y, mo] = m.split("-").map(Number); return monthKey(new Date(y, mo - 1 + by, 1)); };
const dmy = (s: string | null) => { if (!s) return "—"; const [y, m, d] = s.slice(0, 10).split("-"); return `${d}/${m}/${y}`; };
const ST: Record<string, [string, string, string]> = {
  pending: ["معلقة — مستنية موافقة", "Pending approval", "#a97a12"],
  approved: ["معتمدة — مستحقة للموظف", "Approved - owed", "#2e7d4f"],
  paid: ["مدفوعة", "Paid", "#2b52c8"],
  rejected: ["مرفوضة", "Rejected", "#a23b3b"],
};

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

export default function StaffClaims() {
  const { t, toast, err } = useApp();
  const { z, h } = useFit();
  const [month, setMonth] = useState(monthKey(new Date()));
  const data = useAsync<any>(() => api("staff-claims", { query: { month } }), [month]);
  const users = useAsync<any[]>(() => api("users").catch(() => []), []);
  const cats = useAsync<any[]>(() => api("expense-categories").catch(() => []), []);
  const methods = useAsync<any[]>(() => api("payment-methods").catch(() => []), []);
  const [f, setF] = useState({ user_id: "", amount: "", category: "", description: "", m: "cash" });
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const fileFor = useRef<number>(0);

  const rows: any[] = data.data?.items ?? [];
  const staff: any[] = (users.data ?? []).filter((u: any) => u.is_active !== false);
  const owed = Number(data.data?.owed_to_staff_total ?? 0);
  const custody = Number(data.data?.custody_outstanding_total ?? 0);
  const monthTotal = Number(data.data?.total_in_month ?? 0);
  const paidMonth = Number(data.data?.paid_in_month ?? 0);

  async function submit() {
    if (!f.user_id || !(Number(f.amount) > 0)) return;
    setBusy(true);
    try {
      await api("staff-claims", { method: "POST", body: {
        user_id: Number(f.user_id), amount: f.amount, category: f.category,
        description: f.description, payment_method_code: f.m } });
      setF({ ...f, amount: "", description: "" });
      data.reload();
      toast(t("تم تسجيل المطالبة — بانتظار الموافقة", "Claim recorded - waiting for approval"));
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  async function pay(row: any) {
    setBusy(true);
    try {
      await api(`expenses/${row.id}/pay`, { method: "POST", body: {} });
      data.reload();
      toast(t("تم سداد المطالبة كمصروف", "Claim paid as an expense"));
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  async function upload(file?: File) {
    if (!file) return;
    setBusy(true);
    try {
      const body = new FormData();
      body.append("file", file);
      await api(`staff-claims/${fileFor.current}/attachment`, { method: "POST", body });
      data.reload();
      toast(t("تم رفع المرفق", "Attachment uploaded"));
    } catch (e) { err(e); } finally { setBusy(false); if (fileRef.current) fileRef.current.value = ""; }
  }

  const CIN = "h-[34px] w-full min-w-0 rounded-xl border border-line bg-bg px-2 py-0 text-[12.5px] text-ink outline-none focus:border-accent";
  const LBL = "block text-[10px] font-bold text-[#8b86a3]";

  return (
    <div dir="rtl" style={{ zoom: z, height: h }} className="flex gap-2.5 overflow-hidden p-2.5">
      <ExpensesNav active="staff" />
      <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-2">
        <div className="flex flex-none flex-wrap items-end justify-between gap-2">
          <div>
            <h1 className="text-[22px] font-extrabold text-ink">{t("مصروفات الموظفين", "Staff expense claims")}</h1>
            <p className="text-[12px] text-[#8b86a3]">{t("الموظف بيسجل مطالبة، وبتدخل نفس دورة الموافقات. لما تتعمد وتتدفع بتبقى مصروف حقيقي على الخزينة والمستفيد هو الموظف — والأرباح والميزانية والتقارير بتتعامل معاها زي أي مصروف.",
              "The employee's claim rides the same approval cycle; once approved and paid it becomes a real expense from the treasury with the employee as beneficiary, so P&L, budgets and reports treat it like any other expense.")}</p>
          </div>
          <div className="flex items-center gap-1.5">
            <div className="rounded-xl border border-[#d7ecdd] bg-[#f3faf5] px-3 py-1 text-center">
              <div className="text-[10px] font-bold text-[#2e7d4f]">{t("المحل مدين للموظفين (مطالبات معتمدة ولسه ما اتدفعتش)", "Owed TO staff (approved, unpaid)")}</div>
              <div className="num text-[15px] font-extrabold text-[#256b42]" dir="ltr">{nfmt(owed)}</div>
            </div>
            <div className="rounded-xl border border-[#f3e2c7] bg-[#fdf8ee] px-3 py-1 text-center">
              <div className="text-[10px] font-bold text-[#a97a12]">{t("الموظفين مدينين للمحل (عهد لسه مفتوحة)", "Owed BY staff (custody open)")}</div>
              <div className="num text-[15px] font-extrabold text-[#8a6110]" dir="ltr">{nfmt(custody)}</div>
            </div>
            <div className="rounded-xl border border-line bg-white px-3 py-1 text-center">
              <div className="text-[10px] font-bold text-[#8b86a3]">{t(`مطالبات ${monthName(month)}`, `Claims of ${monthName(month)}`)}</div>
              <div className="num text-[15px] font-extrabold text-ink" dir="ltr">{nfmt(monthTotal)}</div>
            </div>
            <div className="flex items-center gap-1">
              <button type="button" onClick={() => setMonth(shift(month, -1))} className="grid h-[30px] w-[30px] place-items-center rounded-lg border border-line bg-white text-ink hover:bg-panel2">›</button>
              <span className="text-[12px] font-extrabold text-ink">{monthName(month)}</span>
              <button type="button" onClick={() => setMonth(shift(month, 1))} className="grid h-[30px] w-[30px] place-items-center rounded-lg border border-line bg-white text-ink hover:bg-panel2">‹</button>
            </div>
          </div>
        </div>

        <Card className="flex-none p-2">
          <div className="flex items-end gap-1.5">
            <label className="w-[190px]"><span className={LBL}>{t("الموظف", "Employee")}</span>
              <select value={f.user_id} onChange={(e) => setF({ ...f, user_id: e.target.value })} className={CIN}>
                <option value="">{t("اختار موظف", "Pick an employee")}</option>
                {staff.map((u: any) => <option key={u.id} value={u.id}>{u.full_name || u.username}</option>)}
              </select></label>
            <label className="w-[105px]"><span className={LBL}>{t("المبلغ", "Amount")}</span>
              <input value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value.replace(/[^\d.]/g, "") })} inputMode="decimal" dir="ltr" placeholder="0.00" className={CIN} /></label>
            <label className="w-[130px]"><span className={LBL}>{t("البند", "Category")}</span>
              <input value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })} list="staff-cats" className={CIN} />
              <datalist id="staff-cats">{(cats.data ?? []).map((c: any) => <option key={c.id} value={c.name} />)}</datalist></label>
            <label className="min-w-[150px] flex-1"><span className={LBL}>{t("البيان", "Description")}</span>
              <input value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} className={CIN} /></label>
            <label className="w-[120px]"><span className={LBL}>{t("السداد بـ", "Pay with")}</span>
              <select value={f.m} onChange={(e) => setF({ ...f, m: e.target.value })} className={CIN}>
                {(methods.data ?? []).map((m: any) => <option key={m.code} value={m.code}>{m.name_ar || m.code}</option>)}
                {!(methods.data ?? []).length && <option value="cash">نقدي</option>}
              </select></label>
            <Btn size="sm" disabled={busy || !f.user_id || !(Number(f.amount) > 0)} onClick={submit}>{t("سجّل مطالبة", "Record claim")}</Btn>
          </div>
          {staff.length === 0 && (
            <div className="mt-1.5 rounded-lg bg-[#fdf6e3] px-2 py-1 text-[10.5px] font-bold text-[#a97a12]">
              {t("مفيش مستخدمين غير الأدمن — ضيف الموظفين من «إدارة المستخدمين» الأول.",
                "There are no users beyond the admin - add employees in User management first.")}
            </div>
          )}
          {(data.data?.employees ?? []).length > 0 && (
            <div className="mt-1.5 flex gap-1.5 overflow-x-auto pb-1">
              {(data.data?.employees ?? []).map((e: any) => (
                <div key={e.user_id} className="flex min-w-[170px] flex-none items-center gap-1.5 rounded-xl border border-[#d7ecdd] bg-[#f7fcf9] px-2 py-1">
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-[11.5px] font-extrabold text-ink">{e.name}</div>
                    <div className="num text-[10.5px] font-bold text-[#2e7d4f]" dir="ltr">{nfmt(e.owed)}</div>
                  </div>
                  <span className="rounded border border-[#d7ecdd] px-1 py-[1px] text-[9px] font-bold text-[#2e7d4f]">{e.count}</span>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card className="flex min-h-0 flex-1 flex-col overflow-hidden p-0">
          <div className="min-h-0 flex-1 overflow-auto">
            <table className="w-full border-collapse text-[11.5px]">
              <thead className="sticky top-0 z-10 bg-white">
                <tr className="border-b border-line text-[#8b86a3]">
                  {[t("الموظف", "Employee"), t("البيان", "Description"), t("البند", "Category"), t("المبلغ", "Amount"),
                    t("تاريخ التسجيل", "Recorded"), t("الحالة", "Status"), t("القرار", "Decision"),
                    t("المرفق", "Paper"), t("سداد", "Pay")].map((x) => (
                    <th key={x} className="px-2 py-2 text-start font-bold">{x}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((c) => {
                  const st = ST[c.pay_status] ?? [c.pay_status, c.pay_status, "rgb(var(--mute))"];
                  return (
                    <tr key={c.id} className="border-b border-line hover:bg-panel2">
                      <td className="px-2 py-1.5 font-extrabold text-ink">{c.employee}</td>
                      <td className="max-w-[230px] truncate px-2 py-1.5 text-ink" title={c.description || ""}>{c.description || c.title}</td>
                      <td className="px-2 py-1.5 text-ink">{c.category || "—"}</td>
                      <td className="num px-2 py-1.5 font-extrabold text-ink" dir="ltr">{nfmt(c.amount)}</td>
                      <td className="num px-2 py-1.5 text-ink" dir="ltr">{dmy(c.claim_date)}</td>
                      <td className="px-2 py-1.5">
                        <span className="rounded-md px-2 py-[2px] text-[10px] font-bold"
                          style={{ color: st[2], background: c.pay_status === "paid" ? "#eef3fd" : c.pay_status === "approved" ? "#eaf6ee" : c.pay_status === "rejected" ? "#fdecec" : "#fdf6e3" }}>
                          {t(st[0], st[1])}
                        </span>
                      </td>
                      <td className="max-w-[190px] truncate px-2 py-1.5 text-[#8b86a3]" title={c.decision_note || ""}>{c.decision_note || "—"}</td>
                      <td className="px-2 py-1.5 text-center">
                        {c.attachment
                          ? <a href={`/api/proxy/staff-claims/${c.id}/attachment/file`} target="_blank" rel="noreferrer" title={c.attachment.filename}
                               className="text-[10px] font-bold text-ink hover:underline">{t("فتح", "Open")}</a>
                          : <button type="button" disabled={busy} onClick={() => { fileFor.current = c.id; fileRef.current?.click(); }}
                              title={t("ارفع مرفق", "Attach a file")}
                              className="grid h-6 w-6 place-items-center rounded-md border border-line text-ink hover:bg-panel2">
                              <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M21 11l-8.5 8.5a5 5 0 01-7-7L14 4a3.5 3.5 0 015 5l-8.5 8.5a2 2 0 01-3-3L15 6" /></svg>
                            </button>}
                      </td>
                      <td className="px-2 py-1.5 text-center">
                        {c.pay_status === "approved" ? (
                          <button type="button" disabled={busy} onClick={() => pay(c)}
                            className="rounded-lg bg-accent px-2.5 py-1 text-[10.5px] font-bold text-white hover:bg-accent">
                            {t("سدّد", "Pay")}
                          </button>
                        ) : c.pay_status === "paid" ? (
                          <span className="text-[10px] font-bold text-ink">{t("اتدفعت", "Paid")}</span>
                        ) : (
                          <a href="/expenses/approvals" className="text-[10px] font-bold text-[#a97a12] hover:underline">{t("في الموافقات", "In approvals")}</a>
                        )}
                      </td>
                    </tr>
                  );
                })}
                {rows.length === 0 && (
                  <tr><td colSpan={9} className="h-[200px] px-3 text-center align-middle text-[12px] text-[#8b86a3]">
                    {data.loading ? t("جاري التحميل…", "Loading…") : t(`مفيش مطالبات موظفين في ${monthName(month)}. سجّل مطالبة من الشريط فوق.`,
                      `No staff claims in ${monthName(month)}. Record one from the bar above.`)}
                  </td></tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="flex flex-none flex-wrap items-center justify-between gap-3 border-t border-line bg-panel2 px-3 py-2">
            <span className="text-[11px] font-extrabold text-[#8b86a3]">{t(`مطالبات ${monthName(month)} — ${rows.length} مطالبة`, `${monthName(month)} claims - ${rows.length} listed`)}</span>
            <div className="flex flex-wrap items-center gap-4">
              {[[t("مطالبات الشهر", "Claims this month"), nfmt(monthTotal), "rgb(var(--mute))"],
                [t("مدفوع من الشهر", "Paid in month"), nfmt(paidMonth), "#2b52c8"],
                [t("مستحق للموظفين (معتمد)", "Owed to staff (approved)"), nfmt(owed), "#2e7d4f"],
                [t("عهد مفتوحة (على الموظفين)", "Custody open (owed by staff)"), nfmt(custody), "#a97a12"]].map(([k, v, c]) => (
                <span key={k as string} className="flex items-baseline gap-1.5">
                  <span className="text-[10.5px] font-bold text-[#8b86a3]">{k}</span>
                  <span className="num text-[13px] font-extrabold" style={{ color: c as string }} dir="ltr">{v}</span>
                </span>
              ))}
            </div>
          </div>
        </Card>
      </div>
      <input ref={fileRef} type="file" accept="image/*,application/pdf" className="hidden" onChange={(e) => upload(e.target.files?.[0])} />
    </div>
  );
}
