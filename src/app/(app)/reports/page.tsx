"use client";
import { api, download } from "@/lib/api";
import Guard from "@/components/Guard";
import { useApp } from "@/lib/ctx";
import { money, num } from "@/lib/format";
import { Btn, Card, NoAccessNote, Page, Stat, Table, Td, useAsync } from "@/components/ui";

function ReportsBody() {
  const { t, can, err } = useApp();
  const ov = useAsync<any>(() => api("reports/overview"), []);
  const mon = useAsync<any[]>(() => api("reports/sales-by-month"), []);
  const top = useAsync<any[]>(() => api("reports/top-products", { query: { limit: 10 } }), []);
  // الأرباح وتكلفة البضاعة صلاحية أضيق من «التقارير»: اللي مش معاه يشوف رسالة،
  // مش أرقام صفر ومش تاب فاضي.
  // نفس مفتاح المبالغ المالي المستخدم في /industry و/api/reports: financial_statements.view أو pnl.view.
  const canPnl = can("financial_statements.view") || can("pnl.view");
  const pnl = useAsync<any>(() => (canPnl ? api("accounting/pnl") : Promise.resolve(null)), [canPnl]);
  // كل أرقام الصفحة من نفس مصدر شاشة «الحسابات ← قائمة الدخل»: قيود الحسابات لنفس الفترة.
  // مفيش حساب تاني بيتحسب هنا، فمفيش رقمين متضادين على نفس الشاشة.
  const today = new Date();
  const from = new Date(today.getFullYear(), today.getMonth(), 1).toISOString().slice(0, 10);
  const to = today.toISOString().slice(0, 10);
  const inc = useAsync<any>(() => (canPnl ? api("accounting/income-statement", { query: { date_from: from, date_to: to } }) : Promise.resolve(null)), [canPnl]);
  const dl = (p: string, f: string) => download(p, f).catch(err);
  const o = ov.data, p = pnl.data;
  // السيرفر بيرجّع null لما الصلاحية مش سامحة بالرقم — بنعرض «—» مش 0.00.
  const amt = (v: unknown) => (v === null || v === undefined ? "—" : money(v));
  return (
    <Page title={t("التقارير", "Reports")} action={<div className="flex flex-wrap gap-2"><Btn kind="ghost" size="sm" onClick={() => dl("exports/sales-invoices.xlsx", "sales.xlsx")}>{t("فواتير البيع Excel", "Sales Excel")}</Btn><Btn kind="ghost" size="sm" onClick={() => dl("exports/purchase-invoices.xlsx", "purchases.xlsx")}>{t("المشتريات Excel", "Purchases Excel")}</Btn></div>}>
      {o && <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4"><Stat label={t("فواتير البيع", "Sales invoices")} value={num(o.sales?.invoices)} id="rep.1" />{o.sales?.revenue != null && <Stat label={t("إيراد المبيعات (من الدفتر)", "Sales revenue (ledger)")} value={amt(o.sales.revenue)} id="rep.2" />}<Stat label={t("القطع بالمخزن", "Units in stock")} value={num(o.inventory?.units_on_hand)} id="rep.3" />{o.purchases?.total != null && <Stat label={t("المشتريات", "Purchases")} value={amt(o.purchases.total)} id="rep.4" />}</div>}
      {!canPnl && (
        <div className="mb-4" data-pnl-blocked>
          <NoAccessNote testid="reports-pnl"
            message={t("مالكش صلاحية على الأرباح وتكلفة البضاعة — الأرقام مش صفر، انت مش مسموح لك تشوفها.",
                       "You don't have permission for profit and cost of goods - the figures are not zero, you are just not allowed to see them.")} />
        </div>
      )}
      {inc.data && (() => {
        const L = (code: string) => Number((inc.data.lines ?? []).find((x: any) => x.code === code)?.amount ?? 0);
        const invLines = Number(o?.sales?.revenue ?? 0);
        const gap = Number(inc.data.revenue) - invLines;
        return (
          <>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-[11.5px] font-bold text-mute">
              <span>{t("أرقام المبيعات والأرباح — من قيود الحسابات لنفس الفترة (نفس شاشة الحسابات ← قائمة الدخل)", "Sales and profit — from the ledger for the same period (same as Accounting → Income statement)")}</span>
              <span className="num">{from} → {to}</span>
            </div>
            <div className="mb-2 grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Stat label={t("إيراد المبيعات (4000)", "Sales revenue (4000)")} value={money(L("4000"))} id="rep.5" />
              <Stat label={t("مرتجع مبيعات عربيات (4100)", "Car sales returns (4100)")} value={money(L("4100"))} id="rep.6" />
              <Stat label={t("غرامات وإلغاءات (4900)", "Penalties & cancellations (4900)")} value={money(L("4900"))} id="rep.7" />
              <Stat label={t("إيراد استرجاع عربيات (4950)", "Car buyback income (4950)")} value={money(L("4950"))} id="rep.8" />
            </div>
            <div className="mb-2 grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Stat label={t("صافي المبيعات", "Net sales")} value={money(inc.data.revenue)} id="rep.9" />
              <Stat label={t("تكلفة البضاعة", "Cost of goods")} value={money(inc.data.cogs)} id="rep.10" />
              <Stat label={t("المصروفات", "Expenses")} value={money(inc.data.operating_expenses)} id="rep.11" />
              <Stat label={t("صافي الربح", "Net profit")} value={money(inc.data.net_profit)} tone={Number(inc.data.net_profit) >= 0 ? "ok" : "bad"} />
            </div>
            <div className="mb-4 rounded-xl border border-line bg-panel2 px-3 py-2 text-[11.5px] font-bold text-mute" data-sales-gap>
              {t(`صافي المبيعات = 4000 + 4100 + 4900 + 4950 · تكلفة البضاعة = 5000 + 5100 + 5210 · صافي الربح = صافي المبيعات − تكلفة البضاعة − المصروفات. إيراد بنود الفواتير ${money(invLines)} والفرق ${money(gap)} عن قيود الإيراد: عقود تقسيط مسجلة بقيود من غير بنود فاتورة، وعكوس بيع ملغية.`,
                 `Net sales = 4000 + 4100 + 4900 + 4950 · cost = 5000 + 5100 + 5210 · net profit = net sales − cost − expenses. Invoice lines revenue is ${money(invLines)}, ${money(gap)} below the ledger revenue: instalment contracts posted by journal without invoice lines, and reversed sales.`)}
            </div>
          </>
        );
      })()}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title={t("المبيعات بالشهر", "Sales by month")}><Table head={[t("الشهر", "Month"), t("الفواتير", "Invoices"), t("المبيعات", "Sales")]}>{(mon.data ?? []).map((m) => <tr key={m.month}><Td><span className="num">{monthAr(m.month)}</span></Td><Td>{num(m.invoices)}</Td><Td><span className="num">{amt(m.revenue)}</span></Td></tr>)}</Table></Card>
        <Card title={t("الأكثر مبيعًا", "Top products")}><Table head={[t("الكود", "SKU"), t("الكمية", "Qty"), t("المبيعات", "Sales")]}>{(top.data ?? []).map((m) => <tr key={m.sku}><Td><span className="num text-xs">{m.sku}</span></Td><Td>{num(m.qty)}</Td><Td><span className="num">{amt(m.revenue)}</span></Td></tr>)}</Table></Card>
      </div>
    </Page>);
}

/** الحاجز المالي: الشاشة دي بتتعرض بس لو الصلاحية موجودة، وإلا «مالكش صلاحية». */
/** «2026-12» -> «12/2026» (لو الشهر مش معروف بيرجع زي ما هو). مفيش أرقام إنجليزية جوه الشاشة. */
function monthAr(ym: string) {
  const m = /^(\d{4})-(\d{2})$/.exec(String(ym ?? ""));
  return m ? `${m[2]}/${m[1]}` : String(ym ?? "");
}

export default function Reports() {
  return <Guard perm="reports.view" what={{ ar: "التقارير", en: "reports" }}><ReportsBody /></Guard>;
}
