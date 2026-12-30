"use client";
/* الموردين على شاشة لوحدها: كل مورد وله فلوس علينا، ومشترياتنا منه، ودفع في مكان واحد.
   الرصيد بيتقرا من نفس حساب الآجل (2000) اللي قيود شراء العربيات وفواتير الموردين بتنزل عليه،
   فأي شراء آجل بيبان هنا على طول. */
import { useState } from "react";
import { WithIcon } from "@/components/PayIcon";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { latinDigits, money, n } from "@/lib/format";
import { WalletPick, useWallets, walletOf } from "@/components/WalletPick";
import { Badge, Btn, Card, Field, Input, Modal, Page, Select, Table, Td, useAsync } from "@/components/ui";

type Sup = { id: number; code: string; name: string; phone: string | null; balance: string | number;
             purchases_total?: string | number; purchases_count?: number; last_purchase?: string | null };

export default function SuppliersPage() {
  const { t, can, toast, err } = useApp();
  const list = useAsync<Sup[]>(() => api("suppliers"), []);
  const methods = useAsync<any[]>(() => api("payment-methods"), []);
  const wl = useWallets();
  const [q, setQ] = useState("");
  const [f, setF] = useState({ name: "", phone: "" });
  const [pay, setPay] = useState<Sup | null>(null);
  // كشف المورد: كل القيود اللي عليه + قيد يدوي بينزل على الحسابات على طول
  const [stmt, setStmt] = useState<Sup | null>(null);
  const [entries, setEntries] = useState<any[]>([]);
  const [totals, setTotals] = useState<any>(null);
  const [accs, setAccs] = useState<any[]>([]);
  const [mf, setMf] = useState({ side: "debit", amount: "", counter: "5000", memo: "" });
  const [mBusy, setMBusy] = useState(false);
  const [amt, setAmt] = useState("");
  const [m, setM] = useState("cash");
  const [wsel, setWsel] = useState("");

  const rows = (list.data ?? []).filter((s) => {
    const k = q.trim().toLowerCase();
    if (!k) return true;
    return s.name.toLowerCase().includes(k) || String(s.phone ?? "").includes(k) || s.code.toLowerCase().includes(k);
  });
  const owed = (list.data ?? []).reduce((a, s) => a + n(s.balance), 0);
  const bought = (list.data ?? []).reduce((a, s) => a + n(s.purchases_total), 0);

  async function add() {
    try {
      await api("suppliers", { method: "POST", body: { name: f.name.trim(), phone: f.phone || null } });
      setF({ name: "", phone: "" });
      list.reload();
      toast(t("اتضاف المورد", "Supplier added"));
    } catch (e) { err(e); }
  }

  async function openStmt(sup: Sup) {
    setStmt(sup); setEntries([]); setTotals(null);
    try {
      // الكشف التفصيلي: كل حركة بنوعها والرصيد بعدها، ومجاميع فوق
      const r = await api<any>(`statements/party/supplier/${sup.id}`);
      setEntries(r.rows ?? []);
      setTotals(r.totals ?? null);
      if (!accs.length) setAccs(await api<any[]>("accounts"));
    } catch (e) { err(e); }
  }

  async function postManual() {
    if (!stmt) return;
    setMBusy(true);
    try {
      await api(`suppliers/${stmt.id}/entries`, { method: "POST", body: {
        memo: mf.memo.trim(), side: mf.side, amount: n(mf.amount).toFixed(2), counter_account: mf.counter } });
      toast(t("القيد اتسجل في الحسابات", "Entry posted to the books"));
      const r = await api<any>(`statements/party/supplier/${stmt.id}`);
      setEntries(r.rows ?? []); setTotals(r.totals ?? null);
      setMf({ ...mf, amount: "", memo: "" });
      list.reload();
    } catch (e) { err(e); } finally { setMBusy(false); }
  }

  async function settle() {
    if (!pay) return;
    try {
      await api(`suppliers/${pay.id}/payments`, { method: "POST",
        body: { method_code: m, amount: n(amt).toFixed(2), ...walletOf(m, wsel, wl.defId) } });
      toast(t("اتسجل الدفع", "Payment recorded"));
      setPay(null); setAmt(""); list.reload();
    } catch (e) { err(e); }
  }

  return (
    <Page title={t("الموردين", "Suppliers")}>
      <div className="mb-3 flex justify-end">
        <Btn kind="soft" data-goto-ledger onClick={() => { location.href = "/reports/ledger"; }}>
          {t("تقرير القيود", "Ledger report")}
        </Btn>
      </div>
      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <Card><div className="text-xs text-mute">{t("إجمالي اللي علينا للموردين", "Total owed to suppliers")}</div>
          <div className="num mt-1 text-xl font-black" data-sup-total>{money(owed)}</div></Card>
        <Card><div className="text-xs text-mute">{t("إجمالي المشتريات منهم", "Total bought from them")}</div>
          <div className="num mt-1 text-xl font-black" data-sup-bought>{money(bought)}</div></Card>
        <Card><div className="text-xs text-mute">{t("عدد الموردين", "Suppliers")}</div>
          <div className="num mt-1 text-xl font-black" data-sup-count>{rows.length}</div></Card>
      </div>

      <Card className="mb-4">
        <div className="grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
          <Input placeholder={t("الاسم", "Name")} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
          <Input placeholder={t("الموبايل", "Phone")} dir="ltr" value={f.phone}
                 onChange={(e) => setF({ ...f, phone: latinDigits(e.target.value) })} />
          <Btn data-sup-add disabled={!f.name.trim()} onClick={add}>＋ {t("إضافة مورد", "Add supplier")}</Btn>
        </div>
      </Card>

      <div className="mb-3 max-w-sm">
        <Input placeholder={t("دوّر بالاسم أو الرقم", "Search by name or phone")} value={q}
               onChange={(e) => setQ(e.target.value)} data-sup-search />
      </div>

      <Table
             head={[t("المورد", "Supplier"), t("الموبايل", "Phone"), t("له علينا", "We owe"),
                    t("مشترياتنا منه", "Bought from him"), t("آخر شراء", "Last purchase"), "", ""]}>
        {rows.map((s) => (
          <tr key={s.id} data-sup-row={s.id}>
            <Td className="font-bold">{s.name}<span className="ms-2 text-xs text-mute">{s.code}</span></Td>
            <Td><span className="num">{s.phone ?? "—"}</span></Td>
            <Td>{n(s.balance) > 0 ? <Badge kind="warn">{money(s.balance)}</Badge> : <span className="num">{money(s.balance)}</span>}</Td>
            <Td><span className="num">{money(s.purchases_total ?? 0)}</span>
              <span className="ms-2 text-xs text-mute">{s.purchases_count ? `(${s.purchases_count})` : ""}</span></Td>
            <Td><span className="num">{s.last_purchase ?? "—"}</span></Td>
            <Td><Btn size="sm" kind="soft" data-sup-stmt={s.id} onClick={() => openStmt(s)}>{t("كشف", "Statement")}</Btn></Td>
            <Td>{can("accounting.create") && n(s.balance) > 0 &&
              <Btn size="sm" kind="ghost" data-sup-pay={s.id}
                   onClick={() => { setPay(s); setAmt(String(n(s.balance))); }}>
                {t("ادفع للمورد", "Pay supplier")}
              </Btn>}</Td>
          </tr>
        ))}
      </Table>
      {rows.length === 0 && <div className="p-6 text-center text-sm text-mute" data-sup-empty>
        {t("مفيش موردين لسه. أول شراء آجل بيعمل المورد لوحده.", "No suppliers yet. The first credit purchase creates one.")}
      </div>}

      <Modal open={!!stmt} onClose={() => setStmt(null)} title={(stmt?.name ?? "") + " — " + t("كشف الحساب", "Statement")}>
        <div className="space-y-4">
          {totals ? (
            <div className="grid grid-cols-2 gap-2 rounded-xl border border-line bg-panel2 p-2 text-[12.5px] sm:grid-cols-4" data-sup-totals>
              <div><div className="text-mute">{t("إجمالي المشتريات", "Total purchases")}</div>
                <div className="num font-black">{money(totals.charged)}</div></div>
              <div><div className="text-mute">{t("إجمالي المدفوع", "Total paid")}</div>
                <div className="num font-black">{money(totals.paid)}</div></div>
              <div><div className="text-mute">{t("الباقي له", "Still owed to him")}</div>
                <div className="num font-black text-accent">{money(totals.balance)}</div></div>
              <div><div className="text-mute">{t("عدد الحركات", "Movements")}</div>
                <div className="num font-black">{totals.rows}</div></div>
            </div>
          ) : null}
          <div className="max-h-64 overflow-auto rounded-lg border border-line" data-sup-entries>
            <table className="w-full text-[13px]">
              <thead><tr className="bg-panel2 text-mute"><th className="p-2">{t("التاريخ", "Date")}</th><th className="p-2">{t("العملية", "Type")}</th><th className="p-2">{t("البيان", "Memo")}</th>
                <th className="p-2">{t("مدين", "Debit")}</th><th className="p-2">{t("دائن", "Credit")}</th><th className="p-2">{t("الرصيد", "Balance")}</th></tr></thead>
              <tbody>{entries.map((e, i) => (
                <tr key={i} className="border-t border-line/60" data-sup-entry={i}>
                  <td className="num p-2">{e.date ?? "—"}</td>
                  <td className="p-2 text-[12px] font-bold">{e.type_ar || e.source}</td>
                  <td className="p-2">{e.memo || "—"}</td>
                  <td className="num p-2">{n(e.debit) ? money(e.debit) : "—"}</td>
                  <td className="num p-2">{n(e.credit) ? money(e.credit) : "—"}</td>
                  <td className="num p-2 font-bold">{money(e.balance)}</td>
                </tr>))}
                {entries.length === 0 && <tr><td colSpan={6} className="p-3 text-center text-mute">{t("مفيش قيود لسه", "No entries yet")}</td></tr>}
              </tbody></table>
          </div>

          <div className="rounded-xl border border-line bg-panel2 p-3">
            <div className="mb-2 text-sm font-black">{t("قيد يدوي على المورد", "Manual entry")}</div>
            <div className="grid gap-2 sm:grid-cols-2">
              <Select value={mf.side} data-sup-side onChange={(e) => setMf({ ...mf, side: e.target.value })}>
                <option value="debit">{t("مدين (نقلّل اللي عليه)", "Debit (reduce what we owe)")}</option>
                <option value="credit">{t("دائن (نزوّد اللي عليه)", "Credit (increase what we owe)")}</option>
              </Select>
              <Input value={mf.amount} dir="ltr" inputMode="decimal" placeholder={t("المبلغ", "Amount")} data-sup-mamount
                     onChange={(e) => setMf({ ...mf, amount: latinDigits(e.target.value) })} />
              <Select value={mf.counter} data-sup-counter onChange={(e) => setMf({ ...mf, counter: e.target.value })}>
                {accs.filter((a) => a.code !== "2000").map((a) => <option key={a.id} value={a.code}>{a.code} — {a.name_ar}</option>)}
              </Select>
              <Input value={mf.memo} placeholder={t("البيان", "Memo")} data-sup-memo
                     onChange={(e) => setMf({ ...mf, memo: e.target.value })} />
            </div>
            <Btn className="mt-2 w-full" data-sup-mpost disabled={mBusy || n(mf.amount) <= 0 || mf.memo.trim().length < 3}
                 onClick={postManual}>{t("سجّل القيد", "Post entry")}</Btn>
            <p className="mt-2 text-xs text-mute">{t("القيد بينزل في الحسابات أول ما تحفظ، ولازم مدين = دائن.", "It posts to the books on save; debit must equal credit.")}</p>
          </div>
        </div>
      </Modal>

      <Modal open={!!pay} onClose={() => setPay(null)} title={pay?.name ?? ""}>
        <div className="space-y-3">
          <div className="rounded-lg bg-panel2 px-3 py-2 text-sm">
            {t("له علينا", "We owe")}: <b className="num">{money(pay?.balance ?? 0)}</b>
          </div>
          <Field label={t("المبلغ", "Amount")}>
            <Input value={amt} dir="ltr" inputMode="decimal" data-sup-amount
                   onChange={(e) => setAmt(latinDigits(e.target.value))} />
          </Field>
          <Field label={t("الطريقة", "Method")}>
            <WithIcon code={m}>
              <Select value={m} onChange={(e) => setM(e.target.value)}>
                {(methods.data ?? []).map((x) => <option key={x.code} value={x.code}>{x.name_ar}</option>)}
              </Select>
            </WithIcon>
            {m === "vodafone_cash" && <WalletPick list={wl.list} defId={wl.defId} value={wsel} onChange={setWsel} className="mt-1 w-full" />}
          </Field>
          <Btn className="w-full" data-sup-confirm disabled={n(amt) <= 0} onClick={settle}>
            {t("تسجيل الدفع", "Record payment")}
          </Btn>
        </div>
      </Modal>
    </Page>
  );
}
