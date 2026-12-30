"use client";
import { DateInput } from "@/components/DateInput";
import { MethodLabel, WithIcon } from "@/components/PayIcon";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { latinDigits, n, num, day } from "@/lib/format";
import { WalletPick, useWallets, walletOf } from "@/components/WalletPick";
import { Badge, Btn, Card, Empty, Field, Input, Modal, Page, Select, cx, useAsync } from "@/components/ui";

const statusKind = (s: string) => (s === "paid" ? "ok" : s === "overdue" ? "bad" : s === "partial" ? "warn" : "mute") as "ok" | "bad" | "warn" | "mute";
function useStatusLabel() {
  const { t } = useApp();
  return (s: string) => (s === "paid" ? t("مسدد", "Paid") : s === "overdue" ? t("متأخر", "Overdue") : s === "partial" ? t("مسدد جزئياً", "Partial") : t("غير مسدد", "Unpaid"));
}

export default function Credit() {
  const { t, can, toast, err } = useApp();
  const label = useStatusLabel();
  const [kind, setKind] = useState<"sales" | "purchases">("sales");
  const [flt, setFlt] = useState("open");
  const PAGE_SIZE = 20;
  const [page, setPage] = useState(1);
  // الترقيم من السيرفر: بنطلب صفحة واحدة، والإجماليات بتيجي معاها محسوبة على كل الفواتير.
  const list = useAsync<any>(() => api(`credit/${kind}`, { query: { page, page_size: PAGE_SIZE } }), [kind, page]);
  const methods = useAsync<any[]>(() => api("payment-methods"), []);
  const [sel, setSel] = useState<any>(null);
  const [amt, setAmt] = useState(""); const [m, setM] = useState("cash"); const [wsel, setWsel] = useState(""); const wl = useWallets(); const [note, setNote] = useState("");
  // الصفحة كانت بترسم كل الصفوف مرة واحدة: 34,308 عنصر DOM و2.4 ثانية للتحميل.
  // بنعرض 40 صف، والإجماليات فوق بتتحسب على كل الصفوف مش على المعروض.
  const PAGE = PAGE_SIZE;
  useEffect(() => { setPage(1); }, [kind, flt]);
  const rows = (list.data?.rows ?? []).filter((r: any) => (flt === "open" ? r.status !== "paid" : flt === "all" ? true : r.status === flt));
  const shown = rows;
  const pages = list.data?.pages ?? 1;
  const totalRows = list.data?.total ?? rows.length;
  const owed = list.data?.totals?.owed ?? 0;
  const overdue = list.data?.totals?.overdue ?? 0;
  async function pay() {
    try {
      const r = await api<any>(`credit/${kind}/${sel.id}/payments`, { method: "POST", body: { method_code: m, amount: n(amt).toFixed(2), note: note || null, ...walletOf(m, wsel, wl.defId) } });
      toast(t("تم تسجيل الدفعة", "Payment recorded")); setSel(r); setAmt(""); setNote(""); list.reload();
    } catch (e) { err(e); }
  }
  async function called(r: any) { try { const x = await api<any>(`credit/${kind}/${r.id}/called`, { method: "POST" }); setSel(x); list.reload(); toast(t("تم تسجيل الاتصال", "Marked as called")); } catch (e) { err(e); } }
  async function terms(r: any, due: string, every: string) { try { const x = await api<any>(`credit/${kind}/${r.id}/terms`, { method: "PATCH", body: { due_date: due || null, remind_every_days: n(every) > 0 ? Math.floor(n(every)) : null } }); setSel(x); list.reload(); toast(t("تم الحفظ", "Saved")); } catch (e) { err(e); } }
  const Pager = pages > 1 ? (
    <div className="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line bg-panel px-3 py-2 text-sm font-bold">
      <span className="text-mute">{t("عرض", "Showing")} <span className="num">{num(shown.length)}</span> {t("من", "of")} <span className="num">{num(totalRows)}</span></span>
      <span className="flex items-center gap-2">
        <button data-credit-prev disabled={page <= 1} onClick={() => setPage((x) => Math.max(1, x - 1))}
          className="rounded-lg border border-line px-3 py-1 disabled:opacity-40">{t("السابق", "Previous")}</button>
        <span className="num text-mute">{num(page)} / {num(pages)}</span>
        <button data-credit-next disabled={page >= pages} onClick={() => setPage((x) => Math.min(pages, x + 1))}
          className="rounded-lg border border-line px-3 py-1 disabled:opacity-40">{t("التالي", "Next")}</button>
      </span>
    </div>) : null;
  return (
    <Page title={t("الآجل (المديونيات)", "Credit (receivables & payables)")}>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {(["sales", "purchases"] as const).map((k) => <button key={k} data-credit-tab={k} onClick={() => { setKind(k); setSel(null); }} className={cx("rounded-xl px-5 py-2.5 font-bold", kind === k ? "bg-accent text-accentink" : "bg-panel2")}>{k === "sales" ? t("لينا عند العملاء", "Customers owe us") : t("علينا للموردين", "We owe suppliers")}</button>)}
        <div className="ms-auto flex gap-1 rounded-xl border border-line bg-panel p-0.5 text-xs font-bold">
          {[["open", t("المفتوح", "Open")], ["overdue", t("متأخر", "Overdue")], ["partial", t("جزئي", "Partial")], ["paid", t("مسدد", "Paid")], ["all", t("الكل", "All")]].map(([k, l]) => <button key={k} onClick={() => setFlt(k)} className={cx("rounded-lg px-3 py-1.5", flt === k ? "bg-accent text-accentink" : "text-mute")}>{l}</button>)}</div></div>
      <div className="mb-4 grid grid-cols-2 gap-3">
        <div className="card-soft rounded-2xl border border-line bg-panel p-4"><div className="text-xs font-semibold text-mute">{kind === "sales" ? t("إجمالي المطلوب من العملاء", "Total owed by customers") : t("إجمالي المطلوب للموردين", "Total owed to suppliers")}</div><div className="num text-2xl font-black">{num(owed)}</div><div className="mt-1 text-[11px] text-mute">{t("على كل الفواتير، مش الصفحة", "Across all invoices, not this page")}</div></div>
        <div className="card-soft rounded-2xl border border-line bg-panel p-4"><div className="text-xs font-semibold text-mute">{t("فواتير متأخرة", "Overdue invoices")}</div><div className={cx("num text-2xl font-black", overdue > 0 && "text-bad")}>{overdue}</div><div className="mt-1 text-[11px] text-mute">{t("كل الفواتير المتأخرة", "All overdue invoices")}</div></div>
        {kind === "sales" && n(list.data?.totals?.credit) > 0 && <div className="card-soft col-span-2 rounded-2xl border border-ok/40 bg-panel p-4" data-credit-owed>
          <div className="text-xs font-semibold text-mute">{t("مستحق للعملاء (عندنا لهم)", "Owed to customers (we hold it)")}</div>
          <div className="num text-2xl font-black text-ok">{num(list.data?.totals?.credit)}</div>
          <div className="mt-1 text-[11px] text-mute">{t("أرصدة دائنة في حساب العملاء — مش مديونية عليهم", "Credit balances in the customer account — not money they owe")}</div></div>}</div>
      {list.loading && !list.data ? <div className="p-8 text-center text-mute">...</div> : rows.length === 0 ? <Empty>{t("مفيش مديونيات هنا.", "Nothing on credit here.")}</Empty> :
        <div>
        {Pager}
        <div className="space-y-2">{shown.map((r: any) => (
          <div key={r.id} data-credit-row role="button" tabIndex={0}
            onClick={() => { setSel(r); setAmt(String(n(r.remaining))); }}
            onKeyDown={(e) => { if (e.key === "Enter") { setSel(r); setAmt(String(n(r.remaining))); } }}
            className="card-soft flex w-full cursor-pointer flex-wrap items-center gap-3 rounded-2xl border border-line bg-panel p-3 text-start hover:border-accent">
            <div className="min-w-[9rem] flex-1"><div className="font-extrabold">{r.party_name ?? "-"}</div><div className="num text-xs text-mute" dir="ltr">{r.phone ?? ""} · {r.number}</div></div>
            <div className="text-center text-xs text-mute"><div>{t("الإجمالي", "Total")}</div><div className="num text-sm font-bold text-ink">{num(r.total)}</div></div>
            <div className="text-center text-xs text-mute"><div>{t("المدفوع", "Paid")}</div><div className="num text-sm font-bold text-ink">{num(n(r.paid_at_sale) + n(r.instalments_total) + n(r.settled_by_tradein))}</div>{n(r.settled_by_tradein) > 0 && <div className="text-[10px] font-bold text-accent">{t("منها استبدال", "incl. trade-in")} {num(r.settled_by_tradein)}</div>}</div>
            <div className="text-center text-xs text-mute"><div>{t("المتبقي", "Left")}</div><div className="num text-base font-black text-accent">{num(r.remaining)}</div></div>
            <div className="text-center text-xs text-mute"><div>{t("الاستحقاق", "Due")}</div><div className="num text-sm font-bold text-ink">{r.due_date ?? (r.remind_every_days ? t(`كل ${r.remind_every_days} يوم`, `every ${r.remind_every_days}d`) : "-")}</div></div>
            {n(r.party_credit) > 0 && <div className="text-center text-xs text-mute" data-credit-party-credit><div>{t("رصيد له", "In credit")}</div><div className="num text-base font-black text-ok">{num(r.party_credit)}</div></div>}
            <Badge kind={n(r.party_credit) > 0 ? "ok" : statusKind(r.status)}>{n(r.party_credit) > 0 ? t("مستحق للعميل", "Owed to customer") : n(r.settled_by_tradein) > 0 && n(r.remaining) <= 0.005 ? t("مسددة باستبدال", "Settled by trade-in") : label(r.status)}{r.days_overdue > 0 ? ` · ${r.days_overdue}` : ""}</Badge>
            {n(r.remaining) > 0.005 && n(r.party_credit) <= 0 && <Btn size="sm" data-credit-collect onClick={(e) => { e.stopPropagation(); setSel(r); setAmt(String(n(r.remaining))); }}>
              {t("تحصيل", "Collect")}</Btn>}</div>))}</div>
        {Pager}
        </div>}

      <Modal open={!!sel} onClose={() => setSel(null)} title={sel ? `${sel.party_name ?? ""} · ${sel.number}` : ""} wide>
        {sel && <div className="space-y-3" data-credit-detail>
          <div className="flex flex-wrap items-center gap-3">
            {sel.phone ? <a href={`tel:${sel.phone}`} dir="ltr" className="num rounded-xl bg-accent/15 px-3 py-2 font-bold text-accent">📞 {sel.phone}</a> : <span className="text-sm text-bad">{t("مفيش رقم تليفون", "No phone number")}</span>}
            <Badge kind={statusKind(sel.status)}>{label(sel.status)}</Badge>
            {sel.status !== "paid" && <Btn size="sm" kind="ghost" onClick={() => called(sel)}>{t("اتصلت / ذكّرته", "I called / reminded")}</Btn>}
            {sel.last_reminded_on && <span className="text-xs text-mute">{t("آخر تذكير", "Last reminded")}: <span className="num">{sel.last_reminded_on}</span></span>}</div>
          <div className="grid grid-cols-3 gap-2 text-center">
            <div className="rounded-xl bg-panel2 p-2"><div className="text-xs text-mute">{t("الإجمالي", "Total")}</div><div className="num font-extrabold">{num(sel.total)}</div></div>
            <div className="rounded-xl bg-panel2 p-2"><div className="text-xs text-mute">{t("المدفوع", "Paid")}</div><div className="num font-extrabold">{num(n(sel.paid_at_sale) + n(sel.instalments_total) + n(sel.settled_by_tradein))}</div></div>
            <div className="rounded-xl bg-accent/15 p-2"><div className="text-xs font-bold text-accent">{t("المتبقي", "Left")}</div><div className="num text-lg font-black text-accent">{num(sel.remaining)}</div></div></div>
          <div><div className="mb-1 text-sm font-bold">{t("سجل الدفعات", "Payment history")}</div>
            <ul className="space-y-1 text-sm">
              <li className="flex justify-between rounded-lg bg-panel2 px-3 py-1.5"><span>{t("عند الفاتورة", "At the invoice")}</span><span className="num font-bold">{num(sel.paid_at_sale)}</span></li>
              {n(sel.settled_by_tradein) > 0 && <li className="flex justify-between rounded-lg bg-panel2 px-3 py-1.5" data-credit-tradein><span>{t("استبدال عربية (سداد)", "Trade-in car (settlement)")}</span><span className="num font-bold">{num(sel.settled_by_tradein)}</span></li>}
              {sel.history.map((h: any) => <li key={h.id} className="flex justify-between rounded-lg bg-panel2 px-3 py-1.5"><span className="num">{day(h.date)} · <MethodLabel code={h.method} name={(methods.data ?? []).find((x) => x.code === h.method)?.name_ar ?? h.method} />{h.note ? ` · ${h.note}` : ""}</span><span className="num font-bold">{num(h.amount)}</span></li>)}</ul></div>
          {n(sel.party_credit) > 0 && <div className="rounded-xl border border-ok/40 bg-ok/10 px-3 py-2 text-sm font-bold text-ok" data-credit-modal-credit>
            {t("مستحق للعميل", "Owed to the customer")}: <span className="num">{num(sel.party_credit)}</span> — {t("فلوس عنده عندنا، مفيش تحصيل", "we hold this for them, nothing to collect")}</div>}
          {sel.status !== "paid" && n(sel.party_credit) <= 0 && can("accounting.create") && <div className="space-y-2 rounded-xl border border-line p-3">
            <div className="text-sm font-bold">{kind === "sales" ? t("استلام دفعة", "Receive a payment") : t("دفع دفعة للمورد", "Pay the supplier")}</div>
            <div className="grid grid-cols-2 gap-2"><Field label={t("المبلغ", "Amount")}><Input data-inst-amount value={amt} dir="ltr" inputMode="decimal" onChange={(e) => setAmt(latinDigits(e.target.value))} /></Field>
              <Field label={t("الطريقة", "Method")}><WithIcon code={m}><Select value={m} onChange={(e) => setM(e.target.value)}>{(methods.data ?? []).map((x) => <option key={x.code} value={x.code}>{x.name_ar}</option>)}</Select></WithIcon>{m === "vodafone_cash" && <WalletPick list={wl.list} defId={wl.defId} value={wsel} onChange={setWsel} className="mt-1 w-full" />}</Field></div>
            <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder={t("ملاحظة (اختياري)", "Note (optional)")} />
            <Btn className="w-full" data-inst-save disabled={n(amt) <= 0 || n(amt) > n(sel.remaining) + 0.005} onClick={pay}>{t("تسجيل الدفعة", "Record payment")}</Btn>
            {n(amt) > n(sel.remaining) + 0.005 && <div className="text-xs font-bold text-bad">{t("المبلغ أكبر من المتبقي", "More than what is left")}</div>}
            <TermsEdit key={sel.id + ":" + sel.due_date + ":" + sel.remind_every_days} r={sel} onSave={terms} /></div>}
        </div>}
      </Modal>
    </Page>);
}

function TermsEdit({ r, onSave }: { r: any; onSave: (r: any, due: string, every: string) => void }) {
  const { t } = useApp();
  const [due, setDue] = useState(r.due_date ?? ""); const [ev, setEv] = useState(r.remind_every_days ? String(r.remind_every_days) : "");
  return (<div className="flex flex-wrap items-end gap-2 border-t border-line pt-2">
    <label className="text-xs font-semibold text-mute">{t("تاريخ السداد", "Due date")}<DateInput value={due} onChange={setDue} className="num mt-1 block rounded-xl border border-line bg-bg px-2 py-1.5 text-sm" /></label>
    <label className="text-xs font-semibold text-mute">{t("ذكّرني كل (يوم)", "Remind every (days)")}<input value={ev} onChange={(e) => setEv(latinDigits(e.target.value).replace(/[^0-9]/g, ""))} dir="ltr" className="num mt-1 block w-20 rounded-xl border border-line bg-bg px-2 py-1.5 text-center text-sm" /></label>
    <Btn size="sm" kind="ghost" onClick={() => onSave(r, due, ev)}>{t("حفظ الموعد", "Save terms")}</Btn></div>);
}
