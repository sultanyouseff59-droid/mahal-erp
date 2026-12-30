"use client";
// ملف العميل: نظرة عامة + مبيعاته + حسابه وكشفه + متابعته. الرقم كله من نفس المصادر اللي الشاشات التانية بتقرا منها.
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { moneyInt as money, num } from "@/lib/format";
import { Card, Page, Table, Td, cx, useAsync } from "@/components/ui";

type Row = { name: string; phone: string | null; customer_id: number | null; cars: number; bought: number;
  paid: number; outstanding: number; credit: number; due_total: number; overdue: number; open_followups: number;
  next_followup: string | null; last_buy: string | null };
type Sale = { invoice_id: number; number: string; date: string | null; price: number; paid?: number;
  settled?: number; remaining?: number; status?: string };
type FileData = { name: string; phone: string | null; customer_id: number | null; sales: Sale[];
  last_buy?: string | null; totals: { cars: number; bought: number;
  paid: number; outstanding: number; credit: number; due_total: number; overdue: number; open_followups: number } };
type Credit = { id: number; number: string; date: string; party_name: string | null; total: string;
  paid_at_sale: string; instalments_total: string; remaining: string; status: string; due_date: string | null };
type Followup = { id: number; customer_name: string | null; due_on: string | null; state: string; note: string | null; kind?: string };
type Stmt = { rows: { date: string | null; type_ar: string; memo: string; debit: string; credit: string; balance: string }[];
  totals: { charged: string; paid: string; balance: string; rows: number } };

// كل الحالات بالعربي — مفيش كلمة إنجليزي في الشاشة
const SALE_STATUS: Record<string, string> = { paid: "مدفوعة", partial: "مدفوعة جزئيًا", unpaid: "غير مدفوعة",
  overdue: "متأخرة", deferred: "آجلة", returned: "مرتجعة", tradein: "مسددة باستبدال" };
const FU_STATE: Record<string, string> = { open: "مفتوحة", late: "متأخرة", done: "تمت", cancelled: "ملغاة" };
const dmy = (v?: string | null) => (v ? `${v.slice(8, 10)}/${v.slice(5, 7)}/${v.slice(0, 4)}` : "—");

export default function CustomerFilePage() {
  const { t } = useApp();
  const params = useParams<{ name: string }>();
  const name = decodeURIComponent(String(params?.name ?? ""));
  const [tab, setTab] = useState(1);
  const file = useAsync<FileData | null>(() => (name ? api<FileData>(`cars/customer`, { query: { name } }) : Promise.resolve(null)), [name]);
  const row = file.data ? { ...file.data.totals, name: file.data.name, phone: file.data.phone } as Row : null;
  const mine: Sale[] = file.data?.sales ?? [];
  const fups = useAsync<{ items?: Followup[] } | Followup[]>(() => api("cars/followups?status=all"), []);
  const fuList: Followup[] = Array.isArray(fups.data) ? fups.data : (fups.data?.items ?? []);
  const myFu = fuList.filter((f) => (f.customer_name || "") === name);
  // العميل المسجل في الحسابات: الكشف بيتفتح بـid الملف نفسه — قبل كده كان بيقرا من صف
  // الكروت اللي مفيهوش customer_id، فكان بيقول «مش متسجل» لأي عميل
  const custId = file.data?.customer_id ?? row?.customer_id ?? null;
  const stmt = useAsync<Stmt | null>(() => (custId ? api<Stmt>(`statements/party/customer/${custId}`) : Promise.resolve(null)),
    [custId]);

  const tabs = [t("نظرة عامة", "Overview"), t("المبيعات", "Sales"), t("الحساب والكشف", "Account & statement"), t("المتابعة", "Follow-ups")];

  return (
    <Page title={name || t("ملف عميل", "Customer file")} sub={row?.phone || t("ملف العميل", "Customer file")}
      action={<Link href="/cars/customers" className="rounded-xl border border-line px-4 py-2.5 text-sm font-bold hover:bg-panel2">→ {t("قايمة العملاء", "Customers")}</Link>}>
      <div className="mb-3 flex flex-wrap gap-2" data-cf-tabs>
        {tabs.map((label, i) => (
          <button key={i} onClick={() => setTab(i + 1)} data-cf-tab={i + 1}
            className={cx("rounded-xl border px-4 py-2 text-sm font-bold",
              tab === i + 1 ? "border-accent bg-accent text-accentink" : "border-line text-mute hover:bg-panel2")}>
            {label}</button>
        ))}
      </div>

      {file.error && <Card><p className="py-4 text-center text-sm font-bold text-bad" data-cf-notfound>
        {String(file.error).includes("مش مسجل") ? t("العميل ده مش مسجل — مفيش مبيعات ولا تقسيط ولا متابعة بالاسم ده.", "This customer is not registered — no sales, instalments or follow-ups under this name.")
          : friendly(file.error)}</p></Card>}

      {tab === 1 && !file.error && <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[[t("عربيات", "Cars"), num(row?.cars ?? 0), 0], [t("إجمالي المشتريات", "Total bought"), money(row?.bought ?? 0), 1],
          [t("المدفوع", "Paid"), money(row?.paid ?? 0), 2], [t("الباقي عليه", "Outstanding"), money(row?.outstanding ?? 0), 3]].map(([k, v, i]) => (
          <Card key={i}><div className="text-xs font-bold text-mute">{k as string}</div>
            <div className="num mt-1 text-2xl font-extrabold" data-cf-kpi={i}>{v as string}</div></Card>
        ))}
        {(row?.credit ?? 0) > 0 && <Card><div className="text-xs font-bold text-mute">{t("رصيد له", "In credit")}</div>
          <div className="num mt-1 text-2xl font-extrabold text-ok" data-cf-kpi="credit">{money(row?.credit ?? 0)}</div>
          <div className="mt-1 text-[11px] text-mute">{t("فلوس عنده عندنا — مش دين عليه", "Money we hold for them — not debt")}</div></Card>}
        <Card className="sm:col-span-2 lg:col-span-4" title={t("آخر تعامل", "Latest")}>
          <div className="grid gap-2 text-sm sm:grid-cols-3">
            <div><span className="text-mute">{t("آخر شراء", "Last buy")}: </span><span className="num font-bold">{dmy(file.data?.last_buy ?? row?.last_buy)}</span></div>
            <div><span className="text-mute">{t("المكالمة الجاية", "Next call")}: </span><span className="num font-bold">{dmy(row?.next_followup)}</span></div>
            <div><span className="text-mute">{t("متابعات مفتوحة", "Open follow-ups")}: </span><span className="num font-bold">{num(row?.open_followups ?? 0)}</span></div>
          </div>
        </Card>
      </div>}

      {tab === 2 && <Card title={t("مبيعات العميل", "Sales")}>
        {mine.length === 0 ? <p className="py-6 text-center text-sm text-mute" data-cf-nosales>{t("مفيش مبيعات مسجلة بالاسم ده.", "No sales under this name.")}</p>
          : <Table head={[t("الفاتورة", "Invoice"), t("التاريخ", "Date"), t("الإجمالي", "Total"), t("المدفوع", "Paid"), t("المتبقي", "Remaining"), t("الحالة", "Status")]}>
            {mine.map((r) => <tr key={r.invoice_id} data-cf-sale={r.invoice_id}>
              <Td className="font-bold">{r.number}</Td><Td className="num">{dmy(r.date)}</Td>
              <Td className="num">{money(Number(r.price ?? 0))}</Td><Td className="num">{money(Number(r.paid ?? 0))}
                {Number(r.settled ?? 0) > 0 && <div className="text-[10px] font-bold text-accent">{t("منها استبدال", "incl. trade-in")} {money(Number(r.settled ?? 0))}</div>}</Td>
              <Td className="num">{money(Number(r.remaining ?? 0))}</Td><Td>{SALE_STATUS[r.status ?? ""] ?? "—"}</Td></tr>)}
          </Table>}
      </Card>}

      {tab === 3 && <Card title={t("كشف الحساب", "Statement")}>
        {!custId ? <p className="py-6 text-center text-sm text-mute" data-cf-nostmt>
          {t("العميل ده مش متسجل كعميل في الحسابات (اشترى بالاسم بس) — مفيش كشف ليه لحد ما يتسجل.",
             "This customer is not registered in the books (bought by name only) — no statement until registered.")}</p>
          : stmt.data ? <>
            <div className="mb-3 grid gap-2 text-sm sm:grid-cols-3">
              <div><span className="text-mute">{t("إجمالي المبيعات", "Charged")}: </span><span className="num font-bold">{money(Number(stmt.data.totals.charged))}</span></div>
              <div><span className="text-mute">{t("إجمالي المدفوع", "Paid")}: </span><span className="num font-bold">{money(Number(stmt.data.totals.paid))}</span></div>
              <div><span className="text-mute">{Number(stmt.data.totals.balance) < 0 ? t("رصيد له", "In credit") : t("الباقي", "Balance")}: </span>
                <span className={"num font-bold " + (Number(stmt.data.totals.balance) < 0 ? "text-ok" : "")}>{money(Math.abs(Number(stmt.data.totals.balance)))}</span></div>
            </div>
            <Table wrap={[2]} head={[t("التاريخ", "Date"), t("النوع", "Type"), t("البيان", "Memo"), t("مدين", "Debit"), t("دائن", "Credit"), t("الرصيد", "Balance")]}>
              {stmt.data.rows.map((r, i) => <tr key={i} data-cf-stmt>
                <Td className="num">{dmy(r.date)}</Td><Td>{r.type_ar}</Td><Td>{r.memo}</Td>
                <Td className="num">{money(Number(r.debit))}</Td><Td className="num">{money(Number(r.credit))}</Td>
                <Td className={"num font-bold " + (Number(r.balance) < 0 ? "text-ok" : "")}>{money(Number(r.balance))}</Td></tr>)}
            </Table></> : <p className="py-6 text-center text-sm text-mute">{t("بيتحمّل…", "Loading…")}</p>}
      </Card>}

      {tab === 4 && <Card title={t("متابعات العميل", "Follow-ups")}>
        {myFu.length === 0 ? <p className="py-6 text-center text-sm text-mute" data-cf-nofu>{t("مفيش متابعات مسجلة.", "No follow-ups recorded.")}</p>
          : <Table head={[t("التاريخ", "Date"), t("الحالة", "State"), t("ملاحظة", "Note")]}>
            {myFu.map((f) => <tr key={f.id} data-cf-fu={f.id}>
              <Td className="num">{dmy(f.due_on)}</Td><Td>{FU_STATE[f.state] ?? "—"}</Td><Td>{f.note || "—"}</Td></tr>)}
          </Table>}
      </Card>}
    </Page>
  );
}
