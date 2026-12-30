"use client";
import { DateInput } from "@/components/DateInput";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { dayLocal, n, today } from "@/lib/format";
import { useAsync } from "@/components/ui";
import { EditDoc, useIsAdmin } from "@/components/Correct";
import { useRowNav } from "@/lib/rowNav";

const mStart = () => today().slice(0, 8) + "01";
const f = (v: unknown) => Number(v ?? 0).toLocaleString("en-US", { maximumFractionDigits: 2 });   // plain numbers, no currency text
const dmy = (s: string) => { const d = new Date(s); return isNaN(+d) ? s : d.toLocaleDateString("en-GB"); };
const hm = (s: string) => { const d = new Date(s); return isNaN(+d) ? "" : d.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" }); };
const MC = "grid grid-cols-[2.5rem_6rem_5rem_7rem_6rem_7rem_1fr_9rem] items-center";
const DC = "grid grid-cols-[2rem_7rem_2fr_3.2rem_4.5rem_5rem_5rem_5.5rem_5rem] items-center";
const H = "border-s border-[#c4c4d4] px-1 text-center";
const IN = "h-5 rounded-sm border border-[#9a9ab0] bg-white px-1 text-[11px] text-black";
const pos = (v: any) => (n(v) < 0 ? "text-red-700" : "");

export default function SalesReport() {
  const { t, warehouseId } = useApp();
  const [from, setFrom] = useState(mStart());
  const [to, setTo] = useState(today());
  const [pay, setPay] = useState<"all" | "cash" | "credit">("all");
  const [cust, setCust] = useState("");
  const [num, setNum] = useState("");
  const [emp, setEmp] = useState<string>("");   // فلتر الموظف: مين باع
  const staff = useAsync<any[]>(() => api("users").catch(() => []), []);
  const [editId, setEditId] = useState<number | null>(null);
  const admin = useIsAdmin();
  const tz = -new Date().getTimezoneOffset();  // the day boundaries follow his own clock, not UTC
  const [sel, setSel] = useState<number | null>(null);
  const rep = useAsync<any>(() => api("reports/sales-invoices", { query: { date_from: from || undefined, date_to: to || undefined, warehouse_id: warehouseId ?? undefined, employee_id: emp ? Number(emp) : undefined, limit: 500, tz } }), [from, to, warehouseId, emp]);
  const r = rep.data, T = r?.totals;
  const all: any[] = r?.invoices ?? [];
  const rows = all.filter((i) => (pay === "all" || (pay === "credit" ? n(i.due) > 0 : n(i.due) <= 0)) && (!num.trim() || String(i.number ?? "").toLowerCase().includes(num.trim().toLowerCase())) && (!cust.trim() || (i.customer ?? "").toLowerCase().includes(cust.trim().toLowerCase())));
  useEffect(() => { if (rows.length && !rows.some((i) => i.id === sel)) setSel(rows[0].id); if (!rows.length) setSel(null); }, [rows.length, from, to, pay, cust, num, r]);   // eslint-disable-line react-hooks/exhaustive-deps
  const cur = rows.find((i) => i.id === sel);
  /* wheel over the invoice list, or the arrow keys, walk the selection and the items panel follows */
  const masterRef = useRef<HTMLDivElement | null>(null);
  const selIndex = rows.findIndex((i) => i.id === sel);
  useRowNav({ containerRef: masterRef, count: rows.length, index: selIndex, onIndex: (k) => setSel(rows[k]?.id ?? null) });
  const sum = (k: string) => rows.reduce((a, i) => a + n(i[k]), 0);
  const filtered = pay !== "all" || !!cust.trim() || !!num.trim();
  const d0 = today();
  const week = () => { const d = new Date(); d.setDate(d.getDate() - 6); return dayLocal(d); };
  const quick = (a: string, b: string) => { setFrom(a); setTo(b); };
  // اسم قصير للعمود: أول كلمتين، عشان يبان كامل بدل ما يتقطع
  const shortName = (n2?: string | null) => {
    const parts = String(n2 ?? "").trim().split(/\s+/).filter(Boolean);
    if (!parts.length) return "—";
    return parts.slice(0, 2).join(" ");
  };
  const lbl = (it: any) => [it.name, it.size, it.color].filter(Boolean).join(" · ");
  const qb = "rounded-sm border border-[#9a9ab0] bg-white px-2 py-0 text-[11px] font-semibold text-black hover:bg-panel2";
  return (
    <div className="flex h-[calc(100vh-7rem)] flex-col gap-1 bg-panel2 p-1 text-black" dir="rtl">
      <div className="px-1 text-base font-extrabold text-ink">{t("الفواتير", "Invoices")}</div>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border border-[#c4c4d4] bg-panel2 px-2 py-1 text-[11px] font-semibold text-black">
        <label>{t("من تاريخ", "From")} <DateInput className={IN+" w-32"} value={from} onChange={setFrom} /></label>
        <label>{t("إلى تاريخ", "To")} <DateInput className={IN+" w-32"} value={to} onChange={setTo} /></label>
        <label>{t("رقم الفاتورة", "Invoice no.")} <input dir="ltr" className={IN+" w-32"} placeholder="INV-" value={num} onChange={(e) => setNum(e.target.value)} /></label>
        <label>{t("الحساب", "Account")} <input className={IN+" w-32"} value={cust} onChange={(e) => setCust(e.target.value)} /></label>
        <label data-emp-filter>{t("الموظف", "Employee")}
          <select className={IN+" w-36"} value={emp} onChange={(e) => setEmp(e.target.value)}>
            <option value="">{t("الكل", "All")}</option>
            {(staff.data ?? []).map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
          </select>
        </label>
        <span className="flex items-center gap-2">{t("طريقة السداد", "Payment")}
          {([["all", "الكل", "All"], ["cash", "نقدي", "Cash"], ["credit", "آجل", "Credit"]] as const).map(([k, a, e]) => <label key={k} className="flex items-center gap-1"><input type="radio" name="pay" checked={pay === k} onChange={() => setPay(k)} />{t(a, e)}</label>)}</span>
        <span className="flex gap-1"><button className={qb + " !border-line !font-extrabold"} onClick={() => quick(d0, d0)}>{t("فواتير اليوم", "Today's invoices")}</button><button className={qb} onClick={() => quick(week(), d0)}>{t("7 أيام", "7 days")}</button><button className={qb} onClick={() => quick(mStart(), d0)}>{t("الشهر", "Month")}</button><button className={qb} onClick={() => quick("", "")}>{t("الكل", "All")}</button></span>
        <button className="rounded-sm border border-amber-700/70 bg-amber-400 px-6 py-0.5 text-xs font-extrabold text-black" onClick={() => rep.reload()}>{t("عرض الفواتير", "Show invoices")}</button>
      </div>
      {r && n(T.uncosted_units) > 0 && <div className="border border-amber-400 bg-amber-50 px-2 py-0 text-[11px] font-semibold text-amber-800">{t(`ربح غير كامل: ${f(T.uncosted_units)} قطعة اتباعت بدون تكلفة شراء مسجلة، ربحها فاضي وتكلفتها صفر في الإجمالي.`, `Incomplete profit: ${f(T.uncosted_units)} units sold with no cost on record; blank profit, zero cost in totals.`)}</div>}
      {r && !r.complete && <div className="border border-amber-400 bg-amber-50 px-2 py-0 text-[11px] font-semibold text-amber-800">{t(`معروض آخر ${r.shown} فاتورة من ${r.invoice_count}. ضيّق التاريخ.`, `Showing the latest ${r.shown} of ${r.invoice_count}. Narrow the dates.`)}</div>}
      <div className="flex min-h-0 flex-[3] flex-col overflow-hidden border border-[#9a9ab0] bg-white text-[11px] leading-tight text-black">
        <div className={`${MC} border-b border-[#9a9ab0] bg-panel2 py-0.5 font-bold text-black`}>
          <div className={H}>#</div><div className={H}>{t("التاريخ", "Date")}</div><div className={H}>{t("الوقت", "Time")}</div><div className={H}>{t("رقم الفاتورة", "No.")}</div><div className={H}>{t("نوع الفاتورة", "Type")}</div><div className={H}>{t("إجمالي الفاتورة", "Invoice total")}</div><div className={H}>{t("الحساب", "Account")}</div><div className={H}>{t("الموظف", "Employee")}</div></div>
        <div ref={masterRef} className="min-h-0 flex-1 overflow-y-auto bg-white" data-testid="master">
          {rows.length === 0 && <div className="px-2 py-3 text-center text-mute">{t("مفيش فواتير في الفترة دي", "No invoices in this period")}</div>}
          {rows.map((i, k) => (
            <div key={i.id} role="row" aria-selected={i.id === sel} data-row title={admin ? t("دوس مرتين للتعديل", "Double-click to edit") : undefined} onClick={() => setSel(i.id)} onDoubleClick={() => { setSel(i.id); if (admin) setEditId(i.id); }} className={`${MC} cursor-pointer border-b border-[#d4d4e0] py-px ${i.id === sel ? "bg-[#1fd16a] font-bold text-black" : ""}`}>
              <div className={`${H} num`}>{k + 1}</div><div className={`${H} num`}>{dmy(i.date)}</div><div className={`${H} num`}>{hm(i.date)}</div><div className={`${H} num`}>{i.number}</div><div className={H}>{n(i.due) > 0 ? t("آجل", "Credit") : t("نقدي", "Cash")}</div><div className={`${H} num font-bold`}>{f(i.total)}</div><div className={`${H} truncate`}>{i.customer ?? ""}</div><div className={`${H} truncate text-[10.5px]`} data-seller title={i.seller ?? ""}>{shortName(i.seller)}</div></div>))}
        </div>
        <div className={`${MC} border-t border-[#9a9ab0] bg-panel2 py-0.5 font-extrabold text-black`} data-testid="totals">
          <div className={H} /><div className={H} /><div className={H} /><div className={`${H} num`}>{rows.length}</div><div className={H}>{filtered ? t("إجمالي المعروض", "Shown total") : t("الإجمالي", "Total")}</div><div className={`${H} num`}>{f(sum("total"))}</div><div className={H} /></div>
        {r && <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 border-t border-[#9a9ab0] bg-panel2 px-2 py-1" data-testid="net">
          <span className="font-extrabold">{t("إجمالي الربح (قبل المصاريف)", "Total gross profit (before expenses)")}:</span>
          <b className={`num font-extrabold ${pos(T.gross_profit)}`} dir="ltr">{f(T.gross_profit)}</b>
          {n(T.uncosted_units) > 0 && <b className="text-amber-700">{t("(غير كامل)", "(incomplete)")}</b>}
          <span className="text-[10px] font-normal text-[#555]">{t("بعد الخصومات والمرتجعات وتكلفة البضاعة", "after discounts, returns and cost of goods")}{filtered ? " · " + t("لكل الفترة مش المعروض بس", "whole period, not only the shown rows") : ""}</span></div>}
      </div>
      <div className="flex min-h-0 flex-[2] flex-col overflow-hidden border border-[#9a9ab0] bg-white text-[11px] leading-tight text-black">
        <div className={`${DC} border-b border-[#9a9ab0] bg-panel2 py-0.5 font-bold text-black`}>
          <div className={H}>#</div><div className={H}>{t("رقم الصنف", "SKU")}</div><div className={H}>{t("اسم الصنف", "Item")}</div><div className={H}>{t("كمية", "Qty")}</div><div className={H}>{t("السعر", "Price")}</div><div className={H}>{t("سعر الجملة (التكلفة)", "Cost")}</div><div className={H}>{t("ربح القطعة", "Profit/piece")}</div><div className={H}>{t("إجمالي ربح الصنف", "Item total profit")}</div><div className={H}>{t("الإجمالي", "Total")}</div></div>
        <div className="min-h-0 flex-1 overflow-y-auto bg-white" data-testid="detail">
          {(cur?.items ?? []).map((it: any, k: number) => (
            <div key={k} className={`${DC} border-b border-[#d4d4e0] py-px ${k === 0 ? "bg-[#1fd16a] font-bold text-black" : ""}`}>
              <div className={`${H} num`}>{k + 1}</div><div className={`${H} num`}>{it.sku}</div><div className={`${H} truncate`}>{lbl(it)}</div><div className={`${H} num`}>{f(it.qty)}</div><div className={`${H} num`}>{f(it.price_unit)}</div>
              <div className={`${H} num`}>{it.cost_unit == null ? "؟" : f(it.cost_unit)}</div><div className={`${H} num`}>{it.cost_unit == null ? "؟" : f(n(it.price_unit) - n(it.cost_unit))}</div><div className={`${H} num`}>{it.profit == null ? "؟" : f(it.profit)}</div><div className={`${H} num`}>{f(it.line_total)}</div></div>))}
        </div>
        {cur && <div className={`${DC} border-t border-[#9a9ab0] bg-panel2 py-0.5 font-extrabold text-black`}>
          <div className={H} /><div className={H} /><div className={H} /><div className={`${H} num`}>{f(cur.items.reduce((a: number, x: any) => a + n(x.qty), 0))}</div><div className={H} /><div className={H} /><div className={H} /><div className={`${H} num`}>{cur.items.some((x: any) => x.profit == null) ? "؟" : f(cur.items.reduce((a: number, x: any) => a + n(x.profit), 0))}</div><div className={`${H} num`}>{f(cur.items.reduce((a: number, x: any) => a + n(x.line_total), 0))}</div></div>}
        {cur && <div className="border-t border-[#c4c4d4] px-2 py-0 text-[#555]">{t(`إجمالي ربح الصنف = ربح القطعة × الكمية. الأرباح دي قبل خصم الفاتورة${n(cur.discount) > 0 ? ` (${f(cur.discount)})` : ""}.`, `Item total profit = profit per piece x quantity, before the invoice discount${n(cur.discount) > 0 ? ` (${f(cur.discount)})` : ""}.`)}</div>}
      </div>
      <EditDoc kind="sales" id={editId} onClose={() => setEditId(null)} onDone={() => { setEditId(null); rep.reload(); }} />
    </div>);
}
