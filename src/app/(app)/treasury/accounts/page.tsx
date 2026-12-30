"use client";
import Link from "next/link";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { money, n } from "@/lib/format";
import { Badge, Btn, Card, Empty, Field, Input, Modal, Page, Select, Table, Td, useAsync } from "@/components/ui";

type Acc = { id: number; code: string; name_ar: string; name_en: string; kind: string; kind_ar: string; balance: string; is_active: boolean; is_system: boolean };

export default function TreasuryAccounts() {
  const { t, toast } = useApp();
  const data = useAsync<{ accounts: Acc[]; total: string }>(() => api("treasury/accounts"), []);
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ name_ar: "", kind: "cash", opening: "" });
  const [edit, setEdit] = useState<Acc | null>(null);
  const [ename, setEname] = useState("");
  const [busy, setBusy] = useState(false);
  const accs = data.data?.accounts ?? [];
  const active = accs.filter((a) => a.is_active);

  async function create() {
    if (!f.name_ar.trim()) { toast(t("اكتب اسم الخزينة", "Enter a name"), "bad"); return; }
    setBusy(true);
    try {
      await api("treasury/accounts", { method: "POST", body: { name_ar: f.name_ar.trim(), kind: f.kind, opening_balance: n(f.opening).toFixed(2) } });
      setOpen(false); setF({ name_ar: "", kind: "cash", opening: "" }); data.reload(); toast(t("تمت إضافة الخزينة", "Cash box added"));
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }
  async function save() {
    if (!edit) return;
    setBusy(true);
    try {
      await api(`treasury/accounts/${edit.id}`, { method: "PATCH", body: { name_ar: ename.trim() || undefined } });
      setEdit(null); data.reload(); toast(t("تم التعديل", "Saved"));
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }
  async function toggle(a: Acc) {
    setBusy(true);
    try {
      await api(`treasury/accounts/${a.id}`, { method: "PATCH", body: { is_active: !a.is_active } });
      data.reload(); toast(a.is_active ? t("تم تعطيل الخزينة", "Disabled") : t("تم تفعيل الخزينة", "Enabled"));
    } catch (e) { toast(friendly(e), "bad"); } finally { setBusy(false); }
  }

  return <Page title={t("إدارة الخزائن", "Cash boxes")} sub={t("إضافة خزينة أو تعديلها أو تعطيلها. الرصيد بيتقرأ من القيود، والرصيد الافتتاحي بيتسجل بقيد.", "Add, edit or disable a cash box. Balances come from the ledger; an opening balance posts an entry.")}>
    <div className="mb-3 grid gap-2 sm:grid-cols-3">
      <Card><div className="text-xs font-semibold text-mute">{t("عدد الخزائن", "Cash boxes")}</div><div className="num mt-1 text-2xl font-extrabold" dir="ltr">{active.length} / {accs.length}</div></Card>
      <Card><div className="text-xs font-semibold text-mute">{t("إجمالي أرصدة الخزائن المفتوحة", "Total of open boxes")}</div><div className="num mt-1 text-2xl font-extrabold" dir="ltr">{money(n(data.data?.total))}</div></Card>
      <div className="flex items-center justify-between gap-2 rounded-2xl border border-line bg-panel p-4">
        <Btn onClick={() => setOpen(true)} data-new-account>{t("خزينة جديدة", "New cash box")}</Btn>
        <Link href="/treasury/transfer" className="text-sm font-bold text-accent">{t("تحويل بين الخزائن ←", "Transfer ←")}</Link>
      </div>
    </div>
    <Card title={t("الخزائن", "Cash boxes")} action={<Btn kind="ghost" size="sm" onClick={() => data.reload()}>{t("تحديث", "Refresh")}</Btn>}>
      {data.loading ? <div className="p-6 text-center text-mute">...</div> : accs.length === 0 ? <Empty>{t("مفيش خزائن", "No cash boxes")}</Empty> : (
        <Table head={[t("الكود", "Code"), t("الاسم", "Name"), t("النوع", "Type"), t("الرصيد", "Balance"), t("الحالة", "Status"), ""]}>
          {accs.map((a) => <tr key={a.id} data-acc={a.code}>
            <Td className="num font-bold">{a.code}</Td>
            <Td className="font-bold">{t(a.name_ar, a.name_en || a.name_ar)}</Td>
            <Td><Badge kind={a.kind === "cash" ? "ok" : a.kind === "bank" ? "accent" : "warn"}>{a.kind_ar}</Badge></Td>
            <Td className="num font-extrabold" data-balance>{money(n(a.balance))}</Td>
            <Td>{a.is_active ? <Badge kind="ok">{t("مفتوحة", "Open")}</Badge> : <Badge kind="mute">{t("معطّلة", "Disabled")}</Badge>}</Td>
            <Td>
              <div className="flex justify-end gap-1.5">
                <Btn size="sm" kind="soft" onClick={() => { setEdit(a); setEname(a.name_ar); }}>{t("تعديل", "Edit")}</Btn>
                <Btn size="sm" kind={a.is_active ? "danger" : "primary"} disabled={busy} onClick={() => toggle(a)}>{a.is_active ? t("تعطيل", "Disable") : t("تفعيل", "Enable")}</Btn>
              </div>
            </Td>
          </tr>)}
        </Table>
      )}
      <p className="mt-3 text-xs text-mute">{t("مينفعش تعطّل خزينة فيها رصيد: حوّل الرصيد لخزينة تانية الأول.", "A box with a balance cannot be disabled: transfer its balance first.")}</p>
    </Card>

    <Modal open={open} onClose={() => setOpen(false)} title={t("خزينة جديدة", "New cash box")}>
      <div className="grid gap-3">
        <Field label={t("الاسم", "Name")}><Input value={f.name_ar} onChange={(e) => setF({ ...f, name_ar: e.target.value })} placeholder={t("مثال: خزينة فرع المهندسين", "e.g. Mohandessin branch")} data-f-name /></Field>
        <Field label={t("النوع", "Type")}><Select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>
          <option value="cash">{t("نقدية", "Cash")}</option>
          <option value="bank">{t("بنك", "Bank")}</option>
          <option value="wallet">{t("محفظة إلكترونية", "E-wallet")}</option>
        </Select></Field>
        <Field label={t("الرصيد الافتتاحي", "Opening balance")} hint={t("بيتسجل قيد: مدين للخزينة / دائن رأس المال.", "Posts an entry: debit the box / credit capital.")}><Input value={f.opening} onChange={(e) => setF({ ...f, opening: e.target.value })} inputMode="decimal" dir="ltr" placeholder="0.00" data-f-opening /></Field>
        <div className="flex justify-end gap-2"><Btn kind="ghost" onClick={() => setOpen(false)}>{t("إلغاء", "Cancel")}</Btn><Btn onClick={create} disabled={busy} data-save-account>{t("حفظ", "Save")}</Btn></div>
      </div>
    </Modal>

    <Modal open={!!edit} onClose={() => setEdit(null)} title={t("تعديل الخزينة", "Edit cash box")}>
      <div className="grid gap-3">
        <Field label={t("الاسم", "Name")}><Input value={ename} onChange={(e) => setEname(e.target.value)} /></Field>
        <div className="flex justify-end gap-2"><Btn kind="ghost" onClick={() => setEdit(null)}>{t("إلغاء", "Cancel")}</Btn><Btn onClick={save} disabled={busy}>{t("حفظ", "Save")}</Btn></div>
      </div>
    </Modal>
  </Page>;
}
