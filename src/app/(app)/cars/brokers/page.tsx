"use client";
// السماسرة: ملف لكل سمسار بعمولته (ثابتة أو نسبة من السعر أو من الربح) وصفقاته.
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { moneyInt as money, num } from "@/lib/format";
import { Btn, Card, Field, Input, Modal, Page, Table, Td, cx, useAsync } from "@/components/ui";

type Broker = { id: number; name: string; phone: string | null; phone2: string | null; national_id: string | null;
  address: string | null; note: string | null; commission_kind: string; commission_value: number; is_active: boolean };
type Deal = { id: number; customer_name: string | null; agreed_price: number; commission: number; status: string; payment_status: string };

const KINDS: [string, string, string][] = [["fixed", "مبلغ ثابت", "Fixed"], ["pct_price", "نسبة من سعر البيع", "% of price"],
  ["pct_profit", "نسبة من الربح", "% of profit"]];
const kindLabel = (k: string) => KINDS.find((x) => x[0] === k)?.[1] ?? k;
const DEAL_STATUS: Record<string, string> = { draft: "مسودة", approved: "معتمدة", invoiced: "مفوترة",
  delivered: "اتسلمت", cancelled: "ملغية", closed: "مقفولة" };
const PAY_STATUS: Record<string, string> = { unpaid: "غير مدفوع", partial: "مدفوع جزئي", paid: "مدفوع",
  overdue: "متأخر", deferred: "آجل" };
const empty = { name: "", phone: "", phone2: "", national_id: "", address: "", note: "",
  commission_kind: "fixed", commission_value: "", is_active: true };

export default function BrokersPage() {
  const { t, can, toast, err } = useApp();
  const mayEdit = can("cars.update");
  const list = useAsync<{ brokers: Broker[] }>(() => api("cars/brokers"), []);
  const [form, setForm] = useState<{ [k: string]: string | boolean } | null>(null);
  const [editing, setEditing] = useState<number | null>(null);
  const [picked, setPicked] = useState<Broker | null>(null);
  const [busy, setBusy] = useState(false);
  const deals = useAsync<{ deals: Deal[]; total_commission: number; count: number }>(
    () => (picked ? api(`cars/brokers/${picked.id}/deals`) : Promise.resolve({ deals: [], total_commission: 0, count: 0 })), [picked?.id]);

  const brokers = list.data?.brokers ?? [];

  function open(b?: Broker) {
    setEditing(b?.id ?? null);
    setForm(b ? { name: b.name, phone: b.phone ?? "", phone2: b.phone2 ?? "", national_id: b.national_id ?? "",
      address: b.address ?? "", note: b.note ?? "", commission_kind: b.commission_kind,
      commission_value: String(Math.round(b.commission_value)), is_active: b.is_active } : { ...empty });
  }

  async function save() {
    if (!form) return;
    if (!String(form.name).trim()) { toast(t("اكتب اسم السمسار", "Type the broker name"), "bad"); return; }
    setBusy(true);
    try {
      const body = { name: String(form.name), phone: String(form.phone) || null, phone2: String(form.phone2) || null,
        national_id: String(form.national_id) || null, address: String(form.address) || null, note: String(form.note) || null,
        commission_kind: String(form.commission_kind), commission_value: Number(form.commission_value || 0),
        is_active: !!form.is_active };
      if (editing) await api(`cars/brokers/${editing}`, { method: "PUT", body });
      else await api("cars/brokers", { method: "POST", body });
      setForm(null); setEditing(null); list.reload();
      toast(t("اتحفظ السمسار", "Broker saved"), "ok");
    } catch (e) { err(new Error(friendly(e))); } finally { setBusy(false); }
  }

  return (
    <div style={{ "--accent": "249 115 22" } as React.CSSProperties}>
      <Page title={t("السماسرة", "Brokers")}
        sub={t("ملف لكل سمسار وعمولته وصفقاته", "A file for each broker: commission and deals")}
        action={<div className="flex gap-2">
          <a href="/cars/commissions" className="rounded-xl border border-line bg-panel px-4 py-2.5 text-sm font-bold text-accent" data-goto-commissions>{t("عمولات ودفعات", "Commissions & payments")}</a>
          <Btn onClick={() => open()} disabled={!mayEdit} data-broker-new>{t("سمسار جديد", "New broker")}</Btn>
        </div>}>
        <div className="grid gap-3 lg:grid-cols-4">
          <Card className={picked ? "lg:col-span-3" : "lg:col-span-4"}>
            {list.loading ? <div className="p-6 text-center text-mute">...</div>
              : brokers.length === 0 ? <div className="rounded-xl border border-dashed border-line p-8 text-center text-mute">
                  {t("مفيش سماسرة مسجلين.", "No brokers yet.")}</div>
              : <Table head={[t("الاسم", "Name"), t("الموبايل", "Mobile"), t("العمولة", "Commission"), t("الحالة", "Status"), ""]}>
                  {brokers.map((b) => (
                    <tr key={b.id} data-broker-row={b.id} className={cx("hover:bg-panel2", picked?.id === b.id && "bg-accent/10")}>
                      <Td className="font-bold">{b.name}</Td>
                      <Td className="num text-center">{b.phone ?? "—"}</Td>
                      <Td className="text-center text-[11.5px] font-bold">
                        {kindLabel(b.commission_kind)} · <span className="num">{money(b.commission_value)}</span>
                        {b.commission_kind === "pct_price" || b.commission_kind === "pct_profit" ? "%" : ""}</Td>
                      <Td className="text-center"><span className={cx("rounded-lg border px-2 py-0.5 text-[11px] font-bold",
                        b.is_active ? "border-accent/40 bg-accent/10 text-accent" : "border-line bg-panel2 text-mute")}>
                        {b.is_active ? t("نشط", "Active") : t("موقوف", "Inactive")}</span></Td>
                      <Td className="text-center">
                        <span className="flex justify-center gap-1">
                          <Btn kind="ghost" onClick={() => setPicked(b)} data-broker-open={b.id}>{t("ملفه", "File")}</Btn>
                          <Btn kind="soft" onClick={() => open(b)} disabled={!mayEdit} data-broker-edit={b.id}>{t("تعديل", "Edit")}</Btn>
                        </span>
                      </Td>
                    </tr>))}
                </Table>}
          </Card>
          {picked ? <Card title={`${t("ملف السمسار", "Broker file")}: ${picked.name}`}>
            {!picked ? <div className="p-4 text-center text-xs font-bold text-mute">{t("اختار سمسار من القايمة", "Pick a broker")}</div>
              : <div className="text-xs font-bold">
                  <div className="grid grid-cols-2 gap-1 text-[11.5px] text-mute">
                    <span>{t("الموبايل", "Mobile")} <b className="num text-ink">{picked.phone ?? "—"}</b></span>
                    <span>{t("موبايل ٢", "Second mobile")} <b className="num text-ink">{picked.phone2 ?? "—"}</b></span>
                    <span>{t("القومي", "National ID")} <b className="num text-ink">{picked.national_id ?? "—"}</b></span>
                    <span>{t("العنوان", "Address")} <b className="text-ink">{picked.address ?? "—"}</b></span>
                  </div>
                  <div className="mt-3 rounded-xl border border-line bg-panel2/50 p-2">
                    <div className="mb-1 text-sm font-black">{t("الصفقات", "Deals")}</div>
                    <div className="mb-1 grid grid-cols-2 gap-1 text-[11.5px] text-mute">
                      <span>{t("عدد الصفقات", "Deals")} <b className="num text-ink">{num(deals.data?.count ?? 0)}</b></span>
                      <span>{t("إجمالي العمولة", "Total commission")} <b className="num text-accent">{money(deals.data?.total_commission ?? 0)}</b></span>
                    </div>
                    {(deals.data?.deals ?? []).slice(0, 6).map((d) => (
                      <div key={d.id} className="flex items-center justify-between border-b border-line py-1 text-[11.5px] last:border-0">
                        <span>#{d.id} · {d.customer_name ?? "—"}</span>
                        <span className="num">{money(d.agreed_price)} · <b className="text-accent">{money(d.commission)}</b></span>
                      </div>))}
                  </div>
                </div>}
          </Card> : null}
        </div>

        <Card title={picked ? `${t("صفقات", "Deals of")} ${picked.name}` : t("آخر الصفقات", "Latest deals")}>
          {(deals.data?.deals ?? []).length === 0
            ? <div className="rounded-xl border border-dashed border-line p-6 text-center text-[12px] font-bold text-mute">
                {picked ? t("السمسار ده ملهوش صفقات لسه", "No deals for this broker yet") : t("اختار سمسار من الجدول عشان تشوف صفقاته", "Pick a broker to see their deals")}</div>
            : <Table head={[t("الصفقة", "Deal"), t("العميل", "Customer"), t("السعر", "Price"), t("العمولة", "Commission"), t("الحالة", "Status"), t("الدفع", "Payment")]}>
                {(deals.data?.deals ?? []).map((d) => (
                  <tr key={d.id} data-broker-deal={d.id} className="hover:bg-panel2">
                    <Td className="num font-bold">#{d.id}</Td>
                    <Td>{d.customer_name ?? "—"}</Td>
                    <Td className="num text-center">{money(d.agreed_price)}</Td>
                    <Td className="num text-center font-black text-accent">{money(d.commission)}</Td>
                    <Td className="text-center text-[11.5px]">{DEAL_STATUS[d.status] ?? d.status}</Td>
                    <Td className="text-center text-[11.5px]">{PAY_STATUS[d.payment_status] ?? d.payment_status}</Td>
                  </tr>))}
              </Table>}
        </Card>

        <Modal open={!!form} onClose={() => setForm(null)} title={editing ? t("تعديل سمسار", "Edit broker") : t("سمسار جديد", "New broker")} wide>
          {form && <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t("الاسم", "Name")}><Input value={String(form.name)} data-broker-name onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
            <Field label={t("الموبايل", "Mobile")}><Input inputMode="tel" value={String(form.phone)} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></Field>
            <Field label={t("موبايل إضافي", "Second mobile")}><Input inputMode="tel" value={String(form.phone2)} onChange={(e) => setForm({ ...form, phone2: e.target.value })} /></Field>
            <Field label={t("الرقم القومي", "National ID")}><Input value={String(form.national_id)} onChange={(e) => setForm({ ...form, national_id: e.target.value })} /></Field>
            <Field label={t("العنوان", "Address")}><Input value={String(form.address)} onChange={(e) => setForm({ ...form, address: e.target.value })} /></Field>
            <Field label={t("نوع العمولة", "Commission kind")}>
              <select className="w-full rounded-xl border border-line bg-field px-3 py-2.5 text-sm font-bold" value={String(form.commission_kind)}
                data-broker-kind onChange={(e) => setForm({ ...form, commission_kind: e.target.value })}>
                {KINDS.map(([k, ar, en]) => <option key={k} value={k}>{t(ar, en)}</option>)}
              </select></Field>
            <Field label={t("قيمة العمولة", "Commission value")}>
              <Input inputMode="decimal" value={String(form.commission_value)} data-broker-value
                onChange={(e) => setForm({ ...form, commission_value: e.target.value.replace(/[^0-9.]/g, "") })} /></Field>
            <Field label={t("ملاحظات", "Notes")}><Input value={String(form.note)} onChange={(e) => setForm({ ...form, note: e.target.value })} /></Field>
            <label className="flex items-center gap-2 text-sm font-bold">
              <input type="checkbox" checked={!!form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
              {t("نشط", "Active")}</label>
            <div className="flex justify-end gap-2 sm:col-span-2">
              <Btn kind="ghost" onClick={() => setForm(null)}>{t("إلغاء", "Cancel")}</Btn>
              <Btn onClick={save} disabled={busy || !mayEdit} data-broker-save>{t("احفظ", "Save")}</Btn>
            </div>
          </div>}
        </Modal>
      </Page>
    </div>
  );
}
