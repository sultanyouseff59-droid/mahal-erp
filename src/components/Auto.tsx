"use client";
import { useState, type ReactNode } from "react";
import { api, download, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, Empty, Field, Input, Select, Table, Td, useAsync } from "@/components/ui";
import { dt } from "@/lib/format";

const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/;
/* A timestamp straight from the server used to print as 2026-12-10T23:10:24+00:00. Show it the way
   every other screen shows a time: local shop time, Arabic. */
const short = (v: any): string => typeof v === "string" && ISO.test(v) ? dt(v) : v === null || v === undefined ? "" : typeof v === "object" ? (Array.isArray(v) ? v.map((x) => (typeof x === "object" ? JSON.stringify(x) : String(x))).join("، ").slice(0, 120) : JSON.stringify(v).slice(0, 120)) : typeof v === "boolean" ? (v ? "✓" : "—") : String(v);
const AR: Record<string, string> = { account_id: "رقم الحساب", name_en: "الاسم (EN)", type: "النوع", total_debit: "إجمالي المدين", total_credit: "إجمالي الدائن", balanced: "متوازن", id: "#", number: "الرقم", code: "الكود", name: "الاسم", full_name: "الاسم", username: "المستخدم", email: "البريد", status: "الحالة", date: "التاريخ", created_at: "تاريخ الإنشاء", day: "اليوم", month: "الشهر", period: "الفترة", note: "ملاحظة", notes: "ملاحظات", amount: "المبلغ", total: "الإجمالي", balance: "الرصيد", debit: "مدين", credit: "دائن", account: "الحساب", account_code: "كود الحساب", account_name: "اسم الحساب", description: "البيان", memo: "البيان", revenue: "الإيرادات", cogs: "تكلفة المبيعات", gross_profit: "مجمل الربح", expenses: "المصروفات", net_profit: "صافي الربح", assets: "الأصول", liabilities: "الخصوم", equity: "حقوق الملكية", employee_id: "الموظف", from_date: "من", to_date: "إلى", kind: "النوع", base: "الأساسي", bonus: "مكافأة", deduction: "خصم", advance_deduction: "خصم سلفة", net: "الصافي", rating: "التقييم", cost: "التكلفة", salvage_value: "الخردة", useful_life_months: "العمر (شهور)", book_value: "القيمة الدفترية", accumulated_depreciation: "الإهلاك المتراكم", purchase_date: "تاريخ الشراء", category: "التصنيف", active: "نشط", admin: "مدير", roles: "الأدوار", system: "نظام", permissions: "الصلاحيات", action: "الإجراء", entity: "الكيان", entity_id: "رقم الكيان", ip_address: "العنوان", is_active: "نشط", address: "العنوان", phone: "التليفون", branches: "الفروع", brands: "الماركات", warehouses: "المخازن", on_hand: "الكمية", value: "القيمة", customer: "العميل", supplier: "المورد", customer_name: "العميل", supplier_name: "المورد", due: "المستحق", current: "حالي", sku: "كود الصنف", qty: "الكمية", filename: "الملف", size: "الحجم", user_id: "رقم المستخدم", rows: "الصفوف", ok_count: "سليم", error_count: "أخطاء", created: "تم إنشاؤه", present: "حضور", absent: "غياب", late: "تأخير", expected: "المتوقع", counted: "الفعلي", difference: "الفرق", name_ar: "الاسم", method_id: "طريقة الدفع", sales: "المبيعات", refunds: "المرتجعات", lines: "البنود", department: "القسم", employees: "الموظفين", salary: "المرتب", year: "السنة", since: "من", until: "إلى", invoices: "الفواتير" };
const hidden = new Set(["company_id", "hashed_password"]);

export function Auto({ data }: { data: any }) {
  const { t, lang } = useApp(); const H = (k: string) => (lang === "ar" ? AR[k] ?? k : k);
  if (data === null || data === undefined) return <Empty>{t("لا توجد بيانات", "No data")}</Empty>;
  if (Array.isArray(data)) {
    if (data.length === 0) return <Empty>{t("لا توجد بيانات", "No data")}</Empty>;
    if (typeof data[0] !== "object") return <div className="text-sm">{data.join("، ")}</div>;
    const cols = Object.keys(data[0]).filter((k) => !hidden.has(k)).slice(0, 10);
    return <Table head={cols.map(H)}>{data.slice(0, 500).map((r, i) => <tr key={i}>{cols.map((c) => { const sv = short(r[c]); return <Td key={c} className={/^-?[\d,]+(\.\d+)?$/.test(sv) ? "num" : ""}><span className="text-sm">{sv}</span></Td>; })}</tr>)}</Table>;
  }
  if (typeof data === "object") {
    const ents = Object.entries(data);
    const arrs = ents.filter(([, v]) => Array.isArray(v) && v.length && typeof v[0] === "object");
    const rest = ents.filter(([, v]) => !(Array.isArray(v) && v.length && typeof v[0] === "object"));
    return <div className="space-y-4">
      {rest.length > 0 && <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{rest.map(([k, v]) => <div key={k} className="rounded-xl bg-panel2 p-3"><div className="text-xs text-mute">{H(k)}</div><div className="num break-words text-sm font-bold">{short(v)}</div></div>)}</div>}
      {arrs.map(([k, v]) => <div key={k}><div className="mb-1 text-sm font-bold">{H(k)}</div><Auto data={v} /></div>)}</div>;
  }
  return <div>{String(data)}</div>;
}

export function Report({ title, path, query, xlsx, children }: { title: string; path: string; query?: Record<string, string>; xlsx?: [string, string]; children?: ReactNode }) {
  const { t, err } = useApp();
  const d = useAsync<any>(() => api(path, { query }), [path, JSON.stringify(query ?? {})]);
  return <Card title={title} action={<div className="flex gap-2">{xlsx && <Btn size="sm" kind="soft" onClick={() => download(xlsx[0], xlsx[1], query).catch(err)}>Excel</Btn>}<Btn size="sm" kind="ghost" onClick={d.reload}>{t("تحديث", "Refresh")}</Btn></div>}>
    {children}{d.loading && !d.data ? <div className="p-4 text-mute">...</div> : d.error ? <div className="text-bad">{d.error}</div> : <Auto data={d.data} />}</Card>;
}

export type F = { k: string; label: string; type?: "text" | "number" | "date" | "month" | "select" | "check"; options?: [string, string][]; req?: boolean; def?: string };
export function Form({ fields, submit, button, onDone }: { fields: F[]; submit: (v: Record<string, any>) => Promise<any>; button: string; onDone?: () => void }) {
  const { t, toast } = useApp();
  const init = () => Object.fromEntries(fields.map((f) => [f.k, f.def ?? (f.type === "check" ? false : "")]));
  const [v, setV] = useState<Record<string, any>>(init()); const [busy, setBusy] = useState(false);
  async function go() {
    for (const f of fields) if (f.req && (v[f.k] === "" || v[f.k] === undefined)) { toast(t(`املأ: ${f.label}`, `Fill: ${f.label}`), "bad"); return; }
    const o: Record<string, any> = {};
    for (const f of fields) { const x = v[f.k]; if (x === "" || x === undefined) continue; o[f.k] = f.type === "number" ? Number(x) : x; }
    setBusy(true);
    try { await submit(o); toast(t("تم الحفظ", "Saved")); setV(init()); onDone?.(); } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }
  return <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
    {fields.map((f) => <Field key={f.k} label={f.label}>
      {f.type === "select" ? <Select value={v[f.k]} onChange={(e) => setV({ ...v, [f.k]: e.target.value })}><option value="">-</option>{(f.options ?? []).map(([a, b]) => <option key={a} value={a}>{b}</option>)}</Select>
        : f.type === "check" ? <input type="checkbox" checked={!!v[f.k]} onChange={(e) => setV({ ...v, [f.k]: e.target.checked })} />
        : <Input type={f.type === "date" ? "date" : f.type === "month" ? "month" : "text"} inputMode={f.type === "number" ? "decimal" : undefined} value={v[f.k]} onChange={(e) => setV({ ...v, [f.k]: f.type === "number" ? e.target.value.replace(/[^0-9.\-]/g, "") : e.target.value })} />}</Field>)}
    <div className="flex items-end"><Btn disabled={busy} onClick={go}>{button}</Btn></div></div>;
}

export function Tabs({ tabs, children }: { tabs: [string, string][]; children: (k: string) => ReactNode }) {
  const [k, setK] = useState(tabs[0][0]);
  return <div><div className="mb-4 flex flex-wrap gap-2">{tabs.map(([a, b]) => <button key={a} onClick={() => setK(a)} className={"rounded-xl px-4 py-2 text-sm font-bold " + (k === a ? "bg-accent text-accentink" : "bg-panel2 text-ink")}>{b}</button>)}</div><div key={k}>{children(k)}</div></div>;
}
