"use client";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { day, money, n } from "@/lib/format";
import { Badge, Btn, Card, Empty, Field, Input, Modal, Page, Table, Td, useAsync } from "@/components/ui";

type Row = { part_id: number; plan_id: number; product_name: string; customer_name: string; customer_phone: string | null;
  kind: string; due_on: string; amount: string; paid_on: string | null; status: "paid" | "due" | "overdue";
  cheque_no: string | null; bank: string | null; days_late: number };
type Board = { rows: Row[]; due: string; overdue: string; paid: string; count_overdue: number; count_due: number; count_paid: number };

export default function Installments() {
  const { t, toast } = useApp();
  const board = useAsync<Board>(() => api("cars/installments/board"), []);
  const [pick, setPick] = useState<Row | null>(null);
  const [amount, setAmount] = useState("");
  const [busy, setBusy] = useState(false);
  const rows = board.data?.rows ?? [];
  const open = rows.filter((r) => r.status !== "paid");
  const done = rows.filter((r) => r.status === "paid");

  async function collect() {
    if (!pick) return;
    setBusy(true);
    try {
      const r = await api<any>(`cars/installments/${pick.part_id}/pay`, { method: "POST", body: { amount: n(amount).toFixed(2) } });
      toast(t(`اتحصّل ${money(n(r.applied ?? pick.amount))}${n(r.prepaid) > 0 ? ` ومقدم ${money(n(r.prepaid))} على الأقساط الجاية` : ""}`, "Collected"));
      setPick(null); board.reload();
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }

  return <Page title={t("الأقساط والمتأخرات", "Instalments & arrears")} sub={t("كل قسط في كل خطة: تاريخه وحالته. التحصيل بيترحّل على الخزينة وحساب العميل.", "Every instalment: due date and status. Collecting posts to the cash box and the customer account.")}>
    <div className="mb-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
      <Card><div className="text-xs font-bold text-mute">{t("متأخر", "Overdue")}</div><div className="num mt-1 text-2xl font-black text-bad" dir="ltr">{money(n(board.data?.overdue))}</div><div className="text-[11px] font-bold text-mute">{board.data?.count_overdue ?? 0} {t("قسط", "instalments")}</div></Card>
      <Card><div className="text-xs font-bold text-mute">{t("مستحق", "Due")}</div><div className="num mt-1 text-2xl font-black text-warn" dir="ltr">{money(n(board.data?.due))}</div><div className="text-[11px] font-bold text-mute">{board.data?.count_due ?? 0} {t("قسط", "instalments")}</div></Card>
      <Card><div className="text-xs font-bold text-mute">{t("محصّل", "Collected")}</div><div className="num mt-1 text-2xl font-black text-accent" dir="ltr">{money(n(board.data?.paid))}</div><div className="text-[11px] font-bold text-mute">{board.data?.count_paid ?? 0} {t("قسط", "instalments")}</div></Card>
      <Card><div className="text-xs font-bold text-mute">{t("إجمالي الأقساط", "Total")}</div><div className="num mt-1 text-2xl font-black" dir="ltr">{money(n(board.data?.due) + n(board.data?.overdue) + n(board.data?.paid))}</div></Card>
    </div>

    <Card title={t("أقساط مستحقة ومتأخرة", "Due & overdue")}>
      {board.loading ? <div className="p-6 text-center text-mute">...</div> : open.length === 0 ? <Empty>{t("مفيش أقساط مستحقة", "Nothing due")}</Empty> : (
        <Table head={[t("العميل", "Customer"), t("العربية", "Car"), t("الاستحقاق", "Due on"), t("المبلغ", "Amount"), t("متأخر بـ", "Late by"), t("الحالة", "Status"), ""]}>
          {open.map((r) => <tr key={r.part_id} data-part={r.part_id}>
            <Td className="font-bold">{r.customer_name}{r.customer_phone ? <span className="num block text-[11px] text-mute" dir="ltr">{r.customer_phone}</span> : null}</Td>
            <Td>{r.product_name}</Td>
            <Td className="num">{day(r.due_on)}</Td>
            <Td className="num font-extrabold">{money(n(r.amount))}</Td>
            <Td className="num">{r.status === "overdue" ? `${r.days_late} ${t("يوم", "d")}` : "-"}</Td>
            <Td>{r.status === "overdue" ? <Badge kind="bad">{t("متأخر", "Overdue")}</Badge> : <Badge kind="warn">{t("مستحق", "Due")}</Badge>}</Td>
            <Td><Btn size="sm" onClick={() => { setPick(r); setAmount(r.amount); }} data-collect>{t("تحصيل", "Collect")}</Btn></Td>
          </tr>)}
        </Table>
      )}
    </Card>

    {done.length > 0 && <Card className="mt-3" title={t("محصّلة", "Collected")}>
      <Table head={[t("العميل", "Customer"), t("العربية", "Car"), t("الاستحقاق", "Due on"), t("اتحصّل في", "Paid on"), t("المبلغ", "Amount")]}>
        {done.map((r) => <tr key={r.part_id}><Td className="font-bold">{r.customer_name}</Td><Td>{r.product_name}</Td><Td className="num">{day(r.due_on)}</Td><Td className="num">{r.paid_on ? day(r.paid_on) : "-"}</Td><Td className="num font-bold text-accent">{money(n(r.amount))}</Td></tr>)}
      </Table>
    </Card>}

    <Modal open={!!pick} onClose={() => setPick(null)} title={t("تحصيل قسط", "Collect instalment")}>
      {pick && <div className="grid gap-3">
        <div className="rounded-xl bg-panel2 p-3 text-sm"><b>{pick.customer_name}</b> · {pick.product_name} · {t("استحقاق", "Due")} <span className="num">{day(pick.due_on)}</span> · <span className="num font-black">{money(n(pick.amount))}</span></div>
        <Field label={t("المبلغ المحصّل", "Amount collected")} hint={t("أي زيادة بتتحسب دفعة مقدمة على الأقساط اللي بعدها.", "Anything above this instalment goes to the next ones.")}>
          <Input value={amount} onChange={(e) => setAmount(e.target.value)} inputMode="decimal" dir="ltr" data-amount />
        </Field>
        <div className="flex justify-end gap-2"><Btn kind="ghost" onClick={() => setPick(null)}>{t("إلغاء", "Cancel")}</Btn><Btn disabled={busy} onClick={collect} data-submit>{t("حصّل", "Collect")}</Btn></div>
      </div>}
    </Modal>
  </Page>;
}
