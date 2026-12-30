"use client";
/* قسم «التقسيط»: مكان واحد لكل الخطط — اللي جاية من بيع عربية واللي جاية من فاتورة مبيعات.
   كل صف قسط: العميل، المصدر، تاريخه، حالته (مستحق/متأخر/مدفوع)، وأيام التأخير.
   التحصيل من هنا بيرحّل على الخزينة وبيقلّل مديونية العميل — ومش بيعمل إيراد تاني. */
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, Field, Input, Modal, Page, useAsync } from "@/components/ui";

type Row = { part_id: number; plan_id: number; product_id: number | null; source: string;
  invoice_id: number | null; product_name: string | null; customer_name: string; customer_phone: string | null;
  kind: string; due_on: string; amount: string; paid_on: string | null; status: "paid" | "due" | "overdue";
  cheque_no: string | null; bank: string | null; days_late: number };
type Board = { rows: Row[]; due: string; overdue: string; paid: string;
  count_overdue: number; count_due: number; count_paid: number };

const m = (v: string | number | null | undefined) =>
  v === null || v === undefined ? "—" : new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(Number(v));

export default function InstallmentsPage() {
  const { t, toast, err } = useApp();
  const [src, setSrc] = useState<"all" | "car" | "invoice">("all");
  const [state, setState] = useState<"all" | "due" | "overdue" | "paid">("all");
  const board = useAsync<Board>(() => api("cars/installments/board", { query: { source: src } }), [src]);
  const [pay, setPay] = useState<Row | null>(null);
  const [amount, setAmount] = useState("");
  const [busy, setBusy] = useState(false);

  const rows = useMemo(() => (board.data?.rows ?? []).filter((r) => state === "all" || r.status === state), [board.data, state]);

  async function collect() {
    if (!pay) return;
    setBusy(true);
    try {
      await api(`cars/installments/${pay.part_id}/pay`, { method: "POST", body: amount ? { amount: Number(amount) } : {} });
      toast(t("اتحصّل القسط", "Instalment collected"), "ok");
      setPay(null); setAmount(""); board.reload();
    } catch (e) { err(new Error(String((e as Error)?.message || e))); } finally { setBusy(false); }
  }

  const B = board.data;
  return <Page title={t("التقسيط", "Instalments")}
    sub={t("كل الخطط في مكان واحد: عقود العربيات وفواتير المبيعات. التحصيل بيرحّل على الخزينة.", "Every plan in one place: car contracts and sales invoices. Collecting posts to the treasury.")}>
    <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4" data-inst-kpis>
      <Card><div className="text-[11.5px] font-bold text-mute">{t("متأخر", "Overdue")}</div>
        <div className="num mt-1 text-[19px] font-black text-bad" dir="ltr">{m(B?.overdue)}</div>
        <div className="text-[11px] font-bold text-mute">{B?.count_overdue ?? 0} {t("قسط", "parts")}</div></Card>
      <Card><div className="text-[11.5px] font-bold text-mute">{t("مستحق", "Due")}</div>
        <div className="num mt-1 text-[19px] font-black text-warn" dir="ltr">{m(B?.due)}</div>
        <div className="text-[11px] font-bold text-mute">{B?.count_due ?? 0} {t("قسط", "parts")}</div></Card>
      <Card><div className="text-[11.5px] font-bold text-mute">{t("محصّل", "Collected")}</div>
        <div className="num mt-1 text-[19px] font-black text-good" dir="ltr">{m(B?.paid)}</div>
        <div className="text-[11px] font-bold text-mute">{B?.count_paid ?? 0} {t("قسط", "parts")}</div></Card>
      <Card><div className="text-[11.5px] font-bold text-mute">{t("الإجمالي", "Total")}</div>
        <div className="num mt-1 text-[19px] font-black" dir="ltr">{m(Number(B?.due ?? 0) + Number(B?.overdue ?? 0) + Number(B?.paid ?? 0))}</div></Card>
    </div>

    <Card className="mt-3">
      <div className="flex flex-wrap items-center gap-1.5" data-inst-filters>
        {([["all", "الكل", "All"], ["car", "عقود عربيات", "Car contracts"], ["invoice", "فواتير مبيعات", "Sales invoices"]] as const).map(([k, a, e]) => (
          <button key={k} type="button" data-inst-src={k} onClick={() => setSrc(k)}
            className={"rounded-full border px-2.5 py-1 text-[11.5px] font-bold " + (src === k ? "border-accent bg-accent/15 text-accent" : "border-line text-mute")}>{t(a, e)}</button>
        ))}
        <span className="mx-1 h-4 w-px bg-line" />
        {([["all", "الكل", "All"], ["due", "مستحق", "Due"], ["overdue", "متأخر", "Overdue"], ["paid", "مدفوع", "Paid"]] as const).map(([k, a, e]) => (
          <button key={k} type="button" data-inst-state={k} onClick={() => setState(k)}
            className={"rounded-full border px-2.5 py-1 text-[11.5px] font-bold " + (state === k ? "border-accent bg-accent/15 text-accent" : "border-line text-mute")}>{t(a, e)}</button>
        ))}
        <Btn size="sm" kind="ghost" onClick={() => board.reload()}>{t("تحديث", "Refresh")}</Btn>
      </div>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full text-[12px]" data-inst-table>
          <thead><tr className="text-[11px] font-black text-mute">
            <th className="px-1 py-1 text-start">{t("العميل", "Customer")}</th>
            <th className="px-1 py-1 text-center">{t("المصدر", "Source")}</th>
            <th className="px-1 py-1 text-center">{t("النوع", "Kind")}</th>
            <th className="px-1 py-1 text-center">{t("الاستحقاق", "Due")}</th>
            <th className="px-1 py-1 text-center">{t("المبلغ", "Amount")}</th>
            <th className="px-1 py-1 text-center">{t("الحالة", "Status")}</th>
            <th className="px-1 py-1 text-center">{t("تأخير", "Late")}</th>
            <th className="px-1 py-1 text-center">{t("تحصيل", "Collect")}</th>
          </tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.part_id} className="border-t border-line/60" data-inst-row={r.part_id}>
                <td className="px-1 py-1 font-bold">{r.customer_name}
                  {r.product_name ? <span className="ms-1 text-[10.5px] text-mute">· {r.product_name}</span> : null}</td>
                <td className="px-1 py-1 text-center text-[11px] font-bold">{r.source === "invoice" ? t("فاتورة مبيعات", "Sales invoice") : t("عقد عربية", "Car contract")}</td>
                <td className="px-1 py-1 text-center text-[11px]">{r.kind === "cheque" ? t("شيك", "Cheque") : t("قسط", "Instalment")}</td>
                <td className="num px-1 py-1 text-center" dir="ltr">{r.due_on}</td>
                <td className="num px-1 py-1 text-center font-black" dir="ltr">{m(r.amount)}</td>
                <td className="px-1 py-1 text-center">
                  <span className={"rounded-full px-2 py-0.5 text-[10.5px] font-black " +
                    (r.status === "paid" ? "bg-good/15 text-good" : r.status === "overdue" ? "bg-bad/15 text-bad" : "bg-warn/15 text-warn")}>
                    {r.status === "paid" ? t("مدفوع", "Paid") : r.status === "overdue" ? t("متأخر", "Overdue") : t("مستحق", "Due")}
                  </span>
                </td>
                <td className="num px-1 py-1 text-center">{r.days_late || ""}</td>
                <td className="px-1 py-1 text-center">
                  {r.status !== "paid"
                    ? <Btn size="sm" kind="soft" data-inst-pay={r.part_id} onClick={() => { setPay(r); setAmount(""); }}>{t("تحصيل", "Collect")}</Btn>
                    : <span className="text-[10.5px] text-mute">{r.paid_on}</span>}
                </td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={8} className="py-4 text-center text-[12px] font-bold text-mute">{t("مفيش أقساط بالفلتر ده", "No instalments for this filter")}</td></tr>}
          </tbody>
        </table>
      </div>
    </Card>

    <Modal open={!!pay} onClose={() => setPay(null)} title={t("تحصيل قسط", "Collect an instalment")}>
      <div className="space-y-2 text-sm">
        <div className="font-bold">{pay?.customer_name} {pay?.product_name ? `· ${pay.product_name}` : ""}</div>
        <div className="text-[12px] font-bold text-mute">{t("القسط", "Part")}: <span className="num">{m(pay?.amount)}</span> · {t("الاستحقاق", "due")} <span className="num">{pay?.due_on}</span></div>
        <Field label={t("المبلغ (فاضي = قيمة القسط كاملة)", "Amount (empty = full part)")}>
          <Input data-inst-amount dir="ltr" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder={pay?.amount} />
        </Field>
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <Btn kind="ghost" onClick={() => setPay(null)}>{t("إلغاء", "Cancel")}</Btn>
        <Btn data-inst-confirm disabled={busy} onClick={collect}>{t("حصّل", "Collect")}</Btn>
      </div>
    </Modal>
  </Page>;
}
