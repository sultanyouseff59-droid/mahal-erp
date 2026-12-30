"use client";
/* صفقة استبدال — المراحل ٣ و٤: تقييم عربية العميل، اختيار عربية المعرض، وحساب الفرق.
   الصفقة لحد هنا بيانات بس: صفر حركة مخزون وصفر قيد محاسبي. الإتمام (فاتورة البيع +
   شراء عربية العميل) هو المرحلة اللي بعدها. */
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, friendly } from "@/lib/api";
import { useUndoState } from "@/lib/undo";
import { useApp } from "@/lib/ctx";
import { Btn, Card, Field, Input, Page, Table, Td, cx, useAsync } from "@/components/ui";

type Diff = { showroom_price: number; customer_car_value: number | null; amount: number | null;
  payable_by_customer: number | null; customer_due: number | null } | null;
type Show = { product_id: number; name: string; code: string; status: string; price: number;
  real_cost: number; expected_profit: number; sale_block?: string | null } | null;
type Deal = {
  id: number; number: string; status: string; status_ar: string;
  customer_name: string | null; customer_phone: string | null;
  car_brand: string | null; car_model: string | null; car_year: number | null; car_color: string | null;
  chassis_no: string | null; engine_no: string | null; plate_no: string | null; odometer_km: number | null;
  licence_status: string | null; licence_expires_on?: string | null; notes: string | null;
  showroom: Show; difference: Diff;
  photos?: { id: number; image: string }[]; documents?: { id: number; kind: string }[];
  valuation: { items: Record<string, string> | null; requested_price: number | null; valuation_price: number | null;
    repair_estimate: number | null; approved_price: number | null; approved_by_id: number | null; approved_at: string | null };
};
type Car = { product_id: number; name: string; code: string; status_label?: string; asking_price?: number;
  eligible?: boolean; sale_block?: string | null };

const ITEMS: [string, string, string][] = [
  ["motor", "الموتور والفتيس", "Engine and gearbox"], ["chassis", "الشاسيه والهيكل", "Chassis and body"],
  ["paint", "الدهان", "Paint"], ["suspension", "العفشة والفرامل", "Suspension and brakes"],
  ["electric", "الكهربا والتكييف", "Electrical and AC"], ["docs", "المستندات والرخصة", "Papers and licence"],
];
const STATES: [string, string, string][] = [["ok", "سليم", "Fine"], ["warn", "يحتاج إصلاح", "Needs work"], ["bad", "عيب كبير", "Major"]];

export default function ExchangeDealPage({ params }: { params: { id: string } }) {
  const { t, can, toast, err } = useApp();
  const id = Number(params.id);
  const mayEdit = can("cars.update");
  const mayApprove = can("cars.approve");
  const deal = useAsync<Deal>(() => api<Deal>(`cars/exchanges/${id}`), [id]);
  // /cars/sellable بيرجّع {vehicles: [...]} مش مصفوفة — القراية الغلط كانت بتوقع الصفحة
  const cars = useAsync<{ vehicles: Car[] }>(() => api<{ vehicles: Car[] }>("cars/sellable"), []);
  const d = deal.data;

  const [items, setItems] = useState<Record<string, string>>({});
  const [requested, setRequested] = useState("");
  const [valuation, setValuation] = useState("");
  const [repair, setRepair] = useState("");
  const [approved, setApproved] = useState("");
  const [approveErr, setApproveErr] = useState("");
  // مرحلة العميل: بحث في ملف عملاء المعرض + إضافة عميل جديد من نفس الشاشة (قرار سلطان)
  const [custQ, setCustQ] = useState("");
  const [custHits, setCustHits] = useState<{ id: number; name: string; phone: string | null }[]>([]);
  const [custNew, setCustNew] = useState({ name: "", phone: "" });
  const [custMsg, setCustMsg] = useState("");
  async function searchCustomers(text: string) {
    setCustQ(text); setCustMsg("");
    if (text.trim().length < 2) { setCustHits([]); return; }
    try { const r = await api<any>(`cars/customers/search?q=${encodeURIComponent(text.trim())}`);
      setCustHits((r.customers ?? []).slice(0, 8).map((c: any) => ({ id: c.customer_id ?? c.id, name: c.name, phone: c.phone })));
    } catch { setCustHits([]); }
  }
  async function linkCustomer(id: number | null, name: string, phone: string | null) {
    try {
      await api(`cars/exchanges/${id}/customer`, { method: "PATCH", body: { customer_id: id, customer_name: name, customer_phone: phone } });
      setCustMsg(t("اتربط العميل بالاستبدال", "Customer linked to the exchange")); deal.reload();
    } catch (e) { setCustMsg(friendly(e)); }
  }
  async function addCustomer() {
    if (custNew.name.trim().length < 2) { setCustMsg(t("اكتب اسم العميل", "Type the customer name")); return; }
    try {
      const made = await api<any>("cars/customers", { method: "POST",
        body: { name: custNew.name.trim(), phone: custNew.phone.trim() || null } });
      await linkCustomer(made.id ?? null, custNew.name.trim(), custNew.phone.trim() || null);
      setCustNew({ name: "", phone: "" }); setCustHits([]); setCustQ("");
    } catch (e) { setCustMsg(friendly(e)); }
  }
  const [busy, setBusy] = useState(false);
  const [pick, setPick] = useState("");
  // بيانات عربية العميل (المرحلة ٢): بتتحفظ بـPUT /cars/exchanges/{id}
  const [car, setCar] = useState<any>({
    car_brand: "", car_model: "", car_year: "", car_color: "", chassis_no: "",
    engine_no: "", plate_no: "", odometer_km: "", licence_status: "" });

  const [carErr, setCarErr] = useState("");
  // الرخصة: الحالة وتاريخ الانتهاء — وتنبيه لو قربت تنتهي (٣٠ يوم)
  const [licence, setLicence] = useState({ status: "", expires: "" });
  const [mediaMsg, setMediaMsg] = useState("");
  // صور عربية العميل ومستنداتها: بتترفع كـdata URL على المسارين الموجودين في السيرفر
  const pickPhoto = async (file: File) => {
    try {
      const data = await new Promise<string>((res, rej) => {
        const r = new FileReader(); r.onload = () => res(String(r.result)); r.onerror = () => rej(new Error("read")); r.readAsDataURL(file);
      });
      await api(`cars/exchanges/${id}/photos`, { method: "POST", body: { image: data } });
      setMediaMsg(t("اتضافت الصورة", "Photo added")); deal.reload();
    } catch (e) { setMediaMsg(friendly(e)); }
  };
  const addDoc = async (file: File, kind: string) => {
    try {
      const data = await new Promise<string>((res, rej) => {
        const r = new FileReader(); r.onload = () => res(String(r.result)); r.onerror = () => rej(new Error("read")); r.readAsDataURL(file);
      });
      await api(`cars/exchanges/${id}/documents`, { method: "POST", body: { kind, image: data } });
      setMediaMsg(t("اتضاف المستند", "Document added")); deal.reload();
    } catch (e) { setMediaMsg(friendly(e)); }
  };
  const [valErr, setValErr] = useState("");
  // إتمام الاستبدال: طريقة سداد الفرق + حالة التنفيذ
  const [payMethod, setPayMethod] = useState("cash");
  const [completeErr, setCompleteErr] = useState("");
  const [done, setDone] = useState<{ invoice?: string | number | null } | null>(null);
  // رصيد الخزينة: لو المعرض هيدفع فرق للعميل، التحذير يبان قبل الإتمام مش بعده
  const [cash, setCash] = useState<number | null>(null);
  useEffect(() => {
    let live = true;
    void (async () => {
      try {
        const r = await api<{ accounts: { balance: string; is_active: boolean }[] }>("treasury/accounts");
        if (!live) return;
        const t0 = r.accounts.filter((a) => a.is_active).reduce((sum, a) => sum + Number(a.balance || 0), 0);
        setCash(Number.isFinite(t0) ? t0 : null);
      } catch { if (live) setCash(null); }
    })();
    return () => { live = false; };
  }, []);

  useEffect(() => {
    if (!d) return;
    setItems(d.valuation.items ?? {});
    setRequested(d.valuation.requested_price != null ? String(d.valuation.requested_price) : "");
    setValuation(d.valuation.valuation_price != null ? String(d.valuation.valuation_price) : "");
    setRepair(d.valuation.repair_estimate != null ? String(d.valuation.repair_estimate) : "");
    setApproved(d.valuation.approved_price != null ? String(d.valuation.approved_price) : "");
    setLicence({ status: d.licence_status ?? "", expires: d.licence_expires_on ?? "" });
    setCar({ car_brand: d.car_brand ?? "", car_model: d.car_model ?? "", car_year: d.car_year ? String(d.car_year) : "",
      car_color: d.car_color ?? "", chassis_no: d.chassis_no ?? "", engine_no: d.engine_no ?? "",
      plate_no: d.plate_no ?? "", odometer_km: d.odometer_km != null ? String(d.odometer_km) : "",
      licence_status: d.licence_status ?? "" });
  }, [d]);

  const money = (v: number | null | undefined) =>
    v == null ? "—" : Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 });

  async function run(fn: () => Promise<void>) { setBusy(true); try { await fn(); } catch (e) { err(e); } finally { setBusy(false); } }

  const saveValuation = () => run(async () => {
    setValErr("");
    try {
      await api(`cars/exchanges/${id}/valuation`, { method: "PATCH", body: {
        items, requested_price: requested ? Number(requested) : null,
        valuation_price: valuation ? Number(valuation) : null,
        repair_estimate: repair ? Number(repair) : null } });
    } catch (e) {
      // تعديل التقييم بعد الاعتماد: السيرفر بيرفضه — والرسالة بتفضل مكتوبة على الشاشة
      setValErr(friendly(e)); return;
    }
    toast(t("اتحفظ التقييم", "Valuation saved"), "ok"); deal.reload();
  });

  const pickCar = () => run(async () => {
    if (!pick) { toast(t("اختار عربية من قايمة المعرض", "Pick a car from the showroom"), "bad"); return; }
    await api(`cars/exchanges/${id}/showroom-car`, { method: "PATCH", body: { product_id: Number(pick) } });
    toast(t("اترتبطت عربية المعرض بالصفقة", "Showroom car linked"), "ok"); deal.reload();
  });

  const saveCar = () => run(async () => {
    setCarErr("");
    if (car.car_brand.trim().length < 2 || car.car_model.trim().length < 2) {
      setCarErr(t("ماركة وموديل عربية العميل إلزاميين — عربية من غيرهم مش عربية في عقد",
        "Brand and model are required - a car without them is not a car in a contract")); return;
    }
    if (car.chassis_no.trim().length < 4) {
      setCarErr(t("رقم الشاسيه مطلوب", "Chassis number is required")); return;
    }
    try {
      await api(`cars/exchanges/${id}`, { method: "PUT", body: {
        car_brand: car.car_brand.trim(), car_model: car.car_model.trim(),
        car_year: car.car_year ? Number(car.car_year) : null, car_color: car.car_color.trim() || null,
        chassis_no: car.chassis_no.trim(), engine_no: car.engine_no.trim() || null,
        plate_no: car.plate_no.trim() || null,
        odometer_km: car.odometer_km ? Number(car.odometer_km) : null,
        licence_status: car.licence_status.trim() || null } });
    } catch (e) {
      // رفض السيرفر بيبان مكتوب على الشاشة — مش توست بيطير
      setCarErr(friendly(e)); return;
    }
    toast(t("اتحفظت بيانات عربية العميل", "Customer car saved"), "ok"); deal.reload();
  });

  const cancelDeal = () => run(async () => {
    if (!window.confirm(t("تلغي الصفقة؟ الحجز على عربية المعرض هيتفك والعربية ترجع للبيع.",
      "Cancel the deal? The showroom car's hold is released and the car goes back for sale."))) return;
    await api(`cars/exchanges/${id}/cancel`, { method: "POST", body: { reason: null } });
    toast(t("اتلغت الصفقة والحجز اتفك", "Deal cancelled and the hold released"), "ok"); deal.reload();
  });

  const reopenDeal = () => run(async () => {
    // صفقة معتمدة = عربية محجوزة: الرجوع مسودة بيفك الحجز ويسيبها لعميل تاني — لازم تأكيد
    if (d?.status === "approved" && !window.confirm(t("الصفقة معتمدة ومربوطة بعربية محجوزة — ترجعها مسودة؟ الحجز هيتفك.",
      "This deal is approved and holds a reserved car - send it back to draft? The hold will be released."))) return;
    await api(`cars/exchanges/${id}/reopen`, { method: "POST" });
    toast(t("رجعت الصفقة مسودة والحجز اتفك", "Back to draft, hold released"), "ok"); deal.reload();
  });

  const completeDeal = () => run(async () => {
    setCompleteErr("");
    if (!window.confirm(t("إتمام الاستبدال؟ هتتعمل فاتورة بيع عربية المعرض وتدخل عربية العميل المخزون، ومش هينفع يتعدل بعد كده.",
      "Complete the exchange? The showroom car is invoiced, the customer's car enters stock, and nothing can be edited afterwards."))) return;
    try {
      const r = await api<{ sale?: { deal?: { invoice_id?: number; number?: string } } }>(
        `cars/exchanges/${id}/complete`, { method: "POST", body: { pay_method: payMethod } });
      setDone({ invoice: r.sale?.deal?.number ?? r.sale?.deal?.invoice_id ?? null });
      toast(t("اتمم الاستبدال", "Exchange completed"), "ok");
      deal.reload();
    } catch (e) { setCompleteErr(friendly(e)); }
  });

  const approve = () => run(async () => {
    setApproveErr("");
    try {
      await api(`cars/exchanges/${id}/approve`, { method: "POST",
        body: { approved_price: approved ? Number(approved) : null } });
    } catch (e) {
      // سبب الرفض بيتكتب على الشاشة بنص السيرفر: «الفحص ناقص…» أو «مش معاك صلاحية الاعتماد»
      setApproveErr(friendly(e)); return;
    }
    toast(t("اتعتمد سعر شراء عربية العميل", "Customer car price approved"), "ok"); deal.reload();
  });

  if (deal.error) return <Page title={t("صفقة استبدال", "Exchange deal")}><Card>
    <p className="text-sm font-bold text-bad">{friendly(deal.error)}</p>
    <Link className="mt-2 inline-block text-xs font-bold underline" href="/cars/exchanges">{t("رجوع للقايمة", "Back to the list")}</Link>
  </Card></Page>;
  if (!d) return <Page title={t("صفقة استبدال", "Exchange deal")}><Card><p className="text-sm text-mute">…</p></Card></Page>;

  const diff = d.difference;
  const locked = d.status === "completed" || d.status === "cancelled";

  return (
    <Page title={`${t("استبدال", "Exchange")} ${d.number}`} sub={`${d.customer_name ?? "—"} · ${d.status_ar}`}
      data-ex-status={d.status}
      action={<div className="flex items-center gap-2">
        {!locked && mayEdit && <Btn kind="danger" onClick={cancelDeal} disabled={busy} data-ex-cancel>{t("إلغاء الصفقة", "Cancel the deal")}</Btn>}
        {d.status === "approved" && mayEdit && <Btn kind="ghost" onClick={reopenDeal} disabled={busy} data-ex-reopen>{t("رجوع مسودة", "Back to draft")}</Btn>}
        <Link href="/cars/exchanges" className="text-xs font-bold underline">{t("كل الصفقات", "All deals")}</Link>
      </div>}>
      <Card title={t("العميل", "Customer")} className="mb-3">
        <div data-ex-customer className="grid gap-2 sm:grid-cols-2">
          <Field label={t("دور في ملف العملاء", "Search the customer file")}>
            <Input value={custQ} data-ex-cust-search placeholder={t("اسم أو تليفون…", "Name or phone…")}
              onChange={(e) => void searchCustomers(e.target.value)} />
          </Field>
          <div className="text-[12.5px] font-bold text-ink">
            {t("العميل الحالي", "Current customer")}: <b data-ex-cust-current>{d.customer_name || "—"}</b>
            {d.customer_phone ? <span className="text-mute"> · {d.customer_phone}</span> : null}
          </div>
        </div>
        {custHits.length > 0 && (
          <div className="mt-2 divide-y divide-line rounded-xl border border-line">
            {custHits.map((c) => (
              <button key={c.id ?? c.name} data-ex-cust-hit={c.name} className="flex w-full items-center justify-between px-3 py-2 text-[12.5px] font-bold hover:bg-panel2"
                onClick={() => void linkCustomer(c.id ?? null, c.name, c.phone)}>
                <span>{c.name}</span><span className="text-mute">{c.phone || ""}</span>
              </button>))}
          </div>)}
        <div className="mt-2 grid gap-2 sm:grid-cols-3">
          <Field label={t("عميل جديد — الاسم", "New customer - name")}>
            <Input value={custNew.name} data-ex-cust-name onChange={(e) => setCustNew({ ...custNew, name: e.target.value })} /></Field>
          <Field label={t("التليفون", "Phone")}>
            <Input value={custNew.phone} dir="ltr" data-ex-cust-phone onChange={(e) => setCustNew({ ...custNew, phone: e.target.value })} /></Field>
          <div className="flex items-end">
            <Btn kind="soft" data-ex-cust-add disabled={!mayEdit} onClick={() => void addCustomer()}>
              {t("إضافة وربط", "Add and link")}</Btn>
          </div>
        </div>
        {custMsg && <div data-ex-cust-msg className="mt-2 rounded-xl bg-panel2 px-3 py-2 text-[12px] font-bold text-mute">{custMsg}</div>}
      </Card>

      {licence.expires && (() => {
        const days = Math.ceil((new Date(licence.expires + "T00:00:00").getTime() - Date.now()) / 86400000);
        if (days > 30) return null;
        return <div data-ex-licence-warn className="mb-3 rounded-xl border border-warn/40 bg-warn/10 px-3 py-2 text-[12.5px] font-bold text-warn">
          {days < 0 ? t(`رخصة عربية العميل منتهية من ${Math.abs(days)} يوم — جدّدها قبل العقد`, `Customer car licence expired ${Math.abs(days)} days ago - renew it before the contract`)
            : t(`رخصة عربية العميل بتنتهي بعد ${days} يوم — راجعها قبل العقد`, `Customer car licence expires in ${days} days - check it before the contract`)}
        </div>;
      })()}
      <div className="grid gap-3 lg:grid-cols-2">
        <Card title={t("عربية العميل", "Customer car")}>
          {(!d.car_brand || !d.car_model) && <p className="mb-2 text-sm font-bold text-warn" data-ex-car-empty>
            {t("لسه ما اتسجلتش — اكتب ماركة وموديل وشاسيه عربية العميل الأول", "Not recorded yet - enter the brand, model and chassis first")}</p>}
          <div className="grid gap-2 sm:grid-cols-2">
            <Field label={t("الماركة (إلزامي)", "Brand (required)")}>
              <Input value={car.car_brand} data-ex-brand disabled={!mayEdit || locked}
                onChange={(e) => setCar({ ...car, car_brand: e.target.value })} /></Field>
            <Field label={t("الموديل (إلزامي)", "Model (required)")}>
              <Input value={car.car_model} data-ex-model disabled={!mayEdit || locked}
                onChange={(e) => setCar({ ...car, car_model: e.target.value })} /></Field>
            <Field label={t("السنة", "Year")}>
              <Input inputMode="numeric" value={car.car_year} data-ex-year disabled={!mayEdit || locked}
                onChange={(e) => setCar({ ...car, car_year: e.target.value.replace(/[^0-9]/g, "").slice(0, 4) })} /></Field>
            <Field label={t("اللون", "Colour")}>
              <Input value={car.car_color} data-ex-color disabled={!mayEdit || locked}
                onChange={(e) => setCar({ ...car, car_color: e.target.value })} /></Field>
            <Field label={t("الشاسيه (إلزامي)", "Chassis (required)")}>
              <Input value={car.chassis_no} data-ex-chassis disabled={!mayEdit || locked}
                onChange={(e) => setCar({ ...car, chassis_no: e.target.value })} /></Field>
            <Field label={t("الموتور", "Engine no")}>
              <Input value={car.engine_no} data-ex-engine disabled={!mayEdit || locked}
                onChange={(e) => setCar({ ...car, engine_no: e.target.value })} /></Field>
            <Field label={t("اللوحة", "Plate")}>
              <Input value={car.plate_no} data-ex-plate disabled={!mayEdit || locked}
                onChange={(e) => setCar({ ...car, plate_no: e.target.value })} /></Field>
            <Field label={t("حالة الرخصة", "Licence status")}>
              <select value={licence.status} data-ex-licence-status disabled={!mayEdit || locked}
                onChange={(e) => setLicence({ ...licence, status: e.target.value })}
                className="w-full rounded-xl border border-line bg-field px-3 py-2.5 text-sm font-bold">
                <option value="">{t("—", "—")}</option>
                <option value="valid">{t("سارية", "Valid")}</option>
                <option value="expired">{t("منتهية", "Expired")}</option>
              </select></Field>
            <Field label={t("الرخصة تنتهي في", "Licence expires")}>
              <Input type="date" dir="ltr" value={licence.expires} data-ex-licence-expires disabled={!mayEdit || locked}
                onChange={(e) => setLicence({ ...licence, expires: e.target.value })} /></Field>
            <Field label={t("العداد (كم)", "Odometer")}>
              <Input inputMode="decimal" value={car.odometer_km} data-ex-odo disabled={!mayEdit || locked}
                onChange={(e) => setCar({ ...car, odometer_km: e.target.value.replace(/[^\d.]/g, "") })} /></Field>
          </div>
          <div className="mt-2 flex items-center justify-between gap-2">
            <span className="text-[11.5px] font-bold text-mute">{t("الموبايل", "Mobile")}: <b className="num text-ink">{d.customer_phone ?? "—"}</b></span>
            <Btn onClick={saveCar} disabled={busy || !mayEdit || locked} data-ex-save-car>{t("حفظ بيانات العربية", "Save the car")}</Btn>
          </div>
          {carErr && <p className="mt-2 rounded-lg border border-bad/40 bg-bad/10 px-2 py-1 text-xs font-bold text-bad" data-ex-car-error>{carErr}</p>}
        </Card>

        <Card title={t("الفحص والتقييم", "Inspection and valuation")}>
          <div className="grid gap-2 sm:grid-cols-2">
            {ITEMS.map(([k, ar, en]) => (
              <div key={k} className="flex items-center justify-between gap-2 rounded-xl border border-line bg-panel2 px-3 py-1.5">
                <span className="text-[12px] font-bold">{t(ar, en)}</span>
                <span className="flex gap-1">
                  {STATES.map(([v, a2, e2]) => (
                    <button key={v} type="button" disabled={!mayEdit || locked}
                      data-ex-item={`${k}:${v}`}
                      onClick={() => setItems({ ...items, [k]: v })}
                      className={cx("rounded-full px-2 py-[2px] text-[10.5px] font-bold",
                        items[k] === v ? (v === "ok" ? "bg-accent text-white" : v === "warn" ? "bg-warn text-white" : "bg-bad text-white")
                          : "bg-panel text-mute hover:text-ink")}>{t(a2, e2)}</button>))}
                </span>
              </div>))}
          </div>
          <div className="mt-3 grid gap-2 sm:grid-cols-3">
            <Field label={t("سعر طلبه العميل", "Customer asked")}>
              <Input inputMode="decimal" value={requested} data-ex-requested disabled={!mayEdit || locked}
                onChange={(e) => setRequested(e.target.value.replace(/[^\d.]/g, ""))} /></Field>
            <Field label={t("تقييم المعرض", "Showroom valuation")}>
              <Input inputMode="decimal" value={valuation} data-ex-valuation disabled={!mayEdit || locked}
                onChange={(e) => setValuation(e.target.value.replace(/[^\d.]/g, ""))} /></Field>
            <Field label={t("تقدير الإصلاح", "Repair estimate")}>
              <Input inputMode="decimal" value={repair} data-ex-repair disabled={!mayEdit || locked}
                onChange={(e) => setRepair(e.target.value.replace(/[^\d.]/g, ""))} /></Field>
          </div>
          {d.status !== "draft" && !locked && <p className="mt-2 text-[11.5px] font-bold text-warn" data-ex-val-locked>
            {t("التقييم اتقفل بعد ما الصفقة اتقدمت — تعديله محتاج «رجوع مسودة».",
               "The valuation is locked once the deal moves on - editing it needs \"Back to draft\".")}</p>}
          <div className="mt-2 flex justify-end">
            <Btn onClick={saveValuation} disabled={busy || !mayEdit || locked} data-ex-save-valuation>
              {t("حفظ التقييم", "Save the valuation")}</Btn>
          </div>
          {valErr && <p className="mt-2 rounded-lg border border-bad/40 bg-bad/10 px-2 py-1 text-xs font-bold text-bad" data-ex-val-error>{valErr}</p>}
        </Card>
      </div>

      <div className="mt-3 grid gap-3 lg:grid-cols-2">
        <Card title={t("عربية المعرض", "Showroom car")}>
          {d.showroom?.sale_block && <p className="mb-2 rounded-lg border border-bad/40 bg-bad/10 px-2 py-1 text-xs font-bold text-bad" data-ex-sale-block>
            {d.showroom.sale_block}</p>}
          {d.showroom ? <div className="text-[12px] font-bold text-mute">
            <div>{t("العربية", "Car")} <b className="text-ink">{d.showroom.name}</b> · <span className="num">{d.showroom.code}</span></div>
            <div className="mt-1 grid grid-cols-3 gap-1">
              <span>{t("سعر البيع", "Price")} <b className="num text-ink">{money(d.showroom.price)}</b></span>
              <span>{t("التكلفة", "Cost")} <b className="num text-ink">{money(d.showroom.real_cost)}</b></span>
              <span>{t("ربح متوقع", "Profit")} <b className="num text-accent">{money(d.showroom.expected_profit)}</b></span>
            </div>
          </div> : <p className="text-sm font-bold text-warn" data-ex-no-car>
            {t("لسه مفيش عربية معرض مرتبطة بالصفقة", "No showroom car linked yet")}</p>}
          {!locked && mayEdit && <div className="mt-3 flex flex-wrap items-end gap-2">
            <Field label={t("اختار عربية من المعرض", "Pick a showroom car")}>
              <select value={pick} onChange={(e) => setPick(e.target.value)} data-ex-car-pick
                className="min-w-[260px] rounded-xl border border-line bg-field px-3 py-2 text-sm font-bold">
                <option value="">—</option>
                {(cars.data?.vehicles ?? []).filter((c) => c.eligible).map((c) => (
                  <option key={c.product_id} value={c.product_id}>{c.code} — {c.name}</option>))}
              </select>
            </Field>
            <Btn kind="soft" onClick={pickCar} disabled={busy} data-ex-link-car>{t("اربط العربية", "Link the car")}</Btn>
          </div>}
        </Card>

        <Card title={t("فرق الاستبدال", "Exchange difference")}>
          {!diff ? <p className="text-sm text-mute">{t("اختار عربية المعرض وسجّل التقييم عشان الفرق يتحسب", "Pick the showroom car and save a valuation to compute it")}</p>
            : <Table head={[t("البند", "Item"), t("المبلغ", "Amount")]}>
              <tr><Td>{t("سعر عربية المعرض", "Showroom car price")}</Td><Td className="num">{money(diff.showroom_price)}</Td></tr>
              <tr><Td>{t("قيمة عربية العميل", "Customer car value")}</Td><Td className="num">{money(diff.customer_car_value)}</Td></tr>
              <tr data-ex-payable><Td className="font-black">{t("يدفعه العميل", "Customer pays")}</Td>
                <Td className="num font-black text-bad">{money(diff.payable_by_customer)}</Td></tr>
              <tr data-ex-due><Td className="font-black">{t("مستحق للعميل", "Owed to the customer")}</Td>
                <Td className="num font-black text-accent">{money(diff.customer_due)}</Td></tr>
            </Table>}
          {!locked && mayApprove && <div className="mt-3 flex flex-wrap items-end gap-2">
            <Field label={t("سعر الشراء المعتمد", "Approved purchase price")}>
              <Input inputMode="decimal" value={approved} data-ex-approved disabled={busy}
                onChange={(e) => setApproved(e.target.value.replace(/[^\d.]/g, ""))} /></Field>
            <Btn onClick={approve} disabled={busy} data-ex-approve>{t("اعتماد سعر عربية العميل", "Approve the customer car price")}</Btn>
            {approveErr && <div data-approve-error className="mt-2 rounded-xl border border-bad/40 bg-bad/10 px-3 py-2 text-[12px] font-bold text-bad">{approveErr}</div>}
          </div>}
          {d.valuation.approved_at && <p className="mt-2 text-[11.5px] font-bold text-ok" data-ex-approved-at>
            {t("معتمد", "Approved")} · <span dir="ltr">{d.valuation.approved_at.slice(0, 10)}</span></p>}
        </Card>
      </div>

      <Card className="mt-3" title={t("الإتمام", "Completion")}>
        {d.status === "completed" ? <div className="text-sm font-bold text-ok" data-ex-done>
          {t("الصفقة اكتملت — عربية المعرض اتباعت بفاتورة، وعربية العميل دخلت المخزون بتكلفتها المعتمدة.",
             "The deal is complete - the showroom car is invoiced and the customer's car is in stock at its approved cost.")}
        </div> : d.status !== "approved" ? <p className="text-sm font-bold text-mute" data-ex-complete-note>
          {t("الإتمام بيفتح بعد اعتماد سعر عربية العميل.",
             "Completion opens once the customer car price is approved.")}
        </p> : <div className="space-y-2">
          {d.showroom?.sale_block && <p className="rounded-lg border border-bad/40 bg-bad/10 px-2 py-1 text-xs font-bold text-bad" data-ex-complete-block>
            {t("الإتمام مقفول دلوقتي: ", "Completion is blocked right now: ")}{d.showroom.sale_block}</p>}
          <p className="text-[12px] font-bold text-mute">
            {t("الإتمام بيعمل حاجتين في صفقة واحدة: فاتورة بيع عربية المعرض بالسعر الكامل، وشراء عربية العميل بسعرها المعتمد يدخل المخزون. الفرق بيتسجل حسب طريقة السداد اللي تختارها.",
               "Completion does both in one deal: the showroom car is invoiced at full price, and the customer's car enters stock at its approved value. The difference is recorded the way you choose.")}
          </p>
          <div className="flex flex-wrap items-end gap-2">
            <Field label={(diff?.customer_due ?? 0) > 0 ? t("المعرض بيدفع الفرق للعميل", "The showroom pays the customer") : t("سداد الفرق", "Difference payment")}>
              <select value={payMethod} onChange={(e) => setPayMethod(e.target.value)} data-ex-pay-method
                className="min-w-[220px] rounded-xl border border-line bg-field px-3 py-2 text-sm font-bold">
                <option value="cash">{t("كاش من الخزينة", "Cash from treasury")}</option>
                <option value="bank_transfer">{t("تحويل بنكي", "Bank transfer")}</option>
                <option value="credit">{(diff?.customer_due ?? 0) > 0 ? t("لاحقًا — مستحق للعميل على حسابه", "Later - owed to the customer on their account") : t("آجل على حساب العميل", "On the customer's account")}</option>
              </select>
            </Field>
            <Btn onClick={completeDeal} kind={d.showroom?.sale_block ? "ghost" : "primary"}
              title={d.showroom?.sale_block ?? undefined}
              disabled={busy || !mayEdit || !!d.showroom?.sale_block} data-ex-complete>
              {d.showroom?.sale_block ? t("الإتمام مقفول — فيه حاجة ناقصة", "Completion is blocked - something is missing")
                : t("إتمام الاستبدال", "Complete the exchange")}</Btn>
          </div>
          <p className="text-[11.5px] font-bold text-mute">
            {(diff?.customer_due ?? 0) > 0
              ? <>{t("مستحق للعميل", "Owed to the customer")}: <b className="num text-accent">{money(diff?.customer_due ?? 0)}</b></>
              : <>{t("يدفعه العميل", "Customer pays")}: <b className="num">{money(diff?.payable_by_customer ?? 0)}</b></>}
          </p>
          {(diff?.customer_due ?? 0) > 0 && payMethod !== "credit" && cash !== null && cash - (diff?.customer_due ?? 0) < -0.005 && (
            <p className="rounded-lg border border-bad/40 bg-bad/10 px-2 py-1 text-xs font-bold text-bad" data-ex-cash-warn>
              {t(`رصيد الخزينة الآن ${money(cash)} — دفع ${money(diff?.customer_due ?? 0)} للعميل هيخليها ${money(cash - (diff?.customer_due ?? 0))}.`,
                 `The treasury is ${money(cash)} now - paying the customer ${money(diff?.customer_due ?? 0)} leaves it at ${money(cash - (diff?.customer_due ?? 0))}.`)}
            </p>)}
        </div>}
        {completeErr && <p className="mt-2 rounded-lg border border-bad/40 bg-bad/10 px-2 py-1 text-xs font-bold text-bad" data-ex-complete-error>{completeErr}</p>}
        {done?.invoice && <p className="mt-2 text-[12px] font-bold text-accent" data-ex-invoice>{t("الفاتورة", "Invoice")}: <b className="num">{done.invoice}</b></p>}
      </Card>
      <Card title={t("صور عربية العميل ومستنداتها", "Customer car photos & papers")} className="mt-3">
        <div data-ex-media className="grid gap-2 sm:grid-cols-2">
          <Field label={t("أضف صورة (حتى ١٠ صور)", "Add a photo (up to 10)")}>
            <input type="file" accept="image/*" data-ex-photo multiple disabled={!mayEdit || locked}
              onChange={(e) => { const f = e.target.files?.[0]; if (f) void pickPhoto(f); e.currentTarget.value = ""; }}
              className="w-full rounded-xl border border-line bg-field px-3 py-2 text-[12.5px] font-bold" />
          </Field>
          <Field label={t("أضف مستند (رخصة/شاسيه/فحص)", "Add a document (licence/chassis/test)")}>
            <div className="flex gap-2">
              <select data-ex-doc-kind defaultValue="licence"
                className="w-32 rounded-xl border border-line bg-field px-2 py-2 text-[12.5px] font-bold">
                <option value="licence">{t("رخصة", "Licence")}</option>
                <option value="chassis">{t("شاسيه", "Chassis")}</option>
                <option value="inspection">{t("فحص", "Test")}</option>
                <option value="other">{t("تاني", "Other")}</option>
              </select>
              <input type="file" accept="image/*,application/pdf" data-ex-doc disabled={!mayEdit || locked}
                onChange={(e) => { const f = e.target.files?.[0]; const kind = (document.querySelector("[data-ex-doc-kind]") as HTMLSelectElement)?.value || "other"; if (f) void addDoc(f, kind); e.currentTarget.value = ""; }}
                className="min-w-0 flex-1 rounded-xl border border-line bg-field px-3 py-2 text-[12.5px] font-bold" />
            </div>
          </Field>
        </div>
        {(d.photos?.length ?? 0) > 0 && <div className="mt-2 flex flex-wrap gap-2">
          {(d.photos ?? []).map((ph: any) => <img key={ph.id} src={ph.image} alt="" data-ex-photo-item className="h-16 w-16 rounded-lg border border-line object-cover" />)}
        </div>}
        {(d.documents?.length ?? 0) > 0 && <div className="mt-2 text-[12px] font-bold text-mute">
          {t("مستندات مرفوعة", "Uploaded documents")}: {(d.documents ?? []).length}
        </div>}
        {mediaMsg && <div data-ex-media-msg className="mt-2 rounded-xl bg-panel2 px-3 py-2 text-[12px] font-bold text-mute">{mediaMsg}</div>}
      </Card>
    </Page>
  );
}
