"use client";
/* سجل فواتير الشراء — every purchase invoice ever posted, newest first, searchable by supplier or
   number. A row opens the invoice with its items and attachments, and from there he can edit it,
   cancel it (kept in the log as cancelled) or delete a mistake outright. Every one of those actions
   reverses what the invoice did first - stock, product cost and the journal entry - so the numbers
   stay right. If any unit has already been sold, he sees exactly which items and must confirm. */
import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { day, money, num } from "@/lib/format";
import { Badge, Btn, Modal, useAsync } from "@/components/ui";

type Inv = {
  id: number; number: string; supplier_name: string | null; supplier_id: number | null;
  status: string; created_at: string; total: string | null; amount_paid: string | null;
  payment_status?: string | null; returns_total?: string | null;
  balance_due: string | null; tax_amount?: string; note: string | null; comment?: string | null;
  lines: { id: number; variant_id: number; qty: string; unit_cost: string | null; line_total: string | null }[];
  payments: { id: number; method_id: number; amount: string }[];
};
type Impact = { id: number; number: string; status: string; blockers: string[]; sold_items: { name: string; sku: string | null; qty: string; on_hand: string; sold_qty: string }[]; can_change: boolean; needs_confirm: boolean };

const BLOCKER: Record<string, [string, string]> = {
  already_cancelled: ["الفاتورة دي ملغاة بالفعل", "This invoice is already cancelled"],
  has_returns: ["عليها مرتجع، لازم تسوي المرتجع الأول", "It has returns against it, settle those first"],
  has_instalments: ["عليها دفعات آجل مسجلة، مش هينفع تتغير", "It has recorded instalments, so it cannot change"],
};

export default function PurchaseLog({ toast }: { toast: (m: string, k?: "ok" | "bad") => void }) {
  const { t, lang, me } = useApp();
  const router = useRouter();
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<Inv | null>(null);
  const [ask, setAsk] = useState<{ kind: "edit" | "delete" | "void"; inv: Inv; impact: Impact } | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const list = useAsync<Inv[]>(() => api("purchases/invoices", { query: { limit: 500 } }), []);
  const cat = useAsync<any[]>(() => api("products/overview", { query: { limit: 1500 } }), []);
  const atts = useAsync<any[]>(() => (open ? api(`purchases/invoices/${open.id}/attachments`) : Promise.resolve([])), [open?.id]);

  const names = useMemo(() => {
    const m = new Map<number, string>();
    for (const p of cat.data ?? []) for (const v of p.variants ?? []) m.set(v.variant_id ?? v.id, [p.name, v.size_name, v.color_name].filter(Boolean).join(" · "));
    return m;
  }, [cat.data]);

  const rows = useMemo(() => {
    const all = [...(list.data ?? [])].sort((a, b) => b.id - a.id);
    const s = q.trim().toLowerCase();
    if (!s) return all;
    return all.filter((i) => (i.supplier_name ?? "").toLowerCase().includes(s) || i.number.toLowerCase().includes(s));
  }, [list.data, q]);

  const canChange = !!me?.is_superuser;

  const blockerText = (code: string): [string, string] => BLOCKER[code] ?? ["مش هينفع تتغير", "This cannot change"];
  async function ask2(kind: "edit" | "delete" | "void", inv: Inv) {
    try {
      const impact = await api<Impact>(`corrections/purchases/${inv.id}/impact`);
      setReason(""); setAsk({ kind, inv, impact });
    } catch (e) { toast(friendly(e), "bad"); }
  }
  async function go() {
    if (!ask) return;
    const { kind, inv, impact } = ask;
    if (!impact.can_change) { toast(t(...blockerText(impact.blockers[0])), "bad"); setAsk(null); return; }
    if (kind === "edit") { setAsk(null); setOpen(null); router.push(`/purchases?edit=${inv.id}${impact.needs_confirm ? "&force=1" : ""}`); return; }
    setBusy(true);
    try {
      if (kind === "void") {
        await api(`corrections/purchases/${inv.id}/void`, { method: "POST", body: { reason: reason || null, force: impact.needs_confirm } });
        toast(t("تم إلغاء الفاتورة، والكميات رجعت من المخزن", "Cancelled, and the units went back out of stock"), "ok");
      } else {
        await api(`corrections/purchases/${inv.id}/delete`, { method: "POST", body: { reason: reason || null, force: impact.needs_confirm } });
        toast(t("تم حذف الفاتورة، وكل تأثيرها على المخزن والحسابات اترجع", "Deleted, and everything it did to stock and the books was reversed"), "ok");
      }
      setAsk(null); setOpen(null); list.reload();
    } catch (e) { toast(friendly(e), "bad"); }
    setBusy(false);
  }

  // الحالة من المدفوع على المستند نفسه: كاش عند الشراء + دفعات المورد بعد كده.
  // تلات حالات عشان «غير مدفوعة» مش توصف مستند اتدفع منه نصه.
  const status = (i: Inv) => i.status === "voided"
    ? <Badge kind="mute">{t("ملغاة", "Cancelled")}</Badge>
    : (i.payment_status === "returned"
      ? <Badge kind="mute">{t("مرتجعة بالكامل", "Returned in full")}</Badge>
      : i.payment_status === "part_return"
        ? <Badge kind="warn">{t("مرتجع جزء", "Partly returned")}{Number(i.balance_due ?? 0) > 0.005 ? ` · ${t("متبقي", "left")} ${money(i.balance_due)}` : ""}</Badge>
        : (Number(i.balance_due ?? 0) > 0.005
      ? (Number(i.amount_paid ?? 0) > 0.005
        ? <Badge kind="warn">{t("مدفوع جزء", "Part paid")} · {t("متبقي", "left")} {money(i.balance_due)}</Badge>
          : <Badge kind="warn">{t("غير مدفوعة", "Unpaid")} {money(i.balance_due)}</Badge>)
        : <Badge kind="ok">{t("مدفوعة", "Paid")}</Badge>));

  return (
    <section className="px-4 pb-6 pt-3 lg:px-5" data-purchase-log>
      <div className="card-soft overflow-hidden rounded-2xl border border-line bg-panel">
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
          <div>
            <h2 className="text-lg font-black text-ink">{t("سجل فواتير الشراء", "Purchase invoice log")}</h2>
            <p className="text-xs font-semibold text-mute">{t("كل فاتورة شراء، الأحدث الأول. اضغط أي سطر تشوف الأصناف والمرافقات وتعدّل أو تحذف.", "Every purchase, newest first. Open a row for its items and attachments, and to edit or delete.")}</p>
          </div>
          <div className="flex min-w-[16rem] flex-1 items-center gap-2 rounded-full border border-line bg-bg px-4 py-2 sm:max-w-sm">
            <svg viewBox="0 0 24 24" className="h-4 w-4 text-mute" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
            <input data-pur-log-search value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("ابحث بالمورد أو رقم الفاتورة ...", "Search supplier or invoice number ...")} aria-label="purchase-log-search" className="w-full bg-transparent text-sm font-bold outline-none" />
          </div>
        </div>
        <div className="max-h-[calc(100vh-20rem)] overflow-auto">
          <table className="cells w-full text-sm">
            <thead className="sticky top-0 bg-panel2 text-[13px] font-black text-ink">
              <tr>
                <th className="px-3 py-2 text-start">{t("التاريخ", "Date")}</th>
                <th className="px-3 py-2 text-start">{t("رقم الفاتورة", "Invoice no.")}</th>
                <th className="px-3 py-2 text-start">{t("المورد", "Supplier")}</th>
                <th className="px-3 py-2 text-start">{t("الإجمالي", "Total")}</th>
                <th className="px-3 py-2 text-start">{t("المدفوع", "Paid")}</th>
                <th className="px-3 py-2 text-start">{t("المتبقي", "Remaining")}</th>
                <th className="px-3 py-2 text-start">{t("الحالة", "Status")}</th>
                <th className="px-3 py-2 text-start">{t("الأصناف", "Items")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((i) => (
                <tr key={i.id} data-pur-row={i.id} onClick={() => setOpen(i)} className="cursor-pointer hover:bg-panel2">
                  <td className="num px-3 py-2 text-xs font-bold text-mute">{day(i.created_at)}</td>
                  <td className="num px-3 py-2 font-black">{i.number}</td>
                  <td className="px-3 py-2 font-bold">{i.supplier_name ?? t("بدون مورد", "No supplier")}</td>
                  <td className="num px-3 py-2 font-bold">{i.total != null ? money(i.total) : "—"}</td>
                  <td className="num px-3 py-2">{i.amount_paid != null ? money(i.amount_paid) : "—"}</td>
                  <td className="num px-3 py-2">{i.balance_due != null ? money(i.balance_due) : "—"}</td>
                  <td className="px-3 py-2">{status(i)}</td>
                  <td className="num px-3 py-2 text-xs text-mute">{num(i.lines?.length ?? 0)}</td>
                </tr>))}
              {list.data && rows.length === 0 && (
                <tr><td colSpan={8} className="px-4 py-10 text-center text-mute">{list.data.length === 0 ? t("لسه مفيش فواتير شراء معتمدة", "No purchase invoices yet") : t("مفيش نتائج بالبحث ده", "Nothing matches that search")}</td></tr>)}
            </tbody>
          </table>
        </div>
      </div>

      <Modal open={!!open} onClose={() => setOpen(null)} title={open ? `${open.number} — ${open.supplier_name ?? t("بدون مورد", "No supplier")}` : ""}>
        {open && <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-3 text-sm font-bold">
            <span className="text-mute">{day(open.created_at)}</span>{status(open)}
            {open.total != null && <span className="num">{t("الإجمالي", "Total")}: <b>{money(open.total)}</b></span>}
            {open.balance_due != null && <span className="num">{t("المتبقي", "Remaining")}: <b>{money(open.balance_due)}</b></span>}
            {open.comment && <span className="flex items-center gap-1 rounded-full bg-accent/15 px-2 py-0.5 text-accent" data-pur-comment><b>{t("تعليق", "Comment")}:</b> {open.comment}</span>}
          </div>
          <div className="max-h-64 overflow-auto rounded-xl border border-line">
            <table className="cells w-full text-sm" style={{ tableLayout: "fixed" }}>
              <colgroup><col style={{ width: "46%" }} /><col style={{ width: "14%" }} /><col style={{ width: "20%" }} /><col style={{ width: "20%" }} /></colgroup>
              <thead className="bg-panel2 text-xs font-black"><tr>
                <th className="px-3 py-1.5 text-start">{t("الصنف", "Item")}</th>
                <th className="px-3 py-1.5 text-start">{t("الكمية", "Qty")}</th>
                <th className="px-3 py-1.5 text-start">{t("سعر الشراء", "Cost")}</th>
                <th className="px-3 py-1.5 text-start">{t("الإجمالي", "Total")}</th>
              </tr></thead>
              <tbody>{open.lines.map((l) => <tr key={l.id}>
                <td className="truncate px-3 py-1.5 font-bold" title={names.get(l.variant_id) ?? `#${l.variant_id}`}>{names.get(l.variant_id) ?? `#${l.variant_id}`}</td>
                <td className="num px-3 py-1.5">{num(l.qty)}</td>
                <td className="num px-3 py-1.5">{l.unit_cost != null ? money(l.unit_cost) : "—"}</td>
                <td className="num px-3 py-1.5">{l.line_total != null ? money(l.line_total) : "—"}</td>
              </tr>)}</tbody>
            </table>
          </div>
          <div>
            <div className="mb-1 text-xs font-black text-mute">{t("المرافقات", "Attachments")}</div>
            {(atts.data ?? []).length === 0
              ? <div className="rounded-xl border border-dashed border-line px-3 py-3 text-xs font-bold text-mute">{t("مفيش مرافقات على الفاتورة دي", "No attachments on this invoice")}</div>
              : <ul className="space-y-1">{(atts.data ?? []).map((a: any) => <li key={a.id}>
                <a href={`/api/proxy/purchases/invoices/${open.id}/attachments/${a.id}/file`} target="_blank" rel="noreferrer" data-pur-attachment
                  className="flex items-center gap-2 rounded-xl border border-line bg-bg px-3 py-1.5 text-sm font-bold hover:border-accent">
                  <span className="min-w-0 flex-1 truncate">{a.filename}</span>
                  <span className="num shrink-0 text-[11px] text-mute">{Math.round((a.size ?? 0) / 1024)}KB</span>
                  <span className="shrink-0 text-accent">{t("فتح", "Open")}</span>
                </a></li>)}</ul>}
          </div>
          <div className="flex flex-wrap items-center justify-end gap-2">
            {canChange && open.status !== "voided" && <>
              <Btn data-pur-edit onClick={() => ask2("edit", open)}>{t("تعديل الفاتورة", "Edit invoice")}</Btn>
              <Btn kind="ghost" data-pur-void onClick={() => ask2("void", open)}>{t("إلغاء الفاتورة", "Cancel invoice")}</Btn>
            </>}
            <Btn data-pur-print-invoice onClick={() => window.open(`/print/purchases/${open.id}`, "_blank")}>{t("طباعة الفاتورة", "Print invoice")}</Btn>
            {canChange && <Btn kind="danger" data-pur-delete onClick={() => ask2("delete", open)}>{t("حذف الفاتورة", "Delete invoice")}</Btn>}
            <Btn kind="ghost" onClick={() => setOpen(null)}>{t("إغلاق", "Close")}</Btn>
          </div>
        </div>}
      </Modal>

      <Modal open={!!ask} onClose={() => setAsk(null)} title={ask?.kind === "edit" ? t("تعديل فاتورة الشراء", "Edit the purchase invoice") : ask?.kind === "delete" ? t("حذف فاتورة الشراء", "Delete the purchase invoice") : t("إلغاء فاتورة الشراء", "Cancel the purchase invoice")}>
        {ask && <div className="space-y-3" data-pur-confirm={ask.kind}>
          <div className="text-sm font-bold">{ask.inv.number} — {ask.inv.supplier_name ?? t("بدون مورد", "No supplier")}</div>
          {!ask.impact.can_change
            ? <div className="rounded-xl border border-bad/40 bg-bad/10 px-3 py-2 text-sm font-bold text-bad">{t(...blockerText(ask.impact.blockers[0]))}</div>
            : <>
              <p className="text-sm text-mute">{ask.kind === "delete"
                ? t("الفاتورة هتتشال من السجل نهائي. قبل كده هنعكس كل حاجة عملتها: الكميات هترجع من المخزن، تكلفة الأصناف هتترجع، والقيد المحاسبي هيتعكس. مفيش حاجة هتختل.", "The invoice leaves the log. First everything it did is reversed: units back out of stock, product costs restored, the journal entry reversed. Nothing drifts.")
                : t("هنعكس الفاتورة القديمة الأول (مخزن وتكلفة وقيد محاسبي)، وبعدين نطبّق القيم الجديدة في نفس العملية. لو حصلت مشكلة، مفيش حاجة بتتغير.", "The old invoice is reversed first (stock, cost, journal), then the corrected values are applied in the same operation. If anything fails, nothing changes.")}</p>
              {ask.impact.sold_items.length > 0 && <div className="rounded-xl border border-warn/50 bg-warn/10 p-3" data-pur-sold-warning>
                <div className="mb-1 flex items-center gap-2 text-sm font-black text-warn">
                  <span className="grid h-5 w-5 place-items-center rounded-full bg-warn text-xs text-white">!</span>
                  {t("من الأصناف دي اتباع أو اتحرك قبل كده:", "Some of these units were already sold or moved:")}</div>
                <ul className="space-y-1 text-sm font-bold">
                  {ask.impact.sold_items.map((s, i) => <li key={i} className="flex items-center justify-between gap-2">
                    <span>{s.name}{s.sku ? ` · ${s.sku}` : ""}</span>
                    <span className="num text-xs text-mute">{t(`اتباع ${num(s.sold_qty)} من ${num(s.qty)}`, `${num(s.sold_qty)} of ${num(s.qty)} sold`)}</span>
                  </li>)}
                </ul>
                <p className="mt-2 text-xs font-bold text-mute">{t("لو كمّلت، الكميات المباعة مش هتتأثر، بس الفاتورة هتترجع والكمية اللي في المخزن هتقل. راجع الأرقام بعدها.", "If you continue, the sold units are untouched, but the invoice is reversed and on-hand drops. Check the numbers afterwards.")}</p>
              </div>}
              <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder={t("السبب (اختياري)", "Reason (optional)")} aria-label="void-reason" className="w-full rounded-xl border border-line bg-bg px-3 py-2 text-sm font-bold outline-none focus:border-accent" />
            </>}
          <div className="flex justify-end gap-2">
            <Btn kind="ghost" onClick={() => setAsk(null)}>{t("رجوع", "Back")}</Btn>
            {ask.impact.can_change && <Btn kind={ask.kind === "edit" ? "primary" : "danger"} data-pur-confirm-yes disabled={busy} onClick={go}>
              {busy ? "..." : ask.kind === "edit" ? t("كمّل التعديل", "Continue to edit") : ask.kind === "delete" ? t("نعم، احذف", "Yes, delete") : t("نعم، إلغاء", "Yes, cancel")}</Btn>}
          </div>
        </div>}
      </Modal>
    </section>);
}
