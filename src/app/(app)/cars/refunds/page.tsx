"use client";
// رد الأموال: طلب ← اعتماد ← تنفيذ. الاعتماد مش تنفيذ، والتنفيذ بيعمل المستند الحقيقي.
// تلات أنواع: استرجاع عربية مباعة (مرتجع بيع) · إلغاء حجز ورد العربون (٢٢٠٠ يقفل) · رد مبلغ آخر (١٢٠٠ + خزينة).
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { moneyInt as money } from "@/lib/format";
import { Badge, Btn, Card, Field, Input, Modal, Page, Table, Td, cx, useAsync } from "@/components/ui";
import CancelReturnDialog from "@/components/CancelReturnDialog";

type Refund = { id: number; number: string; kind: string; kind_ar: string; status: string; status_ar: string;
  invoice_number: string | null; reservation_id: number | null; customer_name: string | null; car: string | null;
  amount: number; cash_amount: number; credit_amount: number; method_code: string | null;
  deposit_amount: number | null; forfeited_amount: number;
  return_number: string | null; created_at: string | null; reason: string | null };
type Payload = { refunds: Refund[]; statuses: { value: string; label: string }[]; counts: Record<string, number> };
type KindStat = { label: string; count: number; amount: number; paid: number };
type Summary = { total_paid: number; count: number; pending_amount: number; counts: Record<string, number>;
  by_kind: Record<string, KindStat>; by_method: Record<string, number>; recent: Refund[] };
type Report = { months: { month: string; count: number; paid: number; pending: number; cash: number; credit: number }[];
  by_kind: Record<string, { label: string; count: number; amount: number }>; rows: Refund[] };
type Reservation = { id: number; car: string | null; customer_name: string; customer_phone: string | null;
  amount: number; until_date: string | null };

const METHODS: [string, string, string][] = [["cash", "كاش من الخزينة", "Cash"], ["bank_transfer", "تحويل بنكي", "Bank transfer"],
  ["card", "بطاقة بنكية", "Card"], ["vodafone_cash", "فودافون كاش", "Vodafone Cash"]];
const KINDS: [string, string, string][] = [["car_return", "استرجاع عربية مباعة", "Return a sold car"],
  ["reservation", "إلغاء حجز ورد العربون", "Cancel a reservation"], ["other", "رد مبلغ آخر", "Other refund"]];

export default function RefundsPage() {
  const { t, can, toast, err } = useApp();
  const mayEdit = can("cars.update");
  const mayPay = can("sales.refund");
  const [tab, setTab] = useState(1);
  const [status, setStatus] = useState("");
  const data = useAsync<Payload>(() => api<Payload>(`cars/refunds${status ? `?status=${status}` : ""}`), [status]);
  const summary = useAsync<Summary>(() => api<Summary>("cars/refunds/summary"), []);
  const report = useAsync<Report>(() => api<Report>("cars/refunds/report"), []);
  const [toCancel, setToCancel] = useState<any>(null);
  const suppRet = useAsync<{ returns: { id: number; number: string; date: string | null; supplier_name: string | null;
    invoice_number: string | null; total: number; note: string | null;
    status?: string; status_ar?: string; cancel_reason?: string | null }[]; total: number }>(
    () => api("cars/refunds/supplier-returns"), []);
  const reservations = useAsync<{ reservations: Reservation[] }>(() => api<{ reservations: Reservation[] }>("cars/reservations"), []);
  const [form, setForm] = useState<{ kind: string; invoice_number: string; reservation_id: string; amount: string; reason: string } | null>(null);
  const [pay, setPay] = useState<{ id: number; method: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<{ found: boolean; total: number; paid: number; refundable: number;
    already_returned?: boolean; reason?: string | null } | null>(null);
  const rows = data.data?.refunds ?? [];
  const kindFilter = tab === 3 ? "car_return" : tab === 5 ? "reservation" : tab === 2 ? "other" : "";
  const shownRows = kindFilter ? rows.filter((r) => r.kind === kindFilter) : rows;
  const counts = data.data?.counts ?? {};
  const s = summary.data;

  async function run(fn: () => Promise<void>) { setBusy(true); try { await fn(); } catch (e) { err(e); } finally { setBusy(false); } }
  const reloadAll = () => { data.reload(); summary.reload(); report.reload(); reservations.reload(); };

  // استرجاع العربية: المبلغ مقفول على إجمالي الفاتورة — بنجيب الإجمالي من الفاتورة نفسها
  const loadPreview = async (num: string) => {
    if (!num.trim()) { setPreview(null); return; }
    try {
      const r = await api<{ found: boolean; total: number; paid: number; refundable: number; already_returned?: boolean; reason?: string | null }>(
        `cars/refunds/preview?invoice_number=${encodeURIComponent(num.trim())}`);
      setPreview(r);
      if (r?.found && !r.already_returned) setForm((f) => (f ? { ...f, amount: String(r.total) } : f));
    } catch { setPreview(null); }
  };

  const create = () => run(async () => {
    if (!form) return;
    const body: Record<string, unknown> = { kind: form.kind, amount: Number(form.amount || 0),
      reason: form.reason.trim() || null };
    if (form.kind === "reservation") body.reservation_id = Number(form.reservation_id || 0);
    else body.invoice_number = form.invoice_number.trim();
    await api("cars/refunds", { method: "POST", body });
    setForm(null); toast(t("اتفتح طلب رد الأموال", "Refund request created")); reloadAll();
  });

  const review = (id: number, approve: boolean) => run(async () => {
    await api(`cars/refunds/${id}/review`, { method: "POST", body: { approve } });
    toast(approve ? t("اتعتمد الطلب", "Approved") : t("اترفض الطلب", "Rejected")); reloadAll();
  });

  const execute = () => run(async () => {
    if (!pay) return;
    await api(`cars/refunds/${pay.id}/execute`, { method: "POST", body: { method_code: pay.method } });
    setPay(null); toast(t("اتنفذ الرد", "Refund executed")); reloadAll();
  });

  const pickedRes = form?.kind === "reservation"
    ? (reservations.data?.reservations ?? []).find((x) => String(x.id) === form.reservation_id) ?? null : null;
  const overDeposit = !!pickedRes && Number(form?.amount || 0) > Number(pickedRes.amount || 0);
  const canCreate = !!form && Number(form.amount || 0) > 0 &&
    (form.kind === "reservation" ? !!form.reservation_id : !!form.invoice_number.trim());
  const createBlock = !mayEdit ? t("مش عندك صلاحية", "No permission")
    : !form ? "" : !(Number(form.amount || 0) > 0) ? t("اكتب المبلغ المطلوب رده", "Enter the amount")
    : form.kind === "reservation" && !form.reservation_id ? t("اختار الحجز", "Pick the reservation")
    : form.kind !== "reservation" && !form.invoice_number.trim() ? t("اكتب رقم الفاتورة الأصلية", "Enter the original invoice")
    : overDeposit ? t("المبلغ أكبر من العربون المحصّل — أقصى مبلغ يترد هو العربون", "Amount is more than the deposit collected")
    : form.kind === "car_return" && preview?.already_returned ? t("العربية دي اترجعت بالكامل قبل كده", "This car was already fully returned")
    : form.kind === "car_return" && !preview?.found ? t("اكتب رقم فاتورة صحيح — المبلغ بيتقفل على إجماليها", "Enter a valid invoice number")
    : "";

  return (
    <Page title={t("رد الأموال والاسترجاع", "Refunds and returns")}
      sub={t("طلب ثم اعتماد ثم تنفيذ — والتنفيذ بيعمل المستند المحاسبي على المستند الأصلي",
        "Request, approve, then execute — execution posts against the original document")}
      action={mayEdit ? <Btn onClick={() => setForm({ kind: "car_return", invoice_number: "", reservation_id: "", amount: "", reason: "" })} data-rf-new>
        + {t("طلب رد أموال", "Refund request")}</Btn> : undefined}>
      <div className="mb-3 flex flex-wrap gap-2">
        {([[t("لوحة التحكم", "Dashboard"), 1], [t("رد الأموال", "Refunds"), 2],
          [t("مرتجعات السيارات", "Car returns"), 3], [t("مرتجعات الموردين", "Supplier returns"), 4],
          [t("إلغاء الحجوزات", "Reservation cancellations"), 5], [t("تقارير", "Reports"), 6]] as [string, number][]).map(([label, n]) => (
          <button key={n} onClick={() => setTab(n)} data-rf-tab={n}
            className={cx("rounded-xl border px-4 py-2 text-sm font-bold",
              tab === n ? "border-accent bg-accent text-accentink" : "border-line text-mute hover:bg-panel2")}>{label}</button>))}
      </div>

      {tab === 1 && <>
        <div className="mb-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <Card><div className="text-xs font-bold text-mute">{t("إجمالي المسترد", "Total refunded")}</div>
            <div className="num mt-1 text-2xl font-extrabold text-accent" data-rf-paid-total>{money(s?.total_paid ?? 0)}</div></Card>
          <Card><div className="text-xs font-bold text-mute">{t("قيد المراجعة", "Pending review")}</div>
            <div className="num mt-1 text-2xl font-extrabold" data-rf-count={0}>{counts.pending_review ?? 0}</div></Card>
          <Card><div className="text-xs font-bold text-mute">{t("مبالغ معلقة", "Pending amount")}</div>
            <div className="num mt-1 text-2xl font-extrabold text-warn" data-rf-pending-amount>{money(s?.pending_amount ?? 0)}</div></Card>
          <Card><div className="text-xs font-bold text-mute">{t("اتنفذ", "Executed")}</div>
            <div className="num mt-1 text-2xl font-extrabold text-ok" data-rf-count={2}>{counts.paid ?? 0}</div></Card>
        </div>
        <Card title={t("حسب النوع", "By type")}>
          <Table head={[t("النوع", "Type"), t("عدد", "Count"), t("الإجمالي", "Total"), t("المنفذ", "Executed")]}>
            {Object.entries(s?.by_kind ?? {}).map(([k, v]) => (
              <tr key={k} data-rf-kind={k}>
                <Td className="font-bold">{v.label}</Td><Td className="num">{v.count}</Td>
                <Td className="num">{money(v.amount)}</Td><Td className="num text-ok">{money(v.paid)}</Td></tr>))}
          </Table>
        </Card>
      </>}

      {[2, 3, 5].includes(tab) && <Card title={tab === 3 ? t("مرتجعات السيارات", "Car returns")
          : tab === 5 ? t("إلغاء الحجوزات", "Reservation cancellations") : t("رد الأموال", "Refunds")} action={
        <select value={status} onChange={(e) => setStatus(e.target.value)} data-rf-filter
          className="rounded-xl border border-line bg-field px-3 py-2 text-sm font-bold">
          <option value="">{t("كل الحالات", "All")}</option>
          {(data.data?.statuses ?? []).map((x) => <option key={x.value} value={x.value}>{x.label}</option>)}
        </select>}>
        {data.error ? <p className="text-sm font-bold text-bad">{friendly(data.error)}</p> : null}
        {shownRows.length === 0 && !data.loading ? <p className="py-6 text-center text-sm text-mute" data-rf-empty>
          {t("مفيش طلبات رد أموال لسه.", "No refund requests yet.")}</p> : null}
        {shownRows.length > 0 && <Table head={[t("الطلب", "Request"), t("النوع", "Type"), t("المستند", "Document"),
          t("العميل", "Customer"), t("العربية", "Car"), t("المبلغ", "Amount"), t("الحالة", "Status"), t("إجراء", "Action")]}>
          {shownRows.map((r) => (
            <tr key={r.id} data-rf-row={r.id}>
              <Td className="font-bold">{r.number}</Td>
              <Td>{r.kind_ar}</Td>
              <Td className="num">{r.invoice_number || (r.reservation_id ? `حجز #${r.reservation_id}` : "—")}</Td>
              <Td>{r.customer_name || "—"}</Td>
              <Td>{r.car || "—"}</Td>
              <Td className="num">{money(r.amount)}
                {r.kind === "reservation" ? <span className="mt-0.5 block text-[11px] font-bold text-mute" data-rf-split={r.id}>
                  {t("العربون", "Deposit")} {money(r.deposit_amount ?? r.amount)} · {t("المردود", "Refunded")} {money(r.cash_amount)} · {t("رسوم إلغاء", "Cancellation fee")} {money(r.forfeited_amount)}
                </span> : null}</Td>
              <Td>{r.status_ar}{r.return_number ? <span className="ms-1 text-xs text-mute">({r.return_number})</span> : null}</Td>
              <Td>
                {r.status === "pending_review" && mayPay && <span className="flex gap-1">
                  <Btn size="sm" onClick={() => review(r.id, true)} disabled={busy} data-rf-approve={r.id}>{t("اعتماد", "Approve")}</Btn>
                  <Btn size="sm" kind="ghost" onClick={() => review(r.id, false)} disabled={busy} data-rf-reject={r.id}>{t("رفض", "Reject")}</Btn>
                </span>}
                {r.status === "approved" && mayPay && <Btn size="sm" onClick={() => setPay({ id: r.id, method: "cash" })} disabled={busy} data-rf-execute={r.id}>
                  {t("تنفيذ الرد", "Execute")}</Btn>}
                {r.status === "paid" && <span className="text-xs text-mute">{t("نقدي", "Cash")} {money(r.cash_amount)} · {t("آجل", "Credit")} {money(r.credit_amount)}</span>}
                {r.status !== "pending_review" && r.status !== "approved" && r.status !== "paid" ? <span className="text-mute">—</span> : null}
              </Td>
            </tr>
          ))}
        </Table>}
      </Card>}

      {tab === 4 && <Card title={t("مرتجعات الموردين", "Supplier returns")}
        action={<Btn onClick={() => window.open("/purchases/returns", "_self")} data-supp-returns-new>
          {t("＋ مرتجع مورد جديد", "+ New supplier return")}</Btn>}>
        <p className="mb-2 rounded-lg border border-line bg-panel2/60 px-2 py-1.5 text-[11px] font-bold text-mute">
          {t("مرتجع المورد بيقلّل المخزون ورصيد المورد وبيترحّل قيده تلقائيًا — بيتعمل من شاشة «مرتجعات المشتريات».",
            "A supplier return lowers stock and the supplier balance, and posts its entry automatically.")}</p>
        {(suppRet.data?.returns ?? []).length === 0 ? <p className="py-6 text-center text-sm text-mute" data-supp-returns-empty>
          {t("مفيش مرتجعات موردين لسه.", "No supplier returns yet.")}</p> :
          <Table head={[t("المرتجع", "Return"), t("التاريخ", "Date"), t("المورد", "Supplier"),
            t("أمر الشراء", "Purchase order"), t("القيمة", "Value"), t("الحالة", "Status"), ""]}>
            {(suppRet.data?.returns ?? []).map((r) => (
              <tr key={r.id} data-supp-return={r.id}>
                <Td className="font-bold">{r.number}</Td><Td className="num">{r.date || "—"}</Td>
                <Td>{r.supplier_name || "—"}</Td><Td className="num">{r.invoice_number || "—"}</Td>
                <Td className="num">{money(r.total)}</Td>
                <Td><Badge kind={r.status === "posted" ? "ok" : (r.status === "canceled" ? "mute" : "warn")}>{r.status_ar || (r.status === "posted" ? "مرحّل" : "بدون قيد")}</Badge></Td>
                <Td>{r.status === "posted" && <Btn size="sm" kind="danger" data-cancel-return={r.id}
                  onClick={() => setToCancel(r)}>{t("إلغاء المرتجع", "Cancel")}</Btn>}</Td></tr>))}
          </Table>}
      </Card>}

      {tab === 6 && <Card title={t("تقرير الاسترجاع", "Refund report")}>
        <Table head={[t("الشهر", "Month"), t("عدد", "Count"), t("منفذ", "Executed"), t("معلق", "Pending"),
          t("نقدي", "Cash"), t("على الحساب", "On account")]}>
          {(report.data?.months ?? []).map((m) => (
            <tr key={m.month} data-rf-month={m.month}>
              <Td className="num font-bold">{m.month}</Td><Td className="num">{m.count}</Td>
              <Td className="num text-ok">{money(m.paid)}</Td><Td className="num text-warn">{money(m.pending)}</Td>
              <Td className="num">{money(m.cash)}</Td><Td className="num">{money(m.credit)}</Td></tr>))}
        </Table>
        {(report.data?.months ?? []).length === 0 && <p className="py-6 text-center text-sm text-mute">
          {t("مفيش حركات استرجاع في الفترة دي.", "No refund activity in this period.")}</p>}
      </Card>}

      <Modal open={!!form} onClose={() => setForm(null)} title={t("طلب رد أموال", "Refund request")}>
        <div className="grid gap-3">
          <Field label={t("النوع", "Type")}>
            <select value={form?.kind ?? "car_return"} data-rf-kind
              onChange={(e) => setForm({ ...(form ?? { kind: "car_return", invoice_number: "", reservation_id: "", amount: "", reason: "" }), kind: e.target.value })}
              className="w-full rounded-xl border border-line bg-field px-3 py-2.5 text-sm font-bold">
              {KINDS.map(([v, ar, en]) => <option key={v} value={v}>{t(ar, en)}</option>)}
            </select>
          </Field>
          {form?.kind === "reservation" ? <Field label={t("الحجز", "Reservation")} hint={t("العربون المحصّل هو أقصى مبلغ يترد", "The deposit collected is the maximum refundable")}>
            <select value={form.reservation_id} data-rf-reservation
              onChange={(e) => {
                const r = (reservations.data?.reservations ?? []).find((x) => String(x.id) === e.target.value);
                setForm({ ...form, reservation_id: e.target.value, amount: r ? String(r.amount) : form.amount });
              }}
              className="w-full rounded-xl border border-line bg-field px-3 py-2.5 text-sm font-bold">
              <option value="">—</option>
              {(reservations.data?.reservations ?? []).map((r) => (
                <option key={r.id} value={r.id}>{r.car ?? ""} — {r.customer_name} · {money(r.amount)}</option>))}
            </select>
          </Field> : <Field label={t("رقم فاتورة البيع", "Sales invoice number")} hint={t("الفاتورة الأصلية — مفيش رد من غيرها", "The original invoice is required")}>
            <Input value={form?.invoice_number ?? ""} data-rf-invoice
              onChange={(e) => { const v = e.target.value;
                setForm({ ...(form ?? { kind: "car_return", invoice_number: "", reservation_id: "", amount: "", reason: "" }), invoice_number: v });
                if ((form?.kind ?? "car_return") === "car_return") loadPreview(v); }} />
          </Field>}
          {form?.kind === "car_return" ? <Field label={t("المبلغ (مقفول على إجمالي الفاتورة)", "Amount (locked to the invoice total)")}>
            <div className="num w-full rounded-xl border border-line bg-field/60 px-3 py-2.5 text-sm font-extrabold text-mute" data-rf-amount-locked>
              {money(preview?.found ? preview.total : 0)}
            </div>
            <p className="mt-1 rounded-lg border border-warn/40 bg-warn/10 px-2 py-1.5 text-[11px] font-bold text-warn" data-rf-return-warning>
              {t("العربية هترجع للمخزن والبيع هيتلغي بالكامل — لو العميل هياخد فلوس ويكمّل معاه العربية، استخدم «رد مبلغ آخر».",
                "The car goes back to stock and the whole sale is cancelled. If the customer keeps the car and just takes money back, use Other refund.")}
            </p>
          </Field> : <Field label={t("المبلغ المطلوب رده", "Amount to refund")}>
            <Input value={form?.amount ?? ""} inputMode="decimal" data-rf-amount
              onChange={(e) => setForm({ ...(form ?? { kind: "car_return", invoice_number: "", reservation_id: "", amount: "", reason: "" }), amount: e.target.value })} />
          </Field>}
          {form?.kind === "reservation" && pickedRes ? <div className="grid grid-cols-3 gap-2 rounded-xl border border-line bg-field px-3 py-2" data-rf-split-box>
            <div><div className="text-[11px] font-bold text-mute">{t("العربون", "Deposit")}</div>
              <div className="num text-sm font-extrabold" data-rf-deposit>{money(pickedRes.amount)}</div></div>
            <div><div className="text-[11px] font-bold text-mute">{t("المردود للعميل", "Refunded")}</div>
              <div className="num text-sm font-extrabold text-ok" data-rf-refund>{money(Number(form.amount || 0))}</div></div>
            <div><div className="text-[11px] font-bold text-mute">{t("محتجز كرسوم إلغاء", "Kept as cancellation fee")}</div>
              <div className="num text-sm font-extrabold text-warn" data-rf-fee>{money(Math.max(0, Number(pickedRes.amount || 0) - Number(form.amount || 0)))}</div></div>
            <p className="col-span-3 text-[11px] text-mute">{t("التلات أرقام دي بتتسجل في القيد وكشف حساب العميل: العربون كله يتقفل، المردود يخرج من الخزينة، والباقي إيراد إلغاء حجوزات.",
              "All three are posted: the whole deposit is closed, the refund leaves the treasury, and the rest is cancellation income.")}</p>
          </div> : null}
          <Field label={t("السبب", "Reason")}>
            <Input value={form?.reason ?? ""} data-rf-reason
              onChange={(e) => setForm({ ...(form ?? { kind: "car_return", invoice_number: "", reservation_id: "", amount: "", reason: "" }), reason: e.target.value })} />
          </Field>
          {createBlock && <p className="rounded-lg border border-bad/40 bg-bad/10 px-2 py-1 text-xs font-bold text-bad" data-rf-block>
            {t("الطلب مقفول: ", "Blocked: ")}{createBlock}</p>}
          <div className="flex justify-end gap-2">
            <Btn kind="ghost" onClick={() => setForm(null)}>{t("إلغاء", "Cancel")}</Btn>
            <Btn onClick={create} disabled={busy || !canCreate} data-rf-create>
              {busy ? "..." : t("افتح الطلب", "Create")}</Btn>
          </div>
        </div>
      </Modal>

      <Modal open={!!pay} onClose={() => setPay(null)} title={t("تنفيذ الرد", "Execute the refund")}>
        <p className="mb-3 text-sm">{t("الرد النقدي بيتحدد باللي اتدفع فعلًا، والباقي بيتقفل على حساب العميل.",
                                        "The cash part is limited to what was actually paid; the rest closes the customer balance.")}</p>
        <Field label={t("طريقة الرد", "Refund method")}>
          <select value={pay?.method ?? "cash"} onChange={(e) => setPay({ id: pay!.id, method: e.target.value })} data-rf-method
            className="w-full rounded-xl border border-line bg-field px-3 py-2.5 text-sm font-bold">
            {METHODS.map(([v, ar, en]) => <option key={v} value={v}>{t(ar, en)}</option>)}
          </select>
        </Field>
        <div className="mt-4 flex justify-end gap-2">
          <Btn kind="ghost" onClick={() => setPay(null)}>{t("إلغاء", "Cancel")}</Btn>
          <Btn onClick={execute} disabled={busy} data-rf-confirm>{busy ? "..." : t("نفّذ الرد", "Execute")}</Btn>
        </div>
      </Modal>
      <CancelReturnDialog open={!!toCancel} number={toCancel?.number ?? ""}
        onClose={() => setToCancel(null)}
        onConfirm={async (reason) => {
          try {
            await api(`purchases/returns/${toCancel.id}/cancel`, { method: "POST", body: { confirm: true, reason } });
            setToCancel(null); suppRet.reload();
          } catch (e) { toast(friendly(e), "bad"); }
        }} />
    </Page>
  );
}
