"use client";
import { ConfirmDelete } from "@/components/Correct";
import { useMemo, useRef, useState } from "react";
import { api, download } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { useModules, useIndustryType } from "@/lib/modules";
import { useRowListNav } from "@/lib/rowNav";
import { colorName } from "@/lib/colors";
import { latinDigits, n, num } from "@/lib/format";
import { Chips } from "@/components/Chips";
import IndustryFields from "@/components/IndustryFields";
import { Btn, Empty, Field, Input, Modal, NoAccessNote, Suggest, cx, useAsync } from "@/components/ui";
import { isDark } from "@/components/Shell";
import { swatchColour } from "@/lib/colorswatch";

async function resize(file: File, max = 480): Promise<string> {
  const url = URL.createObjectURL(file);
  const img = await new Promise<HTMLImageElement>((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = url; });
  const k = Math.min(1, max / Math.max(img.width, img.height));
  const c = document.createElement("canvas"); c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
  c.getContext("2d")!.drawImage(img, 0, 0, c.width, c.height); URL.revokeObjectURL(url);
  return c.toDataURL("image/jpeg", 0.82);
}

// No invented threshold: a product reads "low" only when one of its sizes is at or under the
// minimum somebody configured for that size. With no minimum there is no low state at all.
const COST_C = "rgb(var(--accent))", WS_C = "rgb(var(--accent))", RT_C = "rgb(var(--mute))";
const OK_C = "rgb(var(--accent))", WARN_C = "rgb(var(--mute))", BAD_C = "rgb(var(--bad))";

type Row = {
  product_id: number; code: string; name: string; brand_name: string; category_name: string | null;
  has_image: boolean; variants: any[]; stock: number; cost: number; costValue: number; ws: number; rt: number;
  reserved: number; over: boolean; low: boolean;
  margin: number; sold: number; series: number[]; last: any;
};

function pct(x: number) { return Math.round(x * 100); }
function statusOf(stock: number, low = false) { return stock <= 0 ? "out" : low ? "low" : "ok"; }

function Spark({ data, color, w = 96, h = 26 }: { data: number[]; color: string; w?: number; h?: number }) {
  const max = Math.max(1, ...data);
  const step = data.length > 1 ? w / (data.length - 1) : w;
  const pts = data.map((v, i) => `${(i * step).toFixed(1)},${(h - 2 - (v / max) * (h - 4)).toFixed(1)}`).join(" ");
  return <svg viewBox={`0 0 ${w} ${h}`} width={w} height={h} className="shrink-0"><polyline points={pts} fill="none" stroke={color} strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round" /></svg>;
}

function Donut({ value, size = 62 }: { value: number; size?: number }) {
  const r = size / 2 - 5, c = 2 * Math.PI * r, on = Math.max(0, Math.min(1, value)) * c;
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="shrink-0">
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="rgb(var(--mute))" strokeWidth="6" />
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={OK_C} strokeWidth="6" strokeLinecap="round"
        strokeDasharray={`${on} ${c - on}`} transform={`rotate(-90 ${size / 2} ${size / 2})`} />
      <text x="50%" y="53%" textAnchor="middle" dominantBaseline="middle" fontSize={size * 0.26} fontWeight="900" fill="rgb(var(--mute))">{num(pct(value))}٪</text>
    </svg>);
}

export default function Products() {
  const { t, lang, can, toast, err, theme, warehouseId } = useApp();
  const mods = useModules();
  const dk = isDark(theme.bg);
  const [q, setQ] = useState("");
  const list = useAsync<any[]>(() => api("products/overview", { query: { q, limit: 400 } }), [q]);
  // The header prints the stock screen's own three numbers (on the shelf, promised to a held sale,
  // sellable) from the same server function, so the two screens can never disagree by one piece.
  const stockT = useAsync<any>(() => api("inventory/totals", { query: warehouseId ? { warehouse_id: warehouseId } : {} }), [warehouseId]);
  const tz = -new Date().getTimezoneOffset();  // the shop's own day, the same number the home screen sends
  const ins = useAsync<Record<string, any>>(() => api("products/insights", { query: { days: 30, tz } }), []);
  const cats = useAsync<any[]>(() => api("products/categories"), []);
  const brands = useAsync<any[]>(() => api("organization/brands"), []);
  const colorsList = useAsync<any[]>(() => api("products/colors"), []);
  const canEdit = can("products.update");
  const canAdd = can("products.create");

  const [chip, setChip] = useState("");
  const [selId, setSelId] = useState<number | null>(null);
  const [open, setOpen] = useState<any>(null);
  const [vals, setVals] = useState<Record<number, { retail: string; min: string; barcode: string }>>({});
  const [name, setName] = useState(""); const [cat, setCat] = useState("");
  const indType = useIndustryType();
  const blank = { brand: "", name: "", style: "", category: "", retail: "", min: "", cost: "", colors: [] as string[], sizes: [] as string[] };
  const [nw, setNw] = useState<typeof blank | null>(null); const [saving, setSaving] = useState(false);
  const [delP, setDelP] = useState<any>(null);
  // The minimum is set in one place: one number, applied to every size of the product, then a
  // single size can be changed on its own. No minimum is not zero: it means nobody set one.
  const [minSel, setMinSel] = useState("all"); const [minVal, setMinVal] = useState("");
  const saveMin = async (all = false) => {
    if (!sel) return;
    const raw = minVal.trim();
    const value = raw === "" ? null : Number(raw);
    if (value !== null && (!Number.isFinite(value) || value < 0)) { toast(t("اكتب رقم صحيح للحد الأدنى", "Enter a valid minimum")); return; }
    const targets = (all || minSel === "all") ? (sel.variants ?? []).map((v: any) => v.variant_id) : [Number(minSel)];
    setSaving(true);
    try {
      for (const id of targets) await api(`products/variants/${id}`, { method: "PATCH", body: { min_stock: value } });
      toast(t("اتحفظ الحد الأدنى", "Minimum saved")); setMinVal(""); list.reload();
    } catch (e: any) { toast(String(e?.message ?? e)); } finally { setSaving(false); }
  };

  const rows: Row[] = useMemo(() => {
    const data = list.data ?? []; const inf = ins.data ?? {};
    return data.map((p: any) => {
      const vs = p.variants ?? [];
      const stock = vs.reduce((s: number, v: any) => s + n(v.on_hand), 0);
      // promised pieces, and the flag a stocktake leaves behind when it counted less than them
      const reserved = vs.reduce((s: number, v: any) => s + n(v.reserved), 0);
      const over = !!p.over_reserved || vs.some((v: any) => n(v.reserved) > n(v.on_hand));
      const low = vs.some((v: any) => v.min_stock !== null && v.min_stock !== undefined
        && n(v.on_hand) > 0 && n(v.on_hand) <= n(v.min_stock));
      const first = (k: string) => { const v = vs.find((x: any) => x[k] != null && n(x[k]) > 0); return v ? n(v[k]) : 0; };
      const cost = first("wholesale_price");
      // the money the server values this product's stock at, so both screens print one number
      const costValue = vs.reduce((s: number, v: any) => s + n(v.stock_value ?? 0), 0);
      const rt = first("retail_price");
      const ws = first("min_price") || rt;
      const i = inf[String(p.product_id)] ?? {};
      return {
        product_id: p.product_id, code: p.code, name: p.name, brand_name: p.brand_name,
        category_name: p.category_name, has_image: p.has_image, variants: vs,
        stock, reserved, over, low, cost, costValue, ws, rt, margin: rt > 0 ? (rt - cost) / rt : 0,
        sold: i.sold ?? 0, series: i.series ?? [], last: i.last ?? null,
      };
    });
  }, [list.data, ins.data]);

  /* wheel and arrow keys walk the product list; the panel on the side follows the selection */
  const listRef = useRef<HTMLDivElement | null>(null);
  useRowListNav(listRef, { selector: "[data-prod-row]", clickOnMove: true });
  const chips = useMemo(() => Array.from(new Set(rows.map((r) => r.category_name).filter(Boolean) as string[])).slice(0, 8), [rows]);
  const shown = useMemo(() => rows.filter((r) => !chip || r.category_name === chip), [rows, chip]);
  const groups = useMemo(() => {
    const m = new Map<string, Row[]>();
    for (const r of shown) { const k = r.brand_name || "—"; if (!m.has(k)) m.set(k, []); m.get(k)!.push(r); }
    return Array.from(m.entries()).sort((a, b) => a[0].localeCompare(b[0], "ar"));
  }, [shown]);
  const sel = shown.find((r) => r.product_id === selId) ?? shown[0] ?? null;

  const totals = useMemo(() => {
    const pieces = rows.reduce((s, r) => s + r.stock, 0);
    const atCost = rows.reduce((s, r) => s + r.costValue, 0);
    const atRetail = rows.reduce((s, r) => s + r.stock * r.rt, 0);
    const low = rows.filter((r) => r.low).length;
    const out = rows.filter((r) => r.stock <= 0).length;
    const marg = rows.filter((r) => r.rt > 0);
    const avg = marg.length ? marg.reduce((s, r) => s + r.margin, 0) / marg.length : 0;
    const reserved = rows.reduce((s2, r) => s2 + r.reserved, 0);
    return { count: rows.length, pieces, reserved, atCost, atRetail, low, out, avg };
  }, [rows]);
  // what the header prints: the server totals when they arrive, the client sum until then
  const piecesShown = stockT.data ? n(stockT.data.pieces) : totals.pieces;
  const availShown = stockT.data ? n(stockT.data.available) : totals.pieces;
  const resvShown = stockT.data ? n(stockT.data.reserved) : totals.reserved;


  async function create() {
    if (!nw) return; setSaving(true);
    try {
      await api("products/quick-add", { method: "POST", body: { brand_name: nw.brand.trim(), name: nw.name.trim(), style_code: nw.style.trim() || undefined, category_name: nw.category.trim() || undefined,
        retail_price: n(nw.retail).toFixed(2), min_price: nw.min !== "" ? n(nw.min).toFixed(2) : undefined, wholesale_price: nw.cost !== "" ? n(nw.cost).toFixed(2) : undefined, size_names: nw.sizes, color_names: nw.colors } });
      toast(t("تم إضافة الصنف. ضيف الكمية من «المشتريات والأصناف».", "Product added. Add stock from Purchases & items.")); setNw(null); list.reload(); cats.reload(); brands.reload();
    } catch (e) { err(e); } finally { setSaving(false); }
  }
  // Per-type fields: shown only for the types that are switched on. Turning a type off hides
  // them here; the values stay on the product and come back untouched when it is switched on.
  function edit(p: any) {
    setOpen(p); setName(p.name); setCat(p.category_name ?? "");
    setVals(Object.fromEntries((p.variants ?? []).map((v: any) => [v.variant_id, { retail: String(n(v.retail_price)), min: v.min_price != null ? String(n(v.min_price)) : "", barcode: v.barcode ?? "" }])));
  }
  async function save() {
    try {
      for (const v of open.variants) {
        const x = vals[v.variant_id]; if (!x) continue;
        if (n(x.min) > n(x.retail) && x.min !== "") throw new Error("min_price cannot be above retail_price");
        const body: any = {}; const bc = latinDigits(x.barcode).trim();
        if (n(x.retail) !== n(v.retail_price)) body.retail_price = n(x.retail).toFixed(2);
        if (x.min === "" ? v.min_price != null : n(x.min) !== n(v.min_price)) body.min_price = x.min === "" ? null : n(x.min).toFixed(2);
        if (bc && bc !== v.barcode) body.barcode = bc;
        if (Object.keys(body).length) await api(`products/variants/${v.variant_id}`, { method: "PATCH", body });
      }
      const pb: any = {}; if (name.trim() && name.trim() !== open.name) pb.name = name.trim(); if (cat.trim() !== (open.category_name ?? "") && cat.trim()) pb.category_name = cat.trim();
      if (Object.keys(pb).length) await api(`products/${open.product_id}`, { method: "PATCH", body: pb });
      toast(t("تم الحفظ", "Saved")); setOpen(null); list.reload();
    } catch (e) { err(e); }
  }
  async function photo(f?: File) {
    if (!f || !open) return;
    try { const image = await resize(f); await api(`products/${open.product_id}/image`, { method: "PATCH", body: { image } }); toast(t("تم حفظ الصورة", "Photo saved")); list.reload(); } catch (e) { err(e); }
  }

  const money2 = (x: number) => num(Math.round(x));
  const stLabel = (s: string) => s === "out" ? t("خلص", "Out") : s === "low" ? t("قرب يخلص", "Low") : t("متوفر", "In stock");
  const stColour = (s: string) => s === "out" ? BAD_C : s === "low" ? WARN_C : OK_C;
  const sizes = (p: Row) => {
    const m = new Map<string, number>();
    for (const v of p.variants) { const k = v.size_name ?? ""; if (!k) continue; m.set(k, (m.get(k) ?? 0) + n(v.on_hand)); }
    return Array.from(m.entries());
  };
  const colours = (p: Row) => Array.from(new Set(p.variants.map((v: any) => v.color_name).filter(Boolean) as string[]));
  const lastText = (r: Row) => {
    if (!r.last) return t("مفيش حركة", "No movement");
    const kind: Record<string, string> = { sale: t("بيع", "Sale"), purchase: t("توريد", "Purchase"), receive: t("توريد", "Receive"), issue: t("صرف", "Issue"), adjust: t("تسوية", "Adjustment"), transfer: t("تحويل", "Transfer") };
    const qty = Math.abs(r.last.qty ?? 0);
    const at = r.last.at ? new Date(r.last.at) : null;
    const today = new Date(); const sameDay = at && at.toDateString() === today.toDateString();
    const when = !at ? "" : sameDay ? t("النهاردة", "today") : `${num(at.getDate())}/${num(at.getMonth() + 1)}`;
    return `${kind[r.last.kind] ?? r.last.kind} ${num(qty)} ${t("قطعة", "pcs")} · ${when}`;
  };

  const bar = (r: Row) => {
    const total = r.cost + Math.max(0, r.ws - r.cost) + Math.max(0, r.rt - r.ws) || 1;
    return { cost: (r.cost / total) * 100, ws: (Math.max(0, r.ws - r.cost) / total) * 100, rt: (Math.max(0, r.rt - r.ws) / total) * 100 };
  };

  const card = dk ? "rounded-2xl border border-white/10 bg-panel" : "rounded-2xl border border-white bg-panel2 shadow-[0_10px_30px_-18px_rgba(79,70,229,.45)]";
  const ink = dk ? "text-white" : "text-ink";
  const mute = dk ? "text-white/55" : "text-[#6f6a94]";

  // النداء اترفض بصلاحية: منعرضش أصفار — بنقول الرقم مش صفر، انت مش مسموح تشوفه.
  // منتجات من غير products.view = رسالة، مش أصفار.
  if (!can("products.view")) {
    return (
      <div className="px-3 pb-6 pt-1" data-products-blocked>
        <h1 className="mb-2 text-[30px] font-black leading-tight">{t("المنتجات والأسعار", "Products & prices")}</h1>
        <NoAccessNote testid="products-no-access"
          message={t("مالكش صلاحية على المنتجات والأرقام دي — الأرقام مش صفر، انت مش مسموح لك تشوفها.",
                     "You don't have permission for products and these figures - they are not zero, you are just not allowed to see them.")} />
      </div>
    );
  }

  return (
    <div className="px-3 pb-6 pt-1">
      {/* title + top pills */}
      <div className="mb-2 flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h1 className={cx("text-[30px] font-black leading-tight", dk ? "text-mute" : "text-ink")}>{t("المنتجات والأسعار", "Products & prices")}</h1>
          <div className={cx("text-sm font-bold", mute)} data-prod-sub>
            {num(totals.count)} {t("منتجات", "products")} · {num(piecesShown)} {t("قطعة", "pcs")} · {num(availShown)} {t("متاح للبيع", "available to sell")}{resvShown > 0 ? ` (${num(resvShown)} ${t("محجوز", "reserved")})` : ""} · {t("قيمة المخزون بالتكلفة", "stock value at cost")} {num(totals.atCost)}
          </div>
        </div>
        <div className="flex items-center gap-2">
          {canAdd && <Btn data-add-product onClick={() => setNw({ ...blank, brand: brands.data?.length === 1 ? brands.data[0].name : "" })}>＋ {t("إضافة صنف", "Add product")}</Btn>}
          <Btn kind="soft" onClick={() => download("exports/products.xlsx", "products.xlsx").catch(err)}>Excel</Btn>
        </div>
      </div>

      {/* search + chips + legend */}
      <div className="mb-2 grid min-w-0 max-w-full grid-cols-1 items-center gap-2">
        <div className={cx("flex w-full min-w-0 items-center gap-2 rounded-full border px-3 py-1.5", dk ? "border-white/10 bg-panel" : "border-line bg-panel2")}>
          <svg viewBox="0 0 24 24" className="h-4 w-4 text-accent" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="11" cy="11" r="6.5" /><path d="M16 16l4 4" /></svg>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("ابحث بالاسم أو الكود أو الباركود...", "Search by name, code or barcode...")} aria-label="search" className={cx("w-full min-w-0 bg-transparent text-sm outline-none", ink)} />
        </div>
        <div className="flex flex-wrap items-center justify-start gap-1.5" data-prod-chips>
          {["", ...chips].map((c) => <button key={c || "all"} type="button" onClick={() => setChip(c)} className={cx("rounded-full px-3 py-1 text-sm font-bold", (chip === c) ? (dk ? "bg-panel2 text-white" : "bg-accent/15 text-accent ring-1 ring-accent/40") : dk ? "bg-panel2 text-white/70" : "bg-panel2 text-ink")}>{c || t("الكل", "All")}</button>)}
        </div>
      </div>
      <div className={cx("mb-3 flex flex-wrap items-center gap-3 text-xs font-bold", mute)}>
        <span data-prod-sort className={cx("rounded-full px-2.5 py-0.5", dk ? "bg-panel2 text-white/70" : "bg-panel2 text-ink")}>{t("ترتيب: البراند", "Sorted by brand")}</span>
        <span>{t("سلم السعر:", "Price ladder:")}</span>
        <span className="flex items-center gap-1"><i className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: dk ? "rgb(var(--mute))" : COST_C }} />{t("تكلفة", "Cost")}</span>
        <span className="flex items-center gap-1"><i className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: WS_C }} />{t("ربح الجملة", "Wholesale")}</span>
        <span className="flex items-center gap-1"><i className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: RT_C }} />{t("ربح القطاعي", "Retail")}</span>
      </div>

      {list.loading && !rows.length ? <div className="p-10 text-center text-mute">...</div>
        : !rows.length ? <Empty>{t("لا توجد أصناف", "No items")}</Empty>
        : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
          {/* ── list ── */}
          <div ref={listRef} className="min-w-0 space-y-4">
            {!dk && groups.map(([brand, items]) => (
              <div key={brand} data-brand-group>
                <div className="mb-1 flex items-center justify-between">
                  <div className="text-xl font-black tracking-wide text-ink">{brand}</div>
                  <div className="text-xs font-bold text-[#6f6a94]">{num(items.length)} {t("منتجات", "products")} · {num(items.reduce((s, r) => s + r.stock, 0))} {t("قطعة", "pcs")}</div>
                </div>
                <div className="space-y-1">
                  {items.map((r) => {
                    const on = sel?.product_id === r.product_id; const b = bar(r); const st = statusOf(r.stock, r.low);
                    return (
                      <button key={r.product_id} data-prod-row data-sel={on ? "1" : "0"} onClick={() => setSelId(r.product_id)}
                        className={cx("relative grid w-full items-center gap-2 rounded-xl px-3 py-2 text-start transition",
                          on ? "text-white" : "bg-panel2 hover:bg-panel2")}
                        style={on ? { background: "linear-gradient(90deg,rgb(var(--accent)),rgb(var(--accent)))" } : undefined}>
                        <div className="grid items-center gap-3" style={{ gridTemplateColumns: "1.5fr .7fr 1.5fr .9fr" }}>
                          <div className="min-w-0">
                            <div className={cx("flex items-center gap-1 text-[15px] font-black", on ? "text-white" : "text-ink")}>
                              <span className="truncate">{r.name}</span>
                              {r.over && <span data-over-marker title={t("محجوز أكبر من الموجود — محتاج مراجعة", "Reserved above stock - needs review")} className="inline-block h-2 w-2 shrink-0 rounded-full" style={{ background: "#e5484d" }} />}
                            </div>
                            <div className={cx("num text-[11px] font-bold", on ? "text-white/70" : "text-ink")}>{r.code}</div>
                          </div>
                          <div className="flex items-center gap-1 text-[12px] font-bold" style={{ color: on ? "#fff" : stColour(st) }}>
                            <i className="inline-block h-2 w-2 rounded-full" style={{ background: on ? "#fff" : stColour(st) }} />{stLabel(st)}
                          </div>
                          <div>
                            <div className="flex h-2.5 w-full overflow-hidden rounded-full" style={{ background: on ? "rgba(255,255,255,.25)" : "rgb(var(--mute))" }}>
                              <span style={{ width: `${b.cost}%`, background: on ? "#fff" : COST_C }} />
                              <span style={{ width: `${b.ws}%`, background: WS_C }} />
                              <span style={{ width: `${b.rt}%`, background: on ? "rgb(var(--mute))" : RT_C }} />
                            </div>
                            <div className={cx("num mt-0.5 flex justify-between text-[10px] font-bold", on ? "text-white/75" : "text-ink")}>
                              <span>{money2(r.cost)}</span><span>{money2(r.ws)}</span><span>{money2(r.rt)}</span>
                            </div>
                          </div>
                          <div className="text-end">
                            <div className={cx("num text-lg font-black", on ? "text-white" : "text-ink")}>{money2(r.rt)}</div>
                            <div className="inline-flex rounded-full px-1.5 text-[10px] font-black" style={{ background: on ? "rgba(255,255,255,.2)" : "#e7f8ef", color: on ? "#fff" : OK_C }}>{t("هامش", "margin")} {num(pct(r.margin))}٪</div>
                          </div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}

            {dk && (
              <>
                <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
                  {[
                    { l: t("قيمة المخزون بالتكلفة", "Stock at cost"), v: num(totals.atCost), c: "rgb(var(--accent))" },
                    { l: t("قيمة المخزون بالقطاعي", "Stock at retail"), v: num(totals.atRetail), c: "rgb(var(--mute))" },
                    { l: t("متوسط هامش الربح", "Average margin"), v: `${num(pct(totals.avg))}٪`, c: "#34d399" },
                    { l: t("تنبيهات المخزون", "Stock alerts"), v: `${num(totals.low)} / ${num(totals.out)}`, c: "rgb(var(--mute))" },
                  ].map((s) => (
                    <div key={s.l} className={cx(card, "px-3 py-2")}>
                      <div className="text-[11px] font-bold text-white/50">{s.l}</div>
                      <div className="num text-2xl font-black" style={{ color: s.c }}>{s.v}</div>
                    </div>
                  ))}
                </div>
                <div className={cx(card, "overflow-hidden")}>
                  <table className="w-full text-sm">
                    <thead className="sticky top-0 z-10" style={{ background: "rgb(var(--panel))" }}>
                      <tr className="text-[11px] font-bold text-white/45">
                        <th className="px-3 py-2 text-start">{t("المنتج", "Product")}</th>
                        <th className="px-2 py-2">{t("المخزون", "Stock")}</th>
                        <th className="px-2 py-2">{t("تكلفة", "Cost")}</th>
                        <th className="px-2 py-2">{t("جملة", "Wholesale")}</th>
                        <th className="px-2 py-2">{t("قطاعي", "Retail")}</th>
                        <th className="px-2 py-2">{t("الهامش", "Margin")}</th>
                        <th className="px-2 py-2">{t("حركة ٣٠ يوم", "30-day movement")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {shown.map((r) => {
                        const on = sel?.product_id === r.product_id; const st = statusOf(r.stock, r.low);
                        return (
                          <tr key={r.product_id} data-prod-row data-sel={on ? "1" : "0"} onClick={() => setSelId(r.product_id)}
                            className={cx("cursor-pointer border-t border-white/5", on ? "bg-panel2/70" : "hover:bg-panel2/5")}>
                            <td className="px-3 py-1.5">
                              <div className="text-[13px] font-black text-white">{r.name}</div>
                              <div className="num text-[10px] font-bold text-white/45">{r.brand_name} · {r.code}</div>
                            </td>
                            <td className="px-2 py-1.5 text-center">
                              <div className="num text-[12px] font-black" style={{ color: stColour(st) }}>{num(r.stock)}</div>
                              {r.over && <div data-over-reserved title={t("محجوز أكبر من الموجود — محتاج مراجعة", "Reserved above stock - needs review")} className="mt-0.5 rounded-full bg-rose-500/20 px-1 py-0.5 text-[9px] font-black text-rose-300">{t("محجوز أكبر من الموجود", "Over-reserved")}</div>}
                              <div className="mx-auto mt-0.5 h-1 w-12 overflow-hidden rounded-full bg-panel2"><span className="block h-full" style={{ width: `${Math.min(100, r.stock * 5)}%`, background: stColour(st) }} /></div>
                            </td>
                            <td className="num px-2 py-1.5 text-center text-[12px] font-bold text-white/70">{money2(r.cost)}</td>
                            <td className="num px-2 py-1.5 text-center text-[12px] font-bold text-ink">{money2(r.ws)}</td>
                            <td className="num px-2 py-1.5 text-center text-[12px] font-black text-white">{money2(r.rt)}</td>
                            <td className="num px-2 py-1.5 text-center text-[12px] font-black" style={{ color: r.margin >= 0.35 ? "#34d399" : r.margin >= 0.2 ? "rgb(var(--mute))" : "#f87171" }}>{num(pct(r.margin))}٪</td>
                            <td className="px-2 py-1.5 text-center"><Spark data={r.series.length ? r.series : [0, 0]} color="rgb(var(--accent))" /></td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </div>

          {/* ── detail card ── */}
          {sel && (
            <div className={cx(card, "h-fit p-4 lg:sticky lg:top-2")} data-prod-card>
              <div className="flex items-center justify-between text-[10px] font-black tracking-widest">
                <span className={mute}>MAHAL · ITEM</span>
                <span className="num rounded-full bg-accent/10 px-2 py-0.5 text-accent">{sel.code}</span>
              </div>
              <div className={cx("mt-1 text-2xl font-black leading-tight", ink)}>{sel.name}</div>
              <div className="text-xs font-bold" style={{ color: statusOf(sel.stock, sel.low) === "ok" ? (dk ? "#ffffff99" : "#6f6a94") : WARN_C }}>
                {sel.category_name || "—"} · {stLabel(statusOf(sel.stock, sel.low))} ({num(sel.stock)} {t("قطعة", "pcs")})
              </div>

              <div className="mt-3 flex items-center justify-between gap-2">
                <div>
                  <div className={cx("text-[11px] font-bold", mute)}>{t("سعر القطاعي", "Retail price")}</div>
                  <div className={cx("num text-3xl font-black leading-tight", ink)}>{money2(sel.rt)}</div>
                </div>
                <Donut value={sel.margin} />
              </div>

              {dk && <div className="mt-3" data-prod-ladder>
                <div className="flex h-3 w-full overflow-hidden rounded-full border border-line bg-panel2/70">
                  <span style={{ width: `${bar(sel).cost}%`, background: "rgb(var(--mute))" }} />
                  <span style={{ width: `${bar(sel).ws}%`, background: WS_C }} />
                  <span style={{ width: `${bar(sel).rt}%`, background: RT_C }} />
                </div>
                <div className="num mt-1 flex justify-between text-[10px] font-black">
                  <span style={{ color: "rgb(var(--mute))" }}>{t("تكلفة", "Cost")} {money2(sel.cost)}</span>
                  <span style={{ color: WS_C }}>{t("جملة", "Wholesale")} {money2(sel.ws)}</span>
                  <span style={{ color: RT_C }}>{t("قطاعي", "Retail")} {money2(sel.rt)}</span>
                </div>
              </div>}
              <div className="mt-3 grid grid-cols-2 gap-2">
                <div className={cx("rounded-xl px-2 py-1.5", dk ? "bg-panel2/5" : "bg-panel2")}>
                  <div className={cx("text-[10px] font-bold", mute)}>{t("سعر الجملة", "Wholesale")}</div>
                  <div className={cx("num text-base font-black", ink)}>{money2(sel.ws)}</div>
                </div>
                <div className={cx("rounded-xl px-2 py-1.5", dk ? "bg-panel2/5" : "bg-panel2")}>
                  <div className={cx("text-[10px] font-bold", mute)}>{t("سعر التكلفة", "Cost")}</div>
                  <div className={cx("num text-base font-black", ink)}>{money2(sel.cost)}</div>
                </div>
              </div>

              <div className={cx("mt-3 text-[11px] font-black", mute)}>{t("المقاسات والكمية", "Sizes and quantity")}</div>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {sizes(sel).length === 0 ? <span className={cx("text-xs", mute)}>—</span> : sizes(sel).map(([s, qty]) => (
                  <div key={s} className={cx("grid w-11 place-items-center rounded-lg border py-1 text-center", qty <= 0 ? (dk ? "border-white/5 opacity-40" : "border-[#eee] opacity-40") : (Number(sel.variants.find((v: any) => (v.size_name || v.color_name || v.sku) === s)?.min_stock ?? 0) > 0 && qty <= Number(sel.variants.find((v: any) => (v.size_name || v.color_name || v.sku) === s)?.min_stock)) ? "border-accent" : (dk ? "border-white/15" : "border-line"))}>
                    <div className={cx("num text-sm font-black", ink)}>{s}</div>
                    <div className={cx("num text-[10px] font-bold", mute)}>{qty <= 0 ? t("خلص", "out") : num(qty)}</div>
                  </div>
                ))}
              </div>

              <div className={cx("mt-3 text-[11px] font-black", mute)}>{t("الألوان", "Colours")}</div>
              <div className="mt-1 flex flex-wrap items-center gap-2">
                {colours(sel).length === 0 ? <span className={cx("text-xs", mute)}>—</span> : colours(sel).map((c) => (
                  <span key={c} className="flex items-center gap-1 text-[11px] font-bold">
                    <i className="inline-block h-3.5 w-3.5 rounded-full border border-black/10" style={{ background: swatchColour(c) }} />
                    <span className={ink}>{colorName(c, lang)}</span>
                  </span>
                ))}
              </div>

              {sel.over && <div data-over-warning className="mt-3 rounded-xl px-2 py-1.5 text-[11px] font-black" style={{ background: "#fde8e8", color: "#c02b2b" }}>
                {t("محجوز أكبر من الموجود — محتاج مراجعة", "Reserved above stock - needs review")}
              </div>}

              <div className={cx("mt-3 text-[11px] font-black", mute)}>{t("الحد الأدنى للمخزون", "Minimum stock")}</div>
              {(() => {
                const vs = sel.variants ?? [];
                const mins = vs.map((v: any) => (v.min_stock === null || v.min_stock === undefined) ? null : Number(v.min_stock));
                const anySet = mins.some((m: number | null) => m !== null);
                return <>
                  <div className="mt-1 flex flex-wrap items-center gap-1.5">
                    {!anySet
                      ? <span data-no-min className="rounded-lg px-2 py-1 text-[11px] font-black" style={{ background: "rgba(251,191,36,.16)", color: "#fbbf24" }}>{t("الحد الأدنى غير محدد", "No minimum set")}</span>
                      : vs.map((v: any, i: number) => (
                        <span key={v.variant_id} data-min-chip className={cx("rounded-lg px-1.5 py-1 text-[10px] font-black", dk ? "bg-panel2" : "bg-panel2")} style={{ color: dk ? "#fff" : "rgb(var(--accent))" }}>
                          {v.size_name || v.color_name || v.sku}: <b className="num">{mins[i] === null ? "—" : num(mins[i])}</b>
                        </span>))}
                  </div>
                  {canEdit && <div className="mt-1.5 flex flex-wrap items-center gap-1">
                    <select data-min-target value={minSel} onChange={(e) => setMinSel(e.target.value)} className={cx("rounded-lg border px-1 py-1 text-[11px] font-bold", dk ? "border-white/20 bg-panel2 text-white" : "border-line bg-panel2 text-ink")}>
                      <option value="all">{t("كل المقاسات", "All sizes")}</option>
                      {vs.map((v: any) => <option key={v.variant_id} value={String(v.variant_id)}>{v.size_name || v.color_name || v.sku}</option>)}
                    </select>
                    <input data-min-value value={minVal} onChange={(e) => setMinVal(e.target.value)} inputMode="numeric" placeholder={t("الحد الأدنى", "Minimum")} className={cx("num w-16 rounded-lg border px-1 py-1 text-[11px] font-bold", dk ? "border-white/20 bg-panel2 text-white" : "border-line bg-panel2 text-ink")} />
                    <Btn size="sm" data-min-save disabled={saving} onClick={() => saveMin(false)}>{t("حفظ", "Save")}</Btn>
                    <Btn size="sm" kind="ghost" data-min-all disabled={saving} onClick={() => saveMin(true)}>{t("طبّق على كل المقاسات", "Apply to all sizes")}</Btn>
                  </div>}
                </>;
              })()}

              <div className={cx("mt-3 flex items-center justify-between text-[11px] font-black", mute)}>
                <span>{t("مبيعات آخر ٣٠ يوم", "Sold last 30 days")}</span>
                <span className={cx("num", ink)}>{num(sel.sold)} {t("قطعة", "pcs")}</span>
              </div>
              <div className="mt-1"><Spark data={sel.series.length ? sel.series : [0, 0]} color={dk ? "rgb(var(--accent))" : "rgb(var(--accent))"} w={300} h={44} /></div>

              <div className={cx("mt-2 flex items-center justify-between border-t pt-2 text-[11px] font-bold", dk ? "border-white/10" : "border-[#eee]")}>
                <span className={mute}>{t("آخر حركة", "Last movement")}</span>
                <span className={cx("num", ink)} data-prod-last>{lastText(sel)}</span>
              </div>

              <div className="mt-3 flex gap-2">
                {canEdit && <Btn className="flex-1" data-prod-edit onClick={() => edit(sel)}>{t("تعديل المنتج", "Edit product")}</Btn>}
                <Btn kind="ghost" onClick={() => { location.href = "/purchases"; }}>{t("توريد", "Supply")}</Btn>
              </div>
            </div>
          )}
        </div>
      )}

      {/* add product */}
      <Modal open={!!nw} onClose={() => setNw(null)} title={t("إضافة صنف", "Add product")}>
      {nw && <div className="space-y-3" data-add-product-form>
        <div className="grid gap-2 sm:grid-cols-2">
          <Field label={t("البراند", "Brand")}><Suggest value={nw.brand} onChange={(v) => setNw({ ...nw, brand: v })} options={(brands.data ?? []).map((b: any) => b.name)} listId="nw-brand" /></Field>
          <Field label={t("اسم الصنف", "Product name")}><Input value={nw.name} onChange={(e) => setNw({ ...nw, name: e.target.value })} /></Field>
          <Field label={t("الكود", "Style code")}><Input value={nw.style} onChange={(e) => setNw({ ...nw, style: e.target.value })} dir="ltr" /></Field>
          <Field label={t("القسم", "Category")}><Suggest value={nw.category} onChange={(v) => setNw({ ...nw, category: v })} options={(cats.data ?? []).map((c: any) => c.name)} listId="nw-cat" /></Field>
          <Field label={t("سعر البيع", "Retail")}><Input value={nw.retail} onChange={(e) => setNw({ ...nw, retail: latinDigits(e.target.value) })} inputMode="decimal" dir="ltr" /></Field>
          <Field label={t("أقل سعر", "Lowest price")}><Input value={nw.min} onChange={(e) => setNw({ ...nw, min: latinDigits(e.target.value) })} inputMode="decimal" dir="ltr" /></Field>
          <Field label={t("سعر الشراء", "Cost")}><Input value={nw.cost} onChange={(e) => setNw({ ...nw, cost: latinDigits(e.target.value) })} inputMode="decimal" dir="ltr" /></Field>
        </div>
        <Field label={t("الألوان (اكتب واضغط Enter)", "Colours (type, press Enter)")}><Chips id="npcl" value={nw.colors} onChange={(v) => setNw({ ...nw, colors: v })} suggestions={(colorsList.data ?? []).map((c: any) => c.name)} /></Field>
        <Field label={t("المقاسات (اختياري)", "Sizes (optional)")}><Chips id="npsz" value={nw.sizes} onChange={(v) => setNw({ ...nw, sizes: v })} placeholder="M, L, XL..." latin /></Field>
        <div className="flex gap-2"><Btn className="flex-1" data-np-save disabled={saving || !nw.brand.trim() || !nw.name.trim() || n(nw.retail) <= 0 || (nw.min !== "" && n(nw.min) > n(nw.retail))} onClick={create}>{saving ? "..." : t("حفظ الصنف", "Save product")}</Btn><Btn kind="ghost" onClick={() => setNw(null)}>{t("إلغاء", "Cancel")}</Btn></div>
      </div>}
      </Modal>

      {/* edit product */}
      <Modal open={!!open} onClose={() => setOpen(null)} title={t("تعديل الصنف", "Edit product")}>
        {open && <div className="space-y-3">
          <Field label={t("اسم الصنف", "Product name")}><Input value={name} onChange={(e) => setName(e.target.value)} /></Field>
          <Field label={t("القسم", "Category")}><Suggest value={cat} onChange={setCat} options={(cats.data ?? []).map((c: any) => c.name)} listId="ed-cat" /></Field>
          <label className="block text-sm font-bold">{t("صورة الصنف", "Product photo")}<input type="file" accept="image/*" className="mt-1 block w-full text-xs" onChange={(e) => photo(e.target.files?.[0])} /></label>
          <div className="space-y-1">
            {(open.variants ?? []).map((v: any) => (
              <div key={v.variant_id} className="grid grid-cols-[1fr_5rem_5rem_7rem] items-center gap-1 text-xs">
                <div className="num truncate font-bold">{[v.size_name, v.color_name].filter(Boolean).join(" · ") || v.sku}</div>
                <Input value={vals[v.variant_id]?.retail ?? ""} onChange={(e) => setVals({ ...vals, [v.variant_id]: { ...vals[v.variant_id], retail: latinDigits(e.target.value) } })} inputMode="decimal" dir="ltr" aria-label="retail" />
                <Input value={vals[v.variant_id]?.min ?? ""} onChange={(e) => setVals({ ...vals, [v.variant_id]: { ...vals[v.variant_id], min: latinDigits(e.target.value) } })} inputMode="decimal" dir="ltr" aria-label="min" />
                <Input value={vals[v.variant_id]?.barcode ?? ""} onChange={(e) => setVals({ ...vals, [v.variant_id]: { ...vals[v.variant_id], barcode: e.target.value } })} dir="ltr" aria-label="barcode" />
              </div>
            ))}
          </div>
          {/* حقول النوع من تعريف الإعداد على السيرفر، وبتتحفظ في جدول السمات */}
          <IndustryFields entityId={open.product_id} />
          <div className="mt-1 text-[11px] font-bold text-mute" data-matrix-hint>
            {indType === "clothing" ? t("المقاسات والألوان: كل تركيبة ليها باركود وسعر لوحدها في الجدول فوق.",
              "Sizes and colours: every combination has its own barcode and price in the table above.") : null}
          </div>
          <div className="flex gap-2"><Btn className="flex-1" data-save-product onClick={save}>{t("حفظ", "Save")}</Btn><Btn kind="ghost" onClick={() => setOpen(null)}>{t("إلغاء", "Cancel")}</Btn></div>
          {canEdit && <Btn kind="danger" data-doc-delete onClick={() => { setDelP(open); setOpen(null); }}>{t("حذف الصنف", "Delete product")}</Btn>}
        </div>}
      </Modal>

      <ConfirmDelete open={!!delP} title={t("حذف الصنف", "Delete product")} body={delP?.name ?? ""} askReason={false} onClose={() => setDelP(null)}
        onConfirm={async () => { try { await api(`products/${delP.product_id}`, { method: "DELETE" }); toast(t("تم حذف الصنف", "Product deleted")); } catch (e: any) { if (/history|Archive/i.test(String(e?.message ?? e))) { await api(`products/${delP.product_id}`, { method: "PATCH", body: { is_active: false } }); toast(t("الصنف عليه حركات فاتأرشف بدل الحذف", "Product has history, so it was archived instead")); } else { err(e); return; } } setDelP(null); list.reload(); }} />
    </div>
  );
}


