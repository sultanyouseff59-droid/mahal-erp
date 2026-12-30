/*
 * sales/page.tsx - rebuilt by replaying the recorded build session (Dec 8 2026)
 * against a clean r40 frontend tree.
 *
 * METHOD
 * 154 recorded operations (151 shell heredocs + 3 edit-tool calls) replayed in
 * timestamp order against the r40 tree, after installing the component and lib files
 * the session had created outside this page (CustomFrame.tsx, ScreenArrange.tsx,
 * lib/layouts.ts, lib/salesAlerts.ts and the other seeded files), because many steps
 * read or write those files before touching page.tsx.
 *
 * APPLIED: 121 of 154 steps.
 * SKIPPED: 33, listed below with what each was meant to change and whether the same
 * command also failed in the original session. Where it says "failed too", the step
 * was a no-op in the original session as well, so its effect is correctly absent.
 *
 *   step  time        what it was meant to change                     original session
 *   9     2:29:25 AM  t495 root ->                             failed too
 *   10    2:29:27 AM  sales page patched                       applied there
 *   21    6:40:24 PM  rail replaced                            failed too
 *   28    6:54:46 PM  top band rebuilt                         failed too
 *   43    7:13:05 PM  payment once, in the left column         failed too
 *   53    7:27:01 PM  notes to popover, visual buttons to rail applied there
 *   58    7:31:41 PM  popover anchored to the customer card    failed too
 *   67    7:46:35 PM  stray expression removed                 applied there
 *   79    8:07:09 PM  code column removed from the invoice tab failed too
 *   80    8:08:12 PM  table rebuilt: code out, max/min in, pri applied there
 *   81    8:08:47 PM  rows shorter, dividers stronger          applied there
 *   86    8:17:20 PM  api: placeholder name shows the role     applied there
 *   89    8:43:16 PM  edits: <td colSpan={12} className="py-10 failed too
 *   90    8:43:18 PM  edits: <td colSpan={12} className="py-10 applied there
 *   91    8:46:32 PM  edits: <td className="num px-1 py-0.5 te applied there
 *   92    8:46:35 PM  k === "qty" ? "td:nth-child(7) input" :  applied there
 *   93    8:48:32 PM  edits:                                   applied there
 *   95    8:50:50 PM  edits: <td colSpan={14} /></tr></tbody>  applied there
 *   96    8:52:40 PM  crop ok                                  applied there
 *   103   9:04:46 PM  ok                                       failed too
 *   105   9:12:02 PM  moved strip after line                   applied there
 *   106   9:12:52 PM  edits: <div className="grid grid-cols-2  applied there
 *   113   9:25:41 PM  inquiry left:                            applied there
 *   117   9:27:37 PM  edits: function SalesInner({ tabId, srch applied there
 *   119   9:29:42 PM  mauve default set                        applied there
 *   120   9:33:34 PM  ok                                       applied there
 *   121   9:38:17 PM  ok                                       applied there
 *   122   9:43:27 PM  t496 updated                             failed too
 *   123   9:43:30 PM  t496 updated; remaining customize checks applied there
 *   126   9:49:41 PM  cols tightened                           applied there
 *   130   9:55:10 PM  seamless price:                          applied there
 *   141   10:22:55 PM cards:                                   applied there
 *   142   10:24:09 PM frontend:                                applied there
 *
 * CHECKS PERFORMED
 *   - div openers vs closers: 92 / 92
 *   - parentheses 1499 / 1499, braces 819 / 819
 *   - the search strip appears once (one ref={stripRef}) and sits inside the table column
 *   - the three closers at the end of the frame are consecutive, 8 / 6 / 6 spaces,
 *     closing pos-bottom, pos-main and pos, immediately after the action bar
 *   - the action bar is a direct child of data-cf-root="pos-bottom", after the row closes
 *   NOT PERFORMED: a real JSX parse. No TypeScript or esbuild is available offline here,
 *   so balance is checked but syntax is not. Your build is the first full parse.
 *
 * NOTE: data-pos-search appears four times by design. Step 115 added four search-button
 * variants chosen by the ?srch= parameter; they are alternatives, not duplicates.
 */

"use client";
import { DateInput } from "@/components/DateInput";
import { WalletPick, useWallets, walletOf } from "@/components/WalletPick";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { useIndustryType, useModules } from "@/lib/modules";
import { colorName } from "@/lib/colors";
import { useVip } from "@/lib/vip";
import { latinDigits, money, n, num } from "@/lib/format";
import { AvailPill, Badge, Btn, Empty, Field, Input, Modal, Select, cx, useAsync } from "@/components/ui";
import Link from "next/link";
import { WithIcon } from "@/components/PayIcon";
import StyleMatrix from "@/components/StyleMatrix";
import CustomFrame from "@/components/CustomFrame";
import PhoneScanFeed from "@/components/PhoneScanFeed";
import { BUILD } from "@/lib/build";
const UPDATE_NO = (BUILD.match(/-r(\d+[a-z]?)/) || [])[1] ?? BUILD;
import VariantPicker from "@/components/VariantPicker";
import { MahalLockup, Wordmark, whoAmI } from "@/components/Brand";
import { BackButton, HoldsBell, Icon, Logo, ThemeToggle } from "@/components/Shell";
import { setLeaveGuard, beginLeave } from "@/lib/leaveGuard";
import { cancelHold, migrateLocalHolds, POS_HOLDS_EVENT, posHolds, refreshHolds } from "@/lib/salesAlerts";

type V = { variant_id: number; sku: string; barcode: string | null; size_name: string | null; color_name: string | null; retail_price: string; min_price: string | null; wholesale_price?: string | null; on_hand: string };
type P = { product_id: number; code?: string; name: string; brand_name: string; category_name: string | null; image?: string | null; variants: V[] };
type Line = { v: V; p: P; qty: number; price: string; ld: string; lm: "pct" | "amt"; phone?: boolean;
  tf?: Record<string, string> };
const r2 = (x: number) => Math.round(x * 100) / 100;
/** net unit price after the line discount (percent of the price, or a fixed amount off the whole line) */
const netU = (l: Line) => Math.max(0, r2(n(l.price) - (l.lm === "pct" ? n(l.price) * Math.min(100, n(l.ld)) / 100 : n(l.ld) / Math.max(1, l.qty))));
type Pay = { method: string; amount: string; wallet?: string; m?: boolean };

const hiLo = (p: P) => { const hi = Math.max(...p.variants.map((v) => n(v.retail_price))); const m = p.variants.filter((v) => v.min_price != null).map((v) => n(v.min_price)); return { hi, lo: m.length ? Math.min(...m) : null as number | null }; };
function QtyBox({ q, onSet }: { q: number; onSet: (x: number) => void }) {
  const [v, setV] = useState(String(q));
  const commit = () => { const x = Number(latinDigits(v)); if (!v || !isFinite(x)) { setV(String(q)); return; } if (x !== q) onSet(x); else setV(String(q)); };
  return <input value={v} inputMode="numeric" dir="ltr" aria-label="qty" onFocus={(e) => { const el = e.target; setTimeout(() => el.select(), 0); }} onMouseUp={(e) => e.preventDefault()} onChange={(e) => setV(latinDigits(e.target.value).replace(/[^0-9]/g, ""))}
    onBlur={commit} onKeyDown={(e) => { if (e.key === "Enter") { commit(); (e.target as HTMLInputElement).blur(); } }} className="num h-8 w-full rounded-xl border border-transparent bg-transparent px-1 text-center text-[15px] font-bold text-ink outline-none transition hover:border-line focus:border-accent focus:bg-panel" />;
}
function BrandTag({ b }: { b?: string | null }) { return b && b.trim() ? <span data-brand className="mx-1 rounded-sm bg-accent/15 px-1.5 py-0.5 align-middle text-xs font-black text-accent" dir="auto">{b}</span> : null; }
export default function Sales() { return <Suspense fallback={null}><SalesKeyed /></Suspense>; }
function SalesKeyed() { const tab = useSearchParams().get("tab") || "p0"; return <SalesInner key={tab} tabId={tab} />; }
function SalesInner({ tabId }: { tabId: string }) {
  const { t, lang, warehouseId, setWarehouseId, warehouses, warehousesError, me, toast, err, can } = useApp();
  const [now, setNow] = useState<Date | null>(null);
  useEffect(() => { setNow(new Date()); const i = setInterval(() => setNow(new Date()), 20000); return () => clearInterval(i); }, []);
  const [view, setView] = useState<"grid" | "list">("grid");
  const [bump, setBump] = useState(0); const [discMode, setDiscMode] = useState<"amt" | "pct">("amt");
  const [srch, setSrch] = useState("");
  useEffect(() => { try { setSrch(localStorage.getItem("mam_srch_variant") || ""); } catch {} }, []);
  const [note, setNote] = useState(""); const [custOpen, setCustOpen] = useState(false); const [custQ, setCustQ] = useState("");
  type Held = { id: string; ts: number; lines: any[]; customerId: string; customerName: string; customerPhone: string; pays: any[]; discount: string; discMode: "amt" | "pct"; credit: boolean; dueDate: string; remindN: string; note: string; tier: "retail" | "wholesale" };
  const [holds, setHolds] = useState<any[]>(() => posHolds());
  const [holdsOpen, setHoldsOpen] = useState(false);
  const [heldId, setHeldId] = useState<number | null>(null);   // the held sale this cart continues
  useEffect(() => {
    const sync = () => setHolds(posHolds());
    window.addEventListener(POS_HOLDS_EVENT, sync);
    migrateLocalHolds().then(sync);      // anything held in this browser before the server move
    return () => window.removeEventListener(POS_HOLDS_EVENT, sync);
  }, []);
  const clearSale = () => { setLines([]); setDiscount(""); setDiscMode("amt"); setPays([{ method: "cash", amount: "" }]); setCustomerId(""); setCustomerName(""); setCustomerPhone(""); setCredit(false); setDueDate(""); setRemindN("7"); setNote(""); setCustQ(""); setNewCust(null); };
  const holdCurrent = async () => {
    if (!lines.length) return;
    if (heldId) { setHoldsOpen(false); toast(t("الفاتورة دي معلّقة بالفعل ومحجوزة", "This sale is already held and reserved"), "ok"); return; }
    try {
      const inv = await api<any>("sales/invoices", { method: "POST", body: { warehouse_id: warehouseId, hold: true,
        customer_id: customerId ? Number(customerId) : null, customer_name: customerId ? null : (customerName.trim() || null),
        discount: disc.toFixed(2), discount_pct: discMode === "pct" && n(discount) > 0 ? n(discount).toFixed(2) : null,
        note: note.trim() || null,
        lines: lines.map((l) => ({ variant_id: l.v.variant_id, qty: l.qty, unit_price: netU(l).toFixed(2), list_price: netU(l) < n(l.price) ? n(l.price).toFixed(2) : null })) } });
      await refreshHolds();
      clearSale(); setHeldId(null);
      toast(t(`اتعلّقت ومحجوزة (${inv?.number ?? ""}). هتلاقيها في «المعلّقة»`, `Held and reserved (${inv?.number ?? ""}). Find it under Held`), "ok");
    } catch (e) { err(e); }
  };
  const dropHold = async () => { if (heldId) { const id = heldId; setHeldId(null); await cancelHold(String(id)); } };
  const resumeHold = (h: any) => {
    const inv = h.invoice ?? h;
    const cat_ = cat.data ?? [];
    const built: any[] = [];
    for (const ln of (inv.lines ?? [])) {
      const p = cat_.find((x: any) => (x.variants ?? []).some((v: any) => v.variant_id === ln.variant_id));
      const v = p?.variants?.find((x: any) => x.variant_id === ln.variant_id);
      if (p && v) built.push({ p, v, qty: Number(ln.qty), price: String(ln.unit_price) });
    }
    setLines(built);
    setCustomerId(inv.customer_id ? String(inv.customer_id) : ""); setCustomerName(inv.customer_name ?? ""); setCustomerPhone("");
    setPays([{ method: "cash", amount: "" }]);
    setDiscount(String(inv.discount ?? "")); setDiscMode(inv.discount_pct ? "pct" : "amt");
    setCredit(Number(inv.total) > 0 && false); setDueDate(inv.due_date ?? ""); setRemindN(String(inv.remind_every_days ?? "7"));
    setNote(inv.note ?? "");
    setHeldId(Number(inv.id));
    setHoldsOpen(false);
  };
  // Read the saved price tier after mount, never during the first render: the server has no
  // localStorage, so reading it in a state initialiser makes the two renders disagree (React #418).
  const [tier, setTier] = useState<"retail" | "wholesale">("retail");
  useEffect(() => { try { if (localStorage.getItem("mam_price_tier") === "wholesale") setTier("wholesale"); } catch {} }, []);
  const [stQty, setStQty] = useState(""); const [stPrice, setStPrice] = useState(""); const [listOpen, setListOpen] = useState(false); const stripRef = useRef<HTMLDivElement>(null);
  const stPriceRef = useRef<HTMLInputElement>(null);
  const [stLow, setStLow] = useState<{ p: P; v: V; keep: boolean; ack?: boolean; price?: number } | null>(null);
  // line price the cashier already accepted below the minimum: variant id -> price (a new price asks again)
  const [lowAck, setLowAck] = useState<Record<number, number>>({});
  const [lastId, setLastId] = useState<number | null>(null);
  const [more, setMore] = useState(true); const [ft, setFt] = useState<string | null>(null);
  useEffect(() => { setView(localStorage.getItem("mam_posview") === "list" ? "list" : "grid"); }, []);
  const cat = useAsync<P[]>(() => (warehouseId ? api("sales/catalog", { query: { warehouse_id: warehouseId } }) : Promise.resolve([])), [warehouseId]);
  const methods = useAsync<any[]>(() => api("payment-methods"), []);
  const wl = useWallets();
  const customers = useAsync<any[]>(() => (can("customers.view") ? api("customers") : Promise.resolve([])), [me?.id]);
  const [q, setQ] = useState(""); const [chip, setChip] = useState("");
  /* A name that is not in the catalog can be created from here: the offer sits in the results
     list, «نعم» opens a short form, and the item is written to the catalog before he adds it. */
  const [newIt, setNewIt] = useState<{ name: string; brand: string; colors: string; sizes: string; retail: string; cost: string } | null>(null);
  const [noNew, setNoNew] = useState("");
  const [savingNew, setSavingNew] = useState(false);
  const [lines, setLines] = useState<Line[]>([]);
  /* الخروج من شاشة البيع وفيها أصناف: بنسأل الأول «في بيانات مش متحفظة — متأكد؟» بنعم/لا،
     ومفيش أي تنقّل ولا مسح قبل ما يجاوب. نفس باب المشتريات بالظبط. */
  const [leaveTo, setLeaveTo] = useState<string | null>(null);
  const skipLeave = useRef(false);
  const leaving = useRef(false);
  const pendingProceed = useRef<(() => void) | null>(null);
  const pendingEl = useRef<HTMLElement | null>(null);
  const [pick, setPick] = useState<P | null>(null);
  const [askCancel, setAskCancel] = useState(false);
  function clearInvoice() { cartKey.current = newKey(); loadNextNo(); setNote(""); setLines([]); setDiscount(""); setDiscMode("amt"); setPays([{ method: "cash", amount: "" }]); setCustomerId(""); setCustomerName(""); setCustomerPhone(""); setCredit(false); setDueDate(""); setRemindN("7"); setAskCancel(false); setSearchOpen(false); setListOpen(false); focusCapture(); }
  const [discount, setDiscount] = useState("");
  const [customerId, setCustomerId] = useState(""); const [customerName, setCustomerName] = useState(""); const [customerPhone, setCustomerPhone] = useState("");
  const [pays, setPays] = useState<Pay[]>([{ method: "cash", amount: "" }]);

  /* الحماية متبنيّة، بس لسه متأكدش منها بسلة حقيقية في تشغيل آلي — متسيبة مقفولة لحد ما تتأكد،
     عشان ما توقفش التنقّل في شاشة البيع على جهازه. بنفتحها لما الاختبار يعدّي. */
  const SALES_LEAVE_GUARD = true;
  const hasWork = SALES_LEAVE_GUARD && lines.length > 0;
  useEffect(() => {
    if (!hasWork) return;
    const before = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ""; };
    const SEL = 'a[href], [aria-label="close-tab"], [aria-label="back"], [data-pos-leave]';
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
  }, [hasWork]);

  function leaveNow() {
    beginLeave(skipLeave, leaving);
    const to = leaveTo; const el = pendingEl.current;
    setLeaveTo(null); pendingEl.current = null;
    clearInvoice();
    if (to === "__back__") { router.back(); return; }
    if (pendingProceed.current) { const go = pendingProceed.current; pendingProceed.current = null; go(); return; }
    if (el) { el.click(); return; }
    if (to && to !== "el") router.push(to);
  }
  const [credit, setCredit] = useState(false); const [dueDate, setDueDate] = useState(""); const [remindN, setRemindN] = useState("7");
  // تقسيط: طريقة دفع تالتة — الباقي بعد المقدم بيتحول لجدول أقساط مربوط بالفاتورة
  const [inst, setInst] = useState(false);
  const [instMonths, setInstMonths] = useState("6");
  const [instFirst, setInstFirst] = useState("");
  const [instRate, setInstRate] = useState("");
  const [newCust, setNewCust] = useState<{ name: string; phone: string } | null>(null);
  const [busy, setBusy] = useState(false); const [confirm, setConfirm] = useState(false); const [done, setDone] = useState<any>(null);
  /* One key per cart. The server returns the invoice it already saved instead of ringing the sale
     up twice, so a double click on «إتمام البيع» can never take the money twice. */
  const newKey = () => (typeof crypto !== "undefined" && crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`);
  const cartKey = useRef<string>(newKey());
  const saving = useRef(false);   // a second click while the first is still saving does nothing
  const [nextNo, setNextNo] = useState("");
  // His build has no next-number endpoint: POST /sales/invoices assigns INV-######.
  // Try ours first, then derive the same number from the invoice list so the card shows a real one.
  const loadNextNo = () => {
    if (!warehouseId) return;
    api<any>("sales/invoices/next-number", { query: { warehouse_id: warehouseId } })
      .then((r) => setNextNo(r?.number ?? ""))
      .catch(async () => {
        try {
          const list = await api<any[]>("sales/invoices");
          const seqs = (list ?? []).map((x) => String(x?.number ?? "")).filter((q) => /^INV-\d+$/.test(q)).map((q) => parseInt(q.slice(4), 10));
          setNextNo(`INV-${String((seqs.length ? Math.max(...seqs) : 0) + 1).padStart(6, "0")}`);
        } catch { setNextNo(""); }
      });
  };
  useEffect(() => { loadNextNo(); }, [warehouseId]); // eslint-disable-line react-hooks/exhaustive-deps
  const search = useRef<HTMLInputElement>(null);
  // Search is on demand: the field is not on screen until the button is pressed, so a scan never
  // sits behind it. A hidden capture input keeps focus while it is closed, so the scanner's next
  // scan registers with no click and its Enter still adds the item.
  const [searchOpen, setSearchOpen] = useState(false);
  const searchOpenRef = useRef(false);
  useEffect(() => { searchOpenRef.current = searchOpen; }, [searchOpen]);
  const [newMethod, setNewMethod] = useState("");
  const capture = useRef<HTMLInputElement>(null);
  const scanTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const focusCapture = () => setTimeout(() => capture.current?.focus(), 20);
  useEffect(() => { focusCapture(); }, []); // the till is ready for a scan the moment the screen opens
  useEffect(() => {
    const back = () => { if (!searchOpenRef.current) focusCapture(); };
    const click = (e: MouseEvent) => {
      if (searchOpenRef.current) return;
      const el = e.target as HTMLElement;
      if (el.closest("input,textarea,select,button,a,[data-pos-card],label")) return;
      back();
    };
    window.addEventListener("focus", back);
    document.addEventListener("mousedown", click);
    return () => { window.removeEventListener("focus", back); document.removeEventListener("mousedown", click); };
  }, []);
  function openSearch() { setSearchOpen(true); setListOpen(true); setTimeout(() => search.current?.focus(), 30); }
  // a value scanned on the phone lands here exactly like a hardware scan. The handler goes through a
  // ref so it always sees the current catalog instead of the one captured on the first render.
  const scanFn = useRef<(code: string, fromPhone?: boolean) => void>(() => {});
  scanFn.current = scan;
  useEffect(() => {
    const f = (e: Event) => { const d = ((e as CustomEvent).detail ?? {}) as { code?: string; from?: string }; if (d.code) scanFn.current(String(d.code), d.from === "phone"); };
    window.addEventListener("mam-scan", f);
    return () => window.removeEventListener("mam-scan", f);
  }, []);
  function closeSearch() { setSearchOpen(false); setListOpen(false); setQ(""); focusCapture(); }
  /** a scan always wins: the item goes into the cart, the search closes, focus goes back to the
      hidden capture input. An unknown code says so and changes nothing. */
  function scan(raw: string, fromPhone = false) {
    const code = latinDigits(raw).trim();
    if (!code) return;
    const hit = byBarcode.get(code);
    if (hit) { add(hit.p, hit.v, false, false, fromPhone); setSearchOpen(false); setListOpen(false); setQ(""); }
    else if (!byBarcode.size) { /* the catalog is still loading: try the same code again in a moment */
      setTimeout(() => { const again = byBarcode.get(code); if (again) add(again.p, again.v, false, false, fromPhone); }, 1200);
    }
    else { toast(t("الباركود ده مش موجود", "Barcode not found"), "bad"); setSearchOpen(false); setListOpen(false); setQ(""); }
    focusCapture();
  }
  useEffect(() => { const f = (e: MouseEvent) => { if (stripRef.current && !stripRef.current.contains(e.target as Node)) setListOpen(false); }; document.addEventListener("mousedown", f); return () => document.removeEventListener("mousedown", f); }, []);
  const [restored, setRestored] = useState(false);
  useEffect(() => { // each invoice tab keeps its own cart while you switch tabs
    try { const j = JSON.parse(sessionStorage.getItem("mam_pos_" + tabId) || "null");
      if (j) { setLines(j.lines ?? []); setDiscount(j.discount ?? ""); setDiscMode(j.discMode ?? "amt"); setCustomerId(j.customerId ?? ""); setCustomerName(j.customerName ?? ""); setCustomerPhone(j.customerPhone ?? ""); setPays(j.pays?.length ? j.pays : [{ method: "cash", amount: "" }]); setCredit(!!j.credit); setDueDate(j.dueDate ?? ""); setRemindN(j.remindN ?? "7"); setNewCust(j.newCust ?? null); } } catch {}
    const pendTimer = setTimeout(() => { try { const pend = sessionStorage.getItem("mam_resume_hold"); if (pend) { sessionStorage.removeItem("mam_resume_hold"); const h = (holds as Held[]).find((x) => x.id === pend); if (h) resumeHold(h); } } catch {} }, 400);
    setRestored(true);
    return () => clearTimeout(pendTimer);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!restored) return;
    const total = lines.reduce((s2, l) => s2 + l.qty * netU(l), 0);
    try { sessionStorage.setItem("mam_pos_" + tabId, JSON.stringify({ lines, discount, discMode, customerId, customerName, customerPhone, pays, credit, dueDate, remindN, newCust, total })); } catch {}
    window.dispatchEvent(new CustomEvent("mam-pos-info", { detail: { id: tabId, c: lines.length, total } }));
  }, [restored, lines, discount, discMode, customerId, customerName, customerPhone, pays, credit, dueDate, remindN, newCust]); // eslint-disable-line react-hooks/exhaustive-deps
  const router = useRouter();
  const holdParam = useSearchParams().get("hold");
  useEffect(() => { if (holdParam) { try { sessionStorage.setItem("mam_resume_hold", holdParam); } catch {} } }, [holdParam]);
  const [autoPrint, setAutoPrint] = useState(false);
  useEffect(() => { setAutoPrint(localStorage.getItem("mam_autoprint") === "1"); }, []);
  function draft() { localStorage.setItem("mam_draft", JSON.stringify({ lines: lines.map((l) => ({ name: l.p.name, color: colorName(l.v.color_name, lang), size: l.v.size_name, qty: l.qty, price: netU(l), listPrice: n(l.price), discAmt: r2((n(l.price) - netU(l)) * l.qty), discPct: n(l.price) > 0 ? r2(((n(l.price) - netU(l)) / n(l.price)) * 100) : 0 })), discount: disc, discountPct: discMode === "pct" ? n(discount) : undefined, total, payments: (pays.length === 1 && !n(pays[0].amount) ? [{ label: mname(pays[0].method), amount: total }] : pays.filter((p) => n(p.amount) > 0).map((p) => ({ label: mname(p.method), amount: n(p.amount) }))), customer: customerName || (customers.data ?? []).find((c) => String(c.id) === customerId)?.name || "", customerPhone: customerPhone || (customers.data ?? []).find((c) => String(c.id) === customerId)?.phone || "", note: note.trim(), vip: isVipCust })); window.open("/print/draft", "_blank"); }

  const products = cat.data ?? [];
  const byBarcode = useMemo(() => { const m = new Map<string, { p: P; v: V }>(); for (const p of products) for (const v of p.variants) if (v.barcode) m.set(v.barcode, { p, v }); return m; }, [products]);
  const chips = useMemo(() => Array.from(new Set(products.map((p) => p.category_name).filter(Boolean) as string[])).slice(0, 14), [products]);
  const shown = useMemo(() => {
    const s = latinDigits(q).trim().toLowerCase();
    const toks = s.split(/\s+/).filter(Boolean);
    const hay = (p: P) => [p.name, p.brand_name, p.code ?? "", p.category_name ?? "", ...p.variants.flatMap((v) => [v.sku, v.barcode ?? "", v.size_name ?? "", colorName(v.color_name, lang), v.color_name ?? ""])].join(" ").toLowerCase();
    return products.filter((p) => (!chip || p.category_name === chip) && (!toks.length || (() => { const h = hay(p); return toks.every((k) => h.includes(k)); })())).sort((x, y) => x.name.localeCompare(y.name, "ar"));
  }, [products, q, chip, lang]);

  const showWs = products.some((p) => p.variants.some((v) => v.wholesale_price != null));
  const listCols = showWs ? "grid grid-cols-[1fr_4.5rem_4.5rem_3.5rem_3.5rem_3.2rem]" : "grid grid-cols-[1fr_4.5rem_3.5rem_3.5rem_3.2rem]";
  const subtotal = lines.reduce((s, l) => s + l.qty * netU(l), 0);
  const lineDiscTotal = lines.reduce((s, l) => s + r2((n(l.price) - netU(l)) * l.qty), 0);
  const disc = Math.min(discMode === "pct" ? Math.round(subtotal * Math.min(100, n(discount))) / 100 : n(discount), subtotal);
  const ratio = subtotal > 0 ? (subtotal - disc) / subtotal : 1; // share of the price actually charged after the discount
  const total = Math.max(0, subtotal - disc);
  const below = lines.filter((l) => l.v.min_price != null && netU(l) * ratio < n(l.v.min_price) - 0.005 && !(lowAck[l.v.variant_id] != null && Math.abs(lowAck[l.v.variant_id] - n(l.price)) < 0.005));

  function add(p: P, v: V, keep = false, forceLow = false, fromPhone = false) {
    const stock = n(v.on_hand);
    const typed = n(latinDigits(stPrice));
    const price = typed > 0 ? typed : (tier === "wholesale" && v.wholesale_price != null ? n(v.wholesale_price) : n(v.retail_price));
    // selling under the item's floor is never silent: ask first
    if (!forceLow && v.min_price != null && price < n(v.min_price) - 0.005) { setStLow({ p, v, keep }); return; }
    setLines((ls) => {
      const i = ls.findIndex((l) => l.v.variant_id === v.variant_id);
      const aq = Math.max(1, Math.floor(n(latinDigits(stQty)) || 1));
      if (i >= 0) { const c = [...ls]; if (c[i].qty + aq > stock) { toast(t("الكمية المتاحة في المخزن مش كفاية", "Not enough in stock"), "bad"); return ls; } c[i] = { ...c[i], qty: c[i].qty + aq, ...(fromPhone ? { phone: true } : {}), ...(typed > 0 ? { price: String(price) } : {}) }; return c; }
      if (stock < aq) { toast(t(stock < 1 ? "الصنف ده خلصان من المخزن" : "الكمية المتاحة في المخزن مش كفاية", stock < 1 ? "Out of stock" : "Not enough in stock"), "bad"); return ls; }
      return [...ls, { v, p, qty: aq, price: String(price), ld: "", lm: "pct", ...(fromPhone ? { phone: true } : {}) }];
    });
    setLastId(v.variant_id); setStQty(""); setStPrice("");
    setPick(null);
    if (!keep) { setQ(""); setListOpen(false); setSearchOpen(false); focusCapture(); }
    else setTimeout(() => search.current?.focus(), 30);
  }
  const commitLow = () => {
    const x = stLow; if (!x) return; setStLow(null);
    const typed = n(latinDigits(stPrice));
    const price = x.price != null ? x.price : (typed > 0 ? typed : (tier === "wholesale" && x.v.wholesale_price != null ? n(x.v.wholesale_price) : n(x.v.retail_price)));
    setLowAck((a) => ({ ...a, [x.v.variant_id]: price }));
    if (x.ack) { setBump((b) => b + 1); return; }
    add(x.p, x.v, x.keep, true);
  };
  const cancelLow = () => {
    const x = stLow; setStLow(null);
    setTimeout(() => {
      if (x?.ack) { const i = selRow()?.querySelector("input[data-line-range]") as HTMLInputElement | null; i?.focus(); i?.select(); }
      else stPriceRef.current?.focus();
    }, 30);
  };
  /** Enter in the quick-entry bar commits the pending line instead of waiting for a click */
  const commitQuick = () => { if (stLow || pick || !q.trim()) return; onEnter(); };
  /** adds every colour/size quantity chosen in the picker, merging with lines already on the invoice and never going over stock */
  function addMany(p: P, picks: { v: V; qty: number }[]) {
    setLines((ls) => {
      const next = ls.map((l) => ({ ...l }));
      for (const { v, qty } of picks) {
        const stock = n(v.on_hand);
        const i = next.findIndex((l) => l.v.variant_id === v.variant_id);
        if (i >= 0) { const room = Math.max(0, stock - next[i].qty); if (room > 0) next[i].qty += Math.min(room, qty); }
        else if (qty > 0 && stock > 0) next.push({ v, p, qty: Math.min(stock, qty), price: String(tier === "wholesale" && v.wholesale_price != null ? n(v.wholesale_price) : n(v.retail_price)), ld: "", lm: "pct" });
      }
      return next;
    });
    const last = picks[picks.length - 1];
    if (last) setLastId(last.v.variant_id);
    setPick(null); setQ(""); setListOpen(false); setSearchOpen(false); focusCapture();
  }
  function onEnter() {
    // a scan that lands in the open search box ends in the barcode digits: the scan wins.
    const m = q.trim().match(/(\d{6,})\s*$/);
    if (m && byBarcode.has(latinDigits(m[1]))) { scan(m[1]); return; }
    const s = latinDigits(q).trim();
    if (/^\d{6,}$/.test(s)) { scan(s); }
    else if (shown.length === 1) { openProduct(shown[0]); }
  }
  const qText = latinDigits(q).trim();
  const askNew = qText.length >= 2 && listOpen && !cat.loading && shown.length === 0 && noNew !== qText;
  const qn = latinDigits(q).trim().toLowerCase();
  const styleHit = qn.length >= 2 ? shown.filter((p) => (p.code ?? "").toLowerCase() === qn || (p.code ?? "").toLowerCase().startsWith(qn) && shown.length === 1) : [];
  function openProduct(p: P, keep = false) { if (p.variants.length === 1) add(p, p.variants[0], keep); else setPick(p); }
  const setQtyTo = (id: number, x: number) => { setBump((b) => b + 1); setLines((ls) => ls.map((l) => { if (l.v.variant_id !== id) return l; const stock = n(l.v.on_hand); let q2 = Math.max(1, Math.floor(x) || 1); if (q2 > stock) { toast(t(`الكمية المتاحة في المخزن ${num(stock)} بس`, `Only ${num(stock)} in stock`), "bad"); q2 = Math.max(1, Math.floor(stock)); } return { ...l, qty: q2 }; })); };
  const setQty = (id: number, d: number) => setLines((ls) => ls.flatMap((l) => { if (l.v.variant_id !== id) return [l]; const q2 = l.qty + d; if (q2 <= 0) return []; if (q2 > n(l.v.on_hand)) { toast(t("الكمية المتاحة في المخزن مش كفاية", "Not enough in stock"), "bad"); return [l]; } return [{ ...l, qty: q2 }]; }));
  const setPrice = (id: number, price: string) => setLines((ls) => ls.map((l) => (l.v.variant_id === id ? { ...l, price: latinDigits(price) } : l)));
  const setTf = (id: number, k: string, v: string) =>
    setLines((ls) => ls.map((l) => (l.v.variant_id === id ? { ...l, tf: { ...(l.tf ?? {}), [k]: v } } : l)));
  const setLd = (id: number, v: string) => setLines((ls) => ls.map((l) => (l.v.variant_id === id ? { ...l, ld: latinDigits(v) } : l)));
  const toggleLm = (id: number) => setLines((ls) => ls.map((l) => (l.v.variant_id === id ? { ...l, lm: l.lm === "pct" ? "amt" : "pct" } : l)));
  // Swap a line to another size/colour of the same product: the typed quantity stays,
  // the price comes from the new variant (and is shown on the line), stock is checked.
  const swapLine = (oldId: number, nv: V) => {
    if (nv.variant_id === oldId) return;
    setLines((ls) => {
      const i = ls.findIndex((l) => l.v.variant_id === oldId);
      if (i < 0) return ls;
      const cur = ls[i];
      const price = tier === "wholesale" && nv.wholesale_price != null ? n(nv.wholesale_price) : n(nv.retail_price);
      if (cur.qty > n(nv.on_hand)) { toast(t(`المتاح من الاختيار ده ${num(n(nv.on_hand))} بس`, `Only ${num(n(nv.on_hand))} available in that one`), "bad"); return ls; }
      const j = ls.findIndex((l) => l.v.variant_id === nv.variant_id);
      if (j >= 0) {
        const tot = ls[j].qty + cur.qty;
        if (tot > n(ls[j].v.on_hand)) { toast(t(`المتاح من الاختيار ده ${num(n(ls[j].v.on_hand))} بس`, `Only ${num(n(ls[j].v.on_hand))} available in that one`), "bad"); return ls; }
        toast(t("السطر ده موجود بالفعل؛ الكميات اتجمعت", "That line already exists; the quantities were added together"), "ok");
        return ls.filter((_, k) => k !== i).map((l) => (l.v.variant_id === nv.variant_id ? { ...l, qty: tot } : l));
      }
      const out = [...ls];
      out[i] = { ...cur, v: nv, price: String(price), ld: "", lm: "pct" };
      return out;
    });
    setLastId(nv.variant_id);
    const nv2 = nv;
    toast(t(`السعر بقى ${num(n(tier === "wholesale" && nv2.wholesale_price != null ? nv2.wholesale_price : nv2.retail_price))} — المتاح ${num(n(nv2.on_hand))}`, `Price is now ${num(n(tier === "wholesale" && nv2.wholesale_price != null ? nv2.wholesale_price : nv2.retail_price))} - ${num(n(nv2.on_hand))} in stock`), "ok");
  };

  const mname = (code: string) => { const m = (methods.data ?? []).find((x) => x.code === code); return m ? (lang === "ar" ? m.name_ar : m.name_en) : code; };
  const usedCodes = pays.map((p) => p.method);
  function addPay() {
    const free = (methods.data ?? []).find((m) => !usedCodes.includes(m.code)); if (!free) return;
    setPays((x) => { const base = !credit && x.length === 1 && !n(x[0].amount) ? [{ ...x[0], amount: String(total) }] : x; return [...base, { method: free.code, amount: "" }]; });
  }
  function editPay(i: number, v: string) {
    setPays((x) => {
      const out = x.map((y, j) => (j === i ? { ...y, amount: v, m: true } : y));
      if (credit || x.length < 2) return out;
      // the rest goes to the last other row the cashier has not typed himself, so the rows always add up to the total
      let t2 = -1; for (let j = x.length - 1; j >= 0; j--) if (j !== i && !x[j].m) { t2 = j; break; }
      if (t2 < 0) for (let j = x.length - 1; j >= 0; j--) if (j !== i) { t2 = j; break; }
      if (t2 < 0) return out;
      const others = out.reduce((s, y, j) => (j === t2 ? s : s + n(y.amount)), 0);
      return out.map((y, j) => (j === t2 ? { ...y, amount: String(Math.max(0, Math.round((total - others) * 100) / 100)) } : y));
    });
  }
  function fillRest(i: number) { setPays((x) => x.map((p, j) => (j === i ? { ...p, amount: String(Math.max(0, Math.round((total - x.reduce((s, y, k) => s + (k === i ? 0 : n(y.amount)), 0)) * 100) / 100)) } : p))); }

  const effPays = !credit && pays.length === 1 && !n(pays[0].amount) ? [{ ...pays[0], amount: String(total) }] : pays;
  const single0 = !credit && pays.length === 1 && !n(pays[0].amount);
  const custObj = (customers.data ?? []).find((c) => String(c.id) === customerId);
  const vipD = useVip(); const vipPct = custObj ? vipD.vips[String(custObj.id)] : undefined; const isVipCust = vipPct !== undefined;
  const vipApplied = useRef("");
  useEffect(() => { if (isVipCust && custObj && vipApplied.current !== String(custObj.id) && vipPct! > 0 && !discount) { vipApplied.current = String(custObj.id); setDiscMode("pct"); setDiscount(String(vipPct)); } if (!isVipCust) vipApplied.current = ""; }, [isVipCust, custObj?.id, vipPct]); // eslint-disable-line react-hooks/exhaustive-deps
  // With a single untouched payment row the total is paid in full by that method.
  const paidEff = effPays.reduce((s, p) => s + n(p.amount), 0);
  const restEff = Math.round((total - paidEff) * 100) / 100;
  const creditEff = restEff > 0.005;
  const problemEff = lines.length === 0 ? t("ضيف أصناف للفاتورة", "Add items") : paidEff > total + 0.005 ? t("المدفوع أكبر من الإجمالي", "Paid is more than the total") : !credit && creditEff ? t("المدفوع أقل من الإجمالي — كمّل المبلغ أو علّم «آجل»", "Paid is less than the total - complete it or tick Credit") : credit && !creditEff ? t("الآجل: المدفوع لازم يكون أقل من الإجمالي", "Credit: paid must be less than the total") : credit && creditEff && !customerId && !(customerName.trim() && customerPhone.trim()) ? t("الباقي آجل: اختار عميل أو اكتب الاسم والتليفون", "Part-paid: choose a customer") : credit && creditEff && custObj && !custObj.phone ? t("العميل محتاج رقم تليفون (آجل)", "Customer needs a phone number (credit)") : credit && creditEff && !dueDate && !(n(remindN) > 0) ? t("حدد تاريخ استحقاق أو التذكير كل كام يوم", "Set a due date or remind-every days") : "";
  // البيع بأقل من التكلفة: قرار صاحب المعرض — بنسأله مرة، ولو أكّد الفاتورة بتتكتب والخسارة
  // بتظهر في تقارير الربح. الحالة دي بتيجي من الباك اند ب409 ورسالة فيها الأرقام.
  const [lossAsk, setLossAsk] = useState<string>("");
  const lossOk = useRef(false);
  async function submitEff() {
    if (saving.current) return;      // already saving this cart: ignore the second click
    saving.current = true;
    if (inst && !customerId && !(customerName.trim() && customerPhone.trim())) {
      saving.current = false; toast(t("التقسيط محتاج عميل (اسم وتليفون)", "Instalments need a customer (name and phone)"), "bad"); return;
    }
    if (single0) setPays([{ ...pays[0], amount: String(total) }]);
    setBusy(true); setConfirm(false);
    try {
      const payments = effPays.filter((p) => n(p.amount) > 0).map((p) => ({ method_code: p.method, amount: n(p.amount).toFixed(2), ...walletOf(p.method, p.wallet, wl.defId) }));
      let cid: number | null = customerId ? Number(customerId) : null; let cname = customerName.trim(); const cph = latinDigits(customerPhone).trim();
      if (!cid && cph) {
        const ex = (customers.data ?? []).find((c) => latinDigits(c.phone ?? "").trim() === cph);
        if (ex) cid = ex.id; else if (can("customers.create")) { const c = await api<any>("customers", { method: "POST", body: { name: cname || cph, phone: cph } }); cid = c.id; }
      }
      if (heldId) {
        const posted = await api<any>(`sales/invoices/${heldId}/post`, { method: "POST", body: {
          payments, discount: disc.toFixed(2), discount_pct: discMode === "pct" && n(discount) > 0 ? n(discount).toFixed(2) : null,
          customer_id: cid, customer_name: cid ? null : (cname || null),
          note: note.trim() || null, due_date: credit ? dueDate || null : null,
          remind_every_days: credit && n(remindN) > 0 ? Math.floor(n(remindN)) : null } });
        await refreshHolds();
        setDone(posted); setHeldId(null); cartKey.current = newKey(); loadNextNo();
        if (localStorage.getItem("mam_autoprint") === "1") window.open(`/print/sales/${posted.id}`, "_blank");
        setLines([]); setDiscount(""); setDiscMode("amt"); setPays([{ method: "cash", amount: "" }]); setCustomerId(""); setCustomerName(""); setCustomerPhone(""); setCredit(false); setDueDate(""); setRemindN("7"); setNote(""); cat.reload(); customers.reload();
        search.current?.focus();
        return;
      }
      const inv = await api<any>("sales/invoices", { method: "POST", headers: { "X-Idempotency-Key": cartKey.current }, body: { warehouse_id: warehouseId, customer_id: cid, customer_name: cid ? null : (cname || null), discount: disc.toFixed(2), discount_pct: discMode === "pct" && n(discount) > 0 ? n(discount).toFixed(2) : null,
        note: note.trim() || null, due_date: credit ? dueDate || null : null, remind_every_days: credit && n(remindN) > 0 ? Math.floor(n(remindN)) : null,
        confirm_loss: lossOk.current ? true : undefined,
        payments, lines: lines.map((l) => ({ variant_id: l.v.variant_id, qty: l.qty, unit_price: netU(l).toFixed(2), list_price: netU(l) < n(l.price) ? n(l.price).toFixed(2) : null, discount_pct: netU(l) < n(l.price) && n(l.price) > 0 ? r2(((n(l.price) - netU(l)) / n(l.price)) * 100).toFixed(2) : null,
          type_fields: l.tf && Object.values(l.tf).some((x) => String(x).trim()) ? l.tf : undefined })) } });
      if (inst && inv?.id) {
        // جدول التحصيل بس — الإيراد على الفاتورة، ومفيش قيد بيع تاني
        try {
          const paidNow = payments.reduce((a, p) => a + n(p.amount), 0);
          await api("cars/installments/plans", { method: "POST", body: {
            invoice_id: inv.id, customer_name: (cid ? (cname || "عميل") : cname) || "عميل",
            customer_phone: cph || null, total: n(inv.total ?? total), down_payment: paidNow,
            months: Math.max(1, Math.floor(n(instMonths) || 1)),
            starts_on: instFirst || null, interest_mode: n(instRate) > 0 ? "percent" : "none",
            interest_value: n(instRate) > 0 ? n(instRate) : 0, interest_basis: "total" } });
          toast(t("اتعمل جدول الأقساط — هتلاقيه في «التقسيط»", "Instalment schedule created - see «Instalments»"), "ok");
        } catch (e) { err(new Error(t("الفاتورة اتسجلت بس جدول الأقساط مأخدش", "Invoice saved but the schedule failed") + ": " + friendly(e))); }
        setInst(false); setInstRate("");
      }
      if (inv?.already_saved) toast(t("الفاتورة دي كانت اتسجلت خلاص — مفيش بيع تاني", "This sale was already saved - no second sale"), "ok");
      else if (inv?.warnings?.length) toast(String(inv.warnings.join(" · ")), "bad");
      setDone(inv); setLowAck({}); cartKey.current = newKey(); loadNextNo(); if (localStorage.getItem("mam_autoprint") === "1") window.open(`/print/sales/${inv.id}`, "_blank"); setLines([]); setDiscount(""); setDiscMode("amt"); setPays([{ method: "cash", amount: "" }]); setCustomerId(""); setCustomerName(""); setCustomerPhone(""); setCredit(false); setDueDate(""); setRemindN("7"); setNote(""); cat.reload(); customers.reload();
      search.current?.focus();
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      if ((e as any)?.status === 409 && msg.includes("البيع بأقل من التكلفة")) { setLossAsk(msg); }
      else err(e);
    } finally { saving.current = false; setBusy(false); }
  }

  const selRow = () => (document.querySelector('tr[data-line][data-sel="1"]') ?? document.querySelector("tr[data-line]")) as HTMLElement | null;
  const focusSel = (k: "qty" | "price") => () => { const r = selRow(); const i = r?.querySelector(k === "qty" ? "td:nth-child(5) input" : "td:nth-child(6) input") as HTMLInputElement | null; i?.focus(); i?.select(); };
  const delSel = () => { const l = lines.find((x) => x.v.variant_id === lastId) ?? lines[lines.length - 1]; if (l) setQty(l.v.variant_id, -l.qty); };
  const hk = useRef<(e: KeyboardEvent) => void>(() => {});
  useEffect(() => { const f = (e: KeyboardEvent) => hk.current(e); window.addEventListener("keydown", f); return () => window.removeEventListener("keydown", f); }, []);
  const lossModal = (
    <Modal open={!!lossAsk} onClose={() => setLossAsk("")} title={t("بيع بأقل من التكلفة", "Sale below cost")}>
      <div className="space-y-3">
        <div className="rounded-xl border border-warn/40 bg-warn/10 px-3 py-2 text-sm font-bold leading-7" data-loss-msg>{lossAsk}</div>
        <div className="flex gap-2">
          <Btn className="flex-1" data-loss-ok onClick={() => { const m = lossAsk; setLossAsk(""); lossOk.current = true; void submitEff(); setTimeout(() => { lossOk.current = false; }, 4000); }}>{t("تكمّل — الخسارة مسجلة", "Continue")}</Btn>
          <Btn kind="ghost" className="flex-1" data-loss-cancel onClick={() => setLossAsk("")}>{t("رجوع", "Back")}</Btn>
        </div>
      </div>
    </Modal>
  );

  if (!warehouseId) {
    // لو نداء المخازن فشل (403 مثلاً) بنقول السبب بالاسم بدل ما الشاشة تفضل واقفة على
    // «بنجهّز المخزن الرئيسي» للأبد.
    return (
      <div className="grid min-h-screen place-items-center p-6 text-center" data-wh-blocked>
        <div>
          <div className="mb-2 text-lg font-bold">
            {warehousesError ? t("مش قادر افتح المخازن", "Can't open the warehouses") : t("بنجهّز المخزن الرئيسي...", "Preparing the main warehouse...")}
          </div>
          {warehousesError && <div className="mb-3 max-w-md text-[12.5px] font-bold text-mute" data-wh-error>{warehousesError}</div>}
          <button className="rounded-sm bg-accent px-5 py-3 font-bold text-white" onClick={() => location.reload()}>{t("إعادة تحميل", "Reload")}</button>
        </div>
      </div>
    );
  }

  const hue = (name: string) => { let h = 0; for (const c of name) h = (h * 31 + c.charCodeAt(0)) % 360; return h; };
  const Thumb = ({ p, size }: { p: P; size: number }) => p.image
    ? <img src={p.image} alt="" className="shrink-0 rounded-sm object-cover" style={{ width: size, height: size }} />
    : <span className="grid shrink-0 place-items-center rounded-sm font-black" style={{ width: size, height: size, background: `hsl(${hue(p.name)} 70% 60% / .2)`, color: `hsl(${hue(p.name)} 55% 45%)`, fontSize: size * 0.42 }}>{p.name.trim().slice(0, 1)}</span>;
  const dateStr = now ? now.toLocaleDateString("ar-EG-u-nu-latn", { weekday: "long", day: "numeric", month: "long", year: "numeric" }) : "";
  const timeStr = now ? now.toLocaleTimeString("ar-EG-u-nu-latn", { hour: "2-digit", minute: "2-digit" }) : "";
  const vlabel = (v: V) => [v.size_name && `${t("المقاس", "Size")} ${v.size_name}`, v.color_name && `${t("اللون", "Colour")} ${colorName(v.color_name, lang)}`].filter(Boolean).join(" · ");
  const tabCls = (on: boolean) => cx("flex shrink-0 items-center gap-2 rounded-sm px-5 py-3 text-sm font-bold transition", on ? "bg-accent text-white shadow-lg shadow-indigo-900/30" : "card-soft border border-line bg-panel hover:border-accent");

    hk.current = (e: KeyboardEvent) => {
      if (e.key === "F9") { e.preventDefault(); if (!busy && !problemEff && total > 0) (below.length ? setConfirm(true) : submitEff()); }
      else if (e.key === "F10") { e.preventDefault(); window.dispatchEvent(new Event("mam-new-pos")); }
      else if (e.key === "F4") { e.preventDefault(); if (lines.length) draft(); }
      else if (e.key === "F12") { e.preventDefault(); if (!busy && !problemEff && total > 0) (below.length ? setConfirm(true) : submitEff()); }
      else if (e.key === "F5") { e.preventDefault(); focusSel("qty")(); }
      else if (e.key === "F6") { e.preventDefault(); focusSel("price")(); }
      else if (e.key === "F7") { e.preventDefault(); setListOpen(true); search.current?.focus(); }
      else if (e.key === "F8") { e.preventDefault(); delSel(); }
      else if (e.key === "F3") { e.preventDefault(); holdCurrent(); }
    };
  async function saveNewItem() {
    if (!newIt) return; setSavingNew(true);
    const parts = (x: string) => x.split(/[,،]/).map((y) => y.trim()).filter(Boolean);
    try {
      await api("products/quick-add", { method: "POST", body: { brand_name: newIt.brand.trim() || t("بدون براند", "No brand"), name: newIt.name.trim(),
        retail_price: n(newIt.retail).toFixed(2), wholesale_price: newIt.cost !== "" ? n(newIt.cost).toFixed(2) : undefined,
        size_names: parts(newIt.sizes), color_names: parts(newIt.colors), variant_barcodes: [] } });
      cat.reload(); setNewIt(null); setQ(""); setNoNew("");
      toast(t(`الصنف «${newIt.name}» اتعمل وظهر في القايمة`, `Item “${newIt.name}” was created and now shows in the list`), "ok");
    } catch (e) { err(e); } finally { setSavingNew(false); }
  }

  return (
    <div className="flex min-h-[calc(100vh-2.75rem)] flex-col overflow-x-hidden xl:h-[calc(100vh-2.75rem)] xl:overflow-hidden">
      <header data-pos-header className="noprint relative z-40 flex h-[56px] shrink-0 items-center gap-2 border-b border-line px-3 text-ink" style={{ background: "rgb(var(--bg) / .72)", backdropFilter: "blur(14px)", WebkitBackdropFilter: "blur(14px)" }}>
        {/* start side (right in Arabic): brand, date, branch, support, bell, user - the order of the reference */}
        <Link href="/" className="flex shrink-0 items-center gap-2 ps-1" aria-label="home">
          <MahalLockup height={24} />
        </Link>
        <span className="mx-1 hidden h-7 w-px bg-panel/15 sm:block" />
        <div className="hidden shrink-0 items-center gap-1.5 text-[12px] font-bold sm:flex">
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M8 3v4M16 3v4M3 11h18" /></svg>
          <span>{dateStr}</span><span className="num text-white/70">{timeStr}</span>
        </div>
        <div className="flex h-9 shrink-0 items-center gap-1.5 rounded-full px-2 text-[13px] font-black" style={{ background: "rgb(var(--panel2))", color: "rgb(var(--ink))", border: "1px solid rgb(var(--line))" }}>
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M3 10l1.5-5h15L21 10M4 10v9h16v-9M4 10h16" /><path d="M9 19v-5h6v5" /></svg>
          {warehouses.length > 1 ? <select value={warehouseId ?? ""} onChange={(e) => setWarehouseId(Number(e.target.value))} aria-label={t("المخزن", "Warehouse")}
            className="max-w-[9rem] cursor-pointer appearance-none bg-transparent text-[13px] font-black outline-none" style={{ color: "rgb(var(--ink))" }}>
            {warehouses.map((w) => <option key={w.id} value={w.id} className="text-black">{w.name}</option>)}</select>
            : <span className="truncate">{warehouses[0]?.name ?? t("الفرع الرئيسي", "Main branch")}</span>}
          <svg viewBox="0 0 24 24" className="h-3.5 w-3.5 opacity-70" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"><path d="M6 9l6 6 6-6" /></svg>
        </div>
        <button type="button" data-held-list onClick={() => setHoldsOpen(true)} className="shrink-0 rounded-full bg-panel/15 px-2 py-0.5 text-[11px] font-black text-white hover:bg-panel/25">{t("المعلّقة", "Held")} <span className="num">{holds.length}</span></button>
        <HoldsBell onDark />
        <Link href="/" title={t("الرئيسية", "Home")} className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-white hover:bg-panel/10" aria-label="home">
          <span className="grid h-7 w-7 place-items-center rounded-full text-white" style={{ background: "rgb(var(--accent))", color: "rgb(var(--accentink))" }}>
            <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="12" cy="8.5" r="3.4" /><path d="M4.5 20c0-3.6 3.3-5.6 7.5-5.6s7.5 2 7.5 5.6" /></svg>
          </span>
        </Link>
        <div className="mx-auto flex items-center gap-1">
          <nav data-cf-skip aria-label={t("التنقل", "Navigation")} className="flex items-center gap-0.5 rounded-full bg-panel/10 p-1">
            <Link href="/sales" title={t("المبيعات", "Sales")} aria-current="page" className="grid h-7 w-7 place-items-center rounded-full text-white shadow" style={{ background: "rgb(var(--accent))", color: "rgb(var(--accentink))" }}><Icon name="cart" className="h-4 w-4" /></Link>
            <Link href="/purchases" title={t("المشتريات", "Purchases")} className="grid h-7 w-7 place-items-center rounded-full text-white/75 hover:bg-panel/15"><Icon name="truck" className="h-4 w-4" /></Link>
            <Link href="/inventory" title={t("المخزون", "Inventory")} className="grid h-7 w-7 place-items-center rounded-full text-white/75 hover:bg-panel/15"><Icon name="stock" className="h-4 w-4" /></Link>
            <Link href="/adjust" title={t("الجرد والتحويل", "Stock count")} className="grid h-7 w-7 place-items-center rounded-full text-white/75 hover:bg-panel/15"><Icon name="swap" className="h-4 w-4" /></Link>
            <Link href="/accounting" title={t("الحسابات", "Accounts")} className="grid h-7 w-7 place-items-center rounded-full text-white/75 hover:bg-panel/15"><Icon name="book" className="h-4 w-4" /></Link>
            <Link href="/reports" title={t("التقارير", "Reports")} className="grid h-7 w-7 place-items-center rounded-full text-white/75 hover:bg-panel/15"><Icon name="chart" className="h-4 w-4" /></Link>
            <Link href="/settings" title={t("الإعدادات", "Settings")} className="grid h-7 w-7 place-items-center rounded-full text-white/75 hover:bg-panel/15"><Icon name="gear" className="h-4 w-4" /></Link>
            <Link href="/admin" title={t("الدعم الفني", "Support")} className="grid h-7 w-7 place-items-center rounded-full text-white/75 hover:bg-panel/15"><Icon name="people" className="h-4 w-4" /></Link>
          </nav>
          <div id="pos-cf-controls" className="flex items-center gap-1.5" />
        </div>
        <div className="flex shrink-0 items-center gap-1 rounded-full bg-panel/10 p-1">
          <BackButton onDark />
          <button data-new-invoice onClick={() => window.dispatchEvent(new Event("mam-new-pos"))} className="whitespace-nowrap rounded-full px-3 py-1.5 text-[13px] font-black text-white shadow" style={{ background: "rgb(var(--accent))", color: "rgb(var(--accentink))" }}>{t("+ فاتورة جديدة", "+ New invoice")}</button>
          <ThemeToggle onDark />
        </div>
      </header>

      <div data-arrange-root="pos" data-cf-root="pos" className="flex min-h-0 flex-1 flex-row gap-3.5 rounded-t-3xl p-3.5 lg:p-4" style={{ position: "relative" }}>
      <aside data-pos-sidebar className="noprint flex w-[62px] shrink-0 flex-col gap-1.5 overflow-y-auto rounded-[18px] border border-line bg-panel p-1.5 text-ink">
        <div data-cf-skip className="flex flex-1 flex-col gap-1">
          <button data-complete disabled={busy || !!problemEff || total <= 0} onClick={() => (below.length ? setConfirm(true) : submitEff())} title={t("حفظ | جديد", "Save | New")} className="flex flex-col items-center justify-center gap-0.5 rounded-[13px] bg-accent px-1 py-1.5 text-white shadow-[0_8px_18px_-10px_rgba(249,115,22,.9)] disabled:opacity-40"><span className="text-[11px] font-black leading-none">F12</span><span className="text-[9px] font-bold leading-none opacity-80">{t("حفظ", "Save")}</span><span className="text-[9px] font-bold leading-none opacity-60">F9</span></button>
          <button type="button" data-side-hold data-hold-invoice onClick={holdCurrent} disabled={!lines.length} title={t("تعليق الفاتورة", "Hold invoice")} className="flex flex-col items-center justify-center gap-0.5 rounded-xl bg-panel/10 px-1 py-1.5 hover:bg-panel/20 disabled:opacity-40"><span className="text-[11px] font-black leading-none">F3</span><span className="text-[9px] font-bold leading-none opacity-80">{t("تعليق", "Hold")}</span></button>
          <button type="button" data-side-print onClick={draft} disabled={!lines.length} title={t("طباعة الفاتورة", "Print invoice")} className="flex flex-col items-center justify-center gap-0.5 rounded-xl bg-panel/10 px-1 py-1.5 hover:bg-panel/20 disabled:opacity-40"><span className="text-[11px] font-black leading-none">F4</span><span className="text-[9px] font-bold leading-none opacity-80">{t("طباعة", "Print")}</span></button>
          <button type="button" data-side-new onClick={() => window.dispatchEvent(new Event("mam-new-pos"))} title={t("فاتورة جديدة", "New invoice")} className="flex flex-col items-center justify-center gap-0.5 rounded-xl bg-panel/10 px-1 py-1.5 hover:bg-panel/20"><span className="text-[11px] font-black leading-none">F10</span><span className="text-[9px] font-bold leading-none opacity-80">{t("جديد", "New")}</span></button>
          <button type="button" data-side-detail onClick={openSearch} title={t("تفاصيل", "Details")} className="flex flex-col items-center justify-center gap-0.5 rounded-xl bg-panel/10 px-1 py-1.5 hover:bg-panel/20"><span className="text-[11px] font-black leading-none">F7</span><span className="text-[9px] font-bold leading-none opacity-80">{t("تفاصيل", "Details")}</span></button>
          <button type="button" data-side-qty onClick={focusSel("qty")} title={t("تغيير كمية", "Change qty")} className="flex flex-col items-center justify-center gap-0.5 rounded-xl bg-panel/10 px-1 py-1.5 hover:bg-panel/20"><span className="text-[11px] font-black leading-none">F5</span><span className="text-[9px] font-bold leading-none opacity-80">{t("كمية", "Qty")}</span></button>
          <button type="button" data-side-price onClick={focusSel("price")} title={t("تغيير سعر", "Change price")} className="flex flex-col items-center justify-center gap-0.5 rounded-xl bg-panel/10 px-1 py-1.5 hover:bg-panel/20"><span className="text-[11px] font-black leading-none">F6</span><span className="text-[9px] font-bold leading-none opacity-80">{t("سعر", "Price")}</span></button>
          <button type="button" data-side-del onClick={delSel} title={t("حذف صنف", "Delete item")} className="flex flex-col items-center justify-center gap-0.5 rounded-xl bg-panel/10 px-1 py-1.5 hover:bg-panel/20"><span className="text-[11px] font-black leading-none">F8</span><span className="text-[9px] font-bold leading-none opacity-80">{t("حذف", "Delete")}</span></button>
        </div>
      </aside>
      <div data-cf-root="pos-main" className="flex min-h-0 min-w-0 flex-1 flex-col gap-1.5">
        {/* Search / barcode bar */}
          {styleHit.slice(0, 2).map((p) => <div key={p.product_id} data-style-panel className="space-y-2 rounded-sm border border-line bg-panel p-3"><div className="flex items-center justify-between"><div className="font-black">{p.name}<BrandTag b={p.brand_name} /> <span className="num rounded-full bg-accent/15 px-2 py-0.5 text-xs text-accent">{p.code}</span></div><div className="text-xs text-mute">{t("اضغط خانة لإضافة القطعة", "Tap a cell to add that piece")}</div></div><StyleMatrix variants={p.variants} onPick={(v) => add(p, v)} /></div>)}

        <div data-cf-root="pos-bottom" className="flex min-h-0 flex-1 flex-col gap-2">
        <div className="flex min-h-0 flex-1 gap-2">
        <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-1.5">
        <div ref={stripRef} className="noprint relative z-30 shrink-0 space-y-2">
          <div className="flex flex-wrap items-stretch justify-start gap-2">
            <div className="flex h-[88px] w-[7.25rem] shrink-0 flex-col justify-center gap-1 rounded-2xl border border-line bg-panel px-2.5">
              <span className="whitespace-nowrap text-[11px] font-bold text-mute">{t("رقم الفاتورة", "Invoice")}</span>
              <span className="num truncate text-[14px] font-black leading-6 tracking-tight text-ink" data-invoice-number>{done?.number ?? (nextNo || "…")}</span>
            </div>
            <div className="flex h-[88px] w-[7.5rem] shrink-0 flex-col items-center justify-center gap-1 rounded-2xl border border-line bg-panel px-3" data-cashier>
              <span className="whitespace-nowrap text-[11px] font-bold text-mute">{t("الكاشير", "Cashier")}</span>
              <span aria-hidden="true" className="grid h-[20px] w-[20px] shrink-0 place-items-center rounded-[7px] bg-gradient-to-b from-accent to-accent text-white shadow-[inset_0_1px_0_rgba(255,255,255,.25)]">
                <svg viewBox="0 0 24 24" className="h-[12px] w-[12px]" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round"><circle cx="12" cy="8" r="3.1" /><path d="M5.5 20c0-3.2 2.9-5.3 6.5-5.3s6.5 2.1 6.5 5.3" /></svg>
              </span>
              <span className="flex h-[18px] min-w-0 items-center justify-center gap-1">
                <span className="truncate text-[12px] font-black leading-[18px] text-ink" dir="auto">{whoAmI(me, lang).name}</span>
                <span className="shrink-0 rounded-full bg-panel2 px-1.5 py-0.5 text-[10px] font-bold text-accent">{whoAmI(me, lang).role}</span>
              </span>
            </div>
            <div className="flex h-[88px] w-[17.5rem] min-w-0 shrink-0 items-center gap-2 rounded-2xl border border-line bg-panel px-4">
              <div className="flex min-w-0 flex-1 items-center gap-1.5">
            {!searchOpen && srch === "1" && (
              <button type="button" data-pos-search onClick={openSearch}
                className="flex h-14 min-w-0 flex-1 items-center gap-3 rounded-full border border-line bg-panel px-5 text-start text-[17px] font-bold text-mute shadow-[0_2px_10px_rgba(34,20,134,0.07)] transition hover:border-accent/40 hover:shadow-[0_5px_16px_rgba(34,20,134,0.13)]">
                <svg viewBox="0 0 24 24" className="h-6 w-6 shrink-0 text-accent" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
                <span className="truncate">{t("البحث عن منتج", "Search for a product")}</span>
              </button>
            )}
            {!searchOpen && srch === "2" && (
              <button type="button" data-pos-search onClick={openSearch}
                className="flex h-14 min-w-0 flex-1 items-center gap-3 rounded-2xl border border-line bg-panel2 px-3 text-start shadow-sm transition hover:border-accent/40 hover:bg-panel">
                <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-panel2 text-accent"><svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg></span>
                <span className="min-w-0"><span className="block truncate text-[15px] font-bold text-ink">{t("البحث عن منتج", "Search for a product")}</span><span className="block truncate text-[11px] font-semibold text-mute">{t("بالاسم أو الكود أو الباركود", "By name, code or barcode")}</span></span>
              </button>
            )}
            {!searchOpen && srch === "3" && (
              <button type="button" data-pos-search onClick={openSearch}
                className="flex h-14 min-w-0 flex-1 items-center gap-3 rounded-xl bg-gradient-to-b from-accent to-accent px-5 text-start text-[18px] font-black text-white shadow-[0_6px_16px_rgba(79,35,252,0.28)] transition hover:brightness-110">
                <svg viewBox="0 0 24 24" className="h-6 w-6 shrink-0 text-white/90" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
                <span className="truncate">{t("البحث عن منتج", "Search for a product")}</span>
              </button>
            )}
            {!searchOpen && !["1","2","3"].includes(srch) && (
              <button type="button" data-pos-search onClick={openSearch}
                className="flex h-14 min-w-0 flex-1 items-center gap-3 rounded-full border border-line bg-accent px-5 text-start text-[17px] font-bold text-white shadow-[0_4px_14px_rgba(124,91,166,0.32)] transition hover:bg-accent hover:shadow-[0_6px_18px_rgba(124,91,166,0.4)]">
                <svg viewBox="0 0 24 24" className="h-6 w-6 shrink-0 text-white/95" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
                <span className="truncate">{t("البحث عن منتج", "Search for a product")}</span>
              </button>
            )}
            {searchOpen && <div className="flex min-w-0 flex-1 items-center gap-2 rounded-sm border-2 border-accent/50 bg-panel px-3 shadow-sm focus-within:border-accent">
            <svg viewBox="0 0 24 24" className="h-6 w-6 shrink-0 text-accent" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
            <input ref={search} value={q} onFocus={() => setListOpen(true)} onClick={() => setListOpen(true)} onChange={(e) => { const v = e.target.value; setQ(v); setListOpen(true); const code = latinDigits(v).trim(); if (code.length >= 4 && byBarcode.get(code)) scan(code); }} onKeyDown={(e) => { if (e.key === "Enter") onEnter(); if (e.key === "Escape") { closeSearch(); } }} aria-label="search" autoComplete="off"
              placeholder={t("امسح الباركود أو ابحث بالاسم / الكود ...", "Scan a barcode or search by name / code ...")} className="pos-search h-11 w-full bg-transparent text-lg font-bold text-ink outline-none placeholder:font-semibold" />
            <button onClick={() => { if (q) { setQ(""); search.current?.focus(); } else closeSearch(); }} className="text-2xl leading-none text-mute" aria-label={q ? "clear" : "close-search"} title={q ? t("امسح الكتابة", "Clear") : t("اقفل البحث", "Close search")}>×</button></div>}
            </div>
            
              
              <button type="button" data-st-add onClick={onEnter} title={t("أضف", "Add")} className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-accent text-white"><svg viewBox="0 0 24 24" className="h-7 w-7" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12l5 5 9-10" /></svg></button>
            </div>
            <div className="relative flex h-[72px] shrink-0 flex-col justify-center gap-0.5 rounded-2xl border border-line bg-panel px-2.5">
              <div className="flex items-center gap-1.5">
                <span className="whitespace-nowrap text-xs font-bold text-mute">{t("العميل", "Customer")}</span>
                {isVipCust && <span data-vip-pos className="shrink-0 rounded-full bg-amber-400/25 px-2 py-0.5 text-[10px] font-black text-amber-800">★ VIP {vipPct! > 0 ? `· ${vipPct}%` : ""}</span>}
                <span className="flex min-w-0 items-stretch"><button type="button" data-new-customer onClick={() => { setNewCust({ name: custQ.trim(), phone: "" }); setCustQ(""); setCustOpen(false); }} className="h-6 shrink-0 whitespace-nowrap rounded-e-none rounded-s-lg border border-e-0 border-line bg-accent/15 px-2 text-[10.5px] font-black text-accent">＋ {t("جديد", "New")}</button><input data-cust-search aria-label="cust-search" value={custQ} onChange={(e) => { setCustQ(e.target.value); setCustOpen(true); }} onFocus={() => setCustOpen(true)} placeholder={t("ابحث بالاسم أو التليفون", "Search name or phone")} className="h-6 w-[9.5rem] min-w-0 rounded-s-none rounded-e-lg border border-line bg-panel2 px-2 text-[11.5px] font-bold text-ink outline-none focus:border-accent" /></span>
              </div>
              {newCust ? (
                <div data-new-customer-form className="flex items-center gap-1.5">
                  <input value={newCust.name} onChange={(e) => setNewCust({ ...newCust, name: e.target.value })} placeholder={t("اسم العميل الجديد", "New customer name")} aria-label="new-customer-name" className="h-8 min-w-0 flex-1 rounded-lg border border-line bg-bg px-2 text-[12px] font-bold outline-none focus:border-accent" />
                  <input value={newCust.phone} onChange={(e) => setNewCust({ ...newCust, phone: latinDigits(e.target.value) })} placeholder={t("التليفون", "Phone")} dir="ltr" aria-label="new-customer-phone" className="num h-8 w-[6.5rem] rounded-lg border border-line bg-bg px-2 text-[12px] font-bold outline-none focus:border-accent" />
                  <button type="button" disabled={!newCust.name.trim() || !newCust.phone.trim()} onClick={async () => { try { const c = await api<any>("customers", { method: "POST", body: { name: newCust.name.trim(), phone: newCust.phone.trim() } }); customers.setData([...(customers.data ?? []), c]); setCustomerId(String(c.id)); setNewCust(null); } catch (e) { err(e); } }} className="h-8 shrink-0 rounded-lg bg-accent px-2 text-[11px] font-black text-white disabled:opacity-40">{t("حفظ", "Save")}</button>
                  <button type="button" onClick={() => setNewCust(null)} className="shrink-0 text-lg leading-none text-mute">×</button>
                </div>
              ) : custObj ? (
                <div className="flex items-center gap-1.5" data-cust-fields>
                  <input value={custObj ? custObj.name : customerName} disabled={!!custObj} onChange={(e) => setCustomerName(e.target.value)} placeholder={t("اسم العميل", "Customer name")} aria-label="customer-name" className="h-7 min-w-0 flex-1 rounded-lg border border-line bg-bg px-2 text-[12px] font-bold outline-none focus:border-accent disabled:opacity-70" />
                  <input value={custObj ? (custObj.phone ?? "") : customerPhone} disabled={!!custObj} onChange={(e) => setCustomerPhone(latinDigits(e.target.value))} placeholder={t("التليفون", "Phone")} dir="ltr" aria-label="customer-phone" className="num h-7 w-[6.5rem] rounded-lg border border-line bg-bg px-2 text-[12px] font-bold outline-none focus:border-accent disabled:opacity-70" />
                </div>
              ) : null}
              {custOpen && custQ.trim() !== "" && (customers.data ?? []).filter((c) => (c.name || "").includes(custQ.trim()) || latinDigits(c.phone ?? "").includes(latinDigits(custQ).trim())).length > 0 && (
                <div className="absolute end-0 top-full z-40 mt-1 max-h-64 w-[19rem] overflow-y-auto rounded-xl border border-line bg-panel p-1 shadow-2xl" data-cust-results>
                  {(customers.data ?? []).filter((c) => (c.name || "").includes(custQ.trim()) || latinDigits(c.phone ?? "").includes(latinDigits(custQ).trim())).slice(0, 8).map((c) => (
                    <button key={c.id} type="button" onClick={() => { setCustomerId(String(c.id)); setCustQ(""); setCustOpen(false); }} className="flex w-full items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-start text-[13px] font-bold hover:bg-accent/10">
                      <span className="truncate">{c.name}</span><span className="num shrink-0 text-[11px] text-mute" dir="ltr">{c.phone ?? ""}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          {listOpen && <div role="listbox" data-search-results aria-label="items" className="noprint absolute inset-x-0 top-full z-40 mt-1 flex max-h-[62vh] min-h-0 flex-col overflow-y-auto border-2 border-line bg-panel shadow-2xl">
            <div className={cx(listCols, "sticky top-0 z-10 border-b border-line bg-panel2 py-0.5 text-[11px] font-bold text-ink/85")}>
              <span className="px-1">{t("نتايج البحث", "Search results")} <span className="num font-normal text-mute">({shown.length} {t("صنف", "items")})</span></span>{showWs && <span className="px-1 text-center">{t("جملة", "Wholesale")}</span>}<span className="px-1 text-center">{t("البيع", "Retail")}</span><span className="px-1 text-center">{t("أعلى", "Highest")}</span><span className="px-1 text-center">{t("أدنى", "Lowest")}</span><span className="px-1 text-center">{t("المتاح", "Qty")}</span></div>
            {cat.loading && !products.length ? <div className="p-6 text-center text-neutral-500">...</div> : shown.length === 0 ? <>
              {askNew && <div data-new-item-ask className="flex flex-wrap items-center gap-2 border-b border-line bg-panel2 px-3 py-2 text-[12px] font-black text-ink">
                <span className="min-w-0 flex-1">{t(`الصنف «${qText}» مش موجود. تحب تضيفه كصنف جديد؟`, `Item “${qText}” is not here. Add it as a new item?`)}</span>
                <button type="button" data-new-item-yes onClick={() => setNewIt({ name: qText, brand: "", colors: "", sizes: "", retail: "", cost: "" })} className="rounded bg-accent px-3 py-1 text-white">{t("نعم", "Yes")}</button>
                <button type="button" data-new-item-no onClick={() => setNoNew(qText)} className="rounded border border-line bg-panel px-3 py-1">{t("لا", "No")}</button>
              </div>}
              <div className="p-6 text-center text-neutral-500">{t("مفيش نتائج", "No results")}</div></> :
              shown.map((p) => {
                const stock = p.variants.reduce((s2, v) => s2 + n(v.on_hand), 0);
                const rp = p.variants.map((v) => n(v.retail_price)); const rlo = Math.min(...rp), rhi = Math.max(...rp);
                const wp = p.variants.filter((v) => v.wholesale_price != null).map((v) => n(v.wholesale_price)); const wlo = wp.length ? Math.min(...wp) : null, whi = wp.length ? Math.max(...wp) : null;
                const hl = hiLo(p); const cell = "border-s border-line px-1 text-center num";
                return <button key={p.product_id} onMouseDown={(e) => e.preventDefault()} onClick={() => openProduct(p)} disabled={stock <= 0} data-pos-card title={p.code ?? ""}
                  className={cx(listCols, "w-full items-center border-b border-line py-px text-start text-[11px] leading-tight text-ink hover:bg-panel2", stock <= 0 && "opacity-40")}>
                  <span className="truncate px-1 font-bold">{p.name}<BrandTag b={p.brand_name} /></span>
                  {showWs && <span className={cell}>{wlo == null ? "" : wlo === whi ? num(wlo) : `${num(wlo)}-${num(whi!)}`}</span>}
                  <span className={cell}>{rlo === rhi ? num(rlo) : `${num(rlo)}-${num(rhi)}`}</span>
                  <span className={cell}>{num(hl.hi)}</span>
                  <span className={cell}>{hl.lo == null ? "" : num(hl.lo)}</span>
                  <span className="flex justify-center px-0.5"><AvailPill qty={stock} compact /></span></button>;
              })}</div>}
          </div>
        </div>
        {/* Invoice table */}
        <section className="flex min-h-[7rem] min-w-0 flex-1 flex-col overflow-hidden rounded-2xl border border-line bg-panel">
          <div className="min-h-0 flex-1 overflow-auto">
                        <table data-invoice-table className="h-full w-full table-fixed text-sm [&>tbody>tr]:h-[40px] [&>tbody>tr]:border-b-2 [&>tbody>tr]:border-line [&>thead>tr>th]:border-s [&>thead>tr>th]:border-line [&>thead>tr>th:first-child]:border-s-0 [&>tbody>tr>td]:border-s [&>tbody>tr>td]:border-line [&>tbody>tr>td:first-child]:border-s-0">
              <colgroup><col style={{ width: "1.9rem" }} /><col /><col style={{ width: "3.4rem" }} /><col style={{ width: "3.0rem" }} /><col style={{ width: "3.0rem" }} /><col style={{ width: "3.3rem" }} /><col style={{ width: "3.3rem" }} /><col style={{ width: "3.9rem" }} /><col style={{ width: "4.0rem" }} /><col style={{ width: "3.5rem" }} /><col style={{ width: "3.5rem" }} /><col style={{ width: "3.9rem" }} /><col style={{ width: "4.2rem" }} /><col style={{ width: "2.75rem" }} /></colgroup>
              <thead className="sticky top-0 z-10 text-ink [&>tr>th]:bg-panel2 [&>tr>th]:text-mute [&>tr>th]:border-line"><tr>
                <th className="px-1 py-2 text-center text-sm font-bold">#</th><th className="px-1 py-2 text-start text-sm font-bold">{t("الصنف", "Item")}</th><th className="overflow-hidden whitespace-nowrap px-1 py-2 text-center text-[13px] font-bold">{t("المقاس", "Size")}</th><th className="overflow-hidden whitespace-nowrap px-1 py-2 text-center text-[13px] font-bold">{t("اللون", "Colour")}</th><th className="overflow-hidden whitespace-nowrap px-0.5 py-2 text-center text-[12.5px] font-bold">{t("وحدة", "Unit")}</th><th className="overflow-hidden whitespace-nowrap border-s border-line px-1 py-2 text-center text-[13px] font-bold">{t("المتاح", "Stock")}</th><th className="overflow-hidden whitespace-nowrap px-0.5 py-2 text-center text-[13px] font-bold">{t("الكمية", "Qty")}</th><th className="overflow-hidden px-0.5 py-2 text-center text-[12.5px] font-bold leading-tight">{t("سعر القطعة", "Unit price")}</th><th className="overflow-hidden whitespace-nowrap px-0.5 py-2 text-center text-[13px] font-bold">{t("الإجمالي", "Total")}</th><th className="overflow-hidden px-0.5 py-2 text-center text-[11.5px] font-bold leading-tight">{t("أعلى بيع", "Max")}</th><th className="overflow-hidden px-0.5 py-2 text-center text-[11.5px] font-bold leading-tight">{t("أقل بيع", "Min")}</th><th className="overflow-hidden whitespace-nowrap px-0.5 py-2 text-center text-[13px] font-bold">{t("خصم", "Disc")}</th><th className="overflow-hidden whitespace-nowrap px-0.5 py-2 text-center text-[13px] font-bold">{t("النهائي", "Final")}</th><th className="px-0.5 py-2" /></tr></thead>
              <tbody className="divide-y divide-line">
                {lines.length === 0 && <tr><td colSpan={14} className="py-10 text-center text-mute">{t("امسح باركود أو اكتب اسم صنف في الخانة اللي فوق", "Scan a barcode or type an item name in the box above")}</td></tr>}
                {lines.map((l, i) => {
                  const hlp = hiLo(l.p); const loR = l.v.min_price != null ? n(l.v.min_price) : hlp.lo; const hiR = hlp.hi;
                  const low = loR != null && netU(l) * ratio < loR - 0.005;
                  const high = hiR > 0 && netU(l) * ratio > hiR + 0.005;
                  return <tr key={l.v.variant_id} data-line data-sel={l.v.variant_id === lastId ? "1" : "0"} className={l.v.variant_id === lastId ? "bg-accent/20" : ""} onClick={() => setLastId(l.v.variant_id)}>
                    <td className="num px-1 py-0.5 text-center text-sm">{i + 1}</td>
                    <td className="overflow-hidden px-1 py-0.5"><div className="flex items-center gap-1"><div className="truncate text-[15px] font-extrabold leading-tight" title={l.p.name}>{l.p.name}</div><PosTypeFields line={l} onSet={(k, v) => setTf(l.v.variant_id, k, v)} />{l.phone && <span data-line-phone title={t("الباركود ده جه من الموبايل", "This line came from the phone")} className="shrink-0 rounded-md bg-accent/15 px-1 py-px text-[10px] font-black text-accent">{t("موبايل", "Phone")}</span>}</div></td>
                    <td className="px-0.5 py-0.5 text-center" data-size>{(() => { const opts = l.p.variants.filter((x) => (x.color_name ?? "") === (l.v.color_name ?? "") && (x.variant_id === l.v.variant_id || n(x.on_hand) >= l.qty)); return opts.length > 1 ? <select data-swap-size value={l.v.variant_id} onClick={(e) => e.stopPropagation()} onChange={(e) => { const nv = l.p.variants.find((x) => x.variant_id === Number(e.target.value)); if (nv) swapLine(l.v.variant_id, nv); }} aria-label={t("غيّر المقاس", "Change size")} title={t("غيّر المقاس", "Change size")} className="num w-full cursor-pointer appearance-none rounded-lg border border-transparent bg-transparent py-0.5 text-center text-[13px] font-bold text-ink outline-none hover:border-line focus:border-accent focus:bg-panel">{opts.map((x) => <option key={x.variant_id} value={x.variant_id}>{x.size_name || "—"}</option>)}</select> : <div className="num truncate text-[13px] font-bold">{l.v.size_name || "—"}</div>; })()}</td>
                    <td className="px-0.5 py-0.5 text-center" data-color>{(() => { const opts = l.p.variants.filter((x) => (x.size_name ?? "") === (l.v.size_name ?? "") && (x.variant_id === l.v.variant_id || n(x.on_hand) >= l.qty)); return opts.length > 1 ? <select data-swap-color value={l.v.variant_id} onClick={(e) => e.stopPropagation()} onChange={(e) => { const nv = l.p.variants.find((x) => x.variant_id === Number(e.target.value)); if (nv) swapLine(l.v.variant_id, nv); }} aria-label={t("غيّر اللون", "Change colour")} title={t("غيّر اللون", "Change colour")} className="w-full cursor-pointer appearance-none rounded-lg border border-transparent bg-transparent py-0.5 text-center text-[13px] font-bold text-ink outline-none hover:border-line focus:border-accent focus:bg-panel">{opts.map((x) => <option key={x.variant_id} value={x.variant_id}>{x.color_name ? colorName(x.color_name, lang) : "—"}</option>)}</select> : <div className="truncate text-[13px] font-bold" title={l.v.color_name ? colorName(l.v.color_name, lang) : ""}>{l.v.color_name ? colorName(l.v.color_name, lang) : "—"}</div>; })()}</td>
                    <td className="whitespace-nowrap px-0.5 py-0.5 text-center text-[12px]">{t("قطعة", "pc")}</td>
                    <td className="num overflow-hidden whitespace-nowrap border-s border-line px-1 py-0.5 text-center text-[13.5px] font-bold">{num(n(l.v.on_hand))}</td>
                    <td className="px-0.5 py-0.5"><QtyBox key={l.v.variant_id + ":" + l.qty + ":" + bump} q={l.qty} onSet={(x) => setQtyTo(l.v.variant_id, x)} /></td>
                    <td className="px-0.5 py-0.5"><input value={l.price} onChange={(e) => setPrice(l.v.variant_id, e.target.value)} onFocus={(e) => { const el = e.target; setTimeout(() => el.select(), 0); }} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); (e.target as HTMLInputElement).blur(); if (loR != null && netU(l) * ratio < loR - 0.005) setStLow({ p: l.p, v: l.v, keep: false, ack: true, price: n(l.price) }); } }} inputMode="decimal" dir="ltr" aria-label={t("سعر البيع", "Sale price")} data-line-range={`${loR ?? ""}|${hiR ?? ""}`}
                      className={cx("num h-8 w-full rounded-xl border border-transparent bg-transparent px-1 text-center text-[15px] font-bold outline-none transition hover:border-line focus:border-accent focus:bg-panel", low || high ? "text-bad" : "text-ink")} /></td>
                    <td className="num overflow-hidden whitespace-nowrap px-0.5 py-0.5 text-center text-[14px] font-black text-ink" data-line-gross>{num(l.qty * n(l.price))}</td>
                    <td className="num overflow-hidden whitespace-nowrap px-0.5 py-0.5 text-center text-[13px] font-black text-ink" title={t("البيع بأعلى سعر", "Sell at the highest price")}>{hiR ? num(hiR) : "—"}</td>
                    <td className="num overflow-hidden whitespace-nowrap px-0.5 py-0.5 text-center text-[13px] font-black text-accent" title={t("البيع بأقل سعر", "Sell at the lowest price")}>{loR == null ? "—" : num(loR)}</td>
                    
                    
                    <td className="px-0.5 py-0.5" data-line-disc><div className="flex items-center gap-0 rounded-xl border border-transparent transition hover:border-line focus-within:border-accent focus-within:bg-panel">
                      <input value={l.ld} onChange={(e) => setLd(l.v.variant_id, e.target.value)} onFocus={(e) => { const el = e.target; setTimeout(() => el.select(), 0); }} onMouseUp={(e) => e.preventDefault()} inputMode="decimal" dir="ltr" placeholder="0" aria-label={t("خصم القطعة", "Line discount")} title={t("خصم على القطعة دي", "Discount on this item")}
                        className={cx("num h-8 w-full min-w-0 rounded-xl bg-transparent px-0.5 text-center text-[14px] font-bold outline-none placeholder:text-mute/60", n(l.ld) > 0 ? "text-[rgb(var(--warn))]" : "text-ink")} />
                      <button onClick={(e) => { e.stopPropagation(); toggleLm(l.v.variant_id); }} aria-label="line-discount-mode" title={t("غيّر بين نسبة ومبلغ", "Switch percent / amount")} className="shrink-0 pe-0.5 text-[10px] font-black text-mute/70">{l.lm === "pct" ? "%" : t("م", "A")}</button></div></td>
                    <td className="num overflow-hidden whitespace-nowrap px-0.5 py-0.5 text-center text-[16px] font-black" data-line-net>{num(l.qty * netU(l))}{n(l.ld) > 0 && <div className="text-[10px] font-bold leading-none text-[rgb(var(--warn))]">−{num(r2((n(l.price) - netU(l)) * l.qty))}</div>}</td>
                    <td className="px-0.5 py-0.5 text-center"><button onClick={(e) => { e.stopPropagation(); setQty(l.v.variant_id, -l.qty); }} aria-label="remove" data-del title={t("شيل السطر", "Remove the line")} className="mx-auto grid h-8 w-8 place-items-center rounded-md text-mute transition hover:text-accent"><svg viewBox="0 0 24 24" className="h-[16px] w-[16px]" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"><path d="M4 7h16M9 7V5h6v2M6 7l1 13h10l1-13M10 11v6M14 11v6" /></svg></button></td></tr>;
                })}<tr aria-hidden="true" style={{ height: "100%" }}><td colSpan={14} /></tr></tbody></table></div>
        {/* An empty invoice must not print three zeros right under the product list: the footer
            only exists once there is something to total. */}
        {lines.length > 0 && <table className="w-full shrink-0 table-fixed text-sm [&>tfoot>tr>td]:border-s [&>tfoot>tr>td]:border-line [&>tfoot>tr>td:first-child]:border-s-0"><colgroup><col style={{ width: "1.9rem" }} /><col /><col style={{ width: "3.4rem" }} /><col style={{ width: "3.0rem" }} /><col style={{ width: "3.0rem" }} /><col style={{ width: "3.3rem" }} /><col style={{ width: "3.3rem" }} /><col style={{ width: "3.9rem" }} /><col style={{ width: "4.0rem" }} /><col style={{ width: "3.5rem" }} /><col style={{ width: "3.5rem" }} /><col style={{ width: "3.9rem" }} /><col style={{ width: "4.2rem" }} /><col style={{ width: "2.75rem" }} /></colgroup><tfoot data-lines-footer className="sticky bottom-0 bg-panel2 text-sm font-black"><tr><td colSpan={6} className="px-2 py-1 text-end">{t("الإجمالي", "Total")}</td><td className="num px-1 py-1 text-center">{lines.reduce((a, l) => a + l.qty, 0)}</td><td /><td className="num px-1 py-1 text-center">{num(subtotal)}</td><td /><td /><td /><td className="num px-1 py-1 text-center">{num(subtotal)}</td><td /></tr></tfoot></table>}
        </section>

        <div className="noprint flex shrink-0 flex-wrap items-center gap-x-5 gap-y-0 bg-panel2 px-2 py-0.5 text-sm font-bold" data-price-info>
          {(() => { const sl = lines.find((x) => x.v.variant_id === lastId) ?? lines[lines.length - 1]; const f = (x: number | string | null | undefined) => (x == null || x === "" ? "-" : num(x)); return sl ? <>
            <span className="whitespace-nowrap">{sl.p.name} <span className="font-semibold opacity-70">{[sl.v.size_name, sl.v.color_name && colorName(sl.v.color_name, lang)].filter(Boolean).join(" · ")}</span></span>
            {showWs && <span>{t("جملة", "Wholesale")}: <b className="num" data-info-ws>{f(sl.v.wholesale_price)}</b></span>}
            <span>{t("البيع", "Retail")}: <b className="num" data-info-retail>{f(sl.v.retail_price)}</b></span>
            <span>{t("أعلى بيع", "Highest")}: <b className="num" data-info-hi>{f(hiLo(sl.p).hi)}</b></span>
            <span>{t("أدنى بيع", "Lowest")}: <b className="num" data-info-lo>{f(sl.v.min_price ?? hiLo(sl.p).lo)}</b></span>
            <span>{t("المتاح", "Stock")}: <b className="num">{f(n(sl.v.on_hand))}</b></span></> : <span className="text-mute">{t("اختار صنف عشان تشوف أسعاره (جملة، أعلى، أدنى)", "Select an item to see its prices (wholesale, highest, lowest)")}</span>; })()}
        </div>
        {/* Payment + totals */}
        </div>
        <aside className="noprint flex w-[300px] shrink-0 flex-col gap-2" data-pos-rightcol>
<div className="flex min-h-0 flex-col gap-1 overflow-y-auto" data-panel-body><div className="noprint flex flex-none flex-col items-stretch gap-1 rounded-xl border border-line bg-panel px-3 py-1.5" data-bottom-bar>
          <div className="order-2 flex min-w-0 flex-none flex-col items-stretch gap-1.5">
            <div className="flex items-center justify-between gap-2"><span className="whitespace-nowrap text-[11px] font-bold text-mute">{t("طريقة الدفع", "Payment method")}</span></div>
            {/* آجل طريقة دفع زي الكاش بالظبط: بتختصر الخطوتين — دفعة ٠ دلوقتي والباقي على العميل،
                والعميل إلزامي. الحساب نفسه (1200) هو نفسه بتاع الدفع الجزئي، مش مسار تاني. */}
            <div className="grid grid-cols-5 gap-1.5" data-pay-cards>
              {(methods.data ?? []).slice(0, 3).map((m) => { const on = !credit && pays.length === 1 && pays[0].method === m.code; return <button key={m.code} type="button" onClick={() => { setCredit(false); setPays([{ method: m.code, amount: "" }]); }} className={cx("flex min-h-[32px] items-center justify-center rounded-xl border-2 px-1 py-0.5 text-center text-[10.5px] font-black leading-[1.15]", on ? "border-line bg-panel2 text-ink" : "border-line bg-panel text-mute hover:border-line")}>{lang === "ar" ? m.name_ar : m.name_en}</button>; })}
              <button type="button" data-credit-toggle data-pay-credit={credit ? "on" : "off"} onClick={() => { setCredit(true); setPays([{ method: pays[0]?.method ?? "cash", amount: "" }]); }}
                title={t("آجل: مفيش دفعة دلوقتي، الباقي كله على العميل", "On credit: nothing paid now, the whole amount is owed by the customer")}
                className={cx("flex min-h-[32px] items-center justify-center rounded-xl border-2 px-1 py-0.5 text-center text-[10.5px] font-black leading-[1.15]", credit ? "border-warn bg-warn/15 text-ink" : "border-line bg-panel text-mute hover:border-line")}>{t("آجل", "Credit")}</button>
              <button type="button" data-inst-toggle data-pay-inst={inst ? "on" : "off"} onClick={() => { setInst(!inst); setCredit(false); }}
                title={t("تقسيط: المقدم اللي هتدفعه دلوقتي، والباقي أقساط شهرية", "Instalments: the deposit now, the rest monthly")}
                className={cx("flex min-h-[32px] items-center justify-center rounded-xl border-2 px-1 py-0.5 text-center text-[10.5px] font-black leading-[1.15]", inst ? "border-accent bg-accent/15 text-ink" : "border-line bg-panel text-mute hover:border-line")}>{t("تقسيط", "Instalments")}</button>
            </div>
            {inst && (
              <div className="grid grid-cols-2 gap-1 rounded-xl border border-accent/40 bg-accent/5 p-1.5" data-inst-fields>
                <label className="text-[10.5px] font-bold">{t("عدد الأقساط", "Instalments")}
                  <input dir="ltr" data-inst-months className="mt-0.5 h-7 w-full rounded-lg border border-line bg-panel2 px-1 text-center text-[12px] font-black" value={instMonths} onChange={(e) => setInstMonths(e.target.value)} />
                </label>
                <label className="text-[10.5px] font-bold">{t("أول قسط", "First due")}
                  <DateInput className="mt-0.5 h-7 w-full rounded-lg border border-line bg-panel2 px-1 text-center text-[12px]" value={instFirst} onChange={setInstFirst} />
                </label>
                <label className="text-[10.5px] font-bold">{t("فايدة % (اختياري)", "Interest % (optional)")}
                  <input dir="ltr" data-inst-rate className="mt-0.5 h-7 w-full rounded-lg border border-line bg-panel2 px-1 text-center text-[12px] font-black" value={instRate} onChange={(e) => setInstRate(e.target.value)} placeholder="0" />
                </label>
                <div className="self-end text-[10.5px] font-bold text-mute">{t("المقدم = اللي هتدفعه دلوقتي", "Deposit = what you pay now")}</div>
              </div>
            )}
            {(more || creditEff || pays.length > 1) && <div className="contents">
              {effPays.map((p, i) => (
                <div key={i} className="grid grid-cols-1 gap-1">
                  {<WithIcon code={p.method}><select value={p.method} onChange={(e) => { const v = e.target.value; setPays((x) => (!credit && x.length === 1 && !n(x[0].amount) ? [{ method: v, amount: "" }] : x.map((y, j) => (j === i ? { ...y, method: v } : y)))); }}
                    className="h-8 w-full min-w-0 rounded-lg border-2 border-line bg-panel2 px-2 py-0 text-[13px] font-black text-ink">
                    {(methods.data ?? []).map((m) => <option key={m.code} value={m.code} disabled={usedCodes.includes(m.code) && m.code !== p.method}>{lang === "ar" ? m.name_ar : m.name_en}</option>)}
                    <option value="__new__">{t("أخرى… (اكتب اسمها)", "Other… (type a name)")}</option></select></WithIcon>}
                  {p.method === "__new__" && (
                    <div className="flex items-center gap-1" data-new-method>
                      <input value={newMethod} onChange={(e) => setNewMethod(e.target.value)} placeholder={t("اسم طريقة الدفع", "Payment method name")} aria-label="new-method"
                        className="h-8 min-w-0 flex-1 rounded-lg border border-line bg-panel px-2 text-[12px] font-bold" />
                      <button type="button" data-new-method-save onClick={async () => {
                        const name = newMethod.trim();
                        if (!name) return;
                        try {
                          const made = await api<{ code: string }>("payment-methods", { method: "POST", body: { name } });
                          setNewMethod("");
                          await methods.reload();
                          setPays((x) => x.map((y, j) => (j === i ? { ...y, method: made.code } : y)));
                          toast(t("اتعملت طريقة الدفع بحسابها", "Payment method created with its own account"), "ok");
                        } catch (e) { err(e); }
                      }} className="h-8 shrink-0 rounded-lg bg-accent px-2 text-[11px] font-black text-white">{t("أضف", "Add")}</button>
                    </div>
                  )}
                  {p.method === "vodafone_cash" && <WalletPick list={wl.list} defId={wl.defId} value={p.wallet} onChange={(v) => setPays((x) => x.map((y, j) => (j === i ? { ...y, wallet: v } : y)))} className="w-full min-w-0" />}
                  <div className="flex items-center gap-1">
                    <input value={single0 ? "" : p.amount} placeholder={single0 ? String(total) : "0"} onChange={(e) => editPay(i, latinDigits(e.target.value))}
                      inputMode="decimal" dir="ltr" onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); (e.target as HTMLInputElement).blur(); } }} className="num h-8 min-w-0 flex-1 rounded-lg border border-line bg-panel px-3 py-0.5 text-center text-[15px] font-black text-ink outline-none focus:border-accent" aria-label={mname(p.method)} />
                    {pays.length > 1 && <button onClick={() => setPays((x) => x.filter((_, j) => j !== i))} className="shrink-0 px-1 text-mute hover:text-bad">×</button>}
                    {pays.length > 1 && <button onClick={() => fillRest(i)} className="shrink-0 rounded-sm bg-panel2 px-2 py-1 text-sm font-bold" title={t("املأ الباقي", "Fill the rest")}>=</button>}
                  </div>
                </div>))}
              <div className="flex items-center justify-between gap-2">{(methods.data ?? []).length > pays.length ? <button type="button" onClick={addPay} className="whitespace-nowrap text-[11px] font-bold text-accent underline">{t("＋ طريقة دفع تانية", "+ Another method")}</button> : <span />}<label className="ms-auto flex items-center gap-1 text-[11px] font-bold text-mute"><input type="checkbox" checked={autoPrint} onChange={(e) => { setAutoPrint(e.target.checked); localStorage.setItem("mam_autoprint", e.target.checked ? "1" : "0"); }} />{t("اطبع الفاتورة بعد البيع", "Print invoice after sale")}</label></div>
              {pays.length > 1 && <div className={cx("rounded-sm px-2 py-1 text-center text-sm font-bold", Math.abs(restEff) < 0.005 ? "bg-ok/15 text-ok" : restEff > 0 ? "bg-warn/15 text-warn" : "bg-bad/15 text-bad")}>
                {Math.abs(restEff) < 0.005 ? t("تم تغطية الإجمالي", "Fully covered") : restEff > 0 ? (credit ? t(`متبقي ${num(restEff)} (آجل)`, `Remaining ${num(restEff)} (on account)`) : t(`متبقي ${num(restEff)} — كمّل المبلغ`, `Remaining ${num(restEff)} - complete it`)) : t(`زيادة ${num(-restEff)}`, `Over by ${num(-restEff)}`)}</div>}
              {credit && <div data-credit-terms className="space-y-2 rounded-sm border border-warn/40 bg-warn/10 p-2">
                <div className="num text-center text-sm font-bold text-warn">{t("المتبقي آجل", "Left on credit")}: {num(Math.max(0, restEff))}</div>
                <div className="grid grid-cols-2 gap-2">
                  <label className="text-xs font-semibold text-mute">{t("تاريخ السداد", "Due date")}<DateInput value={dueDate} onChange={setDueDate} aria-label="due-date" className="num mt-1 w-full rounded-sm border border-line bg-bg px-2 py-1.5 text-sm" /></label>
                  <label className="text-xs font-semibold text-mute">{t("ذكّرني كل (يوم)", "Remind every (days)")}<input value={remindN} onChange={(e) => setRemindN(latinDigits(e.target.value).replace(/[^0-9]/g, ""))} inputMode="numeric" dir="ltr" aria-label="remind-days" className="num mt-1 w-full rounded-sm border border-line bg-bg px-2 py-1.5 text-center text-sm font-bold" /></label></div>
                <div className="text-[11px] text-mute">{t("التذكير بيظهر في الرئيسية وجرس التنبيهات وشاشة الآجل.", "Reminders show on Home, the bell and the Credit screen.")}</div></div>}
            </div>}
            {problemEff && lines.length > 0 && <div className="text-center text-xs font-semibold text-warn">{problemEff}</div>}
          </div>
          <div className="order-1 shrink-0 rounded-xl border border-line bg-panel2 px-3 py-2 shadow-sm" data-totals-box>
            <div className="flex items-center justify-between gap-2">
              <span className="whitespace-nowrap text-[12px] font-bold text-mute">{t("المجموع الفرعي", "Subtotal")}</span>
              <span className="num text-base font-black leading-6 text-ink">{num(subtotal)}</span>
            </div>
            {lineDiscTotal > 0 && <div className="flex items-center justify-between gap-2"><span className="whitespace-nowrap text-[11px] text-mute">{t("خصم أصناف", "Item discount")}</span><span className="num text-[11px] text-mute">{num(lineDiscTotal)}</span></div>}
            <div className="mt-1 flex items-center justify-between gap-2">
              <span className="whitespace-nowrap text-[11px] font-bold text-mute">{t("الخصم الكلي", "Total discount")}{discMode === "pct" && disc > 0 && <span className="num ms-1">={num(disc)}</span>}</span>
              <span className="flex items-center gap-1"><input value={discount} onChange={(e) => setDiscount(latinDigits(e.target.value))} inputMode="decimal" dir="ltr" placeholder="0" aria-label={t("خصم", "Discount")} onFocus={(e) => { const el = e.target; setTimeout(() => el.select(), 0); }} onMouseUp={(e) => e.preventDefault()} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); (e.target as HTMLInputElement).blur(); } }} className="num h-7 w-16 rounded-lg border border-line bg-bg px-1 text-center text-sm font-black text-ink outline-none placeholder:text-mute" />
                <button onClick={() => setDiscMode(discMode === "amt" ? "pct" : "amt")} aria-label="discount-mode" title={t("غيّر بين مبلغ ونسبة", "Switch amount / percent")} className="h-7 rounded-lg border border-line bg-panel px-2 text-[11px] font-black text-ink">{discMode === "pct" ? "%" : t("مبلغ", "Amt")}</button></span>
            </div>
            <div className="mt-1.5 flex items-center justify-between gap-2 border-t border-line pt-1">
              <span className="whitespace-nowrap text-[13px] font-bold text-ink">{t("الإجمالي النهائي", "Grand total")}</span>
              <span className="num text-2xl font-black leading-8 text-accent" data-grand-total>{num(total)}</span>
            </div>
          </div>
        </div></div>
                
        <button data-complete-big disabled={busy || !!problemEff || total <= 0 || (pays.length > 1 && Math.abs(restEff) > 0.005)} onClick={() => (below.length ? setConfirm(true) : submitEff())} className="mt-auto flex h-11 shrink-0 items-center justify-center gap-2 rounded-xl bg-accent px-3 text-[17px] font-black text-white shadow disabled:opacity-40">{t("إتمام البيع","Complete sale")}</button>
        </aside>
        </div>
        <div className="noprint flex h-10 shrink-0 flex-wrap items-center gap-1.5 rounded-xl bg-panel2 px-1.5" data-action-bar>
          <label className="flex h-8 shrink-0 items-center gap-1 rounded-lg bg-panel/15 px-2 text-[11px] font-bold text-white"><span>{t("الكمية", "Qty")}</span><input data-st-qty value={stQty} onChange={(e) => setStQty(latinDigits(e.target.value).replace(/[^0-9]/g, ""))} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); commitQuick(); } }} inputMode="numeric" dir="ltr" placeholder="1" aria-label="st-qty" className="num h-6 w-10 rounded bg-panel px-1 text-center text-sm font-black text-ink outline-none" /></label>
          <label className="flex h-8 shrink-0 items-center gap-1 rounded-lg bg-panel/15 px-2 text-[11px] font-bold text-white"><span>{t("سعر البيع", "Price")}</span><input ref={stPriceRef} data-st-price value={stPrice} onChange={(e) => setStPrice(latinDigits(e.target.value))} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); commitQuick(); } }} inputMode="decimal" dir="ltr" placeholder={t("تلقائي", "auto")} aria-label="st-price" className="num h-6 w-16 rounded bg-panel px-1 text-center text-sm font-black text-ink outline-none" /></label>
          <label className="flex h-8 w-[16rem] shrink-0 items-center gap-1 rounded-lg bg-panel/15 px-2 text-[11px] font-bold text-white"><span className="shrink-0">{t("ملاحظات", "Notes")}</span><textarea aria-label="invoice-note" value={note} onChange={(e) => setNote(e.target.value)} rows={1} maxLength={500} placeholder={t("ملاحظة على الفاتورة", "Invoice note")} className="h-6 min-w-0 flex-1 resize-none rounded bg-panel px-1 py-0.5 text-[11px] font-bold text-ink outline-none placeholder:text-mute" /></label>
          
          
          
          <button data-cancel-invoice onClick={() => setAskCancel(true)} disabled={!lines.length} className="rounded-sm bg-panel/10 px-3 py-1.5 text-sm font-bold text-white hover:bg-panel/20 disabled:opacity-40">✕ {t("حذف الفاتورة", "Delete invoice")}</button>
        </div>
        
        </div>
      </div>
      </div>

      {/* anything sent from the phone waits in the laptop's own queue: while this screen is open it
          is read here and lands through the same path as the hardware scanner, marked as phone */}
      <PhoneScanFeed />

      {/* the scanner's landing spot: invisible, always focused while the search is closed */}
      <input ref={capture} data-scan-capture aria-label="scan-capture" autoComplete="off" tabIndex={-1}
        className="pointer-events-none fixed bottom-0 start-0 h-px w-px opacity-0"
        onKeyDown={(e) => {
          if (e.key !== "Enter") return;
          const v = e.currentTarget.value;
          e.currentTarget.value = "";
          e.preventDefault();
          if (v.trim()) scan(v);
        }}
        onChange={(e) => {
          /* most scanners end with Enter, but not all of them: a burst of characters that matches a
             barcode exactly is committed 90ms after it stops typing, so a scan never needs a key press */
          const el = e.currentTarget;
          const v = el.value;
          if (scanTimer.current) clearTimeout(scanTimer.current);
          scanTimer.current = setTimeout(() => {
            const code = latinDigits(v).trim();
            if (code && byBarcode.get(code)) { el.value = ""; scan(code); }
          }, 90);
        }} />

      <Modal open={!!leaveTo} onClose={() => setLeaveTo(null)} title={t("في بيانات مش متحفظة", "Unsaved data")}>
        <div className="space-y-4" data-sales-leave-warn>
          <div className="text-base font-black text-ink">{t(`في بيانات مش متحفظة — متأكد إنك عايز تقفل الصفحة؟ (${lines.length} ${lines.length === 1 ? "صنف" : lines.length === 2 ? "صنفين" : lines.length <= 10 ? "أصناف" : "صنف"} في الفاتورة)`, `There is unsaved data — are you sure you want to leave? (${lines.length} item${lines.length === 1 ? "" : "s"} in the invoice)`)}</div>
          <div className="text-sm text-mute">{t("لو خرجت دلوقتي الفاتورة هتتمسح من الشاشة ومش هتتسجل.", "If you leave now the invoice is cleared and nothing is saved.")}</div>
          <div className="flex gap-2">
            <button type="button" data-sales-leave-yes onClick={leaveNow} className="flex-1 rounded-xl border-2 border-line bg-panel px-3 py-2.5 text-sm font-black text-ink hover:bg-panel2">{t("نعم", "Yes")}</button>
            <button type="button" data-sales-leave-no autoFocus onClick={() => setLeaveTo(null)} className="flex-1 rounded-xl bg-accent px-3 py-2.5 text-sm font-black text-white shadow">{t("لا", "No")}</button>
          </div>
        </div>
      </Modal>
      <Modal open={askCancel} onClose={() => setAskCancel(false)} title={t("إلغاء الفاتورة", "Cancel invoice")}>
        <div className="space-y-4" data-cancel-confirm><div className="text-base font-bold">{t("متأكد إنك عايز تلغي الفاتورة دي؟", "Are you sure you want to cancel this invoice?")}</div><div className="text-sm text-mute">{t("كل الأصناف اللي فيها هتتمسح من الشاشة.", "All items on it will be cleared from the screen.")}</div>
          <div className="flex justify-end gap-2"><Btn kind="ghost" onClick={() => setAskCancel(false)}>{t("لا، رجوع", "No, go back")}</Btn><Btn kind="danger" data-cancel-yes onClick={clearInvoice}>{t("نعم، إلغاء الفاتورة", "Yes, cancel invoice")}</Btn></div></div>
      </Modal>
      {pick && <VariantPicker product={pick} cartQty={(id) => lines.find((l) => l.v.variant_id === id)?.qty ?? 0}
        onCancel={() => { setPick(null); setSearchOpen(false); setListOpen(false); focusCapture(); }} onAdd={(picks) => addMany(pick, picks)} />}

      <Modal open={holdsOpen} onClose={() => setHoldsOpen(false)} title={t("الفواتير المعلّقة", "Held invoices")}>
        {holds.length === 0 ? <div className="py-6 text-center text-sm text-mute">{t("مفيش فواتير معلّقة", "No held invoices")}</div> : (
          <div className="max-h-[60vh] space-y-2 overflow-y-auto">
            {holds.map((h) => (
              <div key={h.id} className="flex items-center justify-between gap-3 rounded-xl border border-line bg-panel px-3 py-2">
                <div className="min-w-0">
                  <div className="truncate text-sm font-black">{h.customerName || t("بدون عميل", "No customer")}</div>
                  <div className="text-[11px] font-bold text-mute">{h.lines?.length ?? 0} {t("صنف", "items")} · {new Date(h.ts).toLocaleString(lang === "ar" ? "ar-EG-u-nu-latn" : "en-GB", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" })}</div>
                </div>
                <div className="num shrink-0 text-base font-black">{num(h.total ?? (h.lines ?? []).reduce((a: number, l: any) => a + Number(l.qty) * n(l.price), 0))}</div>
                <button type="button" onClick={() => resumeHold(h)} className="shrink-0 rounded-lg bg-accent px-3 py-1.5 text-xs font-black text-white">{t("استكمال", "Resume")}</button>
                <button type="button" title={t("إلغاء البيعة وفك الحجز", "Cancel the sale and release its stock")} onClick={() => cancelHold(String(h.id))} className="shrink-0 text-lg leading-none text-bad">×</button>
              </div>
            ))}
          </div>
        )}
      </Modal>
      <Modal open={!!stLow} onClose={cancelLow} center tone="bad" glass title={t("تنبيه: سعر أقل من الحد الأدنى", "Warning: price below the lowest")}>
        {stLow && <div className="space-y-4" data-low-confirm onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); commitLow(); } }}>
          <div className="relative flex items-center justify-center rounded-xl bg-bad px-3 py-2 text-white">
            <svg viewBox="0 0 24 24" className="absolute start-3 top-1/2 h-6 w-6 -translate-y-1/2" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 3 2.5 20h19L12 3z" /><path d="M12 9v5" /><path d="M12 17.2v.1" /></svg>
            <span className="text-sm font-black">{t("تحذير", "Warning")}</span>
          </div>
          <div className="text-lg font-black leading-7 text-ink">{t("هل انت متأكد من بيع هذا الصنف بسعر أقل من الحد الأدنى المسموح؟", "Are you sure you want to sell this item below its lowest allowed price?")}</div>
          <div className="rounded-xl border border-line bg-[rgb(var(--panel)/0.92)] px-3 py-2.5">
            <div className="mb-1 text-sm font-extrabold">{stLow.p.name}</div>
            <div className="flex items-center justify-between gap-2 text-[13px] font-bold"><span className="text-ink/75">{t("الحد الأدنى المسموح", "Lowest allowed")}</span><span className="num font-black text-[rgb(var(--ok))]">{num(n(stLow.v.min_price ?? 0))}</span></div>
            <div className="mt-0.5 flex items-center justify-between gap-2 text-[13px] font-bold"><span className="text-ink/75">{t("السعر الذي أدخلته", "Price you entered")}</span><span className="num text-bad">{num(stLow.price ?? (n(stPrice) || 0))}</span></div>
          </div>
          <div className="text-center text-xs font-bold text-mute">{t("لو وافقت، الصنف هيتضاف والفاتورة هتتحفظ بالسعر ده عادي.", "If you agree, the item is added and the invoice saves at this price.")}</div>
          <div className="flex gap-2">
            <button data-low-yes autoFocus onClick={commitLow} className="flex-1 rounded-xl bg-bad px-3 py-2.5 text-base font-black text-white shadow-sm hover:brightness-110">{t("موافق", "OK")}</button>
            <button data-low-no onClick={cancelLow} className="flex-1 rounded-xl border-2 border-line bg-panel px-3 py-2.5 text-base font-black text-ink hover:bg-panel2">{t("لا", "No")}</button>
          </div>
        </div>}
      </Modal>
      <Modal open={confirm} onClose={() => setConfirm(false)} center tone="bad" glass title={t("تنبيه: سعر أقل من الحد الأدنى", "Warning: price below the lowest")}>
        <div className="space-y-4" data-low-final onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); submitEff(); } }}>
          <div className="relative flex items-center justify-center rounded-xl bg-bad px-3 py-2 text-white">
            <svg viewBox="0 0 24 24" className="absolute start-3 top-1/2 h-6 w-6 -translate-y-1/2" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 3 2.5 20h19L12 3z" /><path d="M12 9v5" /><path d="M12 17.2v.1" /></svg>
            <span className="text-sm font-black">{t("تحذير", "Warning")}</span>
          </div>
          <div className="text-lg font-black leading-7 text-ink">{t("في سطور بسعر أقل من الحد الأدنى المسموح. لو وافقت، الفاتورة هتتحفظ بالسعر ده عادي.", "Some lines are below the lowest allowed price. If you agree, the invoice saves at this price.")}</div>
          <div className="space-y-1.5">{below.map((l) => <div key={l.v.variant_id} data-low-line className="rounded-xl border border-line bg-[rgb(var(--panel)/0.92)] px-3 py-2.5">
            <div className="mb-1 text-sm font-extrabold">{l.p.name}<span className="ms-1 text-[11.5px] font-bold text-ink/55">{[l.v.size_name, l.v.color_name].filter(Boolean).join(" / ")}</span></div>
            <div className="flex items-center justify-between gap-2 text-[13px] font-bold"><span className="text-ink/75">{t("الحد الأدنى المسموح", "Lowest allowed")}</span><span className="num font-black text-[rgb(var(--ok))]">{num(n(l.v.min_price))}</span></div>
            <div className="mt-0.5 flex items-center justify-between gap-2 text-[13px] font-bold"><span className="text-ink/75">{t("السعر اللي هيتحفظ", "Price that will be saved")}</span><span className="num text-bad">{num(r2(netU(l) * ratio))}</span></div>
          </div>)}</div>
          <div className="flex gap-2">
            <button data-low-yes autoFocus onClick={submitEff} className="flex-1 rounded-xl bg-bad px-3 py-2.5 text-base font-black text-white shadow-sm hover:brightness-110">{t("موافق", "OK")}</button>
            <button data-low-no onClick={() => setConfirm(false)} className="flex-1 rounded-xl border-2 border-line bg-panel px-3 py-2.5 text-base font-black text-ink hover:bg-panel2">{t("لا", "No")}</button>
          </div>
        </div>
      </Modal>

      <Modal open={!!newIt} onClose={() => setNewIt(null)} title={t("صنف جديد", "New item")}>
        {newIt && <div className="space-y-2">
          <Field label={t("اسم الصنف", "Item name")}><Input value={newIt.name} onChange={(e) => setNewIt({ ...newIt, name: e.target.value })} autoFocus /></Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label={t("البراند", "Brand")}><Input value={newIt.brand} onChange={(e) => setNewIt({ ...newIt, brand: e.target.value })} /></Field>
            <Field label={t("سعر البيع", "Retail price")}><Input dir="ltr" inputMode="decimal" value={newIt.retail} onChange={(e) => setNewIt({ ...newIt, retail: latinDigits(e.target.value) })} /></Field>
            <Field label={t("الألوان (بفاصلة)", "Colours (comma)")}><Input value={newIt.colors} onChange={(e) => setNewIt({ ...newIt, colors: e.target.value })} placeholder={t("احمر، اسود", "Red, black")} /></Field>
            <Field label={t("المقاسات (بفاصلة)", "Sizes (comma)")}><Input dir="ltr" value={newIt.sizes} onChange={(e) => setNewIt({ ...newIt, sizes: e.target.value })} placeholder="S, M, L" /></Field>
            <Field label={t("سعر الجملة (اختياري)", "Cost (optional)")}><Input dir="ltr" inputMode="decimal" value={newIt.cost} onChange={(e) => setNewIt({ ...newIt, cost: latinDigits(e.target.value) })} /></Field>
          </div>
          <div className="text-xs font-bold text-mute">{t("الصنف الجديد بيتعمل من غير مخزون؛ ضيف الكمية من فاتورة شراء الأول.", "A new item starts with no stock; add the quantity from a purchase invoice first.")}</div>
          <div className="flex gap-2"><Btn className="flex-1" disabled={savingNew || !newIt.name.trim() || n(newIt.retail) <= 0} onClick={saveNewItem}>{t("حفظ الصنف", "Save item")}</Btn><Btn kind="ghost" onClick={() => setNewIt(null)}>{t("إلغاء", "Cancel")}</Btn></div>
        </div>}
      </Modal>

      <Modal open={!!done} onClose={() => { setDone(null); loadNextNo(); }} title={t("تم البيع", "Sale complete")}>
        {done && <div className="space-y-3 text-center"><div className="text-4xl">✓</div><div className="font-bold">{done.number}</div>
          <div className="num text-3xl font-black text-accent">{money(done.total)}</div>
          {n(done.balance_due) > 0 && <Badge kind="warn">{t(`آجل ${num(done.balance_due)}`, `On account ${num(done.balance_due)}`)}</Badge>}
          <div className="flex gap-2"><Btn className="flex-1" onClick={() => window.open(`/print/sales/${done.id}`, "_blank")}>{t("طباعة الفاتورة", "Print invoice")}</Btn><Btn kind="ghost" className="flex-1" onClick={() => setDone(null)}>{t("فاتورة جديدة", "New sale")}</Btn></div></div>}
      </Modal>
      {lossModal}
    </div>);
}


/** حقول النوع على سطر الكاشير: سيريال/IMEI للموبايلات والأجهزة، دفعة/صلاحية للصيدلية.
 *  المقاس واللون أصلاً في أعمدة السطر، والسيارة نفسها هي الصنف اللي بيتاخد. */
function PosTypeFields({ line, onSet }: { line: { tf?: Record<string, string> }; onSet: (k: string, v: string) => void }) {
  const { t } = useApp();
  // بالنوع مش بالوحدة: السيريال بيظهر لما النشاط نفسه موبايلات/أجهزة.
  const type = useIndustryType();
  const tf = line.tf ?? {};
  const rows: { key: string; label: string }[] = [];
  if (type === "mobiles" || type === "electronics") rows.push({ key: "imei", label: t("IMEI / سيريال", "IMEI / serial") });
  if (type === "pharmacy") rows.push({ key: "batch", label: t("دفعة", "Batch") }, { key: "expiry", label: t("صلاحية", "Expiry") });
  if (!rows.length) return null;
  return (
    <div className="mt-0.5 flex flex-wrap gap-1" data-pos-type-fields>
      {rows.map((r) => (
        <input key={r.key} data-pos-tf={r.key} value={tf[r.key] ?? ""} placeholder={r.label}
          onClick={(e) => e.stopPropagation()} onChange={(e) => onSet(r.key, e.target.value)}
          className="num w-24 rounded-md border border-line bg-panel px-1 py-0.5 text-[11px] text-ink outline-none focus:border-accent" />
      ))}
    </div>
  );
}
