"use client";
/* شاشة المخزون (الكميات): مبنية على صورة المرجع. الأرقام الهندسية مقيسة من الصورة (ضرب 1.085). */
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { useAsync } from "@/components/ui";

let S = 1; // content scale: measured reference px -> real px (container width / 1010, kept near 1)
const P = (v: number) => `${Math.round(v * S * 10) / 10}px`;
const fmt = (v: any) => Number(v ?? 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fint = (v: any) => Number(v ?? 0).toLocaleString("en-US", { maximumFractionDigits: 2 });
const INK = "rgb(var(--accent))", MUTE = "#6b6890", PUR = "rgb(var(--accent))";
const shadow = "0 2px 10px rgba(99,73,206,.10)";

const Chev = () => <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d="M6 9l6 6 6-6" /></svg>;
const Cal = () => <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke={PUR} strokeWidth="2" strokeLinecap="round"><rect x="4" y="5" width="16" height="15" rx="2" /><path d="M8 3v4M16 3v4M4 10h16" /></svg>;

function Sel({ label, value, onChange, children, w }: { label: string; value: string; onChange: (v: string) => void; children: any; w: number }) {
  return <label style={{ flex: `${w} 1 0`, minWidth: 0 }} className="block">
    <span style={{ fontSize: P(11), color: INK }} className="mb-1 block font-black">{label}</span>
    <span className="relative block">
      <select data-r="sel" value={value} onChange={(e) => onChange(e.target.value)} style={{ height: P(31), borderRadius: P(10), boxShadow: shadow, fontSize: P(12), color: INK, background: "rgb(var(--panel2))", border: "1px solid rgb(var(--panel2))" }}
        className="w-full appearance-none ps-8 pe-3 font-black outline-none">{children}</select>
      <span className="pointer-events-none absolute start-3 top-1/2 -translate-y-1/2" style={{ color: PUR }}><Chev /></span>
    </span>
  </label>;
}

/** The three numbers for one product, per warehouse, with the held sales that own the reservations. */
function AvailPanel({ productId, onClose, onChanged }: { productId: number; onClose: () => void; onChanged?: () => void }) {
  const { t } = useApp();
  const q = useAsync<any>(() => api(`inventory/products/${productId}/availability`), [productId]);
  const d = q.data;
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  // The manager's one action when a count left less than what a held sale promised: give the
  // promises back, then show the numbers as they really are.
  const releaseOver = async () => {
    const whs = (d?.warehouses ?? []).filter((w: any) => w.over_reserved);
    setBusy(true); setErr("");
    try {
      for (const w of whs) await api(`inventory/products/${productId}/release-reservations`, { method: "POST", query: { warehouse_id: w.warehouse_id } });
      q.reload(); onChanged?.();
    } catch (e: any) { setErr(String(e?.message ?? e)); } finally { setBusy(false); }
  };
  const pill = (n: number, min?: number | null) => n <= 0 ? "#fca5a5"
    : (min !== null && min !== undefined && n <= Number(min)) ? "#fbbf24" : "#6ee7a8";
  return <div className="fixed inset-0 z-50 grid place-items-center bg-black/30 p-4" onClick={onClose}>
    <div dir="rtl" onClick={(e) => e.stopPropagation()} className="w-full max-w-xl rounded-2xl border border-line bg-panel p-4 shadow-2xl" data-avail-panel>
      <div className="mb-3 flex items-center justify-between">
        <span className="text-sm font-black text-ink">{t("المخزون والمحجوز", "Stock and reservations")} · {d?.name ?? "..."}</span>
        <button onClick={onClose} className="text-lg leading-none text-bad">×</button>
      </div>
      {!d ? <div className="py-6 text-center text-sm text-mute">...</div> : <>
        <div className="mb-3 grid grid-cols-3 gap-2 text-center">
          <div className="rounded-xl bg-panel2 p-2"><div className="text-[11px] font-bold text-mute">{t("الفعلي", "Actual")}</div><div className="num text-lg font-black">{d.totals.on_hand}</div></div>
          <div className="rounded-xl bg-panel2 p-2"><div className="text-[11px] font-bold text-mute">{t("المحجوز", "Reserved")}</div><div className="num text-lg font-black" style={{ color: "#fbbf24" }}>{d.totals.reserved}</div></div>
          <div className="rounded-xl bg-panel2 p-2"><div className="text-[11px] font-bold text-mute">{t("المتاح للبيع", "Available")}</div><div className="num text-lg font-black" style={{ color: pill(Number(d.totals.available), (d.warehouses ?? []).reduce((m: number | null, w: any) => (w.min_stock ? Math.max(m ?? 0, Number(w.min_stock)) : m), null)) }}>{d.totals.available}</div></div>
        </div>
        {d.totals.over_reserved && <div className="mb-2 flex items-center justify-between gap-2 rounded-xl bg-bad/10 p-2 text-[12px] font-bold text-bad">
          <span>{t("محجوز أكبر من الموجود — محتاج مراجعة", "Reserved above stock - needs review")}</span>
          <button type="button" data-release-reservations disabled={busy} onClick={releaseOver} className="shrink-0 rounded-lg border border-bad/40 bg-panel px-2 py-1 text-[11px] font-black text-bad disabled:opacity-50">{busy ? t("بيتم الإفراج…", "Releasing…") : t("إفراج عن الحجز", "Release the reservation")}</button>
        </div>}
        {!!err && <div className="mb-2 rounded-xl bg-bad/10 p-2 text-[11px] font-bold text-bad">{err}</div>}
        <div className="max-h-40 overflow-auto rounded-xl border border-line">
          <table className="w-full text-[12px]"><thead><tr className="bg-panel2 font-black"><th className="p-1.5 text-center">{t("المخزن", "Warehouse")}</th><th className="p-1.5 text-center">{t("الفعلي", "Actual")}</th><th className="p-1.5 text-center">{t("المحجوز", "Reserved")}</th><th className="p-1.5 text-center">{t("المتاح", "Available")}</th></tr></thead>
            <tbody>{(d.warehouses ?? []).map((w: any) => <tr key={w.warehouse_id} className="border-t border-line"><td className="p-1.5 text-center">{w.warehouse}</td><td className="num p-1.5 text-center">{w.on_hand}</td><td className="num p-1.5 text-center" style={{ color: "#fbbf24" }}>{w.reserved}</td><td className="num p-1.5 text-center" style={{ color: pill(Number(w.available)) }}>{w.available}</td></tr>)}</tbody></table>
        </div>
        <div className="mt-3 text-[11px] font-bold text-mute">{t("البيعات المعلّقة اللي حاجزة الكمية:", "Held sales holding it:")}</div>
        {(d.held_sales ?? []).length === 0
          ? <div className="text-[12px] text-mute">{t("مفيش حجز", "Nothing reserved")}</div>
          : <ul className="mt-1 max-h-32 space-y-1 overflow-auto text-[12px]">{(d.held_sales ?? []).map((h: any, i: number) => <li key={i} className="flex justify-between rounded-lg bg-panel2 px-2 py-1"><span className="num font-bold" dir="ltr">{h.number}</span><span className="text-mute">{h.sku} · {h.warehouse}</span><span className="num font-black" style={{ color: "#fbbf24" }}>{h.qty}</span></li>)}</ul>}
      </>}
    </div>
  </div>;
}

export default function InventoryStock() {
  const { t, lang, warehouses, company } = useApp();
  const root = useRef<HTMLDivElement>(null);
  const [sc, setSc] = useState(1);
  useEffect(() => { const el = root.current; if (!el) return; const f = () => setSc(Math.min(1.15, Math.max(0.95, el.clientWidth / 1010))); f(); const ro = new ResizeObserver(f); ro.observe(el); return () => ro.disconnect(); }, []);
  S = sc;
  const [q, setQ] = useState(""); const [wh, setWh] = useState(""); const [cat, setCat] = useState(""); const [stat, setStat] = useState("all");
  const [view, setView] = useState("all"); const [asOf, setAsOf] = useState(() => new Date().getFullYear() + "-12-31");
  const [applied, setApplied] = useState({ q: "", wh: "", cat: "", stat: "all", view: "all", asOf: asOf });
  const [page, setPage] = useState(1);
  const [pick, setPick] = useState<Set<string>>(new Set());
  const [menu, setMenu] = useState<string | null>(null);
  const [availId, setAvailId] = useState<number | null>(null);
  const dateRef = useRef<HTMLInputElement>(null);
  const cats = useAsync<any[]>(() => api("products/categories"), []);
  const eff = applied.view === "available" && applied.stat === "all" ? "available" : applied.stat;
  const data = useAsync<any>(() => api("inventory/overview", { query: { warehouse_id: applied.wh || undefined, category_id: applied.cat || undefined, status: eff, q: applied.q || undefined, as_of: applied.asOf || undefined, page, page_size: 5 } }), [applied, page]);
  useEffect(() => { setPick(new Set()); }, [applied, page]);
  const d = data.data; const rows: any[] = d?.rows ?? []; const total = d?.total ?? 0; const pages = Math.max(1, Math.ceil(total / 5));
  const kp = d?.kpis;
  const key = (r: any) => `${r.variant_id ?? "p" + r.product_id}-${r.warehouse_id}`;
  const apply = () => { setApplied({ q, wh, cat, stat, view, asOf }); setPage(1); };
  const typed = useRef(false);
  useEffect(() => { if (!typed.current) { typed.current = true; return; } const id = setTimeout(() => { setApplied((a) => ({ ...a, q })); setPage(1); }, 250); return () => clearTimeout(id); }, [q]);
  const label = (r: any) => [r.name, r.size, r.color].filter(Boolean).join(" · ");
  const shownPages = useMemo(() => { const a: number[] = []; for (let i = Math.max(1, page - 2); i <= Math.min(pages, Math.max(5, page + 2)); i++) a.push(i); return a; }, [page, pages]);
  async function allRows() { return (await api<any>("inventory/overview", { query: { warehouse_id: applied.wh || undefined, category_id: applied.cat || undefined, status: eff, q: applied.q || undefined, as_of: applied.asOf || undefined, page: 1, page_size: 100 } })).rows as any[]; }
  async function exportCsv() {
    const rs = await allRows();
    const head = ["الصنف", "المخزن", "الفعلي", "المحجوز", "المتاح للبيع", "متوسط التكلفة", "القيمة"];
    const body = rs.map((r) => [label(r), r.warehouse, r.on_hand, r.reserved ?? 0, r.available ?? 0, r.avg_cost ?? "", r.value ?? ""]);
    const csv = "\ufeff" + [head, ...body].map((l) => l.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(",")).join("\r\n");
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); a.download = "inventory.csv"; a.click();
  }
  // r124: the KPI strip is glass with the same flat line icons as the rest of the program.
  const ICON_D: Record<string, string> = {
    val: "M3 7a2 2 0 012-2h13v4M3 7v11a2 2 0 002 2h15V9H5a2 2 0 01-2-2zM16 14h2",
    items: "M3 7l9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4M12 11v10",
    wh: "M3 10l9-6 9 6v10H3zM9 20v-6h6v6",
    low: "M12 4l9 16H3zM12 10v4M12 17v.5",
  };
  const card = (_bg: string, icon: string, title: string, val: any, unit: string, grow?: boolean) => (
    <div data-r="card" style={{ flex: grow ? "1 1 0" : `0 0 ${P(189)}`, background: "rgb(var(--panel) / .52)", borderRadius: P(14), height: P(83),
      border: "1px solid rgb(var(--line))", boxShadow: "inset 0 1px 0 rgba(255,255,255,.09)", backdropFilter: "blur(14px)" }} className="relative min-w-0">
      <svg viewBox="0 0 24 24" fill="none" stroke="rgb(var(--accent))" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"
        style={{ width: P(26), height: P(26), top: P(14), insetInlineStart: P(14), position: "absolute" }}><path d={ICON_D[icon] ?? ICON_D.items} /></svg>
      <div className="absolute" style={{ top: P(11), insetInlineStart: P(50), insetInlineEnd: P(8), textAlign: "right" }}>
        <div style={{ fontSize: P(10), letterSpacing: "-0.15px", color: "rgb(var(--mute))" }} className="truncate font-black">{title}</div>
        <div style={{ marginTop: P(3), fontSize: P(21), color: "rgb(var(--ink))" }} className="num flex items-baseline justify-end gap-1 whitespace-nowrap font-black leading-none">{val}</div>
        <div style={{ marginTop: P(4), fontSize: P(11), color: "rgb(var(--mute))" }} className="whitespace-nowrap font-black">{unit}</div>
      </div>
    </div>);
  const btn = { height: P(29), borderRadius: P(10), boxShadow: shadow, background: "rgb(var(--panel2))", border: "1px solid rgb(var(--mute))", fontSize: P(12), color: INK };
  return (
    <div ref={root} data-stock-root style={{ minHeight: "100%", padding: `${P(5)} ${P(7)} ${P(20)} 0` }} onClick={() => setMenu(null)}>
      {/* banner + KPI cards */}
      <div data-r="banner" className="relative overflow-hidden" style={{ height: P(127), borderRadius: P(16), border: "1px solid rgb(var(--line))", background: "rgb(var(--panel) / .40)", backdropFilter: "blur(16px)" }}>
        <div className="absolute flex" style={{ top: P(40), insetInlineEnd: 0, insetInlineStart: P(198), gap: P(8) }}>
          {card("linear-gradient(180deg,#eaf7ef,#d7f0e0)", "items", t("المتاح للبيع", "Available to sell"), fint(kp?.available ?? 0), t("قطعة", "pcs"))}
          {card("linear-gradient(180deg,#faf6f4,#fce6d7)", "wh", t("المخازن", "Warehouses"), fint(kp?.warehouses ?? 0), t("مخزن", "warehouses"))}
          {card("linear-gradient(180deg,#f2f8f9,#dff1ef)", "items", t("عدد الأصناف", "Items"), fint(kp?.items ?? 0), "")}
          {card("linear-gradient(180deg,rgb(var(--panel2)),rgb(var(--panel2)))", "val", t("إجمالي قيمة المخزون", "Stock value"), <>{Number(kp?.total_value ?? 0).toLocaleString("en-US", { maximumFractionDigits: 0 })}</>, "", true)}
        </div>
      </div>
      {/* مطابقة المخزون بالدفتر: الفرق بين قيمة حركة التكلفة وحساب 1300 بيتعرض بمصادره — مش بيتخفي */}
      {d?.ledger && Number(d.ledger.difference) !== 0 && (
        <div data-stock-ledger className="mx-1 mt-2 rounded-xl border border-warn/40 bg-panel2 px-3 py-2 text-[11.5px] font-bold text-warn">
          {t("قيمة المخزون من حركة التكلفة", "Stock value from cost movement")} {Number(d.ledger.cost_value).toLocaleString("en-US", { maximumFractionDigits: 2 })}
          {" · "}{t("الدفتر 1300", "Ledger 1300")} {Number(d.ledger.value).toLocaleString("en-US", { maximumFractionDigits: 2 })}
          {" · "}{t("الفرق", "Difference")} {Number(d.ledger.difference).toLocaleString("en-US", { maximumFractionDigits: 2 })}
          {Array.isArray(d.ledger.sources) && d.ledger.sources.length > 0 && (
            <> {" — "}{t("مصادر الحركة على 1300", "Movements on 1300")}: {d.ledger.sources.map((x: any) => `${x.source} (${x.debit}/${x.credit})`).join(" · ")}</>
          )}
        </div>
      )}
      {/* filters */}
      <div data-r="panel" style={{ marginInlineStart: P(4), marginTop: P(8), borderRadius: P(16), background: "rgb(var(--panel2))", border: "1px solid rgb(var(--panel2))", boxShadow: shadow, paddingTop: P(14), paddingBottom: P(10), paddingInlineStart: P(1), paddingInlineEnd: 0 }}>
        <div data-r="bar" className="relative" style={{ height: P(23) }}>
          <input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && apply()} aria-label="search" style={{ height: "100%", borderRadius: P(12), background: "rgb(var(--panel2))", border: "1px solid rgb(var(--panel2))", boxShadow: "none", paddingInlineStart: q ? P(34) : P(250), paddingInlineEnd: q ? P(26) : P(12), fontSize: P(12), color: INK }} className="w-full font-bold outline-none" />
          <span className="pointer-events-none absolute inset-y-0 flex items-center gap-2" style={{ insetInlineStart: P(10), fontSize: P(11.5), color: INK }}>
            <svg viewBox="0 0 24 24" width={P(16)} height={P(16)} fill={PUR}><path d="M3 4h18l-7 8v7l-4 2v-9z" /></svg>
            {!q && <b className="font-black">{t("فلتر البحث", "Search filter")}</b>}{!q && <span style={{ fontSize: P(10), color: MUTE }} className="font-bold">{t("ابحث برقم الصنف أو اسمه ...", "Search by item number or name ...")}</span>}
          </span>
          {!!q && <button onClick={() => { setQ(""); setApplied((a) => ({ ...a, q: "" })); setPage(1); }} aria-label="clear search" style={{ insetInlineEnd: P(8), color: MUTE, fontSize: P(13) }} className="absolute inset-y-0 flex items-center px-1 font-black">✕</button>}
        </div>
        <div className="flex items-end" style={{ marginTop: P(14), gap: P(16), paddingInlineStart: P(20), paddingInlineEnd: P(9) }}>
          <Sel w={172} label={t("المخزن", "Warehouse")} value={wh} onChange={setWh}><option value="">{t("كل المخازن", "All warehouses")}</option>{warehouses.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}</Sel>
          <Sel w={141} label={t("الفئة", "Category")} value={cat} onChange={setCat}><option value="">{t("كل الفئات", "All categories")}</option>{(cats.data ?? []).map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</Sel>
          <Sel w={166} label={t("حالة الصنف", "Item status")} value={stat} onChange={setStat}><option value="all">{t("الكل", "All")}</option><option value="available">{t("فيه متاح", "Has available")}</option><option value="reserved">{t("محجوز", "Reserved")}</option><option value="fully_reserved">{t("محجوز بالكامل", "Fully reserved")}</option><option value="zero_available">{t("متاح صفر", "Zero available")}</option><option value="low_available">{t("متاح قليل", "Low available")}</option><option value="over_reserved">{t("محجوز أكبر من الموجود", "Reserved above stock")}</option><option value="out">{t("مخزون سالب", "Negative")}</option></Sel>
          <Sel w={153} label={t("طريقة العرض", "View")} value={view} onChange={setView}><option value="all">{t("جميع الأصناف", "All items")}</option><option value="available">{t("المتوفر فقط", "Available only")}</option></Sel>
          <label style={{ flex: "145 1 0", minWidth: 0 }} className="block"><span style={{ fontSize: P(11), color: INK }} className="mb-1 block font-black">{t("إلى تاريخ", "As of")}</span>
            <span className="relative block" onClick={() => { try { (dateRef.current as any)?.showPicker?.(); } catch { /* ignore */ } }}>
              <span style={{ height: P(31), borderRadius: P(10), boxShadow: shadow, fontSize: P(12), color: INK, background: "rgb(var(--panel2))", border: "1px solid rgb(var(--panel2))" }} className="num flex cursor-pointer items-center justify-center font-black">{asOf.replace(/-/g, "/")}</span>
              <span className="absolute end-3 top-1/2 -translate-y-1/2"><Cal /></span>
              <input ref={dateRef} type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} className="pointer-events-none absolute inset-0 opacity-0" tabIndex={-1} aria-label="as of" />
            </span></label>
          <button onClick={apply} style={{ flex: "129 1 0", minWidth: 0, height: P(31), borderRadius: P(10), background: "rgb(var(--accent))", boxShadow: "0 10px 22px -14px rgba(249,115,22,.85)", fontSize: P(12.5) }} className="flex items-center justify-center gap-2 font-black text-white">
            <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>{t("بحث وتصفية", "Search")}</button>
        </div>
      </div>
      {/* table card */}
      <div data-r="tcard" style={{ marginInlineStart: P(4), marginTop: P(13), borderRadius: P(16), background: "rgb(var(--panel2))", border: "1px solid rgb(var(--panel2))", boxShadow: shadow, padding: `${P(10)} ${P(8)} ${P(12)}` }}>
        <div data-r="toolbar" className="flex items-center" style={{ gap: P(8), marginBottom: P(6), padding: `0 ${P(2)}` }}>
          <a data-r="btn" href="/products" style={{ height: P(29), borderRadius: P(10), background: "linear-gradient(90deg,rgb(var(--accent)),rgb(var(--accent)))", fontSize: P(12.5), padding: `0 ${P(14)}`, boxShadow: "0 10px 22px -14px rgba(249,115,22,.85)" }} className="flex items-center gap-2 font-black text-white"><span style={{ fontSize: P(16) }}>+</span>{t("إضافة صنف جديد", "Add item")}</a>
          <span className="flex-1" />
          <span className="relative"><button onClick={(e) => { e.stopPropagation(); setMenu(menu === "bulk" ? null : "bulk"); }} style={{ ...btn, padding: `0 ${P(14)}` }} className="flex items-center gap-2 font-black">{t("إجراء جماعي", "Bulk action")}<Chev /></button>
            {menu === "bulk" && <div className="absolute z-20 mt-1 rounded-xl border border-line bg-panel p-1 text-[13px] font-bold shadow-lg" style={{ minWidth: 150 }}><a className="block rounded-lg px-3 py-2 hover:bg-panel2" href="/inventory?mode=count">{t("جرد", "Stock count")}</a><a className="block rounded-lg px-3 py-2 hover:bg-panel2" href="/inventory?mode=transfer">{t("تحويل بين المخازن", "Transfer")}</a></div>}</span>
          <button onClick={() => window.print()} style={{ ...btn, padding: `0 ${P(12)}` }} className="flex items-center gap-2 font-black">{t("طباعة", "Print")}<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke={PUR} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M6 9V3h12v6M6 18H4v-7h16v7h-2M8 14h8v7H8z" /></svg></button>
          <button onClick={exportCsv} style={{ ...btn, padding: `0 ${P(10)}` }} className="flex items-center gap-2 font-black"><span style={{ width: 20, height: 20, background: "#1f7a46", borderRadius: 4 }} className="grid place-items-center text-[11px] text-white">X</span>{t("تصدير Excel", "Export Excel")}<Chev /></button>
        </div>
        <div style={{ borderRadius: P(10), overflow: "hidden", background: "rgb(var(--panel) / .52)", backdropFilter: "blur(14px)", border: "1px solid rgb(var(--line))" }}>
          <table className="w-full" style={{ borderCollapse: "collapse", tableLayout: "fixed", fontSize: P(12), color: INK }}>
            <colgroup><col style={{ width: "3.5%" }} /><col style={{ width: "17.0%" }} /><col style={{ width: "12.5%" }} /><col style={{ width: "8.5%" }} /><col style={{ width: "7.5%" }} /><col style={{ width: "8.0%" }} /><col style={{ width: "6.5%" }} /><col style={{ width: "8.0%" }} /><col style={{ width: "9.0%" }} /><col style={{ width: "9.5%" }} /><col style={{ width: "10.0%" }} /></colgroup>
            <thead className="sticky top-0 z-10"><tr data-r="thead" style={{ background: "rgb(var(--panel2) / .85)", color: "rgb(var(--ink))", height: P(34), fontSize: P(12) }} className="font-black">
              <th><input type="checkbox" aria-label="all" checked={rows.length > 0 && pick.size === rows.length} onChange={(e) => setPick(e.target.checked ? new Set(rows.map(key)) : new Set())} /></th>
              <th className="text-center">{t("الصنف", "Item")}</th><th className="text-center">{t("المخزن", "Warehouse")}</th><th className="text-center">{t("الكمية الفعلية", "Actual")}</th><th className="text-center">{t("المحجوز", "Reserved")}</th><th className="text-center">{t("المتاح للبيع", "Available")}<span title={t("الفعلي = اللي على الرف. المحجوز = مضمون لبيعة معلّقة. المتاح للبيع = الفعلي ناقص المحجوز.", "Actual = on the shelf. Reserved = promised to a held sale. Available = actual minus reserved.")} style={{ cursor: "help", marginInlineStart: P(3) }}>ⓘ</span></th><th className="text-center">{t("الحد الأدنى", "Minimum")}</th><th className="text-center">{t("متوسط التكلفة", "Avg cost")}</th><th className="text-center">{t("القيمة الإجمالية", "Total value")}</th><th className="text-center">{t("الحالة", "Status")}</th><th className="text-center">{t("الإجراءات", "Actions")}</th></tr></thead>
            <tbody>{rows.map((r, i) => <tr data-r="row" key={key(r)} style={{ height: P(31), background: i % 2 ? "rgb(var(--panel2) / .45)" : "rgb(var(--panel) / .30)", borderBottom: "1px solid rgb(var(--line))" }} className="font-black">
              <td className="text-center"><input type="checkbox" aria-label="row" checked={pick.has(key(r))} onChange={(e) => { const s = new Set(pick); e.target.checked ? s.add(key(r)) : s.delete(key(r)); setPick(s); }} /></td>
              <td><span className="flex items-center pe-1"><span className="truncate">{label(r)}</span></span></td>
              <td className="truncate text-center">{r.warehouse}</td>
              <td className="num text-center">{fint(r.on_hand)}</td>
              <td className="text-center"><button type="button" data-cell-reserved onClick={(e) => { e.stopPropagation(); setAvailId(r.product_id); }} title={t("دوس تشوف الفواتير المعلّقة اللي حاجزة الكمية", "Click to see the held sales holding it")} className="num cursor-pointer border-b border-dotted" style={{ color: Number(r.reserved) > 0 ? "#fbbf24" : MUTE, fontWeight: 900 }}>{fint(r.reserved)}</button></td>
              <td className="text-center"><button type="button" data-cell-available onClick={(e) => { e.stopPropagation(); setAvailId(r.product_id); }} title={t("دوس تشوف المتاح في كل مخزن", "Click to see what is available in each warehouse")} className="num cursor-pointer border-b border-dotted" style={{ color: Number(r.available) <= 0 ? "#fca5a5" : (r.min_stock !== null && r.min_stock !== undefined && Number(r.available) <= Number(r.min_stock)) ? "#fbbf24" : "#6ee7a8", fontWeight: 900 }}>{fint(r.available)}</button></td>
              <td className="num text-center">{r.min_stock === null || r.min_stock === undefined ? <span data-no-min title={t("مفيش حد أدنى مسجّل للصنف ده — عشان كده مش بياخد «قرب يخلص». سجّله من شاشة المنتجات.", "No minimum is configured for this item, so it is never called low. Set one from Products.")} style={{ color: MUTE, fontSize: P(10.5) }}>{t("مش محدد", "Not set")}</span> : fint(r.min_stock)}</td>
              <td className="num text-center">{r.avg_cost ? fmt(r.avg_cost) : "—"}</td><td className="num text-center">{r.value ? fmt(r.value) : "—"}</td>
              <td className="text-center">{((): any => {
                // Two independent facts, so two badges: what the shelf holds, and what a held sale
                // has promised. An item can be low and partly reserved at the same time.
                const on = Number(r.on_hand), rs = Number(r.reserved), av = Number(r.available);
                const min = r.min_stock === null || r.min_stock === undefined ? null : Number(r.min_stock);
                const chip = (bg: string, fg: string, text: string, tip?: string) =>
                  <span title={tip} style={{ background: bg, color: fg, borderRadius: 99, padding: `${P(1)} ${P(7)}`, fontSize: P(10), whiteSpace: "nowrap" }}>{text}</span>;
                const stock = on <= 0 ? chip("rgba(248,113,113,.16)", "#fca5a5", t("خلص", "Out"))
                  : min !== null && on <= min ? chip("rgba(251,191,36,.16)", "#fbbf24", t("قرب يخلص", "Low"))
                  : chip("rgba(74,222,128,.14)", "#6ee7a8", t("متوفر", "In stock"));
                const resvBadge = r.over_reserved ? chip("rgba(248,113,113,.16)", "#fca5a5", t("محتاج مراجعة", "Needs review"), t("محجوز أكبر من الموجود — محتاج مراجعة", "Reserved above stock — needs review"))
                  : rs > 0 && rs >= on ? chip("rgba(248,113,113,.16)", "#fca5a5", t("محجوز بالكامل", "Fully reserved"))
                  : rs > 0 ? chip("rgba(251,191,36,.16)", "#fbbf24", t("محجوز جزئي", "Partly reserved"))
                  : null;
                return <span data-badges className="inline-flex flex-wrap items-center justify-center" style={{ gap: P(3) }}>{stock}{resvBadge}</span>;
              })()}</td>
              <td className="text-center"><span className="relative inline-block"><button onClick={(e) => { e.stopPropagation(); setMenu(menu === key(r) ? null : key(r)); }} style={{ width: P(36), height: P(22), borderRadius: P(8), background: "rgb(var(--panel2))", boxShadow: shadow, color: INK }} className="flex items-center justify-center gap-1 text-[12px]"><Chev />···</button>
                {menu === key(r) && <div className="absolute start-0 z-20 mt-1 rounded-xl border border-line bg-panel p-1 text-[13px] font-bold shadow-lg" style={{ minWidth: 150 }}><button type="button" onClick={(e) => { e.stopPropagation(); setAvailId(r.product_id); setMenu(null); }} className="block w-full rounded-lg px-3 py-2 text-start hover:bg-panel2">{t("تفاصيل المخزون والحجز", "Stock and reservations")}</button><a className="block rounded-lg px-3 py-2 hover:bg-panel2" href={`/products?q=${encodeURIComponent(r.sku)}`}>{t("فتح في المنتجات", "Open in Products")}</a></div>}</span></td></tr>)}
              {!rows.length && <tr><td colSpan={11} className="py-8 text-center font-bold" style={{ color: MUTE }}>{data.loading ? "..." : t("لا توجد بيانات", "No data")}</td></tr>}</tbody>
          </table>
        </div>
      </div>
      {availId !== null && <AvailPanel productId={availId} onClose={() => setAvailId(null)} onChanged={() => data.reload()} />}
      {/* pagination */}
      <div data-r="pager" className="flex items-center justify-between" style={{ marginInlineStart: P(4), marginTop: P(8), borderRadius: P(14), background: "rgb(var(--panel2))", border: "1px solid rgb(var(--panel2))", height: P(34), padding: `0 ${P(8)}`, fontSize: P(11.5), color: INK }}>
        <div className="flex items-center" style={{ gap: P(8) }}>
          <button disabled={page <= 1} onClick={() => setPage(page - 1)} style={{ height: P(24), borderRadius: P(10), padding: `0 ${P(14)}`, background: "rgb(var(--panel))", boxShadow: shadow, opacity: page <= 1 ? 0.5 : 1 }} className="font-black">{t("السابق", "Previous")}</button>
          {shownPages.map((n) => <button key={n} onClick={() => setPage(n)} style={{ width: P(24), height: P(24), borderRadius: P(10), background: n === page ? "rgb(var(--accent))" : "rgb(var(--panel2))", color: n === page ? "#fff" : INK, boxShadow: shadow }} className="num font-black">{n}</button>)}
          <button disabled={page >= pages} onClick={() => setPage(page + 1)} style={{ height: P(24), borderRadius: P(10), padding: `0 ${P(14)}`, background: "rgb(var(--panel))", boxShadow: shadow, opacity: page >= pages ? 0.5 : 1 }} className="font-black">{t("التالي", "Next")}</button>
        </div>
        <span className="num font-black">{t(`عرض ${total ? (page - 1) * 5 + 1 : 0}-${Math.min(page * 5, total)} من ${fint(total)} صنف`, `Showing ${total ? (page - 1) * 5 + 1 : 0}-${Math.min(page * 5, total)} of ${fint(total)}`)}</span>
      </div>
    </div>
  );
}
