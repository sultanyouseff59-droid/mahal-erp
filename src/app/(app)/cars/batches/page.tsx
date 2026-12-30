"use client";
// استلام دفعة عربيات: عشرين عربية في شاشة واحدة بدل عشرين تسجيل.
// قرارات سلطان (٢٦ ديسمبر): نوع واحد للدفعة، اللوحة للمستعملة بس (ومالهاش وجود في الجديدة)،
// الشاسيه والموتور اختياريين والمكرر بيتمنع لو مكتوب، وسعر الوحدة لو مكتوب والباقي بالتساوي.
// الحساب اللي بيتعرض هنا هو نفسه اللي الباك إند بيحسبه — نفس القسمة ونفس ترحيل الكسر.
import { useEffect, useMemo, useRef, useState } from "react";
import { useUndoState } from "@/lib/undo";
import { useRouter } from "next/navigation";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { moneyInt } from "@/lib/format";
import { Btn, Card, Field, Input, Modal, NumInput, Page, Select, useAsync } from "@/components/ui";
import { setLeaveGuard, beginLeave } from "@/lib/leaveGuard";

type Row = {
  brand: string; model: string; trim: string; model_year: string; color: string;
  plate_no: string; chassis_no: string; engine_no: string; unit_price: string; asking_price: string; asking_price_max: string;
};
const EMPTY: Row = { brand: "", model: "", trim: "", model_year: "", color: "", plate_no: "", chassis_no: "", engine_no: "", unit_price: "", asking_price: "", asking_price_max: "" };
const blank = (n = 3): Row[] => Array.from({ length: n }, () => ({ ...EMPTY }));

/** الصف اللي فيه عربية فعلًا. الصف الفاضي مش عربية ومش بياخد نصيب من التكلفة. */
const hasCar = (r: Row) => !!(r.brand.trim() || r.model.trim() || r.chassis_no.trim() || r.plate_no.trim());

/** نفس قسمة الباك إند بالحرف: المكتوب زي ما هو، والباقي بيتقسم على العربيات اللي من غير سعر بس،
 *  والكسر على آخر واحدة فيهم. الصفوف الفاضية بتاخد null عشان الشاشة تعرض «—» مش رقم. */
function allocate(rows: Row[], total: number) {
  const real = rows.map(hasCar);
  const written = rows.map((r, i) => (!real[i] || r.unit_price.trim() === "" ? null : Number(r.unit_price) || 0));
  const sumWritten = written.reduce<number>((a, v) => a + (v ?? 0), 0);
  const free = written.map((v, i) => (v === null && real[i] ? i : -1)).filter((i) => i >= 0);
  const costs: (number | null)[] = written.map((v, i) => (!real[i] ? null : v ?? 0));
  const rest = Math.round((total - sumWritten) * 100) / 100;
  if (free.length) {
    const share = Math.round((rest / free.length) * 100) / 100;
    free.forEach((i) => { costs[i] = share; });
    costs[free[free.length - 1]] = Math.round(((costs[free[free.length - 1]] ?? 0) + (rest - share * free.length)) * 100) / 100;
  }
  return { costs, written, sumWritten, rest, free, real };
}

/* عمود واحد مشترك بين سطر العنوان وسطر الخانة: نفس الحشو ونفس الحد بالظبط، فكل عنوان
   بيقعد فوق الصناديق اللي تحته. قبل كده كان في فرق حشو وحدود بين الاتنين، والعنوان كان بيبان
   مزيّح عن عموده (شكوى سلطان: «الاعمدة مش مظبوطة»). */
const TH_CLS = "border-s border-line/50 px-1.5 py-2 text-center align-bottom first:border-s-0";
const TD_CLS = "border-s border-line/50 px-1.5 py-1 align-middle text-center first:border-s-0";

export default function BatchIntakePage() {
  const { t, can, toast, err } = useApp();
  const router = useRouter();
  const [kind, setKind] = useState<"used" | "new">("used");
  // المورد اختيار من المسجلين بس — الآجل بيتحسب على حسابه، فاسم مكتوب بإيد مش حساب.
  const [supplier, setSupplier] = useState("");
  const [supplierId, setSupplierId] = useState("");
  const sups = useAsync<any[]>(() => api("suppliers"), []);
  const [supOpen, setSupOpen] = useState(false);
  const [supForm, setSupForm] = useState({ name: "", phone: "" });
  const [supBusy, setSupBusy] = useState(false);
  const [receivedOn, setReceivedOn] = useState(new Date().toISOString().slice(0, 10));
  const [total, setTotal] = useState("");
  const [note, setNote] = useState("");
  // Ctrl+Z يرجّع آخر تعديل في سطور الدفعة، Ctrl+Y يرجّعه (قبل الحفظ بس)
  const undoRows = useUndoState<Row[]>(blank());
  const rows = undoRows.value; const setRows = undoRows.set;
  const [saving, setSaving] = useState(false);
  const [done, setDone] = useState<{ number: string; cars: number; po?: string | null; total?: number } | null>(null);
  const [pasteOpen, setPasteOpen] = useState(false);
  const [pasteText, setPasteText] = useState("");
  const [pasteErrors, setPasteErrors] = useState<string[]>([]);
  const [leaveTo, setLeaveTo] = useState<string | null>(null);
  const skipGuard = useRef(false);
  const leaving = useRef(false);
  const pendingProceed = useRef<(() => void) | null>(null);
  const pendingEl = useRef<HTMLElement | null>(null);

  const totalNum = Number(total) || 0;
  const { costs, written, sumWritten, rest } = useMemo(() => allocate(rows, totalNum), [rows, totalNum]);
  const used = kind === "used";

  // التكرار جوّه الدفعة: شاسيه أو موتور مكتوب مرتين
  const dupRows = useMemo(() => {
    const seen = new Map<string, number>();
    const bad = new Set<number>();
    rows.forEach((r, i) => {
      [r.chassis_no, r.engine_no].forEach((v) => {
        const k = (v || "").trim().toUpperCase();
        if (!k) return;
        if (seen.has(k)) { bad.add(i); bad.add(seen.get(k)!); } else seen.set(k, i);
      });
    });
    return bad;
  }, [rows]);

  const missingPlate = rows.map((r, i) => (used && !r.plate_no.trim() && (r.brand.trim() || r.model.trim()) ? i : -1)).filter((i) => i >= 0);
  const filled = rows.filter((r) => r.brand.trim() || r.model.trim());
  const canSave = filled.length > 0 && totalNum > 0 && sumWritten <= totalNum && dupRows.size === 0 && missingPlate.length === 0 && pasteErrors.length === 0;

  const set = (i: number, k: keyof Row, v: string) => setRows((cur) => cur.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
  const addRow = () => setRows((cur) => [...cur, { ...EMPTY }]);

  /** لصق من Excel أو ملف CSV: نفس الأعمدة بالترتيب — ماركة، موديل، سنة، لون، لوحة، شاسيه، موتور، سعر الوحدة.
   *  كل صف بيتفحص لوحده، والخطأ بيتقال بالصف والسبب قبل ما أي حاجة تتحفظ. */
  function applyPaste(text: string, fromFile = false) {
    const raw = text.replace(/\r/g, "").trim();
    if (!raw) { setPasteErrors([t("مفيش بيانات — الصق الصفوف الأول", "Nothing to import")]); return; }
    const lines = raw.split("\n").filter((l) => l.trim() !== "");
    const delim = lines[0].includes("\t") ? "\t" : ",";
    const split = (l: string) => (delim === "," ? l.split(/,(?=(?:[^"]*"[^"]*")*[^"]*$)/) : l.split("\t"))
      .map((c) => c.replace(/^"|"$/g, "").trim());
    const head = split(lines[0]).map((c) => c.toLowerCase());
    const looksHeader = head.some((c) => /brand|ماركة|موديل|model/.test(c));
    const body = looksHeader ? lines.slice(1) : lines;
    const parsed: Row[] = []; const errs: string[] = [];
    const seen = new Map<string, number>();
    body.forEach((line, n) => {
      const no = n + 1;
      const c = split(line);
      const [brand = "", model = "", year = "", color = "", plate = "", chassis = "", engine = "", price = ""] = c;
      if (!brand && !model) { errs.push(t(`الصف ${no}: ماركة وموديل ناقصين`, `Row ${no}: brand and model missing`)); return; }
      if (used && !plate) errs.push(t(`الصف ${no}: اللوحة مطلوبة في الدفعة المستعملة`, `Row ${no}: plate is required for a used batch`));
      if (price && Number.isNaN(Number(price.replace(/,/g, "")))) errs.push(t(`الصف ${no}: سعر الوحدة مش رقم`, `Row ${no}: unit price is not a number`));
      const key = chassis.trim().toUpperCase();
      if (key) {
        if (seen.has(key)) errs.push(t(`الصف ${no}: شاسيه مكرر مع الصف ${seen.get(key)}`, `Row ${no}: chassis repeats row ${seen.get(key)}`));
        else seen.set(key, no);
      }
      parsed.push({ brand, model, trim: "", model_year: year, color, plate_no: plate, chassis_no: chassis,
        engine_no: engine, unit_price: price.replace(/,/g, "") } as Row);
    });
    setRows(parsed.length ? parsed : blank());
    setPasteErrors(errs);
    if (!errs.length) { setPasteOpen(false); setPasteText(""); toast(t(`${parsed.length} صف اتقرأوا — راجعهم قبل الحفظ`, `${parsed.length} rows read — review before saving`), "ok"); }
    else toast(t(`${errs.length} صف فيهم مشكلة — شوف الأخطاء تحت`, `${errs.length} rows have problems`), "bad");
    if (fromFile) setPasteOpen(true);
  }

  async function addSupplier() {
    const name = supForm.name.trim();
    if (name.length < 2) return;
    setSupBusy(true);
    try {
      const created = await api<{ id: number; name: string }>("suppliers", { method: "POST",
        body: { name, phone: supForm.phone.trim() || null } });
      await sups.reload();
      setSupplierId(String(created.id)); setSupplier(created.name); setSupOpen(false); setSupForm({ name: "", phone: "" });
    } catch (e) { err(new Error(friendly(e))); } finally { setSupBusy(false); }
  }

  async function save() {
    setSaving(true);
    try {
      const body = {
        kind, supplier_id: supplierId ? Number(supplierId) : null, received_on: receivedOn, total_cost: totalNum,
        note: note.trim() || null,
        rows: filled.map((r) => ({
          brand: r.brand.trim(), model: r.model.trim(), trim: r.trim.trim() || null,
          model_year: r.model_year.trim() ? Number(r.model_year) : null, color: r.color.trim() || null,
          plate_no: used ? r.plate_no.trim() : null,
          chassis_no: r.chassis_no.trim() || null, engine_no: r.engine_no.trim() || null,
          unit_price: r.unit_price.trim() === "" ? null : Number(r.unit_price),
          asking_price: r.asking_price.trim() === "" ? null : Number(r.asking_price),
          asking_price_max: r.asking_price_max.trim() === "" ? null : Number(r.asking_price_max),
        })),
      };
      const out = await api<{ number: string; cars_count: number; purchase_order?: { number: string } | null }>("cars/batches", { method: "POST", body });
      setDone({ number: out.number, cars: out.cars_count, po: out.purchase_order?.number ?? null, total: totalNum });
      toast(t(`اتسجلت الدفعة ${out.number} — ${out.cars_count} عربية`, `Batch ${out.number} saved — ${out.cars_count} cars`), "ok");
      // الشاشة بترجع نضيفة: صف فاضي واحد وإجمالي صفر، والملخص بيفضل فوق
      setRows(blank(1));
      setTotal("");
      setSupplier("");
      setNote("");
      setPasteText("");
      setPasteErrors([]);
    } catch (e) { err(e); } finally { setSaving(false); }
  }

  /* الدفعة فيها صفوف مش متحفظة: مفيش خروج من غير سؤال. نفس باب المشتريات: لينك جوّه الصفحة،
     تاب الشل، سهم الرجوع، وقفل النافذة — كلهم بيسألوا نفس السؤال. */
  const hasWork = filled.length > 0 || pasteText.trim() !== "" || total.trim() !== "";
  useEffect(() => {
    if (!hasWork) return;
    const before = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ""; };
    const SEL = 'a[href], [aria-label="close-tab"], [aria-label="back"]';
    const click = (e: MouseEvent) => {
      if (skipGuard.current || leaving.current || e.defaultPrevented || e.button !== 0) return;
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
  }, [hasWork]);

  function clearAll() {
    setRows(blank()); setTotal(""); setSupplier(""); setNote(""); setPasteText(""); setPasteErrors([]); setDone(null);
  }
  function leaveNow() {
    beginLeave(skipGuard, leaving);
    const to = leaveTo; const el = pendingEl.current;
    setLeaveTo(null); pendingEl.current = null;
    clearAll();
    if (to === "clear") return;                       // «إلغاء» جوه الصفحة: نمسح ونقف مكانا
    if (to === "__back__") { router.back(); return; }
    if (pendingProceed.current) { const go = pendingProceed.current; pendingProceed.current = null; go(); return; }
    if (el) { el.click(); return; }
    if (to && to !== "el") router.push(to);
  }

  return (
    <Page title={t("استلام دفعة عربيات", "Vehicle batch intake")}
      sub={t("دفعة واحدة بنوع واحد. كل عربية بتتحول لكارت في المعرض بحالة «متاحة»، والدفعة كلها بتتسجل في أمر شراء واحد.",
        "One kind per batch. Every car becomes an available car card, and the whole batch lands in one purchase order.")}
      action={<div className="flex gap-2">
        <Btn kind="ghost" size="sm" onClick={() => router.push("/cars")}>{t("قائمة السيارات", "Cars list")}</Btn>
        {hasWork && <Btn kind="ghost" size="sm" data-batch-cancel onClick={() => setLeaveTo("clear")}>{t("إلغاء", "Cancel")}</Btn>}
        <Btn kind="accent" size="sm" disabled={!canSave || saving} onClick={save}>
          {saving ? t("بيتحفظ…", "Saving…") : t("حفظ الدفعة", "Save batch")}
        </Btn>
      </div>}>

      {done && (
        <div data-batch-done className="mb-4 rounded-2xl border border-ok/40 bg-ok/10 px-4 py-3 text-sm font-bold text-ink">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div>{t(`اتسجلت الدفعة ${done.number} — ${done.cars} عربية دخلت المعرض بحالة متاحة`, `Batch ${done.number} saved — ${done.cars} cars are now available`)}</div>
              <div className="num mt-0.5 text-xs font-bold text-mute">
                {t("الإجمالي", "Total")}: {moneyInt(done.total ?? 0)}
                {done.po && <> · {t("أمر الشراء", "Purchase order")}: {done.po}</>}
              </div>
            </div>
            <Btn kind="ghost" size="sm" data-batch-again onClick={() => setDone(null)}>{t("دفعة جديدة", "New batch")}</Btn>
          </div>
        </div>
      )}

      <Card className="mb-4">
        {/* سطر واحد بأربع أعمدة متساوية بنفس المسافة، وكل خانة بتاخد عمودها كامل، والعنوان
            على آخر خانته بالظبط. قبل كده كانت العروض مختلفة والعنوان بيبان مزحوز. */}
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <div className="min-w-0">
            <span className="mb-1 block px-3 text-xs font-semibold text-mute">{t("نوع الدفعة", "Batch kind")}</span>
            <div className="flex w-full gap-1 rounded-xl border border-line bg-bg p-1">
              {(["used", "new"] as const).map((k) => (
                <button key={k} type="button" data-batch-kind={k} onClick={() => setKind(k)}
                  className={"flex-1 rounded-lg py-1.5 text-sm font-bold transition " + (kind === k ? "bg-accent text-accentink" : "text-mute hover:text-ink")}>
                  {k === "used" ? t("مستعملة", "Used") : t("جديدة", "New")}
                </button>
              ))}
            </div>
          </div>
          <Field label={t("المورد / المعرض", "Supplier / dealer")} className="min-w-0">
            <div className="flex items-stretch gap-1">
              <Select data-batch-supplier value={supplierId}
                onChange={(e) => { const v = e.target.value; setSupplierId(v); setSupplier((sups.data ?? []).find((x) => String(x.id) === v)?.name ?? ""); }}>
                <option value="">{t("اختار المورد", "Pick supplier")}</option>
                {(sups.data ?? []).map((x) => <option key={x.id} value={x.id}>{x.name}{x.phone ? ` — ${x.phone}` : ""}</option>)}
              </Select>
              <Btn type="button" data-batch-supplier-add onClick={() => { setSupForm({ name: "", phone: "" }); setSupOpen(true); }}>+</Btn>
            </div>
          </Field>
          <Field label={t("تاريخ الاستلام", "Received on")} className="min-w-0">
            <Input type="date" value={receivedOn} onChange={(e) => setReceivedOn(e.target.value)} />
          </Field>
          <Field label={t("إجمالي تكلفة الدفعة", "Batch total cost")} className="min-w-0">
            <NumInput data-batch-total value={total} onChange={setTotal} placeholder="0" />
          </Field>
        </div>
        {/* الملخص بلوك لوحده في أول السطر بعرض ثابت، والملاحظات بتاخد باقي السطر لآخره */}
        <div className="mt-4 flex flex-col gap-4 lg:flex-row lg:items-end">
          <div className="w-full shrink-0 rounded-xl border border-line bg-bg px-3 py-2 text-xs font-bold text-mute lg:w-[240px]">
            <div className="num">{t("مكتوب", "Written")}: {moneyInt(sumWritten)}</div>
            <div className="num">{t("الباقي بيتقسم", "Remainder split")}: {moneyInt(rest > 0 ? rest : 0)}</div>
            <div className="num text-accent">{t("الإجمالي", "Total")}: {moneyInt(totalNum)}</div>
          </div>
          <Field label={t("ملاحظات", "Note")} className="min-w-0 flex-1">
            <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder={t("اختياري", "Optional")} />
          </Field>
        </div>
      </Card>

      <Card title={t("عربيات الدفعة", "Batch cars")} action={
        <div className="flex gap-2">
          <span className="num rounded-full border border-line px-2 py-0.5 text-xs font-bold text-mute">{rows.length} {t("صف", "rows")}</span>
          <Btn kind="ghost" size="sm" data-batch-paste onClick={() => setPasteOpen((v) => !v)}>{t("لصق من Excel", "Paste from Excel")}</Btn>
          <label className="cursor-pointer rounded-xl border border-line px-3 py-1.5 text-sm font-bold text-ink hover:bg-panel2">
            {t("استيراد CSV", "Import CSV")}
            <input type="file" accept=".csv,text/csv" data-batch-csv className="hidden"
              onChange={async (e) => {
                const f = e.target.files?.[0]; if (!f) return;
                applyPaste(await f.text(), true); e.currentTarget.value = "";
              }} />
          </label>
          <Btn kind="ghost" size="sm" data-batch-add onClick={addRow}>{t("+ إضافة صف", "+ Add row")}</Btn>
        </div>}>
        {pasteOpen && (
          <div className="mb-3 rounded-xl border border-line bg-bg p-2" data-batch-paste-panel>
            <div className="mb-1 text-xs font-bold text-mute">
              {t("الصق الصفوف من Excel (أو CSV): ماركة، موديل، سنة، لون، لوحة، شاسيه، موتور، سعر الوحدة — صف في كل سطر",
                "Paste rows from Excel or CSV: brand, model, year, colour, plate, chassis, engine, unit price")}
            </div>
            <textarea data-batch-paste-text value={pasteText} onChange={(e) => setPasteText(e.target.value)}
              rows={5} dir="ltr" className="w-full rounded-xl border border-line bg-panel px-3 py-2 text-xs text-ink" />
            <div className="mt-1 flex justify-end gap-2">
              <Btn kind="ghost" size="sm" onClick={() => { setPasteOpen(false); setPasteErrors([]); }}>{t("إلغاء", "Cancel")}</Btn>
              <Btn kind="accent" size="sm" data-batch-paste-apply onClick={() => applyPaste(pasteText)}>{t("اقرأ الصفوف", "Read rows")}</Btn>
            </div>
          </div>
        )}
        {pasteErrors.length > 0 && (
          <div className="mb-3 rounded-xl border border-bad/40 bg-bad/10 px-3 py-2 text-xs font-bold text-ink" data-batch-paste-errors>
            {pasteErrors.map((e, i) => <div key={i}>{e}</div>)}
          </div>
        )}
        <div className="overflow-x-auto">
          <table className="w-full table-fixed text-sm" data-batch-table>
              <colgroup>
                <col style={{ width: 34 }} /><col style={{ width: 96 }} /><col style={{ width: 118 }} />
                <col style={{ width: 62 }} /><col style={{ width: 74 }} />
                {used && <col style={{ width: 104 }} />}
                <col style={{ width: 122 }} /><col style={{ width: 122 }} />
                <col style={{ width: 100 }} /><col style={{ width: 92 }} /><col style={{ width: 92 }} /><col style={{ width: 100 }} /><col style={{ width: 116 }} />
              </colgroup>
            <thead>
              <tr className="text-xs text-mute">
                <th className={TH_CLS}>#</th>
                <th className={TH_CLS}>{t("الماركة", "Brand")}</th>
                <th className={TH_CLS}>{t("الموديل", "Model")}</th>
                <th className={TH_CLS}>{t("سنة", "Year")}</th>
                <th className={TH_CLS}>{t("اللون", "Colour")}</th>
                {used && <th className={TH_CLS} data-batch-plate-col>{t("اللوحة", "Plate")}</th>}
                <th className={TH_CLS}>{t("شاسيه", "Chassis")}</th>
                <th className={TH_CLS}>{t("موتور", "Engine")}</th>
                <th className={TH_CLS}>{t("سعر الوحدة", "Unit price")}</th>
                <th className={TH_CLS}>{t("سعر البيع من", "Asking from")}</th>
                <th className={TH_CLS}>{t("إلى", "To")}</th>
                <th className={TH_CLS}>{t("الربح المتوقع", "Expected profit")}</th>
                <th className={TH_CLS}>{t("التكلفة المحتسبة", "Allocated cost")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => {
                const bad = dupRows.has(i) || missingPlate.includes(i);
                return (
                  <tr key={i} data-batch-row={i} className={bad ? "bg-bad/10" : ""}>
                    <td className={TD_CLS + " num text-mute"}>{i + 1}</td>
                    {(["brand", "model", "model_year", "color"] as const).map((k) => (
                      <td key={k} className={TD_CLS}>
                        <Input value={r[k]} onChange={(e) => set(i, k, e.target.value)}
                          className="!py-1.5 text-xs !text-center" data-batch-cell={`${i}-${k}`} />
                      </td>
                    ))}
                    {used && (
                      <td className={TD_CLS}>
                        <Input value={r.plate_no} onChange={(e) => set(i, "plate_no", e.target.value)} dir="ltr"
                          className={"!py-1.5 text-xs !text-center " + (missingPlate.includes(i) ? "!border-bad" : "")} data-batch-cell={`${i}-plate`} />
                      </td>
                    )}
                    <td className={TD_CLS}><Input value={r.chassis_no} onChange={(e) => set(i, "chassis_no", e.target.value)} dir="ltr"
                      className={"!py-1.5 text-xs !text-center " + (dupRows.has(i) ? "!border-bad" : "")} data-batch-cell={`${i}-chassis`} /></td>
                    <td className={TD_CLS}><Input value={r.engine_no} onChange={(e) => set(i, "engine_no", e.target.value)} dir="ltr" className="!py-1.5 text-xs !text-center" data-batch-cell={`${i}-engine`} /></td>
                    <td className={TD_CLS}><NumInput value={r.unit_price} onChange={(v) => set(i, "unit_price", v)} className="!py-1.5 text-xs" data-batch-cell={`${i}-price`} /></td>
                    <td className={TD_CLS}><NumInput value={r.asking_price} onChange={(v) => set(i, "asking_price", v)} className="!py-1.5 text-xs" data-batch-cell={`${i}-asking`} /></td>
                    <td className={TD_CLS}><NumInput value={r.asking_price_max} onChange={(v) => set(i, "asking_price_max", v)} className="!py-1.5 text-xs" data-batch-cell={`${i}-asking-max`} /></td>
                    <td className={TD_CLS + " num text-xs font-bold"} data-batch-profit={i}>
                      {r.asking_price.trim() !== "" && costs[i] !== null ? moneyInt((Number(r.asking_price) || 0) - (costs[i] as number)) : "—"}
                    </td>
                    <td className={TD_CLS + " num text-xs font-bold"} data-batch-cost={i}>
                      {totalNum > 0 && costs[i] !== null ? moneyInt(costs[i] as number) : "—"}
                      {totalNum > 0 && costs[i] !== null && (
                        <span className={"ms-1 text-[10px] " + (written[i] === null ? "text-mute" : "text-accent")}>
                          {written[i] === null ? t("مقسوم", "split") : t("مكتوب", "written")}
                        </span>)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {(dupRows.size > 0 || missingPlate.length > 0 || sumWritten > totalNum) && (
          <div className="mt-2 rounded-xl border border-bad/40 bg-bad/10 px-3 py-2 text-xs font-bold text-ink" data-batch-warn>
            {dupRows.size > 0 && <div>{t("فيه رقم شاسيه أو موتور مكرر جوّه الدفعة — العربية مش بتتسجل مرتين.", "A chassis or engine number repeats inside the batch.")}</div>}
            {missingPlate.length > 0 && <div>{t("الدفعة المستعملة محتاجة رقم لوحة لكل عربية.", "A used batch needs a plate number for every car.")}</div>}
            {sumWritten > totalNum && <div>{t("مجموع أسعار الوحدات أكبر من إجمالي الدفعة.", "Written unit prices exceed the batch total.")}</div>}
          </div>
        )}
        {!can && <div className="mt-2 text-xs font-bold text-mute">{t("محتاج صلاحية تعديل السيارات.", "Needs the cars update permission.")}</div>}
      </Card>

      <Modal open={supOpen} onClose={() => setSupOpen(false)} title={t("إضافة مورد", "Add supplier")}>
        <div className="space-y-2">
          <Field label={t("اسم المورد", "Supplier name")}>
            <Input data-batch-sup-name autoFocus value={supForm.name} onChange={(e) => setSupForm({ ...supForm, name: e.target.value })} />
          </Field>
          <Field label={t("التليفون", "Phone")}>
            <Input data-batch-sup-phone dir="ltr" value={supForm.phone} onChange={(e) => setSupForm({ ...supForm, phone: e.target.value })} />
          </Field>
          <div className="flex justify-end gap-2">
            <Btn kind="ghost" onClick={() => setSupOpen(false)}>{t("إلغاء", "Cancel")}</Btn>
            <Btn data-batch-sup-save disabled={supBusy || supForm.name.trim().length < 2} onClick={() => void addSupplier()}>
              {t("سجّل واختاره", "Save and pick")}</Btn>
          </div>
        </div>
      </Modal>

      <Modal open={!!leaveTo} onClose={() => setLeaveTo(null)} title={t("في بيانات مش متحفظة", "Unsaved data")}>
        <div className="space-y-3" data-batch-leave-warn>
          <div className="text-base font-black text-ink">
            {t(`في بيانات مش متحفظة — متأكد إنك عايز تقفل الصفحة؟ (${filled.length} ${filled.length === 1 ? "عربية" : filled.length === 2 ? "عربيتين" : filled.length <= 10 ? "عربيات" : "عربية"} في الدفعة)`,
               `There is unsaved data — are you sure you want to leave? (${filled.length} car${filled.length === 1 ? "" : "s"} in the batch)`)}
          </div>
          <div className="text-sm text-mute">{t("لو خرجت دلوقتي الصفوف دي هتتشال من الشاشة ومش هتتسجل.", "If you leave now these rows are cleared and nothing is saved.")}</div>
          <div className="flex gap-2">
            <button type="button" data-batch-leave-yes onClick={leaveNow}
              className="flex-1 rounded-xl border-2 border-line bg-panel px-3 py-2.5 text-sm font-black text-ink hover:bg-panel2">{t("نعم", "Yes")}</button>
            <button type="button" data-batch-leave-no autoFocus onClick={() => setLeaveTo(null)}
              className="flex-1 rounded-xl bg-accent px-3 py-2.5 text-sm font-black text-white shadow">{t("لا", "No")}</button>
          </div>
        </div>
      </Modal>
    </Page>
  );
}
