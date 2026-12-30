"use client";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, friendly } from "@/lib/api";
import { useApp } from "@/lib/ctx";
import { useRowListNav } from "@/lib/rowNav";
import { colorName } from "@/lib/colors";
import { n, num } from "@/lib/format";
import { cx, useAsync } from "@/components/ui";

export type CountView = "base" | "scan";

const P = "rgb(var(--accent))", LAV = "rgb(var(--lav))", LAV2 = "rgb(var(--lav2))";
const ORG = "#f59e0b", RED = "#ef4444", GRN = "#16a34a", YBG = "rgb(var(--warnbg))", YTX = "rgb(var(--warntx))";

type Scan = { barcode: string; variant_id: number; at: string };
type Session = { scans: Scan[]; manual: Record<string, number>; prevCount: number; prevAt: string | null; paused: boolean };
const EMPTY: Session = { scans: [], manual: {}, prevCount: 0, prevAt: null, paused: false };
const hhmmss = () => new Date().toLocaleTimeString("en-GB", { hour12: false });

function Chip({ children, tone = "plain", onClick, title }: { children: any; tone?: "plain" | "lav" | "yellow" | "red" | "green" | "orange"; onClick?: () => void; title?: string }) {
  const bg = tone === "lav" ? "bg-lav text-accent" : tone === "yellow" ? "text-warntx" : tone === "red" ? "text-bad" : tone === "green" ? "text-ok" : tone === "orange" ? "text-warn" : "text-ink";
  const style = tone === "yellow" ? { background: YBG } : tone === "red" ? { background: "rgb(var(--badbg))" } : tone === "green" ? { background: "rgb(var(--okbg))" } : tone === "orange" ? { background: "rgb(var(--orgbg))" } : undefined;
  const C: any = onClick ? "button" : "span";
  return <C onClick={onClick} title={title} style={style} className={cx("inline-flex items-center gap-1 rounded-lg px-2 py-[3px] text-[11px] font-black", bg, onClick && "cursor-pointer")}>{children}</C>;
}

function KpiCard({ label, value, icon, tint, dark, sub }: { label: string; value: any; icon: any; tint: string; dark?: boolean; sub?: string }) {
  return <div className={cx("flex items-center justify-between gap-2 rounded-2xl px-3 py-2", dark ? "text-white" : "border border-line bg-panel")} style={dark ? { background: "rgb(var(--accent))" } : undefined}>
    <div className="min-w-0 text-end">
      <div className={cx("truncate text-[11px] font-bold", dark ? "text-white/70" : "text-mute")}>{label}</div>
      <div className="flex items-baseline justify-end gap-1"><span className={cx("num text-[19px] font-black leading-none", dark && "text-white")}>{value}</span>{sub && <span className={cx("text-[10px] font-bold", dark ? "text-white/60" : "text-mute")}>{sub}</span>}</div>
    </div>
    <span className="grid h-8 w-8 shrink-0 place-items-center rounded-xl text-white" style={{ background: tint }}>{icon}</span>
  </div>;
}

const icCheck = <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"><path d="M5 13l4 4L19 7" /></svg>;
const icClock = <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><circle cx="12" cy="12" r="8" /><path d="M12 8v4l3 2" /></svg>;
const icWarn = <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><path d="M12 8v5M12 16.5v.5" /><path d="M10.3 4.2 2.9 17a2 2 0 0 0 1.7 3h14.8a2 2 0 0 0 1.7-3L13.7 4.2a2 2 0 0 0-3.4 0Z" /></svg>;
const icList = <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><path d="M4 7h16M4 12h10M4 17h13" /></svg>;
const icBolt = <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M13 3 5 14h6l-1 7 8-11h-6l1-7Z" /></svg>;
const icBar = <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M4 6v12M8 6v12M12 6v12M16 6v12M20 6v12" /></svg>;
const icScan = <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M4 8V6a2 2 0 0 1 2-2h2M20 8V6a2 2 0 0 0-2-2h-2M4 16v2a2 2 0 0 0 2 2h2M20 16v2a2 2 0 0 1-2 2h-2M4 12h16" /></svg>;

export default function Count({ view, chrome = true }: { view: CountView; chrome?: boolean }) {
  const { t, lang, warehouseId, warehouses, toast } = useApp();
  const stock = useAsync<any[]>(() => (warehouseId ? api("inventory/stock", { query: { warehouse_id: warehouseId, include_zero: "true" } }) : Promise.resolve([])), [warehouseId]);
  // the pieces card reads the one calculation (app/services/quantities.py) instead of adding the
  // rows up here, so the count sheet, the stock screen and the products screen print one number
  const tot = useAsync<any>(() => (warehouseId ? api("inventory/totals", { query: { warehouse_id: warehouseId } }) : Promise.resolve(null)), [warehouseId]);
  const ov = useAsync<any[]>(() => api("products/overview", { query: { limit: 2000 } }).catch(() => []), []);
  // his ask: an item that is not in the list yet can still be counted, so it joins the table as a row
  const [extra, setExtra] = useState<any[]>([]);
  const rows = useMemo(() => [...(stock.data ?? []), ...extra], [stock.data, extra]);

  const notListed = useMemo(() => {
    const have = new Set(rows.map((r: any) => r.variant_id));
    const out: any[] = [];
    (ov.data ?? []).forEach((pr: any) => (pr.variants ?? []).forEach((v: any) => {
      if (have.has(v.variant_id)) return;
      out.push({ variant_id: v.variant_id, product_name: pr.name, size_name: v.size_name ?? null, color_name: v.color_name ?? null, barcode: v.barcode ?? null, product_code: pr.code ?? pr.product_code ?? null, on_hand: 0 });
    }));
    return out;
  }, [ov.data, rows]);

  const price = useMemo(() => {
    const m = new Map<number, number>();
    (ov.data ?? []).forEach((p: any) => (p.variants ?? []).forEach((v: any) => m.set(v.variant_id, n(v.retail_price))));
    return m;
  }, [ov.data]);

  const key = "mam_count_" + (warehouseId ?? 0);
  const [ses, setSes] = useState<Session>(EMPTY);
  useEffect(() => { try { const raw = localStorage.getItem(key); const v = raw ? { ...EMPTY, ...JSON.parse(raw) } : EMPTY; setSes(v); const last = v.scans[v.scans.length - 1]; if (last) setCode(last.barcode); } catch { setSes(EMPTY); } }, [key]);
  const save = (s: Session) => { setSes(s); try { localStorage.setItem(key, JSON.stringify(s)); } catch { } };

  const per = useMemo(() => {
    const m = new Map<number, { q: number; at: string }>();
    ses.scans.forEach((s) => { const c = m.get(s.variant_id) ?? { q: 0, at: s.at }; c.q++; if (s.at >= c.at) c.at = s.at; m.set(s.variant_id, c); });
    // his ask: in the manual count he types the number himself, so a typed number wins over the scan tally
    Object.entries(ses.manual ?? {}).forEach(([k, v]) => { const id = Number(k); const cur = m.get(id); m.set(id, { q: v, at: cur?.at ?? t("يدوي", "typed") }); });
    return m;
  }, [ses.scans, ses.manual, t]);

  /* his words: «الأصناف غير القطع» — an صنف is a product/model, a قطعة is one physical piece.
     The badge counts products, the card counts pieces; rows stay one per size/colour. */
  const productCount = new Set(rows.map((r) => (r.product_code || r.product_name || String(r.variant_id)))).size;
  const navRef = useRef<HTMLDivElement | null>(null);
  useRowListNav(navRef);
  const totalSys = tot.data ? n(tot.data.pieces) : rows.reduce((a, r) => a + n(r.on_hand), 0);
  const scanned = Array.from(per.values()).reduce((a, x) => a + x.q, 0);
  // «قطع لسه ما اتعدتش» is a count of pieces, not a subtraction: the pieces sitting in rows that
  // nobody has counted yet. The footer prints the same number from the same rows.
  const gap = rows.filter((r) => !per.get(r.variant_id)).reduce((a, r) => a + n(r.on_hand), 0);
  const counted = rows.filter((r) => per.get(r.variant_id));
  const diffRows = counted.map((r) => ({ r, q: per.get(r.variant_id)!.q, d: per.get(r.variant_id)!.q - n(r.on_hand) }));
  const withDiff = diffRows.filter((x) => x.d !== 0);
  const diffPieces = diffRows.reduce((a, x) => a + x.d, 0);
  const unknown = 0;

  const byBarcode = useMemo(() => { const m = new Map<string, any>(); rows.forEach((r) => r.barcode && m.set(String(r.barcode), r)); return m; }, [rows]);
  const [code, setCode] = useState("");
  const inp = useRef<HTMLInputElement | null>(null);
  const [q, setQ] = useState("");
  const [note, setNote] = useState("");
  const [toWh, setToWh] = useState("");
  const [tab, setTab] = useState<"all" | "diff">("all");
  const [scanTab, setScanTab] = useState<"scans" | "items">("scans");
  // one click on the عدد cell puts the cursor in it, Enter or leaving the cell saves the number
  const [draft, setDraft] = useState<Record<number, string>>({});
  const auto = useRef<any>(null);
  // his ask: scan after scan with no click and no Enter — whatever is typed that matches a barcode adds itself
  useEffect(() => {
    if (view !== "scan") return;
    const keep = (e: KeyboardEvent) => {
      const el = document.activeElement as HTMLElement | null;
      const typing = !!el && ["INPUT", "SELECT", "TEXTAREA"].includes(el.tagName);
      if (!typing && e.key.length === 1) inp.current?.focus();
    };
    document.addEventListener("keydown", keep);
    return () => document.removeEventListener("keydown", keep);
  }, [view]);
  // a barcode read on the phone counts here too, exactly like the hardware scanner
  const doScanRef = useRef<(c: string) => void>(() => {});
  useEffect(() => {
    const f = (e: Event) => { const c = String((e as CustomEvent).detail?.code ?? ""); if (c) doScanRef.current(c); };
    window.addEventListener("mam-scan", f);
    return () => window.removeEventListener("mam-scan", f);
  }, []);
  function commitQty(variantId: number) {
    const raw = draft[variantId];
    if (raw === undefined) return;
    const man = { ...(ses.manual ?? {}) };
    if (raw === "") delete man[variantId]; else man[variantId] = Math.max(0, parseInt(raw, 10) || 0);
    save({ ...ses, manual: man });
    setDraft((d) => { const c = { ...d }; delete c[variantId]; return c; });
  }
  const [onlyGap, setOnlyGap] = useState(false);

  function doScan(raw: string) {
    const c = raw.trim(); if (!c) return;
    if (ses.paused) { toast(t("الجلسة متوقفة مؤقتاً", "Session paused"), "bad"); return; }
    const r = byBarcode.get(c);
    if (!r) { toast(t("الباركود مش موجود في المخزن ده", "Unknown barcode in this warehouse"), "bad"); setCode(""); return; }
    const man = { ...(ses.manual ?? {}) };
    if (man[r.variant_id] !== undefined) man[r.variant_id] = man[r.variant_id] + 1;
    save({ ...ses, manual: man, scans: [...ses.scans, { barcode: c, variant_id: r.variant_id, at: hhmmss() }] });
    setCode("");
    setTimeout(() => { inp.current?.focus(); inp.current?.select(); }, 0);
  }  doScanRef.current = doScan;

  async function saveCount() {
    const lines = counted.map((r) => ({ variant_id: r.variant_id, counted_qty: String(per.get(r.variant_id)!.q) }));
    if (!lines.length) { toast(t("مفيش مسحات", "Nothing scanned"), "bad"); return; }
    try {
      await api("inventory/stocktakes", { method: "POST", body: { warehouse_id: warehouseId, note: note || null, lines } });
      toast(t("تم حفظ الجرد", "Count saved"));
      save({ ...EMPTY, prevCount: ses.prevCount + scanned, prevAt: hhmmss() });
      setCode(""); setNote(""); stock.reload();
    } catch (e) { toast(friendly(e), "bad"); }
  }
  function exportCsv() {
    const head = "barcode,item,size,colour,qty,scanned,last,diff";
    const body = rows.map((r) => { const p = per.get(r.variant_id); return [r.barcode ?? "", r.product_name, r.size_name ?? "", colorName(r.color_name, lang), n(r.on_hand), p ? p.q : "", p ? p.at : "", p ? p.q - n(r.on_hand) : ""].join(","); }).join("\n");
    const url = URL.createObjectURL(new Blob([head + "\n" + body], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a"); a.href = url; a.download = "stock-count.csv"; a.click(); URL.revokeObjectURL(url);
  }
  function importCsv(f: File) {
    const rd = new FileReader();
    rd.onload = () => {
      const txt = String(rd.result || ""); const out: Scan[] = [];
      txt.split(/\r?\n/).forEach((ln) => { const parts = ln.split(","); const bc = (parts[0] || "").trim(); const qty = Number(parts[4] ?? parts[1] ?? 1); const r = byBarcode.get(bc); if (r && qty > 0) for (let i = 0; i < qty; i++) out.push({ barcode: bc, variant_id: r.variant_id, at: hhmmss() }); });
      if (out.length) save({ ...ses, scans: [...ses.scans, ...out] });
    };
    rd.readAsText(f);
  }

  const shown = useMemo(() => {
    const s = q.trim().toLowerCase();
    let list = rows.filter((r) => { if (!s) return true; const h = `${r.product_name} ${r.product_code ?? ""} ${r.sku} ${r.barcode ?? ""} ${r.size_name ?? ""} ${colorName(r.color_name, lang)}`.toLowerCase(); return s.split(/\s+/).every((k) => h.includes(k)); });
    if (view === "base" && tab === "diff") list = list.filter((r) => { const p = per.get(r.variant_id); return p && p.q - n(r.on_hand) !== 0; });
    if (onlyGap) list = list.filter((r) => !per.get(r.variant_id));
    /* his order: by the item's letters first, then its code, so the sheet reads the same every time */
    const coll = new Intl.Collator("ar", { numeric: true, sensitivity: "base" });
    const cmp = (a: any, b: any) => coll.compare(String(a ?? ""), String(b ?? ""));
    list = [...list].sort((a, b) => cmp(a.product_name, b.product_name) || cmp(a.product_code, b.product_code)
      || cmp(a.size_name, b.size_name) || cmp(a.color_name, b.color_name) || cmp(a.variant_id, b.variant_id));
    return list.slice(0, 400);
  }, [rows, q, tab, view, per, onlyGap, lang]);

  const whName = (id: number) => warehouses.find((w) => w.id === id)?.name ?? String(id);
  const pill = (active: boolean) => cx("rounded-xl px-3 py-[5px] text-[12px] font-black", active ? "bg-accent text-accentink shadow-[0_8px_18px_-12px_rgba(75,59,181,.9)]" : "text-ink");
  const sub = (active: boolean) => cx("rounded-xl border px-3 py-[4px] text-[12px] font-black", active ? "border-accent/40 bg-field text-accent" : "border-transparent text-mute");

  const lastAt = ses.scans.length ? ses.scans[ses.scans.length - 1] : null;
  const lastRow = lastAt ? rows.find((r) => r.variant_id === lastAt.variant_id) : null;

  return <div className={cx("flex h-[calc(100vh-106px)] w-full flex-col overflow-hidden px-3 pb-2 pt-2", chrome ? "mx-auto max-w-[1180px]" : "")} data-count-root>
    {/* header */}
    <div className="mb-1.5 flex shrink-0 items-start justify-between gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <button onClick={() => save({ ...ses, paused: !ses.paused })} className="flex items-center gap-1.5 rounded-full border border-line bg-field px-3 py-[6px] text-[11px] font-black text-ink shadow-sm">
          <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="currentColor"><rect x="7" y="5" width="3.5" height="14" rx="1" /><rect x="13.5" y="5" width="3.5" height="14" rx="1" /></svg>
          {ses.paused ? t("استئناف", "Resume") : t("إيقاف مؤقت", "Pause")}
        </button>
        <span className="flex items-center gap-1.5 rounded-full border border-line bg-field px-3 py-[6px] text-[11px] font-black shadow-sm">
          <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><path d="M4 7h16M4 12h10M4 17h7" /></svg>
          {t("لوحة المالك", "Owner panel")} <span className="rounded-md px-1.5 py-[1px] text-[10px]" style={{ background: YBG, color: YTX }}>{t(`فرق ${num(withDiff.length)}`, `diff ${num(withDiff.length)}`)}</span>
        </span>
        <span className="flex items-center gap-1.5 rounded-full px-3 py-[6px] text-[11px] font-black" style={{ background: LAV, color: P }}>
          <span className="h-2 w-2 rounded-full" style={{ background: GRN }} />{t("جلسة شغالة", "Session live")}
        </span>
      </div>
      {chrome && (<div className="text-end">
        <h1 className="text-[21px] font-black leading-tight">{t("المخزون", "Inventory")}</h1>
        <p className="mt-0.5 text-[11px] font-bold text-mute">{t("الكميات في المخزن المختار (من القائمة أعلى الشاشة).", "Quantities in the selected warehouse (top bar).")}</p>
      </div>)}
    </div>

    {/* tabs */}
    {chrome && (<div className="mb-1 flex shrink-0 justify-end"><div className="flex items-center gap-1 rounded-2xl bg-soft p-1">
      <Link href="/inventory?mode=transfer" className={pill(false)}>{t("تحويل بين المخازن", "Transfer")}</Link>
      <Link href={view === "scan" ? "/scanner-count" : "/inventory?mode=count"} className={pill(true)}>{t("جرد", "Count")}</Link>
      <Link href="/inventory?mode=stock" className={pill(false)}>{t("الكميات", "Stock")}</Link>
    </div></div>)}

    {/* sub tabs */}
    {chrome && (<div className="mb-1.5 flex shrink-0 justify-end"><div className="flex items-center gap-1 rounded-2xl bg-soft p-1">
      <Link href="/scanner-count" className={sub(view === "scan")}>{t("جرد بالماسح الضوئي", "Scanner count")}</Link>
      <Link href="/inventory?mode=count" className={sub(view === "base")}>{t("جرد يدوي", "Manual count")}</Link>
    </div></div>)}

    {/* transfer / note / scan row */}
    <div className="mb-1.5 flex shrink-0 items-stretch gap-2" style={{ height: 38 }}>
      <select value={toWh} onChange={(e) => setToWh(e.target.value)} aria-label="to-warehouse" className="w-[210px] shrink-0 rounded-xl border border-line bg-field px-3 text-[12px] font-bold text-mute">
        <option value="">{t("النقل إلى مخزن...", "Move to warehouse...")}</option>
        {warehouses.filter((w) => w.id !== warehouseId).map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
      </select>
      <input value={note} onChange={(e) => setNote(e.target.value)} placeholder={t("ملاحظة (اختياري)", "Note (optional)")} className="w-[220px] shrink-0 rounded-xl border border-line bg-field px-3 text-[12px] font-bold outline-none placeholder:text-mute" />
      {view === "scan" ?
        <div className="flex min-w-0 flex-1 items-center gap-2 rounded-xl border border-accent/40 bg-field px-3">
          <input ref={inp} value={code} onChange={(e) => {
            const v = e.target.value; setCode(v);
            const hit = byBarcode.get(v.trim());
            if (hit) { if (auto.current) clearTimeout(auto.current); auto.current = setTimeout(() => doScan(v), 140); }
          }} onKeyDown={(e) => { if (e.key === "Enter") { if (auto.current) clearTimeout(auto.current); doScan(code); } }} placeholder={t("جاري للمسح — امسح ورا بعضه", "Ready to scan — keep scanning")} aria-label="scan" autoFocus dir="ltr"
            className="num min-w-0 flex-1 bg-transparent text-start text-[16px] font-black tracking-wide outline-none placeholder:text-[12px] placeholder:font-bold placeholder:tracking-normal" />
          <span style={{ color: P }}>{icBar}</span>
          <span className="num shrink-0 rounded-lg px-2 py-[2px] text-[11px] font-black" style={{ background: LAV2, color: P }} data-scan-counters>{t(`${num(scanned)} مسحة · ${num(counted.length)} صنف`, `${num(scanned)} scans · ${num(counted.length)} items`)}</span>
        </div> :
        <div className="flex min-w-0 flex-1 items-center gap-2 rounded-xl border border-line bg-field px-3">
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("ابحث أو امسح الباركود...", "Search or scan barcode...")} aria-label="search" className="min-w-0 flex-1 bg-transparent text-[12px] font-bold outline-none placeholder:text-mute" />
          <span style={{ color: P }}>{icBar}</span>
        </div>}
    </div>

    {/* hint row */}
    {view === "base" ?
      <div className="mb-1.5 flex shrink-0 flex-wrap items-center justify-between gap-2 px-1">
        <span className="text-[10.5px] font-bold text-mute">{t("جلسة واحدة — الرقم واحد في المستندين.", "One session — the same number in both documents.")}</span>
        <div className="flex flex-wrap items-center gap-2">
          {lastRow && <span className="flex items-center gap-1 rounded-lg border border-line bg-field px-2 py-[3px] text-[10.5px] font-bold text-mute">
            <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2.2"><circle cx="12" cy="12" r="8" /><path d="M12 8v4l3 2" /></svg>
            {t(`آخر مسحة: ${lastAt!.at} - ${lastRow.product_name}`, `Last scan: ${lastAt!.at} - ${lastRow.product_name}`)}
          </span>}
          <span className="flex items-center gap-1 text-[10.5px] font-black" style={{ color: P }}>{icBolt}{t("أي مسحة من «جرد الماسح الضوئي» بتتنزل هنا في صفها فورًا", "Any scan from the scanner count lands here instantly")}</span>
        </div>
      </div> :
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 px-1">
        <span className="text-[10.5px] font-bold text-mute">{t("مسحة غلط؟ اضغط على السطر — والسهم بيرجّعه", "Wrong scan? Tap the row — the arrow puts it back")}</span>
        <div className="flex flex-wrap items-center gap-2">
          <span className="flex items-center gap-1 rounded-lg border px-2 py-[3px] text-[10.5px] font-black" style={{ borderColor: "rgb(var(--warn) / 0.45)", background: "rgb(var(--warnbg))", color: YTX }}>
            <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2.2"><path d="M4 12h16M14 6l6 6-6 6" /></svg>
            {t("امسح ورا بعضه — مش متاح أكتر", "Scan in a row — not available")}
          </span>
          <span className="flex items-center gap-1 rounded-lg border px-2 py-[3px] text-[10.5px] font-black" style={{ borderColor: "rgb(var(--warn) / 0.45)", background: "rgb(var(--warnbg))", color: YTX }}>
            <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2.2"><path d="M12 8v5M12 16.5v.5" /><circle cx="12" cy="12" r="9" /></svg>
            {t("زيادة؟ بتتسجل والعدد مكتمل", "Over? It is recorded and the number completes")}
          </span>
          <span className="flex items-center gap-1 rounded-lg border border-accent/40 px-2 py-[3px] text-[10.5px] font-black" style={{ background: LAV, color: P }}>
            {icBolt}{t("وكل مسحة بتتحدث في «جرد يدوي» في نفس اللحظة", "Every scan updates the base count at once")}
          </span>
        </div>
      </div>}

    {view === "base" ? <div className="flex min-h-0 flex-1 flex-col">
      {/* KPI */}
      <div className="mb-2 grid shrink-0 grid-cols-4 gap-2">
        <KpiCard dark label={t("فرق القطع اللي اتعدت", "Pieces difference")} value={<span style={{ color: "#ff7a7a" }}>{diffPieces > 0 ? "+" : ""}{num(diffPieces)}</span>} icon={icList} tint="rgb(var(--accent))" />
        <KpiCard label={t("أصناف فيها فرق", "Items with diff")} value={num(withDiff.length)} icon={icWarn} tint={RED} />
        <KpiCard label={t("قطع لسه ما اتعدتش", "Pieces not counted yet")} value={num(gap)} icon={icClock} tint={ORG} />
        <KpiCard label={t("الممسوح", "Scanned")} value={num(scanned)} sub={t(`من ${num(totalSys)} قطعة في النظام`, `of ${num(totalSys)} pcs in system`)} icon={icCheck} tint={P} />
      </div>

      {/* table card */}
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-2xl border border-line bg-panel">
        <div className="flex shrink-0 items-center justify-between gap-2 px-3 py-1.5">
          <div className="flex items-center gap-2">
            <span className="grid h-6 w-6 place-items-center rounded-lg" style={{ background: LAV2, color: P }}>{icList}</span>
            <span className="text-[13px] font-black">{t("أصناف الجرد", "Count items")}</span>
          </div>
          <span className="text-[10.5px] font-bold text-mute">{t("نفس أرقام «جرد بالماسح الضوئي» — الممسوح هو اللي بيتحدث لحظة المسح هناك", "Same numbers as the scanner count — scanned updates the moment you scan there")}</span>
          <div className="flex items-center gap-1 rounded-xl bg-soft p-1">
            <button onClick={() => setTab("all")} className={cx("rounded-lg px-2.5 py-1 text-[11px] font-black", tab === "all" ? "bg-accent text-accentink" : "text-mute")}>{t(`${num(productCount)} صنف`, `${num(productCount)} products`)}</button>
            <button onClick={() => setTab("diff")} className={cx("rounded-lg px-2.5 py-1 text-[11px] font-black", tab === "diff" ? "bg-accent text-accentink" : "text-mute")}>{t(`أصناف فيها فرق ${num(withDiff.length)}`, `Diff ${num(withDiff.length)}`)}</button>
          </div>
        </div>
        <div ref={navRef} className="min-h-0 flex-1 overflow-auto">
          <table className="w-full text-[12px]" style={{ tableLayout: "fixed" }}>
            <colgroup><col /><col style={{ width: "58px" }} /><col style={{ width: "84px" }} /><col style={{ width: "150px" }} /><col style={{ width: "88px" }} /><col style={{ width: "62px" }} /><col style={{ width: "84px" }} /><col style={{ width: "74px" }} /><col style={{ width: "84px" }} /><col style={{ width: "62px" }} /><col style={{ width: "104px" }} /></colgroup>
            <thead className="sticky top-0 z-20" style={{ background: "rgb(var(--panel))" }}><tr className="border-b border-line text-[11px] font-black text-mute">
              <th className="px-3 py-1 text-start">{t("الصنف", "Item")}</th><th className="px-1 py-1 text-center">{t("المقاس", "Size")}</th><th className="px-1 py-1 text-center">{t("اللون", "Colour")}</th><th className="px-1 py-1 text-center">{t("الباركود", "Barcode")}</th><th className="px-1 py-1 text-center">{t("الكود", "Code")}</th><th className="px-1 py-1 text-center">{t("الكمية", "Qty")}</th><th className="px-1 py-1 text-center">{t("السعر", "Price")}</th><th className="px-1 py-1 text-center">{t("العدد", "Counted")}</th><th className="px-1 py-1 text-center">{t("آخر مسحة", "Last scan")}</th><th className="px-1 py-1 text-center">{t("الفرق", "Diff")}</th><th className="px-1 py-1 text-center">{t("الحالة", "State")}</th>
            </tr></thead>
            <tbody>
              {shown.map((r) => {
                const p = per.get(r.variant_id); const d = p ? p.q - n(r.on_hand) : null;
                const hot = d !== null && d > 0;
                return <tr key={r.variant_id} className={cx("border-b border-line/70", hot && "bg-hot")} style={hot ? { boxShadow: "inset 2px 0 0 rgb(var(--accent))" } : undefined}>
                  <td className="px-3 py-[2px]">
                    <div className="flex items-center gap-2">
                      <span className="grid h-[18px] w-[18px] shrink-0 place-items-center rounded-md" style={{ background: p ? (d === 0 ? GRN : YTX) : "rgb(var(--soft))", color: p ? "#fff" : "rgb(var(--mute))" }}>
                        {p && d === 0 ? icCheck : p ? icWarn : <span className="h-[2px] w-[8px] rounded bg-current" />}
                      </span>
                      <span className="min-w-0 flex-1 truncate text-[12px] font-black leading-tight">{r.product_name}
                        {r.brand_name && <span className="ms-1 text-[9.5px] font-bold text-mute" data-brand>{r.brand_name}</span>}
                      </span>
                    </div>
                  </td>
                  <td className="num px-1 py-[2px] text-center font-bold">{r.size_name ?? "—"}</td>
                  <td className="px-1 py-[2px] text-center text-[11.5px] font-bold text-mute">{colorName(r.color_name, lang) || "—"}</td>
                  <td className="num px-1 py-[2px] text-center text-[11px] text-mute">{r.barcode ?? "—"}</td>
                  <td className="num px-1 py-[2px] text-center text-[11px] font-bold text-ink">{r.product_code ?? "—"}</td>
                  <td className="num px-1 py-[2px] text-center font-black">{num(r.on_hand)}</td>
                  <td className="num px-1 py-[2px] text-center font-black">{num(price.get(r.variant_id) ?? 0)}</td>
                  <td className="px-1 py-[2px] text-center">
                    <input
                      value={draft[r.variant_id] ?? (p ? String(p.q) : "")}
                      onChange={(e) => setDraft({ ...draft, [r.variant_id]: e.target.value.replace(/[^0-9]/g, "").slice(0, 6) })}
                      onKeyDown={(e) => { if (e.key === "Enter") { commitQty(r.variant_id); (e.currentTarget as HTMLInputElement).blur(); } if (e.key === "Escape") { setDraft((d) => { const c = { ...d }; delete c[r.variant_id]; return c; }); (e.currentTarget as HTMLInputElement).blur(); } }}
                      onBlur={() => commitQty(r.variant_id)}
                      onClick={(e) => (e.currentTarget as HTMLInputElement).select()}
                      onFocus={(e) => e.currentTarget.select()}
                      inputMode="numeric" placeholder="0" aria-label="counted-qty" data-qty-input={r.variant_id}
                      className={cx("num h-[27px] w-[64px] rounded-lg border-2 text-center text-[12.5px] font-black outline-none placeholder:font-bold placeholder:text-mute/60", p ? "border-accent bg-lav text-accent" : "border-line bg-field text-ink hover:border-accent/60 focus:border-accent")}
                    />
                  </td>
                  <td className="num px-1 py-[2px] text-center text-[11px] font-bold text-mute">{p ? p.at : "—"}</td>
                  <td className={cx("num px-1 py-[2px] text-center font-black", d === null ? "text-mute" : d < 0 ? "text-bad" : d > 0 ? "text-ok" : "text-ok")}>{d === null ? "—" : num(d)}</td>
                  <td className="px-1 py-[2px] text-center" data-state-cell>{/* one chip per row: grey untouched, green match, orange shortage, amber surplus; a counted zero reads as a shortage */}{!p && <span className="shrink-0 rounded-md px-1.5 py-[1px] text-[9.5px] font-black" style={{ background: "rgb(var(--soft))", color: "rgb(var(--mute))" }}>{t("لسه ما اتعدّش", "not counted")}</span>}
                      {p && d === 0 && <span className="shrink-0 rounded-md px-1.5 py-[1px] text-[9.5px] font-black" style={{ background: "rgb(var(--okbg))", color: GRN }}>{t("مطابق", "match")}</span>}
                      {p && d !== null && d < 0 && <span className="shrink-0 rounded-md px-1.5 py-[1px] text-[9.5px] font-black" style={{ background: "rgb(var(--orgbg))", color: "rgb(var(--warntx))" }}>{t(`ناقص ${num(-d)}`, `short ${num(-d)}`)}</span>}
                      {p && d !== null && d > 0 && <span className="shrink-0 rounded-md px-1.5 py-[1px] text-[9.5px] font-black" style={{ background: YBG, color: YTX }}>{t(`زيادة ${num(d)}`, `over ${num(d)}`)}</span>}</td>
                </tr>;
              })}
              {shown.length === 0 && <tr><td colSpan={11} className="py-8 text-center text-[12px] font-bold text-mute">{t("مفيش أصناف", "No items")}</td></tr>}
            </tbody>
          </table>
        </div>
        {/* footer bar */}
        <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-t border-line px-3 py-1.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <button onClick={() => setOnlyGap((v) => !v)} className={cx("rounded-xl border px-2.5 py-[6px] text-[11px] font-black", onlyGap ? "border-accent/40 bg-lav text-accent" : "border-line bg-field text-ink")}>{t(`فاصل ${num(gap)} قطع`, `Gap ${num(gap)} pcs`)}</button>
            <button onClick={exportCsv} className="flex items-center gap-1 rounded-xl border border-line bg-field px-2.5 py-[6px] text-[11px] font-black"><svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><path d="M12 4v10m0 0 4-4m-4 4-4-4M5 18h14" /></svg>{t("تحميل Excel", "Download Excel")}</button>
            <label className="flex cursor-pointer items-center gap-1 rounded-xl border border-line bg-field px-2.5 py-[6px] text-[11px] font-black"><svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><path d="M12 16V6m0 0 4 4m-4-4-4 4M5 18h14" /></svg>{t("استرداد Excel", "Restore Excel")}
              <input type="file" accept=".csv,text/csv" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) importCsv(f); e.currentTarget.value = ""; }} /></label>
            <button onClick={saveCount} className="flex items-center gap-1 rounded-xl px-3 py-[6px] text-[11px] font-black text-white" style={{ background: GRN }}>{t("حفظ وتعديل المخزون", "Save and adjust stock")} <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round"><path d="M5 13l4 4L19 7" /></svg></button>
          </div>
          <div className="flex flex-wrap items-center gap-1.5 text-[10.5px] font-bold text-mute">
            {ses.prevAt && <span className="flex items-center gap-1"><svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></svg>{t(`آخر استرداد ${ses.prevAt}`, `Last restore ${ses.prevAt}`)}</span>}
            <span className="font-black" style={{ color: GRN }}>{t(
              `${num(counted.length)} صفوف اتعدت — ${num(counted.filter((r) => per.get(r.variant_id)!.q === n(r.on_hand)).length)} مطابق · ${num(counted.filter((r) => per.get(r.variant_id)!.q < n(r.on_hand)).length)} ناقص · ${num(counted.filter((r) => per.get(r.variant_id)!.q > n(r.on_hand)).length)} زيادة`,
              `${num(counted.length)} rows counted — ${num(counted.filter((r) => per.get(r.variant_id)!.q === n(r.on_hand)).length)} match · ${num(counted.filter((r) => per.get(r.variant_id)!.q < n(r.on_hand)).length)} short · ${num(counted.filter((r) => per.get(r.variant_id)!.q > n(r.on_hand)).length)} over`)}</span>
            <span>· {t(`${num(unknown)} كود غير معروف`, `${num(unknown)} unknown code`)}</span>
            <span>· {t("1 فاتح", "1 open")}</span>
            <span className="rounded-md px-1.5 py-[2px] font-black" style={{ background: YBG, color: YTX }}>{t("الحفظ بيعدّل المخزون فورًا", "Saving adjusts stock immediately")}</span>
          </div>
        </div>
      </div>
    </div> : <div className="flex min-h-0 flex-1 items-stretch gap-2">
      {/* right: scans list */}
      <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden rounded-2xl border border-line bg-panel">
        <div className="flex shrink-0 items-center justify-between gap-2 px-4 py-2">
          <div className="flex items-center gap-2">
            <span className="grid h-6 w-6 place-items-center rounded-lg" style={{ background: LAV2, color: P }}>{icScan}</span>
            <span className="shrink-0 whitespace-nowrap text-[16px] font-black">{t("الممسوح في الجلسة", "Scanned this session")}</span>
          </div>
          <span className="min-w-0 truncate whitespace-nowrap text-[13px] font-bold text-mute">{t("الأحدث فوق — كل باركود سطر لوحده، و«×» يمسح السطر وبيمشي العد على طول", "Newest first — one line per barcode, × removes the line")}</span>
          <div className="flex items-center gap-1 rounded-xl bg-soft p-1">
            <button onClick={() => setScanTab("scans")} className={cx("rounded-lg px-2.5 py-1 text-[13px] font-black", scanTab === "scans" ? "bg-accent text-accentink" : "text-mute")}>{t(`مسحة ${num(scanned)}`, `Scans ${num(scanned)}`)}</button>
            <button onClick={() => setScanTab("items")} className={cx("rounded-lg px-2.5 py-1 text-[13px] font-black", scanTab === "items" ? "bg-accent text-accentink" : "text-mute")}>{t(`أصناف ${num(counted.length)}`, `Items ${num(counted.length)}`)}</button>
          </div>
        </div>
        <div className="min-h-0 flex-1 overflow-auto">
          {scanTab === "scans" ? [...ses.scans].reverse().map((s, i) => {
            const r = rows.find((x) => x.variant_id === s.variant_id); if (!r) return null;
            const upto = ses.scans.slice(0, ses.scans.length - i).filter((x) => x.variant_id === s.variant_id).length;
            const sys = n(r.on_hand); const over = upto > sys; const even = upto === sys;
            // his ask: the same row height and text size as the POS search results (py-px, text-[11px])
            return <div key={ses.scans.length - i} data-scan-row className={cx("flex items-center gap-1.5 border-b border-line px-2 py-px text-[11px] leading-tight text-ink", over && "bg-overbg")}>
              <button onClick={() => save({ ...ses, scans: ses.scans.filter((_, k) => k !== ses.scans.length - 1 - i) })} aria-label="remove" className="grid h-[15px] w-[15px] shrink-0 place-items-center rounded" style={{ background: "rgb(var(--badbg))", color: RED }}>
                <svg viewBox="0 0 24 24" className="h-2.5 w-2.5" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round"><path d="M6 6l12 12M18 6 6 18" /></svg>
              </button>
              <span className="grid h-[13px] w-[13px] shrink-0 place-items-center rounded-sm" style={{ background: GRN, color: "#fff" }}>
                <svg viewBox="0 0 24 24" className="h-2.5 w-2.5" fill="none" stroke="currentColor" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round"><path d="M5 13l4 4L19 7" /></svg>
              </span>
              <span className="min-w-0 flex-1 truncate text-start font-black">{r.product_name}</span>
              <span className="num shrink-0 text-mute">{r.size_name ?? "—"}</span>
              <span className="shrink-0 text-mute">{colorName(r.color_name, lang) || "—"}</span>
              <span className="num shrink-0 font-bold" style={{ color: P }}>{r.barcode}</span>
              <span className="num shrink-0 text-mute">{r.product_code}</span>
              <span className="num shrink-0 font-bold">{num(price.get(r.variant_id) ?? 0)}</span>
              <span className="num shrink-0 rounded px-1 font-black" style={{ background: LAV, color: P }}>{num(upto)} <span className="font-bold text-mute">{t("من", "of")}</span> {num(sys)}</span>
              {over && <span className="shrink-0 rounded px-1 font-black" style={{ background: YBG, color: YTX }}>{t(`+${num(upto - sys)}`, `+${num(upto - sys)}`)}</span>}
              {even && !over && <span className="shrink-0 rounded px-1 font-black" style={{ background: LAV2, color: P }}>{t("مخز", "ok")}</span>}
              <span className="num w-[46px] shrink-0 text-center text-[10.5px] font-bold text-mute">{s.at}</span>
            </div>;
          }) : counted.map((r) => {
            const p = per.get(r.variant_id)!; const d = p.q - n(r.on_hand);
            return <div key={r.variant_id} className="flex items-center gap-2 border-b border-line/70 px-4 py-3">
              <div className="min-w-0 flex-1 text-start"><span className="truncate text-[15px] font-black">{r.product_name}</span></div>
              <span className="num shrink-0 rounded-md px-1.5 py-[2px] text-[13px] font-black" style={{ background: LAV, color: P }}>{num(p.q)} <span className="text-[11px] font-bold text-mute">{t("من", "of")}</span> {num(r.on_hand)}</span>
              <span className="num w-[72px] shrink-0 text-center text-[13px] font-bold text-mute">{p.at}</span>
              <span className={cx("num shrink-0 text-[13px] font-black", d < 0 ? "text-bad" : "text-ok")}>{d > 0 ? "+" : ""}{num(d)}</span>
            </div>;
          })}
          {scanned === 0 && <div className="grid h-full min-h-[16rem] place-content-center gap-2 py-10 text-center text-[16px] font-bold text-mute">{t("امسح أول باركود", "Scan the first barcode")}</div>}
        </div>
        <div className="flex shrink-0 items-center justify-between border-t border-line px-4 py-2 text-[13px] font-bold text-mute">
          <span>{t("اسحب لفوق تشوفهم كلهم", "Scroll up to see them all")}</span>
          <span className="flex items-center gap-1"><svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2.2"><circle cx="12" cy="12" r="8" /><path d="M12 8v4l3 2" /></svg>{t(`${num(ses.prevCount)} مسحة قبل كده${ses.prevAt ? ` من ${ses.prevAt}` : ""}`, `${num(ses.prevCount)} earlier scans`)}</span>
        </div>
      </div>

      {/* left column */}
      <div className="flex w-[380px] shrink-0 flex-col gap-2 overflow-y-auto pb-0.5 2xl:w-[430px]">
        <div className="rounded-2xl border border-line bg-panel p-3.5">
          <div className="mb-1 flex items-center justify-between">
            <span className="flex items-center gap-1 rounded-md px-1.5 py-[1px] text-[11.5px] font-black" style={{ background: YBG, color: YTX }}>{t(`فيه زيادة ${num(withDiff.filter((x) => x.d > 0).length)}`, `+${num(withDiff.filter((x) => x.d > 0).length)} over`)}</span>
            <span className="flex items-center gap-1 text-[15px] font-black">{t("العدد", "Count")} <span className="grid h-5 w-5 place-items-center rounded-md" style={{ background: LAV2, color: P }}>{icBolt}</span></span>
          </div>
          <div className="flex items-baseline justify-end gap-1"><span className="num text-[32px] font-black leading-none">{num(scanned)}</span><span className="text-[13px] font-bold text-mute">{t(`من ${num(totalSys)} قطعة في النظام`, `of ${num(totalSys)} pcs in system`)}</span></div>
          <div className="mt-2 grid grid-cols-2 gap-1.5">
            {[[t("فرق القطع", "Pieces diff"), num(gap)], [t("أصناف فيها فرق", "Items with diff"), num(withDiff.length)], [t("فرق القطع اللي اتعدت", "Pieces diff"), <span key="d" className="text-bad">{num(diffPieces)}</span>], [t(`أصناف اتعدت`, "Items counted"), <span key="c">{num(counted.length)} <span className="text-[10px] font-bold text-mute">{t(`من ${num(rows.length)}`, `of ${num(rows.length)}`)}</span></span>]].map(([k, v]: any, i) => <div key={i} className="rounded-lg border border-line px-2 py-[2px] text-end"><div className="text-[11px] font-bold text-mute">{k}</div><div className="num text-[16px] font-black leading-tight">{v}</div></div>)}
          </div>
          {withDiff.length > 0 && <div className="mt-1 text-end text-[11px] font-bold text-mute">{t(`الأصناف اللي فيها فرق: ${num(withDiff.length)}`, `Items with a difference: ${num(withDiff.length)}`)}</div>}
        </div>

        <div className="rounded-2xl border border-line bg-panel p-3.5">
          <div className="mb-1 flex items-center justify-between">
            <span className="text-[11.5px] font-bold text-mute">{t("أو الباركود مش مقروء", "or the barcode is unreadable")}</span>
            <span className="flex items-center gap-1 text-[15px] font-black">{t("ضيف صنف يدوي", "Add item manually")} <span className="grid h-5 w-5 place-items-center rounded-md" style={{ background: LAV2, color: P }}>+</span></span>
          </div>
          <div className="flex items-center gap-1.5">
            <button onClick={() => doScan(code)} className="rounded-xl px-3 py-1 text-[13px] font-black text-accentink" style={{ background: P }}>{t("ضيف للعد", "Add")}</button>
            <div className="flex min-w-0 flex-1 items-center gap-1 rounded-xl border border-line bg-field px-2 py-[3px]">
              <input value={code} onChange={(e) => setCode(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") doScan(code); }} placeholder={t("الباركود", "Barcode")} aria-label="manual-barcode" dir="ltr" className="num min-w-0 flex-1 bg-transparent text-[13px] font-bold outline-none" />
              <span className="text-mute">{icBar}</span>
            </div>
          </div>
          <select value="" onChange={(e) => {
            const v = e.target.value; if (!v) return;
            if (v.startsWith("x:")) {
              const id = Number(v.slice(2));
              const found = notListed.find((x) => x.variant_id === id);
              if (found) {
                setExtra((p) => (p.some((y) => y.variant_id === id) ? p : [...p, found]));
                setTimeout(() => { const el = document.querySelector(`[data-qty-input="${id}"]`) as HTMLInputElement | null; el?.focus(); el?.select(); }, 80);
              }
            } else { const r = rows.find((x) => String(x.variant_id) === v); if (r) doScan(String(r.barcode ?? "")); }
          }} aria-label="pick-item" className="mt-1 w-full rounded-xl border border-line bg-field px-2 py-1 text-[13px] font-bold text-mute">
            <option value="">{t("اختار الصنف من القائمة", "Pick the item from the list")}</option>
            {rows.length > 0 && <optgroup label={t("في قايمة المخزن", "In the stock list")}>
              {rows.map((r) => <option key={r.variant_id} value={r.variant_id}>{r.product_name} · {r.size_name ?? "—"} · {colorName(r.color_name, lang) || "—"}</option>)}
            </optgroup>}
            {notListed.length > 0 && <optgroup label={t("صنف مش في القايمة — ضيفه واكتب عدده", "Not in the list — add it and type the count")}>
              {notListed.slice(0, 300).map((r) => <option key={r.variant_id} value={"x:" + r.variant_id}>{r.product_name} · {r.size_name ?? "—"} · {colorName(r.color_name, lang) || "—"}</option>)}
            </optgroup>}
          </select>
        </div>

        <div className="rounded-2xl border border-line bg-panel p-3.5">
          <div className="mb-1 flex items-center justify-between">
            <span className="flex items-center gap-1 rounded-md px-1.5 py-[1px] text-[11.5px] font-black" style={{ background: LAV, color: P }}>{t(`${num(withDiff.length)} أصناف`, `${num(withDiff.length)} items`)}</span>
            <span className="flex items-center gap-1 text-[15px] font-black">{t("الفرق — الأصناف اللي فيها فرق", "Difference — items with a diff")} <span className="grid h-5 w-5 place-items-center rounded-md text-white" style={{ background: ORG }}>{icWarn}</span></span>
          </div>
          <div className="space-y-[1px]">
            {withDiff.slice(0, 3).map(({ r, q: qq, d }) => <div key={r.variant_id} className="flex items-center justify-between gap-2 rounded-lg px-1 py-px text-[11px] leading-tight">
              <span className={cx("num shrink-0 rounded-md px-1.5 py-[1px] text-[10px] font-black", d > 0 ? "" : "text-bad")} style={d > 0 ? { background: YBG, color: YTX } : { background: "rgb(var(--badbg))" }}>{d > 0 ? t(`زيادة ${num(d)}`, `+${num(d)}`) : num(d)}</span>
              <span className="num shrink-0 text-[13px] font-bold text-mute">{num(qq)} {t("من", "of")} {num(r.on_hand)}</span>
              <span className="truncate text-[11.5px] font-black">{r.product_name}</span>
            </div>)}
            {rows.filter((r) => !per.get(r.variant_id)).slice(0, 1).map((r) => <div key={r.variant_id} className="flex items-center justify-between gap-2 px-1 py-px text-[11px] leading-tight opacity-70">
              <span className="rounded-md bg-soft px-1.5 py-[1px] text-[10px] font-black text-mute">{t("لسه", "not yet")}</span>
              <span className="num text-[13px] font-bold text-mute">{num(r.on_hand)} {t("فقط", "only")}</span>
              <span className="truncate text-[11.5px] font-black">{r.product_name}</span>
            </div>)}
          </div>
        </div>

        <div className="flex items-center justify-between rounded-2xl px-3 py-1 text-white" style={{ background: "rgb(var(--accent))" }}>
          <span className="flex items-center gap-1.5 text-[13px] font-black"><span className="grid h-5 w-5 place-items-center rounded-md bg-field/15">{icList}</span>{t(`تحت الجرد`, "Below the count")}</span>
          <span className="text-[13px] font-black">{t(`${num(rows.length - counted.length)} أصناف لسه ما اتعدتش · ${num(rows.filter((r) => !per.get(r.variant_id)).reduce((a, r) => a + n(r.on_hand), 0))} قطع`, `${num(rows.length - counted.length)} items not counted · ${num(rows.filter((r) => !per.get(r.variant_id)).reduce((a, r) => a + n(r.on_hand), 0))} pcs`)}</span>
        </div>
      </div>
    </div>}
  </div>;
}
