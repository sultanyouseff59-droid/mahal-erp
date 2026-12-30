"use client";
import { MethodLabel, WithIcon } from "@/components/PayIcon";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { latinDigits, n, num } from "@/lib/format";
import { colorName } from "@/lib/colors";
import { Badge, Btn, Field, Input, Modal, Select } from "@/components/ui";

/** Admin check from the server (the server enforces it again on every call).
 *  طلب واحد مشترك لكل الصفوف: شاشة الفواتير كانت بتعمل /corrections/can مرة لكل صف
 *  (200 صف = 200 طلب، والصفحة كانت بتاخد 7 ثواني). النتيجة واحدة للمستخدم، فبتتطلب مرة. */
let canCache: Promise<boolean> | null = null;
export function resetCanCache() { canCache = null; }
function fetchCan(): Promise<boolean> {
  if (!canCache) canCache = api<{ admin: boolean }>("corrections/can").then((r) => !!r.admin).catch(() => { canCache = null; return false; });
  return canCache;
}
export function useIsAdmin() {
  const [a, setA] = useState(false);
  useEffect(() => { let on = true; fetchCan().then((v) => { if (on) setA(v); }); return () => { on = false; }; }, []);
  return a;
}

/** "Are you sure?" step. Nothing happens until the red button is pressed. */
export function ConfirmDelete({ open, title, body, onClose, onConfirm, askReason = true }: { open: boolean; title: string; body: string; onClose: () => void; onConfirm: (reason: string) => Promise<void>; askReason?: boolean }) {
  const { t } = useApp();
  const [reason, setReason] = useState(""); const [busy, setBusy] = useState(false);
  useEffect(() => { if (open) setReason(""); }, [open]);
  return <Modal open={open} onClose={onClose} title={title}>
    <div className="space-y-3" data-confirm-delete>
      <div className="rounded-xl border border-bad/40 bg-bad/10 p-3 text-sm font-bold">{t("متأكد إنك عايز تحذف؟", "Are you sure you want to delete this?")}</div>
      <div className="text-sm text-mute">{body}</div>
      {askReason && <Field label={t("السبب (اختياري)", "Reason (optional)")}><Input value={reason} onChange={(e) => setReason(e.target.value)} /></Field>}
      <div className="flex justify-end gap-2"><Btn kind="ghost" onClick={onClose}>{t("لا، رجوع", "No, go back")}</Btn>
        <Btn kind="danger" disabled={busy} onClick={async () => { setBusy(true); try { await onConfirm(reason); } finally { setBusy(false); } }}>{t("نعم، احذف", "Yes, delete")}</Btn></div>
    </div></Modal>;
}

type Pay = { method_code: string; amount: string; wallet_id?: number | null };

/** Edit a posted sale or purchase: change quantities, prices, discount, payments, note or drop lines.
 *  Saving cancels the old document and posts the corrected one in one step (stock and accounts follow). */
export function EditDoc({ kind, id, onClose, onDone }: { kind: "sales" | "purchases"; id: number | null; onClose: () => void; onDone: () => void }) {
  const { t, lang, toast, err } = useApp();
  const [d, setD] = useState<any>(null);
  const [lines, setLines] = useState<any[]>([]);
  const [pays, setPays] = useState<Pay[]>([]);
  const [disc, setDisc] = useState("0"); const [note, setNote] = useState(""); const [party, setParty] = useState("");
  const [methods, setMethods] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (id == null) { setD(null); return; }
    api<any[]>("payment-methods").then(setMethods).catch(() => {});
    api<any>(`corrections/${kind}/${id}`).then((r) => { setD(r); setLines(r.lines.map((l: any) => ({ ...l }))); setPays(r.payments.map((p: any) => ({ method_code: p.method_code, amount: p.amount, wallet_id: p.wallet_id }))); setDisc(r.discount); setNote(r.note ?? ""); setParty(r.party_name ?? ""); }).catch((e) => { err(e); onClose(); });
  }, [id, kind]);
  const sub = lines.reduce((s, l) => s + n(l.qty) * n(l.price), 0);
  const total = Math.max(0, sub - (kind === "sales" ? n(disc) : 0));
  const paid = pays.reduce((s, p) => s + n(p.amount), 0);
  const label = (l: any) => [l.name, l.size && `${t("مقاس", "Size")} ${l.size}`, l.color && colorName(l.color, lang)].filter(Boolean).join(" · ");
  async function save() {
    setBusy(true);
    try {
      const body: any = { warehouse_id: d.warehouse_id, note: note.trim() || null,
        lines: lines.map((l) => kind === "sales" ? { variant_id: l.variant_id, qty: n(l.qty).toFixed(2), unit_price: n(l.price).toFixed(2) } : { variant_id: l.variant_id, qty: n(l.qty).toFixed(2), unit_cost: n(l.price).toFixed(2) }),
        payments: (() => { let left = total; const out: { method_code: string; amount: string; wallet_id?: number }[] = []; for (const p of pays) { const a = Math.min(n(p.amount), left); if (a > 0) { out.push({ method_code: p.method_code, amount: a.toFixed(2), ...(p.method_code === "vodafone_cash" && p.wallet_id ? { wallet_id: p.wallet_id } : {}) }); left -= a; } } return out; })() };
      if (kind === "sales") { body.discount = n(disc).toFixed(2); body.customer_id = d.party_id; body.customer_name = d.party_id ? undefined : party.trim() || undefined; }
      else { body.supplier_id = d.party_id; body.supplier_name = d.party_id ? undefined : party.trim() || undefined; }
      if (!body.payments.length) body.payments = undefined;
      await api(`corrections/${kind}/${id}/edit`, { method: "POST", body });
      toast(t("تم تعديل المستند وتسوية المخزون والحسابات", "Document edited; stock and accounts updated"));
      onDone(); onClose();
    } catch (e) { err(e); } finally { setBusy(false); }
  }
  return <Modal open={id != null} onClose={onClose} wide title={d ? `${t("تعديل", "Edit")} ${d.number}` : t("تعديل", "Edit")}>
    {!d ? <div className="p-6 text-center text-mute">...</div> : d.blocked ? <div className="rounded-xl border border-warn/40 bg-warn/10 p-3 text-sm font-bold">{d.blocked === "returns" ? t("المستند ده عليه مرتجع أو استبدال، فمينفعش يتعدّل. سيبه زي ما هو.", "This document has a return or exchange against it, so it cannot be edited.") : t("المستند ده ملغي.", "This document is cancelled.")}</div> : <div className="space-y-3" data-edit-doc>
      <div className="text-xs text-mute">{t("الحفظ بيلغي المستند القديم ويسجّل نسخة معدّلة برقم جديد. المخزون والحسابات بتتظبط لوحدها.", "Saving cancels the old document and posts a corrected one with a new number. Stock and accounts adjust automatically.")}</div>
      <div className="space-y-2">{lines.map((l, i) => <div key={l.variant_id} className="grid grid-cols-12 items-center gap-2 rounded-xl border border-line bg-panel2 p-2">
        <div className="col-span-12 text-sm font-bold sm:col-span-5">{label(l)}<div className="num text-[10px] text-mute">{l.code} · {l.sku}</div></div>
        <div className="col-span-5 sm:col-span-2"><Input dir="ltr" inputMode="decimal" data-edit-qty value={l.qty} onChange={(e) => setLines(lines.map((x, j) => j === i ? { ...x, qty: latinDigits(e.target.value) } : x))} /></div>
        <div className="col-span-5 sm:col-span-3"><Input dir="ltr" inputMode="decimal" data-edit-price value={l.price} onChange={(e) => setLines(lines.map((x, j) => j === i ? { ...x, price: latinDigits(e.target.value) } : x))} /></div>
        <div className="col-span-2 text-end"><Btn size="sm" kind="ghost" disabled={lines.length <= 1} onClick={() => setLines(lines.filter((_, j) => j !== i))}>✕</Btn></div></div>)}
        <div className="text-[11px] text-mute">{t("الكمية · ", "Qty · ")}{kind === "sales" ? t("سعر البيع", "Price") : t("سعر الشراء", "Cost")}. {t("لإضافة صنف جديد: ألغِ المستند وسجّل واحد جديد.", "To add another item, cancel this document and create a new one.")}</div></div>
      <div className="grid gap-2 sm:grid-cols-2">
        {kind === "sales" && <Field label={t("الخصم", "Discount")}><Input dir="ltr" inputMode="decimal" value={disc} onChange={(e) => setDisc(latinDigits(e.target.value))} /></Field>}
        {!d.party_id && <Field label={kind === "sales" ? t("اسم العميل", "Customer") : t("اسم المورد", "Supplier")}><Input value={party} onChange={(e) => setParty(e.target.value)} /></Field>}
        <Field label={t("ملاحظة", "Note")}><Input value={note} onChange={(e) => setNote(e.target.value)} /></Field></div>
      <div className="space-y-2"><div className="text-sm font-bold">{t("الدفع", "Payments")}</div>
        {pays.map((p, i) => <div key={i} className="flex gap-2"><WithIcon code={p.method_code}><Select value={p.method_code} onChange={(e) => setPays(pays.map((x, j) => j === i ? { ...x, method_code: e.target.value } : x))}>{methods.map((m) => <option key={m.code} value={m.code}>{m.name_ar}</option>)}</Select></WithIcon>
          <Input dir="ltr" inputMode="decimal" value={p.amount} onChange={(e) => setPays(pays.map((x, j) => j === i ? { ...x, amount: latinDigits(e.target.value) } : x))} /></div>)}
        <Btn size="sm" kind="soft" onClick={() => setPays([...pays, { method_code: "cash", amount: "" }])}>＋ {t("طريقة دفع", "Add payment")}</Btn></div>
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-panel2 p-3"><div><span className="text-mute">{t("الإجمالي الجديد", "New total")}: </span><b className="num text-accent">{num(total)}</b> <Badge kind={paid >= total ? "ok" : "warn"}>{t("مدفوع", "Paid")} {num(Math.min(paid, total))}</Badge>{paid > total + 0.001 && <span className="ms-2 text-xs text-warn">{t("المدفوع أكبر من الإجمالي الجديد، هيتخفض تلقائي", "Paid is above the new total and will be reduced")}</span>}</div>
        <div className="flex gap-2"><Btn kind="ghost" onClick={onClose}>{t("إلغاء", "Cancel")}</Btn><Btn disabled={busy || lines.some((l) => n(l.qty) <= 0)} onClick={save}>{t("حفظ التعديل", "Save changes")}</Btn></div></div>
    </div>}
  </Modal>;
}

/** Edit + Delete buttons for one posted document (admin only), or a "cancelled" badge. */
export function DocActions({ kind, doc, onDone }: { kind: "sales" | "purchases"; doc: any; onDone: () => void }) {
  const { t, toast, err } = useApp();
  const admin = useIsAdmin();
  const [edit, setEdit] = useState<number | null>(null); const [del, setDel] = useState(false);
  if (doc.status === "voided") return <Badge kind="mute">{t("ملغاة", "Cancelled")}</Badge>;
  if (!admin) return null;
  return <><div className="flex gap-1"><Btn size="sm" kind="soft" data-doc-edit onClick={() => setEdit(doc.id)}>{t("تعديل", "Edit")}</Btn><Btn size="sm" kind="ghost" data-doc-delete onClick={() => setDel(true)}>{t("حذف", "Delete")}</Btn></div>
    <EditDoc kind={kind} id={edit} onClose={() => setEdit(null)} onDone={onDone} />
    <ConfirmDelete open={del} title={`${t("حذف", "Delete")} ${doc.number}`} body={t("المستند هيتلغي والمخزون والحسابات هترجع زي قبله. مش بيتمسح من السجل (بيفضل ظاهر كملغي ومتسجّل في سجل التدقيق).", "The document is cancelled and stock and accounts are put back. It is not erased: it stays visible as cancelled and is written to the audit log.")} onClose={() => setDel(false)}
      onConfirm={async (reason) => { try { await api(`corrections/${kind}/${doc.id}/void`, { method: "POST", body: { reason: reason.trim() || null } }); setDel(false); toast(t("تم الحذف (إلغاء المستند)", "Deleted (document cancelled)")); onDone(); } catch (e) { err(e); } }} /></>;
}
