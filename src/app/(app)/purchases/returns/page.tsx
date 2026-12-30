"use client";
/** مرتجعات المشتريات: مورد ← أمر شراء/استلام ← الأصناف والكميات المرتجعة ← القيمة ← حفظ.
 *  المستند هو نفسه `PurchaseReturn` (المخزون بيقل، رصيد المورد بيقل، والقيد بيترحّل). */
import { WithIcon } from "@/components/PayIcon";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { dt, money, num } from "@/lib/format";
import { Badge, Btn, Card, Empty, Input, Page, Select, Table, Td, useAsync } from "@/components/ui";
import CancelReturnDialog from "@/components/CancelReturnDialog";

type Sup = { id: number; name: string; phone?: string | null };

export default function PurchaseReturns() {
  const { t } = useApp();
  const [supId, setSupId] = useState("");
  const [invId, setInvId] = useState<number | null>(null);
  const [qty, setQty] = useState<Record<number, string>>({});
  const [method, setMethod] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [canceling, setCanceling] = useState<number | null>(null);
  const [toCancel, setToCancel] = useState<any>(null);
  const [err, setErr] = useState("");
  const [okMsg, setOkMsg] = useState("");

  const sups = useAsync<Sup[]>(() => api("suppliers"), []);
  const invoices = useAsync<any[]>(() => api("purchases/invoices", { query: { limit: 500 } }), []);
  const all = useAsync<{ returns: any[] }>(() => api("purchases/returns"), []);
  const methods = useAsync<any[]>(() => api("payment-methods"), []);
  const inv = useAsync<any>(() => (invId ? api(`purchases/invoices/${invId}`) : Promise.resolve(null)), [invId]);
  const prior = useAsync<any[]>(() => (invId ? api(`purchases/invoices/${invId}/returns`) : Promise.resolve([])), [invId]);

  const supInvoices = (invoices.data ?? []).filter((i) => String(i.supplier_id ?? "") === String(supId));
  const returnedPerLine: Record<number, number> = {};
  for (const r of prior.data ?? []) for (const l of r.lines ?? []) {
    returnedPerLine[l.invoice_line_id] = (returnedPerLine[l.invoice_line_id] ?? 0) + Number(l.qty ?? 0);
  }
  const lines = (inv.data?.lines ?? []).map((l: any) => {
    const got = Number(l.qty ?? 0);
    const back = returnedPerLine[l.id] ?? 0;
    return { ...l, got, back, left: got - back };
  });
  const picked = lines.filter((l: any) => Number(qty[l.id] ?? 0) > 0 && Number(qty[l.id]) <= l.left);
  const total = picked.reduce((s: number, l: any) => s + Number(qty[l.id]) * Number(l.unit_cost ?? 0), 0);
  const over = lines.some((l: any) => Number(qty[l.id] ?? 0) > l.left);

  // إلغاء مرتجع مورد: بيسأل تأكيد، وبيرجّع الكمية وحالة العربية، والمستند بيفضل «ملغي» في السجل
  async function cancelReturn(r: any, reason: string) {
    setCanceling(r.id); setErr(""); setOkMsg("");
    try {
      await api(`purchases/returns/${r.id}/cancel`, { method: "POST", body: { confirm: true, reason } });
      setToCancel(null);
      setOkMsg(t(`المرتجع ${r.number} اتلغى — الكمية رجعت للمخزن والقيد اتعكس.`,
                 `Return ${r.number} cancelled.`));
      all.reload(); prior.reload(); inv.reload(); invoices.reload();
    } catch (e) { setErr(friendly(e)); } finally { setCanceling(null); }
  }

  async function save() {
    setBusy(true); setErr(""); setOkMsg("");
    try {
      const r = await api(`purchases/invoices/${invId}/returns`, {
        method: "POST",
        body: { method_code: method || null, note: note || null,
                lines: picked.map((l: any) => ({ invoice_line_id: l.id, qty: Number(qty[l.id]) })) },
      });
      setOkMsg(t(`اتسجل مرتجع ${r.number} بقيمة ${money(r.total)} — المخزون ورصيد المورد والقيد اتحدّثوا.`,
                 `Return ${r.number} saved for ${money(r.total)}.`));
      setQty({}); setNote(""); prior.reload(); all.reload(); inv.reload(); invoices.reload();
    } catch (e) { setErr(friendly(e)); } finally { setBusy(false); }
  }

  return (
    <Page title={t("مرتجعات المشتريات", "Purchase returns")}
          sub={t("اختار المورد، ثم أمر الشراء/الاستلام، وحدد الكميات الراجعة — بحد أقصى اللي اتستلم فعلًا.",
                 "Pick the supplier, then the purchase order/receipt, and set the returned quantities.")}>
      {err && <div data-supp-return-error className="mb-4 rounded-xl border border-bad/40 bg-bad/10 px-4 py-3 text-sm text-bad">{err}</div>}
      {okMsg && <div data-supp-return-ok className="mb-4 rounded-xl border border-good/40 bg-good/10 px-4 py-3 text-sm text-good">{okMsg}</div>}

      <Card title={t("مستند مرتجع جديد", "New return")}>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block"><span className="mb-1 block text-xs text-mute">{t("المورد", "Supplier")}</span>
            <Select data-supp-return-supplier value={supId} onChange={(e) => { setSupId(e.target.value); setInvId(null); setQty({}); }}>
              <option value="">{t("اختار المورد", "Choose supplier")}</option>
              {(sups.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </Select></label>
          <label className="block"><span className="mb-1 block text-xs text-mute">{t("أمر الشراء / الاستلام", "Purchase order / receipt")}</span>
            <Select data-supp-return-invoice value={invId ?? ""} disabled={!supId}
                    onChange={(e) => { setInvId(e.target.value ? Number(e.target.value) : null); setQty({}); }}>
              <option value="">{supId ? t("اختار أمر الشراء", "Choose purchase order") : t("اختار المورد الأول", "Choose a supplier first")}</option>
              {supInvoices.map((i) => <option key={i.id} value={i.id}>{i.number} · {dt(i.created_at)} · {money(i.total)}</option>)}
            </Select></label>
        </div>

        {invId && (lines.length === 0 ? <Empty>{t("أمر الشراء ده مفيهوش أصناف", "This purchase order has no lines")}</Empty> : (
          <>
            <div className="mt-4">
              <Table head={[t("الصنف", "Item"), t("المستلم", "Received"), t("اترجع قبل كده", "Returned"), t("المتاح", "Available"), t("تكلفة الوحدة", "Unit cost"), t("الكمية المرتجعة", "Return qty"), t("القيمة", "Value")]}>
                {lines.map((l: any) => (
                  <tr key={l.id}>
                    <Td>{l.product_name ?? `#${l.variant_id}`}</Td>
                    <Td><span className="num">{num(l.got)}</span></Td>
                    <Td><span className="num">{num(l.back)}</span></Td>
                    <Td><span className="num font-bold">{num(l.left)}</span></Td>
                    <Td><span className="num">{money(l.unit_cost ?? 0)}</span></Td>
                    <Td><input data-supp-return-qty={l.id} inputMode="decimal"
                               className="num w-24 rounded-lg border border-line bg-bg px-2 py-1.5 text-center"
                               value={qty[l.id] ?? ""} placeholder="0"
                               onChange={(e) => setQty({ ...qty, [l.id]: e.target.value.replace(/[^0-9.]/g, "") })} /></Td>
                    <Td><span className="num">{money(Number(qty[l.id] ?? 0) * Number(l.unit_cost ?? 0))}</span></Td>
                  </tr>))}
              </Table>
            </div>
            {over && <div data-supp-return-over className="mt-3 rounded-xl border border-warn/40 bg-warn/10 px-4 py-2 text-sm text-warn">
              {t("فيه كمية أكبر من المتاح — قلّلها قبل الحفظ.", "A quantity is above what is available.")}</div>}
            <div className="mt-4 flex flex-wrap items-end gap-3">
              <label className="block"><span className="mb-1 block text-xs text-mute">{t("رد المبلغ", "Refund")}</span>
                <WithIcon code={method}>
                  <Select data-supp-return-method className="max-w-xs" value={method} onChange={(e) => setMethod(e.target.value)}>
                    <option value="">{t("تلقائي (على حساب المورد)", "Automatic (supplier account)")}</option>
                    {(methods.data ?? []).map((m) => <option key={m.code} value={m.code}>{m.name_ar}</option>)}
                  </Select></WithIcon></label>
              <label className="block grow"><span className="mb-1 block text-xs text-mute">{t("ملاحظة", "Note")}</span>
                <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder={t("سبب الإرجاع...", "Reason...")} /></label>
              <div className="pb-1 text-sm">{t("إجمالي المرتجع", "Return total")}: <span data-supp-return-total className="num font-bold">{money(total)}</span></div>
              <Btn disabled={busy || picked.length === 0 || over} onClick={save}>
                {t("حفظ المرتجع", "Save return")}</Btn>
            </div>
          </>
        ))}
      </Card>

      <div className="mt-6">
        <Card title={t("مرتجعات الموردين", "Supplier returns")}>
          {(all.data?.returns ?? []).length === 0 ? <Empty>{t("مفيش مرتجعات موردين لسه.", "No supplier returns yet.")}</Empty> :
            <Table head={[t("الرقم", "Number"), t("التاريخ", "Date"), t("المورد", "Supplier"), t("أمر الشراء", "Purchase order"), t("القيمة", "Value"), t("الحالة", "Status"), ""]}>
              {(all.data?.returns ?? []).map((r) => (
                <tr key={r.id} data-supp-return-row={r.number}>
                  <Td><span className="num font-bold">{r.number}</span></Td>
                  <Td>{r.date ? dt(r.date) : "-"}</Td>
                  <Td>{r.supplier_name ?? "-"}</Td>
                  <Td><span className="num">{r.invoice_number ?? "-"}</span></Td>
                  <Td><span className="num">{money(r.total)}</span></Td>
                  <Td><Badge kind={r.status === "posted" ? "ok" : (r.status === "canceled" ? "mute" : "warn")}>{r.status_ar}</Badge></Td>
                  <Td>{r.status === "posted"
                    ? <Btn size="sm" kind="danger" disabled={canceling === r.id} onClick={() => setToCancel(r)}>
                        {t("إلغاء المرتجع", "Cancel return")}</Btn>
                    : <span className="text-xs text-mute">{r.cancel_reason || "—"}</span>}</Td>
                </tr>))}
            </Table>}
        </Card>
      </div>
      <CancelReturnDialog open={!!toCancel} number={toCancel?.number ?? ""} busy={canceling !== null}
        onClose={() => setToCancel(null)} onConfirm={(reason) => toCancel && cancelReturn(toCancel, reason)} />
    </Page>);
}
