"use client";
/* تقارير القيود: دفتر اليومية العام · الأستاذ العام · ميزان المراجعة.
   كل الأرقام من القيود المرحّلة نفسها (مفيش رقم مخزّن على شاشة)، والمجاميع لازم تتساوى،
   وكل تقرير بيقول متوازن ولا فيه فرق. قراءة بس — مفيش أي تعديل من هنا. */
import { useCallback, useEffect, useMemo, useState } from "react";
import Guard from "@/components/Guard";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { latinDigits, money, n } from "@/lib/format";
import { personCell } from "@/lib/names";
import { Badge, Btn, Card, Empty, Field, Input, Page, Select, Spinner, Table, Td, useAsync } from "@/components/ui";

type Line = { id: number; account: string; account_name: string; debit: number; credit: number; memo: string | null };
type Entry = { id: number; number: string; date: string; memo: string | null; source_type: string;
  status: string; status_label?: string | null; created_by_name?: string | null; debit: number; credit: number; lines: Line[] };
type Book = { total: number; entries: Entry[]; totals?: { debit: number; credit: number; entries: number } };
type Acc = { id: number; code: string; name_ar: string };
type Ledger = { title: string; opening: number; closing: number; normal_side: string;
  rows: { date: string; number: string; memo: string | null; debit: number; credit: number; balance: number; balance_shown?: number }[] };
type TbRow = { code: string; name_ar: string; type: string; debit: number; credit: number; balance: number };
type Tb = { rows: TbRow[]; total_debit: number; total_credit: number; balanced: boolean };

const SOURCE_AR: Record<string, string> = {
  sales_invoice: "فاتورة بيع", purchase_invoice: "فاتورة شراء", expense: "مصروف", manual: "قيد يدوي",
  reversal: "قيد عكسي", cheque: "شيك", customer_receipt: "سند قبض", supplier_payment: "سند صرف",
  sales_return: "مرتجع بيع", purchase_return: "مرتجع شراء", car_installment_interest: "فوايد تقسيط",
  car_expense: "مصروف عربية", payroll_entry: "مرتبات", asset: "أصل ثابت", advance: "سلفة",
  car_purchase: "شراء عربية", car_sale: "بيع عربية", trade_in: "استبدال", opening_balance: "رصيد افتتاحي",
};
const TYPE_AR: Record<string, string> = { asset: "أصول", liability: "التزامات", equity: "حق ملكية",
  revenue: "إيرادات", expense: "مصروفات" };
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const monthStart = () => iso(new Date(new Date().getFullYear(), new Date().getMonth(), 1));

export default function LedgerReports() {
  return (
    <Guard perm="accounting.view" what={{ ar: "تقارير القيود", en: "ledger reports" }}>
      <Body />
    </Guard>
  );
}

function Body() {
  const { t, toast } = useApp();
  const [tab, setTab] = useState<"journal" | "ledger" | "trial">("journal");
  const [from, setFrom] = useState(monthStart);
  const [to, setTo] = useState(() => iso(new Date()));
  const [account, setAccount] = useState("");
  const [accId, setAccId] = useState("");

  const accs = useAsync<Acc[]>(() => api("accounts"), []);
  const book = useAsync<Book>(() => api("accounting/entries", { query: {
    start: from, end: to, account: account || undefined, limit: 500 } }), [from, to, account]);
  const led = useAsync<Ledger | null>(() => (accId
    ? api("accounting/statement", { query: { account_id: Number(accId), start: from, end: to } })
    : Promise.resolve(null)), [accId, from, to]);
  const tb = useAsync<Tb>(() => api("accounting/trial-balance", { query: { up_to: to } }), [to]);

  useEffect(() => {
    if (!accId && (accs.data ?? []).length) setAccId(String(accs.data![0].id));
  }, [accs.data, accId]);

  const tabs: [typeof tab, string][] = [
    ["journal", t("دفتر اليومية العام", "General journal")],
    ["ledger", t("الأستاذ العام", "General ledger")],
    ["trial", t("ميزان المراجعة", "Trial balance")],
  ];

  const rows = book.data?.entries ?? [];
  const bd = n(book.data?.totals?.debit), bc = n(book.data?.totals?.credit);
  const balanced = Math.abs(bd - bc) < 0.005;
  const tbD = n(tb.data?.total_debit), tbC = n(tb.data?.total_credit);
  const tbBal = !!tb.data?.balanced;
  const tbRows = tb.data?.rows ?? [];
  const sums = useMemo(() => ({
    debit: tbRows.reduce((s, r) => s + n(r.debit), 0),
    credit: tbRows.reduce((s, r) => s + n(r.credit), 0),
  }), [tbRows]);

  const print = () => { try { window.print(); } catch { toast(t("الطباعة مش متاحة هنا", "Printing is not available here")); } };

  return (
    <Page title={t("تقارير القيود", "Ledger reports")}
      sub={t("دفتر اليومية العام والأستاذ العام وميزان المراجعة — كل رقم من القيود المرحّلة، والمجاميع لازم تتساوى",
             "General journal, general ledger and trial balance - every figure from posted entries")}
      action={<div className="flex flex-wrap items-center gap-2">
        <Btn kind="ghost" onClick={print} data-lr-print>{t("طباعة", "Print")}</Btn>
      </div>}>
      <div className="mb-3 inline-flex flex-wrap gap-1 rounded-xl border border-line bg-panel2 p-1" data-lr-tabs>
        {tabs.map(([id, label]) => (
          <button key={id} onClick={() => setTab(id)} data-lr-tab={id}
            className={"rounded-lg px-3 py-1.5 text-[12px] font-extrabold transition " +
              (tab === id ? "bg-accent text-white shadow" : "text-mute hover:text-ink")}>{label}</button>
        ))}
      </div>

      <Card>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          <Field label={t("من تاريخ", "From")}>
            <Input data-lr-from type="date" dir="ltr" value={from} onChange={(e) => setFrom(latinDigits(e.target.value))} />
          </Field>
          <Field label={t("إلى تاريخ", "To")}>
            <Input data-lr-to type="date" dir="ltr" value={to} onChange={(e) => setTo(latinDigits(e.target.value))} />
          </Field>
          {tab === "journal" && <Field label={t("الحساب", "Account")}>
            <Select data-lr-account value={account} onChange={(e) => setAccount(e.target.value)}>
              <option value="">{t("كل الحسابات", "All accounts")}</option>
              {(accs.data ?? []).map((a) => <option key={a.id} value={a.code}>{a.code} — {a.name_ar}</option>)}
            </Select>
          </Field>}
          {tab === "ledger" && <Field label={t("الحساب", "Account")}>
            <Select data-lr-ledger-account value={accId} onChange={(e) => setAccId(e.target.value)}>
              {(accs.data ?? []).map((a) => <option key={a.id} value={a.id}>{a.code} — {a.name_ar}</option>)}
            </Select>
          </Field>}
        </div>
      </Card>

      {tab === "journal" && <Card title={t("دفتر اليومية العام", "General journal")}
        action={<span className="text-xs text-mute">{t(`عدد القيود ${n(book.data?.totals?.entries ?? book.data?.total ?? 0)}`,
          `${n(book.data?.totals?.entries ?? 0)} entries`)}</span>}>
        {book.data === null ? <Spinner /> : rows.length === 0 ? <Empty>{t("مفيش قيود في الفترة دي", "No entries in this period")}</Empty> : <>
          <Table head={[t("التاريخ", "Date"), t("القيد", "Entry"), t("الحساب", "Account"), t("مدين", "Debit"),
                        t("دائن", "Credit"), t("البيان", "Description"), t("العملية", "Source"), t("أنشأه", "Created by")]}
                 widths={[96, 96, 170, 92, 92, "auto", 80, 88]} wrap={[2, 5, 6, 7]}>
            {rows.map((e) => e.lines.map((l, i) => (
              <tr key={`${e.id}-${l.id}`} data-lr-row={e.id} className={i === 0 ? "border-t-2 border-line" : ""}>
                <Td>{i === 0 ? <span className="num">{e.date}</span> : ""}</Td>
                <Td>{i === 0 ? <span className="num font-bold">{e.number}</span> : ""}</Td>
                <Td><span className="num text-xs text-mute">{l.account}</span> <span className="font-bold">{l.account_name}</span></Td>
                <Td>{n(l.debit) > 0 ? money(l.debit) : ""}</Td>
                <Td>{n(l.credit) > 0 ? money(l.credit) : ""}</Td>
                <Td>{l.memo || (i === 0 ? e.memo ?? "" : "")}</Td>
                <Td>{i === 0 ? <span className="text-xs">{SOURCE_AR[e.source_type] ?? e.source_type}</span> : ""}</Td>
                <Td>{i === 0 ? <span className="text-xs text-mute">{personCell(e.created_by_name)}</span> : ""}</Td>
              </tr>)))}
          </Table>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-panel2 px-4 py-3 text-sm">
            <span>{t("مجموع المدين", "Total debit")}: <span className="num font-bold" data-lr-total-d>{money(bd)}</span></span>
            <span>{t("مجموع الدائن", "Total credit")}: <span className="num font-bold" data-lr-total-c>{money(bc)}</span></span>
            <Badge kind={balanced ? "ok" : "bad"}>{balanced ? t("الدفتر متوازن", "Books balance") : t("في فرق بين المدين والدائن", "Debit and credit differ")}</Badge>
          </div>
        </>}
      </Card>}

      {tab === "ledger" && <Card title={led.data?.title || t("الأستاذ العام", "General ledger")}
        action={<span className="text-xs text-mute">{t("رصيد افتتاحي · حركة · رصيد ختامي", "Opening, movements, closing")}</span>}>
        {led.data === null ? <Empty>{t("اختار حساب عشان يظهر الأستاذ", "Pick an account")}</Empty> : <>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-panel2 px-4 py-3 text-sm">
            <span>{t("الرصيد الافتتاحي", "Opening balance")}: <span className="num font-bold" data-lr-opening>{money(led.data.opening)}</span></span>
            <span>{t("الرصيد الختامي", "Closing balance")}: <span className="num font-bold" data-lr-closing>{money(led.data.closing)}</span></span>
            <Badge kind="mute">{t("طبيعة الحساب", "Normal side")}: {led.data.normal_side === "debit" ? t("مدين", "Debit") : t("دائن", "Credit")}</Badge>
          </div>
          {led.data.rows.length === 0 ? <Empty>{t("مفيش حركة على الحساب في الفترة دي", "No movement on this account in this period")}</Empty> : (
            <Table head={[t("التاريخ", "Date"), t("القيد", "Entry"), t("البيان", "Description"), t("مدين", "Debit"),
                          t("دائن", "Credit"), t("الرصيد", "Balance")]}
                   widths={[96, 96, "auto", 100, 100, 110]} wrap={[2]}>
              {led.data.rows.map((r, i) => (
                <tr key={i} data-lr-ledger-row={i}>
                  <Td><span className="num">{r.date}</span></Td>
                  <Td><span className="num font-bold">{r.number}</span></Td>
                  <Td>{r.memo ?? ""}</Td>
                  <Td>{n(r.debit) > 0 ? money(r.debit) : ""}</Td>
                  <Td>{n(r.credit) > 0 ? money(r.credit) : ""}</Td>
                  <Td><span className="num font-bold">{money(r.balance_shown ?? r.balance)}</span></Td>
                </tr>))}
            </Table>)}
        </>}
      </Card>}

      {tab === "trial" && <Card title={t("ميزان المراجعة", "Trial balance")}
        action={<span className="text-xs text-mute">{t(`حتى ${to}`, `up to ${to}`)}</span>}>
        {tb.data === null ? <Spinner /> : tbRows.length === 0 ? <Empty>{t("مفيش أرصدة في الفترة دي", "No balances in this period")}</Empty> : <>
          <Table head={[t("الكود", "Code"), t("الحساب", "Account"), t("النوع", "Type"), t("مدين", "Debit"),
                        t("دائن", "Credit"), t("الرصيد", "Balance")]}
                 widths={[80, "auto", 96, 110, 110, 116]} wrap={[1]}>
            {tbRows.map((r) => (
              <tr key={r.code} data-lr-tb-row={r.code}>
                <Td><span className="num">{r.code}</span></Td>
                <Td>{r.name_ar}</Td>
                <Td><span className="text-xs">{TYPE_AR[r.type] ?? r.type}</span></Td>
                <Td>{n(r.debit) > 0 ? money(r.debit) : ""}</Td>
                <Td>{n(r.credit) > 0 ? money(r.credit) : ""}</Td>
                <Td><span className="num font-bold">{money(r.balance)}</span></Td>
              </tr>))}
          </Table>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-panel2 px-4 py-3 text-sm">
            <span>{t("إجمالي المدين", "Total debit")}: <span className="num font-bold" data-lr-tb-d>{money(tbD)}</span></span>
            <span>{t("إجمالي الدائن", "Total credit")}: <span className="num font-bold" data-lr-tb-c>{money(tbC)}</span></span>
            <Badge kind={tbBal ? "ok" : "bad"}>{tbBal ? t("الميزان متوازن", "Balanced") : t("الميزان فيه فرق", "Out of balance")}</Badge>
          </div>
        </>}
      </Card>}
    </Page>
  );
}
