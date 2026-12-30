"use client";
// عروض الأسعار: عرض سعر لعربية قبل البيع، ويتحول لصفقة بضغطة من غير أي ترحيل فلوس.
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { moneyInt as money, num } from "@/lib/format";
import { Btn, Card, Field, Input, Modal, Page, Table, Td, cx, useAsync } from "@/components/ui";

type Car = { product_id: number; name: string; asking_price: number; eligible: boolean; block_reason: string | null; brand: string | null; model: string | null; model_year: number | null; chassis_no: string | null };
type Broker = { id: number; name: string; commission_kind: string; commission_value: number };
type Quote = { id: number; number: string | null; product_id: number; car: { name: string; code: string; chassis_no: string | null };
  customer_name: string | null; customer_phone: string | null; broker_id: number | null;
  asking_price: number; agreed_price: number; discount: number; extra_fees: number; net_total: number;
  valid_until: string | null; status: string; converted_deal_id: number | null };

const STATUS: Record<string, string> = { draft: "مسودة", sent: "متبعت", accepted: "مقبول", expired: "منتهي", converted: "تحول لصفقة", cancelled: "ملغي" };
const empty = { product_id: "", customer_name: "", customer_phone: "", customer_national_id: "", customer_address: "",
  broker_id: "", agreed_price: "", discount: "", extra_fees: "", valid_until: "", note: "", status: "draft" };

export default function QuotesPage() {
  const { t, can, toast, err } = useApp();
  const mayEdit = can("cars.update");
  const list = useAsync<{ quotes: Quote[] }>(() => api("cars/quotes"), []);
  const cars = useAsync<{ vehicles: Car[] }>(() => api("cars/sellable"), []);
  const brokers = useAsync<{ brokers: Broker[] }>(() => api("cars/brokers"), []);
  const [form, setForm] = useState<{ [k: string]: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const quotes = list.data?.quotes ?? [];
  const car = (cars.data?.vehicles ?? []).find((c) => String(c.product_id) === form?.product_id);

  function open(q?: Quote) {
    setForm(q ? { product_id: String(q.product_id), customer_name: q.customer_name ?? "", customer_phone: q.customer_phone ?? "",
      customer_national_id: "", customer_address: "", broker_id: q.broker_id ? String(q.broker_id) : "",
      agreed_price: String(Math.round(q.agreed_price)), discount: String(Math.round(q.discount)),
      extra_fees: String(Math.round(q.extra_fees)), valid_until: q.valid_until ?? "", note: "", status: q.status }
      : { ...empty });
  }

  async function save() {
    if (!form) return;
    if (!form.product_id) { toast(t("اختار العربية", "Pick the car"), "bad"); return; }
    if (!Number(form.agreed_price)) { toast(t("اكتب سعر العرض", "Type the price"), "bad"); return; }
    setBusy(true);
    try {
      const body = { product_id: Number(form.product_id), customer_name: form.customer_name || null,
        customer_phone: form.customer_phone || null, customer_national_id: form.customer_national_id || null,
        customer_address: form.customer_address || null, broker_id: form.broker_id ? Number(form.broker_id) : null,
        agreed_price: Number(form.agreed_price), discount: Number(form.discount || 0),
        extra_fees: Number(form.extra_fees || 0), valid_until: form.valid_until || null,
        note: form.note || null, status: form.status || "draft" };
      await api("cars/quotes", { method: "POST", body });
      setForm(null); list.reload();
      toast(t("اتعمل عرض السعر", "Quotation created"), "ok");
    } catch (e) { err(new Error(friendly(e))); } finally { setBusy(false); }
  }

  async function convert(q: Quote) {
    setBusy(true);
    try {
      const res = await api<{ deal_id: number }>(`cars/quotes/${q.id}/convert`, { method: "POST" });
      list.reload();
      toast(`${t("اتحول لصفقة", "Converted to deal")} #${res.deal_id}`, "ok");
      window.open(`/cars/sell`, "_self");
    } catch (e) { err(new Error(friendly(e))); } finally { setBusy(false); }
  }

  return (
    <div style={{ "--accent": "249 115 22" } as React.CSSProperties}>
      <Page title={t("عروض الأسعار", "Quotations")}
        sub={t("عرض سعر لعربية قبل البيع — بيتحول لصفقة بضغطة", "A price offer before the sale — converts to a deal in one click")}
        action={<Btn onClick={() => open()} disabled={!mayEdit} data-quote-new>{t("عرض سعر جديد", "New quotation")}</Btn>}>
        <div className="grid gap-3 lg:grid-cols-4">
        <Card className="lg:col-span-3">
          {list.loading ? <div className="p-6 text-center text-mute">...</div>
            : quotes.length === 0 ? <div className="rounded-xl border border-dashed border-line p-8 text-center text-mute">
                {t("مفيش عروض أسعار لسه.", "No quotations yet.")}</div>
            : <Table head={[t("العرض", "Quote"), t("العربية", "Car"), t("العميل", "Customer"), t("السعر", "Price"),
                t("صافي", "Net"), t("صالح لحد", "Valid until"), t("الحالة", "Status"), ""]}>
                {quotes.map((q) => (
                  <tr key={q.id} data-quote-row={q.id} className="hover:bg-panel2">
                    <Td className="num font-bold">{q.number ?? `#${q.id}`}</Td>
                    <Td>{q.car?.name ?? "—"}<span className="num ms-1 text-[11px] text-mute">{q.car?.chassis_no ?? ""}</span></Td>
                    <Td>{q.customer_name ?? "—"}<span className="num ms-1 text-[11px] text-mute">{q.customer_phone ?? ""}</span></Td>
                    <Td className="num text-center">{money(q.agreed_price)}</Td>
                    <Td className="num text-center font-black">{money(q.net_total)}</Td>
                    <Td className="num text-center">{q.valid_until ?? "—"}</Td>
                    <Td className="whitespace-nowrap px-3 text-center"><span className={cx("inline-block whitespace-nowrap rounded-lg border px-2 py-0.5 text-[11px] font-bold",
                      q.status === "converted" ? "border-accent/40 bg-accent/10 text-accent" : "border-line bg-panel2 text-mute")}>
                      {STATUS[q.status] ?? q.status}</span></Td>
                    <Td className="text-center">
                      {q.converted_deal_id ? <span className="text-[11px] font-bold text-mute">#{q.converted_deal_id}</span>
                        : <Btn kind="soft" disabled={!mayEdit || busy} onClick={() => convert(q)} data-quote-convert={q.id}>
                            {t("حوّله لصفقة", "Convert to deal")}</Btn>}
                    </Td>
                  </tr>))}
              </Table>}
          <div className="mt-2 text-[11.5px] font-bold text-mute">{num(quotes.length)} {t("عرض", "quotes")}</div>
        </Card>
        <Card title={t("ملخص العروض", "Quotations summary")}>
          <div className="grid grid-cols-2 gap-2 text-[11.5px] font-bold text-mute" data-quote-summary>
            <div className="rounded-xl border border-line bg-panel2/50 p-2">
              <div>{t("عدد العروض", "Quotes")}</div><div className="num text-base text-ink">{num(quotes.length)}</div></div>
            <div className="rounded-xl border border-line bg-panel2/50 p-2">
              <div>{t("قيمة العروض", "Value")}</div><div className="num text-base text-ink">{money(quotes.reduce((a, q) => a + (q.net_total || 0), 0))}</div></div>
            <div className="rounded-xl border border-line bg-panel2/50 p-2">
              <div>{t("اتحولت لصفقات", "Converted")}</div><div className="num text-base text-accent">{num(quotes.filter((q) => q.converted_deal_id).length)}</div></div>
            <div className="rounded-xl border border-line bg-panel2/50 p-2">
              <div>{t("لسه مسودة", "Still draft")}</div><div className="num text-base text-warn">{num(quotes.filter((q) => !q.converted_deal_id && q.status !== "cancelled").length)}</div></div>
          </div>
        </Card>
        </div>

        <Card title={t("آخر العروض", "Latest quotes")}>
          {quotes.length === 0 ? <div className="rounded-xl border border-dashed border-line p-6 text-center text-[12px] font-bold text-mute">
              {t("مفيش عروض لسه — ابدأ بعرض سعر جديد", "No quotes yet")}</div>
            : <div className="grid gap-2 sm:grid-cols-2">
                {quotes.slice(0, 6).map((q) => (
                  <div key={q.id} className="rounded-xl border border-line bg-panel2/50 p-2 text-[11.5px] font-bold">
                    <div className="mb-1 flex items-center justify-between">
                      <span className="num font-black text-ink">{q.number ?? `#${q.id}`}</span>
                      <span className={cx("rounded-lg border px-2 py-0.5 text-[10.5px]",
                        q.converted_deal_id ? "border-accent/40 bg-accent/10 text-accent" : "border-line bg-panel text-mute")}>
                        {STATUS[q.status] ?? q.status}</span>
                    </div>
                    <div className="text-mute">{q.car?.name ?? "—"}</div>
                    <div className="flex items-center justify-between pt-1">
                      <span className="text-mute">{q.customer_name ?? "—"}</span>
                      <span className="num text-ink">{money(q.net_total)}</span>
                    </div>
                  </div>))}
              </div>}
        </Card>

        <Modal open={!!form} onClose={() => setForm(null)} title={t("عرض سعر", "Quotation")} wide>
          {form && <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t("العربية", "Car")}>
              <select className="w-full rounded-xl border border-line bg-field px-3 py-2.5 text-sm font-bold" value={form.product_id}
                data-quote-car onChange={(e) => setForm({ ...form, product_id: e.target.value, agreed_price: String((cars.data?.vehicles ?? []).find((c) => String(c.product_id) === e.target.value)?.asking_price ?? "") })}>
                <option value="">{t("اختار عربية", "Pick a car")}</option>
                {(cars.data?.vehicles ?? []).map((c) => <option key={c.product_id} value={c.product_id} disabled={!c.eligible}>
                  {c.name}{c.model_year ? ` · ${c.model_year}` : ""}{!c.eligible ? ` — ${c.block_reason ?? ""}` : ""}</option>)}
              </select></Field>
            <Field label={t("السمسار (اختياري)", "Broker (optional)")}>
              <select className="w-full rounded-xl border border-line bg-field px-3 py-2.5 text-sm font-bold" value={form.broker_id}
                data-quote-broker onChange={(e) => setForm({ ...form, broker_id: e.target.value })}>
                <option value="">{t("بدون سمسار", "No broker")}</option>
                {(brokers.data?.brokers ?? []).map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </select></Field>
            <Field label={t("اسم العميل", "Customer")}><Input value={form.customer_name} data-quote-name onChange={(e) => setForm({ ...form, customer_name: e.target.value })} /></Field>
            <Field label={t("الموبايل", "Mobile")}><Input inputMode="tel" value={form.customer_phone} onChange={(e) => setForm({ ...form, customer_phone: e.target.value })} /></Field>
            <Field label={t("الرقم القومي", "National ID")}><Input value={form.customer_national_id} onChange={(e) => setForm({ ...form, customer_national_id: e.target.value })} /></Field>
            <Field label={t("العنوان", "Address")}><Input value={form.customer_address} onChange={(e) => setForm({ ...form, customer_address: e.target.value })} /></Field>
            <Field label={t("سعر العرض", "Price")} hint={car ? (car.asking_price ? `${t("سعر العرض الأساسي", "Asking")}: ${money(car.asking_price)}` : t("مفيش سعر عرض للعربية دي", "This car has no asking price")) : undefined}>
              <Input inputMode="decimal" value={form.agreed_price} data-quote-price onChange={(e) => setForm({ ...form, agreed_price: e.target.value.replace(/[^0-9.]/g, "") })} /></Field>
            <Field label={t("الخصم", "Discount")}><Input inputMode="decimal" value={form.discount} onChange={(e) => setForm({ ...form, discount: e.target.value.replace(/[^0-9.]/g, "") })} /></Field>
            <Field label={t("مصاريف إضافية", "Extra fees")}><Input inputMode="decimal" value={form.extra_fees} onChange={(e) => setForm({ ...form, extra_fees: e.target.value.replace(/[^0-9.]/g, "") })} /></Field>
            <Field label={t("صالح لحد", "Valid until")}><Input placeholder="YYYY-MM-DD" value={form.valid_until} data-quote-valid onChange={(e) => setForm({ ...form, valid_until: e.target.value })} /></Field>
            <Field label={t("ملاحظات", "Notes")}><Input value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} /></Field>
            <Field label={t("صافي العرض", "Net")}>
              <Input readOnly className="opacity-70 font-black" value={money(Number(form.agreed_price || 0) + Number(form.extra_fees || 0))} /></Field>
            <div className="flex justify-end gap-2 sm:col-span-2">
              <Btn kind="ghost" onClick={() => setForm(null)}>{t("إلغاء", "Cancel")}</Btn>
              <Btn onClick={save} disabled={busy || !mayEdit} data-quote-save>{t("احفظ العرض", "Save the quotation")}</Btn>
            </div>
          </div>}
        </Modal>
      </Page>
    </div>
  );
}
