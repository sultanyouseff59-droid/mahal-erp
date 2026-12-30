"use client";
import Link from "next/link";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { num, day } from "@/lib/format";
import { Badge, Card, useAsync } from "./ui";

/** In-app credit reminders: open credit invoices that are due or overdue, both directions. Never sent as messages. */
export function useCreditReminders() {
  const { can, me } = useApp();
  return useAsync<any>(() => (can("accounting.view") ? api("credit/reminders/due") : Promise.resolve(null)), [me?.id]);
}
export default function CreditReminders() {
  const { t } = useApp();
  const r = useCreditReminders();
  const items: any[] = r.data?.items ?? [];
  if (!items.length) return null;
  return (<Card title={t(`تذكيرات الآجل (${items.length})`, `Credit reminders (${items.length})`)} action={<Link href="/credit" className="text-sm font-bold text-accent">{t("فتح شاشة الآجل", "Open Credit")}</Link>}>
    <ul data-credit-reminders className="grid gap-1.5 text-sm sm:grid-cols-2">{items.slice(0, 8).map((x) => (
      <li key={x.kind + x.id}><Link href="/credit" className="flex items-center justify-between gap-2 rounded-lg bg-panel2 px-3 py-2 hover:ring-1 hover:ring-accent">
        <span className="min-w-0"><span className="block truncate font-bold">{x.kind === "sales" ? t("عميل", "Customer") : t("مورد", "Supplier")}: {x.party_name ?? "-"}</span>
          <span className="num block text-xs text-mute" dir="ltr">{x.phone ?? ""} {x.due_date ? `· ${day(x.due_date)}` : ""}</span></span>
        <span className="text-end"><span className="num block font-black text-accent">{num(x.remaining)}</span>{x.status === "overdue" ? <Badge kind="bad">{t(`متأخر ${x.days_overdue} يوم`, `${x.days_overdue}d overdue`)}</Badge> : <Badge kind="warn">{t("مطلوب تذكير", "Remind")}</Badge>}</span></Link></li>))}</ul></Card>);
}
