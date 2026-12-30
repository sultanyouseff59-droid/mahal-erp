"use client";
import { DateInput } from "@/components/DateInput";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { latinDigits, n, num, today } from "@/lib/format";
import { Btn, Card, Field, Input, Select, cx, useAsync } from "./ui";

type L = { account: string; debit: string; credit: string };
const TYPES: [string, string, string][] = [["asset", "أصول", "Asset"], ["liability", "التزامات", "Liability"], ["equity", "حقوق ملكية", "Equity"], ["revenue", "إيرادات", "Revenue"], ["expense", "مصروفات", "Expense"]];

/** Admin only: add an account, or post a balanced manual journal entry. Posted entries are never edited. */
export default function ManualAccounting() {
  const { t, lang, toast, err } = useApp();
  const accs = useAsync<any[]>(() => api("accounts"), []);
  const list = (accs.data ?? []).filter((a) => a.code !== "1200" && a.code !== "2000");
  const [a, setA] = useState({ code: "", name_ar: "", type: "expense", parent: "" });
  const [memo, setMemo] = useState(""); const [date, setDate] = useState(today());
  const [ls, setLs] = useState<L[]>([{ account: "", debit: "", credit: "" }, { account: "", debit: "", credit: "" }]);
  const [busy, setBusy] = useState(false);
  const d = ls.reduce((s, x) => s + n(x.debit), 0), c = ls.reduce((s, x) => s + n(x.credit), 0);
  const balanced = Math.abs(d - c) < 0.005 && d > 0;
  const setL = (i: number, p: Partial<L>) => setLs((x) => x.map((y, j) => (j === i ? { ...y, ...p } : y)));
  async function addAccount() {
    try { await api("accounting/accounts", { method: "POST", body: { code: a.code.trim(), name_ar: a.name_ar.trim(), type: a.type, parent_code: a.parent || null } }); toast(t("تم إضافة الحساب", "Account added")); setA({ code: "", name_ar: "", type: "expense", parent: "" }); accs.reload(); } catch (e) { err(e); }
  }
  async function post() {
    setBusy(true);
    try {
      const r = await api<any>("accounting/manual-journal", { method: "POST", body: { entry_date: date, memo: memo.trim(), lines: ls.filter((x) => x.account && (n(x.debit) > 0 || n(x.credit) > 0)).map((x) => ({ account_code: x.account, debit: n(x.debit).toFixed(2), credit: n(x.credit).toFixed(2) })) } });
      toast(t(`تم ترحيل القيد ${r.number}`, `Entry ${r.number} posted`)); setMemo(""); setLs([{ account: "", debit: "", credit: "" }, { account: "", debit: "", credit: "" }]);
    } catch (e) { err(e); } finally { setBusy(false); }
  }
  return (<div className="space-y-4" data-manual-accounting>
    <Card title={t("قيد يدوي", "Manual journal entry")}>
      <div className="mb-3 text-xs text-mute">{t("للأدمن فقط. لازم المدين = الدائن. بعد الترحيل مش بيتعدل (التصحيح بقيد جديد) وبيتسجل في سجل التدقيق. حسابات العملاء والموردين بتتحرك من الفواتير والدفعات بس.", "Admin only. Debit must equal credit. Once posted it is never edited (fix with a new entry) and it is audit-logged. Customer/supplier accounts move only through invoices and payments.")}</div>
      <div className="mb-3 grid gap-2 sm:grid-cols-[10rem_1fr]"><DateInput value={date} onChange={setDate} /><Input aria-label="je-memo" value={memo} onChange={(e) => setMemo(e.target.value)} placeholder={t("البيان (مطلوب)", "Description (required)")} /></div>
      <div className="space-y-2">{ls.map((x, i) => (
        <div key={i} className="grid grid-cols-[1fr_7rem_7rem_1.5rem] items-center gap-2">
          <Select aria-label={`je-acc-${i}`} value={x.account} onChange={(e) => setL(i, { account: e.target.value })}><option value="">{t("اختر الحساب", "Choose account")}</option>{list.map((o) => <option key={o.code} value={o.code}>{o.code} · {lang === "ar" ? o.name_ar : o.name_en}</option>)}</Select>
          <Input aria-label={`je-debit-${i}`} dir="ltr" inputMode="decimal" placeholder={t("مدين", "Debit")} value={x.debit} onChange={(e) => setL(i, { debit: latinDigits(e.target.value), credit: "" })} />
          <Input aria-label={`je-credit-${i}`} dir="ltr" inputMode="decimal" placeholder={t("دائن", "Credit")} value={x.credit} onChange={(e) => setL(i, { credit: latinDigits(e.target.value), debit: "" })} />
          {ls.length > 2 ? <button type="button" onClick={() => setLs((y) => y.filter((_, j) => j !== i))} className="text-mute hover:text-bad">×</button> : <span />}</div>))}</div>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <Btn kind="ghost" size="sm" onClick={() => setLs((x) => [...x, { account: "", debit: "", credit: "" }])}>＋ {t("سطر", "Line")}</Btn>
        <div className={cx("num rounded-xl px-3 py-1.5 text-sm font-bold", balanced ? "bg-ok/15 text-ok" : "bg-warn/15 text-warn")}>{t("مدين", "Debit")} {num(d)} · {t("دائن", "Credit")} {num(c)}</div>
        <Btn className="ms-auto" data-je-post disabled={busy || !balanced || memo.trim().length < 3 || ls.filter((x) => x.account).length < 2} onClick={post}>{t("ترحيل القيد", "Post entry")}</Btn></div>
    </Card>
    <Card title={t("إضافة حساب جديد", "Add an account")}>
      <div className="grid gap-2 sm:grid-cols-[8rem_1fr_10rem_1fr_auto]">
        <Input aria-label="acc-code" dir="ltr" placeholder={t("الكود", "Code")} value={a.code} onChange={(e) => setA({ ...a, code: latinDigits(e.target.value) })} />
        <Input aria-label="acc-name" placeholder={t("اسم الحساب", "Account name")} value={a.name_ar} onChange={(e) => setA({ ...a, name_ar: e.target.value })} />
        <Select value={a.type} onChange={(e) => setA({ ...a, type: e.target.value })}>{TYPES.map(([k, ar, en]) => <option key={k} value={k}>{lang === "ar" ? ar : en}</option>)}</Select>
        <Select value={a.parent} onChange={(e) => setA({ ...a, parent: e.target.value })}><option value="">{t("بدون حساب أب", "No parent")}</option>{list.map((o) => <option key={o.code} value={o.code}>{o.code} · {lang === "ar" ? o.name_ar : o.name_en}</option>)}</Select>
        <Btn data-acc-add disabled={a.code.trim().length < 2 || !a.name_ar.trim()} onClick={addAccount}>{t("إضافة", "Add")}</Btn></div></Card>
  </div>);
}
