"use client";
import { swatchColour } from "@/lib/colorswatch";
import { DateInput } from "@/components/DateInput";
import { useWallets, walletOf } from "@/components/WalletPick";
import { DocActions } from "@/components/Correct";
import StyleMatrix from "@/components/StyleMatrix";
import { useEffect, useMemo, useRef, useState } from "react";
import { useUndoState } from "@/lib/undo";
import Link from "next/link";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { useIndustryType, useModules } from "@/lib/modules";
import { colorName } from "@/lib/colors";
import { dt, latinDigits, money, n, num } from "@/lib/format";
import { AvailPill, Badge, Btn, Empty, Field, Input, Modal, Select, Suggest, Table, Td, cx, useAsync } from "@/components/ui";
import PurchaseLog from "@/components/PurchaseLog";
import { useRouter, useSearchParams } from "next/navigation";
import { Chips } from "@/components/Chips";
import { PaySplit, effectivePays, type Pay } from "@/components/PaySplit";
import { WithIcon } from "@/components/PayIcon";
import { Wordmark } from "@/components/Brand";
import GenBtn from "@/components/GenBtn";
import { BackButton, BellLink, Icon, Logo, ThemeToggle } from "@/components/Shell";
import { setLeaveGuard, beginLeave } from "@/lib/leaveGuard";
import { MahalLockup, whoAmI } from "@/components/Brand";

type V = { variant_id: number; sku: string; barcode: string | null; size_name: string | null; color_name: string | null; retail_price: string; min_price: string | null; wholesale_price: string | null; on_hand: string };
type P = { product_id: number; code?: string; name: string; brand_name: string; category_name: string | null; variants: V[] };
type Line = { v: V; p: P; qty: number; cost: string; retail: string; min: string; ld: string; lm: "pct" | "amt"; fresh?: boolean;
  // per-type fields for this line (chassis/engine/plate, size/colour, IMEI, batch/expiry…)
  tf?: Record<string, string> };
type Row = { size: string; color: string; barcode: string; qty: string; cost?: string };
const rowCost = (it: { cost: string }, r: Row) => (r.cost != null && r.cost !== "" ? n(r.cost) : n(it.cost));
type NewItem = { key: number; style: string; name: string; brand: string; category: string; sizes: string[]; colors: string[]; cost: string; retail: string; min: string; rows: Row[] };
const SIZES = ["S", "M", "L", "XL", "XXL", "XXXL", "36", "37", "38", "39", "40", "41", "42", "43", "44", "45"];
const r2 = (x: number) => Math.round(x * 100) / 100;
const netU = (l: Line) => Math.max(0, r2(n(l.cost) - (l.lm === "pct" ? n(l.cost) * Math.min(100, n(l.ld)) / 100 : n(l.ld) / Math.max(1, l.qty))));
const rowKey = (r: { size: string; color: string }) => `${r.size.trim().toLowerCase()}|${r.color.trim().toLowerCase()}`;
const uniq = (a: string[]) => { const s = new Set<string>(); return a.map((x) => x.trim()).filter((x) => x && !s.has(x.toLowerCase()) && s.add(x.toLowerCase())); };
const emptyItem = (brand = ""): NewItem => ({ key: Date.now(), style: "", name: "", brand, category: "", sizes: [], colors: [], cost: "", retail: "", min: "", rows: [{ size: "", color: "", barcode: "", qty: "1" }] });
const hue = (name: string) => { let h = 0; for (const c of name) h = (h * 31 + c.charCodeAt(0)) % 360; return h; };

function combos(sizes: string[], colors: string[]) {
  const S = uniq(sizes), C = uniq(colors);
  return (S.length ? S : [""]).flatMap((s) => (C.length ? C : [""]).map((c) => ({ size: s, color: c })));
}
/* These live at module scope on purpose: a component created inside the render body is a new type on
   every render, so React unmounts and re-mounts its subtree and every input inside it loses focus
   after one character. Box wraps all the supplier / invoice / note fields. */
function Box({ label, icon, children, className }: { label: string; icon: any; children: any; className?: string }) {
  return (
    <div className={cx("rounded-2xl border border-line bg-panel px-3 py-2.5", className)}>
      <div className="mb-1 flex items-center gap-1.5 text-xs font-bold text-mute">{icon}<span>{label}</span></div>
      {children}
    </div>
  );
}
function I({ d }: { d: string }) {
  return <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>;
}
function Thumb({ name, size }: { name: string; size: number }) {
  return <span className="grid shrink-0 place-items-center rounded-xl font-black" style={{ width: size, height: size, background: `hsl(${hue(name)} 70% 60% / .2)`, color: `hsl(${hue(name)} 55% 45%)`, fontSize: size * 0.42 }}>{name.trim().slice(0, 1)}</span>;
}

function QtyBox({ q, onSet }: { q: number; onSet: (x: number) => void }) {
  const [v, setV] = useState(String(q));
  // الكتابة بتحدّث الإجمالي على طول زي خانة التكلفة — مش لازم Enter.
  const live = (raw: string) => {
    setV(raw);
    const x = Number(latinDigits(raw));
    if (raw !== "" && isFinite(x) && x > 0 && x !== q) onSet(x);
  };
  const commit = () => { const x = Number(latinDigits(v)); if (!v || !isFinite(x)) { setV(String(q)); return; } if (x !== q) onSet(x); else setV(String(q)); };
  return <input value={v} inputMode="numeric" dir="ltr" aria-label="qty" onFocus={(e) => { const el = e.target; setTimeout(() => el.select(), 0); }} onMouseUp={(e) => e.preventDefault()} onChange={(e) => live(latinDigits(e.target.value).replace(/[^0-9]/g, ""))}
    onBlur={commit} onKeyDown={(e) => { if (e.key === "Enter") { commit(); (e.target as HTMLInputElement).blur(); } }} className="num w-11 rounded bg-transparent text-center font-bold outline-none focus:ring-1 focus:ring-accent" />;
}

export default function Purchases() {
  const { t, lang, warehouseId, setWarehouseId, warehouses, warehousesError, me, toast, err, can } = useApp();
  const suppliers = useAsync<any[]>(() => api("suppliers"), []);
  const methods = useAsync<any[]>(() => api("payment-methods"), []);
  const wl = useWallets();
  const brands = useAsync<any[]>(() => api("organization/brands"), []);
  const cats = useAsync<any[]>(() => api("products/categories"), []);
  const colorsList = useAsync<any[]>(() => api("products/colors"), []);
  const history = useAsync<any[]>(() => api("purchases/invoices", { query: { limit: 500 } }), []);
  const cat = useAsync<P[]>(() => api("products/overview", { query: { limit: 1500 } }), []);

  const [now, setNow] = useState<Date | null>(null);
  useEffect(() => { setNow(new Date()); const i = setInterval(() => setNow(new Date()), 20000); return () => clearInterval(i); }, []);
  const [view, setView] = useState<"grid" | "list">("grid");
  useEffect(() => { setView(localStorage.getItem("mam_posview") === "list" ? "list" : "grid"); }, []);
  const [supplier, setSupplier] = useState("");
  // المورد اختيار من المسجلين بس: لو الاسم اتكتب بإيده، الآجل بيروح لحساب مش موجود.
  const [supplierId, setSupplierId] = useState("");
  const [supOpen, setSupOpen] = useState(false);
  const [supForm, setSupForm] = useState({ name: "", phone: "" });
  const [supBusy, setSupBusy] = useState(false);
  // Ctrl+Z يرجّع آخر تعديل في سطور الفاتورة، Ctrl+Y يرجّعه (قبل الحفظ بس)
  const undoLines = useUndoState<Line[]>([]);
  const lines = undoLines.value; const setLines = undoLines.set;
  const [items, setItems] = useState<NewItem[]>([]);
  const [pays, setPays] = useState<Pay[]>([{ method: "cash", amount: "" }]);
  const [note, setNote] = useState("");
  const [comment, setComment] = useState("");
  const [hFrom, setHFrom] = useState(""); const [hTo, setHTo] = useState(""); const [hQ, setHQ] = useState(""); const [openId, setOpenId] = useState<number | null>(null);
  const [q, setQ] = useState(""); const [chip, setChip] = useState(""); const [tab, setTab] = useState<"catalog" | "history">("catalog");
  // which old invoice this save replaced, so the success card says "updated" instead of "saved"
  const [savedEditNo, setSavedEditNo] = useState<string | null>(null);
  const params = useSearchParams(); const router = useRouter();
  const [editId, setEditId] = useState<number | null>(null); const [editNo, setEditNo] = useState<string>("");
  const [pick, setPick] = useState<P | null>(null); const [scanned, setScanned] = useState<{ p: P; v: V } | null>(null);
  /* variants created from this screen (a colour the style did not have), so the row keeps its size and colour */
  const [extraVars, setExtraVars] = useState<Record<number, V[]>>({});
  /* Variants created from this form for a colour the style did not have. If he drops the line, resets
     the form or walks away without approving, they are removed again so an abandoned colour does not
     leave a dead SKU in his catalog. Once the invoice posts they carry stock and the API refuses. */
  const createdVars = useRef<Set<number>>(new Set());
  async function dropCreated(id: number) {
    if (!createdVars.current.has(id)) return;
    createdVars.current.delete(id);
    try { await api(`products/variants/${id}`, { method: "DELETE" }); } catch { /* it has history by now, leave it */ }
  }
  async function dropAllCreated() {
    for (const id of Array.from(createdVars.current)) await dropCreated(id);
  }
  useEffect(() => () => { void dropAllCreated(); }, []);
  const [discount, setDiscount] = useState(""); const [discMode, setDiscMode] = useState<"amt" | "pct">("amt"); const [bump, setBump] = useState(0);
  const [more, setMore] = useState(false); const [askCancel, setAskCancel] = useState(false);
  const [editing, setEditing] = useState<NewItem | null>(null);
  /* Searching a name that is not in the catalog offers to create it on the spot. «لا» hides the
     offer for that exact text; the item is written to the catalog as soon as he saves the form. */
  const [noNew, setNoNew] = useState("");
  const [createNow, setCreateNow] = useState(false);
  const [busy, setBusy] = useState(false); const [done, setDone] = useState<any>(null);
  const search = useRef<HTMLInputElement>(null);
  const showCost = can("cogs.view") || can("financial_statements.view") || can("purchases.create");
  const [credit, setCredit] = useState(false); const [dueDate, setDueDate] = useState(""); const [remindN, setRemindN] = useState("7"); const [paidNow, setPaidNow] = useState("");

  const DKEY = "mam_purchase_draft";
  const [draftAt, setDraftAt] = useState<string | null>(null);
  const [splitOpen, setSplitOpen] = useState(false);
  const [addAsk, setAddAsk] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [listOpen, setListOpen] = useState(false);
  const [editColour, setEditColour] = useState<number | null>(null);
  /* a click anywhere outside the search strip closes the results list on that same click */
  useEffect(() => {
    if (!listOpen) return;
    const onDown = (e: MouseEvent) => {
      const el = stripRef.current;
      if (el && e.target instanceof Node && el.contains(e.target)) return;
      setListOpen(false);
    };
    document.addEventListener("mousedown", onDown, true);
    return () => document.removeEventListener("mousedown", onDown, true);
  }, [listOpen]);
  const [histOpen, setHistOpen] = useState(false);
  const [leaveTo, setLeaveTo] = useState<string | null>(null);
  /* Held invoices: a cart saved on this PC to finish later. This is NOT the payment status —
     a held invoice has not been posted yet, so it never appears in the log as معلقة/مدفوعة. */
  const [holds, setHolds] = useState<any[]>([]);
  const [holdsOpen, setHoldsOpen] = useState(false);
  useEffect(() => { try { setHolds(JSON.parse(localStorage.getItem("mam_purchase_holds") || "[]")); } catch { /* ignore */ } }, []);
  function saveHolds(list: any[]) { setHolds(list); try { localStorage.setItem("mam_purchase_holds", JSON.stringify(list)); } catch { /* ignore */ } }
  const [lastId, setLastId] = useState<number | null>(null);
  const [stQty, setStQty] = useState(""); const [stCost, setStCost] = useState("");
  const stripRef = useRef<HTMLDivElement>(null);
  const [taxRate, setTaxRate] = useState("0");
  const [files, setFiles] = useState<{ id: string; f: File }[]>([]);
  useEffect(() => { try { const raw = localStorage.getItem(DKEY); if (raw) setDraftAt(JSON.parse(raw).at ?? "1"); } catch { /* ignore */ } }, []);
  const nextNumber = useMemo(() => {
    const nums = (history.data ?? []).map((x: any) => Number(String(x.number).replace(/\D/g, "")) || 0);
    return "PO-" + String((nums.length ? Math.max(...nums) : 0) + 1).padStart(6, "0");
  }, [history.data]);
  const products = cat.data ?? [];
  const byVariant = useMemo(() => { const m = new Map<number, { p: P; v: V }>(); for (const p of products) for (const v of p.variants) m.set(v.variant_id, { p, v }); return m; }, [products]);
  // Editing an old invoice: the same screen, filled with what that invoice said. Saving reverses the old
  // invoice and posts the corrected one in one transaction (POST corrections/purchases/{id}/edit).
  const editParam = params.get("edit");
  useEffect(() => {
    const id = Number(editParam); if (!editParam || !id || editId === id || !(history.data ?? []).length || !products.length) return;
    const inv: any = (history.data ?? []).find((x: any) => x.id === id); if (!inv) { toast(t("الفاتورة دي مش موجودة", "That invoice is not here"), "bad"); return; }
    const ls: Line[] = []; let missing = 0;
    for (const l of inv.lines ?? []) { const hit = byVariant.get(l.variant_id); if (!hit) { missing++; continue; }
      ls.push({ v: hit.v, p: hit.p, qty: n(l.qty), cost: String(n(l.unit_cost)), retail: String(n(hit.v.retail_price)), min: hit.v.min_price ? String(n(hit.v.min_price)) : "", ld: "", lm: "pct" }); }
    const codes = new Map<number, string>((methods.data ?? []).map((m: any) => [m.id, m.code] as [number, string]));
    const pays0 = (inv.payments ?? []).map((p: any) => ({ method: codes.get(p.method_id) ?? "cash", amount: String(n(p.amount)) }));
    setLines(ls); setItems([]); setSupplier(inv.supplier_name ?? ""); setNote(inv.note ?? ""); setComment(inv.comment ?? ""); setTaxRate(String(n(inv.tax_rate ?? 0)));
    if (inv.warehouse_id) setWarehouseId(inv.warehouse_id);
    // A fully paid invoice stays fully paid while he corrects it: the payment follows the new total
    // instead of blocking the save with "paid is more than the total". Part-paid keeps its exact amounts.
    const fullyPaid = n(inv.balance_due) <= 0.005;
    setPays(fullyPaid && pays0.length === 1 ? [{ method: pays0[0].method, amount: "" }] : pays0.length ? pays0 : [{ method: "cash", amount: "" }]);
    const due = n(inv.balance_due) > 0.005; setCredit(due); setDueDate(inv.due_date ?? ""); setRemindN(String(inv.remind_every_days ?? 7));
    setEditId(id); setEditNo(inv.number); setTab("catalog"); setDone(null);
    if (missing) toast(t(`${missing} صنف مش موجود في المنتجات، ضيفه بنفسه`, `${missing} item is no longer in Products, add it yourself`), "bad");
  }, [editParam, history.data, products.length]);
  // every variant he has bought before, with its last quantity and cost
  const pastByVariant = useMemo(() => {
    const m = new Map<number, { qty: number; cost: string; at: string }>();
    for (const inv of history.data ?? []) for (const l of inv.lines ?? []) {
      const at = String(inv.created_at ?? ""); const prev = m.get(l.variant_id);
      if (!prev || at >= prev.at) m.set(l.variant_id, { qty: n(l.qty), cost: String(n(l.unit_cost)), at });
    }
    return m;
  }, [history.data]);
  const pastOf = (p: P) => p.variants.filter((v) => pastByVariant.has(v.variant_id));
  const byBarcode = useMemo(() => { const m = new Map<string, { p: P; v: V }>(); for (const p of products) for (const v of p.variants) if (v.barcode) m.set(v.barcode, { p, v }); return m; }, [products]);
  const chips = useMemo(() => Array.from(new Set(products.map((p) => p.category_name).filter(Boolean) as string[])).slice(0, 14), [products]);
  const shown = useMemo(() => {
    const s = latinDigits(q).trim().toLowerCase(); const toks = s.split(/\s+/).filter(Boolean);
    const hay = (p: P) => [p.name, p.brand_name, p.code ?? "", p.category_name ?? "", ...p.variants.flatMap((v) => [v.sku, v.barcode ?? "", v.size_name ?? "", colorName(v.color_name, lang), v.color_name ?? ""])].join(" ").toLowerCase();
    return products.filter((p) => (!chip || p.category_name === chip) && (!toks.length || (() => { const h = hay(p); return toks.every((k) => h.includes(k)); })())).slice(0, 120);
  }, [products, q, chip, lang]);
  const qText = latinDigits(q).trim();
  /* Only after two characters, only once the catalog has answered, only when nothing matched, and
     not again for the text he already said no to. */
  const askNew = qText.length >= 2 && !cat.loading && shown.length === 0 && noNew !== qText;
  const qn = latinDigits(q).trim().toLowerCase();
  const styleHit = qn.length >= 2 ? shown.filter((p) => (p.code ?? "").toLowerCase() === qn || ((p.code ?? "").toLowerCase().startsWith(qn) && shown.length === 1)) : [];

  const subtotal = lines.reduce((s, l) => s + l.qty * netU(l), 0) + items.reduce((s, it) => s + it.rows.reduce((a, r) => a + n(r.qty) * rowCost(it, r), 0), 0);
  const lineDiscTotal = lines.reduce((s, l) => s + r2((n(l.cost) - netU(l)) * l.qty), 0);
  const disc = Math.min(discMode === "pct" ? Math.round(subtotal * Math.min(100, n(discount))) / 100 : n(discount), subtotal);
  const ratio = subtotal > 0 ? (subtotal - disc) / subtotal : 1;
  const effU = (l: Line) => r2(netU(l) * ratio);
  const effItemCost = (it: NewItem, r?: Row) => r2((r ? rowCost(it, r) : n(it.cost)) * ratio);
  const total = Math.max(0, lines.reduce((s, l) => s + l.qty * effU(l), 0) + items.reduce((s, it) => s + it.rows.reduce((a, r) => a + n(r.qty) * effItemCost(it, r), 0), 0));
  const creditPaid = pays.filter((p) => n(p.amount) > 0);
  const cr = credit ? { eff: creditPaid, rest: Math.round((total - creditPaid.reduce((s2, p) => s2 + n(p.amount), 0)) * 100) / 100 } : effectivePays(pays, total);
  const { eff, rest } = cr;
  const vlabel = (v: V) => [v.size_name && `${t("المقاس", "Size")} ${v.size_name}`, v.color_name && `${t("اللون", "Colour")} ${colorName(v.color_name, lang)}`].filter(Boolean).join(" · ");

  function add(p: P, v: V, keepOpen?: boolean) {
    setLastId(v.variant_id);
    setLines((ls) => { const i = ls.findIndex((l) => l.v.variant_id === v.variant_id);
      if (i >= 0) { const c = [...ls]; c[i] = { ...c[i], qty: c[i].qty + 1 }; return c; }
      return [...ls, { v, p, qty: 1, cost: v.wholesale_price != null ? String(n(v.wholesale_price)) : "", retail: String(n(v.retail_price)), min: v.min_price != null ? String(n(v.min_price)) : "", ld: "", lm: "pct" }]; });
    setScanned(null);
    if (!keepOpen) setPick(null);
  }
  function addAllHistory(p: P) {
    const vs = pastOf(p);
    if (!vs.length) { openProduct(p); return; }
    setLines((ls) => {
      const out = [...ls];
      for (const v of vs) {
        const hit = pastByVariant.get(v.variant_id)!; const i = out.findIndex((l) => l.v.variant_id === v.variant_id);
        if (i >= 0) out[i] = { ...out[i], qty: out[i].qty + (hit.qty || 1) };
        else out.push({ v, p, qty: hit.qty || 1, cost: hit.cost, retail: String(n(v.retail_price)), min: v.min_price != null ? String(n(v.min_price)) : "", ld: "", lm: "pct" });
      }
      return out;
    });
    toast(t(`ضفنا كل اللي اتشرى قبل كده (${vs.length} سطر)`, `Added all ${vs.length} previously bought rows`), "ok");
  }
  function openProduct(p: P) { if (p.variants.length === 1) add(p, p.variants[0]); else setPick(p); }
  // phone scans arrive as mam-scan and go through the same barcode path as the hardware scanner
  useEffect(() => {
    const f = (e: Event) => {
      const code = latinDigits(String((e as CustomEvent).detail?.code ?? "")).trim();
      if (!code) return;
      const hit = byBarcode.get(code);
      if (hit) add(hit.p, hit.v, true);
    };
    window.addEventListener("mam-scan", f);
    return () => window.removeEventListener("mam-scan", f);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [byBarcode]);
  const setQtyTo = (id: number, x: number) => { setBump((b) => b + 1); setLines((ls) => ls.map((l) => (l.v.variant_id === id ? { ...l, qty: Math.max(1, Math.floor(x) || 1) } : l))); };
  const setQty = (id: number, d: number) => setLines((ls) => ls.flatMap((l) => { if (l.v.variant_id !== id) return [l]; const q2 = l.qty + d; return q2 <= 0 ? [] : [{ ...l, qty: q2 }]; }));
  const patchLine = (id: number, p: Partial<Line>) => setLines((ls) => ls.map((l) => (l.v.variant_id === id ? { ...l, ...p } : l)));
  const setTf = (id: number, k: string, v: string) =>
    setLines((ls) => ls.map((l) => (l.v.variant_id === id ? { ...l, tf: { ...(l.tf ?? {}), [k]: v } } : l)));
  /* F5 / F6 jump to the quantity and the cost of the selected line, the way the sales screen does. */
  function focusLine(k: "qty" | "cost") {
    const id = lastId ?? lines[lines.length - 1]?.v.variant_id;
    if (id == null) return;
    setLastId(id);
    const row = document.querySelector<HTMLElement>('[data-line][data-sel="1"]') ?? document.querySelector<HTMLElement>("[data-line]");
    const el = k === "qty" ? row?.querySelector<HTMLInputElement>("[data-line-qty] input") : row?.querySelector<HTMLInputElement>("[data-line-cost]");
    el?.focus(); el?.select?.();
  }
  function delSel() {
    const id = lastId ?? lines[lines.length - 1]?.v.variant_id;
    if (id == null) return;
    void dropCreated(id);
    setLines((ls) => ls.filter((l) => l.v.variant_id !== id));
    setLastId(null);
  }
  /* The bottom bar: type a quantity and a cost for the line he picked, or pick the only match. */
  function commitQuick() {
    const l = lines.find((x) => x.v.variant_id === lastId) ?? lines[lines.length - 1];
    if (!l) { if (shown.length === 1) openProduct(shown[0]); return; }
    patchLine(l.v.variant_id, { qty: stQty !== "" ? Math.max(1, Math.floor(n(stQty))) : l.qty, cost: stCost !== "" ? stCost : l.cost });
    setLastId(l.v.variant_id); setStQty(""); setStCost("");
  }

  /* The colour cell offers every colour the company has, the style's own colours first. Picking one
     the style already has swaps the line to that variant (keeping the size when it exists). A colour
     the style does not have cannot be a line on its own - a purchase line is one variant - so it says
     so instead of quietly inventing a colour on the line. */
  async function setColour(id: number, typed: string) {
    const want = (typed ?? "").trim().toLowerCase();
    const line = lines.find((l) => l.v.variant_id === id);
    if (!line || !want) return;
    const norm = (x?: string | null) => (x ?? "").trim().toLowerCase();
    const hit = line.p.variants.find((v) => norm(colorName(v.color_name, lang)) === want && norm(v.size_name) === norm(line.v.size_name))
      ?? line.p.variants.find((v) => norm(colorName(v.color_name, lang)) === want);
    if (hit) { swapVariant(id, hit); return; }
    /* Buying a colour the style does not have yet means a new variant for it, so create it here and put
       the line on it. Purchase lines only - the sales side never creates stock that does not exist. */
    try {
      const display = (typed ?? "").trim();
      const cols = colorsList.data ?? [];
      let color = cols.find((c: any) => norm(c.name) === want || norm(colorName(c.name, lang)) === want);
      if (!color) color = await api<any>("products/colors", { method: "POST", body: { name: display } });
      const sizes = await api<any[]>("products/sizes");
      const sz = (sizes ?? []).find((x: any) => norm(x.name) === norm(line.v.size_name));
      const made = await api<any>(`products/${line.p.product_id}/variants`, { method: "POST", body: {
        color_id: color.id, size_id: sz ? sz.id : null,
        retail_price: line.v.retail_price, min_price: line.v.min_price ?? null } });
      const nv: V = { variant_id: made.id, sku: made.sku ?? "", barcode: made.barcode ?? null,
        size_name: line.v.size_name, color_name: color.name, retail_price: line.v.retail_price,
        min_price: line.v.min_price ?? null, wholesale_price: null, on_hand: "0" };
      setLines((ls) => ls.map((l) => (l.v.variant_id === id ? { ...l, v: nv, fresh: true } : l)));
      setExtraVars((e) => ({ ...e, [line.p.product_id]: [...(e[line.p.product_id] ?? []), nv] }));
      createdVars.current.add(made.id);
      colorsList.reload(); cat.reload();
      toast(t(`اتعمل لون جديد (${display}) على الموديل ده واتحط على السطر`, `Created the colour ${display} on this style and put the line on it`), "ok");
    } catch (e) { err(e); }
  }
  function onEnter() {
    const s = latinDigits(q).trim();
    if (/^\d{6,}$/.test(s)) {
      const hit = byBarcode.get(s);
      /* a scanned code lands on the invoice right away and the box stays ready for the next piece:
         no confirm panel, no Enter, the row and the totals update on the spot */
      if (hit) { add(hit.p, hit.v, true); setQ(""); setTimeout(() => search.current?.focus(), 20); }
      else { const it = emptyItem(brands.data?.length === 1 ? brands.data[0].name : ""); it.rows[0].barcode = s; setEditing(it); setQ(""); toast(t("الباركود ده جديد، كمّل بيانات الصنف", "New barcode, fill in the item"), "ok"); }
    } else if (shown.length === 1) openProduct(shown[0]);
  }

  // ---- new item editor
  function patchItem(p: Partial<NewItem>) {
    setEditing((cur) => {
      if (!cur) return cur;
      const nx = { ...cur, ...p };
      if ("sizes" in p || "colors" in p) {
        const old = new Map(cur.rows.map((r) => [rowKey(r), r]));
        nx.rows = combos(nx.sizes, nx.colors).map((c) => old.get(rowKey(c)) ?? { ...c, barcode: "", qty: cur.rows[0]?.qty || "1" });
      }
      return nx;
    });
  }
  const patchRow = (i: number, p: Partial<Row>) => setEditing((c) => c && { ...c, rows: c.rows.map((r, j) => (j === i ? { ...r, ...p } : r)) });
  function itemProblem(it: NewItem): string {
    if (!it.name.trim()) return t("اكتب اسم الصنف", "Enter the item name");
    if (!it.brand.trim()) return t("اكتب البراند", "Enter the brand");
    if (n(it.retail) <= 0) return t("اكتب سعر البيع (الأعلى)", "Enter the selling price");
    if (it.cost !== "" && n(it.cost) < 0) return t("سعر الجملة غير صحيح", "Invalid wholesale price");
    if (it.min !== "" && n(it.min) > n(it.retail)) return t("أقل سعر لازم يكون أقل من سعر البيع الأعلى", "Lowest price must not exceed the highest");
    const bcs = it.rows.map((r) => latinDigits(r.barcode).trim()).filter(Boolean);
    if (bcs.some((b) => !/^\d{8,14}$/.test(b))) return t("الباركود لازم أرقام فقط (8 إلى 14 رقم)", "Barcode must be 8-14 digits");
    if (new Set(bcs).size !== bcs.length) return t("باركود مكرر بين صنفين", "Same barcode typed twice");
    if (it.rows.some((r) => r.cost != null && r.cost !== "" && n(r.cost) < 0)) return t("تكلفة نوع غير صحيحة", "Invalid variant cost");
    if (it.rows.every((r) => n(r.qty) <= 0)) return t("اكتب الكمية", "Enter a quantity");
    return "";
  }
  async function saveItem() {
    if (!editing) return; const p = itemProblem(editing); if (p) { toast(p, "bad"); return; }
    const it = { ...editing, rows: editing.rows.filter((r) => n(r.qty) > 0) };
    if (createNow) {
      setBusy(true);
      try {
        const sizes = uniq(it.sizes), colors = uniq(it.colors);
        const out = await api<any>("products/quick-add", { method: "POST", body: { brand_name: it.brand.trim(), name: it.name.trim(), style_code: it.style.trim() || undefined, category_name: it.category.trim() || undefined,
          retail_price: n(it.retail).toFixed(2), min_price: it.min !== "" ? n(it.min).toFixed(2) : undefined, wholesale_price: it.cost !== "" ? n(it.cost).toFixed(2) : undefined,
          size_names: sizes, color_names: colors,
          variant_barcodes: it.rows.filter((r) => r.barcode.trim()).map((r) => ({ size_name: r.size || undefined, color_name: r.color || undefined, barcode: latinDigits(r.barcode).trim() })) } });
        const all = combos(sizes, colors);
        if (out.variants.length !== all.length) throw new Error("mismatch");
        const made: Line[] = [];
        all.forEach((c, i) => {
          const r = it.rows.find((x) => rowKey(x) === rowKey(c)); const vv = out.variants[i];
          if (!r || n(r.qty) <= 0 || !vv) return;
          made.push({ v: { variant_id: vv.id, sku: vv.sku ?? "", barcode: vv.barcode ?? null, size_name: c.size || null, color_name: c.color || null,
              retail_price: n(it.retail).toFixed(2), min_price: it.min !== "" ? n(it.min).toFixed(2) : null,
              wholesale_price: it.cost !== "" ? n(it.cost).toFixed(2) : null, on_hand: "0" },
            p: { product_id: out.product.id, code: out.product.code, name: out.product.name, brand_name: it.brand.trim(), category_name: it.category.trim() || null, variants: [] },
            qty: n(r.qty), cost: r.cost != null && r.cost !== "" ? r.cost : (it.cost || ""), retail: it.retail, min: it.min, ld: "", lm: "pct" });
        });
        setLines((ls) => [...ls, ...made]);
        setQ(""); setNoNew("");
        cat.reload(); brands.reload(); cats.reload(); colorsList.reload();
        toast(t(`الصنف «${it.name}» اتعمل واتضاف للفاتورة`, `Item “${it.name}” was created and added to the invoice`), "ok");
      } catch (e) { err(e); setBusy(false); return; }
      setBusy(false);
    } else {
      setItems((xs) => xs.some((x) => x.key === it.key) ? xs.map((x) => (x.key === it.key ? it : x)) : [...xs, it]);
    }
    setEditing(null); setCreateNow(false);
  }

  /* Leaving with items on the invoice. The app has three different exits and each one needs the same
     question: a link inside the page, the tab strip's own X, and the back arrow. The tab strip closes
     the tab by re-mounting the screen (no URL change at all), so the click is stopped before React
     sees it and replayed only after he answers. */
  const hasItems = lines.length + items.length > 0;
  const skipGuard = useRef(false);
  const leaving = useRef(false);
  const pendingProceed = useRef<(() => void) | null>(null);
  const pendingEl = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (!hasItems) return;
    const before = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ""; };
    const SEL = 'a[href], [aria-label="close-tab"], [aria-label="back"], [data-new-purchase], [data-side-new]';
    const click = (e: MouseEvent) => {
      if (skipGuard.current || leaving.current || e.defaultPrevented || e.button !== 0) return;
      const hit = (e.target as HTMLElement | null)?.closest?.(SEL) as HTMLElement | null;
      if (!hit) return;
      const href = hit.getAttribute("href") ?? "";
      if (href.startsWith("#") || href.startsWith("javascript") || href === location.pathname + location.search) return;
      e.preventDefault(); e.stopPropagation();
      pendingEl.current = hit;
      setLeaveTo("el");
    };
    const pop = () => { if (leaving.current) return; window.history.pushState(null, "", location.href); setLeaveTo("__back__"); };
    /* the shell (tab strip, back arrow) asks through the registry before it navigates */
    setLeaveGuard(({ proceed }) => { if (leaving.current) return false; pendingProceed.current = proceed; setLeaveTo("el"); return true; });
    window.addEventListener("beforeunload", before);
    document.addEventListener("click", click, true);
    window.addEventListener("popstate", pop);
    return () => { window.removeEventListener("beforeunload", before); document.removeEventListener("click", click, true); window.removeEventListener("popstate", pop); setLeaveGuard(null); };
  }, [hasItems]);
  function leaveNow() {
    beginLeave(skipGuard, leaving);
    const to = leaveTo; const el = pendingEl.current;
    setLeaveTo(null); pendingEl.current = null;
    void dropAllCreated(); setLines([]); setItems([]);
    if (to === "__back__") { router.back(); return; }
    if (pendingProceed.current) { const go2 = pendingProceed.current; pendingProceed.current = null; go2(); return; }
    if (el) { el.click(); return; }
    if (to && to !== "el") router.push(to);
  }
  const problem = lines.length + items.length === 0 ? t("ضيف أصناف للمشتريات", "Add items")
    : lines.some((l) => l.qty <= 0 || l.cost === "" || (l.min !== "" && n(l.min) > n(l.retail))) ? t("راجع الكمية وسعر الجملة والأسعار", "Check quantity and prices")
    : rest < -0.005 ? t("المدفوع أكبر من الإجمالي", "Paid is more than the total")
    : rest > 0.005 && !supplierId ? t("الباقي آجل: اختار مورد من القايمة", "Part-paid: pick a supplier from the list") : credit && rest <= 0.005 ? t("الآجل: المدفوع لازم يكون أقل من الإجمالي", "Credit: paid must be less than the total") : rest > 0.005 && !dueDate && !(n(remindN) > 0) ? t("حدد تاريخ استحقاق أو التذكير كل كام يوم", "Set a due date or remind-every days") : "";

  /* Print what he is looking at. A saved invoice prints its stored document; an unsaved one prints
     the sheet the screen shows, so the paper is never blank and never a screenshot of the form. */
  function printInvoice() {
    if (editId) { window.open(`/print/purchases/${editId}`, "_blank"); return; }
    const sheet = {
      title: t("فاتورة شراء", "Purchase invoice"), number: t("مسودة", "Draft"), company: "",
      date: new Date().toISOString(), customer: supplier.trim() || undefined,
      partyLabel: { name: t("اسم المورد", "Supplier name"), phone: t("تليفون المورد", "Supplier phone") },
      note: [comment.trim() ? `${t("تعليق", "Comment")}: ${comment.trim()}` : "", note.trim()].filter(Boolean).join(" · ") || undefined,
      lines: lines.map((l) => ({ name: l.p.name, color: colorName(l.v.color_name, lang), size: l.v.size_name ?? undefined,
        sku: l.v.sku, qty: l.qty, price: n(effU(l)), total: r2(l.qty * n(effU(l))) })),
      total: r2(lines.reduce((a, l) => a + l.qty * n(effU(l)), 0)),
      payments: effPaid > 0 ? [{ label: (methods.data ?? []).find((m: any) => m.code === (credit ? pays[0]?.method : pays[0]?.method))?.name_ar ?? t("نقدي", "Cash"), code: pays[0]?.method, amount: effPaid }] : [],
      unpaidNote: rest > 0.005 ? t(`الباقي على الحساب (مستحق للمورد): ${num(rest)}`, `Remaining on account (owed to supplier): ${num(rest)}`) : undefined,
      footer: t("شكراً لتعاملكم معنا", "Thank you for your business"),
    };
    try { localStorage.setItem("mam_purchase_sheet", JSON.stringify(sheet)); } catch { /* ignore */ }
    window.open("/print/purchases/draft", "_blank");
  }
  /* A new invoice means an empty form and the next number - not the last invoice still sitting there,
     and not the invoice he was correcting. */
  function startNew() {
    setTab("catalog"); setDone(null); setSavedEditNo(null); setEditId(null); setEditNo("");
    resetAll(); setFiles([]); setDiscount(""); setTaxRate("0");
    toast(t("فاتورة جديدة جاهزة", "New invoice ready"), "ok");
    if (params.get("edit")) router.replace("/purchases");
  }
  function resetAll() { void dropAllCreated(); setLines([]); setItems([]); setSupplier(""); setSupplierId(""); setNote(""); setComment(""); setPays([{ method: "cash", amount: "" }]); setCredit(false); setPaidNow(""); setDueDate(""); setRemindN("7"); setDiscount(""); setDiscMode("amt"); setAskCancel(false); setScanned(null); setLastId(null); setStQty(""); setStCost(""); setAddAsk(false); search.current?.focus(); }
  async function addSupplier() {
    const name = supForm.name.trim();
    if (name.length < 2) return;
    setSupBusy(true);
    try {
      const created = await api<{ id: number; name: string }>("suppliers", { method: "POST",
        body: { name, phone: supForm.phone.trim() || null } });
      await suppliers.reload();
      setSupplierId(String(created.id));
      setSupplier(created.name);
      setSupOpen(false);
      setSupForm({ name: "", phone: "" });
    } catch (e) { err(new Error(friendly(e))); } finally { setSupBusy(false); }
  }

  async function save() {
    if (!warehouseId) return; setBusy(true);
    const created: string[] = [];
    try {
      const supplier_id: number | null = supplierId ? Number(supplierId) : null;
      const pl: any[] = lines.map((l) => ({ variant_id: l.v.variant_id, qty: l.qty, unit_cost: effU(l).toFixed(2), retail_price: l.retail !== "" ? n(l.retail).toFixed(2) : undefined, min_price: l.min !== "" ? n(l.min).toFixed(2) : undefined,
        type_fields: l.tf && Object.values(l.tf).some((x) => String(x).trim()) ? l.tf : undefined }));
      for (const it of items) {
        const sizes = uniq(it.sizes), colors = uniq(it.colors);
        const out = await api<any>("products/quick-add", { method: "POST", body: { brand_name: it.brand.trim(), name: it.name.trim(), style_code: it.style.trim() || undefined, category_name: it.category.trim() || undefined,
          retail_price: n(it.retail).toFixed(2), min_price: it.min !== "" ? n(it.min).toFixed(2) : undefined, wholesale_price: it.cost !== "" ? n(it.cost).toFixed(2) : undefined,
          size_names: sizes, color_names: colors,
          variant_barcodes: it.rows.filter((r) => r.barcode.trim()).map((r) => ({ size_name: r.size || undefined, color_name: r.color || undefined, barcode: latinDigits(r.barcode).trim() })) } });
        created.push(it.name);
        const all = combos(sizes, colors);
        if (out.variants.length !== all.length) throw new Error("mismatch");
        all.forEach((c, i) => { const r = it.rows.find((x) => rowKey(x) === rowKey(c)); if (r && n(r.qty) > 0) pl.push({ variant_id: out.variants[i].id, qty: n(r.qty), unit_cost: effItemCost(it, r).toFixed(2) }); });
      }
      const body = { warehouse_id: warehouseId, supplier_id: supplier_id, note: note || null, comment: comment || null, tax_rate: n(taxRate) || 0, due_date: rest > 0.005 ? dueDate || null : null, remind_every_days: rest > 0.005 && n(remindN) > 0 ? Math.floor(n(remindN)) : null,
        payments: eff.map((p: any) => ({ method_code: p.method, amount: n(p.amount).toFixed(2), ...walletOf(p.method, p.wallet, wl.defId) })), lines: pl };
      const forceEdit = params.get("force") === "1";
      const inv = editId ? await api(`corrections/purchases/${editId}/edit${forceEdit ? "?force=true" : ""}`, { method: "POST", body }) : await api("purchases/invoices", { method: "POST", body });
      for (const it of files) {
        try { const fd = new FormData(); fd.append("file", it.f, it.f.name); await fetch(`/api/proxy/purchases/invoices/${inv.id}/attachments`, { method: "POST", body: fd }); }
        catch { /* the invoice is saved; an attachment that failed can be added again */ }
      }
      setFiles([]);
      setSavedEditNo(editId ? editNo : null);
      createdVars.current.clear();
      setDone(inv); setEditId(null); setEditNo(""); resetAll(); setTab("history");
      if (editId) router.replace("/purchases");
      history.reload(); suppliers.reload(); brands.reload(); cats.reload(); colorsList.reload(); cat.reload();
    } catch (e) {
      err(e);
      if (created.length) toast(t(`تم إنشاء الأصناف (${created.join("، ")}) لكن المشتريات لم تُحفظ. راجع صفحة المنتجات.`, `Items were created (${created.join(", ")}) but the purchase was not saved. Check Products.`), "bad");
    } finally { setBusy(false); }
  }

  const brandNames = (brands.data ?? []).map((b) => b.name);
  if (!warehouseId) {
    // نفس قاعدة البيع: لو نداء المخازن فشل بنقول السبب بدل ما الشاشة تفضل معلّقة.
    return (
      <div className="grid min-h-screen place-items-center p-6 text-center" data-wh-blocked>
        <div>
          <div className="mb-2 text-lg font-bold">
            {warehousesError ? t("مش قادر افتح المخازن", "Can't open the warehouses") : t("بنجهّز المخزن الرئيسي...", "Preparing the main warehouse...")}
          </div>
          {warehousesError && <div className="mb-3 max-w-md text-[12.5px] font-bold text-mute" data-wh-error>{warehousesError}</div>}
          <button className="rounded-xl bg-accent px-5 py-3 font-bold text-white" onClick={() => location.reload()}>{t("إعادة تحميل", "Reload")}</button>
        </div>
      </div>
    );
  }
  const dateStr = now ? now.toLocaleDateString("ar-EG-u-nu-latn", { weekday: "long", day: "numeric", month: "long", year: "numeric" }) : "";
  const timeStr = now ? now.toLocaleTimeString("ar-EG-u-nu-latn", { hour: "2-digit", minute: "2-digit" }) : "";
  const tabCls = (on: boolean) => cx("flex shrink-0 items-center gap-2 rounded-2xl px-5 py-3 text-sm font-bold transition", on ? "bg-accent text-white shadow-lg shadow-indigo-900/30" : "card-soft border border-line bg-panel hover:border-accent");
  const numInp = "num rounded-lg border border-line bg-bg px-2 py-1.5 text-center font-bold outline-none focus:border-accent";
  const pcount = lines.length + items.length;

  // ---- the purchases screen (owner's reference): draft kept in this browser, next number, split/credit panel
  const todayStr = now ? `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}` : "";
  function saveDraft() {
    const body = { at: new Date().toISOString(), supplier, note, comment, discount, discMode, credit, paidNow, dueDate, remindN, pays,
      lines: lines.map((l) => ({ variant_id: l.v.variant_id, qty: l.qty, cost: l.cost, ld: l.ld, lm: l.lm, retail: l.retail, min: l.min })), items };
    try { localStorage.setItem(DKEY, JSON.stringify(body)); setDraftAt(body.at); toast(t("تم حفظ المسودة على الجهاز", "Draft saved on this PC"), "ok"); } catch { toast(t("مقدرناش نحفظ المسودة", "Could not save the draft"), "bad"); }
  }
  function holdNow() {
    if (pcount === 0) return;
    const h = { id: Date.now(), at: new Date().toISOString(), number: nextNumber, supplier, note, comment, discount, discMode, credit, pays, dueDate, remindN, taxRate,
      lines: lines.map((l) => ({ variant_id: l.v.variant_id, qty: l.qty, cost: l.cost, ld: l.ld, lm: l.lm, retail: l.retail, min: l.min })), items };
    saveHolds([h, ...holds]);
    resetAll();
    toast(t("الفاتورة اتعُلّقت — هتلاقيها في «المعلّقة» لحد ما تكمّلها", "Invoice held — find it under “Held” until you finish it"), "ok");
  }
  function resumeHold(h: any) {
    const map = new Map<number, { p: P; v: V }>();
    for (const p2 of products) for (const v of p2.variants) map.set(v.variant_id, { p: p2, v });
    const ls: Line[] = (h.lines ?? []).flatMap((x: any) => { const hit = map.get(x.variant_id); return hit ? [{ v: hit.v, p: hit.p, qty: x.qty, cost: x.cost ?? "", retail: x.retail ?? String(n(hit.v.retail_price)), min: x.min ?? "", ld: x.ld ?? "", lm: x.lm ?? "pct" }] : []; });
    setLines(ls); setItems(h.items ?? []); setSupplier(h.supplier ?? ""); setNote(h.note ?? ""); setComment(h.comment ?? "");
    setDiscount(h.discount ?? ""); setDiscMode(h.discMode ?? "amt"); setCredit(!!h.credit); setPays(h.pays ?? [{ method: "cash", amount: "" }]);
    setDueDate(h.dueDate ?? ""); setRemindN(h.remindN ?? "7"); setTaxRate(h.taxRate ?? "0");
    saveHolds(holds.filter((x) => x.id !== h.id)); setHoldsOpen(false);
    toast(t("رجّعنا الفاتورة المعلّقة — كمّلها واحفظها", "Held invoice restored — finish it and save"), "ok");
  }
  function dropHold(id: number) { saveHolds(holds.filter((x) => x.id !== id)); }
  function dropDraft() { try { localStorage.removeItem(DKEY); } catch { /* ignore */ } setDraftAt(null); }
  function restoreDraft() {
    try {
      const d = JSON.parse(localStorage.getItem(DKEY) || "null"); if (!d) return;
      const map = new Map<number, { p: P; v: V }>(); for (const p of products) for (const v of p.variants) map.set(v.variant_id, { p, v });
      const ls: Line[] = (d.lines ?? []).flatMap((x: any) => { const hit = map.get(x.variant_id); return hit ? [{ v: hit.v, p: hit.p, qty: x.qty, cost: x.cost ?? "", retail: x.retail ?? String(n(hit.v.retail_price)), min: x.min ?? "", ld: x.ld ?? "", lm: x.lm ?? "pct" }] : []; });
      setLines(ls); setItems(d.items ?? []); setSupplier(d.supplier ?? ""); setNote(d.note ?? ""); setComment(d.comment ?? ""); setDiscount(d.discount ?? ""); setDiscMode(d.discMode ?? "amt");
      setCredit(!!d.credit); setPaidNow(d.paidNow ?? ""); setDueDate(d.dueDate ?? ""); setRemindN(d.remindN ?? "7"); setPays(d.pays ?? [{ method: "cash", amount: "" }]);
      toast(t("تم استرجاع المسودة", "Draft restored"), "ok");
    } catch { /* ignore */ }
  }
  const swapVariant = (oldId: number, nv: V) => setLines((ls) => ls.map((l) => (l.v.variant_id === oldId ? { ...l, v: nv } : l)));
  const effPaid = eff.reduce((s, p) => s + n(p.amount), 0);
  const taxAmount = r2(Math.max(0, Math.min(100, n(taxRate))) / 100 * Math.max(0, subtotal - disc));
  const totalDiscount = r2(lineDiscTotal + disc);
  const pieces = lines.reduce((s, l) => s + l.qty, 0) + items.reduce((s, it) => s + it.rows.reduce((a, r) => a + n(r.qty), 0), 0);
  const totalProfit = r2(lines.reduce((s, l) => s + (n(l.retail) - netU(l)) * l.qty, 0));
  const grandTotal = r2(total + taxAmount);

  const IC = { truck: "M3 7h11v9H3zM14 10h4l3 3v3h-7zM6.5 19a1.5 1.5 0 100-3 1.5 1.5 0 000 3zm11 0a1.5 1.5 0 100-3 1.5 1.5 0 000 3z",
    hash: "M5 9h14M5 15h14M10 4L8 20M16 4l-2 16", cal: "M4 6h16v14H4zM8 3v4M16 3v4M4 10h16", home: "M3 11l9-8 9 8v9H3z",
    wallet: "M3 7h16a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2zM3 7l2-3h11l2 3M16 13h3", list: "M4 6h16M4 12h16M4 18h10",
    clock: "M12 21a9 9 0 100-18 9 9 0 000 18zM12 7v5l3 2", hour: "M6 3h12M6 21h12M8 3v4l4 4 4-4V3M8 21v-4l4-4 4 4v4",
    note: "M5 4h9l5 5v11H5zM14 4v5h5", clip: "M8 12l5-5a3 3 0 114 4l-7 7a4 4 0 11-6-6l7-7", trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13", filter: "M3 5h18l-7 8v6l-4 2v-8z",
    search: "M11 19a8 8 0 100-16 8 8 0 000 16zM21 21l-4.3-4.3", card: "M3 6h18v12H3zM3 10h18", up: "M12 16V4M7 9l5-5 5 5M4 20h16", plus: "M12 5v14M5 12h14", check: "M4 12l5 5L20 6", save: "M4 4h12l4 4v12H4zM8 4v6h8V4M8 20v-6h8v6", print: "M6 9V3h12v6M6 18H4v-7h16v7h-2M8 14h8v7H8z", menu: "M4 7h16M4 12h16M4 17h16", down: "M6 9l6 6 6-6" };

  return (
    <div className="flex min-h-[calc(100vh-2.75rem)] flex-col overflow-x-hidden xl:h-[calc(100vh-2.75rem)] xl:overflow-hidden">
      <header data-pur-header className="noprint relative z-40 flex h-[56px] shrink-0 items-center gap-2 border-b border-white/10 px-3 text-white" style={{ background: "rgb(var(--bg))" }}>
        <Link href="/" className="flex shrink-0 items-center gap-2 ps-1" aria-label="home"><MahalLockup height={24} /></Link>
        <span className="mx-1 hidden h-7 w-px bg-white/15 sm:block" />
        <div className="hidden shrink-0 items-center gap-1.5 text-[12px] font-bold sm:flex">
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M8 3v4M16 3v4M3 11h18" /></svg>
          <span>{dateStr}</span><span className="num text-mute">{timeStr}</span>
        </div>
        <div className="flex h-9 shrink-0 items-center gap-1.5 rounded-full px-2 text-[13px] font-black" style={{ background: "rgb(var(--panel2))", color: "rgb(var(--accent))" }}>
          <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M3 10l1.5-5h15L21 10M4 10v9h16v-9M4 10h16" /><path d="M9 19v-5h6v5" /></svg>
          {warehouses.length > 1 ? <select value={warehouseId ?? ""} onChange={(e) => setWarehouseId(Number(e.target.value))} aria-label={t("المخزن", "Warehouse")} className="max-w-[9rem] cursor-pointer appearance-none bg-transparent text-[13px] font-black outline-none" style={{ color: "rgb(var(--accent))" }}>{warehouses.map((w) => <option key={w.id} value={w.id} className="text-black">{w.name}</option>)}</select> : <span className="truncate">{warehouses[0]?.name ?? t("الفرع الرئيسي", "Main branch")}</span>}
        </div>
        <div className="mx-auto flex items-center gap-1">
          <nav data-cf-skip aria-label={t("التنقل", "Navigation")} className="flex items-center gap-0.5 rounded-full bg-white/10 p-1">
            <Link href="/sales" title={t("المبيعات", "Sales")} className="grid h-7 w-7 place-items-center rounded-full text-mute hover:bg-white/15"><Icon name="cart" className="h-4 w-4" /></Link>
            <Link href="/purchases" aria-current="page" title={t("المشتريات", "Purchases")} className="grid h-7 w-7 place-items-center rounded-full text-white shadow" style={{ background: "rgb(var(--accent))" }}><Icon name="truck" className="h-4 w-4" /></Link>
            <Link href="/inventory" title={t("المخزون", "Inventory")} className="grid h-7 w-7 place-items-center rounded-full text-mute hover:bg-white/15"><Icon name="stock" className="h-4 w-4" /></Link>
            <Link href="/products" title={t("المنتجات", "Products")} className="grid h-7 w-7 place-items-center rounded-full text-mute hover:bg-white/15"><Icon name="box" className="h-4 w-4" /></Link>
            <Link href="/reports" title={t("التقارير", "Reports")} className="grid h-7 w-7 place-items-center rounded-full text-mute hover:bg-white/15"><Icon name="chart" className="h-4 w-4" /></Link>
          </nav>
        </div>
        <div className="flex shrink-0 items-center gap-1 rounded-full bg-white/10 p-1">
          <BackButton onDark />
          <button data-new-purchase onClick={startNew} className="whitespace-nowrap rounded-full px-3 py-1.5 text-[13px] font-black text-white shadow" style={{ background: "rgb(var(--accent))" }}>{t("+ فاتورة شراء", "+ New purchase")}</button>
          {holds.length > 0 && <button data-open-holds data-held-notice onClick={() => setHoldsOpen(true)} title={t("افتح الفواتير المعلّقة", "Open the held invoices")}
            className="flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full bg-amber-400 px-3 py-1.5 text-[13px] font-black text-[#3a2600] shadow-[0_0_0_2px_rgba(251,191,36,.35)] hover:brightness-105">
            <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><path d="M6 3v18M6 4h11l-2.5 4L17 12H6" /></svg>
            {t("فاتورة معلقة", "Invoice held")} <span className="num rounded-full bg-[#3a2600]/15 px-1.5">{num(holds.length)}</span></button>}
          <button data-open-log onClick={() => setHistOpen(true)} className="whitespace-nowrap rounded-full bg-white/10 px-3 py-1.5 text-[13px] font-black text-white hover:bg-white/20">{t("سجل المشتريات", "Purchase log")}</button>
          <ThemeToggle onDark />
        </div>
      </header>

      <div data-cf-root="pur" className="flex min-h-0 flex-1 flex-row gap-3 rounded-t-3xl p-3 lg:p-4" style={{ background: "rgb(var(--bg))", position: "relative" }}>
        <aside data-pur-rail className="noprint flex w-[62px] shrink-0 flex-col gap-1 overflow-y-auto rounded-2xl bg-panel2 p-1 text-white">
          <div className="flex flex-1 flex-col gap-1">
            <button data-complete disabled={busy || !!problem} onClick={save} title={t("اعتماد الفاتورة", "Save invoice")} className="flex flex-col items-center justify-center gap-0.5 rounded-xl bg-accent px-1 py-1.5 text-white disabled:opacity-40"><span className="text-[11px] font-black leading-none">F12</span><span className="text-[9px] font-bold leading-none opacity-80">{t("حفظ", "Save")}</span></button>
            <button type="button" data-side-add onClick={() => setAddAsk(true)} title={t("إضافة صنف", "Add item")} className="flex flex-col items-center justify-center gap-0.5 rounded-xl bg-white/10 px-1 py-1.5 hover:bg-white/20"><span className="text-[11px] font-black leading-none">F7</span><span className="text-[9px] font-bold leading-none opacity-80">{t("إضافة", "Add")}</span></button>
            <button type="button" data-side-draft onClick={saveDraft} disabled={pcount === 0} title={t("حفظ كمسودة", "Save draft")} className="flex flex-col items-center justify-center gap-0.5 rounded-xl bg-white/10 px-1 py-1.5 hover:bg-white/20 disabled:opacity-40"><span className="text-[11px] font-black leading-none">F3</span><span className="text-[9px] font-bold leading-none opacity-80">{t("مسودة", "Draft")}</span></button>
            <button type="button" data-side-print onClick={printInvoice} disabled={pcount === 0} title={t("طباعة", "Print")} className="flex flex-col items-center justify-center gap-0.5 rounded-xl bg-white/10 px-1 py-1.5 hover:bg-white/20 disabled:opacity-40"><span className="text-[11px] font-black leading-none">F4</span><span className="text-[9px] font-bold leading-none opacity-80">{t("طباعة", "Print")}</span></button>
            <button type="button" data-side-new onClick={startNew} title={t("فاتورة جديدة", "New invoice")} className="flex flex-col items-center justify-center gap-0.5 rounded-xl bg-white/10 px-1 py-1.5 hover:bg-white/20"><span className="text-[11px] font-black leading-none">F10</span><span className="text-[9px] font-bold leading-none opacity-80">{t("جديد", "New")}</span></button>
            <button type="button" data-side-qty onClick={() => focusLine("qty")} title={t("تغيير كمية", "Change qty")} className="flex flex-col items-center justify-center gap-0.5 rounded-xl bg-white/10 px-1 py-1.5 hover:bg-white/20"><span className="text-[11px] font-black leading-none">F5</span><span className="text-[9px] font-bold leading-none opacity-80">{t("كمية", "Qty")}</span></button>
            <button type="button" data-side-price onClick={() => focusLine("cost")} title={t("تغيير سعر الشراء", "Change cost")} className="flex flex-col items-center justify-center gap-0.5 rounded-xl bg-white/10 px-1 py-1.5 hover:bg-white/20"><span className="text-[11px] font-black leading-none">F6</span><span className="text-[9px] font-bold leading-none opacity-80">{t("سعر", "Price")}</span></button>
            <button type="button" data-side-del onClick={delSel} title={t("حذف صنف", "Delete item")} className="flex flex-col items-center justify-center gap-0.5 rounded-xl bg-white/10 px-1 py-1.5 hover:bg-white/20"><span className="text-[11px] font-black leading-none">F8</span><span className="text-[9px] font-bold leading-none opacity-80">{t("حذف", "Delete")}</span></button>
          </div>
        </aside>

        <div data-cf-root="pur-main" className="flex min-h-0 min-w-0 flex-1 flex-col gap-1.5">
          {editId && <div data-pur-edit-banner className="noprint flex shrink-0 flex-wrap items-center gap-2 rounded-xl border border-accent/40 bg-accent/10 px-3 py-1 text-[12px] font-bold">
            <span>{t(`بتعدل الفاتورة ${editNo}`, `Editing invoice ${editNo}`)}</span>
            <button onClick={() => { setEditId(null); setEditNo(""); resetAll(); router.replace("/purchases"); }} className="ms-auto rounded-lg border border-accent/50 px-2 py-0.5 text-accent">{t("إلغاء التعديل", "Stop editing")}</button>
          </div>}
          {draftAt && <div data-pur-draft-banner className="noprint flex shrink-0 flex-wrap items-center gap-2 rounded-xl border border-warn/40 bg-warn/10 px-3 py-1 text-[12px] font-bold">
            <span>{t("عندك مسودة محفوظة على الجهاز", "You have a saved draft on this PC")}</span>
            <button onClick={restoreDraft} className="rounded-lg bg-warn px-2 py-0.5 text-white">{t("استرجاع", "Restore")}</button>
            <button onClick={dropDraft} className="rounded-lg border border-warn/50 px-2 py-0.5 text-warn">{t("حذف", "Delete")}</button>
          </div>}

          <div className="flex min-h-0 flex-1 gap-2">
            <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-1.5">
              <div ref={stripRef} data-pur-strip className="noprint relative z-30 shrink-0">
                <div className="flex flex-wrap items-stretch justify-start gap-2">
                  <div className="flex h-[88px] w-[7.6rem] shrink-0 flex-col justify-center gap-0.5 rounded-2xl border border-line bg-panel px-2.5">
                    <span className="whitespace-nowrap text-[11px] font-bold text-mute">{t("رقم فاتورة الشراء", "Purchase invoice")}</span>
                    <span className="num truncate text-[14px] font-black leading-6 tracking-tight text-ink" data-invoice-number>{nextNumber}</span>
                    <span className="num truncate text-[10.5px] font-bold text-mute" data-invoice-count>{num(pcount)} {t("صنف", "items")} · {num(pieces)} {t("قطعة", "pcs")}</span>
                  </div>
                  <div className="flex h-[88px] w-[7.5rem] shrink-0 flex-col items-center justify-center gap-1 rounded-2xl border border-line bg-panel px-3" data-pur-user>
                    <span className="whitespace-nowrap text-[11px] font-bold text-mute">{t("المستلم", "Received by")}</span>
                    <span aria-hidden="true" className="grid h-[20px] w-[20px] shrink-0 place-items-center rounded-[7px] bg-gradient-to-b from-accent to-accent text-white shadow-[0_2px_0_rgb(var(--accent)),inset_0_1px_0_rgba(255,255,255,.6)]">
                      <svg viewBox="0 0 24 24" className="h-[12px] w-[12px]" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round"><circle cx="12" cy="8" r="3.1" /><path d="M5.5 20c0-3.2 2.9-5.3 6.5-5.3s6.5 2.1 6.5 5.3" /></svg>
                    </span>
                    <span className="flex h-[18px] min-w-0 items-center justify-center gap-1">
                      <span className="truncate text-[12px] font-black leading-[18px] text-ink" dir="auto">{whoAmI(me, lang).name}</span>
                      <span className="shrink-0 rounded-full bg-panel2 px-1.5 py-0.5 text-[10px] font-bold text-accent">{whoAmI(me, lang).role}</span>
                    </span>
                  </div>
                  <div className="flex h-[88px] w-[17.5rem] min-w-0 shrink-0 items-center gap-2 rounded-2xl border border-line bg-panel px-4">
                    <div className="flex min-w-0 flex-1 items-center gap-1.5">
                      {!searchOpen && <button type="button" data-pur-search onClick={() => { setSearchOpen(true); setListOpen(true); setTimeout(() => search.current?.focus(), 0); }}
                        className="flex h-14 min-w-0 flex-1 items-center gap-3 rounded-full bg-gradient-to-b from-accent to-accent px-5 text-start text-[18px] font-black text-white shadow-[0_6px_16px_rgba(79,35,252,0.28)] transition hover:brightness-110">
                        <svg viewBox="0 0 24 24" className="h-6 w-6 shrink-0 text-white/90" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
                        <span className="truncate">{t("البحث عن صنف", "Search for an item")}</span>
                      </button>}
                      {searchOpen && <div className="flex min-w-0 flex-1 items-center gap-2 rounded-2xl border-2 border-accent/50 bg-panel px-3 shadow-sm focus-within:border-accent">
                        <svg viewBox="0 0 24 24" className="h-6 w-6 shrink-0 text-accent" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
                        <input ref={search} value={q} onFocus={() => setListOpen(true)} onClick={() => setListOpen(true)} onChange={(e) => { const v = e.target.value; setQ(v); setListOpen(true); setTab("catalog"); const code = latinDigits(v).trim(); if (code.length >= 6) { const hit = byBarcode.get(code); if (hit) { add(hit.p, hit.v, true); setQ(""); } } }} onKeyDown={(e) => { if (e.key === "Enter") onEnter(); if (e.key === "Escape") { setListOpen(false); setSearchOpen(false); } }} aria-label="search" autoComplete="off"
                          placeholder={t("امسح الباركود أو ابحث بالاسم / الكود ...", "Scan a barcode or search by name / code ...")} className="h-11 w-full bg-transparent text-lg font-bold text-ink outline-none placeholder:font-semibold placeholder:text-mute" />
                        <button onClick={() => { if (q) { setQ(""); search.current?.focus(); } else { setListOpen(false); setSearchOpen(false); } }} className="text-2xl leading-none text-mute" aria-label="clear">×</button>
                      </div>}
                    </div>
                    <button type="button" data-st-add onClick={onEnter} title={t("أضف", "Add")} className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-accent text-white"><svg viewBox="0 0 24 24" className="h-7 w-7" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12l5 5 9-10" /></svg></button>
                  </div>
                  <div className="relative flex h-[72px] shrink-0 flex-col justify-center gap-0.5 rounded-2xl border border-line bg-panel px-2.5" data-pur-supplier>
                    <div className="flex items-center gap-1.5">
                      <span className="whitespace-nowrap text-xs font-bold text-mute">{t("المورد", "Supplier")}</span>
                      <span className="flex min-w-0 items-stretch gap-1">
                        <select data-supplier-input aria-label="supplier" value={supplierId}
                          onChange={(e) => { const v = e.target.value; setSupplierId(v); setSupplier((suppliers.data ?? []).find((x) => String(x.id) === v)?.name ?? ""); }}
                          className="h-6 w-[10rem] min-w-0 rounded-lg border border-line bg-panel2 px-1 text-[11.5px] font-bold text-ink outline-none focus:border-accent">
                          <option value="">{t("اختار مورد", "Pick supplier")}</option>
                          {(suppliers.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}{s.phone ? ` — ${s.phone}` : ""}</option>)}
                        </select>
                        <button type="button" data-supplier-add onClick={() => { setSupForm({ name: "", phone: "" }); setSupOpen(true); }}
                          title={t("إضافة مورد", "Add supplier")}
                          className="flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-accent text-white text-sm font-black">+</button>
                      </span>
                    </div>
                  </div>
                </div>

                {listOpen && <div role="listbox" data-pur-results aria-label="items" className="noprint absolute inset-x-0 top-full z-40 mt-1 flex max-h-[56vh] min-h-0 flex-col overflow-y-auto rounded-xl border-2 border-line bg-panel shadow-2xl">
                  <div className="sticky top-0 z-10 flex items-center gap-2 border-b border-line bg-panel2 px-2 py-1 text-[11px] font-bold text-ink">
                    <span className="flex-1">{t("نتايج البحث", "Search results")} <span className="num font-normal text-mute">({shown.length} {t("صنف", "items")})</span></span>
                    <span className="w-16 text-center">{t("آخر شراء", "Last cost")}</span>
                    <span className="w-16 text-center">{t("المتاح", "Stock")}</span>
                  </div>
                  {cat.loading && !products.length ? <div className="p-6 text-center text-sm text-mute">...</div>
                    : shown.length === 0 ? <>
                      {askNew && <div data-new-item-ask className="flex flex-wrap items-center gap-2 border-b border-line bg-panel2 px-3 py-2 text-[12px] font-black text-ink">
                        <span className="min-w-0 flex-1">{t(`الصنف «${qText}» مش موجود. تحب تضيفه كصنف جديد؟`, `Item “${qText}” is not here. Add it as a new item?`)}</span>
                        <button type="button" data-new-item-yes onClick={() => { setEditing({ ...emptyItem(brands.data?.length === 1 ? brands.data[0].name : ""), name: qText }); setCreateNow(true); setListOpen(false); }} className="rounded bg-accent px-3 py-1 text-white">{t("نعم", "Yes")}</button>
                        <button type="button" data-new-item-no onClick={() => setNoNew(qText)} className="rounded border border-line bg-panel px-3 py-1">{t("لا", "No")}</button>
                      </div>}
                      <div className="p-6 text-center text-sm text-mute">{t("مفيش نتائج", "No results")}</div></>
                    : shown.slice(0, 80).map((p) => {
                      const stock = p.variants.reduce((s2, v) => s2 + n(v.on_hand), 0);
                      const costs = p.variants.map((v) => v.wholesale_price).filter((x) => x != null).map((x) => n(x));
                      const hist = pastOf(p).length;
                      return <button key={p.product_id} onClick={() => { setListOpen(false); hist ? addAllHistory(p) : openProduct(p); }} data-pick-card title={p.code ?? ""}
                        className="flex w-full items-center gap-2 border-b border-line px-2 py-1 text-start text-[12px] font-bold text-ink hover:bg-panel2">
                        <Thumb name={p.name} size={26} />
                        <span className="min-w-0 flex-1 truncate">{p.name}<span className="ms-1 text-[10.5px] font-bold text-mute">{p.brand_name}{hist ? ` · ${t("اتشرى قبل كده", "bought before")}` : ""}</span></span>
                        <span className="num w-16 text-center text-[11.5px] text-accent">{showCost && costs.length ? num(Math.min(...costs)) : "—"}</span>
                        <span className="flex w-16 justify-center"><AvailPill qty={stock} compact /></span>
                      </button>;
                    })}
                </div>}
              </div>

              <section className="flex min-h-[7rem] min-w-0 flex-1 flex-col overflow-hidden rounded-2xl border border-line bg-panel" data-pur-grid>
                <div className="min-h-0 flex-1 overflow-auto">
                  <table data-invoice-table className="h-full w-full table-fixed text-sm [&>tbody>tr]:h-[40px] [&>tbody>tr]:border-b-2 [&>tbody>tr]:border-line [&>thead>tr>th]:border-s [&>thead>tr>th]:border-line [&>thead>tr>th:first-child]:border-s-0 [&>tbody>tr>td]:border-s [&>tbody>tr>td]:border-line [&>tbody>tr>td:first-child]:border-s-0">
                    <colgroup><col style={{ width: "1.9rem" }} /><col /><col style={{ width: "3.8rem" }} /><col style={{ width: "5.6rem" }} /><col style={{ width: "2.7rem" }} /><col style={{ width: "3.0rem" }} /><col style={{ width: "3.2rem" }} /><col style={{ width: "3.9rem" }} /><col style={{ width: "4.2rem" }} /><col style={{ width: "3.6rem" }} /><col style={{ width: "3.6rem" }} /><col style={{ width: "4.2rem" }} /><col style={{ width: "2.75rem" }} /></colgroup>
                    <thead className="sticky top-0 z-10 bg-panel2 text-white [&>tr>th]:bg-panel2 [&>tr>th]:text-white/90"><tr>
                      <th className="px-1 py-2 text-center text-sm font-bold">#</th>
                      <th className="px-1 py-2 text-start text-sm font-bold">{t("الصنف", "Item")}</th>
                      <th className="overflow-hidden whitespace-nowrap px-1 py-2 text-center text-[13px] font-bold">{t("المقاس", "Size")}</th>
                      <th className="overflow-hidden whitespace-nowrap px-1 py-2 text-center text-[13px] font-bold">{t("اللون", "Colour")}</th>
                      <th className="overflow-hidden whitespace-nowrap px-0.5 py-2 text-center text-[12.5px] font-bold">{t("وحدة", "Unit")}</th>
                      <th className="overflow-hidden whitespace-nowrap px-1 py-2 text-center text-[13px] font-bold">{t("المتاح", "Stock")}</th>
                      <th className="overflow-hidden whitespace-nowrap px-0.5 py-2 text-center text-[13px] font-bold">{t("الكمية", "Qty")}</th>
                      <th className="overflow-hidden px-0.5 py-2 text-center text-[12.5px] font-bold leading-tight">{t("سعر الشراء", "Cost")}</th>
                      <th className="overflow-hidden whitespace-nowrap px-0.5 py-2 text-center text-[13px] font-bold">{t("الإجمالي", "Total")}</th>
                      <th className="overflow-hidden px-0.5 py-2 text-center text-[12px] font-bold leading-tight">{t("أرباح", "Profit")}</th>
                      <th className="overflow-hidden whitespace-nowrap px-0.5 py-2 text-center text-[13px] font-bold">{t("خصم", "Disc")}</th>
                      <th className="overflow-hidden whitespace-nowrap px-0.5 py-2 text-center text-[13px] font-bold">{t("الباقي", "Final")}</th>
                      <th className="px-0.5 py-2" />
                    </tr></thead>
                    <tbody>
                      {pcount === 0 && <tr><td colSpan={13} className="py-10 text-center">
                        <div className="text-[15px] font-black text-ink">{t("امسح باركود أو اكتب اسم صنف في الخانة اللي فوق", "Scan a barcode or type an item name in the box above")}</div>
                        <div className="mt-1 text-[12px] font-bold text-mute">{t("أو اضغط «إضافة صنف للفاتورة» تحت، وهنسألك: موجود عندك ولا صنف جديد؟", "Or press “Add an item to the invoice” below and we ask: already have it, or a new item?")}</div>
                      </td></tr>}
                      {items.map((it, i) => <tr key={it.key} className="border-t border-line" data-new-line>
                        <td className="num px-1 py-0.5 text-center text-sm">{i + 1}</td>
                        <td className="overflow-hidden px-1 py-0.5"><div className="truncate text-[15px] font-extrabold leading-tight">{it.name} <span className="rounded-full bg-accent/15 px-1.5 py-0.5 text-[10px] font-black text-accent">{t("جديد", "New")}</span></div>
                          <div className="truncate text-[10.5px] font-bold text-mute">{it.brand}{it.category ? ` · ${it.category}` : ""} · {t(`${num(it.rows.length)} مقاس/لون`, `${num(it.rows.length)} sizes/colours`)}</div></td>
                        <td className="px-0.5 py-0.5 text-center text-[12px] font-bold text-mute">{t("متعدد", "Multi")}</td>
                        <td className="px-0.5 py-0.5 text-center text-[12px] font-bold text-mute">{t("متعدد", "Multi")}</td>
                        <td className="px-0.5 py-0.5 text-center text-[12px]">{t("قطعة", "pc")}</td>
                        <td className="num px-1 py-0.5 text-center text-[13px] font-bold">—</td>
                        <td className="num px-0.5 py-0.5 text-center text-[14px] font-bold">{num(it.rows.reduce((a, r) => a + n(r.qty), 0))}</td>
                        <td className="px-0.5 py-0.5"><input value={it.cost} onChange={(e) => setItems((xs) => xs.map((x) => x.key === it.key ? { ...x, cost: latinDigits(e.target.value) } : x))} inputMode="decimal" dir="ltr" aria-label="cost" className="num h-8 w-full rounded-xl border border-transparent bg-transparent px-1 text-center text-[15px] font-bold text-ink outline-none hover:border-line focus:border-accent focus:bg-panel" /></td>
                        <td className="num px-0.5 py-0.5 text-center text-[14px] font-black" data-line-gross>{num(it.rows.reduce((a, r) => a + n(r.qty) * rowCost(it, r), 0))}</td>
                        <td className="num px-0.5 py-0.5 text-center text-[13px] font-bold text-mute">—</td>
                        <td className="px-0.5 py-0.5 text-center text-[12px] text-mute">—</td>
                        <td className="num px-0.5 py-0.5 text-center text-[15px] font-black">{num(it.rows.reduce((a, r) => a + n(r.qty) * rowCost(it, r), 0))}</td>
                        <td className="px-0.5 py-0.5 text-center"><div className="flex justify-center gap-1">
                          <button onClick={() => setEditing(it)} className="text-[13px] font-bold text-accent" aria-label="edit">✎</button>
                          <button onClick={() => setItems((x) => x.filter((y) => y.key !== it.key))} className="grid h-7 w-7 place-items-center rounded-lg bg-[rgb(var(--bad))] text-white shadow-[0_2px_6px_rgba(190,30,45,0.35)] hover:brightness-110" aria-label="remove">×</button></div></td>
                      </tr>)}
                      {lines.map((l, i) => {
                        const id = l.v.variant_id;
                        const allV = [...l.p.variants, ...(extraVars[l.p.product_id] ?? [])];
                        const sameC = allV.filter((v) => (v.color_name ?? "") === (l.v.color_name ?? ""));
                        const sameS = allV.filter((v) => (v.size_name ?? "") === (l.v.size_name ?? ""));
                        const gross = l.qty * n(l.cost);
                        const profit = (n(l.retail) - netU(l)) * l.qty;
                        return <tr key={id} data-line data-sel={id === lastId ? "1" : "0"} className={id === lastId ? "bg-accent/20" : ""} onClick={() => setLastId(id)}>
                          <td className="num px-1 py-0.5 text-center text-sm">{items.length + i + 1}</td>
                          <td className="overflow-hidden px-1 py-0.5"><div className="truncate text-[15px] font-extrabold leading-tight" title={l.p.name}>{l.p.name}{l.fresh && <span data-fresh-variant className="ms-1 rounded-full bg-accent/15 px-1.5 py-0.5 text-[10px] font-black text-accent">{t("لون جديد", "New colour")}</span>}</div>
                            <LineTypeFields line={l} onSet={(k, v) => setTf(id, k, v)} />
                          </td>
                          <td className="px-0.5 py-0.5 text-center" data-size>{sameC.length > 1 ? <select value={l.v.size_name ?? ""} onClick={(e) => e.stopPropagation()} onChange={(e) => { const nv = sameC.find((v) => (v.size_name ?? "") === e.target.value); if (nv) swapVariant(id, nv); }} aria-label="size" className="num w-full cursor-pointer appearance-none rounded-lg border border-transparent bg-transparent py-0.5 text-center text-[13px] font-bold text-ink outline-none hover:border-line focus:border-accent">{sameC.map((v) => <option key={v.variant_id} value={v.size_name ?? ""}>{v.size_name || "—"}</option>)}</select> : <div className="num truncate text-[13px] font-bold">{l.v.size_name || "—"}</div>}</td>
                          <td className="px-0.5 py-0.5 text-center" data-color>{editColour === id
                              ? <input list={`cl-${id}`} defaultValue={colorName(l.v.color_name, lang)} autoFocus onClick={(e) => e.stopPropagation()} onBlur={(e) => { setColour(id, e.target.value); setEditColour(null); }} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); setColour(id, e.currentTarget.value); setEditColour(null); } if (e.key === "Escape") { e.stopPropagation(); setEditColour(null); } }} aria-label="color" className="w-full rounded-lg border border-transparent bg-transparent py-0.5 text-center text-[13px] font-bold text-ink outline-none hover:border-line focus:border-accent focus:bg-panel" />
                              : <div role="button" tabIndex={0} data-color-view onClick={(e) => { e.stopPropagation(); setEditColour(id); }} onKeyDown={(e) => { if (e.key === "Enter") { e.stopPropagation(); setEditColour(id); } }} title={colorName(l.v.color_name, lang)} className="w-full cursor-text truncate rounded-lg py-0.5 text-center text-[13px] font-bold text-ink hover:bg-panel2">{colorName(l.v.color_name, lang) || "—"}</div>}
                            <datalist id={`cl-${id}`}>
                              {Array.from(new Set(l.p.variants.map((v) => v.color_name ?? ""))).filter(Boolean).map((c) => <option key={"own-" + c} value={colorName(c, lang)} />)}
                              {(colorsList.data ?? []).map((c) => colorName(c.name, lang)).filter((c) => !l.p.variants.some((v) => colorName(v.color_name, lang) === c)).map((c) => <option key={"sys-" + c} value={c} />)}
                            </datalist></td>
                          <td className="whitespace-nowrap px-0.5 py-0.5 text-center text-[12px]">{t("قطعة", "pc")}</td>
                          <td className="num overflow-hidden whitespace-nowrap px-1 py-0.5 text-center text-[13.5px] font-bold">{num(n(l.v.on_hand))}</td>
                          <td className="px-0.5 py-0.5"><span data-line-qty className="block"><QtyBox key={id + ":" + l.qty + ":" + bump} q={l.qty} onSet={(x) => setQtyTo(id, x)} /></span></td>
                          <td className="px-0.5 py-0.5"><input value={l.cost} onClick={(e) => e.stopPropagation()} onChange={(e) => patchLine(id, { cost: latinDigits(e.target.value) })} inputMode="decimal" dir="ltr" aria-label="cost" data-line-cost className="num h-8 w-full rounded-xl border border-transparent bg-transparent px-1 text-center text-[15px] font-bold text-ink outline-none transition hover:border-line focus:border-accent focus:bg-panel" /></td>
                          <td className="num overflow-hidden whitespace-nowrap px-0.5 py-0.5 text-center text-[14px] font-black" data-line-gross>{num(gross)}</td>
                          <td className={cx("num overflow-hidden whitespace-nowrap px-0.5 py-0.5 text-center text-[13px] font-black", profit > 0 ? "text-[rgb(var(--ok))]" : profit < 0 ? "text-bad" : "text-mute")} data-line-profit>{num(profit)}</td>
                          <td className="px-0.5 py-0.5" data-line-disc><div className="flex items-center gap-0 rounded-xl border border-transparent transition hover:border-line focus-within:border-accent focus-within:bg-panel">
                            <input value={l.ld} onClick={(e) => e.stopPropagation()} onChange={(e) => patchLine(id, { ld: latinDigits(e.target.value), lm: "pct" })} onFocus={(e) => { const el = e.target; setTimeout(() => el.select(), 0); }} inputMode="decimal" dir="ltr" placeholder="0" aria-label="line-discount" className={cx("num h-8 w-full min-w-0 rounded-xl bg-transparent px-0.5 text-center text-[14px] font-bold outline-none placeholder:text-mute/60", n(l.ld) > 0 ? "text-warn" : "text-ink")} />
                            <span className="shrink-0 pe-1 text-[10px] font-black text-mute/70">%</span></div></td>
                          <td className="num overflow-hidden whitespace-nowrap px-0.5 py-0.5 text-center text-[16px] font-black" data-line-net>{num(l.qty * netU(l))}{n(l.ld) > 0 && <div className="text-[10px] font-bold leading-none text-warn">−{num(r2((n(l.cost) - netU(l)) * l.qty))}</div>}</td>
                          <td className="px-0.5 py-0.5 text-center"><button onClick={(e) => { e.stopPropagation(); void dropCreated(id); setQty(id, -l.qty); }} aria-label="remove" data-del className="mx-auto grid h-8 w-8 place-items-center rounded-lg bg-[rgb(var(--bad))] text-[17px] font-black leading-none text-white shadow-[0_2px_6px_rgba(190,30,45,0.35)] transition hover:brightness-110 active:translate-y-[1px]">×</button></td>
                        </tr>;
                      })}
                      <tr aria-hidden="true" style={{ height: "100%" }}><td colSpan={13} /></tr>
                    </tbody>
                  </table>
                </div>
                {pcount > 0 && <table className="w-full shrink-0 table-fixed text-sm [&>tfoot>tr>td]:border-s [&>tfoot>tr>td]:border-line [&>tfoot>tr>td:first-child]:border-s-0"><colgroup><col style={{ width: "1.9rem" }} /><col /><col style={{ width: "3.8rem" }} /><col style={{ width: "5.6rem" }} /><col style={{ width: "2.7rem" }} /><col style={{ width: "3.0rem" }} /><col style={{ width: "3.2rem" }} /><col style={{ width: "3.9rem" }} /><col style={{ width: "4.2rem" }} /><col style={{ width: "3.6rem" }} /><col style={{ width: "3.6rem" }} /><col style={{ width: "4.2rem" }} /><col style={{ width: "2.75rem" }} /></colgroup><tfoot data-lines-footer className="sticky bottom-0 bg-panel2 text-sm font-black"><tr><td colSpan={5} className="px-2 py-1 text-end">{t("الإجمالي", "Total")}</td><td className="num px-1 py-1 text-center">{num(pieces)}</td><td /><td className="num px-1 py-1 text-center">{num(subtotal)}</td><td className="num px-1 py-1 text-center">{num(totalProfit)}</td><td /><td className="num px-1 py-1 text-center">{num(subtotal)}</td><td /></tr></tfoot></table>}
              </section>

              <div className="noprint flex shrink-0 flex-wrap items-center gap-x-5 gap-y-0 bg-panel2 px-2 py-0.5 text-sm font-bold" data-price-info>
                {(() => { const sl = lines.find((x) => x.v.variant_id === lastId) ?? lines[lines.length - 1]; const f = (x: number | string | null | undefined) => (x == null || x === "" ? "-" : num(x)); return sl ? <>
                  <span className="whitespace-nowrap">{sl.p.name} <span className="font-semibold opacity-70">{[sl.v.size_name, sl.v.color_name && colorName(sl.v.color_name, lang)].filter(Boolean).join(" · ")}</span></span>
                  <span>{t("سعر البيع", "Retail")}: <b className="num">{f(sl.v.retail_price)}</b></span>
                  <span>{t("أقل بيع", "Lowest")}: <b className="num">{f(sl.v.min_price)}</b></span>
                  <span>{t("آخر شراء", "Last cost")}: <b className="num" data-info-last>{f(pastByVariant.get(sl.v.variant_id)?.cost)}</b></span>
                  <span>{t("المتاح", "Stock")}: <b className="num">{f(n(sl.v.on_hand))}</b></span></> : <span className="text-mute">{t("اختار صنف عشان تشوف سعره وآخر شراء والمتاح", "Select an item to see its price, last cost and stock")}</span>; })()}
              </div>
            </div>

            <aside className="noprint flex w-[300px] shrink-0 flex-col gap-2" data-pur-aside>
              <div className="flex min-h-0 flex-col gap-1 overflow-y-auto">
                <div className="flex flex-none flex-col items-stretch gap-1 rounded-xl border border-line bg-panel px-3 py-1.5" data-bottom-bar>
                  <div className="order-1 shrink-0 rounded-xl border border-line bg-panel2 px-3 py-2 shadow-sm" data-totals-box>
                    <div className="flex items-center justify-between gap-2">
                      <span className="whitespace-nowrap text-[12px] font-bold text-mute">{t("المجموع الفرعي", "Subtotal")}</span>
                      <span className="num text-base font-black leading-6" data-subtotal>{num(subtotal)}</span>
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="whitespace-nowrap text-[11px] text-mute">{t("أصناف / قطع", "Items / pcs")}</span>
                      <span className="num text-[11px] text-mute" data-counts>{num(pcount)} / {num(pieces)}</span>
                    </div>
                    {lineDiscTotal > 0 && <div className="flex items-center justify-between gap-2"><span className="whitespace-nowrap text-[11px] text-mute">{t("خصم أصناف", "Item discount")}</span><span className="num text-[11px] text-mute">{num(lineDiscTotal)}</span></div>}
                    <div className="mt-1 flex items-center justify-between gap-2">
                      <span className="whitespace-nowrap text-[11px] font-bold text-mute">{t("الخصم الكلي", "Total discount")}{discMode === "pct" && disc > 0 && <span className="num ms-1">={num(disc)}</span>}</span>
                      <span className="flex items-center gap-1"><input value={discount} onChange={(e) => setDiscount(latinDigits(e.target.value))} inputMode="decimal" dir="ltr" placeholder="0" aria-label={t("خصم", "Discount")} onFocus={(e) => { const el = e.target; setTimeout(() => el.select(), 0); }} onMouseUp={(e) => e.preventDefault()} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); (e.target as HTMLInputElement).blur(); } }} className="num h-7 w-16 rounded-lg border border-white/30 bg-white/15 px-1 text-center text-sm font-black text-white outline-none placeholder:text-white/50" />
                        <button onClick={() => setDiscMode(discMode === "amt" ? "pct" : "amt")} aria-label="discount-mode" title={t("غيّر بين مبلغ ونسبة", "Switch amount / percent")} className="h-7 rounded-lg bg-white/20 px-2 text-[11px] font-black text-white">{discMode === "pct" ? "%" : t("مبلغ", "Amt")}</button></span>
                    </div>
                    <div className="mt-0.5 flex items-center justify-between gap-2">
                      <span className="whitespace-nowrap text-[11px] font-bold text-mute">{t("الضريبة", "Tax")}</span>
                      <span className="flex items-center gap-1"><input value={taxRate} onChange={(e) => setTaxRate(latinDigits(e.target.value).replace(/[^0-9.]/g, ""))} inputMode="decimal" dir="ltr" aria-label="tax-rate" className="num h-7 w-12 rounded-lg border border-white/30 bg-white/15 px-1 text-center text-sm font-black text-white outline-none" /><span className="text-[11px]">%</span><span className="num text-[11px] text-mute" data-tax-amount>{num(taxAmount)}</span></span>
                    </div>
                    <div className="mt-1.5 flex items-center justify-between gap-2 border-t border-white/25 pt-1">
                      <span className="whitespace-nowrap text-[13px] font-bold text-ink">{t("الإجمالي النهائي", "Grand total")}</span>
                      <span className="num text-2xl font-black leading-8 text-accent" data-grand-total>{num(grandTotal)}</span>
                    </div>
                  </div>

                                      <div className="order-2 flex min-w-0 flex-none flex-col items-stretch gap-1.5" data-pay-area>
                      <div className="flex items-center justify-between gap-2">
                        <span className="whitespace-nowrap text-[11px] font-bold text-mute">{t("طريقة الدفع", "Payment method")}</span>
                        <label className="flex shrink-0 items-center gap-1 whitespace-nowrap rounded-lg bg-warn/10 px-1.5 py-0.5 text-[10px] font-bold" title={t("آجل: تدفع جزء دلوقتي والباقي على الحساب", "Credit: pay part now, the rest on account")}><input type="checkbox" data-credit-toggle checked={credit} onChange={(e) => { setCredit(e.target.checked); if (e.target.checked) setPays([{ method: pays[0]?.method ?? "cash", amount: pays[0]?.amount ?? "" }]); else setPays([{ method: pays[0]?.method ?? "cash", amount: "" }]); }} />{t("آجل", "Credit")}</label>
                      </div>
                      {!credit ? (<>
                        <div className="grid grid-cols-3 gap-1.5" data-pay-cards>
                          {(methods.data ?? []).slice(0, 3).map((m) => { const on = pays.length === 1 && pays[0].method === m.code; return <button key={m.code} type="button" onClick={() => setPays([{ method: m.code, amount: pays[0]?.amount ?? "" }])} className={cx("flex min-h-[30px] items-center justify-center rounded-xl border-2 px-1 py-0.5 text-center text-[10px] font-black leading-[1.15]", on ? "border-line bg-panel2 text-ink" : "border-line bg-panel text-mute")}>{lang === "ar" ? m.name_ar : m.name_en}</button>; })}
                        </div>
                        <div className="flex items-center justify-between gap-2">
                          <span className="flex shrink-0 items-center gap-1.5 text-[11px] font-bold text-mute">{t("المدفوع للمورد", "Paid")}</span>
                          <input data-paid-input inputMode="decimal" dir="ltr" aria-label={t("المدفوع", "Paid")}
                            value={pays[0]?.amount ?? ""}
                            onChange={(e) => setPays([{ method: pays[0]?.method ?? "cash", amount: latinDigits(e.target.value) }])}
                            placeholder={num(grandTotal)}
                            className="num h-8 w-24 rounded-lg border border-line bg-panel2 px-2 text-center text-sm font-black text-ink outline-none focus:border-accent" />
                        </div>
                        <button type="button" data-open-split onClick={() => setSplitOpen(true)} className="rounded-lg border border-accent/40 px-2 py-1 text-[10.5px] font-black text-accent">{t("تقسيم الدفع على أكتر من طريقة", "Split across more than one method")}</button>
                      </>) : (<>
                        <div className="space-y-1" data-credit-methods>
                          {pays.map((p, i) => (
                            <div key={i} className="flex items-center gap-1" data-credit-method-row>
                              <select value={p.method} onChange={(e) => setPays((x) => x.map((y, j) => (j === i ? { ...y, method: e.target.value } : y)))} aria-label={t("طريقة دفع المدفوع", "Method of the paid part")} className="h-8 min-w-0 flex-1 rounded-lg border border-line bg-panel2 px-1 text-[11px] font-black text-ink outline-none focus:border-accent">
                                {(methods.data ?? []).map((m) => <option key={m.code} value={m.code}>{lang === "ar" ? m.name_ar : m.name_en}</option>)}
                              </select>
                              <input value={p.amount} onChange={(e) => setPays((x) => x.map((y, j) => (j === i ? { ...y, amount: latinDigits(e.target.value) } : y)))} inputMode="decimal" dir="ltr" placeholder={t("المدفوع", "Paid")} aria-label="credit-amount" className="num h-8 w-20 rounded-lg border border-line bg-panel2 px-1 text-center text-[13px] font-black text-ink outline-none focus:border-accent" />
                              {pays.length > 1 && <button type="button" onClick={() => setPays((x) => x.filter((_, j) => j !== i))} className="shrink-0 px-1 text-lg leading-none text-bad" aria-label="remove-method">×</button>}
                            </div>
                          ))}
                          {pays.length < 2 && <button type="button" data-add-credit-method onClick={() => setPays((x) => [...x, { method: (methods.data ?? []).map((m) => m.code).find((c) => !x.some((y) => y.method === c)) ?? "cash", amount: "" }])} className="rounded-lg border border-dashed border-accent/50 px-2 py-1 text-[10.5px] font-black text-accent">+ {t("طريقة دفع تانية", "Another method")}</button>}
                        </div>
                        <div className="flex items-center justify-between rounded-lg bg-warn/10 px-2 py-1 text-[11px] font-bold"><span className="text-mute">{t("المدفوع دلوقتي", "Paid now")}</span><span className="num" data-credit-paid>{num(effPaid)}</span></div>
                      </>)}
                      <div className="flex items-center justify-between rounded-lg border border-line bg-panel px-2 py-1"><span className="flex items-center gap-1.5 text-[11px] font-bold text-mute">{credit ? t("الباقي آجل للمورد", "Left on credit") : t("المتبقي", "Remaining")}</span><span className={cx("num text-sm font-extrabold", rest > 0.005 ? "text-warn" : "")} data-due-amount>{num(Math.max(0, rest))}</span></div>
                      {(credit || rest > 0.005) && <div data-credit-terms className="grid grid-cols-2 gap-2 rounded-lg border border-warn/40 bg-warn/10 p-2">
                        <label className="text-[10.5px] font-semibold text-mute">{t("تاريخ السداد", "Due date")}<DateInput value={dueDate} onChange={setDueDate} aria-label="due-date" className="num mt-1 w-full rounded-lg border border-line bg-bg px-2 py-1 text-xs" /></label>
                        <label className="text-[10.5px] font-semibold text-mute">{t("ذكّرني كل (يوم)", "Remind every (days)")}<input value={remindN} onChange={(e) => setRemindN(latinDigits(e.target.value).replace(/[^0-9]/g, ""))} inputMode="numeric" dir="ltr" aria-label="remind-days" className="num mt-1 w-full rounded-lg border border-line bg-bg px-2 py-1 text-center text-xs font-bold" /></label>
                      </div>}
                      {problem && pcount > 0 && <div className="text-center text-[11px] font-semibold text-warn" data-pur-problem>{problem}</div>}
                    <div className="rounded-lg border border-line bg-panel px-2 py-1" data-attachments>
                      <div className="flex items-center justify-between">
                        <span className="flex items-center gap-1 text-[11px] font-bold text-mute"><I d={IC.clip} />{t("مرافقات الفاتورة", "Attachments")}</span>
                        <label className="cursor-pointer rounded-md border border-line px-2 py-0.5 text-[10px] font-black text-accent hover:border-accent">+ {t("إضافة", "Add")}
                          <input type="file" accept="image/*,application/pdf" multiple data-attach-input aria-label="attachment"
                            onChange={(e) => { const picked = Array.from(e.target.files ?? []); const good = picked.filter((f) => (/^image\//.test(f.type) || f.type === "application/pdf") && f.size <= 10 * 1024 * 1024); if (good.length < picked.length) toast(t("صور و PDF بس، وأقل من 10 ميجا", "Images or PDF only, under 10 MB"), "bad"); setFiles((xs) => [...xs, ...good.map((f) => ({ id: `${Date.now()}-${f.name}-${Math.random()}`, f }))]); e.target.value = ""; }}
                            className="hidden" />
                        </label>
                      </div>
                      {files.length === 0 ? <div className="pt-0.5 text-[10.5px] font-bold text-mute/80">{t("صورة أو PDF لفاتورة المورد", "Photo or PDF of the supplier invoice")}</div>
                        : <div className="mt-1 space-y-1" data-attach-list>
                          {files.map((it) => <div key={it.id} className="flex items-center gap-1 rounded-md border border-line bg-panel2 px-1.5 py-0.5">
                            <span className="min-w-0 flex-1 truncate text-[10.5px] font-bold" title={it.f.name}>{it.f.name}</span>
                            <button onClick={() => setFiles((xs) => xs.filter((x) => x.id !== it.id))} className="shrink-0 text-[12px] text-bad" aria-label="remove-attachment">×</button></div>)}
                        </div>}
                    </div>
                  </div>
                </div>
              </div>
              <button data-hold-now disabled={pcount === 0} onClick={holdNow} className="mb-1 flex h-9 shrink-0 items-center justify-center gap-1 rounded-xl border-2 border-line bg-white px-3 text-[13px] font-black text-ink disabled:opacity-40">{t("تعليق الفاتورة", "Hold invoice")} <span className="num text-[11px] opacity-70">({num(holds.length)})</span></button>
              <button data-complete-big disabled={busy || !!problem} onClick={save} className="mt-auto flex h-11 shrink-0 items-center justify-center gap-2 rounded-xl bg-accent px-3 text-[17px] font-black text-white shadow disabled:opacity-40">{busy ? "..." : t("إتمام الشراء", "Complete purchase")}</button>
            </aside>
          </div>

          <div className="noprint flex h-10 shrink-0 flex-wrap items-center gap-1.5 rounded-xl bg-panel2 px-1.5" data-action-bar>
            <label className="flex h-8 shrink-0 items-center gap-1 rounded-lg bg-white/15 px-2 text-[11px] font-bold text-white"><span>{t("الكمية", "Qty")}</span><input data-st-qty value={stQty} onChange={(e) => setStQty(latinDigits(e.target.value).replace(/[^0-9]/g, ""))} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); commitQuick(); } }} inputMode="numeric" dir="ltr" placeholder="1" aria-label="st-qty" className="num h-6 w-10 rounded bg-panel px-1 text-center text-sm font-black text-ink outline-none" /></label>
            <label className="flex h-8 shrink-0 items-center gap-1 rounded-lg bg-white/15 px-2 text-[11px] font-bold text-white"><span>{t("سعر الشراء", "Cost")}</span><input data-st-cost value={stCost} onChange={(e) => setStCost(latinDigits(e.target.value))} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); commitQuick(); } }} inputMode="decimal" dir="ltr" placeholder={t("تلقائي", "auto")} aria-label="st-cost" className="num h-6 w-16 rounded bg-panel px-1 text-center text-sm font-black text-ink outline-none" /></label>
            <label className="flex h-8 w-[11rem] shrink-0 items-center gap-1 rounded-lg bg-white/15 px-2 text-[11px] font-bold text-white"><span className="shrink-0">{t("ملاحظات", "Notes")}</span><textarea aria-label="invoice-note" value={note} onChange={(e) => setNote(e.target.value)} rows={1} maxLength={500} placeholder={t("ملاحظة على الفاتورة", "Invoice note")} className="h-6 min-w-0 flex-1 resize-none rounded bg-panel px-1 py-0.5 text-[11px] font-bold text-ink outline-none placeholder:text-mute" /></label>
            <label className="flex h-8 w-[13rem] shrink-0 items-center gap-1 rounded-lg bg-white/15 px-2 text-[11px] font-bold text-white" title={t("تعليق بيتطبع على الفاتورة", "A comment that prints on the invoice")}><span className="shrink-0">{t("تعليق الفاتورة", "Comment")}</span><input data-invoice-comment aria-label="invoice-comment" value={comment} onChange={(e) => setComment(e.target.value)} maxLength={200} placeholder={t("تعليق يطلع مطبوع", "Prints on the invoice")} className="h-6 min-w-0 flex-1 rounded bg-panel px-1 text-[11px] font-bold text-ink outline-none placeholder:text-mute" /></label>
            <button data-add-line onClick={() => setAddAsk(true)} className="flex h-8 shrink-0 items-center gap-1 rounded-lg bg-accent px-3 text-[12px] font-black text-white hover:brightness-110">+ {t("إضافة صنف للفاتورة", "Add an item")}</button>
            <button data-cancel-invoice onClick={() => setAskCancel(true)} disabled={pcount === 0} className="rounded-lg bg-white/10 px-3 py-1.5 text-[12px] font-bold text-white hover:bg-white/20 disabled:opacity-40">✕ {t("حذف الفاتورة", "Delete invoice")}</button>
          </div>
        </div>
      </div>

      <Modal open={supOpen} onClose={() => setSupOpen(false)} title={t("إضافة مورد", "Add supplier")}>
        <div className="space-y-2">
          <Field label={t("اسم المورد", "Supplier name")}>
            <Input data-sup-name autoFocus value={supForm.name} onChange={(e) => setSupForm({ ...supForm, name: e.target.value })} />
          </Field>
          <Field label={t("التليفون", "Phone")}>
            <Input data-sup-phone dir="ltr" value={supForm.phone} onChange={(e) => setSupForm({ ...supForm, phone: latinDigits(e.target.value) })} />
          </Field>
          <p className="text-[11.5px] font-bold text-mute">
            {t("المورد بيتسجل على الحسابات باسمه وتليفونه، والآجل بيروح على حسابه هو.", "The supplier is registered on the books with his name and phone; credit goes to his account.")}
          </p>
          <div className="flex justify-end gap-2">
            <Btn kind="ghost" onClick={() => setSupOpen(false)}>{t("إلغاء", "Cancel")}</Btn>
            <Btn data-sup-save disabled={supBusy || supForm.name.trim().length < 2} onClick={() => void addSupplier()}>
              {t("سجّل واختاره", "Save and pick")}</Btn>
          </div>
        </div>
      </Modal>
      <Modal open={addAsk} onClose={() => setAddAsk(false)} title={t("إضافة صنف للفاتورة", "Add an item to the invoice")}>
        <div className="space-y-3" data-add-ask>
          <div className="text-center text-[17px] font-black text-ink">{t("الصنف ده موجود عندك؟", "Do you already have this item?")}</div>
          <div className="grid gap-2 sm:grid-cols-2">
            <button type="button" data-add-existing onClick={() => { setAddAsk(false); setSearchOpen(true); setListOpen(true); setTab("catalog"); setTimeout(() => search.current?.focus(), 0); }}
              className="flex flex-col items-center gap-1 rounded-2xl border-2 border-accent/50 bg-accent/10 px-3 py-4 text-center hover:bg-accent/20">
              <span className="grid h-10 w-10 place-items-center rounded-full bg-accent/20 text-accent"><I d={IC.search} /></span>
              <span className="text-[15px] font-black text-ink">{t("موجود بالفعل", "Already have it")}</span>
              <span className="text-[11.5px] font-bold text-mute">{t("هبحث عنه وأختاره من أصنافك", "I search for it and pick it from your items")}</span>
            </button>
            <button type="button" data-add-new onClick={() => { setAddAsk(false); setEditing(emptyItem(brands.data?.length === 1 ? brands.data[0].name : "")); setCreateNow(true); }}
              className="flex flex-col items-center gap-1 rounded-2xl border-2 border-line bg-panel px-3 py-4 text-center hover:border-accent">
              <span className="grid h-10 w-10 place-items-center rounded-full bg-panel2 text-accent"><I d={IC.plus} /></span>
              <span className="text-[15px] font-black text-ink">{t("صنف جديد", "New item")}</span>
              <span className="text-[11.5px] font-bold text-mute">{t("مالوش وجود عندي، هعمله دلوقتي", "Not in my catalog, create it now")}</span>
            </button>
          </div>
          <div className="text-center text-[11.5px] font-bold text-mute">{t("لو مش متأكد، اختار «موجود بالفعل» واكتب أول حرفين من اسمه — لو مفيش نتيجة هيسألك تعمله جديد.", "If unsure, pick “Already have it” and type the first two letters; if nothing matches it offers to create it.")}</div>
        </div>
      </Modal>

      <Modal open={splitOpen} onClose={() => setSplitOpen(false)} title={t("تقسيم الدفع", "Split payment")}>
        <div className="space-y-3">
          <PaySplit total={total} pays={pays} setPays={setPays} methods={methods.data ?? []} />
          <label className="flex items-center gap-2 rounded-xl bg-warn/10 px-3 py-2 text-sm font-bold"><input type="checkbox" checked={credit} onChange={(e) => setCredit(e.target.checked)} />{t("آجل للمورد (ندفع جزء دلوقتي والباقي بعدين)", "On credit (pay part now, the rest later)")}</label>
          {credit && <div className="flex items-center gap-2">
            <WithIcon code={pays[0]?.method ?? "cash"}><select value={pays[0]?.method ?? "cash"} onChange={(e) => setPays([{ method: e.target.value, amount: "" }])} aria-label="credit-method" className="rounded-xl border border-line bg-bg px-2 py-2 text-sm font-bold">{(methods.data ?? []).map((m) => <option key={m.code} value={m.code}>{lang === "ar" ? m.name_ar : m.name_en}</option>)}</select></WithIcon>
            <input value={paidNow} onChange={(e) => setPaidNow(latinDigits(e.target.value))} placeholder={t("المدفوع دلوقتي", "Paid now")} inputMode="decimal" dir="ltr" aria-label="paid-now" className="num min-w-0 flex-1 rounded-xl border border-line bg-bg px-3 py-2 text-center font-bold outline-none focus:border-accent" /></div>}
          <div className="flex items-center justify-between rounded-xl bg-panel2 px-3 py-2 text-sm"><span className="font-bold text-mute">{t("المدفوع", "Paid")}</span><span className="num font-extrabold">{num(effPaid)}</span></div>
          <div className="flex items-center justify-between rounded-xl bg-panel2 px-3 py-2 text-sm"><span className="font-bold text-mute">{t("المتبقي للمورد", "Left to pay")}</span><span className="num font-extrabold text-warn">{num(Math.max(0, rest))}</span></div>
          <Btn className="w-full" onClick={() => setSplitOpen(false)}>{t("تمام", "Done")}</Btn>
        </div>
      </Modal>

      <Modal open={askCancel} onClose={() => setAskCancel(false)} title={t("إلغاء الفاتورة", "Cancel invoice")}>
        <div className="space-y-4"><div className="text-base font-bold">{t("متأكد إنك عايز تلغي فاتورة الشراء دي؟", "Are you sure you want to cancel this purchase?")}</div><div className="text-sm text-mute">{t("كل الأصناف المضافة هتتشال من الشاشة. مفيش حاجة اتحفظت.", "All added items are cleared from the screen. Nothing was saved.")}</div>
          <div className="flex justify-end gap-2"><Btn kind="ghost" onClick={() => setAskCancel(false)}>{t("لا، رجوع", "No, go back")}</Btn><Btn kind="danger" data-cancel-yes onClick={resetAll}>{t("نعم، إلغاء", "Yes, cancel")}</Btn></div></div>
      </Modal>

      <Modal open={!!pick} onClose={() => setPick(null)} title={pick?.name ?? ""}>
        {pick && (() => {
          const mine = lines.filter((l) => l.p.product_id === pick.product_id);
          const pcs = mine.reduce((a, l) => a + l.qty, 0);
          return <div className="space-y-2">
            <div className="num text-xs text-mute">{t("كود الموديل", "Style code")}: <b>{pick.code ?? "-"}</b> · {t("اختر اللون والمقاس (الرقم = الموجود بالمخزن)", "Pick colour and size (number = in stock)")}</div>
            <StyleMatrix variants={pick.variants} allowZero picked={mine.map((l) => l.v.variant_id)} onPick={(v) => add(pick, v, true)} />
            <div data-pick-cart className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-line bg-panel2 px-3 py-2">
              <div className="flex flex-wrap items-center gap-2 text-sm font-bold text-ink">
                <span>{t("السلة", "Cart")}: <b className="num">{num(mine.length)}</b> {t("سطر", "lines")} · <b className="num">{num(pcs)}</b> {t("قطعة", "pcs")}</span>
                {mine.map((l) => <span key={l.v.variant_id} className="flex items-center gap-1 rounded-lg bg-panel px-2 py-0.5 text-[12px]">
                  <span className="h-2.5 w-2.5 rounded-full border border-black/10" style={{ background: swatchColour(l.v.color_name) }} />
                  {l.v.size_name ?? "—"} · {l.v.color_name ? colorName(l.v.color_name, lang) : "—"} <b className="num text-accent">{num(l.qty)}</b>
                </span>)}
              </div>
              <Btn data-pick-done onClick={() => setPick(null)}>{t("تمام", "Done")}</Btn>
            </div>
          </div>;
        })()}
      </Modal>

      <Modal wide open={!!editing} onClose={() => { setEditing(null); setCreateNow(false); }} title={t("صنف جديد", "New item")}>
        {editing && <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label={t("كود الموديل (اختياري، يتولد لو فاضي)", "Style code (optional, generated if empty)")}><div className="flex gap-1"><Input dir="ltr" value={editing.style} onChange={(e) => patchItem({ style: e.target.value.toUpperCase() })} placeholder="TS-100" /><GenBtn kind="code" brand={editing.brand} onValue={(v) => patchItem({ style: v })} /></div></Field>
            <Field label={t("اسم الصنف", "Item name")} className="sm:col-span-3"><Input value={editing.name} onChange={(e) => patchItem({ name: e.target.value })} autoFocus placeholder={t("مثال: تيشيرت قطن", "e.g. Cotton T-shirt")} /></Field>
            <Field label={t("البراند", "Brand")}><Suggest listId="br" value={editing.brand} onChange={(v) => patchItem({ brand: v })} options={brandNames} /></Field>
            <Field label={t("القسم (اختياري)", "Category (optional)")}><Suggest listId="ct" value={editing.category} onChange={(v) => patchItem({ category: v })} options={(cats.data ?? []).map((c) => c.name)} /></Field>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t("الألوان (اكتبها بالعربي واضغط Enter)", "Colours (type, press Enter)")}><Chips id="cl" value={editing.colors} onChange={(v) => patchItem({ colors: v })} suggestions={(colorsList.data ?? []).map((c) => colorName(c.name, lang))} placeholder={t("احمر، اسود...", "Red, black...")} /></Field>
            <Field label={t("المقاسات (اختياري)", "Sizes (optional)")}><Chips id="sz" value={editing.sizes} onChange={(v) => patchItem({ sizes: v })} suggestions={SIZES} placeholder="M, L, XL..." latin /><div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs"><span className="text-mute">{t("إضافة سريعة:", "Quick add:")}</span>{[["S M L XL", "S,M,L,XL"], ["S-3XL", "S,M,L,XL,XXL,3XL"], ["38-46", "38,39,40,41,42,43,44,45,46"], ["28-36", "28,29,30,31,32,33,34,35,36"], ["1-8", "1,2,3,4,5,6,7,8"]].map(([lb, v]) => <button type="button" key={lb} data-size-preset={lb} dir="ltr" className="rounded-lg border border-line bg-panel px-2 py-1 font-bold hover:border-accent" onClick={() => patchItem({ sizes: uniq([...editing.sizes, ...v.split(",")]) })}>{lb}</button>)}</div>
            </Field>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label={t("سعر الجملة (التكلفة)", "Wholesale price (cost)")}><Input value={editing.cost} inputMode="decimal" dir="ltr" onChange={(e) => patchItem({ cost: latinDigits(e.target.value) })} /></Field>
            <Field label={t("سعر البيع الأعلى", "Highest sale price")}><Input value={editing.retail} inputMode="decimal" dir="ltr" onChange={(e) => patchItem({ retail: latinDigits(e.target.value) })} /></Field>
            <Field label={t("أقل سعر بيع", "Lowest sale price")} hint={t("لو بعت أقل منه هيظهر تحذير", "A warning shows if sold below it")}><Input value={editing.min} inputMode="decimal" dir="ltr" onChange={(e) => patchItem({ min: latinDigits(e.target.value) })} /></Field>
          </div>
          <div>
            <div className="mb-2 text-xs font-semibold text-mute">{t("الكمية والباركود لكل نوع (الباركود اختياري: اكتبه أو امسحه، ولو فاضي بيتعمل تلقائي)", "Quantity and barcode per variant (barcode optional: type or scan; blank = automatic)")}</div>
            <div className="mb-2 flex flex-wrap items-center gap-2 text-xs"><span className="font-bold text-mute">{t("اضبط الكل:", "Set all:")}</span>
              <span>{t("كمية", "Qty")}</span><input data-all-qty dir="ltr" inputMode="decimal" className="num w-16 rounded-lg border border-line bg-bg px-2 py-1 text-center font-bold" onChange={(e) => { const v = latinDigits(e.target.value); setEditing((c) => c && { ...c, rows: c.rows.map((r) => ({ ...r, qty: v })) }); }} />
              <span>{t("جملة", "Cost")}</span><input data-all-cost dir="ltr" inputMode="decimal" className="num w-20 rounded-lg border border-line bg-bg px-2 py-1 text-center font-bold" onChange={(e) => { const v = latinDigits(e.target.value); setEditing((c) => c && { ...c, rows: c.rows.map((r) => ({ ...r, cost: v })) }); }} />
              <button type="button" data-gen-all className="rounded-lg border-2 border-accent px-3 py-1 font-extrabold text-accent hover:bg-accent hover:text-white" onClick={async () => { try { const need = editing.rows.filter((r) => !r.barcode.trim()).length; if (!need) return; const qp = new URLSearchParams({ kind: "barcode", count: String(need) }); const tk = editing.rows.map((r) => r.barcode).filter(Boolean).join(","); if (tk) qp.set("taken", tk); const r = await api<{ values: string[] }>(`products/suggest?${qp.toString()}`); let k = 0; setEditing((c) => c && { ...c, rows: c.rows.map((x) => (x.barcode.trim() ? x : { ...x, barcode: r.values[k++] ?? "" })) }); } catch (e) { err(e); } }}>{t("توليد باركود لكل الأنواع الفاضية", "Generate all empty barcodes")}</button></div>
            <div className="space-y-2">{editing.rows.map((r, i) => (
              <div key={rowKey(r) + i} className="grid grid-cols-[1fr_5rem_5.5rem_1.6fr] items-center gap-2">
                <div className="truncate rounded-lg bg-panel2 px-3 py-2.5 text-sm font-bold">{[r.size && `${t("المقاس", "Size")} ${r.size}`, r.color && `${t("اللون", "Colour")} ${r.color}`].filter(Boolean).join(" · ") || t("عادي", "Standard")}</div>
                <Input value={r.qty} inputMode="decimal" dir="ltr" onChange={(e) => patchRow(i, { qty: latinDigits(e.target.value) })} aria-label={t("الكمية", "Qty")} />
                <Input value={r.cost ?? ""} inputMode="decimal" dir="ltr" placeholder={editing.cost || t("جملة", "Cost")} onChange={(e) => patchRow(i, { cost: latinDigits(e.target.value) })} aria-label={t("جملة النوع", "Variant cost")} data-row-cost />
                <div className="flex gap-1"><Input value={r.barcode} inputMode="numeric" dir="ltr" placeholder={t("باركود", "Barcode")} onChange={(e) => patchRow(i, { barcode: latinDigits(e.target.value) })} /><GenBtn kind="barcode" taken={editing.rows.map((x) => x.barcode)} onValue={(v) => patchRow(i, { barcode: v })} /></div></div>))}</div>
          </div>
          <div className="flex gap-2"><Btn className="flex-1" onClick={saveItem}>{t("إضافة للفاتورة", "Add to invoice")}</Btn><Btn kind="ghost" onClick={() => { setEditing(null); setCreateNow(false); }}>{t("إلغاء", "Cancel")}</Btn></div>
        </div>}
      </Modal>

      <Modal wide open={histOpen} onClose={() => setHistOpen(false)} title={t("سجل فواتير الشراء", "Purchase invoice log")}>
        <PurchaseLog toast={toast} />
      </Modal>

      <Modal open={holdsOpen} onClose={() => setHoldsOpen(false)} title={t("فواتير الشراء المعلّقة", "Held purchase invoices")}>
        <div className="space-y-2" data-holds-list>
          <div className="rounded-xl bg-panel2 px-3 py-2 text-[11.5px] font-bold text-mute">{t("دي فواتير لسه متحفظتش — محفوظة على الجهاز عشان تكمّلها بعدين. مختلفة عن «غير مدفوعة» اللي في السجل: دي فاتورة معتمدة بس لسه عليها فلوس.", "These are carts not saved yet, kept on this PC to finish later. Different from “unpaid” in the log: that one is a posted invoice with money still owed.")}</div>
          {holds.length === 0 ? <div className="py-6 text-center text-sm text-mute">{t("مفيش فواتير معلّقة", "No held invoices")}</div>
            : holds.map((h) => <div key={h.id} className="flex items-center gap-2 rounded-xl border border-line bg-panel px-3 py-2" data-hold-row>
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm font-black">{h.number} · {h.supplier || t("بدون مورد", "No supplier")}</div>
                <div className="num text-[11px] font-bold text-mute">{(h.lines?.length ?? 0) + (h.items?.length ?? 0)} {t("صنف", "items")} · {new Date(h.at).toLocaleString("ar-EG-u-nu-latn", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" })}</div>
              </div>
              <button type="button" data-hold-resume onClick={() => resumeHold(h)} className="shrink-0 rounded-lg bg-accent px-3 py-1.5 text-xs font-black text-white">{t("استكمال", "Resume")}</button>
              <button type="button" onClick={() => dropHold(h.id)} className="shrink-0 px-1 text-lg leading-none text-bad" aria-label="drop-hold">×</button>
            </div>)}
        </div>
      </Modal>
      <Modal open={!!leaveTo} onClose={() => setLeaveTo(null)} title={t("تسيب الفاتورة؟", "Leave the invoice?")}>
        <div className="space-y-3" data-leave-warn>
          <div className="text-base font-black text-ink">{t(`عندك ${num(pcount)} صنف في فاتورة الشراء لسه متحفظتش.`, `You still have ${num(pcount)} item(s) on the purchase invoice, not saved yet.`)}</div>
          <div className="text-sm text-mute">{t("لو طلعت دلوقتي الأصناف دي هتتشال من الشاشة. لو عايز تحتفظ بيها، ارجع واحفظها كمسودة الأول.", "If you leave now those items are cleared from the screen. To keep them, go back and save a draft first.")}</div>
          <div className="flex gap-2">
            <button type="button" data-leave-yes onClick={leaveNow} className="flex-1 rounded-xl border-2 border-line bg-panel px-3 py-2.5 text-sm font-black text-ink hover:bg-panel2">{t("سيبها واطلع", "Leave anyway")}</button>
            <button type="button" data-leave-no autoFocus onClick={() => setLeaveTo(null)} className="flex-1 rounded-xl bg-accent px-3 py-2.5 text-sm font-black text-white shadow">{t("رجّعني للفاتورة", "Back to the invoice")}</button>
          </div>
        </div>
      </Modal>
      <Modal open={!!done} onClose={() => setDone(null)} title={savedEditNo ? t("تم تعديل الفاتورة", "Invoice updated") : t("تم حفظ المشتريات", "Purchase saved")}>
        {done && <div className="space-y-3 text-center"><div className="text-4xl">✓</div><div className="font-bold">{done.number}</div>{done.total != null && <div className="num text-3xl font-black text-accent">{money(done.total)}</div>}
          <p className="text-sm text-mute">{savedEditNo
            ? t(`الفاتورة القديمة ${savedEditNo} اتلغت واتسجلت دي مكانها، والمخزن والتكلفة والقيد اتظبطوا.`, `The old invoice ${savedEditNo} was cancelled and this one posted in its place; stock, cost and the journal entry were corrected.`)
            : t("الأصناف الجديدة ظهرت في المبيعات والمنتجات.", "New items now show in Sales and Products.")}</p><Btn className="w-full" onClick={() => setDone(null)}>{t("تمام", "OK")}</Btn></div>}
      </Modal>
    </div>);
}


/** حقول النوع على سطر الشراء: بتظهر بس للأنواع المفعّلة، والقيمة بتتحفظ مع السطر نفسه. */
function LineTypeFields({ line, onSet }: { line: { tf?: Record<string, string> }; onSet: (k: string, v: string) => void }) {
  const { t } = useApp();
  // بالنوع مش بالوحدة: شاسيه/موتور/لوحة للسيارات، IMEI للموبايلات والأجهزة، دفعة/صلاحية للصيدلية.
  const type = useIndustryType();
  const tf = line.tf ?? {};
  const box = "num w-[5.5rem] rounded-md border border-line bg-panel px-1 py-0.5 text-[11px] text-ink outline-none focus:border-accent";
  const rows: { key: string; label: string; ph?: string }[] = [];
  // المقاس واللون ليهم أعمدة في نفس الصف، فمش بنسأل عنهم تاني هنا — ده كان بيطوّل الصف
  // ويخلي الفاتورة مش واضحة.
  if (type === "cars") rows.push({ key: "chassis", label: t("شاسيه", "Chassis") }, { key: "engine", label: t("موتور", "Engine") }, { key: "plate", label: t("لوحة", "Plate") });
  if (type === "mobiles" || type === "electronics") rows.push({ key: "imei", label: "IMEI / S/N" });
  if (type === "pharmacy") rows.push({ key: "batch", label: t("دفعة", "Batch") }, { key: "expiry", label: t("صلاحية", "Expiry"), ph: "2027-01-31" });
  if (!rows.length) return null;
  return (
    <div className="mt-1 flex flex-wrap items-center gap-1" data-line-type-fields>
      {rows.map((r) => (
        <label key={r.key} className="flex items-center gap-1">
          <span className="text-[10px] font-bold text-mute">{r.label}</span>
          <input data-line-tf={r.key} value={tf[r.key] ?? ""} placeholder={r.ph}
            onClick={(e) => e.stopPropagation()}
            onChange={(e) => onSet(r.key, e.target.value)} className={box} />
        </label>
      ))}
    </div>
  );
}
