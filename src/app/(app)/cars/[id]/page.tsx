"use client";
// ملف العربية: شاشة واحدة فيها كل حاجة عن العربية — البيانات، الصور، التكلفة الحقيقية،
// سعر البيع والربح المتوقع، والحجز. التصميم المعتمد من صاحب المعرض، والبرتقالي هو اللون الوحيد.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import PhotoCrop from "@/components/PhotoCrop";
import { moneyInt as money, num, today } from "@/lib/format";
import { Btn, Field, Input, Modal, Select, cx, useAsync } from "@/components/ui";
import { DateInput } from "@/components/DateInput";

type Photo = { id: number; image: string; is_primary: boolean };
type CostLine = { kind: string; label: string; amount: number; ids: number[] };
type Part = { id: number; due_on: string; amount: number; paid_on: string | null; kind: string };
type Plan = { id: number; total: number; down_payment: number; months: number; financed_total: number;
  interest_amount: number; total_payable: number };
type Job = { id: number; kind: string; title: string; vendor: string | null; status: string;
  opened_on: string | null; closed_on: string | null; odometer_km: number | null;
  total: number; lines: { id: number; description: string; amount: number }[] };
type File = {
  product_id: number; code: string; name: string;
  brand: string | null; model: string | null; trim: string | null; model_year: number | null;
  color: string | null; vin: string | null; engine_no: string | null; plate_no: string | null; car_kind?: string | null;
  odometer_km: number | null; fuel: string | null; gearbox: string | null; engine_cc: number | null;
  branch: string | null; status: string; status_label: string;
  purchase_date: string | null; licence_due: string | null; notes: string | null;
  photos: Photo[];
  jobs?: Job[];
  sale?: { invoice_id: number; number: string; date: string | null; customer_name: string | null;
           price: number; cost: number; commission: number; profit: number } | null;
  reservation: { id: number; customer_name: string; customer_phone: string | null; amount: number; date: string | null } | null;
  purchase_price: number; purchase_source: string; cost_lines: CostLine[]; extras: number;
  real_cost: number; commission: number; commission_to: string | null;
  asking_price: number; expected_profit: number; margin_pct: number | null; break_even: number;
  documents?: { id: number; kind: string; number: string | null; expires_on: string | null }[];
  contract_id?: number | null;
  inspected_on?: string | null; inspection_score?: number | null;
  inspection_items?: Record<string, string> | null;
};

// الورق اللي بيتسجل على العربية — القايمة اقتراحات، وأي نوع تاني بيتكتب حر
const DOC_KINDS: [string, string, string][] = [
  ["licence", "رخصة", "Licence"], ["registration", "ملكية", "Registration"],
  ["insurance", "تأمين", "Insurance"], ["other", "أخرى", "Other"],
];

const ORANGE = { "--accent": "249 115 22" } as React.CSSProperties;

// معرض صور العربية: كل عربية بتاخد لحد ١٠ صور (كانت ٥)، وواحدة رئيسية بتظهر في القايمة والكارت.
const MAX_PHOTOS = 10;

export default function CarFilePage({ params }: { params: { id: string } }) {
  const [crop, setCrop] = useState<{ src: string; photoId?: number } | null>(null);
  const id = Number(params.id);
  const { t, can, toast, err } = useApp();
  const router = useRouter();
  const car = useAsync<File>(() => api(`cars/vehicles/${id}`), [id]);
  const statuses = useAsync<{ statuses: { value: string; label: string; next?: string[] }[] }>(() => api("cars/statuses"), []);
  const mayEdit = can("cars.update");

  const [draft, setDraft] = useState<Partial<File> | null>(null);
  const [busy, setBusy] = useState(false);
  const [costFor, setCostFor] = useState<CostLine | null>(null);
  const [costAmount, setCostAmount] = useState("");
  const [deposit, setDeposit] = useState<{ name: string; amount: string; date: string } | null>(null);
  const [sell, setSell] = useState<{ price: string; method: string; customer: string; useDeposit: boolean;
    trade: boolean; tradeValue: string; tradeBrand: string; tradeModel: string; tradeYear: string; tradePlate: string;
    nationalId: string; address: string; extras: { label: string; value: string }[] } | null>(null);
  const plan = useAsync<{ plan: Plan | null; parts: Part[]; remaining: number }>(
    () => api(`cars/vehicles/${id}/installments`), [id]);
  const [planForm, setPlanForm] = useState<{ total: string; down: string; months: string; mode: string; value: string } | null>(null);
  const [jobForm, setJobForm] = useState<{ kind: string; title: string; vendor: string; odometer: string } | null>(null);
  const [lineFor, setLineFor] = useState<{ job: Job; description: string; amount: string } | null>(null);
  const [docForm, setDocForm] = useState<{ kind: string; number: string; expires_on: string } | null>(null);
  const [inspForm, setInspForm] = useState<{ items: Record<string, string>; score: string } | null>(null);
  const [inspError, setInspError] = useState("");
  const [newStatus, setNewStatus] = useState(false);
  const [statusDraft, setStatusDraft] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);

  const data = car.data;
  const v = { ...(data ?? ({} as File)), ...(draft ?? {}) } as File;
  const set = (k: keyof File, value: unknown) => setDraft({ ...(draft ?? {}), [k]: value });

  if (car.loading) return <div className="p-10 text-center text-mute">...</div>;
  if (car.error || !data) return <div className="p-10 text-center text-bad">{t("ملف العربية مش موجود", "Car file not found")}</div>;

  const dirty = draft !== null;
  const asking = Number(v.asking_price || 0);
  const profit = asking > 0
    ? Math.round((asking - Number(v.real_cost || 0) - Number(v.commission || 0)) * 100) / 100
    : null;
  const margin = asking && profit !== null ? Math.round((profit / asking) * 1000) / 10 : null;

  async function save() {
    if (!draft) return;
    setBusy(true);
    try {
      await api(`cars/vehicles/${id}`, { method: "PUT", body: {
        chassis_no: v.vin || null, engine_no: v.engine_no || null, model_year: v.model_year ?? null,
        odometer_km: v.odometer_km ?? null, plate_no: v.plate_no || null, inspection_due: v.licence_due || null,
        status: v.status, notes: v.notes || null,
        brand_text: v.brand || null, model: v.model || null, trim: v.trim || null, color_text: v.color || null,
        fuel: v.fuel || null, gearbox: v.gearbox || null, engine_cc: v.engine_cc ?? null, branch: v.branch || null,
        purchase_date: v.purchase_date || null,
        purchase_price: v.purchase_price === null || v.purchase_price === undefined ? null : Number(v.purchase_price),
        asking_price: asking,
        commission_amount: v.commission ?? null, commission_to: v.commission_to ?? null,
      } });
      setDraft(null);
      car.reload();
      toast(t("اتحفظ ملف العربية", "Car file saved"), "ok");
    } catch (e) { err(new Error(friendly(e))); } finally { setBusy(false); }
  }

  async function addCost() {
    if (!costFor) return;
    const amount = Number(costAmount.replace(/,/g, ""));
    if (!amount) { toast(t("اكتب المبلغ", "Type an amount"), "bad"); return; }
    try {
      await api(`cars/vehicles/${id}/expenses`, { method: "POST", body: { kind: costFor.kind, amount, capitalised: true } });
      setCostFor(null); setCostAmount(""); car.reload();
      toast(t("اتضاف على تكلفة العربية", "Added to the car cost"), "ok");
    } catch (e) { err(new Error(friendly(e))); }
  }

  async function reserve() {
    if (!deposit) return;
    try {
      await api(`cars/vehicles/${id}/reserve`, { method: "POST", body: {
        customer_name: deposit.name, amount: Number(deposit.amount || 0), until_date: deposit.date || null } });
      setDeposit(null); setDraft(null); car.reload();
      toast(t("اتسجل الحجز والعربون", "Reservation and deposit saved"), "ok");
    } catch (e) { err(new Error(friendly(e))); }
  }

  async function release() {
    try { await api(`cars/vehicles/${id}/release`, { method: "POST" }); setDraft(null); car.reload(); toast(t("اتلغى الحجز", "Reservation released"), "ok"); }
    catch (e) { err(new Error(friendly(e))); }
  }

  async function sellCar() {
    if (!sell) return;
    const price = Number(sell.price.replace(/[^0-9.]/g, ""));
    if (!price) { toast(t("اكتب سعر البيع", "Type the sale price"), "bad"); return; }
    try {
      const tradeValue = sell.trade ? Number(sell.tradeValue.replace(/[^0-9.]/g, "")) : 0;
      if (sell.trade && (!tradeValue || !sell.tradeBrand.trim() || !sell.tradeModel.trim())) {
        toast(t("اكتب ماركة وموديل عربية العميل وتقييمها", "Type the trade-in car and its value"), "bad"); return;
      }
      const res = await api<{ number: string; profit: number; deposit_used: number;
        contract_id: number; contract_number: string; tradein: { name: string } | null }>(
        `cars/vehicles/${id}/sell`, {
        method: "POST", body: { sale_price: price, method_code: sell.method,
          customer_name: sell.customer || null, apply_deposit: sell.useDeposit,
          buyer: { name: sell.customer || null, national_id: sell.nationalId || null, address: sell.address || null },
          extras: (sell.extras ?? []).filter((e) => (e.value ?? "").trim()),
          tradein: sell.trade ? { value: tradeValue, brand: sell.tradeBrand, model: sell.tradeModel,
            model_year: sell.tradeYear ? Number(sell.tradeYear) : null, plate_no: sell.tradePlate || null } : null } });
      setSell(null); setDraft(null); car.reload();
      toast(`${t("اتعمل عقد البيع", "Sale contract")} ${res.contract_number} · ${t("الربح الفعلي", "Actual profit")} ${money(res.profit)}`, "ok");
      if (res.contract_id) window.open(`/print/cars-sale-contract/${res.contract_id}`, "_blank");
    } catch (e) { err(new Error(friendly(e))); }
  }

  async function createPlan() {
    if (!planForm) return;
    const total = Number(planForm.total.replace(/[^0-9.]/g, ""));
    const down = Number(planForm.down.replace(/[^0-9.]/g, "") || 0);
    if (!total || down >= total) { toast(t("اكتب الإجمالي ومقدم أقل منه", "Total and a smaller down payment"), "bad"); return; }
    try {
      await api(`cars/vehicles/${id}/installments`, { method: "POST", body: {
        customer_name: v.reservation?.customer_name ?? v.sale?.customer_name ?? "عميل",
        total, down_payment: down, months: Number(planForm.months || 12),
        interest_mode: planForm.mode, interest_value: planForm.mode === "none" ? 0 : Number(planForm.value || 0),
        interest_basis: "yearly" } });
      setPlanForm(null); plan.reload();
      toast(t("اتعملت خطة التقسيط", "Plan created"), "ok");
    } catch (e) { err(new Error(friendly(e))); }
  }

  async function payPart(part: Part) {
    try { await api(`cars/installments/${part.id}/pay`, { method: "POST" }); plan.reload(); car.reload();
      toast(t("اتحصّل القسط", "Installment collected"), "ok"); }
    catch (e) { err(new Error(friendly(e))); }
  }

  async function openJob() {
    if (!jobForm) return;
    if (!jobForm.title.trim()) { toast(t("اكتب اسم الفحص أو أمر الشغل", "Type a title"), "bad"); return; }
    try {
      await api(`cars/vehicles/${id}/jobs`, { method: "POST", body: {
        kind: jobForm.kind, title: jobForm.title, vendor: jobForm.vendor || null,
        odometer_km: jobForm.odometer ? Number(jobForm.odometer.replace(/[^0-9]/g, "")) : null } });
      setJobForm(null); car.reload(); toast(t("اتفتح أمر الشغل", "Job opened"), "ok");
    } catch (e) { err(new Error(friendly(e))); }
  }

  async function addLine() {
    if (!lineFor) return;
    const amount = Number(lineFor.amount.replace(/[^0-9.]/g, ""));
    if (!lineFor.description.trim() || !amount) { toast(t("اكتب البند والمبلغ", "Type the line and amount"), "bad"); return; }
    try {
      await api(`cars/jobs/${lineFor.job.id}/lines`, { method: "POST", body: {
        description: lineFor.description, amount } });
      setLineFor(null); car.reload();
      toast(t("اتضاف البند على تكلفة العربية", "Added to the car cost"), "ok");
    } catch (e) { err(new Error(String(friendly(e)))); }
  }

  async function closeJob(job: Job) {
    try { await api(`cars/jobs/${job.id}/close`, { method: "POST" }); car.reload(); toast(t("اتقفل أمر الشغل", "Job closed"), "ok"); }
    catch (e) { err(new Error(friendly(e))); }
  }

  // الصورة بتفتح في شاشة القص الأول — المستخدم بيظبط الإطار ويشوف شكل الكارت، وبعدين تتحفظ.
  function upload(file: globalThis.File) {
    const fr = new FileReader();
    fr.onload = () => setCrop({ src: String(fr.result || "") });
    fr.readAsDataURL(file);
  }

  async function saveCrop(dataUrl: string) {
    try {
      if (crop?.photoId) await api(`cars/photos/${crop.photoId}`, { method: "PUT", body: { image: dataUrl } });
      else await api(`cars/vehicles/${id}/photos`, { method: "POST", body: { image: dataUrl } });
      car.reload();
      toast(t(crop?.photoId ? "اتحفظ القص" : "اتضافت الصورة", crop?.photoId ? "Crop saved" : "Photo added"), "ok");
    } catch (e) { err(new Error(friendly(e))); throw e; }
  }

  async function removePhoto(p: Photo) {
    try { await api(`cars/photos/${p.id}`, { method: "DELETE" }); car.reload(); } catch (e) { err(new Error(friendly(e))); }
  }

  const docLabel = (k: string) => { const r = DOC_KINDS.find(([x]) => x === k); return r ? t(r[1], r[2]) : k; };
  async function saveInsp() {
    if (!inspForm) return;
    setBusy(true); setInspError("");
    try {
      await api(`cars/vehicles/${id}/inspection`, { method: "POST", body: {
        items: inspForm.items, score: inspForm.score ? Number(inspForm.score) : null } });
      toast(t("اتسجل الفحص — العربية بقت قابلة للبيع", "Inspection saved — the car can be sold now"), "ok");
      setInspForm(null); car.reload();
    } catch (e) {
      // الفورم بيفضل مفتوح والسبب مكتوب جوّاه — مش توست بيطير والفورم يقفل
      setInspError(friendly(e));
      err(new Error(friendly(e)));
    } finally { setBusy(false); }
  }
  async function addDoc() {
    if (!docForm) return;
    try {
      await api(`cars/vehicles/${id}/documents`, { method: "POST", body: {
        kind: docForm.kind, number: docForm.number || null, expires_on: docForm.expires_on || null } });
      setDocForm(null); car.reload(); toast(t("اتسجل المستند", "Document saved"), "ok");
    } catch (e) { err(new Error(friendly(e))); }
  }
  const main = v.photos?.find((p) => p.is_primary) ?? v.photos?.[0];

  return (
    <div style={ORANGE} className="-m-4 min-h-[calc(100vh-4rem)] p-4 sm:-m-6 sm:p-6">
      {/* شريط أعلى: المسار، الحالة، والأزرار */}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3" data-car-topbar>
        <div className="flex items-center gap-3">
          <Link href="/cars" className="rounded-xl border border-line px-3 py-2 text-sm font-bold hover:bg-panel2">→ {t("قايمة العربيات", "Cars list")}</Link>
          <span className="text-sm font-black text-ink">{t("ملف العربية", "Car file")}</span>
          <span className="text-sm text-mute">{v.brand} {v.model} {v.model_year ?? ""}</span>
          <span data-car-status-pill className="rounded-lg border border-warn/40 bg-warn/15 px-3 py-1 text-xs font-bold text-warn">{v.status_label}</span>
        </div>
        <div className="flex flex-wrap items-center gap-2 print:hidden">
          <Btn onClick={save} disabled={!dirty || busy || !mayEdit} data-car-save>{t("حفظ", "Save")}</Btn>
          <Btn kind="ghost" onClick={() => setDeposit({ name: "", amount: "", date: today() })} disabled={!mayEdit}>{t("+ عربون", "+ Deposit")}</Btn>
          <Btn onClick={() => setSell({ ...blankSell,
            price: String(Math.round(Number(v.asking_price || 0))),
            customer: v.reservation?.customer_name ?? "", useDeposit: !!v.reservation })}
            disabled={!mayEdit || v.status === "sold"} data-car-sell>
            {v.status === "sold" ? t("اتباعت", "Sold") : t("بيع العربية", "Sell car")}</Btn>
          {v.contract_id ? <>
            <Btn kind="ghost" onClick={() => window.open(`/print/cars-contract/${v.contract_id}`, "_blank")}>{t("عقد العميل", "Customer contract")}</Btn>
            <Btn kind="ghost" onClick={() => window.open(`/print/cars-contract-internal/${v.contract_id}`, "_blank")}>{t("الملحق الداخلي", "Internal appendix")}</Btn>
          </> : null}
          <Btn kind="ghost" onClick={() => window.print()}>{t("طباعة الكارت", "Print card")}</Btn>
        </div>
      </div>

      <div className="grid items-start gap-4 lg:grid-cols-2">
        {/* العمود الأيمن: بيانات العربية + الحجز */}
        <div className="space-y-4">
          <Panel title={t("بيانات العربية", "Car details")}
            action={<span className="text-[11px] text-mute">{t("كل خانة تكتب فيها — القوائم اقتراحات بس", "Type anything — the lists are only suggestions")}</span>}>
            <div className="grid gap-3 sm:grid-cols-3">
              <Suggest label={t("العلامة", "Brand")} value={v.brand ?? ""} field="brand" onChange={(x) => set("brand", x)} />
              <Suggest label={t("الموديل", "Model")} value={v.model ?? ""} field="model" onChange={(x) => set("model", x)}
                className="sm:col-span-2" />
              <TextField label={t("سنة الصنع", "Year")} value={v.model_year ?? ""} onChange={(x) => set("model_year", x ? Number(x) : null)} numeric />
              <TextField label={t("رقم الموتور", "Engine no")} value={v.engine_no ?? ""} onChange={(x) => set("engine_no", x)} />
              <TextField label={t("رقم الشاسيه", "VIN")} value={v.vin ?? ""} onChange={(x) => set("vin", x)} />
              {v.car_kind !== "new" && <TextField label={t("اللوحة", "Plate")} value={v.plate_no ?? ""} onChange={(x) => set("plate_no", x)} />}
              <TextField label={t("العداد (كم)", "Odometer")} value={v.odometer_km ? Number(v.odometer_km).toLocaleString("en-US") : ""} onChange={(x) => set("odometer_km", x ? Number(x.replace(/[^0-9]/g, "")) : null)} numeric />
              <label className="block">
                <span className="mb-1 block text-[11px] font-semibold text-mute">{t("الوقود", "Fuel")}</span>
                <Select data-fuel value={v.fuel ?? ""} onChange={(e) => set("fuel", e.target.value)}>
                  <option value="">—</option><option value="بنزين">بنزين</option><option value="ديزل">ديزل</option>
                  {v.fuel && v.fuel !== "بنزين" && v.fuel !== "ديزل" && <option value={v.fuel}>{v.fuel} (قديم)</option>}
                </Select>
              </label>
              <Suggest label={t("الفرع", "Branch")} value={v.branch ?? ""} field="branch" onChange={(x) => set("branch", x)} />
              <StatusField value={v.status} label={v.status_label}
                options={(statuses.data?.statuses ?? []).filter((s2) => s2.value === v.status || (statuses.data?.statuses ?? []).some((cur) => cur.value === v.status && (cur.next ?? []).includes(s2.value)))}
                onChange={(x) => set("status", x)} label_text={t("الحالة", "Status")} />
              <DateField label={t("الرخصة تنتهي", "Licence expires")} value={v.licence_due ?? ""} onChange={(x) => set("licence_due", x)} />
              <DateField label={t("تاريخ الشراء", "Purchase date")} value={v.purchase_date ?? ""} onChange={(x) => set("purchase_date", x)} />
              <TextField label={t("سعة الموتور (cc)", "Engine cc")} value={v.engine_cc ?? ""} onChange={(x) => set("engine_cc", x ? Number(x) : null)} numeric />
              <TextField label={t("الفئة", "Trim")} value={v.trim ?? ""} onChange={(x) => set("trim", x)} />
              <Suggest label={t("اللون", "Colour")} value={v.color ?? ""} field="color" onChange={(x) => set("color", x)} />
              <TextField label={t("ملاحظات", "Notes")} value={v.notes ?? ""} onChange={(x) => set("notes", x)} className="sm:col-span-3" />
            </div>
            <div className="mt-3 flex flex-wrap gap-2 border-t border-line pt-3">
              {["ready", "reserved", "sold", "service", "delivered"].map((key) => (statuses.data?.statuses ?? []).find((x) => x.value === key))
                .filter(Boolean)
                .filter((x) => (statuses.data?.statuses ?? []).some((cur) => cur.value === v.status && (cur.next ?? []).includes(x!.value)))
                .map((s) => (
                <button key={s!.value} type="button" onClick={() => set("status", s!.value)}
                  className={cx("rounded-lg border px-3 py-1.5 text-xs font-bold",
                    v.status === s!.value ? "border-accent/50 bg-accent/15 text-accent" : "border-line text-mute hover:bg-panel2")}>{s!.label}</button>
              ))}
              <button type="button" onClick={() => setNewStatus(true)}
                className="rounded-lg border border-dashed border-line px-3 py-1.5 text-xs font-bold text-mute hover:bg-panel2">+ {t("حالة جديدة", "New status")}</button>
            </div>
          </Panel>

          <Panel title={t("الورق والمستندات", "Papers and documents")}
            action={<button type="button" onClick={() => setDocForm({ kind: "licence", number: "", expires_on: "" })} disabled={!mayEdit}
              className="rounded-lg border border-line px-2.5 py-1 text-[11px] font-bold text-mute hover:bg-panel2">+ {t("مستند", "Document")}</button>}>
            {(v.documents ?? []).length === 0
              ? <p className="text-sm text-mute">{t("مفيش ورق مسجل على العربية دي.", "No papers recorded for this car.")}</p>
              : <div className="space-y-1">
                {(v.documents ?? []).map((d) => {
                  const left = d.expires_on ? Math.round((new Date(d.expires_on).getTime() - Date.now()) / 86400000) : null;
                  return <div key={d.id} data-car-doc={d.id} className="flex items-center justify-between rounded-lg border border-line bg-panel2 px-2 py-1 text-[12px] font-bold">
                    <span>{docLabel(d.kind)}{d.number ? ` · ${d.number}` : ""}</span>
                    <span className={cx("num", left === null ? "text-mute" : left < 0 ? "text-bad" : left <= 30 ? "text-warn" : "text-mute")}>
                      {d.expires_on ? dmY(d.expires_on) : "—"}{left !== null ? ` · ${left < 0 ? `${num(-left)} ${t("يوم فات", "days ago")}` : `${num(left)} ${t("يوم", "days left")}`}` : ""}
                    </span>
                  </div>;
                })}
              </div>}
          </Panel>

          {v.car_kind !== "new" && <Panel title={t("الفحص", "Inspection")}
            action={<button type="button" onClick={() => setInspForm({ items: (v.inspection_items ?? {}) as Record<string, string>, score: v.inspection_score ? String(v.inspection_score) : "" })} disabled={!mayEdit}
              className="rounded-lg border border-line px-2.5 py-1 text-[11px] font-bold text-mute hover:bg-panel2" data-insp-open>
              {v.inspected_on ? t("تعديل الفحص", "Edit inspection") : t("سجّل الفحص", "Record inspection")}</button>}>
            {v.inspected_on
              ? <div className="flex flex-wrap items-center justify-between gap-2 text-[12.5px] font-bold">
                  <span>{t("متسجل", "Recorded")} · {dmY(v.inspected_on)}</span>
                  <span className="num">{v.inspection_score != null ? `${num(v.inspection_score)}/10` : ""}</span>
                </div>
              : <p className="text-sm font-bold text-warn">{t("الفحص مش متسجل — البيع موقوف لحد ما يتسجل.", "No inspection yet — selling is blocked until it is recorded.")}</p>}
          </Panel>}

          <Panel title={t("عربون الحجز", "Deposit")} action={v.reservation ? <span className="rounded-lg border border-warn/40 bg-warn/15 px-2.5 py-0.5 text-xs font-bold text-warn">{t("محجوزة", "Reserved")}</span> : null}>
            {v.reservation ? (
              <div className="grid gap-3 sm:grid-cols-3">
                <ReadOnly label={t("قيمة العربون", "Deposit")} value={money(v.reservation.amount)} />
                <ReadOnly label={t("اسم الحاجز", "Customer")} value={v.reservation.customer_name} />
                <ReadOnly label={t("تاريخ الحجز", "Date")} value={dmY(v.reservation.date)} />
                <div className="sm:col-span-3 flex items-center justify-between gap-3">
                  <span className="text-xs text-mute">{t("لو مشي محجوز الحالة دي فاضية ويبقى في سجل عربون بس.", "If it lapses the status clears and only the deposit record stays.")}</span>
                  <Btn kind="danger" onClick={release} disabled={!mayEdit}>{t("إلغاء الحجز", "Release")}</Btn>
                </div>
              </div>
            ) : (
              <div className="flex items-center justify-between gap-3">
                <span className="text-sm text-mute">{t("مفيش حجز على العربية دي.", "No reservation on this car.")}</span>
                <Btn kind="ghost" onClick={() => setDeposit({ name: "", amount: "", date: today() })} disabled={!mayEdit}>{t("+ عربون", "+ Deposit")}</Btn>

              </div>
            )}
          </Panel>

          {v.car_kind !== "new" && <Panel title={t("الفحص وأوامر الشغل", "Inspection and work orders")}
            action={<div className="flex gap-2">
              <button type="button" data-car-label-btn
                onClick={() => window.open(`/print/cars-label?ids=${id}`, "_blank")}
                className="rounded-lg border border-line px-2.5 py-1 text-[11px] font-bold text-mute hover:bg-panel2">{t("ملصق العربية", "Car label")}</button>
              <button type="button" onClick={() => setJobForm({ kind: "inspection", title: "", vendor: "", odometer: "" })}
                disabled={!mayEdit} className="rounded-lg border border-line px-2.5 py-1 text-[11px] font-bold text-mute hover:bg-panel2">+ {t("فحص", "Inspection")}</button>
              <button type="button" onClick={() => setJobForm({ kind: "work", title: "", vendor: "", odometer: "" })}
                disabled={!mayEdit} className="rounded-lg border border-line px-2.5 py-1 text-[11px] font-bold text-mute hover:bg-panel2">+ {t("أمر شغل", "Work order")}</button>
            </div>}>
            {(v.jobs ?? []).length === 0
              ? <p className="text-sm text-mute">{t("مفيش فحص ولا أمر شغل على العربية دي.", "No inspection or work order on this car.")}</p>
              : <ul className="space-y-2" data-car-jobs>
                {(v.jobs ?? []).map((j) => (
                  <li key={j.id} className="rounded-xl border border-line bg-panel2/50 p-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <span className="text-sm font-bold">{j.title}</span>
                        <span className="ms-2 text-[11px] text-mute">
                          {j.kind === "inspection" ? t("فحص", "Inspection") : t("أمر شغل", "Work order")}
                          {j.vendor ? ` · ${j.vendor}` : ""} · {j.status === "open" ? t("مفتوح", "Open") : t("مقفول", "Closed")}
                        </span>
                      </div>
                      <span className="num text-sm font-extrabold text-accent">{money(j.total)}</span>
                    </div>
                    {j.lines.length > 0 && (
                      <ul className="mt-1 space-y-0.5">
                        {j.lines.map((l) => (
                          <li key={l.id} className="flex justify-between text-xs text-mute">
                            <span>{l.description}</span><span className="num">{money(l.amount)}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                    {j.status === "open" && mayEdit && (
                      <div className="mt-1.5 flex gap-2">
                        <button type="button" onClick={() => setLineFor({ job: j, description: "", amount: "" })}
                          className="rounded-lg border border-accent/40 px-2 py-0.5 text-[11px] font-bold text-accent hover:bg-accent/10">+ {t("بند", "Line")}</button>
                        <button type="button" onClick={() => closeJob(j)}
                          className="rounded-lg border border-line px-2 py-0.5 text-[11px] font-bold text-mute hover:bg-panel2">{t("إقفال", "Close")}</button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>}
          </Panel>}
        </div>

        {/* العمود الأيسر: الصور + التكلفة + البيع والربح */}
        <div className="space-y-4">
          <Panel title={t("صور العربية", "Car photos")}
            action={<button type="button" onClick={() => setDraft({ ...(draft ?? {}) })} className="text-[11px] text-mute hover:text-ink">
              {t("تعديل الصور", "Edit photos")}</button>}>
            {/* الإطار بنسبة القص المحفوظ (٣:٢) والصورة كاملة بـcontain — مش بتتقص تاني في الملف */}
            <div className="relative grid aspect-[3/2] w-full place-items-center overflow-hidden rounded-xl border border-line bg-black/60" data-car-main-photo>
              {main ? <img src={main.image} alt="" className="h-full w-full object-contain" />
                : <svg viewBox="0 0 120 50" className="h-24 w-48 text-accent" fill="none" stroke="currentColor" strokeWidth="1.6">
                  <path d="M8 36h4a5 5 0 1010 0h44a5 5 0 1010 0h8V26l-9-11H38L24 26H8z" />
                  <circle cx="17" cy="36" r="1.2" /><circle cx="66" cy="36" r="1.2" />
                </svg>}
              <span className="absolute right-3 top-3 rounded-md border border-line bg-bg/80 px-2 py-0.5 text-[10px] font-bold text-mute">
                {t("الصورة الرئيسية", "Main photo")}</span>
              <span className="absolute bottom-3 right-3 rounded-md bg-bg/80 px-2 py-0.5 text-[10px] font-bold text-mute">
                {(v.photos?.length ?? 0)}/{MAX_PHOTOS}</span>
            </div>
            <div className="mt-3 grid grid-cols-6 gap-2">
              <button type="button" onClick={() => fileInput.current?.click()} disabled={!mayEdit}
                className="grid h-12 place-items-center rounded-lg border border-dashed border-accent/60 text-lg font-bold text-accent hover:bg-accent/10">+</button>
              {(v.photos ?? []).map((p) => (
                <span key={p.id} className="relative h-12">
                  <button type="button" onClick={() => removePhoto(p)} title={t("حذف", "Remove")}
                    className={cx("h-12 w-full overflow-hidden rounded-lg border", p.is_primary ? "border-accent" : "border-line")}>
                    <img src={p.image} alt="" className="h-full w-full object-cover" />
                  </button>
                  {mayEdit && (
                    <button type="button" data-photo-crop-btn={p.id} title={t("قص", "Crop")}
                      onClick={(e) => { e.stopPropagation(); setCrop({ src: p.image, photoId: p.id }); }}
                      className="absolute -left-1 -top-1 grid h-5 w-5 place-items-center rounded-full border border-line bg-bg text-[10px] font-black text-accent">
                      ✂
                    </button>
                  )}
                </span>
              ))}
              {/* خانة إضافة واحدة واضحة بدل صفّ خانات فاضية — المكان الباقي للصور نفسها */}
              {(v.photos?.length ?? 0) < MAX_PHOTOS && (
                <button type="button" data-photo-add title={t("ضيف صورة", "Add a photo")}
                        onClick={() => fileInput.current?.click()}
                        className="grid h-12 w-14 place-items-center rounded-lg border border-dashed border-accent/60 bg-accent/10 text-lg font-black text-accent">
                  ＋
                </button>
              )}
              <input ref={fileInput} type="file" accept="image/*" className="hidden"
                onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = ""; }} />
            </div>
          </Panel>

          <PhotoCrop open={!!crop} src={crop?.src ?? null} onClose={() => setCrop(null)} onSave={saveCrop} />

          <Panel title={t("الكلفة الحقيقية", "Real cost")} action={<span className="text-[11px] text-mute">{t("بتتحسب لوحدها", "Calculated automatically")}</span>}>
            <ul className="divide-y divide-line/60 text-sm">
              <CostRow label={t("سعر الشراء", "Purchase price")} value={v.purchase_price} />
              {(v.cost_lines ?? []).filter((l) => l.kind !== "other" || l.amount > 0).map((l) => (
                <CostRow key={l.kind} label={l.label} value={l.amount}
                  onAdd={mayEdit ? () => { setCostFor(l); setCostAmount(""); } : undefined} />
              ))}
              {v.commission ? <CostRow label={t("عمولة البيع", "Commission")} value={v.commission} /> : null}
            </ul>
            <div className="mt-3 flex items-center justify-between border-t border-line pt-3">
              <span className="font-bold">{t("إجمالي الكلفة", "Total cost")}</span>
              <span className="num text-lg font-extrabold text-accent">{money(v.real_cost)}</span>
            </div>
          </Panel>

          <Panel title={t("البيع والربح", "Sale and profit")} action={<span className="text-[11px] text-mute">{t("الربح بيتحسب من الكلفة الحقيقية", "Profit is measured from the real cost")}</span>}>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="rounded-xl border border-accent/60 bg-accent/5 p-3">
                <div className="text-[11px] font-bold text-mute">{t("سعر البيع المطلوب", "Asking price")}</div>
                <div className="mt-1 flex items-center gap-2">
                  <input value={asking ? asking.toLocaleString("en-US") : ""} onChange={(e) => set("asking_price", Number(e.target.value.replace(/[^0-9]/g, "")) || 0)}
                    className="num w-full bg-transparent text-2xl font-extrabold text-ink outline-none" data-car-asking />
                  
                </div>
              </div>
              <div className="rounded-xl border border-accent/40 bg-accent/10 p-3">
                <div className="text-[11px] font-bold text-mute">
                  {v.sale ? t("الربح الفعلي", "Actual profit") : t("الربح المتوقع", "Expected profit")}</div>
                <div className="num mt-1 text-2xl font-extrabold text-accent" data-car-profit>
                  {v.sale ? money(v.sale.profit) : (profit === null ? "—" : money(profit))}
                  </div>
              </div>
            </div>
            {v.sale ? (
              <p className="mt-3 text-xs text-mute" data-car-sale-line>
                {t("فاتورة", "Invoice")} <b className="text-ink">{v.sale.number}</b> · {v.sale.customer_name ?? "—"} ·{" "}
                {t("التكلفة اللي الفاتورة سحبتها", "Cost taken by the invoice")} <b className="text-ink">{money(v.sale.cost)}</b>
              </p>
            ) : null}
            {plan.data?.plan ? (
              <div className="mt-3 rounded-xl border border-line bg-panel2/50 p-2.5" data-car-plan>
                <div className="flex items-center justify-between text-xs">
                  <span className="font-bold">{t("خطة تقسيط", "Installment plan")}</span>
                  <span className="text-mute">
                    {t("ممول", "Financed")} <b className="num text-ink">{money(plan.data.plan.financed_total)}</b> ·{" "}
                    {t("فايدة", "Interest")} <b className="num text-ink">{money(plan.data.plan.interest_amount)}</b> ·{" "}
                    {t("المتبقي", "Remaining")} <b className="num text-ink">{money(plan.data.remaining)}</b>
                  </span>
                </div>
                <ul className="mt-1 max-h-40 space-y-0.5 overflow-y-auto">
                  {(plan.data.parts ?? []).map((pt) => (
                    <li key={pt.id} className="flex items-center justify-between text-xs">
                      <span className="text-mute">{dmY(pt.due_on)}</span>
                      <span className="flex items-center gap-2">
                        <span className={cx("num font-bold", pt.paid_on ? "text-mute" : "text-ink")}>{money(pt.amount)}</span>
                        {pt.paid_on ? <span className="text-accent">✓ {t("مدفوع", "paid")}</span>
                          : <>
                              {pt.due_on < today() ? <span className="rounded bg-bad/15 px-1 text-[10px] font-bold text-bad">{t("متأخر", "late")}</span>
                                : <span className="text-[10px] text-mute">{t("جاي", "due")}</span>}
                              {mayEdit ? <button type="button" onClick={() => payPart(pt)}
                                className="rounded border border-accent/40 px-1.5 text-[10px] font-bold text-accent">تحصيل</button> : null}
                            </>}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <button type="button" onClick={() => setPlanForm({ total: String(Math.round(asking || 0)), down: "", months: "12", mode: "none", value: "" })}
                disabled={!mayEdit} className="mt-3 rounded-lg border border-line px-3 py-1 text-[11px] font-bold text-mute hover:bg-panel2">
                + {t("خطة تقسيط", "Installment plan")}</button>
            )}
            <p className="mt-3 text-xs text-mute">
              {t("هامش الربح", "Margin")} {margin === null ? "—" : `${margin}%`} · {t("أقل سعر مقبول", "Break-even")} {money(v.break_even)} — {t("لو بيعت بأقل من كده هتبقى خسارة", "below this it is a loss")}
            </p>
          </Panel>
        </div>
      </div>

      {/* إضافة مبلغ على بند تكلفة */}
      <Modal open={!!costFor} onClose={() => setCostFor(null)} title={`${t("إضافة على", "Add to")} ${costFor?.label ?? ""}`}>
        <Field label={t("المبلغ", "Amount")}>
          <Input autoFocus inputMode="decimal" value={costAmount} onChange={(e) => setCostAmount(e.target.value)} onKeyDown={(e) => e.key === "Enter" && addCost()} />
        </Field>
        <p className="mt-2 text-xs text-mute">{t("المبلغ بيتضاف على تكلفة العربية وبيرحّل قيد على المخزون.", "The amount joins the car cost and posts to inventory.")}</p>
        <div className="mt-4 flex justify-end gap-2"><Btn kind="ghost" onClick={() => setCostFor(null)}>{t("إلغاء", "Cancel")}</Btn><Btn onClick={addCost}>{t("إضافة", "Add")}</Btn></div>
      </Modal>

      {/* عربون */}
      <Modal open={!!inspForm} onClose={() => { setInspForm(null); setInspError(""); }} dismissable={false}
        title={t("فحص العربية", "Car inspection")}>
        {inspForm && <form className="space-y-3" data-insp-form
          onSubmit={(e) => { e.preventDefault(); if (!busy) void saveInsp(); }}>
          <div className="grid gap-2 sm:grid-cols-2">
            {[["motor", "الموتور", "Engine"], ["chassis", "الشاسيه", "Chassis"], ["paint", "الدهان", "Paint"],
              ["tyres", "الكاوتش", "Tyres"], ["electric", "الكهربا والتكييف", "Electrical & AC"],
              ["suspension", "العفشة", "Suspension"]].map(([k, ar, en]) => (
              <div key={k} className="flex items-center justify-between gap-2 rounded-xl border border-line bg-panel2 px-3 py-2">
                <span className="text-sm font-bold">{t(ar, en)}</span>
                <span className="flex gap-1">
                  {[["ok", "سليم", "Fine"], ["warn", "يحتاج إصلاح", "Needs work"], ["bad", "عيب كبير", "Major"]].map(([val, a2, e2]) => (
                    <button key={val} type="button" onClick={() => setInspForm({ ...inspForm, items: { ...inspForm.items, [k]: val } })}
                      className={cx("rounded-full px-2.5 py-1 text-[11px] font-bold",
                        inspForm.items[k] === val ? (val === "ok" ? "bg-accent text-white" : val === "warn" ? "bg-warn text-white" : "bg-bad text-white")
                          : "bg-panel text-mute hover:text-ink")}>{t(a2, e2)}</button>))}
                </span>
              </div>))}
          </div>
          <Field label={t("تقييم عام من 10", "Overall score out of 10")} hint={t("من ٠ لـ١٠ — الفحص عنده ١٠ بنود", "0 to 10 - the inspection has 10 items")}>
            <Input inputMode="numeric" value={inspForm.score} data-insp-score
              onChange={(e) => {
                // ٨٨/١٠ مكانش ليه معنى: التقييم بيتحدد من ٠ لـ١٠ هنا وفي السيرفر
                const raw = e.target.value.replace(/[^0-9]/g, "");
                const n = raw === "" ? "" : String(Math.min(10, Number(raw)));
                setInspForm({ ...inspForm, score: n });
              }} />
          </Field>
          {inspError && <p className="rounded-lg bg-bad/10 px-2 py-1 text-xs font-bold text-bad" data-insp-error>{inspError}</p>}
          <div className="flex justify-end gap-2">
            <Btn kind="ghost" type="button" onClick={() => { setInspForm(null); setInspError(""); }}>{t("رجوع", "Back")}</Btn>
            <Btn type="submit" disabled={busy} data-insp-save>{t("حفظ الفحص", "Save inspection")}</Btn>
          </div>
        </form>}
      </Modal>

      <Modal open={!!docForm} onClose={() => setDocForm(null)} title={t("مستند على العربية", "Car document")}>
        {docForm && <div className="space-y-2" data-car-doc-form>
          <Field label={t("النوع", "Type")}>
            <select value={docForm.kind} onChange={(e) => setDocForm({ ...docForm, kind: e.target.value })}
              className="w-full rounded-xl border border-line bg-field px-2 py-1.5 text-[13px] font-bold">
              {DOC_KINDS.map(([k, ar, en]) => <option key={k} value={k}>{t(ar, en)}</option>)}
            </select>
          </Field>
          <Field label={t("الرقم", "Number")}><Input value={docForm.number} onChange={(e) => setDocForm({ ...docForm, number: e.target.value })} /></Field>
          <Field label={t("ينتهي في", "Expires on")}><DateInput value={docForm.expires_on} onChange={(x) => setDocForm({ ...docForm, expires_on: x })} /></Field>
          <div className="flex justify-end gap-2">
            <Btn kind="ghost" onClick={() => setDocForm(null)}>{t("إلغاء", "Cancel")}</Btn>
            <Btn onClick={addDoc} disabled={!mayEdit}>{t("حفظ", "Save")}</Btn>
          </div>
        </div>}
      </Modal>

      <Modal open={!!deposit} onClose={() => setDeposit(null)} title={t("عربون حجز", "Reservation deposit")}>
        <div className="grid gap-3">
          <Field label={t("اسم الحاجز", "Customer")}><Input autoFocus value={deposit?.name ?? ""} onChange={(e) => setDeposit({ ...(deposit ?? { name: "", amount: "", date: today() }), name: e.target.value })} /></Field>
          <Field label={t("قيمة العربون", "Deposit")}><Input inputMode="decimal" value={deposit?.amount ?? ""} onChange={(e) => setDeposit({ ...(deposit ?? { name: "", amount: "", date: today() }), amount: e.target.value })} /></Field>
          <Field label={t("تاريخ الحجز", "Date")}><Input type="date" value={deposit?.date ?? today()} onChange={(e) => setDeposit({ ...(deposit ?? { name: "", amount: "", date: today() }), date: e.target.value })} /></Field>
        </div>
        <p className="mt-2 text-xs text-mute">{t("العربون بيتحفظ كالتزام (مقدمات حجز) مش إيراد.", "The deposit is kept as a liability, not revenue.")}</p>
        <div className="mt-4 flex justify-end gap-2"><Btn kind="ghost" onClick={() => setDeposit(null)}>{t("إلغاء", "Cancel")}</Btn><Btn onClick={reserve}>{t("حفظ الحجز", "Save")}</Btn></div>
      </Modal>

      {/* خطة تقسيط */}
      <Modal open={!!planForm} onClose={() => setPlanForm(null)} title={t("خطة تقسيط", "Installment plan")}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={t("إجمالي البيع", "Total")}>
            <Input autoFocus inputMode="decimal" data-plan-total
              value={planForm?.total ? Number(planForm.total.replace(/[^0-9.]/g, "") || 0).toLocaleString("en-US") : ""}
              onChange={(e) => setPlanForm({ ...(planForm ?? blankPlan), total: e.target.value.replace(/[^0-9.]/g, "") })} />
          </Field>
          <Field label={t("المقدم", "Down payment")}>
            <Input inputMode="decimal" data-plan-down value={planForm?.down ?? ""}
              onChange={(e) => setPlanForm({ ...(planForm ?? blankPlan), down: e.target.value.replace(/[^0-9.]/g, "") })} />
          </Field>
          <Field label={t("عدد الشهور", "Months")}>
            <Input inputMode="numeric" value={planForm?.months ?? "12"}
              onChange={(e) => setPlanForm({ ...(planForm ?? blankPlan), months: e.target.value.replace(/[^0-9]/g, "") })} />
          </Field>
          <Field label={t("فايدة سنوية %", "Yearly interest %")}>
            <Input inputMode="decimal" data-plan-value value={planForm?.value ?? ""}
              onChange={(e) => setPlanForm({ ...(planForm ?? blankPlan), value: e.target.value.replace(/[^0-9.]/g, ""),
                mode: e.target.value ? "pct" : "none" })} />
          </Field>
        </div>
        <p className="mt-3 text-xs text-mute" data-plan-note>
          {t("الممول", "Financed")}: <b className="text-ink">
            {money(Math.max(0, Number((planForm?.total ?? "0").replace(/[^0-9.]/g, "") || 0)
              - Number((planForm?.down ?? "0").replace(/[^0-9.]/g, "") || 0)))}
          </b> · {t("الفايدة بتتوزع على الأقساط، ومجموعها = الممول + الفايدة", "Interest spreads over the installments; total = financed + interest")}
        </p>
        <div className="mt-4 flex justify-end gap-2"><Btn kind="ghost" onClick={() => setPlanForm(null)}>{t("إلغاء", "Cancel")}</Btn>
          <Btn onClick={createPlan} data-plan-save>{t("إنشاء", "Create")}</Btn></div>
      </Modal>

      {/* فحص / أمر شغل */}
      <Modal open={!!jobForm} onClose={() => setJobForm(null)}
        title={jobForm?.kind === "inspection" ? t("فحص جديد", "New inspection") : t("أمر شغل جديد", "New work order")}>
        <div className="grid gap-3">
          <Field label={t("الاسم", "Title")}>
            <Input autoFocus value={jobForm?.title ?? ""} data-job-title
              onChange={(e) => setJobForm({ ...(jobForm ?? { kind: "work", title: "", vendor: "", odometer: "" }), title: e.target.value })}
              placeholder={t("فحص كمبيوتر / سمكرة ودهان", "Computer check / bodywork")} />
          </Field>
          <Field label={t("الورشة أو مركز الفحص", "Workshop or centre")}>
            <Input value={jobForm?.vendor ?? ""}
              onChange={(e) => setJobForm({ ...(jobForm ?? { kind: "work", title: "", vendor: "", odometer: "" }), vendor: e.target.value })} />
          </Field>
          <Field label={t("العداد (كم)", "Odometer")}>
            <Input inputMode="numeric" value={jobForm?.odometer ?? ""}
              onChange={(e) => setJobForm({ ...(jobForm ?? { kind: "work", title: "", vendor: "", odometer: "" }), odometer: e.target.value })} />
          </Field>
        </div>
        <div className="mt-4 flex justify-end gap-2"><Btn kind="ghost" onClick={() => setJobForm(null)}>{t("إلغاء", "Cancel")}</Btn>
          <Btn onClick={openJob} data-job-save>{t("فتح", "Open")}</Btn></div>
      </Modal>

      {/* بند في أمر الشغل */}
      <Modal open={!!lineFor} onClose={() => setLineFor(null)} title={t("بند في أمر الشغل", "Work order line")}>
        <div className="grid gap-3">
          <Field label={t("البند", "Description")}>
            <Input autoFocus value={lineFor?.description ?? ""} data-line-desc
              onChange={(e) => setLineFor({ ...(lineFor ?? { job: { id: 0 } as Job, description: "", amount: "" }), description: e.target.value })} />
          </Field>
          <Field label={t("المبلغ", "Amount")}>
            <Input inputMode="decimal" value={lineFor?.amount ?? ""} data-line-amount
              onChange={(e) => setLineFor({ ...(lineFor ?? { job: { id: 0 } as Job, description: "", amount: "" }), amount: e.target.value })} />
          </Field>
        </div>
        <p className="mt-2 text-xs text-mute">{t("المبلغ بيتضاف على تكلفة العربية وبيرحّل قيد على المخزون.", "The amount joins the car cost and posts to inventory.")}</p>
        <div className="mt-4 flex justify-end gap-2"><Btn kind="ghost" onClick={() => setLineFor(null)}>{t("إلغاء", "Cancel")}</Btn>
          <Btn onClick={addLine} data-line-save>{t("إضافة", "Add")}</Btn></div>
      </Modal>

      {/* بيع العربية */}
      <Modal open={!!sell} onClose={() => setSell(null)} title={t("بيع العربية", "Sell car")}>
        <div className="grid gap-3">
          <Field label={t("سعر البيع", "Sale price")}>
            <Input autoFocus inputMode="decimal" data-sell-price
              value={sell?.price ? Number(sell.price.replace(/[^0-9.]/g, "") || 0).toLocaleString("en-US") : ""}
              onChange={(e) => setSell({ ...(sell ?? blankSell), price: e.target.value.replace(/[^0-9.]/g, "") })} />
          </Field>
          <Field label={t("طريقة الدفع", "Payment method")}>
            <select value={sell?.method ?? "cash"} className="w-full rounded-xl border border-line bg-panel2 px-3 py-2.5 text-sm font-bold"
              onChange={(e) => setSell({ ...(sell ?? blankSell), method: e.target.value })}>
              <option value="cash">{t("نقدي (الخزينة)", "Cash")}</option>
              <option value="bank_transfer">{t("تحويل بنكي", "Bank transfer")}</option>
              <option value="card">{t("بطاقة", "Card")}</option>
              <option value="vodafone_cash">{t("فودافون كاش", "Vodafone Cash")}</option>
            </select>
          </Field>
          <Field label={t("اسم العميل", "Customer")}>
            <Input value={sell?.customer ?? ""} onChange={(e) => setSell({ ...(sell ?? blankSell), customer: e.target.value })} />
          </Field>
          {/* بيانات العقد: اللي يتكتب بس هو اللي بيطبع */}
          <Field label={t("الرقم القومي", "National ID")}>
            <Input value={sell?.nationalId ?? ""} data-contract-nid
              onChange={(e) => setSell({ ...(sell ?? blankSell), nationalId: e.target.value })} />
          </Field>
          <Field label={t("عنوان المشتري", "Buyer address")}>
            <Input value={sell?.address ?? ""} data-contract-address
              onChange={(e) => setSell({ ...(sell ?? blankSell), address: e.target.value })} />
          </Field>
          {v.reservation ? (
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={!!sell?.useDeposit}
                onChange={(e) => setSell({ ...(sell ?? blankSell), useDeposit: e.target.checked })} />
              {t("اخصم العربون", "Apply the deposit")} ({money(v.reservation.amount)})
            </label>
          ) : null}
        </div>
        <div className="mt-3 rounded-xl border border-line bg-panel2/60 p-3">
          <label className="flex items-center gap-2 text-sm font-bold">
            <input type="checkbox" checked={!!sell?.trade} data-trade-toggle
              onChange={(e) => setSell({ ...(sell ?? blankSell), trade: e.target.checked })} />
            {t("في عربية استبدال من العميل", "Customer is trading in a car")}
          </label>
          {sell?.trade ? (
            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              <Field label={t("تقييم عربية العميل", "Trade-in value")}>
                <Input inputMode="decimal" value={sell.tradeValue} data-trade-value
                  onChange={(e) => setSell({ ...sell, tradeValue: e.target.value.replace(/[^0-9.]/g, "") })} />
              </Field>
              <Field label={t("الماركة", "Brand")}>
                <Input value={sell.tradeBrand} data-trade-brand onChange={(e) => setSell({ ...sell, tradeBrand: e.target.value })} />
              </Field>
              <Field label={t("الموديل", "Model")}>
                <Input value={sell.tradeModel} data-trade-model onChange={(e) => setSell({ ...sell, tradeModel: e.target.value })} />
              </Field>
              <Field label={t("اللوحة", "Plate")}>
                <Input value={sell.tradePlate} onChange={(e) => setSell({ ...sell, tradePlate: e.target.value })} />
              </Field>
            </div>
          ) : null}
          {sell?.trade ? (
            <p className="mt-2 text-xs text-mute" data-trade-note>
              {t("المطلوب نقدًا", "Cash due")}: <b className="text-ink">
                {money(Math.max(0, Number(sell.price.replace(/[^0-9.]/g, "") || 0)
                  - (sell.useDeposit ? Number(v.reservation?.amount ?? 0) : 0)
                  - Number(sell.tradeValue.replace(/[^0-9.]/g, "") || 0)))}
              </b> {t("عربية العميل بتدخل المخزن بتقييمها", "the trade-in enters stock at its value")}
            </p>
          ) : null}
        </div>
        {/* بنود العقد: كلها اختيارية، والفاضي مش بيطبع */}
        <div className="mt-3 rounded-xl border border-line bg-panel2/60 p-3">
          <div className="mb-2 text-sm font-bold">{t("بنود العقد (اختياري)", "Contract terms (optional)")}</div>
          <div className="grid gap-2 sm:grid-cols-2">
            {CONTRACT_EXTRAS.map((label) => (
              <Field key={label} label={label}>
                <Input value={(sell?.extras ?? []).find((e) => e.label === label)?.value ?? ""}
                  data-contract-extra={label}
                  onChange={(e) => {
                    const rows = [...(sell?.extras ?? [])];
                    const at = rows.findIndex((r) => r.label === label);
                    const next = { label, value: e.target.value };
                    if (at >= 0) rows[at] = next; else rows.push(next);
                    setSell({ ...(sell ?? blankSell), extras: rows });
                  }} />
              </Field>
            ))}
          </div>
          {(sell?.extras ?? []).filter((e) => !CONTRACT_EXTRAS.includes(e.label)).map((row, i) => (
            <div key={`own-${i}`} className="mt-2 grid gap-2 sm:grid-cols-2">
              <Field label={t("اسم البند", "Field name")}>
                <Input value={row.label} onChange={(e) => {
                  const rows = [...(sell?.extras ?? [])];
                  const at = rows.findIndex((r) => r === row);
                  if (at >= 0) rows[at] = { ...row, label: e.target.value };
                  setSell({ ...(sell ?? blankSell), extras: rows });
                }} />
              </Field>
              <Field label={t("القيمة", "Value")}>
                <Input value={row.value} onChange={(e) => {
                  const rows = [...(sell?.extras ?? [])];
                  const at = rows.findIndex((r) => r === row);
                  if (at >= 0) rows[at] = { ...row, value: e.target.value };
                  setSell({ ...(sell ?? blankSell), extras: rows });
                }} />
              </Field>
            </div>
          ))}
          <Btn kind="ghost" className="mt-2" data-contract-add
            onClick={() => setSell({ ...(sell ?? blankSell), extras: [...(sell?.extras ?? []), { label: "", value: "" }] })}>
            {t("+ بند تاني", "+ Another field")}
          </Btn>
        </div>
        <p className="mt-3 text-xs text-mute">
          {t("البيع بيعمل عقد بيع مطبوع: المخزون بيخرج والإيراد والتكلفة بيتسجلوا زي الأول، والحالة تبقى مباعة — مرة واحدة بس.",
             "The sale produces a printed sale contract: stock out, revenue and cost are recorded exactly as before, and the car is marked sold — once.")}
        </p>
        <div className="mt-4 flex justify-end gap-2"><Btn kind="ghost" onClick={() => setSell(null)}>{t("إلغاء", "Cancel")}</Btn>
          <Btn onClick={sellCar} data-sell-confirm>{t("بيع", "Sell")}</Btn></div>
      </Modal>

      {/* حالة جديدة */}
      <Modal open={newStatus} onClose={() => setNewStatus(false)} title={t("حالة جديدة", "New status")}>
        <Field label={t("اسم الحالة", "Status name")}>
          <Input autoFocus value={statusDraft} onChange={(e) => setStatusDraft(e.target.value)} placeholder={t("مثلاً: عند السمكري", "e.g. at the body shop")} />
        </Field>
        <div className="mt-4 flex justify-end gap-2"><Btn kind="ghost" onClick={() => setNewStatus(false)}>{t("إلغاء", "Cancel")}</Btn>
          <Btn onClick={() => { if (statusDraft.trim()) { set("status", statusDraft.trim()); } setNewStatus(false); setStatusDraft(""); }}>{t("استخدمها", "Use it")}</Btn></div>
      </Modal>
    </div>
  );
}

function Panel({ title, action, children }: { title: string; action?: React.ReactNode; children: React.ReactNode }) {
  return <section className="rounded-2xl border border-line bg-panel p-4 shadow-card">
    <div className="mb-3 flex items-center justify-between gap-2">
      <h2 className="text-sm font-extrabold">{title}</h2>{action}
    </div>
    {children}
  </section>;
}

function TextField({ label, value, onChange, numeric, date, className }: {
  label: string; value: string | number; onChange: (v: string) => void; numeric?: boolean; date?: boolean; className?: string;
}) {
  return <label className={cx("block", className)}>
    <span className="mb-1 block text-[11px] font-semibold text-mute">{label}</span>
    <input value={String(value ?? "")} inputMode={numeric ? "numeric" : undefined} type={date ? "date" : "text"}
      onChange={(e) => onChange(e.target.value)}
      className={cx("w-full rounded-xl border border-line bg-panel2 px-3 py-2 text-sm font-bold text-ink outline-none focus:border-accent",
        numeric && "num")} />
  </label>;
}

function DateField({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  return <label className="block">
    <span className="mb-1 block text-[11px] font-semibold text-mute">{label}</span>
    <DateInput value={value ?? ""} onChange={onChange}
      className="w-full rounded-xl border border-line bg-panel2 px-3 py-2 text-sm font-bold text-ink outline-none focus:border-accent" />
  </label>;
}

/** الحالة: بتتعرض باسمها العربي وبتتحفظ بقيمتها، وأي حالة جديدة بتتكتب زي ما هي. */
function StatusField({ value, label, options, onChange, label_text }: {
  value: string; label: string; options: { value: string; label: string }[];
  onChange: (v: string) => void; label_text: string;
}) {
  const known = options.find((o) => o.value === value || o.label === value);
  return <label className="block">
    <span className="mb-1 flex items-center justify-between text-[11px] font-semibold text-mute">
      {label_text}
    </span>
    <input list="car-status-list" value={known ? known.label : (label || value)} data-car-status
      onChange={(e) => { const hit = options.find((o) => o.label === e.target.value); onChange(hit ? hit.value : e.target.value); }}
      className="w-full rounded-xl border border-line bg-panel2 px-3 py-2 text-sm font-bold text-ink outline-none focus:border-accent" />
    <datalist id="car-status-list">{options.map((o) => <option key={o.value} value={o.label} />)}</datalist>
  </label>;
}

/** خانة نص حر بقايمة اقتراحات من اللي اتكتب قبل كده — مش قايمة مقفولة. */
function Suggest({ label, value, field, onChange, statusOptions, className }: {
  label: string; value: string; field: string; onChange: (v: string) => void;
  statusOptions?: { value: string; label: string }[]; className?: string;
}) {
  // الحالة ليها مصدرها (cars/statuses)، وباقي الخانات بتاخد قايمة اللي اتكتب قبل كده
  const list = useAsync<{ values: string[] }>(
    () => (statusOptions ? Promise.resolve({ values: [] }) : api("cars/suggestions", { query: { field } })),
    [field, !!statusOptions]);
  const options = statusOptions ? statusOptions.map((s) => s.value) : (list.data?.values ?? []);
  return <label className={cx("block", className)}>
    <span className="mb-1 flex items-center justify-between text-[11px] font-semibold text-mute">
      {label}
    </span>
    <input list={`car-sg-${field}`} value={value ?? ""} title={value ?? ""} onChange={(e) => onChange(e.target.value)}
      className="w-full rounded-xl border border-line bg-panel2 px-3 py-2 text-sm font-bold text-ink outline-none focus:border-accent" />
    <datalist id={`car-sg-${field}`}>{options.filter(Boolean).map((o) => <option key={o} value={o} />)}</datalist>
  </label>;
}

const blankPlan = { total: "", down: "", months: "12", mode: "none", value: "" };

const blankSell = { price: "", method: "cash", customer: "", useDeposit: false, trade: false,
  tradeValue: "", tradeBrand: "", tradeModel: "", tradeYear: "", tradePlate: "",
  nationalId: "", address: "", extras: [] as { label: string; value: string }[] };

// بنود العقد: اقتراحات جاهزة — اللي يتكتب بس هو اللي بيطبع، وأي بند تاني بيتضاف بالاسم.
const CONTRACT_EXTRAS = ["مدة الضمان", "العداد وقت البيع", "رقم الحجز", "مكان التسليم",
  "اسم الشاهد", "شروط خاصة"];

const dmY = (iso?: string | null) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? "");
  return m ? `${m[3]}/${m[2]}/${m[1]}` : (iso || "—");
};

function ReadOnly({ label, value }: { label: string; value: string }) {
  return <div>
    <div className="mb-1 text-[11px] font-semibold text-mute">{label}</div>
    <div className="rounded-xl border border-line bg-panel2 px-3 py-2 text-sm font-bold">{value}</div>
  </div>;
}

function CostRow({ label, value, onAdd }: { label: string; value: number; onAdd?: () => void }) {
  return <li className="flex items-center justify-between gap-2 py-1.5">
    <span className="text-mute">{label}</span>
    <span className="flex items-center gap-2">
      <span className="num font-bold">{money(value)}</span>
      {onAdd && <button type="button" onClick={onAdd} title="إضافة"
        className="grid h-6 w-6 place-items-center rounded-md border border-accent/40 text-accent hover:bg-accent/10">+</button>}
    </span>
  </li>;
}
