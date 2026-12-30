"use client";
// حجز وعربون: شاشة لوحدها. المحجوز بعربونه وميعاده، والمتاح بيتحجز من نفس المكان،
// وإلغاء الحجز بيرجّع العربية للمعرض ويسيب سجل العربون زي ما هو.
import Link from "next/link";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { moneyInt as money, num } from "@/lib/format";
import { Btn, Card, Field, Input, Modal, Page, Table, Td, useAsync } from "@/components/ui";
import { DateInput } from "@/components/DateInput";

type Car = { product_id: number; name: string; code: string; status: string; status_label: string;
  asking_price: number; reserved_by: string | null; reserved_phone?: string | null; reserved_amount: number | null; reserved_until: string | null };

export default function ReservePage() {
  const { t, can, toast, err } = useApp();
  const mayEdit = can("cars.update");
  const list = useAsync<{ vehicles: Car[] }>(() => api("cars/vehicles"), []);
  const [form, setForm] = useState<{ car: Car; name: string; phone: string; amount: string; date: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const rows = list.data?.vehicles ?? [];
  const reserved = rows.filter((v) => v.reserved_by);
  const free = rows.filter((v) => !v.reserved_by && v.status !== "sold" && v.status !== "delivered");

  async function save() {
    if (!form) return;
    if (!form.name.trim()) { toast(t("اكتب اسم الحاجز", "Type the customer's name"), "bad"); return; }
    setBusy(true);
    try {
      await api(`cars/vehicles/${form.car.product_id}/reserve`, { method: "POST", body: {
        customer_name: form.name, amount: Number(form.amount || 0), until_date: form.date || null } });
      setForm(null); list.reload(); toast(t("اتسجل الحجز والعربون", "Reservation and deposit saved"), "ok");
    } catch (e) { err(new Error(friendly(e))); } finally { setBusy(false); }
  }

  async function release(car: Car) {
    try {
      await api(`cars/vehicles/${car.product_id}/release`, { method: "POST" });
      list.reload(); toast(t("اتلغى الحجز", "Reservation released"), "ok");
    } catch (e) { err(new Error(friendly(e))); }
  }

  return (
    <div style={{ "--accent": "249 115 22" } as React.CSSProperties}>
      <Page title={t("حجز وعربون", "Reservations & deposits")}
        sub={t("مين حاجز أنهي عربية، دافع كام، لحد إمتى — والإلغاء بيرجّعها للمعرض", "Who is holding which car, how much they paid and until when — releasing puts it back on the lot")}>
        <Card className="mb-4" title={`${t("محجوزة", "Reserved")} · ${num(reserved.length)}`}>
          {reserved.length === 0 ? <div className="rounded-xl border border-dashed border-line p-6 text-center text-mute">
              {t("مفيش عربيات محجوزة دلوقتي.", "No cars are reserved right now.")}
            </div>
          : <Table head={[t("العربية", "Car"), t("الحاجز", "Customer"), t("العربون", "Deposit"), t("محجوزة لحد", "Held until"), ""]}>
              {reserved.map((v) => (
                <tr key={v.product_id} data-reserved-row={v.product_id}>
                  <Td><Link href={`/cars/${v.product_id}`} className="font-bold hover:underline">{v.name}</Link>
                    <span className="num ms-1 text-[11px] text-mute">{v.code}</span></Td>
                  <Td>{v.reserved_by}{v.reserved_phone ? <span className="num ms-1 text-[11px] text-mute">{v.reserved_phone}</span> : null}</Td>
                  <Td className="num text-center">{money(v.reserved_amount ?? 0)}</Td>
                  <Td className="num text-center">{v.reserved_until ?? "—"}</Td>
                  <Td className="text-center"><Btn kind="danger" disabled={!mayEdit} onClick={() => release(v)} data-release={v.product_id}>{t("إلغاء الحجز", "Release")}</Btn></Td>
                </tr>))}
            </Table>}
        </Card>

        <Card title={`${t("متاحة للحجز", "Available to reserve")} · ${num(free.length)}`}>
          <Table head={[t("العربية", "Car"), t("الحالة", "Status"), t("سعر البيع المطلوب", "Asking"), ""]}>
            {free.map((v) => (
              <tr key={v.product_id} data-free-row={v.product_id} className="hover:bg-panel2">
                <Td><Link href={`/cars/${v.product_id}`} className="font-bold hover:underline">{v.name}</Link>
                  <span className="num ms-1 text-[11px] text-mute">{v.code}</span></Td>
                <Td className="text-center">{v.status_label}</Td>
                <Td className="num text-center">{money(v.asking_price)}</Td>
                <Td className="text-center"><Btn kind="soft" disabled={!mayEdit} onClick={() => setForm({ car: v, name: "", phone: "", amount: "", date: "" })} data-reserve-btn={v.product_id}>{t("احجز", "Reserve")}</Btn></Td>
              </tr>))}
          </Table>
        </Card>

        <Modal open={!!form} onClose={() => setForm(null)} title={form ? `${t("حجز", "Reserve")} ${form.car.name}` : ""}>
          {form && <div className="grid gap-3" data-reserve-modal>
            <Field label={t("اسم الحاجز", "Customer")}><Input autoFocus value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
            <Field label={t("التليفون", "Phone")}><Input dir="ltr" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></Field>
            <Field label={t("العربون", "Deposit")} hint={t("بيدخل الخزينة", "Goes to the treasury")}>
              <Input inputMode="decimal" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} /></Field>
            <Field label={t("محجوزة لحد", "Held until")}><DateInput value={form.date} onChange={(x) => setForm({ ...form, date: x })} /></Field>
            <div className="flex justify-end gap-2">
              <Btn kind="ghost" onClick={() => setForm(null)}>{t("إلغاء", "Cancel")}</Btn>
              <Btn onClick={save} disabled={busy} data-reserve-confirm>{t("سجّل الحجز", "Save the reservation")}</Btn>
            </div>
          </div>}
        </Modal>
      </Page>
    </div>
  );
}
