"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, useAsync } from "@/components/ui";
import ExpensesNav from "@/components/ExpensesNav";

/* المصروفات المتكررة: a standing expense defined once (rent, internet, salaries...).
   Nothing posts by itself. The screen says what is due now and what is coming, and posting is
   one deliberate tap that creates an ordinary expense through the same path as a hand-entered
   one - so treasury, payables, the P&L and the budgets treat it exactly the same. The same item
   cannot be posted twice in one month. */

const nfmt = (x: number | string) => Number(x || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"];
const monthName = (m: string) => { const [y, mo] = m.split("-").map(Number); return `${AR_MONTHS[(mo || 1) - 1]} ${y}`; };

/* Same fit as the budgets and the expenses dashboard: the page fills the window under the
   header, the table card reaches the bottom edge, no page scroll and no grey band. */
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

const BLANK = { title: "", category: "", amount: "", day_of_month: "1", payment_method_code: "cash", beneficiary: "", branch_id: "", brand_id: "", note: "", pay_status: "paid" };

export default function ExpenseRecurring() {
  const { t, toast, err } = useApp();
  const { z, h } = useFit();
  const data = useAsync<any>(() => api("expense-recurring"), []);
  const cats = useAsync<any[]>(() => api("expense-categories").catch(() => []), []);
  const methods = useAsync<any[]>(() => api("payment-methods").catch(() => []), []);
  const branches = useAsync<any[]>(() => api("organization/branches").catch(() => []), []);
  const brands = useAsync<any[]>(() => api("brands").catch(() => []), []);
  const [form, setForm] = useState<{ [k: string]: string }>({ ...BLANK });
  const [editing, setEditing] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const items: any[] = data.data?.items ?? [];
  const dueTotal = Number(data.data?.due_total ?? 0);
  const upcomingTotal = Number(data.data?.upcoming_total ?? 0);

  const patch = (k: string, v: string) => setForm((f) => ({ ...f, [k]: v }));
  const reset = () => { setForm({ ...BLANK }); setEditing(null); };

  async function save() {
    setBusy(true);
    const body: any = {
      title: form.title.trim(), category: form.category.trim() || null, amount: form.amount,
      day_of_month: Number(form.day_of_month || 1), payment_method_code: form.payment_method_code,
      beneficiary: form.beneficiary.trim() || null, note: form.note.trim() || null,
      branch_id: form.branch_id ? Number(form.branch_id) : null, brand_id: form.brand_id ? Number(form.brand_id) : null,
      pay_status: form.pay_status,
    };
    try {
      if (editing === null) await api("expense-recurring", { method: "POST", body });
      else await api(`expense-recurring/${editing}`, { method: "PATCH", body });
      toast(editing === null ? t("تمت إضافة المصروف المتكرر", "Recurring expense added") : t("تم التعديل", "Updated"));
      reset();
    } catch (e) { err(e); } finally { setBusy(false); data.reload(); }
  }
  async function post(row: any) {
    setBusy(true);
    try {
      const r: any = await api(`expense-recurring/${row.id}/post`, { method: "POST" });
      toast(t(`تم ترحيل ${row.title} كمصروف برقم ${r.code}`, `${row.title} posted as expense ${r.code}`));
    } catch (e) { err(e); } finally { setBusy(false); data.reload(); }
  }
  async function toggle(row: any) {
    setBusy(true);
    try {
      await api(`expense-recurring/${row.id}`, { method: "PATCH", body: { is_active: !row.is_active } });
      toast(row.is_active ? t("تم إيقاف المصروف المتكرر", "Paused") : t("تم تشغيل المصروف المتكرر", "Resumed"));
    } catch (e) { err(e); } finally { setBusy(false); data.reload(); }
  }
  async function remove(row: any) {
    if (!window.confirm(t(`تحذف «${row.title}» من المتكررة؟ المصروفات اللي اترحلت قبل كده مش بتتأثر.`, `Remove "${row.title}"? Expenses it already posted are not affected.`))) return;
    setBusy(true);
    try {
      await api(`expense-recurring/${row.id}`, { method: "DELETE" });
      toast(t("تم الحذف", "Removed"));
      if (editing === row.id) reset();
    } catch (e) { err(e); } finally { setBusy(false); data.reload(); }
  }
  function edit(row: any) {
    setEditing(row.id);
    setForm({ title: row.title, category: row.category || "", amount: String(Number(row.amount)),
      day_of_month: String(row.day_of_month), payment_method_code: row.payment_method_code || "cash",
      beneficiary: row.beneficiary || "", branch_id: row.branch_id ? String(row.branch_id) : "",
      brand_id: row.brand_id ? String(row.brand_id) : "", note: row.note || "", pay_status: row.pay_status || "paid" });
  }

  const CIN = "h-[32px] w-full rounded-xl border border-line bg-bg px-2.5 py-0 text-[12.5px] text-ink outline-none focus:border-accent";
  const LBL = "mb-1 block text-[10.5px] font-bold text-[#8b86a3]";
  const badge = (s: string) => {
    if (s === "due") return <span className="rounded-md bg-[#fdf6e3] px-2 py-[2px] text-[10px] font-bold text-[#a97a12]">{t("مستحق الآن", "Due now")}</span>;
    if (s === "upcoming") return <span className="rounded-md bg-[#eef2fd] px-2 py-[2px] text-[10px] font-bold text-ink">{t("جاي", "Upcoming")}</span>;
    if (s === "posted") return <span className="rounded-md bg-[#eef8f1] px-2 py-[2px] text-[10px] font-bold text-[#2e7d4f]">{t("اترحّل الشهر ده", "Posted this month")}</span>;
    return <span className="rounded-md bg-panel2 px-2 py-[2px] text-[10px] font-bold text-[#6b6683]">{t("موقوف", "Paused")}</span>;
  };

  return (
    <div dir="rtl" style={{ zoom: z, height: h }} className="flex gap-2.5 overflow-hidden p-2.5">
      <ExpensesNav active="recur" />
      <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-2">
        <div className="flex flex-none flex-wrap items-end justify-between gap-2">
          <div>
            <h1 className="text-[22px] font-extrabold text-ink">{t("المصروفات المتكررة", "Recurring expenses")}</h1>
            <p className="text-[12px] text-[#8b86a3]">{t("تعرفها مرة واحدة (إيجار، إنترنت، مرتبات) والبرنامج يقولك إمتى تستحق. مفيش حاجة بتترحّل لوحدها — انت اللي بترحّل بضغطة.",
              "Define it once (rent, internet, salaries) and the app tells you when it is due. Nothing posts by itself: posting is your tap.")}</p>
            <div className="mt-0.5 text-[11px] font-bold text-[#8b86a3]">{monthName(data.data?.month || "")}</div>
          </div>
          <div className="flex items-center gap-2">
            <div className="rounded-xl border border-[#f0e0bb] bg-[#fdf9ee] px-3 py-1.5 text-center">
              <div className="text-[10px] font-bold text-[#a97a12]">{t("مستحق الآن", "Due now")}</div>
              <div className="num text-[15px] font-extrabold text-[#8a6410]" dir="ltr">{nfmt(dueTotal)}</div>
            </div>
            <div className="rounded-xl border border-line bg-panel2 px-3 py-1.5 text-center">
              <div className="text-[10px] font-bold text-ink">{t("جاي الشهر ده", "Coming this month")}</div>
              <div className="num text-[15px] font-extrabold text-ink" dir="ltr">{nfmt(upcomingTotal)}</div>
            </div>
          </div>
        </div>

        <Card className="flex-none p-2.5">
          <div className="flex flex-wrap items-end gap-2">
            <label className="min-w-[190px] flex-1"><span className={LBL}>{t("البيان", "Description")}</span>
              <input value={form.title} onChange={(e) => patch("title", e.target.value)} placeholder={t("مثال: إيجار المحل", "e.g. Shop rent")} className={CIN} /></label>
            <label className="w-[150px]"><span className={LBL}>{t("البند", "Category")}</span>
              <input value={form.category} onChange={(e) => patch("category", e.target.value)} list="rec-cats" placeholder={t("البند", "Category")} className={CIN} />
              <datalist id="rec-cats">{(cats.data ?? []).map((c: any) => <option key={c.id} value={c.name} />)}</datalist></label>
            <label className="w-[110px]"><span className={LBL}>{t("المبلغ", "Amount")}</span>
              <input value={form.amount} onChange={(e) => patch("amount", e.target.value.replace(/[^\d.]/g, ""))} inputMode="decimal" dir="ltr" placeholder="0.00" className={CIN} /></label>
            <label className="w-[86px]"><span className={LBL}>{t("يوم الاستحقاق", "Due day")}</span>
              <input value={form.day_of_month} onChange={(e) => patch("day_of_month", e.target.value.replace(/[^\d]/g, ""))} inputMode="numeric" dir="ltr" className={CIN} /></label>
            <label className="w-[120px]"><span className={LBL}>{t("طريقة الدفع", "Method")}</span>
              <select value={form.payment_method_code} onChange={(e) => patch("payment_method_code", e.target.value)} className={CIN}>
                {(methods.data ?? []).map((m: any) => <option key={m.code} value={m.code}>{m.name_ar || m.code}</option>)}
                {!(methods.data ?? []).length && <option value="cash">نقدي</option>}
              </select></label>
            <label className="w-[120px]"><span className={LBL}>{t("الحالة بعد الترحيل", "After posting")}</span>
              <select value={form.pay_status} onChange={(e) => patch("pay_status", e.target.value)} className={CIN}>
                <option value="paid">{t("مدفوع", "Paid")}</option>
                <option value="pending">{t("مستحق (في المستحقات)", "Pending (payables)")}</option>
              </select></label>
            <label className="w-[140px]"><span className={LBL}>{t("المستفيد", "Beneficiary")}</span>
              <input value={form.beneficiary} onChange={(e) => patch("beneficiary", e.target.value)} className={CIN} /></label>
            <label className="w-[120px]"><span className={LBL}>{t("الفرع", "Branch")}</span>
              <select value={form.branch_id} onChange={(e) => patch("branch_id", e.target.value)} className={CIN}>
                <option value="">{t("بدون", "None")}</option>
                {(branches.data ?? []).map((b: any) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </select></label>
            <label className="w-[120px]"><span className={LBL}>{t("الماركة", "Brand")}</span>
              <select value={form.brand_id} onChange={(e) => patch("brand_id", e.target.value)} className={CIN}>
                <option value="">{t("بدون", "None")}</option>
                {(brands.data ?? []).map((b: any) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </select></label>
            <label className="min-w-[160px] flex-1"><span className={LBL}>{t("ملاحظات", "Notes")}</span>
              <input value={form.note} onChange={(e) => patch("note", e.target.value)} className={CIN} /></label>
            <div className="ms-auto flex items-center gap-1.5">
            <Btn size="sm" disabled={busy || !form.title.trim() || !(Number(form.amount) > 0)} onClick={save}>
              {editing === null ? t("أضف للمتكررة", "Add recurring") : t("احفظ التعديل", "Save change")}
            </Btn>
            {editing !== null && <Btn size="sm" kind="ghost" disabled={busy} onClick={reset}>{t("إلغاء", "Cancel")}</Btn>}
            </div>
          </div>
        </Card>

        <Card className="flex min-h-0 flex-1 flex-col overflow-hidden p-0">
          <div className="min-h-0 flex-1 overflow-auto">
            <table className="w-full text-[12px]" style={{ height: "100%" }}>
              <thead className="sticky top-0 z-10">
                <tr className="border-b border-line bg-panel2 text-[11px] text-[#8b86a3]">
                  <th className="px-3 py-2 text-start font-bold">{t("البيان", "Description")}</th>
                  <th className="px-3 py-2 text-start font-bold">{t("البند", "Category")}</th>
                  <th className="px-3 py-2 text-end font-bold">{t("المبلغ", "Amount")}</th>
                  <th className="px-3 py-2 text-center font-bold">{t("يوم الاستحقاق", "Due day")}</th>
                  <th className="px-3 py-2 text-start font-bold">{t("طريقة الدفع", "Method")}</th>
                  <th className="px-3 py-2 text-start font-bold">{t("المستفيد", "Beneficiary")}</th>
                  <th className="px-3 py-2 text-center font-bold">{t("الحالة", "Status")}</th>
                  <th className="px-3 py-2 text-center font-bold">{t("ترحيل", "Post")}</th>
                  <th className="px-3 py-2 text-center font-bold">{t("تعديل", "Edit")}</th>
                  <th className="px-3 py-2 text-center font-bold">{t("إيقاف / حذف", "Pause / Remove")}</th>
                </tr>
              </thead>
              <tbody>
                {items.map((r) => (
                  <tr key={r.id} className="border-b border-line last:border-0 [&>td]:py-[10px]">
                    <td className="px-3 py-2 font-bold text-ink"><div className="max-w-[220px] truncate">{r.title}</div></td>
                    <td className="px-3 py-2 text-[#6b6683]">{r.category || "—"}</td>
                    <td className="num px-3 py-2 text-end font-extrabold text-ink" dir="ltr">{nfmt(r.amount)}</td>
                    <td className="num px-3 py-2 text-center text-[#6b6683]" dir="ltr">{r.day_of_month}</td>
                    <td className="px-3 py-2 text-[#6b6683]">{r.payment_method_code || "—"}</td>
                    <td className="px-3 py-2 text-[#6b6683]"><div className="max-w-[140px] truncate">{r.beneficiary || "—"}</div></td>
                    <td className="px-3 py-2 text-center">{badge(r.state)}</td>
                    <td className="px-3 py-2 text-center">
                      <button type="button" disabled={busy || r.posted_this_month || !r.is_active} onClick={() => post(r)}
                        title={r.posted_this_month ? t("اترحّل الشهر ده بالفعل", "Already posted this month") : t("رحّل كمصروف", "Post as an expense")}
                        className={"rounded-lg px-2.5 py-1 text-[10.5px] font-bold " + (r.posted_this_month || !r.is_active
                          ? "cursor-not-allowed bg-panel2 text-[#a9a5bd]"
                          : "bg-accent text-white hover:bg-accent")}>
                        {r.posted_this_month ? t("اترحّل", "Posted") : t("رحّل", "Post")}
                      </button>
                    </td>
                    <td className="px-3 py-2 text-center">
                      <button type="button" onClick={() => edit(r)} title={t("تعديل", "Edit")}
                        className="grid h-6 w-6 place-items-center rounded-md border border-line text-ink hover:bg-panel2">
                        <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M4 20h4l10-10-4-4L4 16zM14 6l4 4" /></svg>
                      </button>
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex items-center justify-center gap-1">
                        <button type="button" disabled={busy} onClick={() => toggle(r)} title={r.is_active ? t("إيقاف", "Pause") : t("تشغيل", "Resume")}
                          className="rounded-md border border-line px-2 py-[3px] text-[10px] font-bold text-ink hover:bg-panel2">
                          {r.is_active ? t("إيقاف", "Pause") : t("تشغيل", "Resume")}
                        </button>
                        <button type="button" disabled={busy} onClick={() => remove(r)} title={t("حذف", "Remove")}
                          className="grid h-6 w-6 place-items-center rounded-md border border-line text-[#a23b3b] hover:bg-[#fdf2f2]">
                          <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M4 7h16M9 7V5h6v2M7 7l1 13h8l1-13" /></svg>
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {items.length === 0 && (
                  <tr><td colSpan={10} className="h-[220px] px-3 text-center align-middle text-[12px] text-[#8b86a3]">
                    {data.loading ? t("جاري التحميل…", "Loading…") : t("مفيش مصروفات متكررة لسه. عرّف أول واحد فوق: الإيجار أو الإنترنت أو المرتبات — وحدد يوم الاستحقاق.",
                      "No recurring expenses yet. Define the first one above: rent, internet or salaries, and set its due day.")}
                  </td></tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="flex flex-none flex-wrap items-center justify-between gap-3 border-t border-line bg-panel2 px-3 py-2">
            <span className="text-[11px] font-extrabold text-[#8b86a3]">
              {t(`${data.data?.due_count ?? 0} مستحق الآن و${data.data?.upcoming_count ?? 0} جاي الشهر ده`,
                 `${data.data?.due_count ?? 0} due now, ${data.data?.upcoming_count ?? 0} coming this month`)}
            </span>
            <div className="flex flex-wrap items-center gap-4">
              {[[t("مستحق الآن", "Due now"), nfmt(dueTotal), "#a97a12"],
                [t("جاي الشهر ده", "Coming"), nfmt(upcomingTotal), "#3b5bdb"],
                [t("إجمالي المتكررة", "All recurring"), nfmt(items.reduce((s, x) => s + Number(x.amount), 0)), "rgb(var(--mute))"]].map(([k, v, c]) => (
                <span key={k as string} className="flex items-baseline gap-1.5">
                  <span className="text-[10.5px] font-bold text-[#8b86a3]">{k}</span>
                  <span className="num text-[13px] font-extrabold" style={{ color: c as string }} dir="ltr">{v}</span>
                </span>
              ))}
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
