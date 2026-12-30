"use client";
// صفقات الاستبدال: قايمة الصفقات. الصفقة هنا بيانات بس — مسودة، وصفر حركة مخزون وصفر قيد محاسبي.
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Btn, Card, Field, Input, Modal, Page, Table, Td, useAsync } from "@/components/ui";

type Deal = { id: number; number: string; status: string; status_ar: string; customer_name: string | null;
  customer_phone: string | null; car: string; created_at: string | null };
type Status = { value: string; label: string };

const fmtDate = (s: string | null) => (s ? s.slice(0, 10) : "—");

export default function ExchangeList({ onOpen }: { onOpen?: (id: number) => void }) {
  const { t, can, toast, err } = useApp();
  const router = useRouter();
  const mayEdit = can("cars.update");
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ customer_name: "", customer_phone: "" });
  const [busy, setBusy] = useState(false);
  const qs = [status ? `status=${encodeURIComponent(status)}` : "", q.trim() ? `q=${encodeURIComponent(q.trim())}` : ""]
    .filter(Boolean).join("&");
  const list = useAsync<{ deals: Deal[]; statuses: Status[] }>(() => api(`cars/exchanges${qs ? `?${qs}` : ""}`), [qs]);
  const deals = list.data?.deals ?? [];
  const statuses = list.data?.statuses ?? [];

  async function create() {
    if (form.customer_name.trim().length < 2) { toast(t("اكتب اسم العميل الأول", "Enter the customer first"), "bad"); return; }
    setBusy(true);
    try {
      const d = await api<{ id: number }>("cars/exchanges", { method: "POST",
        body: { customer_name: form.customer_name.trim(), customer_phone: form.customer_phone.trim() || null } });
      toast(t("اتفتحت صفقة جديدة كمسودة", "New draft deal created"));
      (onOpen ? onOpen(d.id) : router.push(`/cars/exchanges/${d.id}`));
    } catch (e) { err(e); } finally { setBusy(false); }
  }

  return (
    <Page title={t("الاستبدالات المسجّلة", "Recorded exchanges")} sub={t("العربية اللي بتيجي من عميل مقابل عربية من عندك — الصفقة مسودة لحد ما تتقدم", "A customer's car against one of yours — the deal stays a draft until it moves on")}
      action={mayEdit ? <Btn onClick={() => { setForm({ customer_name: "", customer_phone: "" }); setOpen(true); }} data-ex-new>
        + {t("استبدال", "Exchange")}</Btn> : undefined}>
      <Card title={t("الصفقات", "Deals")}>
        <div className="mb-3 flex flex-wrap items-end gap-2">
          <div className="min-w-[220px] flex-1">
            <Field label={t("بحث", "Search")}>
              <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("رقم الصفقة، اسم العميل، الشاسيه", "Deal no, customer, chassis")} data-ex-search />
            </Field>
          </div>
          <div className="min-w-[180px]">
            <Field label={t("الحالة", "Status")}>
              <select value={status} onChange={(e) => setStatus(e.target.value)} data-ex-status-filter
                className="w-full rounded-xl border border-line bg-field px-3 py-2.5 text-sm font-bold">
                <option value="">{t("كل الحالات", "All statuses")}</option>
                {statuses.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
              </select>
            </Field>
          </div>
        </div>
        {list.error ? <p className="text-sm font-bold text-bad">{friendly(list.error)}</p> : null}
        {deals.length === 0 && !list.loading ? <p className="py-6 text-center text-sm text-mute" data-ex-empty>
          {t("مفيش استبدالات لسه — ابدأ واحد من زر «استبدال جديد».", "No exchanges yet — start one from the New exchange button.")}</p> : null}
        {deals.length > 0 && <Table head={[t("الصفقة", "Deal"), t("الحالة", "Status"), t("العميل", "Customer"), t("عربية العميل", "Customer car"), t("التاريخ", "Date")]}>
          {deals.map((d) => (
            <tr key={d.id} data-ex-row={d.id} className="cursor-pointer hover:bg-panel2" onClick={() => (onOpen ? onOpen(d.id) : router.push(`/cars/exchanges/${d.id}`))}>
              <Td className="font-bold">{d.number}</Td>
              <Td>{d.status_ar}</Td>
              <Td>{d.customer_name || "—"}{d.customer_phone ? <span className="ms-1 text-xs text-mute">{d.customer_phone}</span> : null}</Td>
              <Td>{d.car || "—"}</Td>
              <Td className="num">{fmtDate(d.created_at)}</Td>
            </tr>
          ))}
        </Table>}
      </Card>
      <Modal open={open} onClose={() => setOpen(false)} title={t("استبدال جديد", "New exchange")}>
        <div className="grid gap-3">
          <Field label={t("اسم العميل", "Customer name")} hint={t("مفيش صفقة من غير عميل", "No deal without a customer")}>
            <Input value={form.customer_name} onChange={(e) => setForm({ ...form, customer_name: e.target.value })} data-ex-customer-name />
          </Field>
          <Field label={t("الموبايل", "Phone")} hint={t("اختياري", "Optional")}>
            <Input value={form.customer_phone} onChange={(e) => setForm({ ...form, customer_phone: e.target.value })} data-ex-customer-phone />
          </Field>
          <div className="flex justify-end gap-2">
            <Btn kind="ghost" onClick={() => setOpen(false)}>{t("إلغاء", "Cancel")}</Btn>
            <Btn onClick={create} disabled={busy} data-ex-create>{busy ? "..." : t("افتح الاستبدال", "Open the exchange")}</Btn>
          </div>
        </div>
      </Modal>
    </Page>
  );
}
