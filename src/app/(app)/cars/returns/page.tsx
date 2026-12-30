"use client";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { day, money, n } from "@/lib/format";
import { Badge, Btn, Card, Empty, Field, Input, Modal, Page, Select, Table, Td, useAsync } from "@/components/ui";

type Deal = { deal_id: number; product_id: number; name: string; customer_name: string | null; customer_phone: string | null;
  agreed_price: string; status: string; invoice_id: number | null; invoice_number: string | null; invoice_status: string | null;
  sold_on: string | null; buyback_price: string | null; bought_back_on: string | null };
type Acc = { id: number; name_ar: string; balance: string; is_active: boolean };

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

export default function CarReturns() {
  const { t, toast } = useApp();
  const data = useAsync<{ deals: Deal[] }>(() => api("cars/deals/sold"), []);
  const accs = useAsync<{ accounts: Acc[] }>(() => api("treasury/accounts"), []);
  const accounts = (accs.data?.accounts ?? []).filter((a) => a.is_active);
  const [cancel, setCancel] = useState<Deal | null>(null);
  const [reason, setReason] = useState("");
  const [back, setBack] = useState<Deal | null>(null);
  const [bf, setBf] = useState({ price: "", account: "", date: iso(new Date()), note: "" });
  const [busy, setBusy] = useState(false);
  const deals = data.data?.deals ?? [];

  async function doCancel() {
    if (!cancel?.invoice_id) { toast(t("الصفقة دي مالهاش فاتورة تتلغي", "This deal has no invoice"), "bad"); return; }
    setBusy(true);
    try {
      await api(`corrections/sales/${cancel.invoice_id}/void`, { method: "POST", body: { reason: reason.trim() || null } });
      toast(t("اتلغى البيع ورجع المبلغ والعربية للمخزن", "Sale cancelled, money refunded, car back in stock"));
      setCancel(null); setReason(""); data.reload();
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }
  async function doBuyback() {
    if (!back) return;
    if (!(n(bf.price) > 0)) { toast(t("اكتب سعر الاسترجاع", "Enter the buyback price"), "bad"); return; }
    if (!bf.account) { toast(t("اختار الخزينة", "Pick the cash box"), "bad"); return; }
    setBusy(true);
    try {
      await api(`cars/deals/${back.deal_id}/buyback`, { method: "POST", body: { price: n(bf.price).toFixed(2), account_id: Number(bf.account), bought_on: bf.date, note: bf.note.trim() || null } });
      toast(t("رجعت العربية للمخزن بتكلفة الاسترجاع", "Car is back in stock at the buyback cost"));
      setBack(null); data.reload();
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }

  return <Page title={t("رد الأموال واسترجاع العربيات", "Refunds & buybacks")}
    sub={t("إلغاء بيع = الفاتورة تتلغي والقيد بيتعكس والعربية ترجع للمخزن. استرجاع = العربية ترجع بتكلفة جديدة وقيد مدين مخزون / دائن الخزينة.", "Cancel a sale: invoice voided, entry reversed, car back in stock. Buyback: car returns at a new cost, debit inventory / credit the cash box.")}>
      <div className="mb-3 flex justify-end">
        <Btn kind="soft" data-goto-refunds onClick={() => { location.href = "/cars/refunds"; }}>
          {t("طلبات رد الأموال", "Refund requests")}
        </Btn>
      </div>
    <Card title={t("العربيات المبيعة", "Sold cars")} action={<Btn kind="ghost" size="sm" onClick={() => data.reload()}>{t("تحديث", "Refresh")}</Btn>}>
      {data.loading ? <div className="p-6 text-center text-mute">...</div> : deals.length === 0 ? <Empty>{t("مفيش عربيات مبيعة", "No sold cars")}</Empty> : (
        <Table head={[t("العربية", "Car"), t("العميل", "Customer"), t("تاريخ البيع", "Sold"), t("السعر", "Price"), t("الفاتورة", "Invoice"), t("الحالة", "Status"), ""]}>
          {deals.map((d) => <tr key={d.deal_id} data-deal={d.deal_id}>
            <Td className="font-bold">{d.name}</Td>
            <Td>{d.customer_name || "-"}{d.customer_phone ? <span className="num block text-[11px] text-mute" dir="ltr">{d.customer_phone}</span> : null}</Td>
            <Td className="num">{d.sold_on ? day(d.sold_on) : "-"}</Td>
            <Td className="num font-bold">{money(n(d.agreed_price))}</Td>
            <Td className="num">{d.invoice_number ?? "-"}{d.invoice_status === "voided" ? <span className="ms-1 text-[10px] text-bad">{t("ملغاة", "voided")}</span> : null}</Td>
            <Td>{d.status === "bought_back" ? <Badge kind="accent">{t("مرتجعة", "Bought back")} · {money(n(d.buyback_price))}</Badge>
              : d.invoice_status === "voided" || d.status === "cancelled" ? <Badge kind="bad">{t("ملغاة", "Cancelled")}</Badge>
              : <Badge kind="ok">{t("مبيعة", "Sold")}</Badge>}</Td>
            <Td><div className="flex justify-end gap-1.5">
              {d.status !== "bought_back" && d.status !== "cancelled" && d.invoice_status !== "voided" && <Btn size="sm" kind="danger" onClick={() => { setCancel(d); setReason(""); }} data-cancel>{t("إلغاء البيع", "Cancel sale")}</Btn>}
              {d.status !== "bought_back" && d.invoice_status !== "voided" && d.status !== "cancelled" && <Btn size="sm" kind="soft" onClick={() => { setBack(d); setBf({ price: d.agreed_price, account: accounts[0] ? String(accounts[0].id) : "", date: iso(new Date()), note: "" }); }} data-buyback>{t("استرجاع", "Buy back")}</Btn>}
            </div></Td>
          </tr>)}
        </Table>
      )}
    </Card>

    <Modal open={!!cancel} onClose={() => setCancel(null)} title={t("إلغاء بيع", "Cancel sale")}>
      {cancel && <div className="grid gap-3">
        <div className="rounded-xl border border-bad/40 bg-bad/10 p-3 text-sm font-bold">{t("هيتلغي البيع، القيد بيتعكس، الفلوس ترجع للعميل، والعربية ترجع للمخزن.", "The sale is voided, the entry reversed, the money refunded and the car goes back to stock.")}</div>
        <div className="text-sm text-mute">{cancel.name} · {cancel.customer_name} · {money(n(cancel.agreed_price))}</div>
        <Field label={t("سبب الإلغاء", "Reason")}><Input value={reason} onChange={(e) => setReason(e.target.value)} data-reason /></Field>
        <div className="flex justify-end gap-2"><Btn kind="ghost" onClick={() => setCancel(null)}>{t("رجوع", "Back")}</Btn><Btn kind="danger" disabled={busy} onClick={doCancel} data-confirm>{t("ألغِ البيع", "Cancel the sale")}</Btn></div>
      </div>}
    </Modal>

    <Modal open={!!back} onClose={() => setBack(null)} title={t("استرجاع العربية", "Buy the car back")}>
      {back && <div className="grid gap-3">
        <div className="rounded-xl bg-panel2 p-3 text-sm"><b>{back.name}</b> · {back.customer_name} · {t("اتباعت بـ", "sold for")} <span className="num">{money(n(back.agreed_price))}</span></div>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={t("سعر الاسترجاع", "Buyback price")}><Input value={bf.price} onChange={(e) => setBf({ ...bf, price: e.target.value })} inputMode="decimal" dir="ltr" data-b-price /></Field>
          <Field label={t("التاريخ", "Date")}><Input type="date" value={bf.date} onChange={(e) => setBf({ ...bf, date: e.target.value })} dir="ltr" /></Field>
        </div>
        <Field label={t("الدفع من خزينة", "Pay from")}>
          <Select value={bf.account} onChange={(e) => setBf({ ...bf, account: e.target.value })} data-b-account>
            <option value="">{t("اختار الخزينة", "Pick")}</option>
            {accounts.map((a) => <option key={a.id} value={a.id}>{a.name_ar} — {money(n(a.balance))}</option>)}
          </Select>
        </Field>
        <Field label={t("ملاحظات", "Notes")}><Input value={bf.note} onChange={(e) => setBf({ ...bf, note: e.target.value })} /></Field>
        <div className="rounded-xl bg-panel2 p-3 text-xs text-mute">{t("لو العربية كانت بالتقسيط: الأقساط المتبقية بتتقفل مع الاسترجاع، وبتتخصم من سعر الاسترجاع — والباقي بيتدفع كاش من الخزينة.",
          "If the car was sold on instalments: the unpaid parts are closed with the buyback and deducted from the price; the rest is paid in cash.")}</div>
        <div className="flex justify-end gap-2"><Btn kind="ghost" onClick={() => setBack(null)}>{t("رجوع", "Back")}</Btn><Btn disabled={busy} onClick={doBuyback} data-b-confirm>{t("استرجع", "Buy back")}</Btn></div>
      </div>}
    </Modal>
  </Page>;
}
