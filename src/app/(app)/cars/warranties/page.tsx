"use client";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { day, money, n } from "@/lib/format";
import { Badge, Btn, Card, Empty, Field, Input, Modal, Page, Select, Table, Td, useAsync } from "@/components/ui";

type W = { id: number; product_id: number; product_name: string; deal_id: number | null; customer_name: string | null;
  starts_on: string; ends_on: string; months: number; km_limit: string | null; provider: string | null; note: string | null;
  status: "active" | "expired" | "voided"; days_left: number };
type Data = { warranties: W[]; active: number; expired: number };

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

export default function Warranties() {
  const { t, toast } = useApp();
  const data = useAsync<Data>(() => api("cars/warranties"), []);
  const cars = useAsync<any[]>(() => api("cars/list").catch(() => []), []);
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ product: "", months: "12", km: "", provider: "", note: "", date: iso(new Date()) });
  const [busy, setBusy] = useState(false);
  const rows = data.data?.warranties ?? [];
  const list = (Array.isArray(cars.data) ? cars.data : (cars.data as any)?.cars ?? []) as any[];

  async function start() {
    if (!f.product) { toast(t("اختار العربية", "Pick the car"), "bad"); return; }
    setBusy(true);
    try {
      await api("cars/warranties", { method: "POST", body: { product_id: Number(f.product), months: Number(f.months || 12),
        km_limit: n(f.km) > 0 ? n(f.km).toFixed(2) : null, provider: f.provider.trim() || null, note: f.note.trim() || null, starts_on: f.date } });
      toast(t("الضمان بدأ", "Warranty started")); setOpen(false); data.reload();
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }
  async function voidW(x: W) {
    if (!confirm(t(`إلغاء ضمان ${x.product_name}؟`, "Void this warranty?"))) return;
    try { await api(`cars/warranties/${x.id}/void`, { method: "POST" }); toast(t("اتلغى", "Voided")); data.reload(); }
    catch (e) { toast(friendly(e), "bad"); }
  }

  return <Page title={t("الضمانات", "Warranties")} sub={t("ضمان كل عربية اتباعت: بدايته ومدته وحد الكيلومترات، وحالته سارية ولا خلصت.", "Warranty per sold car: start, length, km limit and whether it is still live.")}>
    <div className="mb-3 grid gap-2 sm:grid-cols-3">
      <Card><div className="text-xs font-bold text-mute">{t("سارية", "Active")}</div><div className="num mt-1 text-2xl font-black text-accent" dir="ltr">{data.data?.active ?? 0}</div></Card>
      <Card><div className="text-xs font-bold text-mute">{t("خلصت", "Expired")}</div><div className="num mt-1 text-2xl font-black text-mute" dir="ltr">{data.data?.expired ?? 0}</div></Card>
      <Card className="flex items-end"><Btn onClick={() => setOpen(true)} data-new-warranty>{t("بدء ضمان", "Start a warranty")}</Btn></Card>
    </div>
    <Card title={t("كل الضمانات", "All warranties")} action={<Btn kind="ghost" size="sm" onClick={() => data.reload()}>{t("تحديث", "Refresh")}</Btn>}>
      {data.error ? (
        /* خطأ ≠ «مفيش ضمانات»: لو القراءة فشلت بنقولها بالعربي بدل ما نعرض صفر كأن كل حاجة تمام */
        <div data-load-error className="rounded-xl border border-bad/40 bg-panel px-3 py-3 text-[12px] font-bold text-bad">
          {t("مقدرتش أقرا الضمانات — دي مشكلة في القراءة مش «مفيش ضمانات»", "Could not load warranties — a read error, not an empty list")}: {data.error}
        </div>
      ) : data.loading ? <div className="p-6 text-center text-mute">...</div> : rows.length === 0 ? <Empty>{t("مفيش ضمانات لسه", "No warranties yet")}</Empty> : (
        <Table head={[t("العربية", "Car"), t("العميل", "Customer"), t("من", "From"), t("إلى", "To"), t("المدة", "Months"), t("حد الكم", "Km limit"), t("المسؤول", "Provider"), t("الحالة", "Status"), ""]}>
          {rows.map((w) => <tr key={w.id} data-warranty={w.id}>
            <Td className="font-bold">{w.product_name}</Td>
            <Td>{w.customer_name || "-"}</Td>
            <Td className="num">{day(w.starts_on)}</Td>
            <Td className="num">{day(w.ends_on)}</Td>
            <Td className="num">{w.months}</Td>
            <Td className="num">{w.km_limit ? money(n(w.km_limit)) : "-"}</Td>
            <Td>{w.provider || "-"}</Td>
            <Td>{w.status === "active" ? <Badge kind="ok">{t("ساري", "Active")} {w.days_left > 0 ? `· ${w.days_left} ${t("يوم", "d")}` : ""}</Badge>
              : w.status === "expired" ? <Badge kind="mute">{t("خلص", "Expired")}</Badge> : <Badge kind="bad">{t("ملغي", "Voided")}</Badge>}</Td>
            <Td>{w.status === "active" && <Btn size="sm" kind="danger" onClick={() => voidW(w)}>{t("إلغاء", "Void")}</Btn>}</Td>
          </tr>)}
        </Table>
      )}
    </Card>

    <Modal open={open} onClose={() => setOpen(false)} title={t("بدء ضمان", "Start a warranty")}>
      <div className="grid gap-3">
        <Field label={t("العربية", "Car")}>
          <Select value={f.product} onChange={(e) => setF({ ...f, product: e.target.value })} data-w-product>
            <option value="">{t("اختار العربية", "Pick")}</option>
            {list.map((c: any) => <option key={c.product_id ?? c.id} value={c.product_id ?? c.id}>{c.name ?? c.display_name}</option>)}
          </Select>
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={t("تاريخ البداية", "Starts on")}><Input type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} dir="ltr" /></Field>
          <Field label={t("المدة (شهور)", "Months")}><Input value={f.months} onChange={(e) => setF({ ...f, months: e.target.value })} inputMode="numeric" dir="ltr" data-w-months /></Field>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={t("حد الكيلومترات", "Km limit")}><Input value={f.km} onChange={(e) => setF({ ...f, km: e.target.value })} inputMode="decimal" dir="ltr" /></Field>
          <Field label={t("المسؤول عن الضمان", "Provider")}><Input value={f.provider} onChange={(e) => setF({ ...f, provider: e.target.value })} placeholder={t("المعرض / شركة تانية", "Showroom / third party")} /></Field>
        </div>
        <Field label={t("ملاحظات", "Notes")}><Input value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></Field>
        <div className="flex justify-end gap-2"><Btn kind="ghost" onClick={() => setOpen(false)}>{t("إلغاء", "Cancel")}</Btn><Btn disabled={busy} onClick={start} data-w-save>{t("ابدأ الضمان", "Start")}</Btn></div>
      </div>
    </Modal>
  </Page>;
}
