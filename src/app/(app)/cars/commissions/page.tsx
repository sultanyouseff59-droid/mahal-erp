"use client";
import Link from "next/link";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { day, money, n } from "@/lib/format";
import { Badge, Btn, Card, Empty, Field, Input, Modal, Page, Select, Table, Td, useAsync } from "@/components/ui";

type Row = { deal_id: number; broker_id: number; broker_name: string; broker_phone: string | null; customer_name: string | null;
  due: string; paid: string; remaining: string; sold_on: string; due_on: string; status: "paid" | "due" | "overdue" };
type Tot = { rows: Row[]; total_due: string; total_paid: string; total_remaining: string; overdue: string;
  count_due: number; count_overdue: number; count_paid: number };
type Pay = { id: number; broker_name: string; amount: string; paid_on: string; account_name: string; note: string | null; status: string };
type Acc = { id: number; name_ar: string; balance: string; is_active: boolean };

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

export default function Commissions() {
  const { t, toast } = useApp();
  const data = useAsync<Tot>(() => api("commissions"), []);
  const pays = useAsync<{ payments: Pay[] }>(() => api("commissions/payments", { query: { limit: 40 } }), []);
  const accs = useAsync<{ accounts: Acc[] }>(() => api("treasury/accounts"), []);
  const [pay, setPay] = useState<Row | null>(null);
  const [f, setF] = useState({ amount: "", account: "", date: iso(new Date()), note: "" });
  const [busy, setBusy] = useState(false);
  const rows = data.data?.rows ?? [];
  const open = rows.filter((r) => r.status !== "paid");
  const closed = rows.filter((r) => r.status === "paid");
  const accounts = (accs.data?.accounts ?? []).filter((a) => a.is_active);

  function openPay(r: Row) { setPay(r); setF({ amount: r.remaining, account: accounts[0] ? String(accounts[0].id) : "", date: iso(new Date()), note: "" }); }
  async function submit() {
    if (!pay) return;
    if (!(n(f.amount) > 0)) { toast(t("اكتب مبلغ أكبر من صفر", "Enter an amount"), "bad"); return; }
    if (!f.account) { toast(t("اختار الخزينة اللي هتدفع منها", "Pick the paying cash box"), "bad"); return; }
    setBusy(true);
    try {
      await api("commissions/pay", { method: "POST", body: { broker_id: pay.broker_id, deal_id: pay.deal_id,
        amount: n(f.amount).toFixed(2), account_id: Number(f.account), paid_on: f.date, note: f.note.trim() || null } });
      toast(t("اتسجلت الدفعة واتخصمت من الخزينة", "Payment recorded and taken from the cash box"));
      setPay(null); data.reload(); pays.reload(); accs.reload();
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }
  async function voidP(x: Pay) {
    if (!confirm(t(`إلغاء الدفعة #${x.id}؟ هيتسجل قيد عكسي.`, `Void payment #${x.id}? A reversing entry will be posted.`))) return;
    setBusy(true);
    try { await api(`commissions/payments/${x.id}/void`, { method: "POST" }); toast(t("اتلغت", "Voided")); data.reload(); pays.reload(); accs.reload(); }
    catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }
  const stBadge = (s: Row["status"]) => s === "paid" ? <Badge kind="ok">{t("مدفوعة", "Paid")}</Badge>
    : s === "overdue" ? <Badge kind="bad">{t("متأخرة", "Overdue")}</Badge> : <Badge kind="warn">{t("مستحقة", "Due")}</Badge>;

  return <Page title={t("عمولات السماسرة", "Broker commissions")} sub={t("العمولة بتتحسب من صفقات البيع. الدفع بيمر على الخزينة بقيد: مدين 2300 عمولات مستحقة / دائن الخزينة.", "Commissions come from car deals. Paying posts an entry: debit 2300 / credit the cash box.")}>
    <div className="mb-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
      <Card><div className="text-xs font-bold text-mute">{t("إجمالي العمولات", "Total commissions")}</div><div className="num mt-1 text-2xl font-black" dir="ltr">{money(n(data.data?.total_due))}</div></Card>
      <Card><div className="text-xs font-bold text-mute">{t("المستحق", "Owed")}</div><div className="num mt-1 text-2xl font-black text-warn" dir="ltr">{money(n(data.data?.total_remaining))}</div></Card>
      <Card><div className="text-xs font-bold text-mute">{t("متأخر", "Overdue")}</div><div className="num mt-1 text-2xl font-black text-bad" dir="ltr">{money(n(data.data?.overdue))}</div><div className="text-[11px] font-bold text-mute">{data.data?.count_overdue ?? 0} {t("صفقة", "deals")}</div></Card>
      <Card><div className="text-xs font-bold text-mute">{t("المدفوع", "Paid")}</div><div className="num mt-1 text-2xl font-black text-accent" dir="ltr">{money(n(data.data?.total_paid))}</div><div className="text-[11px] font-bold text-mute">{data.data?.count_paid ?? 0} {t("صفقة", "deals")}</div></Card>
    </div>

    <Card title={t("عمولات مستحقة", "Due commissions")} action={<Link href="/cars/brokers" className="text-sm font-bold text-accent">{t("ملفات السماسرة ←", "Broker files ←")}</Link>}>
      {data.loading ? <div className="p-6 text-center text-mute">...</div> : open.length === 0 ? <Empty>{t("مفيش عمولات مستحقة", "Nothing due")}</Empty> : (
        <Table head={[t("السمسار", "Broker"), t("العميل", "Customer"), t("تاريخ البيع", "Sold"), t("الاستحقاق", "Due on"), t("العمولة", "Commission"), t("المدفوع", "Paid"), t("المتبقي", "Remaining"), t("الحالة", "Status"), ""]}>
          {open.map((r) => <tr key={r.deal_id} data-comm={r.deal_id}>
            <Td className="font-bold">{r.broker_name}{r.broker_phone ? <span className="num block text-[11px] text-mute" dir="ltr">{r.broker_phone}</span> : null}</Td>
            <Td>{r.customer_name || "-"}</Td>
            <Td className="num">{day(r.sold_on)}</Td>
            <Td className="num">{day(r.due_on)}</Td>
            <Td className="num font-bold">{money(n(r.due))}</Td>
            <Td className="num text-accent">{money(n(r.paid))}</Td>
            <Td className="num font-extrabold">{money(n(r.remaining))}</Td>
            <Td>{stBadge(r.status)}</Td>
            <Td><Btn size="sm" onClick={() => openPay(r)} data-pay>{t("دفع", "Pay")}</Btn></Td>
          </tr>)}
        </Table>
      )}
    </Card>

    {closed.length > 0 && <Card className="mt-3" title={t("اتدفعت بالكامل", "Fully paid")}>
      <Table head={[t("السمسار", "Broker"), t("العميل", "Customer"), t("العمولة", "Commission"), t("الحالة", "Status")]}>
        {closed.map((r) => <tr key={r.deal_id}><Td className="font-bold">{r.broker_name}</Td><Td>{r.customer_name || "-"}</Td><Td className="num">{money(n(r.due))}</Td><Td>{stBadge(r.status)}</Td></tr>)}
      </Table>
    </Card>}

    <Card className="mt-3" title={t("سجل الدفعات", "Payment log")} action={<Btn kind="ghost" size="sm" onClick={() => { data.reload(); pays.reload(); }}>{t("تحديث", "Refresh")}</Btn>}>
      {(pays.data?.payments ?? []).length === 0 ? <Empty>{t("مفيش دفعات لسه", "No payments yet")}</Empty> : (
        <Table head={[t("التاريخ", "Date"), t("السمسار", "Broker"), t("المبلغ", "Amount"), t("من خزينة", "Paid from"), t("البيان", "Note"), t("الحالة", "Status"), ""]}>
          {(pays.data?.payments ?? []).map((x) => <tr key={x.id} data-pay-row={x.id}>
            <Td className="num">{day(x.paid_on)}</Td>
            <Td className="font-bold">{x.broker_name}</Td>
            <Td className="num font-extrabold">{money(n(x.amount))}</Td>
            <Td>{x.account_name}</Td>
            <Td className="max-w-[200px] truncate text-mute">{x.note || "-"}</Td>
            <Td>{x.status === "voided" ? <Badge kind="mute">{t("ملغية", "Voided")}</Badge> : <Badge kind="ok">{t("منفذة", "Posted")}</Badge>}</Td>
            <Td>{x.status !== "voided" && <Btn size="sm" kind="danger" disabled={busy} onClick={() => voidP(x)}>{t("إلغاء", "Void")}</Btn>}</Td>
          </tr>)}
        </Table>
      )}
    </Card>

    <Modal open={!!pay} onClose={() => setPay(null)} title={t("دفع عمولة", "Pay commission")}>
      {pay && <div className="grid gap-3">
        <div className="rounded-xl bg-panel2 p-3 text-sm"><b>{pay.broker_name}</b> · {t("المتبقي", "Remaining")} <span className="num font-black">{money(n(pay.remaining))}</span></div>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={t("المبلغ", "Amount")}><Input value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} inputMode="decimal" dir="ltr" data-pay-amount /></Field>
          <Field label={t("التاريخ", "Date")}><Input type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} dir="ltr" /></Field>
        </div>
        <Field label={t("من خزينة", "From cash box")}>
          <Select value={f.account} onChange={(e) => setF({ ...f, account: e.target.value })} data-pay-account>
            <option value="">{t("اختار الخزينة", "Pick")}</option>
            {accounts.map((a) => <option key={a.id} value={a.id}>{a.name_ar} — {money(n(a.balance))}</option>)}
          </Select>
        </Field>
        <Field label={t("البيان", "Note")}><Input value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></Field>
        <div className="flex justify-end gap-2"><Btn kind="ghost" onClick={() => setPay(null)}>{t("إلغاء", "Cancel")}</Btn><Btn disabled={busy} onClick={submit} data-pay-submit>{t("ادفع", "Pay")}</Btn></div>
      </div>}
    </Modal>
  </Page>;
}
