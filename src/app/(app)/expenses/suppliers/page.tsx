"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { today } from "@/lib/format";
import { Btn, Card, useAsync } from "@/components/ui";
import ExpensesNav from "@/components/ExpensesNav";
import { DateInput } from "@/components/DateInput";

/* الموردون ومطالبات الدفع: suppliers are real records the shop creates (name, phone, notes,
   optional opening balance), and a claim is what a supplier says he is owed. A claim is a debt,
   never a posting: paying it posts an ordinary expense through the same path as any other, so
   the treasury/wallet, the P&L, the budgets and the reports treat it the same. Paying twice is
   refused. The window is stated on screen: the table is one month, and the debt figure is every
   open claim whatever its date. */

const nfmt = (x: number | string) => Number(x || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"];
const monthKey = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
const monthName = (m: string) => { const [y, mo] = m.split("-").map(Number); return `${AR_MONTHS[(mo || 1) - 1]} ${y}`; };
const shift = (m: string, by: number) => { const [y, mo] = m.split("-").map(Number); return monthKey(new Date(y, mo - 1 + by, 1)); };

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



export default function SupplierClaims() {
  const { t, toast, err } = useApp();
  const { z, h } = useFit();
  const [month, setMonth] = useState(monthKey(new Date()));
  const over = useAsync<any>(() => api("expenses/suppliers", { query: { month } }), [month]);
  const claims = useAsync<any>(() => api("supplier-claims", { query: { month } }), [month]);
  const cats = useAsync<any[]>(() => api("expense-categories").catch(() => []), []);
  const methods = useAsync<any[]>(() => api("payment-methods").catch(() => []), []);
  const [sup, setSup] = useState({ id: 0, name: "", phone: "", opening: "", note: "" });
  const [cf, setCf] = useState({ supplier_id: "", amount: "", claim_date: today(), due_date: "", description: "", category: "" });
  const [payMethod, setPayMethod] = useState("cash");
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const fileFor = useRef<number>(0);

  const suppliers: any[] = over.data?.suppliers ?? [];
  const rows: any[] = claims.data?.claims ?? [];
  const owedTotal = Number(over.data?.owed_total ?? 0);
  const monthTotal = Number(claims.data?.total ?? 0);
  const openAll = Number(claims.data?.open_all_total ?? 0);

  async function saveSupplier() {
    if (!sup.name.trim()) return;
    setBusy(true);
    try {
      const body: any = { name: sup.name.trim(), phone: sup.phone.trim() || null, note: sup.note.trim() || null };
      if (sup.opening !== "") body.opening_balance = sup.opening;
      if (sup.id) await api(`suppliers/${sup.id}`, { method: "PATCH", body });
      else await api("suppliers", { method: "POST", body });
      toast(sup.id ? t("تم تعديل المورد", "Supplier updated") : t("تمت إضافة المورد", "Supplier added"));
      setSup({ id: 0, name: "", phone: "", opening: "", note: "" });
    } catch (e) { err(e); } finally { setBusy(false); over.reload(); }
  }
  async function toggleSupplier(s: any) {
    setBusy(true);
    try {
      await api(`suppliers/${s.id}`, { method: "PATCH", body: { is_active: !s.is_active } });
      toast(s.is_active ? t("تم إيقاف المورد", "Supplier deactivated") : t("تم تشغيل المورد", "Supplier activated"));
    } catch (e) { err(e); } finally { setBusy(false); over.reload(); }
  }
  async function addClaim() {
    setBusy(true);
    try {
      await api("supplier-claims", { method: "POST", body: {
        supplier_id: Number(cf.supplier_id), amount: cf.amount, claim_date: cf.claim_date,
        due_date: cf.due_date || null, description: cf.description.trim() || null,
        category: cf.category.trim() || null } });
      toast(t("تم تسجيل المطالبة", "Claim recorded"));
      setCf({ supplier_id: cf.supplier_id, amount: "", claim_date: today(), due_date: "", description: "", category: "" });
    } catch (e) { err(e); } finally { setBusy(false); claims.reload(); over.reload(); }
  }
  async function pay(c: any) {
    setBusy(true);
    try {
      const r: any = await api(`supplier-claims/${c.id}/pay`, { method: "POST", body: { payment_method_code: payMethod } });
      toast(t(`تم سداد المطالبة كمصروف ${r.code}`, `Claim paid as expense ${r.code}`));
    } catch (e) { err(e); } finally { setBusy(false); claims.reload(); over.reload(); }
  }
  async function remove(c: any) {
    if (!window.confirm(t(`تحذف مطالبة ${c.supplier_name} بمبلغ ${nfmt(c.amount)}؟`, `Remove ${c.supplier_name}'s claim of ${nfmt(c.amount)}?`))) return;
    setBusy(true);
    try {
      await api(`supplier-claims/${c.id}`, { method: "DELETE" });
      toast(t("تم حذف المطالبة", "Claim removed"));
    } catch (e) { err(e); } finally { setBusy(false); claims.reload(); over.reload(); }
  }
  function pickFile(c: any) { fileFor.current = c.id; fileRef.current?.click(); }
  async function upload(file: File | undefined) {
    if (!file || !fileFor.current) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch(`/api/proxy/supplier-claims/${fileFor.current}/attachment`, { method: "POST", body: fd, headers: { "x-mam-client": "web" } });
      if (!res.ok) { let d: any = null; try { d = await res.json(); } catch {} throw new Error((d && d.detail) || "تعذر رفع المرفق"); }
      toast(t("تم رفع المرفق", "Attachment uploaded"));
    } catch (e) { err(e); } finally { setBusy(false); claims.reload(); if (fileRef.current) fileRef.current.value = ""; }
  }

  const CIN = "h-[30px] w-full rounded-lg border border-line bg-bg px-2 py-0 text-[12px] text-ink outline-none focus:border-accent";
  const LBL = "mb-0.5 block text-[10px] font-bold text-[#8b86a3]";
  const badge = (s: string) => s === "paid"
    ? <span className="rounded-md bg-[#eef8f1] px-2 py-[2px] text-[10px] font-bold text-[#2e7d4f]">{t("مدفوعة", "Paid")}</span>
    : <span className="rounded-md bg-[#fdf6e3] px-2 py-[2px] text-[10px] font-bold text-[#a97a12]">{t("مسجلة", "Recorded")}</span>;

  return (
    <div dir="rtl" style={{ zoom: z, height: h }} className="flex gap-2.5 overflow-hidden p-2.5">
      <ExpensesNav active="suppliers" />
      <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-2">
        <div className="flex flex-none flex-wrap items-end justify-between gap-2">
          <div>
            <h1 className="text-[22px] font-extrabold text-ink">{t("الموردون ومطالبات الدفع", "Suppliers & payment claims")}</h1>
            <p className="text-[12px] text-[#8b86a3]">{t("سجّل المطالبة، ولمّا تسددها بتترحّل مصروف عادي على الخزينة أو المحفظة — والأرباح والميزانيات والتقارير بتتعامل معاها زي أي مصروف.",
              "Record the claim; paying it posts an ordinary expense from the treasury or wallet, and the P&L, budgets and reports treat it like any other expense.")}</p>
          </div>
          <div className="flex items-center gap-1.5">
            <div className="rounded-xl border border-[#f0d0d0] bg-[#fdf5f5] px-3 py-1 text-center">
              <div className="text-[10px] font-bold text-[#a23b3b]">{t("إجمالي المستحق على المحل (كل المطالبات المفتوحة)", "Total owed (all open claims)")}</div>
              <div className="num text-[15px] font-extrabold text-[#8f2f2f]" dir="ltr">{nfmt(owedTotal)}</div>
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
            <label className="w-[170px]"><span className={LBL}>{sup.id ? t("تعديل مورد", "Editing supplier") : t("مورد جديد", "New supplier")}</span>
              <input value={sup.name} onChange={(e) => setSup({ ...sup, name: e.target.value })} placeholder={t("اسم المورد", "Supplier name")} className={CIN} /></label>
            <label className="w-[120px]"><span className={LBL}>{t("التليفون", "Phone")}</span>
              <input value={sup.phone} onChange={(e) => setSup({ ...sup, phone: e.target.value })} dir="ltr" className={CIN} /></label>
            <label className="w-[110px]"><span className={LBL}>{t("رصيد افتتاحي", "Opening balance")}</span>
              <input value={sup.opening} onChange={(e) => setSup({ ...sup, opening: e.target.value.replace(/[^\d.]/g, "") })} inputMode="decimal" dir="ltr" placeholder="0.00" className={CIN} /></label>
            <label className="min-w-[130px] flex-1"><span className={LBL}>{t("ملاحظات", "Notes")}</span>
              <input value={sup.note} onChange={(e) => setSup({ ...sup, note: e.target.value })} className={CIN} /></label>
            <Btn size="sm" disabled={busy || !sup.name.trim()} onClick={saveSupplier}>{sup.id ? t("احفظ", "Save") : t("أضف مورد", "Add supplier")}</Btn>
            {!!sup.id && <Btn size="sm" kind="ghost" onClick={() => setSup({ id: 0, name: "", phone: "", opening: "", note: "" })}>{t("إلغاء", "Cancel")}</Btn>}
          </div>
          <div className="mt-1.5 flex gap-1.5 overflow-x-auto pb-1">
            {suppliers.map((s) => (
              <div key={s.id} className={"flex min-w-[168px] flex-none items-center gap-1.5 rounded-xl border px-2 py-1 " + (s.is_active ? "border-line bg-panel2" : "border-[#eee] bg-panel2 opacity-70")}>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[11.5px] font-extrabold text-ink">{s.name}</div>
                  <div className="num text-[10.5px] font-bold text-[#a23b3b]" dir="ltr">{nfmt(s.owed)}</div>
                </div>
                <button type="button" onClick={() => setSup({ id: s.id, name: s.name, phone: s.phone || "", opening: String(Number(s.opening_balance)), note: s.note || "" })}
                  title={t("تعديل", "Edit")} className="grid h-5 w-5 place-items-center rounded border border-line text-ink hover:bg-white">
                  <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M4 20h4l10-10-4-4L4 16zM14 6l4 4" /></svg>
                </button>
                <button type="button" disabled={busy} onClick={() => toggleSupplier(s)} title={s.is_active ? t("إيقاف", "Deactivate") : t("تشغيل", "Activate")}
                  className="rounded border border-line px-1 py-[1px] text-[9px] font-bold text-ink hover:bg-white">{s.is_active ? t("إيقاف", "Off") : t("تشغيل", "On")}</button>
              </div>
            ))}
            {suppliers.length === 0 && <div className="px-2 py-1 text-[11px] text-[#8b86a3]">{t("مفيش موردين لسه — اكتب اسم مورد فوق واضغط «أضف مورد».", "No suppliers yet: type a name above and press Add supplier.")}</div>}
          </div>
        </Card>

        <Card className="flex min-h-0 flex-1 flex-col overflow-hidden p-0">
          <div className="flex flex-none flex-wrap items-end gap-1.5 border-b border-line bg-panel2 px-2 py-1.5">
            <label className="w-[150px]"><span className={LBL}>{t("المورد", "Supplier")}</span>
              <select value={cf.supplier_id} onChange={(e) => setCf({ ...cf, supplier_id: e.target.value })} className={CIN}>
                <option value="">{t("اختار مورد", "Pick a supplier")}</option>
                {suppliers.filter((s) => s.is_active).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select></label>
            <label className="w-[100px]"><span className={LBL}>{t("المبلغ", "Amount")}</span>
              <input value={cf.amount} onChange={(e) => setCf({ ...cf, amount: e.target.value.replace(/[^\d.]/g, "") })} inputMode="decimal" dir="ltr" placeholder="0.00" className={CIN} /></label>
            <label className="w-[110px]"><span className={LBL}>{t("تاريخ المطالبة", "Claim date")}</span>
              <DateInput value={cf.claim_date} onChange={(v) => setCf({ ...cf, claim_date: v })} className={CIN} /></label>
            <label className="w-[110px]"><span className={LBL}>{t("تاريخ الاستحقاق", "Due date")}</span>
              <DateInput value={cf.due_date} onChange={(v) => setCf({ ...cf, due_date: v })} className={CIN} /></label>
            <label className="w-[120px]"><span className={LBL}>{t("البند", "Category")}</span>
              <input value={cf.category} onChange={(e) => setCf({ ...cf, category: e.target.value })} list="claim-cats" className={CIN} />
              <datalist id="claim-cats">{(cats.data ?? []).map((c: any) => <option key={c.id} value={c.name} />)}</datalist></label>
            <label className="min-w-[140px] flex-1"><span className={LBL}>{t("البيان", "Description")}</span>
              <input value={cf.description} onChange={(e) => setCf({ ...cf, description: e.target.value })} className={CIN} /></label>
            <label className="w-[110px]"><span className={LBL}>{t("السداد بـ", "Pay with")}</span>
              <select value={payMethod} onChange={(e) => setPayMethod(e.target.value)} className={CIN}>
                {(methods.data ?? []).map((m: any) => <option key={m.code} value={m.code}>{m.name_ar || m.code}</option>)}
                {!(methods.data ?? []).length && <option value="cash">نقدي</option>}
              </select></label>
            <Btn size="sm" disabled={busy || !cf.supplier_id || !(Number(cf.amount) > 0)} onClick={addClaim}>{t("سجّل مطالبة", "Record claim")}</Btn>
          </div>
          <div className="min-h-0 flex-1 overflow-auto">
            <table className="w-full text-[12px]" style={{ height: "100%" }}>
              <thead className="sticky top-0 z-10">
                <tr className="border-b border-line bg-white text-[11px] text-[#8b86a3]">
                  <th className="px-3 py-2 text-start font-bold">{t("المورد", "Supplier")}</th>
                  <th className="px-3 py-2 text-start font-bold">{t("البيان", "Description")}</th>
                  <th className="px-3 py-2 text-start font-bold">{t("البند", "Category")}</th>
                  <th className="px-3 py-2 text-end font-bold">{t("المبلغ", "Amount")}</th>
                  <th className="px-3 py-2 text-center font-bold">{t("تاريخ المطالبة", "Claim date")}</th>
                  <th className="px-3 py-2 text-center font-bold">{t("الاستحقاق", "Due")}</th>
                  <th className="px-3 py-2 text-center font-bold">{t("الحالة", "Status")}</th>
                  <th className="px-3 py-2 text-center font-bold">{t("المرفق", "File")}</th>
                  <th className="px-3 py-2 text-center font-bold">{t("سداد", "Pay")}</th>
                  <th className="px-3 py-2 text-center font-bold">{t("حذف", "Remove")}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((c) => (
                  <tr key={c.id} className="border-b border-line last:border-0 [&>td]:py-[9px]">
                    <td className="px-3 py-2 font-bold text-ink"><div className="max-w-[150px] truncate">{c.supplier_name}</div></td>
                    <td className="px-3 py-2 text-[#6b6683]"><div className="max-w-[200px] truncate">{c.description || "—"}</div></td>
                    <td className="px-3 py-2 text-[#6b6683]">{c.category || "—"}</td>
                    <td className="num px-3 py-2 text-end font-extrabold text-ink" dir="ltr">{nfmt(c.amount)}</td>
                    <td className="num px-3 py-2 text-center text-[#6b6683]" dir="ltr">{c.claim_date}</td>
                    <td className="num px-3 py-2 text-center text-[#6b6683]" dir="ltr">{c.due_date || "—"}</td>
                    <td className="px-3 py-2 text-center">
                      {badge(c.status)}
                      {c.paid_expense_code && <div className="num mt-0.5 text-[9.5px] text-[#8b86a3]" dir="ltr">{c.paid_expense_code}</div>}
                    </td>
                    <td className="px-3 py-2 text-center">
                      {c.attachment
                        ? <a href={`/api/proxy/supplier-claims/${c.id}/attachment/file`} target="_blank" rel="noreferrer" title={c.attachment.filename}
                             className="text-[10px] font-bold text-ink hover:underline">{t("فتح", "Open")}</a>
                        : <button type="button" disabled={busy} onClick={() => pickFile(c)} title={t("ارفع مرفق", "Attach a file")}
                            className="grid h-6 w-6 place-items-center rounded-md border border-line text-ink hover:bg-panel2">
                            <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M21 11l-8.5 8.5a5 5 0 01-7-7L14 4a3.5 3.5 0 015 5l-8.5 8.5a2 2 0 01-3-3L15 6" /></svg>
                          </button>}
                    </td>
                    <td className="px-3 py-2 text-center">
                      <button type="button" disabled={busy || c.status === "paid"} onClick={() => pay(c)}
                        title={c.status === "paid" ? t("مدفوعة بالفعل", "Already paid") : t("سدد كمصروف", "Pay as an expense")}
                        className={"rounded-lg px-2.5 py-1 text-[10.5px] font-bold " + (c.status === "paid"
                          ? "cursor-not-allowed bg-panel2 text-[#a9a5bd]" : "bg-accent text-white hover:bg-accent")}>
                        {c.status === "paid" ? t("اتدفعت", "Paid") : t("سدد", "Pay")}
                      </button>
                    </td>
                    <td className="px-3 py-2 text-center">
                      <button type="button" disabled={busy || c.status === "paid"} onClick={() => remove(c)}
                        title={c.status === "paid" ? t("مدفوعة — مش بتتحذف", "Paid - cannot be removed") : t("حذف", "Remove")}
                        className="grid h-6 w-6 place-items-center rounded-md border border-line text-[#a23b3b] hover:bg-[#fdf2f2] disabled:opacity-40">
                        <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M4 7h16M9 7V5h6v2M7 7l1 13h8l1-13" /></svg>
                      </button>
                    </td>
                  </tr>
                ))}
                {rows.length === 0 && (
                  <tr><td colSpan={10} className="h-[200px] px-3 text-center align-middle text-[12px] text-[#8b86a3]">
                    {claims.loading ? t("جاري التحميل…", "Loading…") : t(`مفيش مطالبات مسجلة في ${monthName(month)}. سجّل مطالبة من الشريط فوق.`,
                      `No claims recorded in ${monthName(month)}. Record one from the bar above.`)}
                  </td></tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="flex flex-none flex-wrap items-center justify-between gap-3 border-t border-line bg-panel2 px-3 py-2">
            <span className="text-[11px] font-extrabold text-[#8b86a3]">{t(`مطالبات ${monthName(month)} — ${rows.length} مطالبة`, `${monthName(month)} claims - ${rows.length} listed`)}</span>
            <div className="flex flex-wrap items-center gap-4">
              {[[t("مطالبات الشهر", "Claims this month"), nfmt(monthTotal), "rgb(var(--mute))"],
                [t("مدفوع من الشهر", "Paid in month"), nfmt(claims.data?.paid_in_month ?? 0), "#2e7d4f"],
                [t("مفتوح من الشهر", "Open in month"), nfmt(claims.data?.open_in_month ?? 0), "#a97a12"],
                [t("كل المطالبات المفتوحة", "All open claims"), nfmt(openAll), "#a23b3b"]].map(([k, v, c]) => (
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
