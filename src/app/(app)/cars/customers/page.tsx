"use client";
// عملاء المعرض: كل اسم اشترى عربية أو خد تقسيط أو ليه متابعة، ومعه الباقي عليه والمكالمة الجاية.
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { moneyInt as money, num } from "@/lib/format";
import { Card, Page, Table, Td, useAsync } from "@/components/ui";

const ORANGE = { "--accent": "249 115 22" } as React.CSSProperties;
const dmy = (v?: string | null) => (v ? `${v.slice(8, 10)}/${v.slice(5, 7)}/${v.slice(0, 4)}` : "—");

type Row = { name: string; phone: string | null; customer_id: number | null; cars: number; bought: number;
  paid: number; outstanding: number; credit: number; due_total: number; overdue: number; open_followups: number;
  next_followup: string | null; last_buy: string | null };
type Data = { count: number; customers: Row[]; totals: { customers: number; outstanding: number; credit: number; overdue_parts: number; open_followups: number } };

export default function CarCustomers() {
  const { t } = useApp();
  const [q, setQ] = useState("");
  const data = useAsync<Data>(() => api("cars/customers", { query: { q: q || undefined } }), [q]);
  const s = data.data?.totals;
  return (
    <div style={ORANGE}>
      <Page title={t("عملاء المعرض", "Showroom customers")}
        sub={t("مين اشترى، وكم دافع، والباقي عليه، والمكالمة الجاية", "Who bought, what they paid, what they still owe, and the next call")}
        action={<Link href="/cars" className="rounded-xl border border-line px-4 py-2.5 text-sm font-bold hover:bg-panel2">
          → {t("قايمة العربيات", "Cars list")}</Link>}>
        <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Tile label={t("عملاء", "Customers")} value={num(s?.customers ?? 0)} />
          <Tile label={t("إجمالي الباقي عليهم", "Total outstanding")} value={money(s?.outstanding ?? 0)} />
          <Tile label={t("أقساط متأخرة", "Overdue installments")} value={num(s?.overdue_parts ?? 0)} bad={(s?.overdue_parts ?? 0) > 0} />
          <Tile label={t("متابعات مفتوحة", "Open follow-ups")} value={num(s?.open_followups ?? 0)} />
        </div>
        <Card title={t("العملاء", "Customers")}>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("دور بالاسم أو التليفون…", "Search name or phone…")}
            className="mb-3 w-full max-w-sm rounded-xl border border-line bg-panel px-3 py-2 text-sm" />
          {(data.data?.customers.length ?? 0) === 0
            ? <p className="text-sm text-mute">{t("مفيش عملاء لسه.", "No customers yet.")}</p>
            : <Table head={[t("العميل", "Customer"), t("التليفون", "Phone"), t("عربيات", "Cars"),
              t("قيمة الشراء", "Purchase value"), t("دفع", "Paid"), t("الباقي عليه", "Outstanding"),
              t("رصيد له", "In credit"),
              t("أقساط متأخرة", "Overdue"), t("المكالمة الجاية", "Next follow-up"), t("آخر شراء", "Last buy")]}>
              {(data.data?.customers ?? []).map((r) => (
                <tr key={r.name} className="hover:bg-panel2">
                  <Td><Link className="font-bold hover:underline" href={`/cars/customers/${encodeURIComponent(r.name)}`}>{r.name}</Link></Td>
                  <Td className="num">{r.phone || "—"}</Td>
                  <Td className="num">{num(r.cars)}</Td>
                  <Td className="num">{money(r.bought)}</Td>
                  <Td className="num text-accent">{money(r.paid)}</Td>
                  <Td className={"num " + (r.outstanding > 0 ? "text-warn" : "")}>{money(r.outstanding)}</Td>
                  <Td className={"num " + (r.credit > 0 ? "text-ok" : "text-mute")} data-cc-credit={r.credit > 0 ? r.credit : undefined}>{r.credit > 0 ? money(r.credit) : "—"}</Td>
                  <Td className={"num " + (r.overdue > 0 ? "text-bad" : "")}>{r.overdue ? num(r.overdue) : "—"}</Td>
                  <Td className="num">{dmy(r.next_followup)}</Td>
                  <Td className="num">{dmy(r.last_buy)}</Td>
                </tr>
              ))}
            </Table>}
        </Card>
      </Page>
    </div>
  );
}

function Tile({ label, value, bad }: { label: string; value: string; bad?: boolean }) {
  return (
    <div className="rounded-2xl border border-line bg-panel p-4">
      <div className="text-xs text-mute">{label}</div>
      <div className={"mt-1 text-2xl font-black " + (bad ? "text-bad" : "")}>{value}</div>
    </div>
  );
}
