"use client";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { Page, useAsync } from "@/components/ui";
import { num } from "@/lib/format";
import { DateInput } from "@/components/DateInput";

type Move = { id: number; date: string; kind: "in" | "out"; memo: string; amount: number; method: string; account_code: string; source_type: string; branch: string };
const egp = (x: number) => num(x);
const arDate = (iso: string) => { const [y, m, d] = iso.split("-"); return `${d}/${m}/${y}`; };

/** Every movement on the cash-like accounts, filterable by type and date. */
export default function TreasuryMoves() {
  const { t } = useApp();
  const [kind, setKind] = useState<"" | "in" | "out">("");
  const [from, setFrom] = useState(""); const [to, setTo] = useState("");
  const [limit, setLimit] = useState(100);
  const moves = useAsync<Move[]>(() => api("treasury/movements", { query: { limit, kind: kind || undefined, date_from: from || undefined, date_to: to || undefined } }), [kind, from, to, limit]);
  const rows = moves.data ?? [];
  const tin = rows.filter((r) => r.kind === "in").reduce((a, r) => a + r.amount, 0);
  const tout = rows.filter((r) => r.kind === "out").reduce((a, r) => a + r.amount, 0);
  return <Page title={t("حركة الخزينة", "Treasury movements")} sub={t("كل الأموال الداخلة والخارجة على الخزينة والحسابات والمحافظ", "Every movement in and out of the cash, bank and wallets")}>
    <div className="mb-3 flex flex-wrap items-end gap-2">
      <label className="text-xs font-bold text-mute">{t("من", "From")}<DateInput value={from} onChange={setFrom} aria-label="from" className="mt-1 block rounded-xl border border-line bg-bg px-2 py-1.5 text-sm font-bold" /></label>
      <label className="text-xs font-bold text-mute">{t("إلى", "To")}<DateInput value={to} onChange={setTo} aria-label="to" className="mt-1 block rounded-xl border border-line bg-bg px-2 py-1.5 text-sm font-bold" /></label>
      <div className="flex gap-1">
        {([["", t("الكل", "All")], ["in", t("مقبوض", "In")], ["out", t("مصروف", "Out")]] as ["" | "in" | "out", string][]).map(([v, l]) =>
          <button key={v} onClick={() => setKind(v)} aria-label={"kind-" + (v || "all")} className={"rounded-xl px-3 py-2 text-sm font-bold " + (kind === v ? "bg-accent text-accentink" : "border border-line bg-panel text-mute")}>{l}</button>)}
      </div>
      <Link href="/treasury" className="ms-auto rounded-xl border border-line bg-panel px-3 py-2 text-sm font-bold text-accent">{t("رجوع للخزينة", "Back to treasury")}</Link>
    </div>
    <div className="mb-3 grid gap-2 sm:grid-cols-3">
      <div className="rounded-xl border border-line bg-panel px-3 py-2"><div className="text-xs font-bold text-mute">{t("المقبوض في القايمة", "In (listed)")}</div><div className="num text-lg font-black text-ok" data-sum-in>{egp(tin)}</div></div>
      <div className="rounded-xl border border-line bg-panel px-3 py-2"><div className="text-xs font-bold text-mute">{t("المصروف في القايمة", "Out (listed)")}</div><div className="num text-lg font-black text-bad" data-sum-out>{egp(tout)}</div></div>
      <div className="rounded-xl border border-line bg-panel px-3 py-2"><div className="text-xs font-bold text-mute">{t("الصافي", "Net")}</div><div className="num text-lg font-black text-accent" data-sum-net>{egp(tin - tout)}</div></div>
    </div>
    <div className="overflow-hidden rounded-2xl border border-line bg-panel">
      <table className="w-full text-sm">
        <thead className="sticky top-0 z-10" style={{ background: "rgb(var(--panel))" }}><tr className="text-[12px] font-black text-mute">
          <th className="px-2 py-2">{t("النوع", "Type")}</th><th className="px-2 py-2 text-start">{t("البيان", "Description")}</th>
          <th className="px-2 py-2">{t("المبلغ", "Amount")}</th><th className="px-2 py-2">{t("طريقة الدفع", "Method")}</th>
          <th className="px-2 py-2">{t("التاريخ", "Date")}</th><th className="px-2 py-2">{t("الفرع", "Branch")}</th></tr></thead>
        <tbody>
          {rows.length === 0 && <tr><td colSpan={6} className="py-10 text-center text-sm text-mute">{t("مفيش حركات في الفترة دي", "No movements in this period")}</td></tr>}
          {rows.map((m) => <tr key={m.id} className="border-t border-line" data-move>
            <td className="px-2 py-2 text-center"><span className={"rounded-full px-2 py-0.5 text-[11px] font-black " + (m.kind === "in" ? "bg-ok/15 text-ok" : "bg-bad/15 text-bad")}>{m.kind === "in" ? t("مقبوض", "In") : t("مصروف", "Out")}</span></td>
            <td className="truncate px-2 py-2 text-start text-xs font-bold">{m.memo}</td>
            <td className={m.kind === "in" ? "num px-2 py-2 text-center text-sm font-black text-ok" : "num px-2 py-2 text-center text-sm font-black text-bad"}>{num(m.kind === "in" ? m.amount : -m.amount)}</td>
            <td className="px-2 py-2 text-center text-xs font-bold">{m.method}</td>
            <td className="num px-2 py-2 text-center text-xs font-bold">{arDate(m.date)}</td>
            <td className="px-2 py-2 text-center text-xs font-bold text-mute">{m.branch || "—"}</td></tr>)}
        </tbody>
      </table>
      <div className="flex items-center justify-between border-t border-line px-3 py-2 text-xs font-bold text-mute">
        <span>{rows.length} {t("حركة", "rows")}</span>
        {rows.length >= limit && <button onClick={() => setLimit(limit + 100)} className="rounded-lg border border-line px-3 py-1 text-accent">{t("عرض أكتر", "Show more")}</button>}
      </div>
    </div>
  </Page>;
}
