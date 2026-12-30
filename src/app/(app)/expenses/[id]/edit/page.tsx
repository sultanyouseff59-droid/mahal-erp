"use client";
import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { latinDigits, n } from "@/lib/format";
import { Btn, Card, Select, useAsync } from "@/components/ui";
import ExpensesNav from "@/components/ExpensesNav";

/* Editing a posted expense. The old row is reversed and the corrected one is posted in one
   transaction, so the treasury, payables and P&L all move with it; the audit log keeps the
   before and after values with who and when. Nothing is erased. */

const KIND = [
  { v: "operational", ar: "تشغيلية", en: "Operational" },
  { v: "administrative", ar: "إدارية", en: "Administrative" },
  { v: "staff", ar: "موظفين", en: "Staff" },
  { v: "other", ar: "أخرى", en: "Other" },
];

export default function EditExpense() {
  const { id } = useParams<{ id: string }>();
  const { t, toast, err } = useApp();
  const router = useRouter();
  const one = useAsync<any>(() => api(`expenses/${id}`), [id]);
  const cats = useAsync<any[]>(() => api("expense-categories"), []);
  const methods = useAsync<any[]>(() => api("payment-methods"), []);
  const branches = useAsync<any[]>(() => api("organization/branches").catch(() => []), []);
  const brands = useAsync<any[]>(() => api("organization/brands").catch(() => []), []);
  const can = useAsync<any>(() => api("corrections/can").catch(() => ({ admin: false })), []);
  const [f, setF] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const d = one.data;
    if (!d || f) return;
    setF({
      title: d.title ?? "", category: d.category ?? "", amount: String(Number(d.amount)),
      m: d.payment_method_code ?? "cash", who: d.beneficiary ?? "", note: d.note ?? "",
      tax: String(Number(d.tax_rate ?? 0)), kind: d.kind ?? "operational",
      branch: d.branch_id ? String(d.branch_id) : "", brand: d.brand_id ? String(d.brand_id) : "",
      paid: d.pay_status ?? "paid",
    });
  }, [one.data, f]);

  if (one.data && one.data.status === "voided") {
    return (
      <div className="flex gap-3 p-3" dir="rtl">
        <ExpensesNav active="dash" />
        <div className="min-w-0 flex-1">
          <Card className="mx-auto mt-10 max-w-xl p-6 text-center">
            <div className="text-[15px] font-extrabold text-ink">{t("المصروف ده ملغي", "This expense is cancelled")}</div>
            <p className="mt-1 text-[12px] text-[#8b86a3]">{t("المصروف الملغي مبيتعدلش. سجّل مصروف جديد بدل منه.", "A cancelled expense cannot be edited. Record a new one instead.")}</p>
            <Btn size="sm" className="mt-3" onClick={() => router.push("/expenses/list")}>{t("رجوع للقائمة", "Back to the list")}</Btn>
          </Card>
        </div>
      </div>
    );
  }

  const set = (k: string, v: string) => setF((x: any) => ({ ...x, [k]: v }));
  const CIN = "h-[36px] w-full min-w-0 rounded-xl border border-line bg-bg px-2 py-0 text-[12.5px] text-ink outline-none focus:border-accent";
  const SEL = "w-full min-w-0 rounded-xl border border-line bg-bg px-1.5 py-[7px] text-[12px] leading-4 text-ink outline-none focus:border-accent";
  const L = "mb-1 block text-[11px] font-bold text-[#8b86a3]";

  async function save() {
    setBusy(true);
    try {
      const body = {
        title: f.title.trim(), category: f.category.trim() || null, amount: n(f.amount).toFixed(2),
        payment_method_code: f.m, beneficiary: f.who.trim() || null, note: f.note.trim() || null,
        kind: f.kind, pay_status: f.paid, tax_rate: f.tax ? Number(f.tax) : 0,
        branch_id: f.branch ? Number(f.branch) : null, brand_id: f.brand ? Number(f.brand) : null,
      };
      const out = await api(`corrections/expenses/${id}/edit`, { method: "POST", body });
      toast(t("تم تعديل المصروف", "Expense updated"));
      router.push(`/expenses/list?edited=${out.id}`);
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  return (
    <div className="flex gap-3 p-3" dir="rtl">
      <ExpensesNav active="dash" />
      <div className="min-w-0 flex-1">
        <div className="mb-2 flex flex-wrap items-end justify-between gap-2">
          <div>
            <h1 className="text-[22px] font-extrabold text-ink">{t("تعديل مصروف", "Edit expense")}</h1>
            <p className="text-[12px] text-[#8b86a3]">
              {one.data ? <>{t("المصروف", "Expense")} <b className="num" dir="ltr">{one.data.code}</b> — </> : null}
              {t("التعديل بيعكس القيد القديم ويسجل الجديد في نفس اللحظة، والقيم قبل وبعد بتتسجل في سجل التدقيق.",
                 "The edit reverses the old posting and records the corrected one in the same moment, with the before and after values in the audit log.")}
            </p>
          </div>
          <Btn kind="ghost" onClick={() => router.push("/expenses/list")}>{t("رجوع للقائمة", "Back to the list")}</Btn>
        </div>

        {can.data && !can.data.admin ? (
          <Card className="max-w-xl p-5">
            <div className="text-[13px] font-extrabold text-ink">{t("التعديل للمدير فقط", "Only an administrator can edit")}</div>
            <p className="mt-1 text-[12px] text-[#8b86a3]">{t("سجّل دخول بحساب المدير عشان تعدل مصروف مسجل.", "Sign in with the administrator account to edit a posted expense.")}</p>
          </Card>
        ) : !f ? (
          <Card className="max-w-xl p-6 text-center text-[12px] text-mute">{t("بيتم التحميل...", "Loading...")}</Card>
        ) : (
          <Card className="max-w-3xl p-3">
            <div className="grid grid-cols-3 gap-2">
              <label className="col-span-2"><span className={L}>{t("بيان المصروف", "Description")}</span>
                <input value={f.title} onChange={(e) => set("title", e.target.value)} className={CIN} /></label>
              <label><span className={L}>{t("المبلغ", "Amount")}</span>
                <input dir="ltr" inputMode="decimal" value={f.amount} onChange={(e) => set("amount", latinDigits(e.target.value))} className={CIN + " num text-end"} /></label>
            </div>
            <div className="mt-2 grid grid-cols-3 gap-2">
              <label><span className={L}>{t("البند", "Category")}</span>
                <input list="cats32" value={f.category} onChange={(e) => set("category", e.target.value)} className={CIN} />
                <datalist id="cats32">{(cats.data ?? []).map((c) => <option key={c.id} value={c.name} />)}</datalist></label>
              <label><span className={L}>{t("النوع", "Type")}</span>
                <Select value={f.kind} onChange={(e) => set("kind", e.target.value)} className={SEL}>{KIND.map((k) => <option key={k.v} value={k.v}>{t(k.ar, k.en)}</option>)}</Select></label>
              <label><span className={L}>{t("ضريبة %", "Tax %")}</span>
                <input dir="ltr" inputMode="decimal" value={f.tax} onChange={(e) => set("tax", latinDigits(e.target.value))} className={CIN + " num text-end"} /></label>
            </div>
            <div className="mt-2 grid grid-cols-3 gap-2">
              <label><span className={L}>{t("طريقة الدفع", "Paid by")}</span>
                <Select value={f.m} onChange={(e) => set("m", e.target.value)} className={SEL}>{(methods.data ?? []).map((x) => <option key={x.code} value={x.code}>{x.name_ar}</option>)}</Select></label>
              <label><span className={L}>{t("المستفيد", "Beneficiary")}</span>
                <input value={f.who} onChange={(e) => set("who", e.target.value)} className={CIN} /></label>
              <label><span className={L}>{t("الحالة", "Status")}</span>
                <Select value={f.paid} onChange={(e) => set("paid", e.target.value)} className={SEL}>
                  <option value="paid">{t("مدفوع", "Paid")}</option>
                  <option value="approved">{t("معتمد", "Approved")}</option>
                  <option value="pending">{t("معلق", "Pending")}</option>
                </Select></label>
            </div>
            <div className="mt-2 grid grid-cols-3 gap-2">
              <label><span className={L}>{t("الفرع", "Branch")}</span>
                <Select value={f.branch} onChange={(e) => set("branch", e.target.value)} className={SEL}><option value="">{t("كل الفروع", "All branches")}</option>{(branches.data ?? []).map((b) => <option key={b.id} value={b.id}>{b.name_ar || b.name}</option>)}</Select></label>
              <label><span className={L}>{t("الماركة", "Brand")}</span>
                <Select value={f.brand} onChange={(e) => set("brand", e.target.value)} className={SEL}><option value="">{t("كل الماركات", "All brands")}</option>{(brands.data ?? []).map((b) => <option key={b.id} value={b.id}>{b.name_ar || b.name}</option>)}</Select></label>
              <label><span className={L}>{t("ملاحظات", "Notes")}</span>
                <input value={f.note} onChange={(e) => set("note", e.target.value)} className={CIN} /></label>
            </div>
            <div className="mt-3 flex items-center gap-2">
              <Btn disabled={busy || !f.title.trim() || n(f.amount) <= 0} onClick={save}>{t("حفظ التعديل", "Save changes")}</Btn>
              <Btn kind="ghost" onClick={() => router.push(`/print/expenses/${id}`)}>{t("طباعة السند A4", "Print A4 voucher")}</Btn>
            </div>
            <p className="mt-2 text-[10.5px] leading-4 text-[#8b86a3]">
              {t("الحذف مش متاح من هنا: الإلغاء بيكون بقيد عكس ظاهر في سجل التدقيق، مش حذف صامت.",
                 "Delete is not offered here: cancelling goes through a visible reversal entry in the audit log, not a silent delete.")}
            </p>
          </Card>
        )}
      </div>
    </div>
  );
}
