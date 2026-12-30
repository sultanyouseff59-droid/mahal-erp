"use client";
import { WithIcon } from "@/components/PayIcon";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { latinDigits, money, n } from "@/lib/format";
import { WalletPick, useWallets, walletOf } from "@/components/WalletPick";
import { useVip } from "@/lib/vip";
import { Badge, Btn, Card, Field, Input, Modal, Page, Select, Table, Td, cx, useAsync } from "@/components/ui";

export default function People() {
  const { t, can, toast, err } = useApp();
  const [kind0, setKind] = useState<"customers" | "suppliers" | "vip">("customers"); const kind = kind0 === "vip" ? "customers" : kind0; const isVip = kind0 === "vip";
  const vip = useVip(); const [vSel, setVSel] = useState(""); const [vPct, setVPct] = useState("10");
  const list = useAsync<any[]>(() => api(kind), [kind]);
  const methods = useAsync<any[]>(() => api("payment-methods"), []);
  const [f, setF] = useState({ name: "", phone: "" });
  const [pay, setPay] = useState<any>(null); const [amt, setAmt] = useState(""); const [m, setM] = useState("cash"); const [wsel, setWsel] = useState(""); const wl = useWallets();
  async function add() { try { await api(kind, { method: "POST", body: { name: f.name.trim(), phone: f.phone || null } }); setF({ name: "", phone: "" }); list.reload(); } catch (e) { err(e); } }
  // كشف حساب تفصيلي للعميل والمورد: نفس المسار، والفرق في الحساب (1200 للعميل، 2000 للمورد)
  const [stmtParty, setStmtParty] = useState<any | null>(null);
  const [stmtRows, setStmtRows] = useState<any[]>([]);
  const [stmtTotals, setStmtTotals] = useState<any>(null);
  const [stmtBusy, setStmtBusy] = useState(false);
  async function openStmt(p: any) {
    setStmtParty(p); setStmtRows([]); setStmtTotals(null); setStmtBusy(true);
    try {
      const r = await api<any>(`statements/party/${kind === "customers" ? "customer" : "supplier"}/${p.id}`);
      setStmtRows(r.rows ?? []); setStmtTotals(r.totals ?? null);
    } catch (e) { err(e); } finally { setStmtBusy(false); }
  }

  async function settle() { try { await api(`${kind}/${pay.id}/${kind === "customers" ? "receipts" : "payments"}`, { method: "POST", body: { method_code: m, amount: n(amt).toFixed(2), ...walletOf(m, wsel, wl.defId) } }); toast(t("تم التسجيل", "Recorded")); setPay(null); setAmt(""); list.reload(); } catch (e) { err(e); } }

  function VipPanel() {
    const all = list.data ?? []; const ids = Object.keys(vip.vips); const canEdit = can("organization.update");
    const rows = ids.map((id) => ({ id, c: all.find((x) => String(x.id) === id) })).filter((r) => r.c);
    const avail = all.filter((x) => vip.vips[String(x.id)] === undefined);
    const saveSet = async (v: Record<string, number>) => { try { await vip.save(v); toast(t("تم الحفظ", "Saved")); } catch (e) { err(e); } };
    return (<div data-vip-panel>
      <p className="mb-3 text-sm text-mute">{t("العميل المميز بياخد خصم تلقائي في نقطة البيع، وبتظهر علامة VIP وكلمة \"عميل مميز\" على فاتورته.", "A VIP customer gets an automatic discount at the POS and the invoice shows a VIP mark and label.")}</p>
      {canEdit ? <Card className="mb-4"><div className="grid gap-2 sm:grid-cols-[1fr_8rem_auto]">
        <Select value={vSel} onChange={(e) => setVSel(e.target.value)} aria-label="vip-customer"><option value="">{t("اختار عميل", "Choose a customer")}</option>{avail.map((c) => <option key={c.id} value={c.id}>{c.name}{c.phone ? ` · ${c.phone}` : ""}</option>)}</Select>
        <Input value={vPct} dir="ltr" inputMode="decimal" aria-label="vip-pct" onChange={(e) => setVPct(latinDigits(e.target.value))} placeholder="%" />
        <Btn disabled={!vSel || n(vPct) < 0 || n(vPct) > 100} data-vip-add onClick={() => { saveSet({ ...vip.vips, [vSel]: n(vPct) }); setVSel(""); }}>{t("إضافة VIP", "Add VIP")}</Btn></div></Card>
        : <div className="mb-3 rounded-lg bg-warn/10 p-3 text-sm font-bold">{t("التعديل للمدير فقط.", "Only the administrator can change this.")}</div>}
      <Table head={[t("العميل", "Customer"), t("الموبايل", "Phone"), t("خصم VIP %", "VIP discount %"), ""]}>
        {rows.map(({ id, c }) => <tr key={id}><Td className="font-bold">★ {c.name}</Td><Td><span className="num">{c.phone ?? ""}</span></Td>
          <Td><Input defaultValue={String(vip.vips[id])} dir="ltr" inputMode="decimal" disabled={!canEdit} className="w-24" aria-label={"vip-pct-" + id} onBlur={(e) => { const v = n(latinDigits(e.target.value)); if (v >= 0 && v <= 100 && v !== vip.vips[id]) saveSet({ ...vip.vips, [id]: v }); }} /></Td>
          <Td>{canEdit && <Btn size="sm" kind="ghost" data-vip-remove={id} onClick={() => { const { [id]: _x, ...rest } = vip.vips; saveSet(rest); }}>{t("شيل", "Remove")}</Btn>}</Td></tr>)}</Table>
      {rows.length === 0 && <div className="p-4 text-center text-sm text-mute">{t("مفيش عملاء مميزين لسه.", "No VIP customers yet.")}</div>}
    </div>);
  }
  return (
    <Page title={t("العملاء والموردين", "Customers & suppliers")}>
      <div className="mb-4 flex gap-2">{(["customers", "suppliers", "vip"] as const).map((k) => <button key={k} data-tab={k} onClick={() => setKind(k)} className={cx("rounded-xl px-5 py-2.5 font-bold", kind0 === k ? "bg-accent text-accentink" : "bg-panel2")}>{k === "customers" ? t("العملاء", "Customers") : k === "suppliers" ? t("الموردين", "Suppliers") : "★ " + t("عملاء مميزون VIP", "VIP customers")}</button>)}</div>
      {isVip && VipPanel()}
      {!isVip && <>
      <Card className="mb-4"><div className="grid gap-2 sm:grid-cols-[1fr_1fr_auto]"><Input placeholder={t("الاسم", "Name")} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /><Input placeholder={t("الموبايل", "Phone")} dir="ltr" value={f.phone} onChange={(e) => setF({ ...f, phone: latinDigits(e.target.value) })} /><Btn disabled={!f.name.trim()} onClick={add}>＋ {t("إضافة", "Add")}</Btn></div></Card>
      <Table head={[t("الاسم", "Name"), t("الموبايل", "Phone"), kind === "customers" ? t("عليه", "Owes us") : t("له", "We owe"), ""]}>
        {(list.data ?? []).map((p) => <tr key={p.id}><Td className="font-bold">{p.name}{kind === "customers" && vip.vips[String(p.id)] !== undefined && <span data-vip-badge className="ms-2 rounded-full bg-amber-400/30 px-2 py-0.5 text-xs font-black text-amber-700">★ VIP</span>}</Td><Td><span className="num">{p.phone ?? ""}</span></Td><Td>{p.balance != null ? (n(p.balance) > 0 ? <Badge kind="warn">{money(p.balance)}</Badge> : <span className="num">{money(p.balance)}</span>) : ""}</Td>
          <Td><div className="flex flex-wrap gap-1">
            <Btn size="sm" kind="soft" data-party-stmt={p.id} onClick={() => void openStmt(p)}>{t("كشف", "Statement")}</Btn>
            {can("accounting.create") && n(p.balance) > 0 && <Btn size="sm" kind="ghost" onClick={() => { setPay(p); setAmt(String(n(p.balance))); }}>{kind === "customers" ? t("استلام دفعة", "Receive payment") : t("دفع للمورد", "Pay supplier")}</Btn>}
          </div></Td></tr>)}</Table>
      <Modal wide open={!!stmtParty} onClose={() => setStmtParty(null)}
        title={(stmtParty?.name ?? "") + " — " + t("كشف حساب تفصيلي", "Detailed statement")}>
        <div className="space-y-3">
          {stmtTotals ? (
            <div className="grid grid-cols-2 gap-2 rounded-xl border border-line bg-panel2 p-2 text-[12.5px] sm:grid-cols-4" data-party-totals>
              <div><div className="text-mute">{kind === "customers" ? t("إجمالي المبيعات", "Total sales") : t("إجمالي المشتريات", "Total purchases")}</div>
                <div className="num font-black">{money(stmtTotals.charged)}</div></div>
              <div><div className="text-mute">{t("إجمالي المدفوع", "Total paid")}</div>
                <div className="num font-black">{money(stmtTotals.paid)}</div></div>
              <div><div className="text-mute">{kind === "customers" ? t("الباقي عليه", "Still owed by him") : t("الباقي له", "Still owed to him")}</div>
                <div className="num font-black text-accent">{money(stmtTotals.balance)}</div></div>
              <div><div className="text-mute">{t("عدد الحركات", "Movements")}</div>
                <div className="num font-black">{stmtTotals.rows}</div></div>
            </div>
          ) : null}
          <div className="max-h-72 overflow-auto rounded-lg border border-line" data-party-rows>
            <table className="w-full text-[12.5px]">
              <thead><tr className="bg-panel2 text-mute">
                <th className="p-2">{t("التاريخ", "Date")}</th><th className="p-2">{t("العملية", "Type")}</th>
                <th className="p-2">{t("البيان", "Memo")}</th><th className="p-2">{t("مدين", "Debit")}</th>
                <th className="p-2">{t("دائن", "Credit")}</th><th className="p-2">{t("الرصيد", "Balance")}</th></tr></thead>
              <tbody>
                {stmtRows.map((r, i) => (
                  <tr key={i} className="border-t border-line/60" data-party-row={i}>
                    <td className="num p-2">{r.date ?? "—"}</td>
                    <td className="p-2 font-bold">{r.type_ar || r.type}</td>
                    <td className="p-2">{r.memo || "—"}</td>
                    <td className="num p-2">{n(r.debit) ? money(r.debit) : "—"}</td>
                    <td className="num p-2">{n(r.credit) ? money(r.credit) : "—"}</td>
                    <td className="num p-2 font-bold">{money(r.balance)}</td>
                  </tr>))}
                {stmtRows.length === 0 && !stmtBusy && <tr><td colSpan={6} className="p-3 text-center text-mute">{t("مفيش حركات على الحساب", "No movements on this account")}</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      </Modal>
      <Modal open={!!pay} onClose={() => setPay(null)} title={pay?.name ?? ""}><div className="space-y-3"><Field label={t("المبلغ", "Amount")}><Input value={amt} dir="ltr" inputMode="decimal" onChange={(e) => setAmt(latinDigits(e.target.value))} /></Field>
        <Field label={t("الطريقة", "Method")}><WithIcon code={m}><Select value={m} onChange={(e) => setM(e.target.value)}>{(methods.data ?? []).map((x) => <option key={x.code} value={x.code}>{x.name_ar}</option>)}</Select></WithIcon>{m === "vodafone_cash" && <WalletPick list={wl.list} defId={wl.defId} value={wsel} onChange={setWsel} className="mt-1 w-full" />}</Field><Btn className="w-full" disabled={n(amt) <= 0} onClick={settle}>{t("تسجيل", "Record")}</Btn></div></Modal>
      </>}
    </Page>);
}
