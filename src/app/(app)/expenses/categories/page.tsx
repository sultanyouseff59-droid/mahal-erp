"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, useAsync } from "@/components/ui";
import ExpensesNav from "@/components/ExpensesNav";

/* Expense categories: the shop names them. Nothing is seeded, and deactivating never
   deletes - expenses already booked to the name keep their history. */

const KIND: { v: string; ar: string; en: string }[] = [
  { v: "operational", ar: "تشغيلية", en: "Operational" },
  { v: "administrative", ar: "إدارية", en: "Administrative" },
  { v: "staff", ar: "موظفين", en: "Staff" },
  { v: "other", ar: "أخرى", en: "Other" },
];

export default function ExpenseCategories() {
  const { t, toast, err } = useApp();
  const list = useAsync<any[]>(() => api("expense-categories", { query: { include_inactive: 1 } }), []);
  const [name, setName] = useState("");
  const [kind, setKind] = useState("operational");
  const [busy, setBusy] = useState(false);
  const rows: any[] = list.data ?? [];

  async function add() {
    setBusy(true);
    try {
      await api("expense-categories", { method: "POST", body: { name: name.trim(), kind } });
      setName(""); toast(t("تمت إضافة البند", "Category added")); list.reload();
    } catch (e) { err(e); } finally { setBusy(false); }
  }
  async function rename(row: any, v: string) {
    if (!v.trim() || v === row.name) return;
    try { await api(`expense-categories/${row.id}`, { method: "PATCH", body: { name: v.trim(), kind: row.kind, parent_id: row.parent_id } }); toast(t("تم التعديل", "Updated")); }
    catch (e) { err(e); } finally { list.reload(); }
  }
  async function deactivate(row: any) {
    try { await api(`expense-categories/${row.id}`, { method: "DELETE" }); toast(t("تم إيقاف البند", "Category deactivated")); }
    catch (e) { err(e); } finally { list.reload(); }
  }

  const CIN = "h-[34px] w-full rounded-xl border border-line bg-bg px-2.5 py-0 text-[13px] text-ink outline-none focus:border-accent";
  const SEL = "w-full rounded-xl border border-line bg-bg px-2 py-[6px] text-[12.5px] leading-4 text-ink outline-none focus:border-accent";
  return (
    <div className="flex gap-3 p-3" dir="rtl">
      <ExpensesNav active="cats" />
      <div className="min-w-0 flex-1">
        <div className="mb-2">
          <h1 className="text-[22px] font-extrabold text-ink">{t("بنود وتصنيفات المصروفات", "Expense categories")}</h1>
          <p className="text-[12px] text-[#8b86a3]">{t("مفيش قائمة جاهزة: انت اللي بتسمي البنود. تقدر توقف بند من غير ما يتشال من المصروفات القديمة.", "No fixed list: you name the categories. Deactivating one keeps it on the expenses already booked to it.")}</p>
        </div>
        <Card className="mb-3 p-3">
          <div className="flex flex-wrap items-end gap-2">
            <label className="min-w-[220px] flex-1"><span className="mb-1 block text-[11px] font-bold text-[#8b86a3]">{t("اسم البند", "Category name")}</span>
              <input value={name} onChange={(e) => setName(e.target.value)} placeholder={t("مثال: إيجار، مرتبات، كهرباء", "e.g. Rent, Salaries, Electricity")} className={CIN} /></label>
            <label className="w-[150px]"><span className="mb-1 block text-[11px] font-bold text-[#8b86a3]">{t("النوع", "Type")}</span>
              <select value={kind} onChange={(e) => setKind(e.target.value)} className={SEL}>{KIND.map((k) => <option key={k.v} value={k.v}>{t(k.ar, k.en)}</option>)}</select></label>
            <Btn size="sm" disabled={busy || !name.trim()} onClick={add}>{t("إضافة بند", "Add category")}</Btn>
          </div>
        </Card>
        <Card className="p-0">
          <table className="w-full text-[12.5px]">
            <thead className="bg-panel2 text-[11px] text-[#8b86a3]"><tr>
              <th className="px-3 py-2 text-start font-bold">{t("البند", "Category")}</th>
              <th className="px-2 py-2 text-start font-bold">{t("النوع", "Type")}</th>
              <th className="px-2 py-2 text-center font-bold">{t("الحالة", "State")}</th>
              <th className="px-3 py-2 text-end font-bold">{t("إجراء", "Action")}</th>
            </tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="border-t border-line">
                  <td className="px-3 py-1.5"><input defaultValue={r.name} onBlur={(e) => rename(r, e.target.value)} className={CIN + " max-w-[240px]"} /></td>
                  <td className="px-2 py-1.5 text-[#6b6683]">{t(KIND.find((k) => k.v === r.kind)?.ar ?? r.kind, KIND.find((k) => k.v === r.kind)?.en ?? r.kind)}</td>
                  <td className="px-2 py-1.5 text-center">
                    <span className={"inline-block rounded-md px-2 py-[2px] text-[10px] font-bold " + (r.is_active ? "bg-[#e7f7ee] text-[#1a9e5f]" : "bg-panel2 text-[#8b86a3]")}>{r.is_active ? t("نشط", "Active") : t("موقوف", "Inactive")}</span>
                  </td>
                  <td className="px-3 py-1.5 text-end">
                    {r.is_active && <button type="button" onClick={() => deactivate(r)} className="text-[11px] font-bold text-[#c9483a]">{t("إيقاف", "Deactivate")}</button>}
                  </td>
                </tr>
              ))}
              {rows.length === 0 && <tr><td colSpan={4} className="py-8 text-center text-[12px] text-mute">{t("لسه مفيش بنود. اكتب أول بند فوق.", "No categories yet. Add the first one above.")}</td></tr>}
            </tbody>
          </table>
        </Card>
      </div>
    </div>
  );
}
