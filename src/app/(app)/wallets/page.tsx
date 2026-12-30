"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { dt, latinDigits, money, n, num } from "@/lib/format";
import { Badge, Btn, Card, Empty, Field, Input, Modal, Page, Select, Stat, Table, Td, cx, useAsync } from "@/components/ui";

type W = any;
const KINDS = [["withdraw_cash", "سحب كاش من المحفظة", "Cash withdrawal"], ["deposit_cash", "إيداع كاش في المحفظة", "Cash deposit"], ["fee", "رسوم / عمولة", "Fee"], ["transfer", "تحويل لرقم تاني عندنا", "Move to another number"]] as const;

function Tile({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return <div className="rounded-xl border border-line bg-panel2 px-2 py-1.5 text-center"><div className="text-[11px] font-semibold text-mute">{label}</div><div className={cx("num text-lg font-black", tone)} dir="ltr">{value}</div></div>;
}

export default function Wallets() {
  const { t, can, toast, err } = useApp();
  const data = useAsync<any>(() => api("wallets"), []);
  const [add, setAdd] = useState({ number: "", label: "", opening: "", limit: "" });
  const [mv, setMv] = useState<{ w: W; kind: string; amount: string; to: string; note: string } | null>(null);
  const [st, setSt] = useState<any>(null);
  const ws: W[] = data.data?.wallets ?? [];
  const canUpd = can("wallets.update"); const canNew = can("wallets.create");
  const stLabel = (s: string) => (s === "active" ? t("شغال", "Active") : s === "full" ? t("ممتلئ", "Full") : t("غير متاح", "Unavailable"));
  const stKind = (s: string) => (s === "active" ? "ok" : s === "full" ? "warn" : "bad") as "ok" | "warn" | "bad";
  async function create() {
    try { await api("wallets", { method: "POST", body: { number: add.number.trim(), label: add.label.trim() || null, opening_balance: n(add.opening).toFixed(2), limit_amount: n(add.limit) > 0 ? n(add.limit).toFixed(2) : null } });
      setAdd({ number: "", label: "", opening: "", limit: "" }); data.reload(); toast(t("تمت إضافة الرقم", "Number added")); } catch (e) { err(e); }
  }
  async function patch(w: W, body: any, msg: string) { try { await api(`wallets/${w.id}`, { method: "PATCH", body }); data.reload(); toast(msg); } catch (e) { err(e); } }
  async function saveMove() {
    if (!mv) return;
    try { await api(`wallets/${mv.w.id}/moves`, { method: "POST", body: { kind: mv.kind, amount: n(mv.amount).toFixed(2), to_wallet_id: mv.kind === "transfer" ? Number(mv.to) : null, note: mv.note.trim() || null } });
      setMv(null); data.reload(); toast(t("تم تسجيل الحركة", "Recorded")); } catch (e) { err(e); }
  }
  async function openStatement(w: W) { try { setSt(await api(`wallets/${w.id}/statement`)); } catch (e) { err(e); } }
  const typeLabel = (x: string) => ({ sale: t("بيع", "Sale"), receipt: t("تحصيل عميل", "Customer receipt"), supplier_payment: t("دفع مورد", "Supplier payment"), purchase: t("مشتريات", "Purchase"), expense: t("مصروف", "Expense"), advance: t("سلفة موظف", "Employee advance"),
    sales_return: t("مرتجع بيع (رد للعميل)", "Sales return refund"), purchase_return: t("مرتجع شراء (رد من المورد)", "Purchase return refund"), withdraw_cash: t("سحب كاش", "Cash withdrawal"), deposit_cash: t("إيداع كاش", "Cash deposit"), fee: t("رسوم", "Fee"), transfer: t("تحويل بين أرقام", "Between numbers") } as Record<string, string>)[x] ?? x;
  return (
    <Page title={t("محافظ فودافون كاش", "Vodafone Cash wallets")} sub={t("تسجيل داخلي بس: البرنامج مبيلمسش المحفظة الحقيقية. الرصيد = رصيد البداية + اللي وصل - اللي خرج.", "Internal records only: the app never touches the real wallet. Balance = opening + received - paid out.")}>
      <div className="mb-3 grid gap-2 sm:grid-cols-3">
        <Stat label={t("إجمالي رصيد الأرقام", "Total of all numbers")} value={money(data.data?.total_balance ?? 0)} />
        <Stat label={t("فودافون كاش في الحسابات", "Vodafone Cash in the accounts")} value={money(data.data?.ledger_vodafone_balance ?? 0)} />
        <Stat label={t("غير موزّع على رقم", "Not assigned to a number")} value={money(data.data?.unassigned ?? 0)} tone={n(data.data?.unassigned) !== 0 ? "warn" : undefined}
          sub={t("فواتير قديمة أو مرتجعات اتدفعت فودافون بدون رقم", "Older invoices or refunds paid by Vodafone without a number")} />
      </div>
      {canNew && <Card className="mb-4" title={t("إضافة رقم", "Add a number")}><div className="grid gap-2 sm:grid-cols-5">
        <Input dir="ltr" inputMode="tel" placeholder={t("رقم المحفظة", "Wallet number")} value={add.number} onChange={(e) => setAdd({ ...add, number: latinDigits(e.target.value) })} />
        <Input placeholder={t("اسم/ملاحظة (اختياري)", "Label (optional)")} value={add.label} onChange={(e) => setAdd({ ...add, label: e.target.value })} />
        <Input dir="ltr" inputMode="decimal" placeholder={t("الرصيد الحالي فيه", "Current balance in it")} value={add.opening} onChange={(e) => setAdd({ ...add, opening: latinDigits(e.target.value) })} />
        <Input dir="ltr" inputMode="decimal" placeholder={t("الحد الأقصى (اختياري)", "Limit (optional)")} value={add.limit} onChange={(e) => setAdd({ ...add, limit: latinDigits(e.target.value) })} />
        <Btn disabled={add.number.trim().length < 3} onClick={create}>＋ {t("إضافة", "Add")}</Btn></div>
        <div className="mt-2 text-xs text-mute">{t("أول رقم تضيفه يبقى الأساسي، وأي بيع فودافون كاش بيتسجل عليه لو مختارتش رقم تاني.", "The first number is the default; Vodafone Cash sales go to it unless another is picked.")}</div></Card>}
      {!ws.length ? <Empty>{t("لسه مفيش أرقام. أضف أول رقم فودافون كاش.", "No numbers yet. Add the first one.")}</Empty> :
        <div className="grid gap-3 lg:grid-cols-2">{ws.map((w) => (
          <Card key={w.id}>
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <span className="num text-lg font-black" dir="ltr">{w.number}</span>{w.label && <span className="text-mute">{w.label}</span>}
              {w.is_default && <Badge kind="accent">{t("الأساسي", "Default")}</Badge>}<Badge kind={stKind(w.status)}>{stLabel(w.status)}</Badge>
              {w.over_limit && <Badge kind="warn">{t("عدّى الحد", "Over limit")}</Badge>}</div>
            <div className="grid grid-cols-4 gap-2">
              <Tile label={t("الرصيد", "Balance")} value={num(w.balance)} tone={n(w.balance) < 0 ? "text-bad" : "text-accent"} />
              <Tile label={t("وصل عليه", "Received")} value={num(w.received_total)} />
              <Tile label={t("التحويلات", "Transfers")} value={String(w.transfers_in_count)} />
              <Tile label={t("الفواتير", "Invoices")} value={String(w.invoice_count)} /></div>
            <div className="mt-2 text-xs text-mute">{t("رصيد البداية", "Opening")} {money(w.opening_balance)} · {t("سحب كاش", "Withdrawn")} {money(w.withdrawn_cash)} · {t("مدفوع منه", "Paid out")} {money(w.paid_out_total)}{w.limit_amount ? ` · ${t("الحد", "Limit")} ${money(w.limit_amount)}` : ""}</div>
            <div className="mt-3 flex flex-wrap gap-2">
              {canUpd && !w.is_default && w.status === "active" && <Btn size="sm" kind="soft" onClick={() => patch(w, { is_default: true }, t("بقى الأساسي", "Now the default"))}>{t("اجعله الأساسي", "Make default")}</Btn>}
              {canUpd && <Select className="!w-auto !py-1.5 text-sm" value={w.status} onChange={(e) => patch(w, { status: e.target.value }, t("اتحدّثت الحالة", "Status updated"))}>{["active", "full", "unavailable"].map((s) => <option key={s} value={s}>{stLabel(s)}</option>)}</Select>}
              {canNew && <Btn size="sm" onClick={() => setMv({ w, kind: "withdraw_cash", amount: "", to: "", note: "" })}>{t("تسجيل حركة", "Record movement")}</Btn>}
              <Btn size="sm" kind="ghost" onClick={() => openStatement(w)}>{t("كشف الرقم", "Statement")}</Btn></div>
          </Card>))}</div>}
      <Modal open={!!mv} onClose={() => setMv(null)} title={mv ? `${t("حركة على", "Movement on")} ${mv.w.number}` : ""}>{mv && <div className="space-y-2">
        <div className="rounded-xl bg-panel2 p-2 text-xs text-mute">{t("ده تسجيل في البرنامج بس، مفيش فلوس بتتحرك فعلاً. سجّل الحركة بعد ما تتم في المحفظة.", "A record only. No real money moves. Record it after it happened in the wallet.")}</div>
        <Field label={t("نوع الحركة", "Type")}><Select value={mv.kind} onChange={(e) => setMv({ ...mv, kind: e.target.value })}>{KINDS.map(([k, ar, en]) => <option key={k} value={k}>{t(ar, en)}</option>)}</Select></Field>
        {mv.kind === "transfer" && <Field label={t("إلى رقم", "To number")}><Select value={mv.to} onChange={(e) => setMv({ ...mv, to: e.target.value })}><option value="">{t("اختار", "Pick")}</option>{ws.filter((x) => x.id !== mv.w.id).map((x) => <option key={x.id} value={x.id}>{x.number}</option>)}</Select></Field>}
        <Field label={t("المبلغ", "Amount")}><Input dir="ltr" inputMode="decimal" value={mv.amount} onChange={(e) => setMv({ ...mv, amount: latinDigits(e.target.value) })} /></Field>
        <Field label={t("ملاحظة", "Note")}><Input value={mv.note} onChange={(e) => setMv({ ...mv, note: e.target.value })} /></Field>
        <div className="flex justify-end gap-2"><Btn kind="ghost" onClick={() => setMv(null)}>{t("إلغاء", "Cancel")}</Btn>
          <Btn disabled={n(mv.amount) <= 0 || (mv.kind === "transfer" && !mv.to)} onClick={saveMove}>{t("تسجيل", "Record")}</Btn></div></div>}</Modal>
      <Modal wide open={!!st} onClose={() => setSt(null)} title={st ? `${t("كشف الرقم", "Statement")} ${st.wallet.number}` : ""}>{st && (st.rows.length === 0 ? <Empty>{t("مفيش حركات لسه", "No activity yet")}</Empty> :
        <Table head={[t("التاريخ", "Date"), t("النوع", "Type"), t("المرجع", "Ref"), t("وارد", "In"), t("صادر", "Out"), ""]}>{st.rows.map((r: any, i: number) => <tr key={i} className={r.voided ? "opacity-50" : ""}>
          <Td>{dt(r.at)}</Td><Td>{typeLabel(r.type)}</Td><Td>{r.ref}</Td>
          <Td><span className="num text-ok">{r.dir === "in" ? money(r.amount) : ""}</span></Td><Td><span className="num text-bad">{r.dir === "out" ? money(r.amount) : ""}</span></Td>
          <Td>{r.voided ? <Badge kind="mute">{t("ملغي", "Cancelled")}</Badge> : r.move_id && canUpd ? <Btn size="sm" kind="ghost" onClick={async () => { try { await api(`wallets/moves/${r.move_id}/void`, { method: "POST" }); setSt(await api(`wallets/${st.wallet.id}/statement`)); data.reload(); toast(t("اتلغت الحركة", "Cancelled")); } catch (e) { err(e); } }}>{t("إلغاء", "Cancel")}</Btn> : null}</Td></tr>)}</Table>)}</Modal>
    </Page>);
}
