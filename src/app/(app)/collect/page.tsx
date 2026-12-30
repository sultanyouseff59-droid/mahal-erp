"use client";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { latinDigits, money, n } from "@/lib/format";
import { WalletPick, useWallets, walletOf } from "@/components/WalletPick";
import { WithIcon } from "@/components/PayIcon";
import { PrintDoc } from "@/components/PrintDoc";
import { Btn, Empty, Field, Input, Modal, Page, Select, Table, Td, useAsync } from "@/components/ui";

export default function Collect() {
  const { t, can, toast, err, company } = useApp();
  const list = useAsync<any[]>(() => api("customers"), []);
  const methods = useAsync<any[]>(() => api("payment-methods"), []);
  const [q, setQ] = useState(""); const [pay, setPay] = useState<any>(null); const [amt, setAmt] = useState(""); const [m, setM] = useState("cash");
  const [wsel, setWsel] = useState(""); const wl = useWallets(); const [rc, setRc] = useState<any>(null); const [busy, setBusy] = useState(false);
  const debtors = useMemo(() => (list.data ?? []).filter((c) => n(c.balance) > 0 && (!q.trim() || (c.name + " " + (c.phone ?? "")).toLowerCase().includes(q.trim().toLowerCase()))).sort((a, b) => n(b.balance) - n(a.balance)), [list.data, q]);
  const total = (list.data ?? []).filter((c) => n(c.balance) > 0).reduce((a, c) => a + n(c.balance), 0);
  const canPost = can("accounting.create");
  async function go() {
    if (!pay || busy) return; setBusy(true);
    try {
      const a = Math.min(n(amt), n(pay.balance));
      await api(`customers/${pay.id}/receipts`, { method: "POST", body: { method_code: m, amount: a.toFixed(2), ...walletOf(m, wsel, wl.defId) } });
      const mm = (methods.data ?? []).find((x) => x.code === m);
      setRc({ name: pay.name, phone: pay.phone, amount: a, method: mm?.name_ar ?? m, left: n(pay.balance) - a, at: new Date() });
      toast(t("تم القبض", "Collected")); setPay(null); setAmt(""); list.reload();
    } catch (e) { err(e); } finally { setBusy(false); }
  }
  return (<Page title={t("قبض", "Collect payments")} sub={t("العملاء اللي عليهم فلوس. دوس قبض وسجّل اللي دفعوه.", "Customers who owe you. Press Collect and record what they paid.")}>
    <div className="mb-4 grid gap-3 sm:grid-cols-3">
      <div className="card-soft rounded-2xl border border-line bg-panel p-4"><div className="text-xs font-semibold text-mute">{t("إجمالي المطلوب تحصيله", "Total to collect")}</div><div data-collect-total className="num text-3xl font-black">{money(total)}</div></div>
      <div className="card-soft rounded-2xl border border-line bg-panel p-4"><div className="text-xs font-semibold text-mute">{t("عدد العملاء المدينين", "Customers who owe")}</div><div className="num text-3xl font-black">{(list.data ?? []).filter((c) => n(c.balance) > 0).length}</div></div>
      <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("ابحث باسم العميل أو التليفون ...", "Search name or phone ...")} aria-label="search" className="self-center" /></div>
    {debtors.length === 0 ? <Empty>{t("مفيش عملاء عليهم فلوس", "Nobody owes you money")}</Empty> :
      <Table head={[t("العميل", "Customer"), t("التليفون", "Phone"), t("المطلوب", "Owed"), ""]}>
        {debtors.map((c) => <tr key={c.id} data-debtor><Td><b>{c.name}</b></Td><Td><span className="num" dir="ltr">{c.phone ?? ""}</span></Td><Td><span className="num font-extrabold text-bad">{money(c.balance)}</span></Td>
          <Td>{canPost && <Btn size="sm" data-collect onClick={() => { setPay(c); setAmt(String(n(c.balance))); }}>{t("قبض", "Collect")}</Btn>}</Td></tr>)}</Table>}
    <Modal open={!!pay} onClose={() => setPay(null)} title={pay ? `${t("قبض من", "Collect from")} ${pay.name}` : ""}><div className="space-y-3">
      <div className="rounded-xl bg-panel2 p-3 text-sm">{t("المطلوب", "Owed")}: <b className="num">{pay ? money(pay.balance) : ""}</b></div>
      <Field label={t("المبلغ", "Amount")}><Input value={amt} dir="ltr" inputMode="decimal" aria-label="amount" onChange={(e) => setAmt(latinDigits(e.target.value))} /></Field>
      <Field label={t("الطريقة", "Method")}><WithIcon code={m}><Select value={m} onChange={(e) => setM(e.target.value)}>{(methods.data ?? []).map((x) => <option key={x.code} value={x.code}>{x.name_ar}</option>)}</Select></WithIcon>{m === "vodafone_cash" && <WalletPick list={wl.list} defId={wl.defId} value={wsel} onChange={setWsel} className="mt-1 w-full" />}</Field>
      {pay && n(amt) > n(pay.balance) && <div className="text-sm font-bold text-warn">{t("المبلغ أكبر من المطلوب، هيتسجل بقيمة المطلوب بس.", "More than owed: only the owed amount will be recorded.")}</div>}
      <Btn className="w-full" data-collect-go disabled={n(amt) <= 0 || busy} onClick={go}>{t("تسجيل القبض", "Record")}</Btn></div></Modal>
    <Modal open={!!rc} onClose={() => setRc(null)} title={t("تم القبض", "Collected")}>{rc && <div className="space-y-3 text-sm">
      <div className="rounded-xl bg-panel2 p-3"><div>{rc.name}</div><div className="num text-2xl font-black">{money(rc.amount)}</div><div className="text-mute">{rc.method} · {t("المتبقي", "Left")}: <b className="num">{money(rc.left)}</b></div></div>
      <Btn className="w-full" kind="soft" data-receipt-print onClick={() => window.print()}>{t("طباعة إيصال", "Print receipt")}</Btn></div>}</Modal>
    {rc && <PrintDoc size="A5"><div data-receipt style={{ padding: "6mm", fontSize: "13pt" }}>
      <div style={{ textAlign: "center", fontWeight: 900, fontSize: "18pt" }}>{company?.name ?? ""}</div>
      <div style={{ textAlign: "center", fontWeight: 800, fontSize: "15pt", borderBottom: "1px solid #000", margin: "3mm 0", paddingBottom: "2mm" }}>{t("إيصال قبض", "Payment receipt")}</div>
      <p>{t("التاريخ", "Date")}: <b dir="ltr">{rc.at.toLocaleDateString("en-GB")} {rc.at.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}</b></p>
      <p>{t("استلمنا من", "Received from")}: <b>{rc.name}</b></p><p>{t("المبلغ", "Amount")}: <b style={{ fontSize: "18pt" }}>{money(rc.amount)}</b></p>
      <p>{t("طريقة الدفع", "Method")}: <b>{rc.method}</b></p><p>{t("المتبقي على العميل", "Balance left")}: <b>{money(rc.left)}</b></p>
      <div style={{ marginTop: "14mm", display: "flex", justifyContent: "space-between" }}><span>{t("توقيع المستلم", "Receiver")}: ________</span><span>{t("توقيع العميل", "Customer")}: ________</span></div></div></PrintDoc>}
  </Page>);
}
