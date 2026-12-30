"use client";
// شاشة العربيات: قايمة المعرض. كل عربية سطر واحد فيه صورتها واسمها ولوحتها وحالتها وسعرها
// وتكلفتها الحقيقية وربحها المتوقع — والضغط على السطر بيفتح ملف العربية.
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { moneyInt as money, num } from "@/lib/format";
import { useModules } from "@/lib/modules";
import { Btn, Card, Field, Input, Modal, Page, Table, Td, cx, useAsync } from "@/components/ui";
import { KpiCard } from "@/components/KpiCard";
import { resetTones } from "@/lib/kpiTones";
import { CarPlaceholder } from "@/components/CarPlaceholder";


type Vehicle = {
  product_id: number; code: string; name: string; brand: string | null; model: string | null;
  model_year: number | null; plate_no: string | null; chassis_no: string | null; car_kind?: string | null;
  status: string; status_label: string; asking_price: number; asking_price_max?: number | null; real_cost: number;
  expected_profit: number | null; purchase_price: number; photo: string | null; days_in_showroom?: number | null;
  profit?: number;
};

/* ألوان الحالات: برتقالي للجاهزة للبيع، أحمر هادي للمباعة، ورمادي لكل اللي لسه مش جاهز.
   مفيش أخضر في المعرض (قرار المستخدم). */
const STATUS_TONE: Record<string, string> = {
  ready: "bg-accent/15 text-accent border-accent/40",
  sold: "bg-bad/12 text-bad border-bad/35",
  reserved: "bg-panel2 text-mute border-line",
  delivered: "bg-panel2 text-mute border-line",
  under_purchase: "bg-panel2 text-mute border-line",
  received: "bg-panel2 text-mute border-line",
  inspection: "bg-panel2 text-mute border-line",
  service: "bg-panel2 text-mute border-line",
};

export default function CarsPage() {
  const { t, can, toast, err } = useApp();
  const { enabled, loading } = useModules();
  const on = enabled("cars");
  const router = useRouter();
  const list = useAsync<{ vehicles: Vehicle[] }>(() => (on ? api("cars/vehicles") : Promise.resolve({ vehicles: [] })), [on]);
  const sts = useAsync<{ statuses: { value: string; label: string }[] }>(
    () => (on ? api("cars/statuses") : Promise.resolve({ statuses: [] })), [on]);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  // ?old=30 جاي من زرار «+ ٣٠ يوم» في الرئيسية: يعرض اللي واقف في المعرض ٣٠ يوم أو أكتر.
  const [old, setOld] = useState(0);
  useEffect(() => { const v = Number(new URLSearchParams(window.location.search).get("old") || 0); if (v > 0) setOld(v); }, []);
  const [open, setOpen] = useState(false);
  /* ملصقات العربيات: معاينة جوه نافذة وطباعة — كان بيستخدم window.open اللي بيتقفل في شل سطح
     المكتب فالمستخدم كان بيدوس ومفيش أي حاجة بتحصل. */
  const [labelsOpen, setLabelsOpen] = useState(false);
  const [labelIds, setLabelIds] = useState<number[]>([]);
  const mayEdit = can("cars.update");

  const rows = list.data?.vehicles ?? [];
  const shown = useMemo(() => rows.filter((v) => {
    if (status && v.status !== status) return false;
    if (old > 0 && (v.status === "sold" || v.status === "delivered" || Number((v as any).days_in_showroom ?? 0) < old)) return false;   // الخادم بيرجّع الحالة القانونية (available → ready)
    const k = q.trim().toLowerCase();
    if (!k) return true;
    return [v.brand, v.model, v.name, v.plate_no, v.chassis_no, String(v.model_year ?? "")]
      .some((x) => (x ?? "").toString().toLowerCase().includes(k));
  }), [rows, q, status, old]);

  // الكروت بتحسب اللي لسه في المعرض بس؛ المتباع ليه كارته «ربح محقق» لوحده.
  const totals = useMemo(() => {
    const onLot = shown.filter((v) => v.status !== "sold" && v.status !== "delivered");
    const done = shown.filter((v) => v.status === "sold" || v.status === "delivered");
    return {
      count: onLot.length,
      cost: onLot.reduce((s, v) => s + Number(v.real_cost || 0), 0),
      profit: onLot.reduce((s, v) => s + Number(v.expected_profit ?? 0), 0),
      asking: onLot.reduce((s, v) => s + Number(v.asking_price || 0), 0),
      realised: done.reduce((s, v) => s + Number(v.profit ?? 0), 0),
      sold: done.length,
    };
  }, [shown]);

  if (!loading && !on) {
    return <Page title={t("قايمة العربيات", "Cars list")}>
      <Card><div className="flex min-h-[46vh] flex-col items-center justify-center gap-2 text-center">
        <span className="grid h-12 w-12 place-items-center rounded-2xl bg-accent/12 text-accent"><svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round"><path d="M4 16v3h3v-3M17 16v3h3v-3M3 16h18v-4l-2-5H5l-2 5v4z" /></svg></span>
        <p className="text-[15px] font-black">{t("وحدة العربيات مقفولة", "The cars module is off")}</p>
        <p className="max-w-[42ch] text-sm text-mute">{t("شغّلها من إعدادات الوحدات والأنشطة التجارية، وبعدها تظهر عربيات المعرض هنا.", "Switch it on in module settings, then the showroom cars show up here.")}</p>
      </div></Card>
    </Page>;
  }

  return (
    <Page fill title={t("قايمة العربيات", "Cars list")} sub={t("كل عربية ملفها: تكلفتها الحقيقية وربحها المتوقع وحالتها", "Every car has a file: real cost, expected profit and status")}
      action={<div className="flex flex-wrap gap-2">
        <Btn kind="ghost" onClick={() => router.push("/cars/purchases")}>{t("مشتريات العربيات", "Car purchases")}</Btn>
        <Btn kind="ghost" onClick={() => setLabelsOpen(true)}>{t("ملصقات العربيات", "Car labels")}</Btn>
        <Btn kind="ghost" onClick={() => resetTones()}>{t("رجّع ألوان الكروت", "Reset card colours")}</Btn>
        <Btn onClick={() => setOpen(true)} disabled={!mayEdit}>{t("+ عربية جديدة", "+ New car")}</Btn>
      </div>}>
      <div className="mb-4 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-5" data-kpi-row>
        <KpiCard always id="cars.available" tone="accent" label={t("عربيات في المعرض", "Cars on the lot")} value={num(totals.count)} unit={t("عربية", "cars")}
          hint={t("اللي واقف دلوقتي", "Standing now")}
          icon={<svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round"><path d="M4 16v3h3v-3M17 16v3h3v-3M3 16h18v-4l-2-5H5l-2 5v4z" /></svg>} />
        <KpiCard always id="cars.asking" tone="charcoal" label={t("سعر البيع المطلوب", "Asking total")} value={money(totals.asking)}
          hint={t("لو اتباعت بالسعر المعلن", "If sold at asking")}
          icon={<svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round"><path d="M4 19V5m0 14h16M8 15l3-4 3 2 4-6" /></svg>} />
        <KpiCard always id="cars.cost" tone="red" label={t("التكلفة الحقيقية", "Real cost")} value={money(totals.cost)}
          hint={t("شراء + مصاريف مرسملة", "Purchase + capitalised costs")}
          icon={<svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round"><path d="M12 3v18M7 8h7a3 3 0 010 6H7" /></svg>} />
        <KpiCard always id="cars.profit" tone="amber" label={t("ربح متوقع", "Expected profit")} value={money(totals.profit)}
          hint={t("للعربيات اللي لسه في المعرض", "Cars still on the lot")}
          icon={<svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round"><path d="M4 17l5-6 4 3 6-8" /></svg>} />
        <KpiCard always id="cars.realised" tone={totals.realised < 0 ? "red" : "amber"} label={t("ربح محقق", "Realised profit")} value={money(totals.realised)}
          hint={t("من", "From") + " " + num(totals.sold) + " " + t("عربية اتباعت", "sold cars")}
          icon={<svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round"><path d="M5 12l5 5L20 7" /></svg>} />
      </div>

      <DueSoonPanel on={on} mayEdit={mayEdit} />

      <Card className="mb-4">
        <div className="flex flex-wrap items-end gap-3">
          <Field label={t("دوّر", "Search")} className="min-w-[240px] flex-1">
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("رقم الشاسيه أو اللوحة أو الماركة", "VIN, plate, brand")} />
          </Field>
          <div className="flex flex-wrap gap-2 pb-1">
            <Chip active={!status} onClick={() => setStatus("")}>{t("الكل", "All")}</Chip>
            {old > 0 && (
              <button data-old-chip onClick={() => { setOld(0); try { history.replaceState(null, "", "/cars"); } catch {} }}
                className="rounded-full border border-accent bg-accent/15 px-3 py-1 text-[11.5px] font-extrabold text-accent">
                {t(`واقفة ${old} يوم أو أكتر`, `Standing ${old}+ days`)} ×
              </button>
            )}
            {(sts.data?.statuses ?? []).filter((s) => !/[A-Za-z]/.test(s.label)).map((s) => (
              <Chip key={s.value} active={status === s.value} onClick={() => setStatus(s.value)}>{s.label}</Chip>
            ))}
          </div>
        </div>
      </Card>

      <Card className="flex flex-1 flex-col">
        {list.loading ? <div className="p-6 text-center text-mute">...</div>
          : shown.length === 0 ? <div className="rounded-xl border border-dashed border-line p-8 text-center text-mute">
            {t("مفيش عربيات مطابقة. سجّل عربية جديدة.", "No cars match. Register one.")}
          </div>
          : <Table widths={[92, "1fr", 130, 130, 140, 150, 140, 110]}
              head={[t("الصورة", "Photo"), t("العربية", "Car"), t("اللوحة", "Plate"), t("الحالة", "Status"),
            t("سعر البيع", "Asking"), t("التكلفة الحقيقية", "Real cost"), t("الربح المتوقع", "Expected profit"), t("أيام في المعرض", "Days")]}>
            {shown.map((v) => (
              <tr key={v.product_id} data-car-row={v.product_id} className="cursor-pointer hover:bg-panel2"
                onClick={() => router.push(`/cars/${v.product_id}`)}>
                <Td>
                  {/* صورة العربية لو موجودة، وإلا رسمة العربية الحديثة (برتقالي لما السطر يبقى مختار) */}
                  <span data-car-thumb={v.product_id}
                    className="grid h-11 w-16 place-items-center overflow-hidden rounded-xl border border-line bg-panel2/70">
                    {v.photo
                      ? <img src={v.photo} alt="" className="h-full w-full object-cover" data-car-photo />
                      : <CarPlaceholder active={false} />}
                  </span>
                </Td>
                <Td>
                  <div className="font-bold">{v.brand ? `${v.brand} ${v.model ?? ""}` : v.name}</div>
                  {/* تحت الاسم: السنة وكود العربية بس — رقم الشاسيه مكانه ملف العربية، مش هنا */}
                  <div className="text-xs text-mute">{v.model_year ?? ""} {v.code ? `· ${v.code}` : ""}</div>
                </Td>
                {/* الجديدة مالهاش لوحة: الخانة بتفضل فاضية تمامًا */}
                <Td>{v.car_kind === "new" ? "" : (v.plate_no || "—")}</Td>
                <Td><span className={cx("inline-block rounded-full border px-2.5 py-0.5 text-xs font-bold",
                  STATUS_TONE[v.status] ?? "bg-panel2 text-mute border-line")}>{v.status_label}</span></Td>
                <Td>{Number(v.asking_price) > 0
                  ? (v.asking_price_max && Number(v.asking_price_max) > Number(v.asking_price)
                      ? <span className="num">{money(v.asking_price)} – {money(v.asking_price_max)}</span>
                      : money(v.asking_price))
                  : "—"}</Td>
                <Td>{money(v.real_cost)}</Td>
                <Td className={v.expected_profit === null || v.expected_profit === undefined ? "" :
                  Number(v.expected_profit) < 0 ? "text-bad" : "text-accent"}>
                  {v.expected_profit === null || v.expected_profit === undefined ? "—" : money(v.expected_profit)}</Td>
                <Td>{v.days_in_showroom ?? "—"}</Td>
              </tr>
            ))}
          </Table>}
        {/* سطر الإجمالي: مثبّت في آخر الكارت — نفس أرقام الكروت اللي فوق، بس في مكان القارئ
            اللي بيتوقعه (آخر الجدول) بدل ما يسيب فراغ كبير تحت ٣ صفوف. */}
        <div className="mt-auto flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-t border-line pt-3 text-[12.5px]">
          <span className="font-black text-ink">{t("إجمالي", "Total")}</span>
          <span className="font-bold text-mute">{num(totals.count)} {t("عربية", "cars")}</span>
          <span className="text-mute">{t("التكلفة", "Cost")}: <b className="num font-black text-ink">{money(totals.cost)}</b></span>
          <span className="text-mute">{t("سعر البيع المطلوب", "Asking total")}: <b className="num font-black text-ink">{money(totals.asking)}</b></span>
          <span className="text-mute">{t("الربح المتوقع", "Expected profit")}: <b className="num font-black text-ink">{money(totals.profit)}</b></span>
        </div>
      </Card>

      <NewCarModal open={open} onClose={() => setOpen(false)} onSaved={(id) => { list.reload(); setOpen(false); router.push(`/cars/${id}`); }} />
      {/* ملصقات العربيات: اختيار العربيات ← معاينة ← طباعة. جوه نافذة، مش تاب خارجي. */}
      <Modal open={labelsOpen} onClose={() => setLabelsOpen(false)} title={t("ملصقات العربيات", "Car labels")} wide>
        <div className="space-y-3" data-labels-modal>
          <div className="max-h-56 overflow-auto rounded-xl border border-line">
            {rows.map((v) => (
              <label key={v.product_id} className="flex cursor-pointer items-center justify-between gap-2 border-b border-line px-3 py-1.5 text-xs font-bold last:border-0">
                <span className="flex items-center gap-2">
                  <input type="checkbox" data-label-pick={v.product_id}
                    checked={labelIds.includes(v.product_id)}
                    onChange={(e) => setLabelIds((cur) => e.target.checked ? [...cur, v.product_id] : cur.filter((x) => x !== v.product_id))} />
                  <span>{v.name}</span><span className="num text-mute">{v.code}</span>
                </span>
                <span className="num text-mute">{v.plate_no ?? "—"}</span>
              </label>))}
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex gap-2">
              <Btn kind="ghost" size="sm" data-label-all onClick={() => setLabelIds(rows.map((v) => v.product_id))}>{t("الكل", "All")}</Btn>
              <Btn kind="ghost" size="sm" data-label-none onClick={() => setLabelIds([])}>{t("مسح التحديد", "Clear")}</Btn>
            </div>
            <div className="flex gap-2">
              <Btn kind="ghost" onClick={() => setLabelsOpen(false)}>{t("إغلاق", "Close")}</Btn>
              <Btn data-label-print disabled={labelIds.length === 0}
                onClick={() => { setLabelsOpen(false); router.push(`/print/cars-label?ids=${labelIds.join(",")}`); }}>
                {t("معاينة وطباعة", "Preview & print")} ({labelIds.length})
              </Btn>
            </div>
          </div>
        </div>
      </Modal>
    </Page>
  );
}

/** كارت رقم في أعلى القايمة. الرقم نفسه ملوّن حسب نوعه: البرتقالي للحاجات، العنبري للأرباح،
    الأحمر الهادي للتكلفة — ومفيش أخضر (قرار المستخدم). */
function Tile({ label, value, tone, hint }: { label: string; value: string; tone?: "accent" | "profit" | "cost" | "sold" | "muted"; hint?: string }) {
  const toneCls = tone === "accent" ? "text-accent" : tone === "profit" ? "text-warn" : tone === "cost" ? "text-bad"
    : tone === "sold" ? "text-warn" : "text-ink";
  return <div className="rounded-2xl border border-line bg-panel p-4">
    <div className="text-xs font-semibold text-mute">{label}</div>
    <div className={cx("num mt-1 text-xl font-extrabold", toneCls)}>{value}</div>
    {hint ? <div className="mt-0.5 text-[11px] text-mute">{hint}</div> : null}
  </div>;
}

function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return <button type="button" onClick={onClick}
    className={cx("rounded-full border px-3 py-1.5 text-xs font-bold transition",
      active ? "border-accent bg-accent/15 text-accent" : "border-line text-mute hover:bg-panel2")}>{children}</button>;
}

function NewCarModal({ open, onClose, onSaved }: { open: boolean; onClose: () => void; onSaved: (id: number) => void }) {
  const { t, toast, err } = useApp();
  const brands = useAsync<{ values: string[] }>(() => (open ? api("cars/suggestions", { query: { field: "brand" } }) : Promise.resolve({ values: [] })), [open]);
  const [f, setF] = useState({ brand: "", model: "", trim: "", model_year: "", color: "", vin: "", engine_no: "",
    plate_no: "", odometer_km: "", fuel: "", gearbox: "", engine_cc: "", branch: "",
    status: "received", purchase_date: "", licence_due: "", notes: "", purchase_price: "", asking_price: "" });
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setF({ ...f, [k]: e.target.value });

  async function save() {
    if (!f.brand.trim() || !f.model.trim()) { toast(t("اكتب ماركة وموديل العربية", "Brand and model are required"), "bad"); return; }
    setBusy(true);
    try {
      const body: Record<string, unknown> = {
        brand: f.brand, model: f.model, trim: f.trim || null, model_year: f.model_year ? Number(f.model_year) : null,
        color: f.color || null, vin: f.vin || null, engine_no: f.engine_no || null, plate_no: f.plate_no || null,
        odometer_km: f.odometer_km ? Number(f.odometer_km) : null, fuel: f.fuel || null, gearbox: f.gearbox || null,
        engine_cc: f.engine_cc ? Number(f.engine_cc) : null, branch: f.branch || null, status: f.status,
        purchase_date: f.purchase_date || null, licence_due: f.licence_due || null, notes: f.notes || null,
        purchase_price: f.purchase_price ? Number(f.purchase_price) : null,
        asking_price: f.asking_price ? Number(f.asking_price) : null,
      };
      const res = await api<{ product_id: number }>("cars/vehicles", { method: "POST", body });
      toast(t("اتسجلت العربية", "Car registered"), "ok");
      onSaved(res.product_id);
    } catch (e) { err(new Error(friendly(e))); } finally { setBusy(false); }
  }

  return <Modal open={open} onClose={onClose} title={t("عربية جديدة", "New car")} wide>
    <div className="grid gap-3 sm:grid-cols-2">
      <Field label={t("العلامة", "Brand")}>
        <Input list="car-brand-list" value={f.brand} onChange={set("brand")} placeholder={t("هيونداي، كيا…", "Hyundai, Kia…")} />
        <datalist id="car-brand-list">{(brands.data?.values ?? []).map((b) => <option key={b} value={b} />)}</datalist>
      </Field>
      <Field label={t("الموديل", "Model")}><Input value={f.model} onChange={set("model")} placeholder={t("إلنترا HD", "Elantra HD")} /></Field>
      <Field label={t("الفئة", "Trim")}><Input value={f.trim} onChange={set("trim")} placeholder={t("مستعملة — ممتازة", "Used — excellent")} /></Field>
      <Field label={t("سنة الصنع", "Model year")}><Input inputMode="numeric" value={f.model_year} onChange={set("model_year")} placeholder="2019" /></Field>
      <Field label={t("اللون", "Colour")}><Input value={f.color} onChange={set("color")} /></Field>
      <Field label={t("رقم الشاسيه (VIN)", "VIN")} hint={t("مينفعش يتكرر", "Cannot repeat")}><Input value={f.vin} onChange={set("vin")} /></Field>
      <Field label={t("رقم الموتور", "Engine no")}><Input value={f.engine_no} onChange={set("engine_no")} /></Field>
      <Field label={t("اللوحة", "Plate")}><Input value={f.plate_no} onChange={set("plate_no")} /></Field>
      <Field label={t("العداد (كم)", "Odometer")}><Input inputMode="numeric" value={f.odometer_km} onChange={set("odometer_km")} /></Field>
      <Field label={t("الوقود", "Fuel")}><Input value={f.fuel} onChange={set("fuel")} placeholder={t("بنزين 92", "Petrol 92")} /></Field>
      <Field label={t("الفتيس", "Gearbox")}><Input value={f.gearbox} onChange={set("gearbox")} placeholder={t("اوتوماتيك", "Automatic")} /></Field>
      <Field label={t("سعة الموتور (cc)", "Engine cc")}><Input inputMode="numeric" value={f.engine_cc} onChange={set("engine_cc")} /></Field>
      <Field label={t("الفرع", "Branch")}><Input value={f.branch} onChange={set("branch")} /></Field>
      <Field label={t("تاريخ الشراء", "Purchase date")}><Input type="date" value={f.purchase_date} onChange={set("purchase_date")} /></Field>
      <Field label={t("الرخصة تنتهي", "Licence expiry")}><Input type="date" value={f.licence_due} onChange={set("licence_due")} /></Field>
      <Field label={t("سعر الشراء", "Purchase price")} hint={t("بيتحسب في التكلفة الحقيقية والقيد", "Goes into real cost and the books")}>
        <Input inputMode="decimal" value={f.purchase_price} onChange={set("purchase_price")} /></Field>
      <Field label={t("سعر البيع المطلوب", "Asking price")}><Input inputMode="decimal" value={f.asking_price} onChange={set("asking_price")} /></Field>
      <Field label={t("ملاحظات", "Notes")} className="sm:col-span-2">
        <textarea value={f.notes} onChange={set("notes")} rows={2} className="w-full rounded-xl border border-line bg-bg px-3 py-2.5 text-sm" />
      </Field>
    </div>
    <div className="mt-4 flex justify-end gap-2">
      <Btn kind="ghost" onClick={onClose}>{t("إلغاء", "Cancel")}</Btn>
      <Btn onClick={save} disabled={busy}>{t("حفظ العربية", "Save car")}</Btn>
    </div>
  </Modal>;
}

/* الأقساط اللي على الناس: قسط قبل معاده (3 أيام افتراضي، ولكل عقد رقمه) أو متأخر.
   نفس خطط الأقساط اللي في عقود البيع — مفيش نظام تاني للتقسيط. */
/* التاريخ بيتقري زي ما البيت بيتكلم: 18/12/2026 مش 2026/12/18. */
const dmy = (iso: string) => { const [y, m, d] = (iso || "").split("-"); return y && m && d ? `${d}/${m}/${y}` : iso; };

type DueRow = { part_id: number; plan_id: number; due_on: string; amount: number; interest: number;
  days_left: number; late: boolean; customer_name: string; customer_phone: string | null;
  reminder_days: number; product_id: number; car: string | null };

function DueSoonPanel({ on, mayEdit }: { on: boolean; mayEdit: boolean }) {
  const { t, toast, err } = useApp();
  const router = useRouter();
  const due = useAsync<{ count: number; late_count: number; late_total: number; rows: DueRow[] }>(
    () => (on ? api("cars/installments/due-soon")
      : Promise.resolve({ count: 0, late_count: 0, late_total: 0, rows: [] as DueRow[] })), [on]);
  const [busy, setBusy] = useState(0);
  const rows = due.data?.rows ?? [];
  if (!on || (rows.length === 0 && !due.loading)) return null;

  async function pay(r: DueRow) {
    setBusy(r.part_id);
    try {
      await api(`cars/installments/${r.part_id}/pay`, { method: "POST" });
      toast(t("اتحصّل القسط", "Instalment collected"), "ok");
      due.reload();
    } catch (e) { err(e); } finally { setBusy(0); }
  }

  return <Card className="mb-4">
    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-sm font-extrabold">{t("أقساط مستحقة قريب", "Instalments due soon")}</h2>
        {(due.data?.late_count ?? 0) > 0 ? <span className="rounded-full border border-bad/40 bg-bad/15 px-2 py-0.5 text-xs font-bold text-bad"
          data-due-late>
          {t("متأخر", "Late")}: {num(due.data?.late_count)} · {money(due.data?.late_total)}
        </span> : null}
      </div>
      <Btn kind="ghost" onClick={() => due.reload()}>{t("تحديث", "Refresh")}</Btn>
    </div>
    <Table head={[t("الاستحقاق", "Due"), t("العميل", "Customer"), t("العربية", "Car"), t("المبلغ", "Amount"),
      t("الحالة", "Status"), ""]}>
      {rows.map((r) => (
        <tr key={r.part_id} data-due-part={r.part_id}>
          <Td><span dir="ltr">{dmy(r.due_on)}</span></Td>
          <Td>
            <div className="font-bold">{r.customer_name}</div>
            {r.customer_phone ? <div className="text-xs text-mute">{r.customer_phone}</div> : null}
          </Td>
          <Td><span className="cursor-pointer hover:underline" onClick={() => router.push(`/cars/${r.product_id}`)}>
            {r.car ?? `#${r.product_id}`}</span></Td>
          <Td>{money(r.amount)}</Td>
          <Td><span className={cx("inline-block rounded-full border px-2.5 py-0.5 text-xs font-bold",
            r.late ? "bg-bad/15 text-bad border-bad/40" : "bg-warn/15 text-warn border-warn/40")}>
            {r.late ? `${t("متأخر", "Late")} ${num(Math.abs(r.days_left))} ${t("يوم", "d")}`
              : `${t("باقي", "In")} ${num(r.days_left)} ${t("يوم", "d")}`}
          </span></Td>
          <Td>{mayEdit ? <Btn kind="ghost" disabled={busy === r.part_id} onClick={() => pay(r)}
            data-due-pay={r.part_id}>{t("تحصيل", "Collect")}</Btn> : null}</Td>
        </tr>
      ))}
    </Table>
  </Card>;
}
