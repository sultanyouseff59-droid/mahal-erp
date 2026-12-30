"use client";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { day, money, n } from "@/lib/format";
import { Card, Empty, Page, Table, Td, useAsync } from "@/components/ui";
import { useState } from "react";

type Car = { product_id: number; deal_id: number; name: string; customer_name: string | null; sale: string; purchase: string;
  capitalised: string; running: string; broker: string; salesperson: string; tradein: string; net: string; margin_pct: number | null; sold_on: string | null };
type Data = { cars: Car[]; totals: Record<string, string>; margin_pct: number | null };

export default function CarProfit() {
  const { t } = useApp();
  // فلتر الموظف: أرباح العربيات اللي الموظف ده باعها (الصفوف القديمة على اللي أنشأها)
  const [emp, setEmp] = useState("");
  const staff = useAsync<any[]>(() => api("users").catch(() => []), []);
  const d = useAsync<Data>(() => api("cars/profit-analysis", { query: { salesperson_id: emp ? Number(emp) : undefined } }), [emp]);
  const cars = d.data?.cars ?? [];
  const tot = d.data?.totals ?? {};
  const col = (v: string | undefined) => n(v) === 0 ? <span className="text-mute">-</span> : <span className="num">{money(n(v))}</span>;
  return <Page title={t("تحليل الربح بعد كل المصاريف", "Profit after all costs")}
    sub={t("كل عربية اتباعت: البيع − (الشراء + المصاريف المرسملة + مصاريف التشغيل + عمولة السمسار + عمولة البياع). فايدة التقسيط مش جزء من ربح العربية.", "Per sold car: sale − (purchase + capitalised costs + running costs + broker + salesperson). Finance interest is not car profit.")}>
    <div className="mb-3 flex items-center gap-2 text-xs font-bold text-mute">
      {t("الموظف", "Employee")}
      <select data-emp-filter value={emp} onChange={(e) => setEmp(e.target.value)}
        className="h-9 w-[220px] rounded-xl border border-line bg-field px-2 text-sm font-bold text-ink">
        <option value="">{t("كل الموظفين", "All employees")}</option>
        {(staff.data ?? []).map((u: any) => <option key={u.id} value={String(u.id)}>{u.full_name || u.username}</option>)}
      </select>
    </div>
    <div className="mb-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
      <Card><div className="text-xs font-bold text-mute">{t("إجمالي البيع", "Total sales")}</div><div className="num mt-1 text-2xl font-black" dir="ltr">{money(n(tot.sale))}</div></Card>
      <Card><div className="text-xs font-bold text-mute">{t("إجمالي التكلفة", "Total cost")}</div><div className="num mt-1 text-2xl font-black text-bad" dir="ltr">{money(n(tot.purchase) + n(tot.capitalised) + n(tot.running) + n(tot.broker) + n(tot.salesperson))}</div></Card>
      <Card><div className="text-xs font-bold text-mute">{t("صافي الربح", "Net profit")}</div><div className={"num mt-1 text-2xl font-black " + (n(tot.net) >= 0 ? "text-accent" : "text-bad")} dir="ltr">{money(n(tot.net))}</div></Card>
      <Card><div className="text-xs font-bold text-mute">{t("هامش الربح", "Margin")}</div><div className="num mt-1 text-2xl font-black" dir="ltr">{d.data?.margin_pct ?? 0}%</div></Card>
    </div>
    <Card title={t("ربح كل عربية", "Per car")}>
      {d.loading ? <div className="p-6 text-center text-mute">...</div> : cars.length === 0 ? <Empty>{t("مفيش عربيات مبيعة لسه", "No sold cars yet")}</Empty> : (
        <Table head={[t("العربية", "Car"), t("العميل", "Customer"), t("تاريخ البيع", "Sold"), t("البيع", "Sale"), t("الشراء", "Purchase"), t("مرسملة", "Capitalised"), t("تشغيل", "Running"), t("سمسار", "Broker"), t("بياع", "Sales"), t("الصافي", "Net"), t("الهامش", "Margin")]}>
          {cars.map((c) => <tr key={c.deal_id} data-car={c.product_id}>
            <Td className="font-bold">{c.name}</Td>
            <Td>{c.customer_name || "-"}</Td>
            <Td className="num">{c.sold_on ? day(c.sold_on) : "-"}</Td>
            <Td>{col(c.sale)}</Td><Td>{col(c.purchase)}</Td><Td>{col(c.capitalised)}</Td><Td>{col(c.running)}</Td><Td>{col(c.broker)}</Td><Td>{col(c.salesperson)}</Td>
            <Td><span className={"num font-extrabold " + (n(c.net) >= 0 ? "text-accent" : "text-bad")}>{money(n(c.net))}</span></Td>
            <Td className="num">{c.margin_pct != null ? c.margin_pct + "%" : "-"}</Td>
          </tr>)}
          <tr className="bg-panel2 font-black">
            <td colSpan={3} className="px-2 py-2 font-black">{t("الإجمالي", "Total")}</td>
            <Td>{money(n(tot.sale))}</Td><Td>{money(n(tot.purchase))}</Td><Td>{money(n(tot.capitalised))}</Td><Td>{money(n(tot.running))}</Td><Td>{money(n(tot.broker))}</Td><Td>{money(n(tot.salesperson))}</Td>
            <Td><span className={"num " + (n(tot.net) >= 0 ? "text-accent" : "text-bad")}>{money(n(tot.net))}</span></Td><Td>{d.data?.margin_pct ?? 0}%</Td>
          </tr>
        </Table>
      )}
    </Card>
  </Page>;
}
