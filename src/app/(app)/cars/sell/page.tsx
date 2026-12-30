"use client";
// بيع عربية — شاشة بيع بمراحل (مش مودال): العربية، العميل، السعر، الدفع، الاستبدال،
// المراجعة، الفاتورة والتحصيل، التسليم.
// الفلوس والقيود بتترحّل من مسار البيع الموجود في الباك اند؛ الشاشة بتجمع وبتعرض بس.
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { setLeaveGuard, beginLeave } from "@/lib/leaveGuard";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { CarPlaceholder } from "@/components/CarPlaceholder";
import { moneyInt as money, num } from "@/lib/format";
import { Btn, Card, Field, Input, Modal, Page, cx, useAsync } from "@/components/ui";

type Car = {
  product_id: number; name: string; code: string; brand: string | null; model: string | null;
  model_year: number | null; chassis_no: string | null; odometer_km: number | null; plate_no: string | null;
  asking_price: number; real_cost: number; expected_profit: number | null; status: string; status_label: string;
  branch: string | null; photo: string | null; eligible: boolean; block_reason: string | null; trim?: string | null;
  reserved_by?: string | null; reserved_amount?: number | null; reserved_until?: string | null;
};
type Person = { name: string; phone: string | null; customer_id: number | null; cars: number;
  bought: number; outstanding: number; overdue: number; last_buy: string | null };
type PayRow = { kind: string; amount: string; method_code: string; bank_name: string; reference: string;
  cheque_no: string; cheque_bank: string; cheque_due_on: string; card_ref: string;
  finance_entity: string; finance_ref: string; instalment_months: string; instalment_first_due: string;
  interest: string };
type DealView = { id: number; status: string; payment_status: string; delivery_status: string;
  min_price: number; below_min: boolean; approved_by_id: number | null; approved_at: string | null;
  collected: number; deferred: number; financed: number; remaining: number; net_total: number;
  invoice_id: number | null; invoice_number?: string | null; plan_id: number | null; sale_contract_id: number | null;
  tradein: { value: number; fair: number | null; approved_by_id: number | null } | null;
  delivery: Record<string, unknown> | null };

const STEPS = [
  ["العربية", "Car"], ["العميل", "Customer"], ["السعر", "Price"], ["الدفع", "Payment"],
  ["الاستبدال", "Trade-in"], ["المراجعة", "Review"], ["الفاتورة", "Invoice"], ["التسليم", "Delivery"],
] as const;

// الطرق المؤجلة (مش بتدخل الخزينة دلوقتي). الطرق المحصّلة بتيجي من طرق الدفع اللي هو مضيفها.
const bucketOf = (code: string) => (code === "card" ? "card" : code === "bank_transfer" ? "bank_transfer" : "cash");
const KINDS: [string, string, string][] = [
  ["cash", "نقدي", "Cash"], ["bank_transfer", "تحويل بنكي", "Bank transfer"],
  ["card", "بطاقة بنكية", "Card"], ["cheque", "شيك", "Cheque"],
  ["instalment", "تقسيط داخلي", "Internal instalment"], ["finance", "تمويل بنكي", "Bank finance"],
  // آجل: مفيش دفعة دلوقتي، والباقي مديونية على العميل (1200) — من غير جدول أقساط.
  ["credit", "آجل — الباقي على العميل", "On credit — the rest is owed"],
];
const COLLECTED = new Set(["cash", "bank_transfer", "card"]);
const STATUS_AR: Record<string, string> = { draft: "مسودة", pending_approval: "في انتظار الموافقة",
  approved: "معتمدة", reserved: "محجوزة", cancelled: "ملغاة", returned: "مرتجعة" };
const emptyPerson = { name: "", phone: "", phone2: "", national_id: "", address: "", email: "",
  kind: "فرد", source: "", owner_employee: "" };
const emptyPay = (kind = "cash"): PayRow => ({ kind, amount: "", method_code: kind, bank_name: "", reference: "",
  cheque_no: "", cheque_bank: "", cheque_due_on: "", card_ref: "", finance_entity: "", finance_ref: "",
  instalment_months: "", instalment_first_due: "", interest: "" });
// أرقام عربية/فارسية بتتحول لاتيني قبل الحساب — لو المستخدم كتب ١٥٠٠٠٠٠ تتقرا صح
const digits = (v: string) => v
  .replace(/[\u0660-\u0669]/g, (d) => String("٠١٢٣٤٥٦٧٨٩".indexOf(d)))
  .replace(/[\u06f0-\u06f9]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)))
  .replace(/[^0-9.]/g, "");
const emptyTrade = { on: false, brand: "", model: "", year: "", chassis_no: "", plate_no: "", odometer_km: "",
  condition: "", inspection: "", photos: "", value: "", fair: "" };
const num0 = (v: string | number | null | undefined) => Number(v || 0) || 0;

export default function SellCarPage() {
  const router = useRouter();
  const [carInv, setCarInv] = useState<number | null>(null);
  const { t, can, toast, err, me } = useApp();
  // الموظف المسؤول: قايمة من حسابات المستخدمين الحقيقية (مش كتابة حرة)، والافتراضي اللي داخل
  const staff = useAsync<any[]>(() => api("users").catch(() => []), []);
  const staffName = (id: string) => {
    const u = (staff.data ?? []).find((x: any) => String(x.id) === String(id));
    return u ? (u.full_name || u.username) : null;
  };
  const mayEdit = can("cars.update");
  const mayApprove = can("cars.approve");
  const [step, setStep] = useState(0);
  const [kind, setKind] = useState<"new" | "used">("used");
  const [car, setCar] = useState<Car | null>(null);
  useEffect(() => {
    if (!car?.product_id) { setGuard(null); return; }
    let live = true;
    void (async () => {
      try {
        const g = await api<{ ok: boolean; reason: string | null }>(`cars/vehicles/${car.product_id}/sale-guard`);
        if (live) setGuard(g);
      } catch { if (live) setGuard(null); }
    })();
    return () => { live = false; };
  }, [car?.product_id, step]);
  const [person, setPerson] = useState<Person | null>(null);
  const [form, setForm] = useState({ ...emptyPerson });
  const [q, setQ] = useState("");
  const [f, setF] = useState({ brand: "", model: "", year: "", branch: "", min: "", max: "" });
  const [price, setPrice] = useState({ agreed: "", discount: "", discount_reason: "", extra_fees: "", broker: "", salesperson: "", broker_id: "" });
  const [pays, setPays] = useState<PayRow[]>([emptyPay()]);
  const [trade, setTrade] = useState({ ...emptyTrade });
  const [deal, setDeal] = useState<DealView | null>(null);
  const [busy, setBusy] = useState(false);
  const [cancelNote, setCancelNote] = useState("");
  const [issued, setIssued] = useState<{ invoice?: string | number | null; plan?: number | null; collected?: number; remaining?: number } | null>(null);
  // رسالة الرفض من السيرفر بتفضل على الشاشة (مش توست بيختفي) لحد ما المشكلة تتصلح
  const [saleError, setSaleError] = useState<string>("");
  /* سبب منع البيع بيتقرا من السيرفر لحظة المراجعة (مش من حمولة القايمة اللي ممكن تكون قديمة):
     لو الفحص ناقص، البند يبان أحمر قبل الضغط مش بعده. */
  const [guard, setGuard] = useState<{ ok: boolean; reason: string | null } | null>(null);
  // رصيد الخزينة الحقيقي: عشان لو التحصيل مش مغطي السحب، التحذير يبان قبل الحفظ مش بعده
  const [cash, setCash] = useState<number | null>(null);
  useEffect(() => {
    let live = true;
    void (async () => {
      try {
        const r = await api<{ accounts: { balance: string; is_active: boolean }[]; total?: string }>("treasury/accounts");
        if (!live) return;
        const t0 = r.accounts.filter((a) => a.is_active).reduce((sum, a) => sum + Number(a.balance || 0), 0);
        setCash(Number.isFinite(t0) ? t0 : null);
      } catch { if (live) setCash(null); }
    })();
    return () => { live = false; };
  }, []);
  // البيع تحت التكلفة: الباك اند بيرد 409 برسالة الخسارة، والشاشة بتسأل صاحب المعرض مرة واحدة
  const [lossMsg, setLossMsg] = useState<string | null>(null);
  // شروط العقد: بتتحمّل من العقد وبتتحفظ عليه — نفس بنود الورقة المطبوعة
  const [terms, setTerms] = useState<string>("");
  const [termsBusy, setTermsBusy] = useState(false);
  const [delivered, setDelivered] = useState(false);
  const [del, setDel] = useState({ receiver_name: "", delivered_at: "", odometer_km: "", car_condition: "",
    keys_count: "", documents: "", accessories: "", photos: "", customer_signature: "", staff_signature: "", note: "" });

  /* حماية البيانات المش متحفظة: لو اختار عربية، أو كتب عميل، أو دخل مبلغ، أو بدأ عقد،
     أي خروج من الشاشة (زرار الرجوع، تاب ×، Esc، Alt+←، أي لينك) بيسأل الأول نعم/لا.
     «لا» بترجّعه لنفس الحالة بالحرف، و«نعم» بتمسح الشاشة ومفيش أي حاجة بتتسجل. */
  const [leaveTo, setLeaveTo] = useState<string | null>(null);
  const skipLeave = useRef(false);
  const leaving = useRef(false);
  const pendingProceed = useRef<(() => void) | null>(null);
  const pendingEl = useRef<HTMLElement | null>(null);
  const dirty = !!car || !!person || !!deal || !!issued || trade.on
    || pays.some((p) => num0(p.amount) > 0)
    || [form.name, form.phone, form.phone2, form.national_id, form.address, form.email, form.source, form.owner_employee,
        price.discount, price.discount_reason, price.extra_fees, price.broker, price.salesperson]
        .some((v) => String(v ?? "").trim() !== "");
  useEffect(() => {
    if (!dirty) return;
    const before = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ""; };
    const SEL = 'a[href], [aria-label="close-tab"], [aria-label="back"], [data-sale-leave]';
    const click = (e: MouseEvent) => {
      if (skipLeave.current || leaving.current || e.defaultPrevented || e.button !== 0) return;
      const hit = (e.target as HTMLElement | null)?.closest?.(SEL) as HTMLElement | null;
      if (!hit) return;
      const href = hit.getAttribute("href") ?? "";
      if (href.startsWith("#") || href.startsWith("javascript") || href === location.pathname + location.search) return;
      e.preventDefault(); e.stopPropagation();
      pendingEl.current = hit; setLeaveTo("el");
    };
    const pop = () => { if (leaving.current) return; window.history.pushState(null, "", location.href); setLeaveTo("__back__"); };
    setLeaveGuard(({ proceed }) => { if (leaving.current) return false; pendingProceed.current = proceed; setLeaveTo("el"); return true; });
    window.addEventListener("beforeunload", before);
    document.addEventListener("click", click, true);
    window.addEventListener("popstate", pop);
    return () => {
      window.removeEventListener("beforeunload", before);
      document.removeEventListener("click", click, true);
      window.removeEventListener("popstate", pop);
      setLeaveGuard(null);
    };
  }, [dirty]);

  function clearSale() {
    setCar(null); setPerson(null); setForm({ ...emptyPerson }); setStep(0); setDeal(null); setIssued(null);
    setDelivered(false); setPays([emptyPay()]); setTrade({ ...emptyTrade }); setQ(""); setTerms("");
    setPrice({ agreed: "", discount: "", discount_reason: "", extra_fees: "", broker: "", salesperson: "", broker_id: "" });
    setDel({ receiver_name: "", delivered_at: "", odometer_km: "", car_condition: "",
      keys_count: "", documents: "", accessories: "", photos: "", customer_signature: "", staff_signature: "", note: "" });
  }
  function leaveNow() {
    beginLeave(skipLeave, leaving);
    const to = leaveTo; const el = pendingEl.current;
    setLeaveTo(null); pendingEl.current = null;
    clearSale();
    if (to === "clear") return;                       // «إلغاء» جوه الشاشة: نمسح ونقف مكانا
    if (to === "__back__") { router.back(); return; }
    if (pendingProceed.current) { const go = pendingProceed.current; pendingProceed.current = null; go(); return; }
    if (el) { el.click(); return; }
    if (to && to !== "el") router.push(to);
  }

  const list = useAsync<{ vehicles: Car[] }>(() => api("cars/sellable"), []);
  const payMethods = useAsync<any[]>(() => api("payment-methods").catch(() => []), []);
  const brokers = useAsync<{ brokers: { id: number; name: string; commission_kind: string; commission_value: number }[] }>(() => api("cars/brokers"), []);
  const found = useAsync<{ customers: Person[] }>(() => api(`cars/customer-search?q=${encodeURIComponent(q)}`), [q]);
  const history = useAsync<{ plans?: unknown[] }>(
    () => (person?.name ? api(`cars/customer?name=${encodeURIComponent(person.name)}`) : Promise.resolve({})), [person?.name]);

  useEffect(() => {
    if (car && !price.agreed) setPrice((p) => ({ ...p, agreed: String(Math.round(num0(car.asking_price))) }));
  }, [car]);

  const cars = list.data?.vehicles ?? [];
  // شاشة البيع بتعرض المتاح بس: العربية المتباعة مش بتظهر ولا بتطلع في البحث، فمستحيل تتباع مرتين.
  // البحث بيغطي الاسم والماركة والموديل واللوحة والشاسيه والسنة — عشان لو كتب لوحة عربية
  // متباعة يقولّه إنها متباعة، مش يقول «مفيش عربيات».
  const hay = (c: any) => [c.brand, c.model, c.name, c.plate_no, c.chassis_no, c.model_year]
    .filter((x) => x !== null && x !== undefined && String(x).trim() !== "").join(" ").toLowerCase();
  const searchTerms = [f.brand, f.model, f.branch].map((x) => (x ?? "").trim().toLowerCase()).filter(Boolean);
  const matches = (c: any) =>
    searchTerms.every((tm) => hay(c).includes(tm)) &&
    (!f.year || String(c.model_year ?? "") === f.year) &&
    (!f.min || c.asking_price >= Number(f.min)) && (!f.max || c.asking_price <= Number(f.max));
  /* العربية المحجوزة لصفقة استبدال بتفضل ظاهرة وعليها سبب المنع — مش تختفي من الشاشة
     كأنها اتباعت. باقي العربيات غير المتاحة (متباعة/حالة تانية) زي ما هي: مش في القايمة. */
  const heldForExchange = (c: Car) => ((c as { sale_block?: string | null }).sale_block ?? "").includes("صفقة استبدال");
  const reservedBy = (c: Car | null) => (c as { reserved_by?: string | null } | null)?.reserved_by ?? "";
  const nameKey = (v: string) => (v || "").replace(/\s+/g, " ").trim().toLowerCase();
  const buyerName = () => (person?.name || form.name || "").trim();
  const filtered = cars.filter((c) => (c.eligible || heldForExchange(c) || !!reservedBy(c)) && matches(c));
  // لو كتب شاسيه/لوحة عربية متباعة: نقولّه إنها متباعة، مش نعرضها كأنها للبيع
  const soldHit = cars.find((c) => !c.eligible && matches(c) &&
    (f.brand || f.model || f.year || f.branch || f.min || f.max));

  // خيارات الدفع: كل طريقة دفع حقيقية عنده (كاش/فودافون/بطاقة/أي حاجة ضافها) + المؤجلة
  const kindOptions: { value: string; kind: string; label: string }[] = [
    ...((payMethods.data ?? []) as any[]).map((m) => ({
      value: String(m.code), kind: bucketOf(String(m.code)),
      label: String(m.name_ar ?? m.name_en ?? m.code) })),
    ...KINDS.filter(([k]) => ["cheque", "instalment", "finance", "credit"].includes(k))
      .map(([k, a, e]) => ({ value: k, kind: k, label: t(a, e) })),
  ];
  const agreed = num0(price.agreed);
  const asking = num0(car?.asking_price);
  // الخصم: لو المستخدم كتبه بنستخدمه، ولو كتب السعر المتفق نحسبه من الفرق
  const discount = price.discount !== "" ? num0(price.discount) : Math.max(asking - agreed, 0);
  const extra = num0(price.extra_fees);
  const broker = num0(price.broker);
  const salesComm = num0(price.salesperson);
  const net = agreed + extra;
  const cost = num0(car?.real_cost);
  const profit = net - cost - broker - salesComm;
  const margin = net > 0 ? Math.round((profit / net) * 1000) / 10 : 0;
  const collected = pays.filter((p) => COLLECTED.has(p.kind)).reduce((s, p) => s + num0(p.amount), 0);
  const deferred = pays.filter((p) => p.kind === "cheque" || p.kind === "finance" || p.kind === "credit").reduce((s, p) => s + num0(p.amount), 0);
  const financed = pays.filter((p) => p.kind === "instalment").reduce((s, p) => s + num0(p.amount), 0);
  const tradeCredit = trade.on ? num0(trade.value) : 0;
  const remaining = Math.round((net - collected - deferred - financed - tradeCredit) * 100) / 100;
  /* اللي لسه على العميل = إجمالي الصفقة ناقص اللي اتحصل وناقص قيمة الاستبدال.
     (remaining فوق بيساوي صفر لما الباقي يتحط آجل/تمويل، فمكانهش تتعرض كـ«المتبقي على العميل»
      جنب «مستحق/تمويل» — كان بيطلع رقمين متضادين في نفس الشاشة.) */
  const owed = Math.max(0, Math.round((net - tradeCredit - collected) * 100) / 100);
  const tradeDiff = num0(trade.value) - num0(trade.fair);
  const needsApproval = !!(deal?.below_min);
  const tradeNeedsApproval = !!(trade.on && !deal?.tradein?.approved_by_id);

  const checks: [string, boolean, string][] = [
    /* الفحص أول بند: ده اللي بيمنع البيع فعليًا، فلازم يبان في أول المراجعة قبل أي ضغط */
    [t("الفحص والمستندات", "Inspection and papers"),
      !(guard ? guard.reason : (car as { sale_block?: string | null } | null)?.sale_block),
      (guard ? guard.reason : (car as { sale_block?: string | null } | null)?.sale_block) || ""],
    [t("العربية متاحة للبيع", "The car is available"), !!car?.eligible || !!reservedBy(car),
      t("اختار عربية متاحة — أو عربية محجوزة لصاحب الحجز", "Pick an available car, or a car reserved for its holder")],
    [t("بيانات العميل مكتملة", "Customer details complete"), !!(person?.name || form.name.trim()) && !!(person?.phone || form.phone), t("الاسم والموبايل مطلوبين", "Name and mobile are required")],
    [t("العربية مش محجوزة لحد تاني", "The car is not reserved for someone else"),
      !reservedBy(car) || !buyerName() || nameKey(reservedBy(car)) === nameKey(buyerName()),
      reservedBy(car) ? t(`العربية عليها حجز لـ${reservedBy(car)} — الغِ الحجز الأول`, `Reserved for ${reservedBy(car)}`) : ""],
    [t("السعر صحيح", "Price is valid"), agreed > 0, t("اكتب سعر البيع المتفق عليه", "Type the agreed price")],
    [t("الخصم معتمد", "Discount approved"), !needsApproval, t("السعر تحت الحد الأدنى — محتاج موافقة مدير", "Below the minimum — needs manager approval")],
    [t("طرق الدفع سليمة", "Payments are valid"), pays.some((p) => num0(p.amount) > 0) && remaining >= -0.01, t("المدفوعات أكبر من الإجمالي أو فاضية", "Payments exceed the total or are empty")],
    [t("بيانات عربية الاستبدال", "Trade-in details"), !trade.on || (!!trade.brand.trim() && !!trade.model.trim() && !!trade.chassis_no.trim() && !!trade.plate_no.trim()), t("ماركة وموديل وشاسيه ولوحة عربية العميل مطلوبين", "Trade-in brand, model, chassis and plate are required")],
    [t("الاستبدال معتمد", "Trade-in approved"), !tradeNeedsApproval, t("تقييم الاستبدال محتاج اعتماد", "Trade-in valuation needs approval")],
  ];
  const allOk = checks.every((c) => c[1]);
  /* الزرار ما يسكتش: أي بند فاشل بيتقال بالاسم في توست + سطر أحمر جنب الزرار،
     بدل زرار مقفول من غير سبب المستخدم بيفضل يدوس عليه ويحسب إن الشاشة باظت. */
  const failing = checks.filter((c) => !c[1]);
  function blockReason(where: string) {
    if (!mayEdit) return t("مش من حقك تسجل بيع — محتاج صلاحية تعديل العربيات", "You cannot record a sale — cars.update is required");
    if (!allOk) return `${t("مش هينفع", "Cannot")} ${where}: ` + failing.map((c) => c[2]).join(" · ");
    return "";
  }
  function blocked(where: string): boolean {
    const msg = blockReason(where);
    if (!msg) return false;
    // الرسالة بتفضل على الشاشة (مش توست بيطير) — نفس مكان رسالة السيرفر
    setSaleError(msg);
    toast(msg, "bad");
    return true;
  }

  // اللي ناقص في الخطوة الحالية — بيتقال للمستخدم بالاسم بدل ما الزرار يبقى مقفول من غير سبب
  function stepBlockers(): string[] {
    if (step === 0) return car ? ((car.eligible || reservedBy(car)) ? [] : [car.block_reason || t("العربية مش متاحة للبيع", "The car is not sellable")]) : [t("اختار عربية من القايمة", "Pick a car")];
    if (step === 1) {
      const name = person?.name || form.name.trim();
      const phone = person?.phone || form.phone;
      const miss: string[] = [];
      if (!name) miss.push(t("اسم العميل", "Customer name"));
      if (!phone) miss.push(t("موبايل العميل", "Customer mobile"));
      return miss;
    }
    if (step === 2) return agreed > 0 ? [] : [t("سعر البيع المتفق عليه", "Agreed price")];
    return [];
  }
  function goNext() {
    const miss = stepBlockers();
    if (miss.length) { toast(`${t("ناقص", "Missing")}: ${miss.join(" · ")}`, "bad"); return; }
    if (step >= STEPS.length - 1) return;
    setStep(step + 1);
    if (typeof window !== "undefined") window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function payBody() {
    return pays.filter((p) => num0(p.amount) > 0).map((p) => ({
      kind: p.kind, amount: num0(p.amount), method_code: p.method_code || p.kind,
      bank_name: p.bank_name || null, reference: p.reference || null,
      cheque_no: p.cheque_no || null, cheque_bank: p.cheque_bank || null, cheque_due_on: p.cheque_due_on || null,
      card_ref: p.card_ref || null, finance_entity: p.finance_entity || null, finance_ref: p.finance_ref || null,
      instalment_months: p.instalment_months ? Number(p.instalment_months) : null,
      instalment_first_due: p.instalment_first_due || null, interest: num0(p.interest),
      instalment_amount: p.instalment_months && num0(p.amount) ? Math.round(num0(p.amount) / Number(p.instalment_months)) : null,
    }));
  }

  async function saveDeal(silent = false): Promise<DealView | null> {
    if (!car) { toast(t("اختار العربية الأول", "Pick the car first"), "bad"); return null; }
    const name = person?.name || form.name.trim();
    if (!name) { toast(t("اختار العميل أو اكتب اسمه", "Pick or type the customer"), "bad"); return null; }
    setBusy(true);
    try {
      const body = {
        product_id: car.product_id, car_kind: kind, customer_id: person?.customer_id ?? null,
        customer_name: name, customer_phone: person?.phone || form.phone || null,
        customer_phone2: form.phone2 || null, customer_national_id: form.national_id || null,
        customer_address: form.address || null, customer_email: form.email || null,
        customer_kind: form.kind || null, customer_source: form.source || null,
        salesperson_id: form.owner_employee ? Number(form.owner_employee) : null,
        salesperson: form.owner_employee ? staffName(form.owner_employee) : null,
        broker_id: price.broker_id ? Number(price.broker_id) : null,
        asking_price: asking, agreed_price: agreed, discount, discount_reason: price.discount_reason || null,
        extra_fees: extra, broker_commission: broker, salesperson_commission: salesComm,
        payments: payBody(),
        tradein: trade.on ? { brand: trade.brand || null, model: trade.model || null,
          year: trade.year ? Number(trade.year) : null, chassis_no: trade.chassis_no || null,
          plate_no: trade.plate_no || null, odometer_km: trade.odometer_km ? Number(trade.odometer_km) : null,
          condition: trade.condition || null, inspection: trade.inspection || null, photos: trade.photos || null,
          value: num0(trade.value), fair: trade.fair ? num0(trade.fair) : null } : null,
      };
      const res = deal?.id
        ? await api<DealView>(`cars/deals/${deal.id}`, { method: "PUT", body })
        : await api<DealView>("cars/deals", { method: "POST", body });
      setDeal(res);
      if (!silent) toast(`${t("اتحفظت الصفقة", "Deal saved")} #${res.id}`, "ok");
      return res;
    } catch (e) { err(new Error(friendly(e))); return null; } finally { setBusy(false); }
  }

  async function approve(what: "price" | "tradein") {
    const d = deal?.id ? deal : await saveDeal(true);
    if (!d) return;
    setBusy(true);
    try {
      const res = await api<DealView>(`cars/deals/${d.id}/approve`, { method: "POST", body: { kind: what } });
      setDeal(res);
      toast(what === "tradein" ? t("اتعتمد تقييم الاستبدال", "Trade-in approved") : t("اتعتمد السعر", "Price approved"), "ok");
    } catch (e) { err(new Error(friendly(e))); } finally { setBusy(false); }
  }

  async function addCustomer() {
    if (!form.name.trim()) { toast(t("اكتب اسم العميل", "Type the customer name"), "bad"); return; }
    setBusy(true);
    try {
      const res = await api<{ id: number; name: string; phone: string | null; existed: boolean }>("cars/customers",
        { method: "POST", body: { ...form } });
      setPerson({ name: res.name, phone: res.phone, customer_id: res.id, cars: 0, bought: 0, outstanding: 0, overdue: 0, last_buy: null });
      toast(res.existed ? t("العميل موجود بالفعل", "Customer already exists") : t("اتضاف عميل جديد", "Customer added"), "ok");
    } catch (e) { err(new Error(friendly(e))); } finally { setBusy(false); }
  }

  // «إلغاء العقد»: بيحوّل البيع لطلب استرجاع كامل مربوط بالفاتورة — العربية ترجع المخزن
  // والبيع يتلغي، والطلب بيتنفذ من شاشة رد الأموال بعد الاعتماد (مفيش إلغاء من غير اعتماد).
  async function cancelContract() {
    if (!deal?.invoice_id) return;
    const num = deal.invoice_number;
    if (!num) { setCancelNote(t("مش لاقي رقم الفاتورة — افتح الطلب من شاشة رد الأموال", "Invoice number not found")); return; }
    setBusy(true); setCancelNote("");
    try {
      const pv = await api<{ found: boolean; total: number; already_returned?: boolean; reason?: string | null }>(
        `cars/refunds/preview?invoice_number=${encodeURIComponent(num)}`);
      if (!pv?.found) { setCancelNote(pv?.reason || t("الفاتورة مش موجودة", "Invoice not found")); return; }
      if (pv.already_returned) { setCancelNote(t("العربية دي اترجعت بالكامل قبل كده", "This car was already fully returned")); return; }
      await api("cars/refunds", { method: "POST", body: { kind: "car_return", invoice_number: num,
        amount: pv.total, reason: "إلغاء عقد" } });
      setCancelNote(t(`اتفتح طلب إلغاء العقد على الفاتورة ${num} بمبلغ ${money(pv.total)} — العربية ترجع المخزن بعد الاعتماد والتنفيذ من شاشة رد الأموال.`,
        `Cancellation request opened for ${num}.`));
      toast(t("اتفتح طلب إلغاء العقد", "Cancellation request opened"), "ok");
    } catch (e) { err(new Error(friendly(e))); } finally { setBusy(false); }
  }

  async function issueInvoice(confirmLoss = false) {
    setSaleError("");
    const d = deal?.id ? deal : await saveDeal(true);
    if (!d) return;
    setBusy(true);
    try {
      const res = await api<{ deal: DealView; result: Record<string, unknown> }>(`cars/deals/${d.id}/invoice`,
        { method: "POST", body: confirmLoss ? { confirm_loss: true } : {} });
      setDeal(res.deal);
      const r = res.result as { number?: string; plan_id?: number; cash_received?: number };
      setIssued({ invoice: r.number ?? null, plan: r.plan_id ?? null, collected: res.deal.collected, remaining: res.deal.remaining });
      const cid = res.deal.sale_contract_id;
      if (cid) {
        try {
          const c = await api<{ terms_text?: string[] }>(`cars/sale-contracts/${cid}`);
          setTerms((c.terms_text ?? []).join("\n"));
        } catch {}
      }
      setLossMsg(null);
      toast(`${t("اتعملت الفاتورة", "Invoice issued")} ${r.number ?? `#${r.plan_id}`}`, "ok");
    } catch (e) {
      const msg = (e as { message?: string } | null)?.message ?? "";
      const code = (e as { status?: number } | null)?.status;
      // 409 = سعر تحت التكلفة: سؤال، مش خطأ
      if (!confirmLoss && code === 409 && msg.includes("أقل من التكلفة")) setLossMsg(msg);
      else {
        const text = friendly(e);
        setSaleError(text);          // بيفضل على الشاشة مع لينك ملف العربية
        setStep(5);                  // نرجّعه للمراجعة اللي فيها البند الناقص
        err(new Error(text));
      }
    } finally { setBusy(false); }
  }

  async function deliver() {
    if (!deal?.id) return;
    if (!del.receiver_name.trim()) { toast(t("اكتب اسم مستلم العربية", "Type the receiver name"), "bad"); return; }
    setBusy(true);
    try {
      const res = await api<DealView>(`cars/deals/${deal.id}/deliver`, { method: "POST", body: {
        receiver_name: del.receiver_name, delivered_at: del.delivered_at || null,
        odometer_km: del.odometer_km ? Number(del.odometer_km) : null, car_condition: del.car_condition || null,
        keys_count: del.keys_count ? Number(del.keys_count) : null, documents: del.documents || null,
        accessories: del.accessories || null, photos: del.photos || null,
        customer_signature: del.customer_signature || null, staff_signature: del.staff_signature || null,
        note: del.note || null } });
      setDeal(res); setDelivered(true);
      toast(t("اتسجل التسليم — العربية بقت «تم التسليم»", "Delivery recorded — the car is delivered"), "ok");
    } catch (e) { err(new Error(friendly(e))); } finally { setBusy(false); }
  }

  const buyerMismatch = !!reservedBy(car) && !!buyerName()
    && nameKey(reservedBy(car)) !== nameKey(buyerName());
  const canNext = step === 0 ? !!car
    : step === 1 ? (!!(person || form.name.trim()) && !buyerMismatch)
    : step === 2 ? agreed > 0 : true;

  return (
    <div style={{ "--accent": "249 115 22" } as React.CSSProperties}
      onKeyDown={(e) => {
        if (e.key !== "Enter" || e.shiftKey) return;
        const tag = (e.target as HTMLElement)?.tagName;
        if (tag === "TEXTAREA") return;
        e.preventDefault();
        goNext();
      }}>
      <Page title={t("بيع عربية", "Sell a car")}
        sub={t("شاشة بيع بمراحل: العربية، العميل، السعر، الدفع، الاستبدال، المراجعة، الفاتورة، التسليم",
               "A staged sale: car, customer, price, payment, trade-in, review, invoice, delivery")}
        action={<div className="flex gap-1 rounded-xl border border-line bg-panel2/60 p-1" data-sale-kind>
          {([["used", "بيع عربية مستعملة", "Used car"], ["new", "بيع عربية جديدة", "New car"]] as const).map(([k, ar, en]) => (
            <button key={k} onClick={() => setKind(k)} data-kind={k}
              className={cx("rounded-lg px-3 py-1.5 text-xs font-bold", kind === k ? "bg-accent text-white" : "text-mute")}>
              {t(ar, en)}</button>))}
        </div>}>

        <div className="mb-4 flex flex-wrap items-center gap-2" data-sale-steps>
          {STEPS.map(([ar, en], i) => (
            <button key={ar} onClick={() => setStep(i)} data-step={i + 1}
              className={cx("flex items-center gap-2 rounded-xl border px-3 py-2 text-xs font-bold",
                i === step ? "border-accent bg-accent/15 text-accent" : i < step ? "border-accent/40 bg-accent/10 text-accent" : "border-line bg-panel2/40 text-mute")}>
              <span className="num">{i + 1}</span>{t(ar, en)}
            </button>))}
        </div>

        {step === 0 && <Card title={t("١) اختيار العربية", "1) Pick the car")}>
          <div className="mb-3 grid gap-2 sm:grid-cols-3 lg:grid-cols-6" data-sale-filters>
            <Input placeholder={t("ماركة", "Brand")} value={f.brand} onChange={(e) => setF({ ...f, brand: e.target.value })} />
            <Input placeholder={t("موديل", "Model")} value={f.model} onChange={(e) => setF({ ...f, model: e.target.value })} />
            <Input placeholder={t("سنة", "Year")} inputMode="numeric" value={f.year} onChange={(e) => setF({ ...f, year: digits(e.target.value).replace(/\./g, "") })} />
            <Input placeholder={t("فرع", "Branch")} value={f.branch} onChange={(e) => setF({ ...f, branch: e.target.value })} />
            <Input placeholder={t("سعر من", "Price from")} inputMode="decimal" value={f.min} onChange={(e) => setF({ ...f, min: digits(e.target.value).replace(/\./g, "") })} />
            <Input placeholder={t("سعر لـ", "Price to")} inputMode="decimal" value={f.max} onChange={(e) => setF({ ...f, max: digits(e.target.value).replace(/\./g, "") })} />
          </div>
          {list.loading ? <div className="p-6 text-center text-mute">...</div>
            : filtered.length === 0 ? <div className="rounded-xl border border-dashed border-line p-8 text-center text-mute" data-no-cars>
                {soldHit
                  ? t(`العربية ${soldHit.brand ?? ""} ${soldHit.model ?? ""} ${soldHit.plate_no ?? ""} مش متاحة للبيع — حالتها «${soldHit.status_label}».`,
                      `${soldHit.brand ?? ""} ${soldHit.model ?? ""} ${soldHit.plate_no ?? ""} cannot be sold — its status is "${soldHit.status_label}".`)
                  : t("مفيش عربيات متاحة مطابقة", "No available cars match")}</div>
            : <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3" data-sale-cars>
                {filtered.map((c) => (
                  <div key={c.product_id} data-car={c.product_id}
                    className={cx("rounded-2xl border p-3", car?.product_id === c.product_id ? "border-accent bg-accent/10" : "border-line bg-panel2/50", !c.eligible && !reservedBy(c) && "opacity-60")}>
                    <div className="mb-2 flex items-start justify-between gap-2">
                      <div>
                        <div className="text-sm font-black">{c.brand ? `${c.brand} ${c.model ?? ""}` : c.name}</div>
                        <div className="text-[11px] font-bold text-mute">{c.model_year ? t(`موديل ${c.model_year}`, `Model ${c.model_year}`) : c.name}</div>
                      </div>
                      <span className={cx("shrink-0 rounded-lg border px-2 py-0.5 text-[11px] font-bold",
                        c.eligible ? "border-accent/40 bg-accent/10 text-accent"
                          : reservedBy(c) ? "border-warn/50 bg-warn/10 text-warn" : "border-bad/40 bg-bad/10 text-bad")}
                        data-reserved-badge={c.product_id}>
                        {c.eligible ? c.status_label
                          : reservedBy(c) ? t(`محجوزة لـ${reservedBy(c)}`, `Reserved for ${reservedBy(c)}`)
                          : (c.block_reason ?? c.status_label)}</span>
                    </div>
                    <div className="mb-1">{(c as { sale_block?: string | null }).sale_block &&
                      <span className="block rounded-lg border border-bad/40 bg-bad/10 px-2 py-1 text-[11px] font-bold text-bad" data-car-sale-block={c.product_id}>
                        {(c as { sale_block?: string | null }).sale_block}</span>}
                    </div>
                    <div data-car-photo className="mb-2 flex h-28 w-full items-center justify-center overflow-hidden rounded-xl border border-line bg-panel2">
                      {c.photo ? <img src={c.photo} alt="" className="h-full w-full object-cover" />
                        : <CarPlaceholder large />}
                    </div>
                    <div className="grid grid-cols-2 gap-1 text-[11.5px] font-bold text-mute">
                      <span>{t("الفئة", "Trim")} <b className="text-ink">{c.trim || "—"}</b></span>
                      <span>{t("الفرع", "Branch")} <b className="text-ink">{c.branch || "—"}</b></span>
                      <span>{t("الشاسيه", "Chassis")} <b className="num text-ink">{c.chassis_no ?? "—"}</b></span>
                      <span>{t("العداد", "Odometer")} <b className="num text-ink">{c.odometer_km == null ? "—" : num(c.odometer_km)}</b></span>
                      <span>{t("سعر العرض", "Asking")} <b className="num text-ink">{c.asking_price ? money(c.asking_price) : t("مفيش سعر عرض", "None")}</b></span>
                      <span>{t("التكلفة", "Cost")} <b className="num text-ink">{money(c.real_cost)}</b></span>
                    </div>
                    <div className="mt-2 flex justify-end">
                      <Btn kind={car?.product_id === c.product_id ? "primary" : "soft"} disabled={(!c.eligible && !reservedBy(c)) || !mayEdit}
                        onClick={() => { setCar(c); setStep(1); }} data-pick={c.product_id}>
                        {car?.product_id === c.product_id ? t("مختارة", "Selected") : t("اختار", "Select")}</Btn>
                    </div>
                  </div>))}
              </div>}
        </Card>}

        {step === 1 && <Card title={t("٢) العميل", "2) Customer")}>
          {reservedBy(car) && buyerName() && nameKey(reservedBy(car)) !== nameKey(buyerName()) &&
            <p className="mb-3 rounded-xl border border-bad/40 bg-bad/10 px-3 py-2 text-sm font-bold text-bad" data-reserved-block>
              {t(`العربية عليها حجز لـ${reservedBy(car)} — الغِ الحجز الأول`, `The car is reserved for ${reservedBy(car)}`)}
            </p>}
          <div className="grid gap-4 lg:grid-cols-2">
            <div>
              <Field label={t("ابحث بالاسم أو الموبايل", "Search by name or phone")}>
                <Input autoFocus value={q} onChange={(e) => setQ(e.target.value)} data-cust-search />
              </Field>
              <div className="mt-2 max-h-64 overflow-auto rounded-xl border border-line" data-cust-results>
                {(found.data?.customers ?? []).length === 0
                  ? <div className="p-4 text-center text-xs font-bold text-mute">{t("مفيش نتايج — تقدر تضيف عميل جديد", "No results — you can add a new customer")}</div>
                  : (found.data?.customers ?? []).map((p, i) => (
                    <button key={i} onClick={() => { setPerson(p); setForm({ ...form, name: p.name, phone: p.phone ?? "" }); }} data-cust={i}
                      className={cx("flex w-full items-center justify-between gap-2 border-b border-line px-3 py-2 text-start text-xs font-bold last:border-0",
                        person?.name === p.name ? "bg-accent/10" : "hover:bg-panel2")}>
                      <span>{p.name} <span className="num text-mute">{p.phone ?? ""}</span></span>
                      <span className="num text-[11px] text-mute">{num(p.cars)} {t("عربية", "cars")} · {money(p.outstanding)}</span>
                    </button>))}
              </div>
              {person ? <div className="mt-3 rounded-xl border border-accent/40 bg-accent/10 p-3 text-xs font-bold" data-cust-picked>
                <div className="mb-1 text-sm font-black">{person.name} <span className="num text-mute">{person.phone ?? ""}</span></div>
                <div className="grid grid-cols-3 gap-2 text-[11.5px] text-mute">
                  <span>{t("مبيعات سابقة", "Past sales")} <b className="num text-ink">{num(person.cars)}</b></span>
                  <span>{t("إجمالي", "Total")} <b className="num text-ink">{money(person.bought)}</b></span>
                  <span>{t("مديونية", "Outstanding")} <b className="num text-bad">{money(person.outstanding)}</b></span>
                </div>
                <div className="mt-1 text-[11px] text-mute">{t("حجوزات", "Reservations")}: {num((history.data as { plans?: unknown[] } | undefined)?.plans?.length ?? 0)}</div>
                <Btn kind="ghost" className="mt-2" onClick={() => setPerson(null)}>{t("اختار غيره", "Pick another")}</Btn>
              </div> : null}
            </div>
            <div className="rounded-xl border border-line bg-panel2/40 p-3">
              <div className="mb-2 text-sm font-bold">{t("عميل جديد", "New customer")}</div>
              <div className="grid gap-2 sm:grid-cols-2">
                <Field label={t("الاسم بالكامل", "Full name")}><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} data-new-name /></Field>
                <Field label={t("موبايل", "Mobile")}><Input inputMode="tel" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} data-new-phone /></Field>
                <Field label={t("موبايل إضافي", "Second mobile")}><Input inputMode="tel" value={form.phone2} onChange={(e) => setForm({ ...form, phone2: e.target.value })} /></Field>
                <Field label={t("الرقم القومي", "National ID")}><Input inputMode="numeric" value={form.national_id} onChange={(e) => setForm({ ...form, national_id: e.target.value })} /></Field>
                <Field label={t("العنوان", "Address")}><Input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} /></Field>
                <Field label={t("الإيميل", "Email")}><Input inputMode="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
                <Field label={t("نوع العميل", "Customer type")}>
                  <select className="w-full rounded-xl border border-line bg-field px-3 py-2.5 text-sm font-bold" value={form.kind}
                    onChange={(e) => setForm({ ...form, kind: e.target.value })}>
                    <option value="فرد">{t("فرد", "Individual")}</option>
                    <option value="شركة">{t("شركة", "Company")}</option>
                  </select></Field>
                <Field label={t("مصدر العميل", "Source")}><Input value={form.source} onChange={(e) => setForm({ ...form, source: e.target.value })} placeholder={t("معرض، فيسبوك، توصية…", "Showroom, Facebook, referral…")} /></Field>
                <Field label={t("الموظف المسؤول", "Owner employee")}>
                  <select data-owner-employee className="w-full rounded-xl border border-line bg-field px-3 py-2.5 text-sm font-bold"
                    value={form.owner_employee} onChange={(e) => setForm({ ...form, owner_employee: e.target.value })}>
                    <option value="">{t("أنا — المستخدم اللي داخل", "Me — the signed-in user")}</option>
                    {(staff.data ?? []).map((u: any) => (
                      <option key={u.id} value={String(u.id)}>{u.full_name || u.username}</option>
                    ))}
                  </select></Field>
              </div>
              <div className="mt-2 flex justify-end">
                <Btn kind="soft" onClick={addCustomer} disabled={busy || !mayEdit} data-new-save>{t("إضافة عميل جديد", "Add new customer")}</Btn>
              </div>
            </div>
          </div>
        </Card>}

        {step === 2 && <Card title={t("٣) السعر والاتفاق المالي", "3) Price and financial agreement")}>
          <div className="grid gap-3 lg:grid-cols-3">
            <div className="grid gap-2 sm:grid-cols-2 lg:col-span-2">
              <Field label={t("سعر العرض الأساسي", "Asking price")}><Input value={asking ? money(asking) : t("مفيش سعر عرض", "No asking price")} readOnly className="opacity-70" data-price-asking /></Field>
              <Field label={t("سعر البيع المتفق عليه", "Agreed price")}><Input inputMode="decimal" value={price.agreed} data-price-agreed
                onChange={(e) => setPrice({ ...price, agreed: digits(e.target.value), discount: "" })} /></Field>
              <Field label={t("الخصم", "Discount")}><Input inputMode="decimal" value={price.discount !== "" ? price.discount : (discount > 0 ? String(Math.round(discount)) : "")}
                data-price-discount
                onChange={(e) => {
                  const d = digits(e.target.value);
                  const next = asking > 0 ? String(Math.max(Math.round(asking - num0(d)), 0)) : price.agreed;
                  setPrice({ ...price, discount: d, agreed: next });
                }} /></Field>
              <Field label={t("سبب الخصم", "Discount reason")}><Input value={price.discount_reason} onChange={(e) => setPrice({ ...price, discount_reason: e.target.value })} data-price-reason /></Field>
              <Field label={t("مصاريف إضافية", "Extra fees")}><Input inputMode="decimal" value={price.extra_fees} data-price-extra
                onChange={(e) => setPrice({ ...price, extra_fees: digits(e.target.value) })} /></Field>
              <Field label={t("السمسار", "Broker")}>
                <select className="w-full rounded-xl border border-line bg-field px-3 py-2.5 text-sm font-bold" value={price.broker_id}
                  data-price-broker-id
                  onChange={(e) => {
                    const b = (brokers.data?.brokers ?? []).find((x) => String(x.id) === e.target.value);
                    let auto = price.broker;
                    if (b) {
                      if (b.commission_kind === "fixed") auto = String(Math.round(b.commission_value));
                      else if (b.commission_kind === "pct_price") auto = String(Math.round(agreed * b.commission_value / 100));
                      else if (b.commission_kind === "pct_profit") auto = String(Math.round(Math.max(profit, 0) * b.commission_value / 100));
                    }
                    setPrice({ ...price, broker_id: e.target.value, broker: auto });
                  }}>
                  <option value="">{t("بدون سمسار", "No broker")}</option>
                  {(brokers.data?.brokers ?? []).filter((b) => b).map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                </select></Field>
              <Field label={t("عمولة وسيط", "Broker commission")}><Input inputMode="decimal" value={price.broker} data-price-broker
                onChange={(e) => setPrice({ ...price, broker: digits(e.target.value) })} /></Field>
              <Field label={t("عمولة مندوب المبيعات", "Salesperson commission")}><Input inputMode="decimal" value={price.salesperson} data-price-sales
                onChange={(e) => setPrice({ ...price, salesperson: digits(e.target.value) })} /></Field>
              <Field label={t("صافي المطلوب من العميل", "Net due from the customer")}>
                <Input value={money(net)} readOnly className="opacity-70 font-black" data-price-net /></Field>
            </div>
            <div className="grid gap-3">
            <div className="rounded-xl border border-line bg-panel2/50 p-3">
              <div className="mb-1 text-sm font-black">{t("العربية والعميل", "Car and customer")}</div>
              <div className="grid gap-1 text-[11.5px] font-bold text-mute">
                <span>{t("العربية", "Car")} <b className="text-ink">{car?.name ?? "—"}</b></span>
                <span>{t("الشاسيه", "Chassis")} <b className="num text-ink">{car?.chassis_no ?? "—"}</b></span>
                <span>{t("العداد", "Odometer")} <b className="num text-ink">{car?.odometer_km == null ? "—" : num(car.odometer_km)}</b></span>
                <span>{t("الفرع", "Branch")} <b className="text-ink">{car?.branch ?? "—"}</b></span>
                <span>{t("العميل", "Customer")} <b className="text-ink">{person?.name || form.name || "—"}</b></span>
                <span>{t("الموبايل", "Mobile")} <b className="num text-ink">{person?.phone || form.phone || "—"}</b></span>
              </div>
            </div>
            <div className="rounded-xl border border-line bg-panel2/50 p-3">
              <div className="grid grid-cols-3 gap-2 text-center">
                <div><div className="text-[11px] font-bold text-mute">{t("التكلفة الفعلية", "Real cost")}</div>
                  <div className="num text-sm font-black" data-cost>{money(cost)}</div></div>
                <div><div className="text-[11px] font-bold text-mute">{t("الربح المتوقع", "Expected profit")}</div>
                  <div className={cx("num text-sm font-black", profit >= 0 ? "text-accent" : "text-bad")} data-profit>{money(profit)}</div></div>
                <div><div className="text-[11px] font-bold text-mute">{t("هامش الربح", "Margin")}</div>
                  <div className="num text-sm font-black" data-margin>{margin}%</div></div>
              </div>
              {needsApproval ? <div className="mt-3 rounded-xl border border-bad/40 bg-bad/10 p-2 text-xs font-bold text-bad" data-need-approval>
                {t("السعر أقل من الحد الأدنى", "Below the minimum price")} ({money(deal?.min_price)}). {t("محتاج موافقة مدير قبل إتمام الصفقة.", "Manager approval is required before completing.")}
                <div className="mt-2"><Btn kind="soft" disabled={!mayApprove || busy} onClick={() => approve("price")} data-approve-price>
                  {t("اعتماد السعر", "Approve the price")}</Btn></div>
              </div> : deal?.approved_by_id ? <div className="mt-3 text-[11px] font-bold text-accent" data-approved>
                {t("السعر معتمد", "Price approved")} · {deal.approved_at?.slice(0, 16).replace("T", " ")}
              </div> : null}
              <div className="mt-2 text-[11px] font-bold text-mute">
                {t("سجل السعر", "Price log")}: {deal?.id ? `#${deal.id}` : "—"}
                {deal ? ` · ${t("الحالة", "status")}: ${STATUS_AR[deal.status] ?? deal.status}` : ""}
              </div>
            </div>
            <div className="rounded-xl border border-line bg-panel2/50 p-3">
              <div className="mb-1 text-sm font-black">{t("سجل التغييرات والاعتماد", "Change log and approval")}</div>
              <div className="grid grid-cols-2 gap-1 text-[11.5px] font-bold text-mute">
                <span>{t("سعر العرض", "Asking")} <b className="num text-ink">{money(asking)}</b></span>
                <span>{t("الخصم", "Discount")} <b className="num text-ink">{money(discount)}</b></span>
                <span>{t("السعر المتفق", "Agreed")} <b className="num text-ink">{money(agreed)}</b></span>
                <span>{t("صافي المطلوب", "Net")} <b className="num text-ink">{money(net)}</b></span>
                <span>{t("السعر قبل التعديل", "Before")} <b className="num text-ink">{deal?.id ? "—" : "—"}</b></span>
                <span>{t("السعر بعد التعديل", "After")} <b className="num text-ink">{deal?.id ? money(agreed) : "—"}</b></span>
                <span className="col-span-2">{t("اعتمده", "Approved by")} <b className="text-ink">{deal?.approved_by_id ? `#${deal.approved_by_id}` : t("لسه", "Not yet")}</b>
                  {deal?.approved_at ? ` · ${deal.approved_at.slice(0, 16).replace("T", " ")}` : ""}</span>
              </div>
            </div>
            </div>
          </div>
        </Card>}

        {step === 3 && <Card title={t("٤) الدفع والتحصيل", "4) Payment and collection")}>
          {/* الفرق بين الآجل والتقسيط مش بديهي: الاتنين «مش دافع النهاردة»، بس واحد مبلغ على الحساب
              والتاني جدول أقساط. السطر ده مقصود يبان قبل ما الكاشير يختار. */}
          <div className="mb-2 grid gap-1 rounded-xl border border-line bg-panel2/60 px-3 py-2 text-[11.5px] font-bold leading-relaxed text-mute" data-credit-vs-instalment>
            <div><span className="text-ink">{t("آجل", "On credit")}</span> — {t("مفيش دفعة دلوقتي، والباقي كله مبلغ واحد على حساب العميل (1200)، بيتحصّل من شاشة الآجل. مفيش جدول أقساط ولا تواريخ.", "Nothing paid now; the whole rest is one amount owed by the customer (1200), collected from the credit screen. No instalment schedule, no dates.")}</div>
            <div><span className="text-ink">{t("تقسيط داخلي", "Internal instalment")}</span> — {t("باقي الثمن بيتقسّم على شهور بجدول أقساط (عدد الأقساط وأول قسط والفايدة)، وبيتحوّل لخطة أقساط.", "The rest is split into monthly instalments (count, first due date, interest) and becomes an instalment plan.")}</div>
          </div>
          <div className="grid gap-2" data-pay-rows>
            {pays.map((p, i) => (
              <div key={i} className="rounded-xl border border-line bg-panel2/50 p-3" data-pay-row={i}>
                <div className="grid gap-2 sm:grid-cols-3">
                  <Field label={t("الطريقة", "Method")}>
                    <select className="w-full rounded-xl border border-line bg-field px-3 py-2.5 text-sm font-bold" value={p.method_code || p.kind}
                      data-pay-kind={i}
                      onChange={(e) => {
                        const k = e.target.value;
                        const opt = kindOptions.find((o) => o.value === k);
                        // «آجل» بيملا الباقي لوحده: ضغطة واحدة والصفقة تبقى مديونية على العميل.
                        const rest = Math.max(0, Math.round((net - tradeCredit
                          - pays.reduce((sum, x, j) => j === i ? sum : sum + num0(x.amount), 0)) * 100) / 100);
                        setPays(pays.map((x, j) => j === i
                          ? { ...x, kind: opt?.kind ?? k, method_code: k, amount: k === "credit" ? String(rest) : x.amount }
                          : x));
                      }}>
                      {kindOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                    </select></Field>
                  <Field label={p.kind === "instalment" ? t("المبلغ المقسط", "Financed amount")
                    : (p.kind === "credit" || p.kind === "cheque" || p.kind === "finance")
                      ? t("المبلغ المؤجل (مش محصل)", "Deferred amount (not collected)")
                      : t("المبلغ المحصل", "Collected amount")}>
                    <Input inputMode="decimal" value={p.amount} data-pay-amount={i}
                      onChange={(e) => setPays(pays.map((x, j) => j === i ? { ...x, amount: digits(e.target.value) } : x))} /></Field>
                  <div className="flex items-end justify-end">
                    <Btn kind="danger" onClick={() => setPays(pays.filter((_, j) => j !== i))} disabled={pays.length === 1}>{t("حذف", "Remove")}</Btn>
                  </div>
                  {p.kind === "bank_transfer" ? <>
                    <Field label={t("البنك", "Bank")}><Input value={p.bank_name} onChange={(e) => setPays(pays.map((x, j) => j === i ? { ...x, bank_name: e.target.value } : x))} /></Field>
                    <Field label={t("رقم المرجع", "Reference")}><Input value={p.reference} onChange={(e) => setPays(pays.map((x, j) => j === i ? { ...x, reference: e.target.value } : x))} /></Field>
                  </> : null}
                  {p.kind === "card" ? <Field label={t("رقم العملية", "Transaction ref")}><Input value={p.card_ref} onChange={(e) => setPays(pays.map((x, j) => j === i ? { ...x, card_ref: e.target.value } : x))} /></Field> : null}
                  {p.kind === "cheque" ? <>
                    <Field label={t("رقم الشيك", "Cheque no")}><Input value={p.cheque_no} onChange={(e) => setPays(pays.map((x, j) => j === i ? { ...x, cheque_no: e.target.value } : x))} /></Field>
                    <Field label={t("بنك الشيك", "Cheque bank")}><Input value={p.cheque_bank} onChange={(e) => setPays(pays.map((x, j) => j === i ? { ...x, cheque_bank: e.target.value } : x))} /></Field>
                    <Field label={t("تاريخ الاستحقاق", "Due date")}><Input inputMode="numeric" placeholder="YYYY-MM-DD" value={p.cheque_due_on} onChange={(e) => setPays(pays.map((x, j) => j === i ? { ...x, cheque_due_on: e.target.value } : x))} /></Field>
                  </> : null}
                  {p.kind === "instalment" ? <>
                    <Field label={t("عدد الأقساط", "Instalments")}><Input inputMode="numeric" value={p.instalment_months} data-pay-months={i}
                      onChange={(e) => setPays(pays.map((x, j) => j === i ? { ...x, instalment_months: digits(e.target.value).replace(/\./g, "") } : x))} /></Field>
                    <Field label={t("قيمة القسط", "Instalment value")}>
                      <Input readOnly className="opacity-70" value={p.instalment_months && num0(p.amount) ? money(Math.round(num0(p.amount) / Number(p.instalment_months))) : "—"} /></Field>
                    <Field label={t("أول قسط", "First instalment")}><Input inputMode="numeric" placeholder="YYYY-MM-DD" value={p.instalment_first_due} onChange={(e) => setPays(pays.map((x, j) => j === i ? { ...x, instalment_first_due: e.target.value } : x))} /></Field>
                    <Field label={t("الفايدة", "Interest")}><Input inputMode="decimal" value={p.interest} onChange={(e) => setPays(pays.map((x, j) => j === i ? { ...x, interest: digits(e.target.value) } : x))} /></Field>
                  </> : null}
                  {p.kind === "finance" ? <>
                    <Field label={t("جهة التمويل", "Finance entity")}><Input value={p.finance_entity} onChange={(e) => setPays(pays.map((x, j) => j === i ? { ...x, finance_entity: e.target.value } : x))} /></Field>
                    <Field label={t("رقم الموافقة", "Approval no")}><Input value={p.finance_ref} onChange={(e) => setPays(pays.map((x, j) => j === i ? { ...x, finance_ref: e.target.value } : x))} /></Field>
                  </> : null}
                </div>
                <div className="mt-1 text-[11px] font-bold text-mute">
                  {COLLECTED.has(p.kind) ? t("بيتحصل الآن — بيدخل الخزينة", "Collected now — goes to the treasury")
                    : p.kind === "instalment" ? t("بيتحول لخطة أقساط", "Becomes an instalment plan")
                    : p.kind === "credit" ? t("الباقي مديونية على العميل (1200) — مفيش جدول أقساط، بيتحصّل من شاشة الآجل", "The rest is owed by the customer (1200) - no instalment schedule; collect it from the credit screen")
                    : t("مستحق — مش بيدخل الخزينة لحد التحصيل", "Receivable — not in the treasury until collected")}
                </div>
              </div>))}
          </div>
          {collected + deferred + financed + tradeCredit <= 0.005 && <p className="mt-2 rounded-lg bg-bad/10 px-2 py-1 text-xs font-bold text-bad" data-pay-empty>
            {t("مفيش أي مبلغ مسجل في الدفع — اكتب المبلغ في صف طريقة الدفع قبل ما تكمل، وإلا الفاتورة مش هتتسجل.",
               "No amount is recorded yet - type the amount in the payment row before continuing, or the sale cannot be recorded.")}</p>}
          <div className="mt-2 flex justify-end">
            <Btn kind="soft" onClick={() => setPays([...pays, emptyPay("bank_transfer")])} data-pay-add>{t("+ وسيلة دفع تانية", "+ Another payment method")}</Btn>
          </div>
          {reservedBy(car) && nameKey(reservedBy(car)) === nameKey(buyerName()) &&
            Number((car as { reserved_amount?: number | null }).reserved_amount ?? 0) > 0 &&
            <div className="mt-3 flex flex-wrap items-center justify-center gap-3 rounded-xl border border-warn/40 bg-warn/10 px-3 py-2 text-[12px] font-bold text-warn" data-pay-deposit-split>
              <span>{t("عربون حجز", "Reservation deposit")} <b className="num" data-pay-deposit>{money(Number((car as { reserved_amount?: number | null }).reserved_amount ?? 0))}</b></span>
              <span>·</span>
              <span>{t("نقدي", "Cash")} <b className="num" data-pay-cash>{money(Math.max(0, Math.round((collected - Number((car as { reserved_amount?: number | null }).reserved_amount ?? 0)) * 100) / 100))}</b></span>
              <span>·</span>
              <span>{t("المطلوب", "Total due")} <b className="num" data-pay-due>{money(net)}</b></span>
              <span className="w-full text-center text-[11px] font-normal">{t("العربون بيتخصم تلقائيًا من المطلوب وبيتقفل على حساب مقدمات الحجز.", "The deposit is deducted automatically.")}</span>
            </div>}
          <div className="mt-3 grid grid-cols-3 gap-2 rounded-xl border border-line bg-panel2/60 p-3 text-center" data-pay-totals>
            <div><div className="text-[11px] font-bold text-mute">{t("إجمالي الصفقة", "Deal total")}</div><div className="num text-sm font-black">{money(net)}</div></div>
            <div><div className="text-[11px] font-bold text-mute">{t("محصل الآن", "Collected now")}</div><div className="num text-sm font-black text-accent" data-collected>{money(collected)}</div></div>
            <div><div className="text-[11px] font-bold text-mute">{t("الباقي على العميل", "Still owed")}</div><div className={cx("num text-sm font-black", owed > 0 ? "text-bad" : "text-accent")} data-owed>{money(owed)}</div></div>
          </div>
          {cash !== null && (cash + collected < -0.005 || cash < -0.005) && (
            <div className={cx("mt-2 rounded-xl border p-2 text-xs font-bold",
              cash + collected < -0.005 ? "border-bad/40 bg-bad/10 text-bad" : "border-warn/40 bg-warn/10 text-warn")} data-treasury-warn>
              {cash + collected < -0.005
                ? t(`الخزينة هتبقى بالسالب: رصيدها الآن ${money(cash)}، وبعد التحصيل ${money(cash + collected)}.`,
                    `The treasury will go negative: it is ${money(cash)} now and ${money(cash + collected)} after collection.`)
                : t(`الخزينة بالسالب دلوقتي (${money(cash)}) — التحصيل ده بيرجّعها لـ ${money(cash + collected)}.`,
                    `The treasury is negative right now (${money(cash)}) - this collection brings it to ${money(cash + collected)}.`)}
            </div>)}
          <div className="mt-2 text-[11px] font-bold text-mute" data-treasury-now>
            {t("رصيد الخزينة الآن", "Treasury balance now")}: <b className="num">{cash === null ? "—" : money(cash)}</b>
          </div>
          <p className="mt-2 text-[11px] font-bold text-mute">
            {t("قاعدة: الخزينة بتتحدث بالتحصيل الفعلي بس. الشيك والتمويل البنكي بيتسجلوا مستحقين لحد ما يتحصلوا.",
               "Rule: the treasury moves on actual collection only. Cheques and bank finance are recorded as receivables until collected.")}
          </p>
        </Card>}

        {step === 4 && <Card title={t("٥) الاستبدال", "5) Trade-in")}>
          <label className="flex items-center gap-2 text-sm font-bold">
            <input type="checkbox" checked={trade.on} data-trade-on onChange={(e) => setTrade({ ...trade, on: e.target.checked })} />
            {t("في عربية استبدال من العميل", "Customer is trading in a car")}</label>
          {trade.on && <div className="mt-3 grid gap-2 sm:grid-cols-3">
            <Field label={t("الماركة", "Brand")}><Input value={trade.brand} data-trade-brand onChange={(e) => setTrade({ ...trade, brand: e.target.value })} /></Field>
            <Field label={t("الموديل", "Model")}><Input value={trade.model} data-trade-model onChange={(e) => setTrade({ ...trade, model: e.target.value })} /></Field>
            <Field label={t("سنة الموديل", "Model year")}><Input inputMode="numeric" data-trade-year value={trade.year} onChange={(e) => setTrade({ ...trade, year: digits(e.target.value).replace(/\./g, "").slice(0, 4) })} /></Field>
            <Field label={t("الشاسيه", "Chassis")}><Input value={trade.chassis_no} data-trade-chassis onChange={(e) => setTrade({ ...trade, chassis_no: e.target.value })} /></Field>
            <Field label={t("اللوحة", "Plate")}><Input value={trade.plate_no} data-trade-plate onChange={(e) => setTrade({ ...trade, plate_no: e.target.value })} /></Field>
            <Field label={t("العداد (كم)", "Odometer (km)")}><Input inputMode="decimal" value={trade.odometer_km} onChange={(e) => setTrade({ ...trade, odometer_km: digits(e.target.value) })} /></Field>
            <Field label={t("حالة العربية", "Condition")}><Input value={trade.condition} onChange={(e) => setTrade({ ...trade, condition: e.target.value })} /></Field>
            <Field label={t("تقرير الفحص", "Inspection report")}><Input value={trade.inspection} onChange={(e) => setTrade({ ...trade, inspection: e.target.value })} /></Field>
            <Field label={t("صور (روابط)", "Photos (links)")}><Input value={trade.photos} onChange={(e) => setTrade({ ...trade, photos: e.target.value })} /></Field>
            <Field label={t("تقييم المعرض", "Showroom valuation")}><Input inputMode="decimal" value={trade.fair} data-trade-fair onChange={(e) => setTrade({ ...trade, fair: digits(e.target.value) })} /></Field>
            <Field label={t("سعر الاستبدال المتفق عليه", "Agreed trade-in value")}><Input inputMode="decimal" value={trade.value} data-trade-value onChange={(e) => setTrade({ ...trade, value: digits(e.target.value) })} /></Field>
            <Field label={t("الفرق المطلوب", "Difference")}>
              <Input readOnly className="opacity-70" value={money(tradeDiff)} data-trade-diff /></Field>
          </div>}
          {trade.on ? <div className="mt-3 rounded-xl border border-line bg-panel2/50 p-3 text-xs font-bold">
            <div className="text-mute">{t("العربية القديمة بتدخل المخزون بحركة استبدال وبطاقة مخزون جديدة وقت إصدار الفاتورة، وقيمتها بتتسجل كالتزام مالي.",
              "The old car enters stock as a trade-in with a new stock card when the invoice is issued, and its value is recorded as a liability.")}</div>
            <div className="mt-2 flex items-center justify-between gap-2">
              <span className={cx(deal?.tradein?.approved_by_id ? "text-accent" : "text-bad")}>
                {deal?.tradein?.approved_by_id ? t("التقييم معتمد", "Valuation approved") : t("التقييم محتاج اعتماد", "Valuation needs approval")}</span>
              <Btn kind="soft" disabled={!mayApprove || busy} onClick={() => approve("tradein")} data-approve-trade>
                {t("اعتماد التقييم", "Approve the valuation")}</Btn>
            </div>
          </div> : null}
        </Card>}

        {step === 5 && <Card title={t("٦) المراجعة والاعتماد", "6) Review and approval")}>
          <div className="grid gap-3 lg:grid-cols-2">
            <div className="rounded-xl border border-line bg-panel2/50 p-3 text-xs font-bold">
              <div className="mb-1 text-sm font-black">{t("ملخص الصفقة", "Deal summary")}</div>
              <div className="grid grid-cols-2 gap-1 text-[11.5px] text-mute">
                <span>{t("العربية", "Car")} <b className="text-ink">{car?.name ?? "—"}</b></span>
                <span>{t("العميل", "Customer")} <b className="text-ink">{person?.name || form.name || "—"}</b></span>
                <span>{t("سعر البيع", "Sale price")} <b className="num text-ink">{money(agreed)}</b></span>
                <span>{t("إجمالي المدفوع", "Collected")} <b className="num text-accent">{money(collected)}</b></span>
                <span>{t("الباقي على العميل", "Still owed")} <b className={cx("num", owed > 0 ? "text-bad" : "text-accent")}>{money(owed)}</b></span>
                <span>{t("حالة الصفقة", "Deal status")} <b className="text-ink">{STATUS_AR[deal?.status ?? "draft"] ?? deal?.status}</b></span>
              </div>
            </div>
            <div className="rounded-xl border border-line bg-panel2/50 p-3" data-checks>
              <div className="mb-1 text-sm font-black">{t("التحقق قبل الاعتماد", "Checks before approval")}</div>
              {checks.map(([label, ok, hint], i) => (
                <div key={i} className="flex items-center justify-between gap-2 border-b border-line py-1 text-[11.5px] font-bold last:border-0" data-check={i}>
                  <span>{label}</span>
                  <span className={ok ? "text-accent" : "text-bad"}>{ok ? t("سليم", "OK") : hint}</span>
                </div>))}
            </div>
          </div>
          {saleError && <div className="mt-3 rounded-xl border border-bad/40 bg-bad/10 p-3 text-[12.5px] font-bold text-bad" data-sale-error>
            <div>{saleError}</div>
            {car?.product_id && <a className="mt-1 inline-block underline" href={`/cars/${car.product_id}`} target="_blank" rel="noreferrer" data-sale-error-link>
              {t("افتح ملف العربية وسجّل الفحص", "Open the car file and record the inspection")}</a>}
          </div>}
          <div className="mt-3 flex justify-end">
            <Btn onClick={() => { if (blocked(t("نحفظ المراجعة", "save the review"))) return; void saveDeal(); }}
              disabled={busy} data-review-save data-review-blocked={allOk ? "0" : "1"}>
              {t("حفظ واعتماد المراجعة (مش بيع)", "Save the review (not a sale)")}</Btn>
            {failing.length > 0 && <span className="ms-2 self-center text-[11.5px] font-bold text-bad" data-review-reason>
              {t("ناقص", "Missing")}: {failing.map((c) => c[2]).join(" · ")}</span>}
          </div>
        </Card>}

        {step === 6 && <Card title={t("٧) الفاتورة والتحصيل", "7) Invoice and collection")}>
          {!issued ? <>
            <p className="mb-3 text-xs font-bold text-mute">
              {t("إصدار الفاتورة بيسجل المبيعات والمخزون والحسابات، وبيسجل التحصيل الفعلي بس في الخزينة.",
                 "Issuing the invoice records the sale, stock and accounts, and puts only the actual collection into the treasury.")}
            </p>
            <Btn onClick={() => { if (blocked(t("نصدر الفاتورة", "issue the invoice"))) return; void issueInvoice(); }}
              disabled={busy} data-issue data-issue-blocked={allOk ? "0" : "1"}>{t("تم البيع — إصدار الفاتورة وتسجيل التحصيل", "Sold — issue the invoice and record collection")}</Btn>
            {!allOk ? <div className="mt-2 text-[11.5px] font-bold text-bad" data-issue-missing>
              {t("ناقص قبل البيع", "Missing before the sale")}: {checks.filter((c) => !c[1]).map((c) => c[2]).join(" · ")}</div> : null}
            {saleError && <div className="mt-2 rounded-xl border border-bad/40 bg-bad/10 p-3 text-[12.5px] font-bold text-bad" data-issue-error>
              <div>{saleError}</div>
              {car?.product_id && <a className="mt-1 inline-block underline" href={`/cars/${car.product_id}`} target="_blank" rel="noreferrer" data-issue-error-link>
                {t("افتح ملف العربية وسجّل الفحص", "Open the car file and record the inspection")}</a>}
            </div>}
          </> : <div className="grid gap-3 lg:grid-cols-3" data-issued>
            <div className="rounded-xl border border-accent/40 bg-accent/10 p-3 text-sm font-bold lg:col-span-2">
              <div className="mb-2">{t("اتعملت الفاتورة", "Invoice issued")}: <b className="num">{issued.invoice ?? `#${issued.plan}`}</b>
                {issued.plan ? ` · ${t("خطة أقساط", "Instalment plan")} #${issued.plan}` : ""}</div>
              <div className="grid grid-cols-3 gap-2 text-[11.5px] text-mute">
                <span>{t("إجمالي الصفقة", "Deal total")} <b className="num text-ink">{money(deal?.net_total ?? net)}</b></span>
                <span>{t("محصل الآن", "Collected")} <b className="num text-accent">{money(deal?.collected ?? collected)}</b></span>
                <span>{t("الباقي على العميل", "Still owed")}
                  <b className="num text-bad" data-issued-owed>{money(Math.max(0, Math.round(((deal?.net_total ?? net) - (deal?.collected ?? collected)) * 100) / 100))}</b></span>
              </div>
              <div className="mt-2 text-[11.5px] font-bold text-mute">
                {t("العميل", "Customer")}: <b className="text-ink">{person?.name || form.name || "—"}</b>
              </div>
            </div>
            <div className="rounded-xl border border-line bg-panel2/50 p-3">
              <div className="mb-1 text-sm font-black">{t("المستندات", "Documents")}</div>
              <div className="flex flex-col gap-2">
                {deal?.invoice_id ? <Btn kind="ghost" onClick={() => window.open(`/print/sales/${deal.invoice_id}`, "_blank")}>{t("اطبع الفاتورة", "Print the invoice")}</Btn> : null}
                {deal?.invoice_id ? <Btn kind="ghost" data-car-invoice-preview onClick={() => setCarInv(deal.invoice_id)}>{t("فاتورة العربية", "Car invoice")}</Btn> : null}
                {deal?.plan_id ? <Btn kind="ghost" onClick={() => window.open(`/print/cars-contract/${deal.plan_id}`, "_blank")}>{t("اطبع عقد التقسيط", "Print the instalment contract")}</Btn> : null}
                {deal?.sale_contract_id ? <Btn kind="ghost" onClick={() => window.open(`/print/cars-sale-contract/${deal.sale_contract_id}`, "_blank")}>{t("اطبع عقد البيع", "Print the sale contract")}</Btn> : null}
                {deal?.invoice_id ? <Btn kind="danger" onClick={() => void cancelContract()} disabled={busy} data-cancel-contract>
                  {t("إلغاء العقد", "Cancel the contract")}</Btn> : null}
                {cancelNote ? <p className="rounded-lg border border-line bg-panel2/60 px-2 py-1.5 text-[11px] font-bold text-mute" data-cancel-note>{cancelNote}</p> : null}
                {deal?.sale_contract_id ? (
                  <div className="rounded-xl border border-line bg-panel p-2" data-contract-terms>
                    <div className="mb-1 text-[11.5px] font-black">{t("شروط العقد (سطر لكل بند)", "Contract terms (one per line)")}</div>
                    <textarea value={terms} onChange={(e) => setTerms(e.target.value)} rows={6}
                      className="w-full rounded-lg border border-line bg-field p-2 text-[11.5px] font-bold leading-relaxed"
                      data-contract-terms-input />
                    <div className="mt-1 flex items-center justify-between gap-2">
                      <span className="text-[10.5px] font-bold text-mute">{t("اللوجو من الإعدادات ← تصميم الفاتورة", "Logo from Settings → Invoice design")}</span>
                      <Btn kind="soft" disabled={termsBusy}
                        onClick={async () => {
                          if (!deal?.sale_contract_id) return;
                          setTermsBusy(true);
                          try {
                            await api(`cars/sale-contracts/${deal.sale_contract_id}`, { method: "PATCH",
                              body: { terms_text: terms.split("\n").map((x) => x.trim()).filter(Boolean) } });
                            toast(t("شروط العقد اتحفظت", "Contract terms saved"), "ok");
                          } catch (e) { err(new Error(friendly(e))); } finally { setTermsBusy(false); }
                        }} data-contract-terms-save>{t("احفظ الشروط", "Save terms")}</Btn>
                    </div>
                  </div>) : null}
              </div>
            </div>
            <div className="rounded-xl border border-line bg-panel2/50 p-3 lg:col-span-3">
              <div className="mb-1 text-sm font-black">{t("سطور الدفع", "Payment lines")}</div>
              <div className="grid gap-1">
                {pays.filter((x) => num0(x.amount) > 0).map((x, i) => (
                  <div key={i} className="flex items-center justify-between gap-2 border-b border-line py-1 text-[11.5px] font-bold last:border-0">
                    <span>{KINDS.find((k) => k[0] === x.kind)?.[1] ?? x.kind}</span>
                    <span className={cx("num", COLLECTED.has(x.kind) ? "text-accent" : "text-mute")}>{money(num0(x.amount))} · {COLLECTED.has(x.kind) ? t("محصل", "Collected") : t("مستحق", "Receivable")}</span>
                  </div>))}
              </div>
            </div>
          </div>}
        </Card>}

        {step === 7 && <Card title={t("٨) تسليم العربية", "8) Deliver the car")}>
          {!delivered ? <>
            <div className="grid gap-2 sm:grid-cols-3">
              <Field label={t("اسم مستلم العربية", "Receiver name")}><Input value={del.receiver_name} data-del-receiver onChange={(e) => setDel({ ...del, receiver_name: e.target.value })} /></Field>
              <Field label={t("تاريخ ووقت التسليم", "Delivery date/time")}><Input placeholder="YYYY-MM-DDTHH:MM" value={del.delivered_at} onChange={(e) => setDel({ ...del, delivered_at: e.target.value })} /></Field>
              <Field label={t("قراءة العداد عند التسليم", "Odometer at delivery")}><Input inputMode="decimal" value={del.odometer_km} onChange={(e) => setDel({ ...del, odometer_km: digits(e.target.value) })} /></Field>
              <Field label={t("حالة العربية", "Car condition")}><Input value={del.car_condition} onChange={(e) => setDel({ ...del, car_condition: e.target.value })} /></Field>
              <Field label={t("عدد المفاتيح", "Keys")}><Input inputMode="numeric" value={del.keys_count} onChange={(e) => setDel({ ...del, keys_count: digits(e.target.value).replace(/\./g, "") })} /></Field>
              <Field label={t("المستندات المسلمة", "Documents handed over")}><Input value={del.documents} onChange={(e) => setDel({ ...del, documents: e.target.value })} /></Field>
              <Field label={t("الملحقات", "Accessories")}><Input value={del.accessories} onChange={(e) => setDel({ ...del, accessories: e.target.value })} /></Field>
              <Field label={t("صور قبل التسليم (روابط)", "Photos (links)")}><Input value={del.photos} onChange={(e) => setDel({ ...del, photos: e.target.value })} /></Field>
              <Field label={t("توقيع العميل", "Customer signature")}><Input value={del.customer_signature} onChange={(e) => setDel({ ...del, customer_signature: e.target.value })} /></Field>
              <Field label={t("توقيع الموظف المسؤول", "Staff signature")}><Input value={del.staff_signature} onChange={(e) => setDel({ ...del, staff_signature: e.target.value })} /></Field>
              <Field label={t("ملاحظات", "Notes")}><Input value={del.note} onChange={(e) => setDel({ ...del, note: e.target.value })} /></Field>
            </div>
            <div className="mt-3 flex justify-end">
              <Btn onClick={deliver} disabled={busy || !mayEdit || !deal?.invoice_id && !deal?.plan_id} data-deliver>
                {t("تسجيل التسليم وإغلاق الصفقة", "Record the delivery and close the deal")}</Btn>
            </div>
            {!(deal?.invoice_id || deal?.plan_id) ? <p className="mt-2 text-[11px] font-bold text-bad">
              {t("لازم فاتورة الأول (خطوة ٧).", "The invoice comes first (step 7).")}</p> : null}
          </> : <div className="grid gap-3 lg:grid-cols-3" data-delivered>
            <div className="rounded-xl border border-accent/40 bg-accent/10 p-3 text-sm font-bold lg:col-span-2">
              {t("اتسجل التسليم — حالة العربية «تم التسليم».", "Delivery recorded — the car is marked delivered.")}
              <div className="mt-2 grid grid-cols-2 gap-2 text-[11.5px] text-mute sm:grid-cols-3">
                <span>{t("المستلم", "Receiver")} <b className="text-ink">{del.receiver_name || "—"}</b></span>
                <span>{t("التاريخ", "Date")} <b className="num text-ink">{(del.delivered_at || "").slice(0, 16).replace("T", " ") || "—"}</b></span>
                <span>{t("العداد", "Odometer")} <b className="num text-ink">{del.odometer_km || "—"}</b></span>
                <span>{t("حالة العربية", "Condition")} <b className="text-ink">{del.car_condition || "—"}</b></span>
                <span>{t("المفاتيح", "Keys")} <b className="num text-ink">{del.keys_count || "—"}</b></span>
                <span>{t("المستندات", "Documents")} <b className="text-ink">{del.documents || "—"}</b></span>
                <span>{t("الملحقات", "Accessories")} <b className="text-ink">{del.accessories || "—"}</b></span>
                <span>{t("توقيع العميل", "Customer signature")} <b className="text-ink">{del.customer_signature || "—"}</b></span>
                <span>{t("توقيع الموظف", "Staff signature")} <b className="text-ink">{del.staff_signature || "—"}</b></span>
              </div>
            </div>
            <div className="rounded-xl border border-line bg-panel2/50 p-3">
              <div className="mb-1 text-sm font-black">{t("المستند", "Document")}</div>
              <Btn kind="ghost" onClick={() => window.open(`/print/cars-delivery/${deal?.id}`, "_blank")}>{t("اطبع محضر التسليم", "Print the delivery note")}</Btn>
            </div>
          </div>}
        </Card>}

        <div className="sticky bottom-0 mt-4 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-line bg-panel/80 p-3 " data-sale-bar>
          <div className="text-xs font-bold text-mute">
            {car ? `${car.name}${person ? ` · ${person.name}` : ""}` : t("لسه مفيش عربية مختارة", "No car picked yet")}
            {deal?.id ? ` · ${t("صفقة", "deal")} #${deal.id}` : ""}
          </div>
          <div className="flex gap-2">
            <Btn kind="ghost" onClick={() => saveDeal()} disabled={busy || !mayEdit || !car} data-sale-save>{t("حفظ كمسودة", "Save draft")}</Btn>
            <Btn kind="ghost" onClick={() => setStep(Math.max(0, step - 1))} disabled={step === 0} data-sale-prev>{t("السابق", "Previous")}</Btn>
            <Btn onClick={goNext} disabled={step === STEPS.length - 1} data-sale-next>{t("التالي", "Next")}</Btn>
            <Btn kind="danger" onClick={() => { if (dirty) setLeaveTo("clear"); else clearSale(); }} data-sale-cancel>{t("إلغاء", "Cancel")}</Btn>
          </div>
        </div>
      </Page>
      <Modal open={!!leaveTo} onClose={() => setLeaveTo(null)} title={t("في بيانات مش متحفظة", "Unsaved data")}>
        <div className="space-y-4" data-sale-leave-warn>
          <div className="text-base font-black text-ink">{t(leaveTo === "clear"
            ? "في بيانات مش متحفظة — متأكد إنك عايز تلغي البيع؟"
            : "في بيانات مش متحفظة — متأكد إنك عايز تقفل الصفحة؟",
            "There is unsaved data — are you sure?")}</div>
          <div className="text-sm text-mute">{t("لو خرجت دلوقتي البيانات اللي كتبتها هتتمسح من الشاشة ومش هتتسجل.", "If you leave now what you entered is cleared and nothing is saved.")}</div>
          <div className="flex gap-2">
            <button type="button" data-sale-leave-yes onClick={leaveNow} className="flex-1 rounded-xl border-2 border-line bg-panel px-3 py-2.5 text-sm font-black text-ink hover:bg-panel2">{t("نعم", "Yes")}</button>
            <button type="button" data-sale-leave-no autoFocus onClick={() => setLeaveTo(null)} className="flex-1 rounded-xl bg-accent px-3 py-2.5 text-sm font-black text-white shadow">{t("لا", "No")}</button>
          </div>
        </div>
      </Modal>
      <Modal open={!!lossMsg} onClose={() => setLossMsg(null)} title={t("تأكيد البيع بخسارة", "Sell below cost?")}>
        <div className="space-y-3">
          <div data-loss-msg className="rounded-xl border-2 border-warn/50 bg-warn/10 px-4 py-3 text-sm font-bold leading-7 text-ink">
            {lossMsg}
          </div>
          <div className="flex flex-wrap justify-end gap-2">
            <Btn kind="ghost" data-loss-cancel onClick={() => setLossMsg(null)}>{t("لأ، راجع السعر", "No, check the price")}</Btn>
            <Btn data-loss-ok disabled={busy} onClick={() => { setLossMsg(null); void issueInvoice(true); }}>
              {t("أيوه، كمّل البيع", "Yes, sell it")}</Btn>
          </div>
        </div>
      </Modal>
      {carInv ? (
        <Modal open onClose={() => setCarInv(null)} title={t("فاتورة العربية — معاينة قبل الطباعة", "Car invoice - preview")} wide>
          <div className="space-y-3">
            <iframe data-car-invoice-frame src={`/print/car-invoice/${carInv}`} title="car-invoice"
              className="h-[70vh] w-full rounded-xl border border-line bg-white" />
            <div className="flex flex-wrap justify-end gap-2">
              <Btn kind="ghost" onClick={() => setCarInv(null)}>{t("إغلاق", "Close")}</Btn>
              <Btn onClick={() => window.open(`/print/car-invoice/${carInv}`, "_blank")}>{t("طباعة", "Print")}</Btn>
            </div>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}
