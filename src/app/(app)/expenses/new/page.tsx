"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { latinDigits, n } from "@/lib/format";
import { Btn, Card, Field, Input, Select, useAsync } from "@/components/ui";
import ExpensesNav from "@/components/ExpensesNav";
import { WalletPick, useWallets, walletOf } from "@/components/WalletPick";

/* Recording an expense. Every field here is stored: category, amount, method, beneficiary,
   description, branch, brand, tax rate and whether the money has actually left the treasury.
   A pending expense posts to accounts payable; paying it later moves the payable to cash. */

const KIND: { v: string; ar: string; en: string }[] = [
  { v: "operational", ar: "تشغيلية", en: "Operational" },
  { v: "administrative", ar: "إدارية", en: "Administrative" },
  { v: "staff", ar: "موظفين", en: "Staff" },
  { v: "other", ar: "أخرى", en: "Other" },
];

export default function NewExpense() {
  const { t, toast, err } = useApp();
  const router = useRouter();
  const cats = useAsync<any[]>(() => api("expense-categories"), []);
  const methods = useAsync<any[]>(() => api("payment-methods"), []);
  const branches = useAsync<any[]>(() => api("organization/branches").catch(() => []), []);
  const brands = useAsync<any[]>(() => api("organization/brands").catch(() => []), []);
  const wl = useWallets();
  const [f, setF] = useState({ title: "", category: "", amount: "", m: "cash", w: "", who: "", note: "", tax: "0", kind: "operational", branch: "", brand: "", paid: "paid" });
  const defs = useAsync<any>(() => api("expense-settings").catch(() => null), []);
  useEffect(() => { // the shop's defaults pre-fill the form once
    if (defs.data) setF((x) => ({ ...x, tax: String(defs.data.tax), m: defs.data.method }));
  }, [defs.data]);
  const [printAfter, setPrintAfter] = useState(false);
  useEffect(() => { try { setPrintAfter(localStorage.getItem("mam_exp_print_after") === "1"); } catch {} }, []);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<any>(null);
  const set = (k: string, v: string) => setF((x) => ({ ...x, [k]: v }));

  async function save() {
    setBusy(true);
    try {
      const body: any = {
        title: f.title.trim(),
        category: f.category.trim() || null,
        amount: n(f.amount).toFixed(2),
        payment_method_code: f.m,
        beneficiary: f.who.trim() || null,
        note: f.note.trim() || null,
        kind: f.kind,
        pay_status: f.paid,
        tax_rate: f.tax ? Number(f.tax) : 0,
        branch_id: f.branch ? Number(f.branch) : null,
        brand_id: f.brand ? Number(f.brand) : null,
        ...walletOf(f.m, f.w, wl.defId),
      };
      const out = await api("expenses", { method: "POST", body });
      setSaved(out);
      if (printAfter) window.open(`/print/expenses/${out.id}`, "_blank");
      cats.reload();
      toast(t("تم تسجيل المصروف", "Expense recorded"));
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  const CIN = "h-[36px] w-full min-w-0 rounded-xl border border-line bg-bg px-2 py-0 text-[12.5px] text-ink outline-none focus:border-accent";
const SEL = "w-full min-w-0 rounded-xl border border-line bg-bg px-1.5 py-[7px] text-[12px] leading-4 text-ink outline-none focus:border-accent";
  const LBL = "block";

  return (
    <div className="flex gap-3 p-3" dir="rtl">
      <ExpensesNav active="new" />
      <div className="min-w-0 flex-1">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-[22px] font-extrabold text-ink">{t("تسجيل مصروف جديد", "New expense")}</h1>
            <p className="text-[12px] text-[#8b86a3]">{t("بيتسجل على بند، وبيتخصم من الخزينة أو المحفظة أو البنك في نفس اللحظة - أو يفضل مستحق للمستفيد.", "Booked to a category and taken from the treasury, wallet or bank immediately - or left owed to the beneficiary.")}</p>
          </div>
          <Btn kind="ghost" onClick={() => router.push("/expenses")}>{t("رجوع للوحة", "Back to dashboard")}</Btn>
        </div>

        {saved ? (
          <Card className="max-w-xl">
            <div className="flex items-center gap-2 text-[15px] font-extrabold text-[#1a9e5f]">
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><path d="M20 6L9 17l-5-5" /></svg>
              {t("تم تسجيل المصروف", "Expense recorded")}
            </div>
            <div className="mt-2 space-y-1 text-[13px] text-ink">
              <div>{t("رقم المصروف", "Expense no.")}: <span className="num font-bold" dir="ltr">{saved.code || saved.id}</span></div>
              <div>{t("المبلغ", "Amount")}: <span className="num font-bold" dir="ltr">{saved.amount}</span></div>
              <div>{t("الحالة", "Status")}: <b>{saved.pay_status === "paid" ? t("مدفوع", "Paid") : saved.pay_status === "approved" ? t("معتمد — مستحق للسداد", "Approved - due") : t("معلّق — مستني موافقة", "Pending - waiting for approval")}</b></div>
            </div>
            <div className="mt-3 flex gap-2">
              <Btn size="sm" onClick={() => window.open(`/print/expenses/${saved.id}`, "_blank")}>{t("طباعة السند A4", "Print A4 voucher")}</Btn>
              <Btn size="sm" kind="ghost" onClick={() => { setSaved(null); setF({ ...f, title: "", amount: "", who: "", note: "" }); }}>{t("مصروف آخر", "Another expense")}</Btn>
              <Btn size="sm" kind="ghost" onClick={() => router.push("/expenses")}>{t("لوحة المصروفات", "Dashboard")}</Btn>
            </div>
          </Card>
        ) : (
          <div className="grid gap-3 xl:grid-cols-[1.6fr_1fr]">
            <Card className="p-3">
              <div className="grid grid-cols-3 gap-2">
                <label className={"col-span-2 " + LBL}><span className="mb-1 block text-[11px] font-bold text-[#8b86a3]">{t("بيان المصروف", "Description")}</span>
                  <input value={f.title} onChange={(e) => set("title", e.target.value)} placeholder={t("مثال: فاتورة كهرباء شهر ديسمبر", "e.g. December electricity bill")} className={CIN} /></label>
                <label className={LBL}><span className="mb-1 block text-[11px] font-bold text-[#8b86a3]">{t("المبلغ", "Amount")}</span>
                  <input dir="ltr" inputMode="decimal" value={f.amount} onChange={(e) => set("amount", latinDigits(e.target.value))} placeholder={t("اكتب المبلغ", "Enter amount")} className={CIN + " num text-end placeholder:text-[11px]"} /></label>
              </div>
              <div className="mt-2 grid grid-cols-3 gap-2">
                <label className={LBL}><span className="mb-1 block text-[11px] font-bold text-[#8b86a3]">{t("البند", "Category")}</span>
                  <input list="cats26" value={f.category} onChange={(e) => set("category", e.target.value)} placeholder={t("اختار أو اكتب بند", "Pick or type")} className={CIN} />
                  <datalist id="cats26">{(cats.data ?? []).map((c) => <option key={c.id} value={c.name} />)}</datalist></label>
                <label className={LBL}><span className="mb-1 block text-[11px] font-bold text-[#8b86a3]">{t("النوع", "Type")}</span>
                  <Select value={f.kind} onChange={(e) => set("kind", e.target.value)} className={SEL}>{KIND.map((k) => <option key={k.v} value={k.v}>{t(k.ar, k.en)}</option>)}</Select></label>
                <label className={LBL}><span className="mb-1 block text-[11px] font-bold text-[#8b86a3]">{t("ضريبة %", "Tax %")}</span>
                  <input dir="ltr" inputMode="decimal" value={f.tax} onChange={(e) => set("tax", latinDigits(e.target.value))} className={CIN + " num text-end"} /></label>
              </div>
              <div className="mt-2 grid grid-cols-3 gap-2">
                <label className={LBL}><span className="mb-1 block text-[11px] font-bold text-[#8b86a3]">{t("طريقة الدفع", "Paid by")}</span>
                  <Select value={f.m} onChange={(e) => set("m", e.target.value)} className={SEL}>{(methods.data ?? []).map((x) => <option key={x.code} value={x.code}>{x.name_ar}</option>)}</Select></label>
                <label className={LBL}><span className="mb-1 block text-[11px] font-bold text-[#8b86a3]">{t("المستفيد", "Beneficiary")}</span>
                  <input value={f.who} onChange={(e) => set("who", e.target.value)} placeholder={t("اسم المستفيد", "Name")} className={CIN} /></label>
                <label className={LBL}><span className="mb-1 block text-[11px] font-bold text-[#8b86a3]">{t("الفرع", "Branch")}</span>
                  <Select value={f.branch} onChange={(e) => set("branch", e.target.value)} className={SEL}><option value="">{t("كل الفروع", "All branches")}</option>{(branches.data ?? []).map((b) => <option key={b.id} value={b.id}>{b.name_ar || b.name}</option>)}</Select></label>
              </div>
              {f.m === "vodafone_cash" && <div className="mt-2"><WalletPick list={wl.list} defId={wl.defId} value={f.w} onChange={(v) => set("w", v)} className="w-full" /></div>}
              <div className="mt-2 grid grid-cols-2 gap-2">
                <label className={LBL}><span className="mb-1 block text-[11px] font-bold text-[#8b86a3]">{t("الماركة", "Brand")}</span>
                  <Select value={f.brand} onChange={(e) => set("brand", e.target.value)} className={SEL}><option value="">{t("كل الماركات", "All brands")}</option>{(brands.data ?? []).map((b) => <option key={b.id} value={b.id}>{b.name_ar || b.name}</option>)}</Select></label>
                <label className={LBL}><span className="mb-1 block text-[11px] font-bold text-[#8b86a3]">{t("ملاحظات", "Notes")}</span>
                  <input value={f.note} onChange={(e) => set("note", e.target.value)} placeholder={t("اختياري", "Optional")} className={CIN} /></label>
              </div>
            </Card>

            <div className="space-y-3">
              <Card className="p-3">
                <div className="mb-1.5 text-[13px] font-extrabold text-ink">{t("الدفع", "Payment")}</div>
                {[["paid", t("مدفوع الآن - يتخصم من الخزينة", "Paid now - leaves the treasury"), t("يتسجل مدفوع ويتخصم من الرصيد فوراً", "Booked as paid, deducted immediately")],
                  ["pending", t("يحتاج موافقة", "Needs approval"), t("يفضل في دورة الموافقات لحد ما يعتمده المسؤول، وبعدها يتحوّل لمستحق للسداد", "Waits in the approval cycle until it is approved, then becomes due")]].map(([v, ar, en]) => (
                  <label key={v} className={"mb-1.5 flex cursor-pointer items-start gap-2 rounded-xl border p-2 " + (f.paid === v ? "border-accent bg-accent/5" : "border-line")}>
                    <input type="radio" name="pay" checked={f.paid === v} onChange={() => set("paid", v)} className="mt-0.5" />
                    <span><span className="block text-[12.5px] font-bold text-ink">{t(ar, en)}</span>
                      <span className="block text-[10.5px] text-[#8b86a3]">{v === "paid" ? t("مدفوع", "Paid") : t("معلّق — مستني موافقة", "Pending - waiting for approval")}</span></span>
                  </label>
                ))}
                <label className="mb-1.5 flex cursor-pointer items-center gap-2 rounded-xl border border-line px-2 py-1.5">
                  <input type="checkbox" checked={printAfter}
                    onChange={(e) => { setPrintAfter(e.target.checked); try { localStorage.setItem("mam_exp_print_after", e.target.checked ? "1" : "0"); } catch {} }} />
                  <span className="text-[12px] font-bold text-ink">{t("اطبع بعد الحفظ", "Print after saving")}</span>
                  <span className="text-[10px] text-[#8b86a3]">{t("(سند A4 — والاختيار بيتفضل محفوظ)", "(A4 voucher - the choice is remembered)")}</span>
                </label>
                <Btn className="mt-1 w-full" disabled={busy || !f.title.trim() || n(f.amount) <= 0} onClick={save}>{t("حفظ المصروف", "Save expense")}</Btn>
                <p className="mt-1.5 text-[10.5px] leading-4 text-[#8b86a3]">{t("المصروف المسجل مينفعش يتعدل بصمت: التعديل أو الحذف بيكون بقيد عكس ظاهر في سجل التدقيق.", "A posted expense cannot be silently edited: changes go through a visible reversal entry in the audit log.")}</p>
              </Card>
              <Card className="p-3">
                <div className="mb-1 text-[13px] font-extrabold text-ink">{t("بنودك", "Your categories")}</div>
                {(cats.data ?? []).length === 0
                  ? <p className="text-[11.5px] text-[#8b86a3]">{t("مفيش بنود لسه - اكتب اسم البند فوق وهو بيتحفظ مع المصروف. تقدر تديرهم من صفحة البنود.", "No categories yet - type one above and it is stored with the expense. Manage them on the categories page.")}</p>
                  : <div className="flex flex-wrap gap-1">{(cats.data ?? []).slice(0, 12).map((c) => <button key={c.id} type="button" onClick={() => set("category", c.name)} className="rounded-full bg-panel2 px-2 py-0.5 text-[10.5px] font-bold text-ink hover:bg-panel2">{c.name}</button>)}</div>}
                <button type="button" onClick={() => router.push("/expenses/categories")} className="mt-2 text-[11px] font-bold text-ink">{t("إدارة البنود ←", "Manage categories →")}</button>
              </Card>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
