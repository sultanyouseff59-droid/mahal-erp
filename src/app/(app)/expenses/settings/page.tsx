"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { latinDigits } from "@/lib/format";
import { Btn, Card, Select, useAsync } from "@/components/ui";
import ExpensesNav from "@/components/ExpensesNav";

/* Expense settings: the numbering prefix, default tax rate and default payment method.
   They are stored on the server. The prefix is used for every new expense code and the tax
   and method pre-fill the «تسجيل مصروف جديد» form. Old expenses keep the code they have. */

export default function ExpenseSettings() {
  const { t, toast, err } = useApp();
  const cur = useAsync<any>(() => api("expense-settings"), []);
  const methods = useAsync<any[]>(() => api("payment-methods"), []);
  const [f, setF] = useState({ prefix: "EXP", tax: "0", method: "cash" });
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (cur.data) setF({ prefix: cur.data.prefix, tax: String(cur.data.tax), method: cur.data.method }); }, [cur.data]);
  const set = (k: string, v: string) => setF((x) => ({ ...x, [k]: v }));
  const taxOk = f.tax !== "" && Number(f.tax) >= 0 && Number(f.tax) <= 100;
  const preOk = /^[A-Za-z0-9-]{1,10}$/.test(f.prefix);
  async function save() {
    setBusy(true);
    try {
      const out = await api("expense-settings", { method: "PUT", body: { prefix: f.prefix, tax: Number(f.tax), method: f.method } });
      setF({ prefix: out.prefix, tax: String(out.tax), method: out.method });
      toast(t("تم حفظ الإعدادات", "Settings saved"));
    } catch (e) { err(e); } finally { setBusy(false); }
  }
  const CIN = "h-[38px] w-full rounded-xl border border-line bg-bg px-3 text-[13px] text-ink outline-none focus:border-accent";
  const L = "mb-1 block text-[11.5px] font-bold text-[#8b86a3]";
  return (
    <div className="flex gap-3 p-3" dir="rtl">
      <ExpensesNav active="settings" />
      <div className="min-w-0 flex-1">
        <h1 className="text-[22px] font-extrabold text-ink">{t("إعدادات المصروفات", "Expense settings")}</h1>
        <p className="mb-3 text-[12px] text-[#8b86a3]">{t("الإعدادات دي بتتطبق فعلاً على أي مصروف جديد.", "These apply to every new expense.")}</p>
        <Card className="max-w-xl p-4">
          <div className="space-y-3">
            <label className="block"><span className={L}>{t("بادئة ترقيم المصروفات", "Numbering prefix")}</span>
              <input dir="ltr" value={f.prefix} onChange={(e) => set("prefix", e.target.value.toUpperCase())} maxLength={10} className={CIN + " num text-end"} />
              <span className="mt-1 block text-[11px] text-[#8b86a3]">{t("الرقم الجاي هيبقى", "Next code looks like")} <b className="num" dir="ltr">{(f.prefix || "EXP")}-{new Date().getFullYear()}-123</b> {t("(المصروفات القديمة بتحتفظ برقمها)", "(old expenses keep their code)")}</span></label>
            <label className="block"><span className={L}>{t("نسبة الضريبة الافتراضية %", "Default tax rate %")}</span>
              <input dir="ltr" inputMode="decimal" value={f.tax} onChange={(e) => set("tax", latinDigits(e.target.value))} className={CIN + " num text-end"} /></label>
            <label className="block"><span className={L}>{t("طريقة الدفع الافتراضية", "Default payment method")}</span>
              <Select value={f.method} onChange={(e) => set("method", e.target.value)}>{(methods.data ?? []).map((x) => <option key={x.code} value={x.code}>{x.name_ar}</option>)}</Select></label>
            {!taxOk && <div className="text-[11.5px] text-[#c9483a]">{t("الضريبة لازم تكون بين 0 و 100", "Tax must be between 0 and 100")}</div>}
            {!preOk && <div className="text-[11.5px] text-[#c9483a]">{t("البادئة حروف إنجليزي أو أرقام أو شرطة، لحد 10", "Prefix: letters, digits or dash, up to 10")}</div>}
            <Btn disabled={busy || !taxOk || !preOk} onClick={save}>{t("حفظ الإعدادات", "Save settings")}</Btn>
          </div>
        </Card>
      </div>
    </div>
  );
}
