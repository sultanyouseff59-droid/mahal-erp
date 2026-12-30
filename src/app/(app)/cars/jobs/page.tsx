"use client";
// فحص وأوامر شغل: كل الفحوص وأوامر الشغل في المعرض في شاشة واحدة، وكل بند بيتضاف على
// تكلفة العربية الحقيقية، والقفل بيسجل الفرق في سجل الحركة.
import Link from "next/link";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { moneyInt as money, num } from "@/lib/format";
import { Btn, Card, Field, Input, Modal, Page, Table, Td, cx, useAsync } from "@/components/ui";

type Job = { id: number; product_id: number; car: string | null; code: string | null; kind: string; title: string;
  vendor: string | null; status: string; opened_on: string | null; closed_on: string | null;
  odometer_km: number | null; total: number; lines: { id: number; description: string; amount: number }[] };
type Car = { product_id: number; name: string; code: string };

export default function JobsPage() {
  const { t, can, toast, err } = useApp();
  const mayEdit = can("cars.update");
  const jobs = useAsync<{ jobs: Job[]; open: number; total: number }>(() => api("cars/jobs"), []);
  const cars = useAsync<{ vehicles: Car[] }>(() => api("cars/vehicles"), []);
  const [only, setOnly] = useState<"all" | "open" | "closed">("open");
  const [form, setForm] = useState<{ product_id: string; kind: string; title: string; vendor: string; odometer: string } | null>(null);
  const [line, setLine] = useState<{ job: Job; description: string; amount: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const rows = (jobs.data?.jobs ?? []).filter((j) => only === "all" || j.status === only);
  const fmt = (d: string | null) => (d ? d.split("-").reverse().join("/") : "—");

  async function openJob() {
    if (!form) return;
    if (!form.product_id) { toast(t("اختار العربية", "Pick the car"), "bad"); return; }
    if (!form.title.trim()) { toast(t("اكتب اسم الفحص أو أمر الشغل", "Type a title"), "bad"); return; }
    setBusy(true);
    try {
      await api(`cars/vehicles/${form.product_id}/jobs`, { method: "POST", body: {
        kind: form.kind, title: form.title, vendor: form.vendor || null,
        odometer_km: form.odometer ? Number(form.odometer.replace(/[^0-9]/g, "")) : null } });
      setForm(null); jobs.reload(); toast(t("اتفتح أمر الشغل", "Job opened"), "ok");
    } catch (e) { err(new Error(friendly(e))); } finally { setBusy(false); }
  }

  async function addLine() {
    if (!line) return;
    const amount = Number(line.amount.replace(/[^0-9.]/g, ""));
    if (!line.description.trim() || !amount) { toast(t("اكتب البند والمبلغ", "Type the line and amount"), "bad"); return; }
    setBusy(true);
    try {
      await api(`cars/jobs/${line.job.id}/lines`, { method: "POST", body: { description: line.description, amount } });
      setLine(null); jobs.reload(); toast(t("اتضاف البند على تكلفة العربية", "Added to the car cost"), "ok");
    } catch (e) { err(new Error(friendly(e))); } finally { setBusy(false); }
  }

  async function close(job: Job) {
    try { await api(`cars/jobs/${job.id}/close`, { method: "POST" }); jobs.reload(); toast(t("اتقفل أمر الشغل", "Job closed"), "ok"); }
    catch (e) { err(new Error(friendly(e))); }
  }

  return (
    <div style={{ "--accent": "249 115 22" } as React.CSSProperties}>
      <Page title={t("فحص وأوامر شغل", "Inspections & work orders")}
        sub={t("كل فحص أو أمر شغل على أي عربية، وبنده بتتحسب على تكلفتها الحقيقية", "Every inspection and work order on any car; its lines go into the real cost")}
        action={<Btn disabled={!mayEdit} data-job-new
          onClick={() => setForm({ product_id: "", kind: "inspection", title: "", vendor: "", odometer: "" })}>
          + {t("فحص أو أمر شغل", "Inspection or work order")}</Btn>}>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          {([["open", "المفتوح", "Open"], ["closed", "المقفول", "Closed"], ["all", "الكل", "All"]] as const).map(([k, ar, en]) => (
            <button key={k} type="button" onClick={() => setOnly(k)} data-jobs-filter={k}
              className={cx("rounded-full border px-3 py-1.5 text-xs font-bold",
                only === k ? "border-accent bg-accent/15 text-accent" : "border-line text-mute hover:bg-panel2")}>{t(ar, en)}</button>))}
          <span className="ms-auto text-[11.5px] font-bold text-mute">
            {t("مفتوح", "open")} {num(jobs.data?.open ?? 0)} · {t("تكلفة البنود", "lines cost")} <span className="num">{money(jobs.data?.total ?? 0)}</span>
          </span>
        </div>

        <Card>
          {jobs.loading ? <div className="p-6 text-center text-mute">...</div>
            : rows.length === 0 ? <div className="rounded-xl border border-dashed border-line p-8 text-center text-mute">
                {t("مفيش أوامر شغل في القايمة دي.", "No work orders in this list.")}
              </div>
            : <Table head={[t("العربية", "Car"), t("النوع", "Kind"), t("البند", "Title"), t("الورشة", "Vendor"),
                t("العداد", "Odometer"), t("التكلفة", "Cost"), t("الحالة", "Status"), t("التاريخ", "Date"), ""]}>
                {rows.map((j) => (
                  <tr key={j.id} data-job-row={j.id}>
                    <Td><Link href={`/cars/${j.product_id}`} className="font-bold hover:underline">{j.car ?? `#${j.product_id}`}</Link>
                      <span className="num ms-1 text-[11px] text-mute">{j.code}</span></Td>
                    <Td className="text-center">{j.kind === "inspection" ? t("فحص", "Inspection") : t("أمر شغل", "Work order")}</Td>
                    <Td>{j.title}</Td>
                    <Td>{j.vendor ?? "—"}</Td>
                    <Td className="num text-center">{j.odometer_km != null ? num(j.odometer_km) : "—"}</Td>
                    <Td className="num text-center">{money(j.total)}</Td>
                    <Td className={cx("text-center font-bold", j.status === "open" ? "text-accent" : "text-mute")}>
                      {j.status === "open" ? t("مفتوح", "Open") : t("مقفول", "Closed")}</Td>
                    <Td className="num text-center text-[11.5px]">{fmt(j.closed_on ?? j.opened_on)}</Td>
                    <Td className="text-center">
                      {j.status === "open" && <span className="flex justify-center gap-1">
                        <Btn kind="ghost" disabled={!mayEdit} onClick={() => setLine({ job: j, description: "", amount: "" })} data-job-line={j.id}>+ {t("بند", "Line")}</Btn>
                        <Btn kind="ghost" disabled={!mayEdit} onClick={() => close(j)} data-job-close={j.id}>{t("إقفال", "Close")}</Btn>
                      </span>}
                    </Td>
                  </tr>))}
              </Table>}
        </Card>

        <Modal open={!!form} onClose={() => setForm(null)} title={t("فحص أو أمر شغل جديد", "New inspection or work order")}>
          {form && <div className="grid gap-3" data-job-modal>
            <Field label={t("العربية", "Car")}>
              <select value={form.product_id} onChange={(e) => setForm({ ...form, product_id: e.target.value })}
                className="w-full rounded-xl border border-line bg-field px-2 py-2 text-sm font-bold">
                <option value="">{t("اختار العربية", "Pick the car")}</option>
                {(cars.data?.vehicles ?? []).map((c) => <option key={c.product_id} value={c.product_id}>{c.name}</option>)}
              </select></Field>
            <Field label={t("النوع", "Kind")}>
              <select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}
                className="w-full rounded-xl border border-line bg-field px-2 py-2 text-sm font-bold">
                <option value="inspection">{t("فحص", "Inspection")}</option>
                <option value="work">{t("أمر شغل", "Work order")}</option>
              </select></Field>
            <Field label={t("البند", "Title")}><Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></Field>
            <Field label={t("الورشة", "Vendor")}><Input value={form.vendor} onChange={(e) => setForm({ ...form, vendor: e.target.value })} /></Field>
            <Field label={t("العداد (كم)", "Odometer")}><Input inputMode="numeric" value={form.odometer} onChange={(e) => setForm({ ...form, odometer: e.target.value })} /></Field>
            <div className="flex justify-end gap-2">
              <Btn kind="ghost" onClick={() => setForm(null)}>{t("إلغاء", "Cancel")}</Btn>
              <Btn onClick={openJob} disabled={busy} data-job-save>{t("افتح", "Open")}</Btn>
            </div>
          </div>}
        </Modal>

        <Modal open={!!line} onClose={() => setLine(null)} title={line ? `${t("بند على", "Line on")} ${line.job.car ?? ""}` : ""}>
          {line && <div className="grid gap-3" data-job-line-modal>
            <Field label={t("البند", "Description")}><Input autoFocus value={line.description} onChange={(e) => setLine({ ...line, description: e.target.value })} /></Field>
            <Field label={t("المبلغ", "Amount")}><Input inputMode="decimal" value={line.amount} onChange={(e) => setLine({ ...line, amount: e.target.value })} /></Field>
            <div className="flex justify-end gap-2">
              <Btn kind="ghost" onClick={() => setLine(null)}>{t("إلغاء", "Cancel")}</Btn>
              <Btn onClick={addLine} disabled={busy} data-job-line-save>{t("حفظ البند", "Save the line")}</Btn>
            </div>
          </div>}
        </Modal>
      </Page>
    </div>
  );
}
