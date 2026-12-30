"use client";
// مشتريات العربيات: كل عربية دخلت المعرض — مين باعها، إمتى، بسعر كام، ومصاريفها، وإجمالي كلفتها.
// الأرقام من نفس /cars/vehicles اللي ملف العربية وقايمة العربيات بيقروا منه، مفيش حساب تاني.
import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { day, money, num } from "@/lib/format";
import { Btn, Card, Page, Spinner, Stat, Table, Td, useAsync } from "@/components/ui";

type Car = {
  product_id: number; name: string; code: string; status: string;
  seller_name?: string | null; seller_kind?: string | null;
  arrived_on?: string | null; car_kind?: string;
  cost: number; expenses_total: number; capitalised: number; total_cost: number;
  purchase_price?: number; status_label?: string | null; display_name?: string | null;
};

function PurchasesBody() {
  const { t, can } = useApp();
  const router = useRouter();
  const [q, setQ] = useState("");
  const list = useAsync<{ vehicles: Car[] }>(() => api("cars/vehicles"), []);
  const cars = useMemo(() => list.data?.vehicles ?? [], [list.data]);
  const rows = useMemo(() => {
    const s = q.trim().toLowerCase();
    const all = [...cars].sort((a, b) => (b.arrived_on ?? "").localeCompare(a.arrived_on ?? ""));
    if (!s) return all;
    return all.filter((c) => [c.name, c.code, c.seller_name ?? ""].some((v) => v.toLowerCase().includes(s)));
  }, [cars, q]);

  // سعر الشراء من ملف العربية نفسه (purchase_price) — مش من فواتير التوريد.
  // «cost» في /cars/vehicles بيتحسب من بنود فواتير التوريد بس، وعربية اتسجلت شراء من غير فاتورة
  // كانت بتطلع بصفر هنا وفي كارت الإجمالي. المصاريف = المرسملة + الجارية، والكلفة = الشراء + الاتنين.
  const boughtPrice = (c: Car) => Number(c.purchase_price ?? c.cost ?? 0);
  const boughtExp = (c: Car) => Number(c.expenses_total ?? 0) + Number(c.capitalised ?? 0);
  const boughtCost = (c: Car) => boughtPrice(c) + boughtExp(c);

  const bought = cars.length;
  const price = cars.reduce((a, c) => a + boughtPrice(c), 0);
  const exp = cars.reduce((a, c) => a + boughtExp(c), 0);
  const total = cars.reduce((a, c) => a + boughtCost(c), 0);
  const sellerOf = (c: Car) => c.seller_name?.trim() || (c.seller_kind ? t("مسجل بالنوع بس", "kind only") : t("مش مسجل", "not recorded"));

  return (
    <Page fill title={t("مشتريات العربيات", "Car purchases")} sub={t("كل عربية دخلت المعرض: اللي باعها، التاريخ، سعر الشراء، المصاريف، وإجمالي الكلفة", "Every car that came in: seller, date, purchase price, expenses and total cost")}
      action={<div className="flex flex-wrap gap-2">
        <Btn kind="accent" size="sm" onClick={() => router.push("/cars/purchase")}>{t("+ شراء عربية", "+ Buy a car")}</Btn>
        <Btn kind="ghost" size="sm" onClick={() => router.push("/cars")}>{t("قايمة العربيات", "Cars list")}</Btn>
      </div>}>
      {!list.data ? <Spinner /> : (
        <>
          <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label={t("عربيات مشتراة", "Cars bought")} value={`${num(bought)} ${t("عربية", "cars")}`} />
            <Stat label={t("إجمالي سعر الشراء", "Purchase price total")} value={money(price)} />
            <Stat label={t("المصاريف", "Expenses")} value={money(exp)} />
            <Stat label={t("إجمالي الكلفة", "Total cost")} value={money(total)} />
          </div>
          <Card className="flex flex-1 flex-col" title={t("سجل الشراء", "Purchase record")} action={
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("ابحث بالعربية أو الكود أو اللي باع", "Search car, code or seller")}
              className="h-9 w-56 rounded-full border border-line bg-bg px-3 text-[12px] font-bold outline-none placeholder:text-mute" />
          }>
            {rows.length === 0 ? (
              <div className="py-10 text-center text-[12.5px] font-bold text-mute">{t("مفيش عربيات مطابقة", "No matching cars")}</div>
            ) : (
              <Table head={[t("العربية", "Car"), t("اللي باع", "Seller"), t("تاريخ الشراء", "Purchase date"),
                             t("سعر الشراء", "Purchase price"), t("المصاريف", "Expenses"), t("إجمالي الكلفة", "Total cost"), t("الحالة", "Status")]}>
                {rows.map((c) => (
                  <tr key={c.product_id} className="cursor-pointer hover:bg-panel2" onClick={() => router.push(`/cars/${c.product_id}`)}>
                    <Td><span className="font-bold">{c.display_name || c.name}</span><span className="ms-2 text-[10.5px] text-mute">· {c.code}</span></Td>
                    <Td className="text-[11.5px]">{sellerOf(c)}</Td>
                    <Td className="num text-[11.5px]">{c.arrived_on ? day(c.arrived_on) : "—"}</Td>
                    <Td className="num">{money(boughtPrice(c))}</Td>
                    <Td className="num">{money(boughtExp(c))}</Td>
                    <Td className="num font-bold">{money(boughtCost(c))}</Td>
                    <Td className="whitespace-nowrap px-3 text-[11.5px]">{c.status_label || c.status}</Td>
                  </tr>
                ))}
              </Table>
            )}
            {/* سطر الإجمالي: مثبّت في آخر الكارت — الفراغ اللي فوقه بقى مساحة جدول طبيعية،
                والإجمالي في مكانه اللي القارئ بيتوقعه (آخر صف) مش كارت لوحده فوق. */}
            <div className="mt-auto flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-t border-line pt-3 text-[12.5px]">
              <span className="font-black text-ink">{t("إجمالي", "Total")}</span>
              <span className="font-bold text-mute">{num(bought)} {t("عربية", "cars")}</span>
              <span className="text-mute">{t("سعر الشراء", "Purchase price")}: <b className="num font-black text-ink">{money(price)}</b></span>
              <span className="text-mute">{t("المصاريف", "Expenses")}: <b className="num font-black text-ink">{money(exp)}</b></span>
              <span className="text-mute">{t("إجمالي الكلفة", "Total cost")}: <b className="num font-black text-ink">{money(total)}</b></span>
            </div>
          </Card>
        </>
      )}
    </Page>
  );
}

export default function CarPurchasesPage() {
  return <PurchasesBody />;
}
