"use client";
import { MethodLabel } from "./PayIcon";
import { MahalPrintMark, DevCredit } from "./Brand";
import { useEffect, useState } from "react";
import { useApp } from "@/lib/ctx";
import { InvoiceDesign, useInvoiceDesign } from "@/lib/invoiceDesign";

const nf = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const qf = new Intl.NumberFormat("en-US", { maximumFractionDigits: 3 });
export const fx = (v: unknown) => nf.format(Number(v ?? 0));
export const fq = (v: unknown) => qf.format(Number(v ?? 0));
export const fdate = (s?: string | Date | null) => { const d = s ? new Date(s) : new Date(); if (isNaN(+d)) return String(s ?? ""); const p = (x: number) => String(x).padStart(2, "0"); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`; };

export type SheetLine = { name: string; color?: string; size?: string; sku?: string; qty: number; price: number; total: number; listPrice?: number; discAmt?: number; discPct?: number };
export type SheetPay = { label: string; amount: number; code?: string };
export type SheetReturn = { label: string; amount: number };
export type SheetData = { title: string; cashier?: string; number?: string; company: string; date?: string; customer?: string; customerPhone?: string; vip?: boolean; note?: string; lines: SheetLine[]; discount?: number; discountPct?: number; dueDate?: string; total: number; payments: SheetPay[]; banner?: string; footer?: string; unpaidNote?: string; partyLabel?: { name: string; phone: string };
  /* المرتجع: الفاتورة المردودة كلها أو بعضها. المدفوع والمتبقي بييجوا محسوبين من الباك إند
     (بعد النقدي اللي رجع) — من غيرهم الورقة كانت بتجمع المدفوعات وتقول «مدفوعة بالكامل». */
  returns?: SheetReturn[]; returnsTotal?: number; paidNet?: number; balanceDue?: number };

/** Professional A4 invoice. All numbers use English digits. */
export function InvoiceSheet({ d, design }: { d: SheetData; design?: InvoiceDesign }) {
  const { t } = useApp();
  const stored = useInvoiceDesign(); const g = design ?? stored;
  const custName = (d.customer ?? "").trim(); const custPhone = (d.customerPhone ?? "").trim(); const noteTxt = (d.note ?? "").trim();
  const showName = g.showCustomerName && !!custName; const showPhone = g.showCustomerPhone && !!custPhone;
  const footerLines = d.banner ? (d.footer || "") : (g.footerText.trim() || d.footer || "");
  const sub = d.lines.reduce((s, l) => s + l.total, 0); // after line discounts
  const hasLd = d.lines.some((l) => (l.discAmt ?? 0) > 0.004);
  const before = d.lines.reduce((s, l) => s + (l.listPrice && l.listPrice > l.price ? l.listPrice : l.price) * l.qty, 0);
  const lineDisc = d.lines.reduce((s, l) => s + (l.discAmt ?? 0), 0);
  const invDisc = d.discount && d.discount > 0 ? d.discount : 0;
  const anyDisc = hasLd || invDisc > 0;
  const pct = (v?: number) => (v && v > 0 ? ` (${fq(v)}%)` : "");
  const paidSum = d.payments.reduce((s, p) => s + p.amount, 0);
  const retTotal = Math.max(0, Number(d.returnsTotal ?? 0));
  const netTotal = Math.max(0, d.total - retTotal);
  const paid = d.paidNet ?? paidSum;                       // المدفوع الصافي بعد المرتجع النقدي
  const balance = d.balanceDue ?? Math.max(0, netTotal - paid);
  const fullyReturned = retTotal > 0.005 && netTotal <= 0.005;
  const th = "px-2 py-2 text-center text-xs font-bold uppercase tracking-wide";
  return (
    <div dir="rtl" className="mx-auto bg-white text-black" style={{ maxWidth: 780, minHeight: "100vh", padding: "32px 36px", fontFamily: "inherit", fontSize: `${g.fontScale}em` }}>
      {d.banner && <div className="mb-5 rounded border-2 border-black py-2 text-center text-lg font-black">{d.banner}</div>}
      {!g.logo && <div className="mb-3 flex items-end justify-between">
        <MahalPrintMark height={30} />
        <div className="text-[9px] font-bold tracking-[0.34em] text-neutral-500" dir="ltr">BUSINESS MANAGEMENT SYSTEM</div></div>}
      <div className="flex items-start justify-between border-b-2 pb-4" style={{ borderBottomColor: "rgb(var(--accent))" }}>
        <div className="flex items-start gap-3">
          {g.logo && <img src={g.logo} alt="logo" data-inv-logo style={{ height: g.logoH, width: "auto", maxWidth: 260, objectFit: "contain" }} />}
          <div>{g.showCompany && <div className="text-2xl font-black" data-inv-company>{g.companyName.trim() || d.company}</div>}
            {g.headerExtra.trim() && <div className="whitespace-pre-wrap text-xs text-neutral-600" data-inv-headerextra>{g.headerExtra}</div>}
            {g.showTitle && <div className="mt-1 text-sm text-neutral-600">{d.title}</div>}</div></div>
        {(g.showNumber && d.number || g.showDate) && <div className="text-end text-sm" dir="ltr">
          {g.showNumber && d.number && <div className="text-lg font-black">{d.number}</div>}
          {g.showDate && <div className="text-neutral-600">{fdate(d.date)}</div>}{d.cashier && <div className="text-neutral-600">{t("الكاشير", "Cashier")}: {d.cashier}</div>}</div>}
      </div>
      {g.showVip && d.vip && <div data-inv-vip className="mt-3 inline-flex items-center gap-2 rounded-full border-2 border-black px-4 py-1 text-sm font-black"><span>★ VIP</span><span>{t("عميل مميز", "Valued customer")}</span></div>}
      {(showName || showPhone) && <div className="mt-4 flex gap-6 rounded border border-neutral-300 p-2 text-sm" data-inv-customer>
        {showName && <div><span className="text-neutral-600">{d.partyLabel?.name ?? t("اسم العميل", "Customer name")}: </span><b data-inv-cname>{custName}</b></div>}
        {showPhone && <div><span className="text-neutral-600">{d.partyLabel?.phone ?? t("تليفون العميل", "Customer phone")}: </span><b dir="ltr" data-inv-cphone>{custPhone}</b></div>}</div>}
      <table className="mt-5 w-full border-collapse text-sm" style={{ tableLayout: "fixed" }}>
        <thead><tr style={{ WebkitPrintColorAdjust: "exact", printColorAdjust: "exact", color: "#111", background: "#e9e9e9" } as React.CSSProperties}>
          <th className={th + " text-start"} style={{ width: "6%" }}>#</th><th className={th + " text-start"} style={{ width: "26%" }}>{t("الصنف", "Item")}</th>{g.showCode && <th className={th}>{t("الكود", "Code")}</th>}
          {g.showColor && <th className={th}>{t("اللون", "Colour")}</th>}{g.showSize && <th className={th}>{t("المقاس", "Size")}</th>}
          <th className={th}>{t("الكمية", "Qty")}</th><th className={th}>{hasLd ? t("السعر قبل الخصم", "Price before disc.") : t("السعر", "Price")}</th>
          {hasLd && <th className={th}>{t("الخصم", "Discount")}</th>}{hasLd && <th className={th}>{t("السعر بعد الخصم", "Price after disc.")}</th>}<th className={th + " text-center"}>{hasLd ? t("الإجمالي بعد الخصم", "Total after disc.") : t("الإجمالي", "Total")}</th></tr></thead>
        <tbody>{d.lines.map((l, i) => (
          <tr key={i} className="border-b border-neutral-300" style={{ breakInside: "avoid" }}>
            <td className="px-2 py-2 text-neutral-500" dir="ltr">{i + 1}</td>
            <td className="px-2 py-2 font-bold">{l.name}
              {[l.color, l.size].filter(Boolean).length ? <div className="text-xs font-normal text-neutral-500">{[l.color, l.size].filter(Boolean).join(" · ")}</div> : null}</td>
            {g.showCode && <td className="px-2 py-2 text-center text-xs text-neutral-500" dir="ltr">{l.sku || "-"}</td>}
            {g.showColor && <td className="px-2 py-2 text-center">{l.color || "-"}</td>}{g.showSize && <td className="px-2 py-2 text-center" dir="ltr">{l.size || "-"}</td>}
            <td className="px-2 py-2 text-center" dir="ltr">{fq(l.qty)}</td><td className="px-2 py-2 text-center" dir="ltr">{fx(hasLd && l.listPrice && l.listPrice > l.price ? l.listPrice : l.price)}</td>
            {hasLd && <td className="px-2 py-2 text-center" dir="ltr">{(l.discAmt ?? 0) > 0.004 ? <span>{fx(l.discAmt)}{pct(l.discPct)}</span> : "-"}</td>}
            {hasLd && <td className="px-2 py-2 text-center" dir="ltr">{fx(l.price)}</td>}
            <td className="px-2 py-2 text-center font-bold" dir="ltr">{fx(l.total)}</td></tr>))}</tbody></table>
      <div className="mt-5 flex justify-start">
        <div className="w-72 text-sm">
          {hasLd && <Row k={t("الإجمالي قبل الخصم", "Amount before discount")} v={fx(before)} />}
          {hasLd && <Row k={t("خصم الأصناف", "Item discounts")} v={"- " + fx(lineDisc)} />}
          <Row k={hasLd ? t("بعد خصم الأصناف", "After item discounts") : invDisc > 0 ? t("الإجمالي قبل الخصم", "Amount before discount") : t("المجموع", "Subtotal")} v={fx(sub)} />
          {invDisc > 0 && <Row k={t("خصم الفاتورة", "Invoice discount") + pct(d.discountPct)} v={"- " + fx(invDisc)} />}
          {anyDisc && <Row k={t("إجمالي الخصم", "Total discount")} v={fx(lineDisc + invDisc)} />}
          <div className="mt-1 flex justify-between border-t-2 border-black pt-2 text-lg font-black"><span>{anyDisc ? t("الإجمالي بعد الخصم", "Amount after discount") : t("الإجمالي", "Total")}</span><span dir="ltr">{fx(d.total)} EGP</span></div>
          {retTotal > 0.005 && !g.showPayment && <Row k={t("إجمالي المرتجع", "Returns total")} v={"- " + fx(retTotal)} />}
          {retTotal > 0.005 && <Row k={t("الصافي بعد المرتجع", "Net after returns")} v={fx(netTotal)} />}
          {d.dueDate && balance > 0.005 && <Row k={t("تاريخ الاستحقاق", "Due date")} v={d.dueDate} />}
          {g.showPayment && <><div className="mt-4 mb-1 text-xs font-bold uppercase tracking-wide text-neutral-600">{t("طريقة الدفع", "Payment")}</div>          {d.payments.length === 0 && retTotal <= 0.005 && <div className="text-neutral-600">{d.unpaidNote ?? "-"}</div>}
          {d.payments.map((p, i) => <Row key={i} k={<MethodLabel code={p.code} name={p.label} />} v={fx(p.amount)} />)}
          {(d.returns ?? []).map((r, i) => <Row key={`r${i}`} k={r.label} v={"- " + fx(r.amount)} />)}</>}
          {(d.payments.length > 0 || retTotal > 0.005) && paid > 0.005 && <Row k={t("المدفوع", "Paid")} v={fx(paid)} />}
          {(d.payments.length > 0 || retTotal > 0.005) && balance > 0.005 && <Row k={t("المتبقي", "Balance due")} v={fx(balance)} />}
          {(d.payments.length > 0 || retTotal > 0.005) && balance <= 0.005 && <Row k={t("الحالة", "Status")} v={fullyReturned ? t("مرتجعة بالكامل", "Fully returned") : t("مدفوعة بالكامل", "Paid in full")} />}
        </div></div>
      {g.showNotes && noteTxt && <div data-inv-notes className="mt-4 whitespace-pre-wrap rounded border border-neutral-300 p-2 text-sm"><b>{t("ملاحظات", "Notes")}: </b>{noteTxt}</div>}
      {g.showFooter && (footerLines || g.showBrand || g.extraText.trim()) && <div className="mt-8 border-t border-neutral-300 pt-3 text-center text-sm font-bold">{footerLines && <div className="whitespace-pre-wrap">{footerLines}</div>}
        {g.extraText.trim() && <div className="mt-1 whitespace-pre-wrap text-xs font-semibold text-neutral-700" data-inv-extra>{g.extraText}</div>}
        {g.showBrand && <><div className="mx-auto mt-2 h-[2px] w-16 rounded" style={{ background: "rgb(var(--accent))" }} /><div className="mt-2 flex justify-center"><MahalPrintMark height={22} /></div><div className="mt-1 text-[9px] font-bold tracking-[0.3em] text-neutral-500" dir="ltr">YOUR BUSINESS. ONE PLACE.</div><DevCredit className="mt-1 text-[10px] font-semibold text-neutral-500" /></>}</div>}
    </div>);
}
function Row({ k, v }: { k: React.ReactNode; v: string }) { return <div className="flex justify-between py-0.5"><span>{k}</span><span dir="ltr">{v}</span></div>; }

/** Printer picker and print button. In the desktop app it lists the system printers (USB and paired Bluetooth printers appear when Windows has them installed). */
export function PrintBar({ name }: { name: string }) {
  const { t } = useApp();
  const [list, setList] = useState<{ name: string; displayName: string; isDefault: boolean }[] | null>(null);
  const [sel, setSel] = useState(""); const [msg, setMsg] = useState("");
  const desk = typeof window !== "undefined" ? (window as any).mamDesktop : null;
  useEffect(() => {
    if (!desk?.listPrinters) return;
    desk.listPrinters().then((l: any[]) => { setList(l); const saved = localStorage.getItem("mam_printer"); setSel(l.find((x) => x.name === saved)?.name ?? l.find((x) => x.isDefault)?.name ?? l[0]?.name ?? ""); }).catch(() => setList([]));
  }, []);
  async function go(silent: boolean) {
    setMsg("");
    if (desk?.printTo) { localStorage.setItem("mam_printer", sel); const r = await desk.printTo(silent ? sel : "", silent); if (!r?.ok && !r?.canceled) setMsg(t("تعذرت الطباعة: ", "Print failed: ") + (r?.error ?? "")); }
    else window.print();
  }
  return (
    <div className="noprint mx-auto mt-6 max-w-[780px] rounded-xl border border-neutral-300 bg-neutral-50 p-4 text-black" dir="rtl">
      {desk?.listPrinters && <div className="mb-3">
        <label className="mb-1 block text-sm font-bold">{t("الطابعة", "Printer")}</label>
        <select value={sel} onChange={(e) => setSel(e.target.value)} className="w-full rounded-lg border border-neutral-400 bg-white px-3 py-2 text-sm">
          {list === null && <option>...</option>}
          {list?.length === 0 && <option value="">{t("لا توجد طابعات مثبتة في ويندوز", "No printers installed in Windows")}</option>}
          {list?.map((p) => <option key={p.name} value={p.name}>{p.displayName || p.name}{p.isDefault ? ` (${t("الافتراضية", "default")})` : ""}</option>)}</select>
        <div className="mt-1 text-xs text-neutral-600">{t("طابعات USB والبلوتوث تظهر هنا لو كانت متعرّفة في ويندوز (إعدادات > الأجهزة > الطابعات).", "USB and Bluetooth printers show here once Windows has them installed (Settings > Devices > Printers).")}</div></div>}
      <div className="flex flex-wrap gap-2">
        <button className="rounded-xl bg-black px-6 py-3 font-bold text-white disabled:opacity-40" disabled={!!desk?.listPrinters && !sel} onClick={() => go(true)}>{t("طباعة", "Print")}</button>
        {desk?.printTo && <button className="rounded-xl border border-black px-6 py-3 font-bold" onClick={() => go(false)}>{t("نافذة الطباعة (خيارات أكثر)", "Print dialog (more options)")}</button>}
        {desk?.savePdf && <button className="rounded-xl border border-neutral-400 px-6 py-3 font-bold" onClick={() => desk.savePdf(name)}>{t("حفظ PDF", "Save PDF")}</button>}
      </div>
      {msg && <div className="mt-2 text-sm font-bold text-red-700">{msg}</div>}
    </div>);
}
