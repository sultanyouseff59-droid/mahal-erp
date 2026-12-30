"use client";
// شراء عربية: ٧ خطوات في شاشة واحدة. كل خطوة بتتحفظ في المسودة على الجهاز، والتأكيد في الآخر
// بيسجّل العربية + قيد الشراء + المصاريف مرة واحدة. الفحص اختياري هنا وإجباري قبل البيع.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { setLeaveGuard, beginLeave } from "@/lib/leaveGuard";
import { useUndoState } from "@/lib/undo";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { moneyInt as money, num } from "@/lib/format";
import { Badge, Btn, Card, Field, Input, Modal, NumInput, Page, Select, cx, useAsync } from "@/components/ui";
import { DateInput } from "@/components/DateInput";

type Car = { product_id: number; name: string; code: string; purchase_price: number; purchase_date?: string | null };
type Doc = { kind: string; number: string; issued_on: string; expires_on: string };
type Exp = { kind: string; amount: string; capitalised: boolean; paid_from: string };

const STEPS = [
  { n: 1, ar: "بيانات العربية", en: "Car details", hintAr: "الأساسيات", hintEn: "Basics" },
  { n: 2, ar: "البائع", en: "Seller", hintAr: "مين باع", hintEn: "Who sold" },
  { n: 3, ar: "السعر والدفع", en: "Price & payment", hintAr: "كام ودفع إزاي", hintEn: "How much, how paid" },
  { n: 4, ar: "الفحص", en: "Inspection", hintAr: "حالة العربية", hintEn: "Condition" },
  { n: 5, ar: "المستندات", en: "Documents", hintAr: "الورق", hintEn: "Papers" },
  { n: 6, ar: "المصاريف", en: "Expenses", hintAr: "الرسوم", hintEn: "Fees" },
  { n: 7, ar: "المراجعة", en: "Review", hintAr: "تأكيد", hintEn: "Confirm" },
];

// تاريخ الشراء بيبدأ بنهارده: خانة فاضية كانت بتعرض «dd/mm/yyyy» إنجليزي بدل تاريخ حقيقي.
const _today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const BLANK = { car_kind: "", brand: "", model: "", trim: "", model_year: "", color: "", vin: "", engine_no: "", plate_no: "",
  car_type: "", odometer_km: "", fuel: "", gearbox: "", engine_cc: "", branch: "", status: "available",
  purchase_date: _today(), licence_due: "", notes: "", purchase_price: "", asking_price: "", asking_price_max: "",
  // مفيش طريقة دفع مختارة من الأول — مفيش خصم من الخزينة من غير اختيار المستخدم
  pay_method: "", seller_kind: "owner", seller_name: "", seller_phone: "", seller_national_id: "",
  splits: [] as { method: string; amount: string }[],
  seller_address: "", seller_source: "", broker_name: "", trade_asking: "" };
type Form = typeof BLANK;

const ITEMS = [
  { k: "motor", ar: "الموتور", en: "Engine" },
  { k: "chassis", ar: "الشاسيه", en: "Chassis" },
  { k: "paint", ar: "الدهان", en: "Paint" },
  { k: "tyres", ar: "الكاوتش", en: "Tyres" },
  { k: "electric", ar: "الكهربا والتكييف", en: "Electrical & AC" },
  { k: "suspension", ar: "العفشة", en: "Suspension" },
];
const STATE_LABEL: Record<string, { ar: string; en: string; tone: "ok" | "warn" | "bad" }> = {
  ok: { ar: "سليم", en: "Fine", tone: "ok" },
  warn: { ar: "يحتاج إصلاح", en: "Needs work", tone: "warn" },
  bad: { ar: "عيب كبير", en: "Major fault", tone: "bad" },
};
const PAY: Record<string, string> = { cash: "1000", bank: "1100", credit: "2000", split: "2000" };
const PAY_CHOSEN = (m: string) => Boolean(PAY[m]);
// طرق الدفع في شاشة الشراء: كاش/تحويل/بطاقة + اللي المستخدم ضافه، وأخيرًا «آجل على حساب المورد».
const PAY_OPTIONS: [string, string, string][] = [
  ["cash", "كاش من الخزينة", "Cash from treasury"], ["bank_transfer", "تحويل بنكي", "Bank transfer"],
  ["card", "بطاقة بنكية", "Bank card"], ["vodafone_cash", "فودافون كاش", "Vodafone Cash"],
  ["credit", "آجل على حساب المورد", "On the supplier's account"],
];
const DRAFT_KEY = "mahal.car-buy.draft";

export default function BuyCarPage() {
  const { t, can, toast, err } = useApp();
  const router = useRouter();
  const mayEdit = can("cars.update");
  const [step, setStep] = useState(1);
  // Ctrl+Z / Ctrl+Y جوه الشاشة قبل الحفظ (شغال بالكيبورد العربي)
  const undoF = useUndoState<Form>({ ...BLANK });
  const f = undoF.value; const setF = undoF.set;
  const [insp, setInsp] = useState<Record<string, string>>({});
  const [score, setScore] = useState("");
  const [docs, setDocs] = useState<Record<string, Doc>>({});
  const [exps, setExps] = useState<Exp[]>([]);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<{ product_id: number; name: string; warns: string[] } | null>(null);
  const brands = useAsync<{ values: string[] }>(() => api("cars/suggestions", { query: { field: "brand" } }), []);
  const recent = useAsync<{ vehicles: Car[] }>(() => api("cars/vehicles"), [saved]);
  const set = (k: keyof Form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setF({ ...f, [k]: e.target.value });

  // مسودة محفوظة على الجهاز: تقفل الشاشة وتكمّل بعدين من نفس الخطوة
  useEffect(() => {
    try {
      const raw = localStorage.getItem(DRAFT_KEY);
      if (!raw) return;
      const d = JSON.parse(raw);
      if (d && d.f) { setF({ ...BLANK, ...d.f }); setInsp(d.insp ?? {}); setScore(d.score ?? "");
        setDocs(d.docs ?? {}); setExps(d.exps ?? []); setStep(Math.min(7, Math.max(1, Number(d.step) || 1))); }
    } catch { /* مسودة تالفة: نبدأ من الأول */ }
  }, []);
  useEffect(() => {
    try { localStorage.setItem(DRAFT_KEY, JSON.stringify({ f, insp, score, docs, exps, step })); } catch { /* مساحة الجهاز */ }
  }, [f, insp, score, docs, exps, step]);

  /* حماية البيانات المش متحفظة (طلب سلطان): أي خروج من الشاشة وانت في نص العربية بيسأل الأول.
     الشاشة دي بتحفظ مسودة على الجهاز، فـ«لا» بترجّعك زي ما انت، و«نعم» بتمسح المسودة كمان
     عشان مفيش حاجة ترجع من وراك. */
  const [leaveTo, setLeaveTo] = useState<string | null>(null);
  const skipLeave = useRef(false);
  const leaving = useRef(false);
  const pendingProceed = useRef<(() => void) | null>(null);
  const pendingEl = useRef<HTMLElement | null>(null);
  const dirty = !!saved || step > 1 || Object.keys(insp).length > 0 || Object.keys(docs).length > 0
    || exps.length > 0 || score.trim() !== ""
    || JSON.stringify(f) !== JSON.stringify({ ...BLANK });
  useEffect(() => {
    if (!dirty) return;
    const before = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ""; };
    const SEL = 'a[href], [aria-label="close-tab"], [aria-label="back"], [data-buy-leave]';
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
  function clearAll() {
    setF({ ...BLANK }); setInsp({}); setScore(""); setDocs({}); setExps([]); setStep(1); setSaved(null);
    try { localStorage.removeItem(DRAFT_KEY); } catch { /* ignore */ }
  }
  function leaveNow() {
    beginLeave(skipLeave, leaving);
    const to = leaveTo; const el = pendingEl.current;
    setLeaveTo(null); pendingEl.current = null;
    clearAll();
    if (to === "__back__") { router.back(); return; }
    if (pendingProceed.current) { const go = pendingProceed.current; pendingProceed.current = null; go(); return; }
    if (el) { el.click(); return; }
    if (to && to !== "el") router.push(to);
  }

  const numOf = (v: string) => (v ? Number(v) : 0);
  // رصيد الخزينة الحقيقي: الشراء بيسحب منها، فلازم تحذير قبل الحفظ لو هتوصل لرصيد سالب
  const [cashBal, setCashBal] = useState<number | null>(null);
  useEffect(() => {
    let live = true;
    void (async () => {
      try {
        const r = await api<{ accounts: { balance: string; is_active: boolean }[] }>("treasury/accounts");
        if (!live) return;
        const t0 = r.accounts.filter((a) => a.is_active).reduce((sum, a) => sum + Number(a.balance || 0), 0);
        setCashBal(Number.isFinite(t0) ? t0 : null);
      } catch { if (live) setCashBal(null); }
    })();
    return () => { live = false; };
  }, []);
  // تقسيم الدفع: مجموع الصفوف لازم يغطي سعر الشراء، والباقي بيبان قبل الحفظ.
  // صف دفع افتراضي: المستخدم لازم يشوف اختيار مصدر الدفع فورًا (خزينة/فودافون/بنك/آجل)،
  // مش يضطر يدوس «طريقة دفع تانية» الأول — قرار سلطان ٣٠ ديسمبر.
  // صف الدفع بيظهر فاضي: مفيش طريقة متختارة افتراضيًا — المستخدم هو اللي يختار
  // (قرار سلطان ٣٠ ديسمبر). والحفظ/الخطوة اللي بعدها بيمنع لو مفيش اختيار.
  const [payErr, setPayErr] = useState("");
  const splitRows = (f.splits && f.splits.length) ? f.splits
    : [{ method: "", amount: "" }] as { method: string; amount: string }[];
  const splitTotal = splitRows.reduce((sum, r) => sum + numOf(r.amount), 0);
  const priceNow = numOf(f.purchase_price);
  const splitRest = Math.round((priceNow - splitTotal) * 100) / 100;
  const splitOver = Math.round((splitTotal - priceNow) * 100) / 100;   // مدفوع أكبر من سعر الشراء = مرفوض
  /* اللي بيتسحب فعلًا من الخزينة/البنك/المحفظة (مش الآجل على المورد)، ومقارنته بالرصيد الحالي.
     شاشة الشراء مكان السحب، فالسالب بيتحسب هنا ويظهر قبل الحفظ. */
  const cashOut = Math.round(splitRows.filter((r) => r.method !== "credit")
    .reduce((sum, r) => sum + numOf(r.amount), 0) * 100) / 100;
  const cashAfter = cashBal === null ? null : Math.round((cashBal - cashOut) * 100) / 100;
  // الباقي اللي هيتسجل آجل على المورد — بيتقال صريح، مش بيسيب المستخدم يكتشفه بعدين
  const restOnCredit = f.pay_method === "split" ? Math.max(0, Math.round((priceNow - splitTotal) * 100) / 100) : 0;
  /* الآجل بيتسجل على حساب الموردين، فمحتاج اسم مورد. مالك فرد من غير اسم = مفيش مورد،
     والآجل يتقفل ويظهر السبب قبل التأكيد بدل رسالة مضللة بعد الضغط. */
  const hasSupplier = f.seller_name.trim().length > 0;
  const creditNeedsSupplier = !hasSupplier && (f.pay_method === "credit" || (f.pay_method === "split" && restOnCredit > 0.005));
  const CREDIT_MSG = t("الدفع الآجل لازم يكون لمورد مسجل. اختار مورد أو غيّر الدفع لكاش",
    "Credit needs a registered supplier. Pick a supplier or switch the payment to cash");
  /* زرار التأكيد المقفول لازم يقول السبب على الشاشة: أي شرط بيمنع الحفظ بيتحوّل رسالة مكتوبة.
     قبل كده كان بيتقفل من غير كلمة، والمستخدم يقف قدامه ما يعرفش يعمل إيه. */
  const saveBlock = !mayEdit ? t("مش عندك صلاحية تعديل العربيات — كلّم مدير النظام",
      "You do not have permission to edit cars - ask the administrator")
    : splitOver > 0.005 ? t(`المدفوع أكبر من سعر الشراء بـ ${money(splitOver)} — عدّل مبالغ الدفع في خطوة الدفع`,
      `Paid exceeds the purchase price by ${money(splitOver)} - fix the payment amounts in the payment step`)
    : creditNeedsSupplier ? CREDIT_MSG
    : !PAY_CHOSEN(f.pay_method) ? t("اختار طريقة الدفع الأول", "Choose the payment method first")
    : "";
  // سطر القيد في المراجعة لازم يقول الحقيقة: كاش بس، ولا كاش + آجل، ولا آجل بس
  const _paidPart = f.pay_method === "credit" ? 0 : (f.pay_method === "split" ? Math.min(splitTotal, priceNow) : priceNow);
  const _creditPart = Math.max(0, Math.round((priceNow - _paidPart) * 100) / 100);
  const entryCreditAr = _creditPart > 0.005 && _paidPart > 0.005
    ? `دائن الخزينة ${money(_paidPart)} وحساب المورد ${money(_creditPart)}`
    : _creditPart > 0.005 ? `دائن حساب المورد ${money(_creditPart)}` : `دائن الخزينة ${money(_paidPart)}`;
  const entryCreditEn = _creditPart > 0.005 && _paidPart > 0.005
    ? `credit treasury ${money(_paidPart)} and supplier account ${money(_creditPart)}`
    : _creditPart > 0.005 ? `credit supplier account ${money(_creditPart)}` : `credit treasury ${money(_paidPart)}`;
  const capTotal = exps.filter((x) => x.capitalised).reduce((a, x) => a + numOf(x.amount), 0);
  const runTotal = exps.filter((x) => !x.capitalised).reduce((a, x) => a + numOf(x.amount), 0);
  const realCost = numOf(f.purchase_price) + capTotal;
  const profit = numOf(f.asking_price) - realCost;

  function go(n: number) {
    if (n > step) {
      const bad = check(step);
      if (bad) { toast(bad, "bad"); return; }
    }
    setStep(Math.min(7, Math.max(1, n)));
  }
  function check(n: number): string | null {
    if (n === 1) {
      if (!f.car_kind) return t("اختار الأول: جديدة ولا استعمال؟", "First: is the car new or used?");
      if (!f.brand.trim() || !f.model.trim()) return t("اكتب ماركة وموديل العربية", "Brand and model are required");
      if (!f.vin.trim()) return t("رقم الشاسيه مطلوب — العربية مش بتتسجل من غيره", "VIN is required");
      if (f.car_kind !== "new" && !f.plate_no.trim()) return t("رقم اللوحة مطلوب", "Plate number is required");
    }
    if (n === 3) {
      if (numOf(f.purchase_price) <= 0) return t("اكتب سعر الشراء", "Purchase price is required");
      // مفيش تخطي لخطوة الدفع من غير ما يختار مصدر الدفع بنفسه (قرار سلطان ٣٠ ديسمبر)
      if (!PAY_CHOSEN(f.pay_method)) return t("اختار طريقة الدفع الأول", "Choose the payment method first");
    }
    return null;
  }

  async function save() {
    for (const n of [1, 3]) { const bad = check(n); if (bad) { setStep(n); setPayErr(bad); toast(bad, "bad"); return; } }
    setPayErr("");
    // الآجل من غير مورد مسجل بيترفض في السيرفر كمان — هنا بنقول السبب بدري وبوضوح
    if (creditNeedsSupplier) { setStep(2); toast(CREDIT_MSG, "bad"); return; }
    setBusy(true);
    const warns: string[] = [];
    try {
      const docList = Object.entries(docs)
        .filter(([, d]) => d.number || d.issued_on || d.expires_on)
        .map(([kind, d]) => ({ kind, number: d.number || null, issued_on: d.issued_on || null,
          expires_on: d.expires_on || null, note: null }));
      if (f.licence_due && !docList.some((d) => d.kind === "licence"))
        docList.push({ kind: "licence", number: null, issued_on: null, expires_on: f.licence_due, note: null });
      const res = await api<{ product_id: number; name: string }>("cars/vehicles", { method: "POST", body: {
        car_kind: f.car_kind || "used",
        brand: f.brand, model: f.model, trim: f.trim || null, model_year: f.model_year ? Number(f.model_year) : null,
        color: f.color || null, vin: f.vin || null, engine_no: f.engine_no || null,
        plate_no: f.car_kind === "new" ? null : (f.plate_no || null),
        car_type: f.car_type.trim() || null,
        odometer_km: f.odometer_km ? Number(f.odometer_km) : null, fuel: f.fuel || null, gearbox: f.gearbox || null,
        engine_cc: f.engine_cc ? Number(f.engine_cc) : null, branch: f.branch || null, status: f.status || "available",
        purchase_date: f.purchase_date || null, licence_due: f.licence_due || null, notes: f.notes || null,
        purchase_price: numOf(f.purchase_price), asking_price: f.asking_price ? Number(f.asking_price) : null,
        paid_from: PAY[f.pay_method] ?? null,
        // تقسيم الدفع: كل صف بيتبعت بطريقته ومبلغه، والباقي (لو فيه) بيتحط على paid_from
        payments: splitRows.filter((r) => r.method !== "credit" && numOf(r.amount) > 0)
          .map((r) => ({ method_code: r.method, amount: numOf(r.amount) })),
        seller_kind: f.seller_kind || null, seller_name: f.seller_name || null, seller_phone: f.seller_phone || null,
        seller_national_id: f.seller_national_id || null, seller_address: f.seller_address || null,
        seller_source: f.seller_source || null,
        inspection: Object.keys(insp).length ? insp : null,
        inspection_score: score ? Number(score) : null,
        documents: docList.length ? docList : null } });
      for (const e of exps) {
        if (numOf(e.amount) <= 0) continue;
        try {
          await api(`cars/vehicles/${res.product_id}/expenses`, { method: "POST", body: {
            kind: e.kind || "other", amount: numOf(e.amount), capitalised: e.capitalised,
            paid_from: e.paid_from || "1000", note: null } });
        } catch (e2) { warns.push(`${e.kind}: ${friendly(e2)}`); }
      }
      setSaved({ product_id: res.product_id, name: res.name, warns });
      setF({ ...BLANK }); setInsp({}); setScore(""); setDocs({}); setExps([]); setStep(1);
      try { localStorage.removeItem(DRAFT_KEY); } catch { /* ignore */ }
      toast(t("اتسجلت العربية وقيد الشراء", "Car bought and the purchase posted"), "ok");
    } catch (e) { err(new Error(friendly(e))); } finally { setBusy(false); }
  }

  const last = (recent.data?.vehicles ?? []).slice(0, 6);
  /* الفحص للمستعملة بس (قرار سلطان): في الجديدة الخطوة مش موجودة أصلاً، والترقيم بيتصلح لوحده
     من قايمة الخطوات الظاهرة — مفيش خطوة فاضية ولا رقم مقفول. */
  const steps = f.car_kind === "new" ? STEPS.filter((s2) => s2.n !== 4) : STEPS;
  useEffect(() => { if (f.car_kind === "new" && step === 4) setStep(5); }, [f.car_kind, step]);
  const cur = steps.find((s2) => s2.n === step) ?? steps[0];
  const stepNo = Math.max(1, steps.findIndex((s2) => s2.n === step) + 1);
  const nextOf = (n: number) => { const i = steps.findIndex((s2) => s2.n === n); return steps[Math.min(steps.length - 1, i + 1)]?.n ?? n; };
  const prevOf = (n: number) => { const i = steps.findIndex((s2) => s2.n === n); return steps[Math.max(0, i - 1)]?.n ?? n; };

  return (
    <div style={{ "--accent": "249 115 22" } as React.CSSProperties}>
      <Page title={t(`شراء عربية — الخطوة ${stepNo} من ${steps.length}`, `Buy a car — step ${stepNo} of ${steps.length}`)}
        sub={t("الشاسيه الأول، وبعدها البائع والسعر والفحص والورق والمصاريف — والتأكيد في الآخر.",
               "VIN first, then seller, price, inspection, papers and expenses — confirm at the end.")}
        action={<Link href="/cars" className="rounded-xl border border-line px-4 py-2.5 text-sm font-bold hover:bg-panel2">→ {t("قايمة العربيات", "Cars list")}</Link>}>

        {saved && <Card className="mb-4" title={t("اتسجلت", "Saved")}>
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm font-bold">
            <span>{saved.name} — {t("العربية بقت في المعرض وقيد الشراء اتكتب.", "The car is on the lot and the purchase entry is posted.")}</span>
            <span className="flex gap-2">
              <Btn kind="soft" onClick={() => router.push(`/cars/${saved.product_id}`)}>{t("افتح ملف العربية", "Open the car file")}</Btn>
              <Btn kind="ghost" onClick={() => setSaved(null)}>{t("شراء عربية تانية", "Buy another car")}</Btn>
            </span>
          </div>
          {saved.warns.length > 0 && <div className="mt-2 rounded-xl border border-warn/40 bg-warn/10 p-2 text-xs font-bold text-warn">
            {t("مصاريف ما اتسجلتش: ", "Expenses not saved: ")}{saved.warns.join(" · ")}</div>}
        </Card>}

        <div className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
          {steps.map((s, si) => (
            <button key={s.n} onClick={() => go(s.n)} data-step={s.n} data-step-no={si + 1}
              className={cx("rounded-xl border px-3 py-2 text-right text-[12.5px] font-bold transition",
                s.n === step ? "border-accent bg-accent/15 text-accent"
                  : s.n < step ? "border-accent/50 text-ink hover:bg-panel2" : "border-line text-mute hover:bg-panel2")}>
              <span className="block text-[13.5px]">{si + 1} · {t(s.ar, s.en)}</span>
              {/* سطر «تم» بس للخطوات الخلصانة. التلميح اللي كان تحت كل خطوة (زي «المراجعة» وفوقها
                  «تأكيد») كان بيتقري كنص مكرر — اتشال. */}
              {s.n < step && <span className="text-[11px] font-semibold text-accent">{t("تم", "done")}</span>}
            </button>))}
        </div>

        {step === 1 && <>
          {/* أول حاجة: نوع العربية. نص حر بقتراحات — مش قايمة مقفولة (قاعدة البرنامج). */}
          <Card title={t("نوع العربية", "Car type")}>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <Field label={t("النوع", "Type")} hint={t("اكتب أي نوع — بيتحفظ زي ما كتبته", "Type any value - it is saved as written")}>
                <Input list="buy-car-type-list" value={f.car_type} data-car-type
                  onChange={(e) => setF({ ...f, car_type: e.target.value })}
                  placeholder={t("ملاكي، نصف نقل، ميكروباص…", "Private, light truck, minibus…")} />
                <datalist id="buy-car-type-list">
                  {["ملاكي", "نصف نقل", "نقل", "ميكروباص", "بيك أب", "SUV", "فان", "أجرة"].map((v) => <option key={v} value={v} />)}
                </datalist>
              </Field>
            </div>
            {/* جديدة ولا استعمال في نفس الكارت: السؤالين بيفتحوا الملف، ومفيش داعي لكارت فاضي. */}
            <div className="mt-3 border-t border-line pt-3">
              <div className="mb-1.5 text-[12px] font-bold text-mute">{t("جديدة ولا استعمال؟", "New or used?")}</div>
              <div className="flex flex-wrap gap-2" data-kind-pick>
              {[["new", "جديدة", "New"], ["used", "استعمال", "Used"]].map(([v, ar, en]) => (
                <button key={v} onClick={() => setF({ ...f, car_kind: v })}
                  className={cx("rounded-xl border px-5 py-2.5 text-sm font-bold",
                    f.car_kind === v ? "border-accent bg-accent text-accentink" : "border-line text-mute hover:bg-panel2")}>
                  {t(ar, en)}</button>))}
            </div>
            <p className="mt-2 text-xs text-mute">{f.car_kind === "new"
              ? t("الجديدة: مفيش فحص فني مطلوب — الضمان والمستندات اللي بتحكم.", "New: no inspection needed — warranty and papers govern.")
              : f.car_kind === "used"
                ? t("الاستعمال: الفحص إجباري قبل البيع، والعداد وعدد المالكين بيتسجلوا.", "Used: inspection is required before selling; odometer and previous owners are recorded.")
                : t("السؤال ده أول حاجة — بيحدد الفحص مطلوب ولا لأ.", "This comes first — it decides whether an inspection is required.")}</p>
            </div>
          </Card>
          <Card className="mt-4" title={t("بيانات العربية", "Car details")}>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <Field label={t("رقم الشاسيه (VIN)", "VIN")} hint={t("مينفعش يتكرر", "Cannot repeat")}>
                <Input value={f.vin} onChange={set("vin")} />
              </Field>
              <Field label={t("رقم الموتور", "Engine no")}>
                <Input value={f.engine_no} onChange={set("engine_no")} />
              </Field>
              <Field label={t("العلامة", "Brand")}>
                <Input list="buy-brand-list" value={f.brand} onChange={set("brand")} placeholder={t("هيونداي، كيا…", "Hyundai, Kia…")} />
                <datalist id="buy-brand-list">{(brands.data?.values ?? []).map((b) => <option key={b} value={b} />)}</datalist>
              </Field>
              <Field label={t("الموديل", "Model")}><Input value={f.model} onChange={set("model")} /></Field>
              <Field label={t("الفئة", "Trim")}><Input value={f.trim} onChange={set("trim")} /></Field>
              <Field label={t("سنة الصنع", "Year")}><Input inputMode="numeric" value={f.model_year} onChange={set("model_year")} /></Field>
              <Field label={t("اللون", "Colour")}><Input value={f.color} onChange={set("color")} /></Field>
              {/* الجديدة مالهاش لوحة — الخانة مش موجودة أصلاً، مش فاضية */}
              {f.car_kind !== "new" && <Field label={t("اللوحة", "Plate")}><Input value={f.plate_no} onChange={set("plate_no")} /></Field>}
              <Field label={t("العداد (كم)", "Odometer")}><Input inputMode="numeric" value={f.odometer_km} onChange={set("odometer_km")} /></Field>
              {/* قرار سلطان: الوقود بنزين/ديزل بس، والفتيس أوتوماتيك/مانيوال بس — مفيش خيار تالت ولا كتابة حرة.
                  لو العربية القديمة متسجلة بقيمة تانية، بتظهر في القايمة كقيمة قديمة مقفولة عشان تفضل مقروة. */}
              <Field label={t("الوقود", "Fuel")}>
                <Select data-fuel value={f.fuel} onChange={(e) => setF({ ...f, fuel: e.target.value })}>
                  <option value="">—</option>
                  <option value="بنزين">بنزين</option>
                  <option value="ديزل">ديزل</option>
                  {f.fuel && f.fuel !== "بنزين" && f.fuel !== "ديزل" && <option value={f.fuel}>{f.fuel} (قديم)</option>}
                </Select>
              </Field>
              <Field label={t("الفتيس", "Gearbox")}>
                <Select data-gearbox value={f.gearbox} onChange={(e) => setF({ ...f, gearbox: e.target.value })}>
                  <option value="">—</option>
                  <option value="أوتوماتيك">أوتوماتيك</option>
                  <option value="مانيوال">مانيوال</option>
                  {f.gearbox && f.gearbox !== "أوتوماتيك" && f.gearbox !== "مانيوال" && <option value={f.gearbox}>{f.gearbox} (قديم)</option>}
                </Select>
              </Field>
              <Field label={t("سعة الموتور (cc)", "Engine cc")}><Input inputMode="numeric" value={f.engine_cc} onChange={set("engine_cc")} /></Field>
              <Field label={t("الفرع", "Branch")}><Input value={f.branch} onChange={set("branch")} /></Field>
              <Field label={t("تاريخ الشراء", "Purchase date")}>
                <DateInput value={f.purchase_date} onChange={(x) => setF({ ...f, purchase_date: x })} />
              </Field>
              <Field label={t("ملاحظات", "Notes")}><Input value={f.notes} onChange={set("notes")} /></Field>
            </div>
          </Card>
          <Card className="mt-4" title={t("حالة العربية في المخزن", "Car status")}>
            <div className="flex flex-wrap gap-2">
              {[["under_purchase", "تحت الشراء", "Under purchase"], ["received", "استلمناها", "Received"],
                ["inspection", "تحت الفحص", "In inspection"], ["workshop", "تحت الصيانة", "In workshop"],
                ["available", "جاهزة للبيع", "Ready to sell"], ["reserved", "محجوزة", "Reserved"]].map(([v, ar, en]) => (
                <button key={v} onClick={() => setF({ ...f, status: v })}
                  className={cx("rounded-full border px-3 py-1.5 text-xs font-bold",
                    f.status === v ? "border-accent bg-accent text-accentink" : "border-line text-mute hover:bg-panel2")}>
                  {t(ar, en)}</button>))}
            </div>
            <p className="mt-2 text-xs text-mute">{t("الافتراضي «جاهزة للبيع» — العربية اللي بتتسجل هنا داخلة المعرض. غيّرها لو لسه تحت الفحص أو الصيانة.", "Defaults to ready to sell — a car registered here is in the showroom. Change it if it is still being inspected or repaired.")}</p>
          </Card>
        </>}

        {step === 2 && <Card title={t("مين باع العربية", "Who sold the car")}>
          <div className="mb-3 flex flex-wrap gap-2">
            {[["owner", "مالك (فرد)", "Owner"], ["dealer", "تاجر عربيات", "Dealer"],
              ["broker", "سمسار", "Broker"], ["company", "معرض / شركة", "Company"]].map(([v, ar, en]) => (
              <button key={v} onClick={() => setF({ ...f, seller_kind: v })}
                className={cx("rounded-full border px-3 py-1.5 text-xs font-bold",
                  f.seller_kind === v ? "border-accent bg-accent text-accentink" : "border-line text-mute hover:bg-panel2")}>
                {t(ar, en)}</button>))}
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <Field label={t("الاسم", "Name")}><Input value={f.seller_name} onChange={set("seller_name")} /></Field>
            <Field label={t("الموبايل", "Phone")}><Input inputMode="tel" value={f.seller_phone} onChange={set("seller_phone")} /></Field>
            <Field label={t("الرقم القومي", "National ID")} hint={t("اختياري", "Optional")}><Input value={f.seller_national_id} onChange={set("seller_national_id")} /></Field>
            <Field label={t("العنوان", "Address")}><Input value={f.seller_address} onChange={set("seller_address")} /></Field>
            <Field label={t("السمسار (لو فيه)", "Broker (if any)")}><Input value={f.broker_name} onChange={set("broker_name")} /></Field>
            <Field label={t("مصدر العربية", "Source")}><Input value={f.seller_source} onChange={set("seller_source")} placeholder={t("عميل قديم، مزاد…", "Old customer, auction…")} /></Field>
          </div>
          <p className="mt-3 text-xs text-mute">{t("لو البائع تاجر أو سمسار: بياناته بتتحفظ على ملف العربية، وعمولته بتتسجل من ملف السماسرة لما تتدفع.",
            "For a dealer or broker the details stay on the car file, and the commission is recorded from the brokers file when paid.")}</p>
        </Card>}

        {step === 3 && <>
          <Card title={t("الأرقام", "The numbers")}>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Field label={t("سعر الشراء", "Purchase price")} hint={t("بيدخل التكلفة الحقيقية والقيد", "Goes into the real cost and the books")}>
                <Input inputMode="decimal" value={f.purchase_price} onChange={set("purchase_price")} /></Field>
              <Field label={t("سعر البيع من", "Asking from")}>
                <NumInput value={f.asking_price} onChange={(v) => set("asking_price")({ target: { value: v } } as never)} /></Field>
              <Field label={t("سعر البيع إلى", "Asking to")} hint={t("اختياري — لو سبتها فاضي يبقى سعر واحد", "Optional — leave empty for one price")}>
                <NumInput value={f.asking_price_max} onChange={(v) => set("asking_price_max")({ target: { value: v } } as never)} /></Field>
              <Field label={t("تاريخ الشراء", "Purchase date")}>
                <DateInput value={f.purchase_date} onChange={(x) => setF({ ...f, purchase_date: x })} /></Field>
              <Field label={t("الرخصة تنتهي", "Licence expiry")}>
                <DateInput value={f.licence_due} onChange={(x) => setF({ ...f, licence_due: x })} /></Field>
            </div>
          </Card>
          <Card className="mt-4" title={t("طريقة الدفع — تقدر تقسّمها على أكتر من طريقة", "Payment — split it across methods")}>
            <div className="grid gap-2" data-buy-splits>
              {splitRows.map((r, i) => (
                <div key={i} className="grid gap-2 sm:grid-cols-3" data-buy-split={i}>
                  <Field label={t("الطريقة", "Method")}>
                    <select value={r.method} data-buy-method={i}
                      onChange={(e) => {
                        const v = e.target.value;
                        // اختيار طريقة بيملا الباقي لوحده — نفس سلوك شاشة البيع
                        const others = splitRows.reduce((sum, x, j) => (j === i ? sum : sum + numOf(x.amount)), 0);
                        const rest = Math.max(0, Math.round((priceNow - others) * 100) / 100);
                        setF({ ...f, pay_method: v === "credit" ? "credit" : "split",
                          splits: splitRows.map((x, j) => (j === i ? { ...x, method: v, amount: String(rest) } : x)) });
                      }}
                      className="w-full rounded-xl border border-line bg-field px-3 py-2.5 text-sm font-bold">
                      <option value="" disabled>{t("اختار طريقة الدفع", "Choose the payment method")}</option>
                      {PAY_OPTIONS.map(([v, ar, en]) => (
                        <option key={v} value={v} disabled={v === "credit" && !hasSupplier}>
                          {v === "credit" && !hasSupplier ? t("آجل على حساب المورد (لمورد مسجل فقط)", "On supplier account (registered supplier only)") : t(ar, en)}
                        </option>))}
                    </select>
                  </Field>
                  <Field label={t("المبلغ", "Amount")}>
                    <Input inputMode="decimal" value={r.amount} data-buy-amount={i}
                      onChange={(e) => {
                        const val = e.target.value.replace(/[^\d.]/g, "");
                        // تقسيم الدفع التلقائي: اللي بيكتبه في طريقة، الباقي من سعر الشراء بيتحط في التانية
                        const rows = splitRows.map((x, j) => (j === i ? { ...x, amount: val } : x));
                        if (rows.length === 2) {
                          const typed = numOf(val);
                          const rest = Math.max(0, Math.round((priceNow - typed) * 100) / 100);
                          const other = i === 0 ? 1 : 0;
                          rows[other] = { ...rows[other], amount: typed > priceNow ? "" : String(rest) };
                        }
                        setF({ ...f, splits: rows });
                      }} />
                  </Field>
                  <div className="flex items-end justify-end gap-2">
                    <Btn kind="ghost" size="sm" disabled={splitRows.length === 1}
                      onClick={() => setF({ ...f, splits: splitRows.filter((_, j) => j !== i) })}>{t("حذف", "Remove")}</Btn>
                  </div>
                </div>))}
            </div>
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
              <Btn kind="soft" size="sm" data-buy-add
                onClick={() => setF({ ...f, splits: [...splitRows, { method: "cash", amount: "" }] })}>
                + {t("طريقة دفع تانية", "Another method")}</Btn>
              <div className="text-xs font-bold">
                <span className="text-mute">{t("المدفوع", "Paid")}: </span><span className="num">{money(splitTotal)}</span>
                <span className="mx-2 text-mute">·</span>
                <span className="text-mute">{t("الباقي", "Remaining")}: </span>
                <span className={cx("num", splitRest > 0.005 ? "text-bad" : "text-accent")} data-buy-rest>{money(Math.max(splitRest, 0))}</span>
              </div>
            </div>
            {splitOver > 0.005 && <p className="mt-2 rounded-lg bg-bad/10 px-2 py-1 text-xs font-bold text-bad" data-buy-over>
              {payErr && <div data-buy-pay-error className="mt-2 rounded-xl border border-bad/40 bg-bad/10 px-3 py-2 text-[12px] font-bold text-bad">{payErr}</div>}
              {t(`المدفوع أكبر من سعر الشراء بـ ${money(splitOver)} — قلّل المبلغ، مجموع الدفعات ما ينفعش يزيد عن ${money(priceNow)}.`,
                 `Paid exceeds the purchase price by ${money(splitOver)} — reduce it; the split cannot exceed ${money(priceNow)}.`)}</p>}
            {splitRest > 0.005 && <p className="mt-2 rounded-lg bg-bad/10 px-2 py-1 text-xs font-bold text-bad" data-buy-short>
              {t(`المدفوع أقل من سعر الشراء بـ ${money(splitRest)} — كمّل المبلغ أو حط الجزء الباقي على «آجل على حساب المورد».`,
                 `Paid is ${money(splitRest)} short of the purchase price - complete it or put the rest on the supplier's account.`)}</p>}
            {cashAfter !== null && cashAfter < -0.005 && <p className="mt-2 rounded-lg border border-bad/40 bg-bad/10 px-2 py-1 text-xs font-bold text-bad" data-buy-treasury-warn>
              {t(`الخزينة هتبقى بالسالب: رصيدها الآن ${money(cashBal ?? 0)}، والنازل منها ${money(cashOut)}، يعني هتبقى ${money(cashAfter)}. قلّل الكاش أو حوّل جزء لآجل على حساب المورد.`,
                 `The treasury will go negative: it is ${money(cashBal ?? 0)} now, ${money(cashOut)} is going out, so it ends at ${money(cashAfter)}. Reduce the cash or move part to the supplier's account.`)}</p>}
            {creditNeedsSupplier && <p className="mt-2 rounded-lg bg-warn/10 px-2 py-1 text-xs font-bold text-warn" data-buy-credit-needs-supplier>
              {CREDIT_MSG}</p>}
            <p className="mt-3 text-xs text-mute">{t("القيد: مدين 1300 المخزون / دائن كل طريقة بمبلغها (الخزينة أو المحفظة أو البنك)، والباقي على حساب المورد لو اخترت الآجل.",
              "Entry: debit 1300 inventory / credit each method with its own amount (treasury, wallet or bank), and the rest on the supplier if you chose credit.")}</p>
          </Card>
        </>}

        {step === 4 && f.car_kind !== "new" && <Card title={t("بنود الفحص", "Inspection checklist")}
          action={<Badge kind="warn">{f.car_kind === "new"
            ? t("مش مطلوب للجديدة", "Not required for a new car")
            : t("اختياري هنا — إجباري قبل البيع", "Optional here, required before selling")}</Badge>}>
          <div className="grid gap-2 sm:grid-cols-2">
            {ITEMS.map((it) => (
              <div key={it.k} className="flex items-center justify-between gap-2 rounded-xl border border-line bg-panel2 px-3 py-2">
                <span className="text-sm font-bold">{t(it.ar, it.en)}</span>
                <span className="flex gap-1">
                  {Object.entries(STATE_LABEL).map(([v, s]) => (
                    <button key={v} onClick={() => setInsp({ ...insp, [it.k]: v })}
                      className={cx("rounded-full px-2.5 py-1 text-[11px] font-bold",
                        insp[it.k] === v ? (v === "ok" ? "bg-accent text-white" : v === "warn" ? "bg-warn text-white" : "bg-bad text-white")
                          : "bg-panel text-mute hover:text-ink")}>
                      {t(s.ar, s.en)}</button>))}
                </span>
              </div>))}
          </div>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <Field label={t("تقييم عام من 10", "Overall score out of 10")}>
              <Input inputMode="numeric" value={score} onChange={(e) => setScore(e.target.value)} /></Field>
            <div className="text-xs text-mute">{t("أي عيب بتختاره بيتسجل على ملف العربية، ويظهر لعميل البيع.",
              "Each fault you pick stays on the car file and shows to the buyer.")}</div>
          </div>
        </Card>}

        {step === 5 && <Card title={t("الورق", "Papers")}>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {[["licence", "رخصة العربية", "Licence", "expires_on"], ["tawkeel", "توكيل بيع", "Sale power of attorney", "issued_on"],
              ["inspection", "فحص فني", "Technical inspection", "expires_on"], ["insurance", "تأمين", "Insurance", "expires_on"]].map(([kind, ar, en, field]) => (
              <div key={kind} className="rounded-xl border border-line bg-panel2 p-3">
                <div className="mb-2 text-sm font-bold">{t(ar, en)}</div>
                <Input placeholder={t("رقم المستند", "Document no")} value={docs[kind]?.number ?? ""}
                  onChange={(e) => setDocs({ ...docs, [kind]: { ...(docs[kind] ?? { kind, number: "", issued_on: "", expires_on: "" }), number: e.target.value } })} />
                <div className="mt-2">
                  {field === "issued_on"
                    ? <DateInput value={docs[kind]?.issued_on ?? ""} onChange={(v) => setDocs({ ...docs, [kind]: { ...(docs[kind] ?? { kind, number: "", issued_on: "", expires_on: "" }), issued_on: v } })} />
                    : <DateInput value={docs[kind]?.expires_on ?? ""} onChange={(v) => setDocs({ ...docs, [kind]: { ...(docs[kind] ?? { kind, number: "", issued_on: "", expires_on: "" }), expires_on: v } })} />}
                </div>
                <div className="mt-1 text-[11px] text-mute">{field === "issued_on" ? t("تاريخ التوكيل", "Issued on") : t("تاريخ الانتهاء", "Expires on")}</div>
              </div>))}
          </div>
          <p className="mt-3 text-xs text-mute">{t("المستند الناقص أو المنتهي مش بيمنع الشراء، بس بيمنع البيع وبيظهر في «مستندات ناقصة».",
            "A missing or expired document does not block buying, but it blocks selling and shows in missing documents.")}</p>
        </Card>}

        {step === 6 && <Card title={t("المصاريف والرسوم", "Expenses and fees")}
          action={<Btn kind="soft" size="sm" onClick={() => setExps([...exps, { kind: "", amount: "", capitalised: true, paid_from: "1000" }])}>+ {t("بند", "Line")}</Btn>}>
          {exps.length === 0 && <div className="rounded-xl border border-dashed border-line p-6 text-center text-sm text-mute">
            {t("مفيش مصاريف — دوس «+ بند» لو صرفت على العربية حاجة.", "No expenses yet — add a line if you spent on the car.")}</div>}
          <div className="space-y-2">
            {exps.map((e, i) => (
              <div key={i} className="grid gap-2 rounded-xl border border-line bg-panel2 p-2 sm:grid-cols-4">
                <Input placeholder={t("نوع المصروف (سمكرة، ترخيص…)", "Kind (bodywork, licence…)")} value={e.kind}
                  onChange={(ev) => setExps(exps.map((x, j) => j === i ? { ...x, kind: ev.target.value } : x))} />
                <Input inputMode="decimal" placeholder={t("المبلغ", "Amount")} value={e.amount}
                  onChange={(ev) => setExps(exps.map((x, j) => j === i ? { ...x, amount: ev.target.value } : x))} />
                <button onClick={() => setExps(exps.map((x, j) => j === i ? { ...x, capitalised: !x.capitalised } : x))}
                  className={cx("rounded-xl border px-2 py-2 text-xs font-bold", e.capitalised ? "border-accent/50 bg-accent/15 text-accent" : "border-line text-mute")}>
                  {e.capitalised ? t("مرسمل على العربية", "Capitalised on the car") : t("مصروف تشغيل", "Running expense")}
                </button>
                <Btn kind="danger" size="sm" onClick={() => setExps(exps.filter((_, j) => j !== i))}>×</Btn>
              </div>))}
          </div>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line bg-panel2 px-3 py-2 text-sm font-bold">
            <span>{t("مرسمل", "Capitalised")}: <span className="num text-accent">{money(capTotal)}</span></span>
            <span>{t("تشغيل", "Running")}: <span className="num text-warn">{money(runTotal)}</span></span>
          </div>
        </Card>}

        {step === 7 && <>
          <div className="grid gap-3 lg:grid-cols-2">
            <Card title={t("العربية", "The car")}>
              <div className="space-y-1 text-sm">
                <Row k={t("العربية", "Car")} v={`${f.brand} ${f.model} ${f.model_year}`.trim()} />
                <Row k={t("الشاسيه", "VIN")} v={f.vin || "—"} />
                {f.car_kind !== "new" && <Row k={t("اللوحة", "Plate")} v={f.plate_no || "—"} />}
                <Row k={t("البائع", "Seller")} v={[f.seller_name, f.seller_phone].filter(Boolean).join(" — ") || "—"} />
                <Row k={t("السمسار", "Broker")} v={f.broker_name || "—"} />
                {f.car_kind !== "new" && <Row k={t("الفحص", "Inspection")} v={score ? `${score}/10` : (Object.keys(insp).length ? t("متسجل", "recorded") : t("مش متسجل", "not recorded"))} />}
              </div>
            </Card>
            <Card title={t("التكلفة", "Cost")}>
              <div className="space-y-1 text-sm">
                <Row k={t("سعر الشراء", "Purchase price")} v={money(numOf(f.purchase_price))} />
                <Row k={t("مصاريف مرسملة", "Capitalised")} v={money(capTotal)} />
                <Row k={t("التكلفة الحقيقية", "Real cost")} v={money(realCost)} strong />
                <Row k={t("سعر البيع المطلوب", "Asking price")} v={money(numOf(f.asking_price))} />
                <Row k={t("الربح المتوقع", "Expected profit")} v={money(profit)} strong />
                <Row k={t("الدفع", "Payment")} v={t({ cash: "كاش من الخزينة", bank: "تحويل بنكي", credit: "آجل على حساب المورد", split: "دفعة + الباقي" }[f.pay_method] ?? "", f.pay_method)} />
                {restOnCredit > 0.005 && (
                  <p className="mt-2 rounded-lg bg-warn/10 px-2 py-1 text-xs font-bold text-warn" data-buy-rest-credit>
                    {t(`الباقي ${money(restOnCredit)} هيتسجل آجل على حساب المورد — مش هيتخصم من الخزينة.`,
                       `The remaining ${money(restOnCredit)} goes on the supplier's account — it is not taken from the treasury.`)}
                  </p>
                )}
              </div>
            </Card>
          </div>
          <Card className="mt-3" title={t("اللي هيحصل لما تدوس تأكيد", "What happens on confirm")}>
            <ol className="space-y-1 text-sm">
              <li>{t("1 · العربية تدخل المخزن بحالتها، وملفها يتفتح بالبائع والفحص والورق.", "1 · The car enters stock with its status; its file carries seller, inspection and papers.")}</li>
              <li>{t(`2 · قيد الشراء: مدين 1300 المخزون / ${entryCreditAr}.`, `2 · Purchase entry: debit 1300 inventory / ${entryCreditEn}.`)}</li>
              <li>{t(`3 · المصاريف المرسملة ${money(capTotal)} بتتضاف على تكلفة العربية بقيدها.`, `3 · Capitalised expenses ${money(capTotal)} go into the car's cost with their own entry.`)}</li>
              <li>{t(`4 · المصاريف التشغيلية ${money(runTotal)} بتروح قائمة الدخل مش تكلفة المخزون.`, `4 · Running expenses ${money(runTotal)} go to the P&L, not the car's cost.`)}</li>
            </ol>
          </Card>
        </>}

        {step === 7 && saveBlock && <p className="mt-3 rounded-lg border border-bad/40 bg-bad/10 px-3 py-2 text-sm font-bold text-bad" data-buy-save-block>
          {t("التسجيل مقفول: ", "Registration is blocked: ")}{saveBlock}</p>}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs text-mute">{t(`خطوة ${stepNo} من ${steps.length} · المسودة بتتحفظ على الجهاز`, `Step ${stepNo} of ${steps.length} · draft saved on this device`)}</span>
          <span className="flex gap-2">
            {step !== steps[0].n && <Btn kind="ghost" onClick={() => go(prevOf(step))}>→ {t("رجوع", "Back")}</Btn>}
            {step !== steps[steps.length - 1].n && <Btn onClick={() => go(nextOf(step))} data-buy-next>{t("التالي", "Next")}: {(() => { const nx = steps.find((s2) => s2.n === nextOf(step)); return nx ? t(nx.ar, nx.en) : ""; })()} ←</Btn>}
            {step === 7 && <Btn onClick={save} kind={saveBlock ? "ghost" : "primary"}
              title={saveBlock || undefined}
              disabled={busy || !!saveBlock} data-buy-save>
              {busy ? "..." : saveBlock ? t("التسجيل مقفول — فيه حاجة ناقصة", "Registration is blocked - something is missing")
                : t("تأكيد وتسجيل العربية", "Confirm and register the car")}</Btn>}
          </span>
        </div>

        {step === 1 && last.length > 0 && <Card className="mt-4" title={t("آخر عربيات اتشرت", "Recently bought")}>
          <div className="space-y-1">
            {last.map((c) => (
              <Link key={c.product_id} href={`/cars/${c.product_id}`}
                className="flex items-center justify-between rounded-lg border border-line bg-panel2 px-3 py-1.5 text-[12.5px] font-bold hover:border-accent">
                <span>{c.name} <span className="num text-[11px] text-mute">{c.code}</span></span>
                <span className={cx("num", "text-ink")}>{money(c.purchase_price)} {t("ج.م", "EGP")}</span>
              </Link>))}
          </div>
          <div className="mt-2 text-[11px] font-bold text-mute">{num(last.length)} {t("من", "of")} {num((recent.data?.vehicles ?? []).length)}</div>
        </Card>}
        <Modal open={!!leaveTo} onClose={() => setLeaveTo(null)} title={t("في بيانات مش متحفظة", "Unsaved data")}>
          <div className="space-y-4" data-buy-leave-warn>
            <div className="text-base font-black text-ink">{t("في بيانات مش متحفظة — متأكد إنك عايز تقفل الصفحة؟", "There is unsaved data — are you sure you want to leave?")}</div>
            <div className="text-sm text-mute">{t("لو خرجت دلوقتي اللي كتبته هيتشال من الشاشة ومش هيتسجل.", "If you leave now what you entered is cleared and nothing is saved.")}</div>
            <div className="flex gap-2">
              <button type="button" data-buy-leave-yes onClick={leaveNow} className="flex-1 rounded-xl border-2 border-line bg-panel px-3 py-2.5 text-sm font-black text-ink hover:bg-panel2">{t("نعم", "Yes")}</button>
              <button type="button" data-buy-leave-no autoFocus onClick={() => setLeaveTo(null)} className="flex-1 rounded-xl bg-accent px-3 py-2.5 text-sm font-black text-white shadow">{t("لا", "No")}</button>
            </div>
          </div>
        </Modal>
      </Page>
    </div>
  );
}

function Row({ k, v, strong }: { k: string; v: string; strong?: boolean }) {
  return <div className="flex items-center justify-between border-b border-dashed border-line py-1 last:border-0">
    <span className="text-mute">{k}</span><span className={cx("num", strong && "text-accent font-extrabold")}>{v}</span></div>;
}
