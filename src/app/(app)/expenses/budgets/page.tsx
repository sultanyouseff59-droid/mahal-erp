"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, useAsync } from "@/components/ui";
import ExpensesNav from "@/components/ExpensesNav";

/* الميزانيات التقديرية: a spending limit per category per month.
   A budget is a plan, never a posting: it moves no money and it is only ever compared with
   the month's posted expense rows - the same rows the dashboard and the reports read.
   A category with no budget gets no line and no invented target. Removing a budget removes
   the limit and its warning; the expenses stay exactly as they were posted. */

const nfmt = (x: number | string) => Number(x || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const monthKey = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
const AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"];
const monthName = (m: string) => {
  const [y, mo] = m.split("-").map(Number);
  return `${AR_MONTHS[(mo || 1) - 1]} ${y}`;
};
const shift = (m: string, by: number) => {
  const [y, mo] = m.split("-").map(Number);
  const d = new Date(y, mo - 1 + by, 1);
  return monthKey(d);
};

/* Same fit as the expenses dashboard: one zoom for the window width and a real height of the
   viewport minus the 62px header, so the table card reaches the bottom edge at every size
   instead of ending mid-screen with a grey band under it. */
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

export default function ExpenseBudgets() {
  const { t, toast, err } = useApp();
  const { z, h } = useFit();
  const [month, setMonth] = useState(monthKey(new Date()));
  const [cat, setCat] = useState("");
  const [amount, setAmount] = useState("");
  const [busy, setBusy] = useState(false);
  const data = useAsync<any>(() => api("expense-budgets", { query: { month } }), [month]);
  const cats = useAsync<any[]>(() => api("expense-categories"), []);
  const lines: any[] = data.data?.lines ?? [];
  const totalBudget = Number(data.data?.total_budget ?? 0);
  const totalSpent = Number(data.data?.total_spent ?? 0);

  async function save(category: string, value: string) {
    if (!category.trim()) return;
    setBusy(true);
    try {
      await api("expense-budgets", { method: "PUT", body: { month, category: category.trim(), amount: value || "0" } });
      toast(t("تم حفظ الميزانية", "Budget saved"));
      if (category === cat) { setCat(""); setAmount(""); }
    } catch (e) { err(e); } finally { setBusy(false); data.reload(); }
  }
  async function remove(category: string) {
    setBusy(true);
    try {
      await api("expense-budgets", { method: "DELETE", query: { month, category } });
      toast(t("تم شيل الميزانية، المصروفات زي ما هي", "Budget removed, the expenses are untouched"));
    } catch (e) { err(e); } finally { setBusy(false); data.reload(); }
  }
  async function copyPrev() {
    setBusy(true);
    try {
      const r: any = await api("expense-budgets/copy", { method: "POST", body: { from_month: shift(month, -1), to_month: month } });
      toast(r.copied?.length ? t(`تم نسخ ${r.copied.length} ميزانية من الشهر السابق`, `${r.copied.length} budgets copied from last month`)
        : t("مفيش ميزانيات تتنسخ من الشهر السابق", "No budgets to copy from last month"));
    } catch (e) { err(e); } finally { setBusy(false); data.reload(); }
  }

  const CIN = "h-[34px] w-full rounded-xl border border-line bg-bg px-2.5 py-0 text-[13px] text-ink outline-none focus:border-accent";
  const stateBadge = (s: string, pct: number | null) => {
    if (s === "over") return <span className="rounded-md bg-[#fdeaea] px-2 py-[2px] text-[10px] font-bold text-[#c0392b]">{t("تجاوز الميزانية", "Over budget")}</span>;
    if (s === "warn") return <span className="rounded-md bg-[#fdf6e3] px-2 py-[2px] text-[10px] font-bold text-[#a97a12]">{t("قارب الحد", "Near limit")}</span>;
    return <span className="rounded-md bg-[#eef8f1] px-2 py-[2px] text-[10px] font-bold text-[#2e7d4f]">{pct === null ? "—" : t("في الحدود", "Within budget")}</span>;
  };

  return (
    <div dir="rtl" style={{ zoom: z, height: h }} className="flex gap-2.5 overflow-hidden p-2.5">
      <ExpensesNav active="budgets" />
      <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-2">
        <div className="flex flex-none flex-wrap items-end justify-between gap-2">
          <div>
            <h1 className="text-[22px] font-extrabold text-ink">{t("الميزانيات التقديرية", "Estimated budgets")}</h1>
            <p className="text-[12px] text-[#8b86a3]">{t("حد شهري لكل بند. الميزانية خطة بس: مش بتحرك فلوس، وبتتقارن بمصروفات الشهر نفسه.",
              "A monthly limit per category. A budget is a plan: it moves no money, and it is compared with that month's own expenses.")}</p>
          </div>
          <div className="flex items-center gap-1.5">
            <button type="button" onClick={() => setMonth(shift(month, -1))} className="grid h-[32px] w-[32px] place-items-center rounded-xl border border-line bg-white text-ink hover:bg-panel2" title={t("الشهر السابق", "Previous month")}>›</button>
            <div className="flex h-[32px] items-center gap-2 rounded-xl border border-line bg-white px-2.5">
              <span className="text-[12.5px] font-extrabold text-ink">{monthName(month)}</span>
              <input type="month" value={month} onChange={(e) => setMonth(e.target.value || month)}
                className="w-[18px] cursor-pointer border-0 bg-transparent p-0 text-[10px] text-[#8b86a3] outline-none" title={t("اختار شهر", "Pick a month")} />
            </div>
            <button type="button" onClick={() => setMonth(shift(month, 1))} className="grid h-[32px] w-[32px] place-items-center rounded-xl border border-line bg-white text-ink hover:bg-panel2" title={t("الشهر الجاي", "Next month")}>‹</button>
            <Btn size="sm" kind="ghost" disabled={busy} onClick={copyPrev}>{t("انسخ ميزانية الشهر السابق", "Copy last month")}</Btn>
          </div>
        </div>

        <div className="grid flex-none grid-cols-2 gap-2 md:grid-cols-4">
          {[
            [t("إجمالي الميزانية", "Total budget"), nfmt(totalBudget), "rgb(var(--accent))"],
            [t("المصروف من البنود اللي ليها ميزانية", "Spent in budgeted categories"), nfmt(totalSpent), "rgb(var(--mute))"],
            [t("الباقي", "Remaining"), nfmt(totalBudget - totalSpent), totalBudget - totalSpent < 0 ? "#c0392b" : "#2e7d4f"],
            [t("عدد البنود اللي ليها ميزانية", "Budgeted categories"), String(lines.length), "rgb(var(--mute))"],
          ].map(([k, v, c]) => (
            <Card key={k as string} className="p-3">
              <div className="text-[11px] font-bold text-[#8b86a3]">{k}</div>
              <div className="num mt-1 text-[19px] font-extrabold" style={{ color: c as string }} dir="ltr">{v}</div>
            </Card>
          ))}
        </div>

        <Card className="flex-none p-2.5">
          <div className="flex flex-wrap items-end gap-2">
            <label className="min-w-[220px] flex-1"><span className="mb-1 block text-[11px] font-bold text-[#8b86a3]">{t("البند", "Category")}</span>
              <input value={cat} onChange={(e) => setCat(e.target.value)} list="budget-cats" placeholder={t("اختار بند أو اكتب اسمه", "Pick a category or type its name")} className={CIN} />
              <datalist id="budget-cats">{(cats.data ?? []).map((c: any) => <option key={c.id} value={c.name} />)}</datalist></label>
            <label className="w-[170px]"><span className="mb-1 block text-[11px] font-bold text-[#8b86a3]">{t("مبلغ الميزانية", "Budget amount")}</span>
              <input value={amount} onChange={(e) => setAmount(e.target.value.replace(/[^\d.]/g, ""))} inputMode="decimal" dir="ltr" placeholder="0.00" className={CIN} /></label>
            <Btn size="sm" disabled={busy || !cat.trim()} onClick={() => save(cat, amount)}>{t("حفظ الميزانية", "Save budget")}</Btn>
          </div>
          <p className="mt-1.5 text-[11px] text-[#8b86a3]">{t("مبلغ صفر بيشيل الميزانية. البنود اللي ملهاش ميزانية مش بتظهر هنا خالص.",
            "A zero amount removes the budget. Categories without a budget do not appear here at all.")}</p>
        </Card>

        <Card className="flex min-h-0 flex-1 flex-col overflow-hidden p-0">
          <div className="min-h-0 flex-1 overflow-auto">
            <table className="w-full text-[12px]" style={{ height: "100%" }}>
              <thead className="sticky top-0 z-10">
                <tr className="border-b border-line bg-panel2 text-[11px] text-[#8b86a3]">
                  <th className="px-3 py-2 text-start font-bold">{t("البند", "Category")}</th>
                  <th className="px-3 py-2 text-end font-bold">{t("الميزانية", "Budget")}</th>
                  <th className="px-3 py-2 text-end font-bold">{t("المصروف", "Spent")}</th>
                  <th className="px-3 py-2 text-end font-bold">{t("الباقي", "Remaining")}</th>
                  <th className="w-[220px] px-3 py-2 text-start font-bold">{t("الاستخدام", "Usage")}</th>
                  <th className="px-3 py-2 text-center font-bold">{t("الحالة", "Status")}</th>
                  <th className="px-3 py-2 text-center font-bold">{t("حذف", "Remove")}</th>
                </tr>
              </thead>
              <tbody>
                {lines.map((r) => {
                  const pct = r.pct === null ? 0 : Number(r.pct);
                  const over = pct >= 100;
                  return (
                    <tr key={r.category} className="border-b border-line last:border-0 [&>td]:py-[10px]">
                      <td className="px-3 py-2 font-bold text-ink">{r.category}</td>
                      <td className="px-3 py-2 text-end">
                        <input defaultValue={String(Number(r.budget))} inputMode="decimal" dir="ltr"
                          onBlur={(e) => { const v = e.target.value.replace(/[^\d.]/g, ""); if (v !== String(Number(r.budget))) save(r.category, v); }}
                          className="num h-[28px] w-[110px] rounded-lg border border-line bg-bg px-2 text-end text-[12px] font-bold text-ink outline-none focus:border-accent" />
                      </td>
                      <td className="num px-3 py-2 text-end font-extrabold text-ink" dir="ltr">{nfmt(r.spent)}</td>
                      <td className="num px-3 py-2 text-end font-bold" dir="ltr" style={{ color: Number(r.remaining) < 0 ? "#c0392b" : "#2e7d4f" }}>{nfmt(r.remaining)}</td>
                      <td className="px-3 py-2">
                        <div className="flex items-center gap-2">
                          <div className="h-[7px] flex-1 overflow-hidden rounded-full bg-panel2">
                            <div className="h-full rounded-full" style={{ width: `${Math.min(100, pct)}%`, background: over ? "#c0392b" : pct >= 90 ? "#d9a520" : "rgb(var(--accent))" }} />
                          </div>
                          <span className="num w-[46px] text-[11px] font-bold text-[#6b6683]" dir="ltr">{r.pct === null ? "—" : `${pct}%`}</span>
                        </div>
                      </td>
                      <td className="px-3 py-2 text-center">{stateBadge(r.state, r.pct)}</td>
                      <td className="px-3 py-2 text-center">
                        <button type="button" disabled={busy} onClick={() => remove(r.category)} title={t("شيل الميزانية", "Remove budget")}
                          className="grid h-6 w-6 place-items-center rounded-md border border-line text-[#a23b3b] hover:bg-[#fdf2f2]">
                          <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M4 7h16M9 7V5h6v2M7 7l1 13h8l1-13" /></svg>
                        </button>
                      </td>
                    </tr>
                  );
                })}
                {lines.length === 0 && (
                  <tr><td colSpan={7} className="h-[220px] px-3 text-center align-middle text-[12px] text-[#8b86a3]">
                    {data.loading ? t("جاري التحميل…", "Loading…") : t("مفيش ميزانيات لسه في الشهر ده. حدد بند ومبلغ فوق، أو انسخ ميزانية الشهر السابق.",
                      "No budgets for this month yet. Pick a category and an amount above, or copy last month's budgets.")}
                  </td></tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="flex flex-none flex-wrap items-center justify-between gap-3 border-t border-line bg-panel2 px-3 py-2">
            <span className="text-[11px] font-extrabold text-[#8b86a3]">{t("إجمالي البنود اللي ليها ميزانية", "Total of the budgeted categories")}</span>
            <div className="flex flex-wrap items-center gap-4">
              {[[t("الميزانية", "Budget"), nfmt(totalBudget), "rgb(var(--accent))"],
                [t("المصروف", "Spent"), nfmt(totalSpent), "rgb(var(--mute))"],
                [t("الباقي", "Remaining"), nfmt(totalBudget - totalSpent), totalBudget - totalSpent < 0 ? "#c0392b" : "#2e7d4f"]].map(([k, v, c]) => (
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
