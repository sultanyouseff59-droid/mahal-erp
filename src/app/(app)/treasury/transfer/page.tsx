"use client";
import Link from "next/link";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { dt, money, n } from "@/lib/format";
import { Badge, Btn, Card, Empty, Field, Input, Page, Select, Table, Td, useAsync } from "@/components/ui";

type Acc = { id: number; code: string; name_ar: string; name_en: string; kind_ar: string; balance: string; is_active: boolean };
type Tr = { id: number; from_name: string; to_name: string; amount: string; moved_on: string; reason: string | null; status: string };

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

export default function TreasuryTransfer() {
  const { t, toast } = useApp();
  const accs = useAsync<{ accounts: Acc[]; total: string }>(() => api("treasury/accounts"), []);
  const log = useAsync<{ transfers: Tr[] }>(() => api("treasury/transfers", { query: { limit: 40 } }), []);
  const list = (accs.data?.accounts ?? []).filter((a) => a.is_active);
  const [f, setF] = useState({ from: "", to: "", amount: "", reason: "", date: iso(new Date()) });
  const [busy, setBusy] = useState(false);
  const src = list.find((a) => String(a.id) === f.from);
  const dst = list.find((a) => String(a.id) === f.to);
  const amount = n(f.amount);
  const rows = log.data?.transfers ?? [];

  async function submit() {
    if (!src || !dst) { toast(t("اختار الخزينة اللي هتخرج منها واللي هتستلم", "Pick both cash boxes"), "bad"); return; }
    if (src.id === dst.id) { toast(t("الخزينة اللي هتخرج منها لازم تكون مختلفة عن اللي هتستلم", "Pick two different boxes"), "bad"); return; }
    if (!(amount > 0)) { toast(t("اكتب مبلغ أكبر من صفر", "Enter an amount"), "bad"); return; }
    if (amount > n(src.balance)) { toast(t("المبلغ أكبر من رصيد الخزينة", "Amount is more than the balance"), "bad"); return; }
    setBusy(true);
    try {
      await api("treasury/transfers", { method: "POST", body: { from_account_id: src.id, to_account_id: dst.id, amount: amount.toFixed(2), reason: f.reason.trim() || null, moved_on: f.date } });
      toast(t("تم التحويل", "Transferred")); setF({ ...f, amount: "", reason: "" });
      accs.reload(); log.reload();
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }
  async function voidTr(x: Tr) {
    if (!confirm(t(`إلغاء التحويل #${x.id}؟ هيتسجل قيد عكسي.`, `Void transfer #${x.id}? A reversing entry will be posted.`))) return;
    setBusy(true);
    try { await api(`treasury/transfers/${x.id}/void`, { method: "POST" }); toast(t("تم الإلغاء", "Voided")); accs.reload(); log.reload(); }
    catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }

  return <Page title={t("تحويل بين الخزائن", "Transfer between cash boxes")} sub={t("فلوس بتتنقل من خزينة لخزينة: قيد واحد، رصيد الخزينتين بيتغيّر، ومجموع الخزائن ما بيتغيّرش.", "Money moved from one cash box to another: one entry, both balances change, the total stays the same.")}>
    <div className="grid gap-3">
      <Card title={t("تحويل جديد", "New transfer")}>
        <div className="grid gap-3">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Field label={t("من خزينة", "From")} hint={src ? t(`المتاح: ${money(n(src.balance))}`, `Available: ${money(n(src.balance))}`) : undefined}>
            <Select value={f.from} onChange={(e) => setF({ ...f, from: e.target.value })} data-from>
              <option value="">{t("اختار الخزينة", "Pick a box")}</option>
              {list.map((a) => <option key={a.id} value={a.id}>{a.name_ar} — {money(n(a.balance))}</option>)}
            </Select>
          </Field>
          <Field label={t("لخزينة", "To")}>
            <Select value={f.to} onChange={(e) => setF({ ...f, to: e.target.value })} data-to>
              <option value="">{t("اختار الخزينة", "Pick a box")}</option>
              {list.filter((a) => String(a.id) !== f.from).map((a) => <option key={a.id} value={a.id}>{a.name_ar} — {money(n(a.balance))}</option>)}
            </Select>
          </Field>
          <Field label={t("المبلغ", "Amount")}><Input value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} inputMode="decimal" dir="ltr" placeholder="0.00" data-amount /></Field>
          <Field label={t("التاريخ", "Date")}><Input type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} dir="ltr" /></Field>
          </div>
          <Field label={t("السبب / البيان", "Reason")}><Input value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} placeholder={t("مثال: تغذية خزينة الفرع", "e.g. topping up the branch box")} data-reason /></Field>
          {src && dst && amount > 0 && <div className="rounded-xl bg-panel2 p-3 text-sm" data-preview>
            <b>{src.name_ar}</b> <span className="text-bad num" dir="ltr">−{money(amount)}</span> ← <b>{dst.name_ar}</b> <span className="text-ok num" dir="ltr">+{money(amount)}</span>
          </div>}
          <div className="flex items-center justify-between gap-2">
            <Link href="/treasury/accounts" className="text-sm font-bold text-accent">{t("إدارة الخزائن ←", "Manage boxes ←")}</Link>
            <Btn onClick={submit} disabled={busy} data-submit>{t("تنفيذ التحويل", "Transfer")}</Btn>
          </div>
        </div>
      </Card>
      <Card title={t("آخر التحويلات", "Recent transfers")} action={<Btn kind="ghost" size="sm" onClick={() => { accs.reload(); log.reload(); }}>{t("تحديث", "Refresh")}</Btn>}>
        {log.loading ? <div className="p-6 text-center text-mute">...</div> : rows.length === 0 ? <Empty>{t("مفيش تحويلات لسه", "No transfers yet")}</Empty> : (
          <Table head={[t("التاريخ", "Date"), t("من", "From"), t("إلى", "To"), t("المبلغ", "Amount"), t("البيان", "Reason"), t("الحالة", "Status"), ""]}>
            {rows.map((x) => <tr key={x.id} data-tr={x.id}>
              <Td className="num">{dt(x.moved_on)}</Td>
              <Td className="font-bold">{x.from_name}</Td>
              <Td className="font-bold">{x.to_name}</Td>
              <Td className="num font-extrabold">{money(n(x.amount))}</Td>
              <Td className="max-w-[180px] truncate text-mute">{x.reason || "-"}</Td>
              <Td>{x.status === "voided" ? <Badge kind="mute">{t("ملغي", "Voided")}</Badge> : <Badge kind="ok">{t("منفذ", "Posted")}</Badge>}</Td>
              <Td>{x.status !== "voided" && <Btn size="sm" kind="danger" disabled={busy} onClick={() => voidTr(x)}>{t("إلغاء", "Void")}</Btn>}</Td>
            </tr>)}
          </Table>
        )}
      </Card>
    </div>
  </Page>;
}
