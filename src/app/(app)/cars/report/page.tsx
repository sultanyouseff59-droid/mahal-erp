"use client";
// تقرير المعرض: إيه اللي اتباع وبكام وقعد كام يوم، وإيه اللي راكد بيأكل رأس المال، والورق اللي
// قرب ينتهي. أرقام من نفس التكلفة الحقيقية اللي في ملف العربية — مفيش حساب تاني.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { moneyInt as money, num } from "@/lib/format";
import { Card, Page, Table, Td, cx, useAsync } from "@/components/ui";
import CarsAdminActions from "@/components/CarsAdminActions";

type Sold = { product_id: number; name: string; plate_no: string | null; bought_on: string | null;
  sold_on: string | null; days_on_lot: number | null; price: number; cost: number; profit: number; invoice: string };
type Lot = { product_id: number; name: string; plate_no: string | null; status_label: string;
  days_on_lot: number | null; real_cost: number; asking_price: number; expected_profit: number | null };
type Report = {
  summary: { on_lot: number; capital: number; expected_profit: number; sold_count: number;
    realised_profit: number; avg_days_to_sell: number | null };
  sold: Sold[];
  stagnant: (Lot & { bucket: number })[];
  stagnant_counts: Record<string, number>;
};
type Alert = { product_id: number; car: string; kind: string; expires_on: string; days_left: number; expired: boolean };

const ORANGE = { "--accent": "249 115 22" } as React.CSSProperties;

export default function ShowroomReport() {
  const { t } = useApp();
  const router = useRouter();
  const rep = useAsync<Report>(() => api("cars/report"), []);
  const alerts = useAsync<{ documents: Alert[] }>(() => api("cars/alerts", { query: { days: 60 } }), []);
  const s = rep.data?.summary;

  return (
    <div style={ORANGE}>
      <Page title={t("تقرير المعرض", "Showroom report")}
        sub={t("كل عربية كسبت كام وقعدت كام يوم، وإيه اللي راكد", "What each car made, how long it took, and what is sitting still")}
        action={<div className="flex flex-wrap items-center gap-2">
          <CarsAdminActions />
          <Link href="/cars" className="rounded-xl border border-line px-4 py-2.5 text-sm font-bold hover:bg-panel2">
            → {t("قايمة العربيات", "Cars list")}</Link>
        </div>}>
        <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <Tile label={t("عربيات في المعرض", "On the lot")} value={num(s?.on_lot ?? 0)} />
          <Tile label={t("رأس المال المحبوس", "Capital tied up")} value={money(s?.capital ?? 0)} />
          <Tile label={t("ربح متوقع", "Expected profit")} value={money(s?.expected_profit ?? 0)} tone="ok" />
          <Tile label={t("عربيات اتباعت", "Cars sold")} value={num(s?.sold_count ?? 0)} />
          <Tile label={t("ربح محقق", "Realised profit")} value={money(s?.realised_profit ?? 0)} tone="ok" />
          <Tile label={t("متوسط أيام البيع", "Avg days to sell")}
            value={s?.avg_days_to_sell === null || s?.avg_days_to_sell === undefined ? "—" : num(s.avg_days_to_sell)} />
        </div>

        <Card className="mb-4" title={t("العربيات المباعة", "Sold cars")}>
          {(rep.data?.sold.length ?? 0) === 0
            ? <p className="text-sm text-mute">{t("مفيش عربيات اتباعت لسه.", "No cars sold yet.")}</p>
            : <Table head={[t("العربية", "Car"), t("اللوحة", "Plate"), t("فاتورة", "Invoice"), t("اتشترت", "Bought"),
              t("اتباعت", "Sold"), t("أيام في المعرض", "Days on lot"), t("سعر البيع", "Price"),
              t("التكلفة الحقيقية", "Real cost"), t("الربح الفعلي", "Actual profit")]}>
              {(rep.data?.sold ?? []).map((r) => (
                <tr key={r.product_id} className="cursor-pointer hover:bg-panel2" onClick={() => router.push(`/cars/${r.product_id}`)}>
                  <Td>{r.name}</Td><Td>{r.plate_no || ""}</Td><Td>{r.invoice}</Td>
                  <Td>{r.bought_on ? dmy(r.bought_on) : "—"}</Td><Td>{r.sold_on ? dmy(r.sold_on) : "—"}</Td>
                  <Td>{r.days_on_lot ?? "—"}</Td><Td>{money(r.price)}</Td><Td>{money(r.cost)}</Td>
                  <Td className={r.profit < 0 ? "text-bad" : "text-accent"}>{money(r.profit)}</Td>
                </tr>
              ))}
            </Table>}
        </Card>

        <Card className="mb-4" title={t("عربيات راكدة", "Cars sitting still")}
          action={<span className="text-[11px] text-mute">
            {t("أكتر من 30 يوم", "Over 30 days")}: {num(rep.data?.stagnant_counts["30"] ?? 0)} · 60: {num(rep.data?.stagnant_counts["60"] ?? 0)} · 90: {num(rep.data?.stagnant_counts["90"] ?? 0)}
          </span>}>
          {(rep.data?.stagnant.length ?? 0) === 0
            ? <p className="text-sm text-mute">{t("مفيش عربية واقفة أكتر من 30 يوم.", "No car has been sitting for more than 30 days.")}</p>
            : <Table head={[t("العربية", "Car"), t("اللوحة", "Plate"), t("الحالة", "Status"),
              t("أيام في المعرض", "Days"), t("التكلفة الحقيقية", "Real cost"), t("سعر البيع المطلوب", "Asking"), t("الربح المتوقع", "Expected profit")]}>
              {(rep.data?.stagnant ?? []).map((r) => (
                <tr key={r.product_id} className="cursor-pointer hover:bg-panel2" onClick={() => router.push(`/cars/${r.product_id}`)}>
                  <Td><span className="flex items-center gap-2">
                    <span className={cx("rounded-md px-1.5 py-0.5 text-[10px] font-bold",
                      r.bucket >= 90 ? "bg-bad/20 text-bad" : r.bucket >= 60 ? "bg-warn/20 text-warn" : "bg-accent/20 text-accent")}>
                      {r.bucket}+</span>{r.name}</span></Td>
                  <Td>{r.plate_no || ""}</Td><Td>{r.status_label}</Td><Td>{r.days_on_lot ?? "—"}</Td>
                  <Td>{money(r.real_cost)}</Td>
                  <Td>{r.asking_price > 0 ? money(r.asking_price) : "—"}</Td>
                  <Td className={r.expected_profit === null ? "" : r.expected_profit < 0 ? "text-bad" : "text-accent"}>
                    {r.expected_profit === null ? "—" : money(r.expected_profit)}</Td>
                </tr>
              ))}
            </Table>}
        </Card>

        <Card title={t("رخص وتأمين قرب تنتهي", "Licences and insurance expiring")}>
          {(alerts.data?.documents.length ?? 0) === 0
            ? <p className="text-sm text-mute">{t("مفيش ورق قرب ينتهي في الستين يوم الجايين.", "Nothing expires in the next 60 days.")}</p>
            : <ul className="divide-y divide-line/60 text-sm">
              {(alerts.data?.documents ?? []).map((d) => (
                <li key={`${d.product_id}-${d.kind}-${d.expires_on}`} className="flex items-center justify-between py-1.5">
                  <span>{d.car} · {d.kind}</span>
                  <span className={cx("num font-bold", d.expired ? "text-bad" : d.days_left <= 30 ? "text-warn" : "text-mute")}>
                    {dmy(d.expires_on)} · {d.expired ? t("منتهي", "expired") : `${num(d.days_left)} ${t("يوم", "days")}`}
                  </span>
                </li>
              ))}
            </ul>}
        </Card>
      </Page>
    </div>
  );
}

const dmy = (iso?: string | null) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? "");
  return m ? `${m[3]}/${m[2]}/${m[1]}` : (iso || "—");
};

function Tile({ label, value, tone }: { label: string; value: string; tone?: "ok" | "bad" }) {
  return <div className="rounded-2xl border border-line bg-panel p-4">
    <div className="text-xs font-semibold text-mute">{label}</div>
    <div className={cx("num mt-1 text-lg font-extrabold", tone === "ok" && "text-accent", tone === "bad" && "text-bad")}>{value}</div>
  </div>;
}
