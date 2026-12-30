"use client";
import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import JsBarcode from "jsbarcode";
import QRCode from "qrcode";
import { createPortal } from "react-dom";
import { useBranding } from "@/components/PrintBrand";
import { useRouter } from "next/navigation";
import { api, download } from "@/lib/api";
import { latinDigits } from "@/lib/format";
import { useApp } from "@/lib/ctx";
import { colorName } from "@/lib/colors";
import { Btn, Empty, Field, Input, useAsync } from "@/components/ui";

/* Barcode printing, laid out exactly like the owner's reference screen: the purple banner, five
   equal tabs, the item table with its filters and selection bar, three separate option blocks, the
   ticket preview with the print settings under it, and the action bar. Everything is real:
   quantities come from the print settings, the log is written after every print run, the designs
   are different arrangements of the same label, and the QR code is a real one from a library. */

type V = { variant_id: number; sku: string; barcode: string | null; size_name: string | null; color_name: string | null; retail_price: string; on_hand?: number };
type P = { product_id: number; code?: string; name: string; brand_name: string; category_name?: string | null; variants: V[] };
type Tpl = { id: string; name: string; layout: string; w: string; h: string; fs: string; align: string; shop: boolean; tagline?: string; name_on: boolean; brand: boolean; variant: boolean; price: boolean; digits: boolean; code: boolean; currency: string; qr?: boolean };
type Row = { p: P; v: V };
type Sup = { id: number; name: string };

const PRESETS: [string, string, string][] = [["40×25", "40", "25"], ["50×30", "50", "30"], ["40×30", "40", "30"], ["38×25", "38", "25"], ["58×40", "58", "40"], ["60×40", "60", "40"], ["70×40", "70", "40"], ["100×50", "100", "50"]];
const mm = (v: string, d: number) => { const x = parseFloat(latinDigits(v)); return Number.isFinite(x) && x > 5 ? x : d; };
const K_TPL = "mahal-barcode-tpl", K_OPT = "mahal-barcode-opts";

/* The purple of this section. The rest of the app keeps its own accent; this screen is purple. */
const PU = "rgb(var(--accent))", PU_D = "rgb(var(--accent))", PU_SOFT = "rgb(var(--panel2))", PU_LINE = "rgb(var(--mute))", PU_INK = "rgb(var(--accent))";

const SHOP: Tpl = { id: "shop", name: "تصميم افتراضي", layout: "shop", w: "40", h: "25", fs: "8", align: "center", shop: true, name_on: true, brand: false, variant: true, price: true, digits: true, code: false, currency: "", qr: false };

const SAMPLE: Row = {
  p: { product_id: 0, code: "TS-100", name: "تيشيرت قطن رجالي", brand_name: "Otto", variants: [] },
  v: { variant_id: 0, sku: "TS-100-L-BLK", barcode: "1002456789012", size_name: "L", color_name: "اسود", retail_price: "599" },
};

const IC: Record<string, ReactNode> = {
  barcode: <><path d="M4 5v14M8 5v14M11 5v10M14 5v14M17 5v14M20 5v10" /></>,
  box: <><path d="M12 3l8 4v10l-8 4-8-4V7z" /><path d="M4 7l8 4 8-4M12 11v10" /></>,
  printer: <><path d="M7 9V4h10v5" /><rect x="4" y="9" width="16" height="7" rx="2" /><path d="M7 16h10v4H7z" /></>,
  palette: <><circle cx="12" cy="12" r="9" /><circle cx="9.5" cy="9.5" r="1" /><circle cx="14.5" cy="9.5" r="1" /><circle cx="9.5" cy="14.5" r="1" /></>,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7.5v5l3 1.8" /></>,
  eye: <><path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z" /><circle cx="12" cy="12" r="2.6" /></>,
  cart: <><circle cx="9.5" cy="19.5" r="1.4" /><circle cx="18" cy="19.5" r="1.4" /><path d="M2.5 3.5h2.7l2.6 11h10.4L21 7H6" /></>,
  funnel: <><path d="M3 4.5h18l-7 8v7l-4 2v-9z" /></>,
  search: <><circle cx="11" cy="11" r="7" /><path d="M20 20l-4.4-4.4" /></>,
  gear: <><circle cx="12" cy="12" r="3" /><path d="M12 2.5v3M12 18.5v3M4.4 4.4l2.1 2.1M17.5 17.5l2.1 2.1M2.5 12h3M18.5 12h3M4.4 19.6l2.1-2.1M17.5 6.5l2.1-2.1" /></>,
  plus: <><path d="M12 5.5v13M5.5 12h13" /></>,
  x: <><path d="M6.5 6.5l11 11M17.5 6.5l-11 11" /></>,
  warn: <><path d="M12 3.5l9 15.5H3z" /><path d="M12 9.5v4.5M12 17v.01" /></>,
  check: <><path d="M20 6.5L9.5 17 4 11.5" /></>,
  excel: <><rect x="3.5" y="4" width="17" height="16" rx="2" /><path d="M9.5 9.5l5 5M14.5 9.5l-5 5" /></>,
  report: <><rect x="4.5" y="3" width="15" height="18" rx="2" /><path d="M8 8h8M8 12h8M8 16h4.5" /></>,
  save: <><path d="M4.5 4h10l5 5v11h-15z" /><path d="M8.5 4v5.5h6.5" /></>,
  users: <><circle cx="9" cy="8.5" r="3" /><path d="M3.5 20c0-3.2 2.5-5.8 5.5-5.8s5.5 2.6 5.5 5.8" /><circle cx="17" cy="9.5" r="2.3" /><path d="M15.5 20c0-2.4 1.3-4.3 3.5-4.3" /></>,
  tag: <><path d="M3 12l9-9h9v9l-9 9z" /><circle cx="15.8" cy="8.2" r="1.2" /></>,
  pencil: <><path d="M4 20h4L20.5 7.5l-4-4L4 16z" /></>,
};
function Ic({ n, className }: { n: string; className?: string }) {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} strokeLinecap="round" strokeLinejoin="round" className={className ?? "h-4 w-4"} aria-hidden>{IC[n]}</svg>;
}

function Bars({ value, h }: { value: string; h: string }) {
  const ref = useRef<SVGSVGElement>(null);
  useEffect(() => {
    if (!ref.current || !value) return;
    const fmt = /^\d{13}$/.test(value) ? "EAN13" : "CODE128";
    try { JsBarcode(ref.current, value, { format: fmt, displayValue: false, margin: 0, height: 60, width: 2 }); }
    catch { try { JsBarcode(ref.current, value, { format: "CODE128", displayValue: false, margin: 0, height: 60, width: 2 }); } catch {} }
    ref.current.setAttribute("preserveAspectRatio", "none"); ref.current.removeAttribute("width"); ref.current.removeAttribute("height");
  }, [value]);
  return <svg ref={ref} style={{ width: "100%", height: h, display: "block" }} />;
}

/* A real QR code, drawn by the library into a data URL, printed with the label. */
function Qr({ value, size }: { value: string; size: string }) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    let live = true;
    if (!value) { setUrl(""); return; }
    QRCode.toDataURL(value, { margin: 0, width: 320, errorCorrectionLevel: "M" })
      .then((u) => { if (live) setUrl(u); }).catch(() => {});
    return () => { live = false; };
  }, [value]);
  if (!url) return null;
  return <img src={url} alt="" style={{ width: size, height: size, display: "block" }} />;
}

/* One label. `layout` changes the arrangement, never just the colours. */
function Label({ p, v, t, shop, tagline, serial, expiry }: { p: P; v: V; t: Tpl; shop: string; tagline?: string; serial?: string; expiry?: string }) {
  const W = mm(t.w, 40), H = mm(t.h, 25);
  const fs = Math.max(4, Math.min(parseFloat(latinDigits(t.fs)) || 8, H * 0.42));
  const bc = v.barcode ?? "";
  const varTxt = [v.size_name, v.color_name ? colorName(v.color_name, "ar") : ""].filter(Boolean).join(" · ");
  const price = Number(v.retail_price || 0).toLocaleString("en-US", { maximumFractionDigits: 2 });
  // the currency is a Latin code or nothing at all — an Arabic currency word must never reach a label
  const cur = t.currency && !/[؀-ۿ]/.test(t.currency) ? t.currency : "";
  const head = t.shop ? (shop || "") : "";
  const nm = t.name_on ? p.name : "";
  const FONT = '"Segoe UI","Noto Naskh Arabic","Tahoma",Arial,sans-serif';
  const box: CSSProperties = { width: `${W}mm`, height: `${H}mm`, boxSizing: "border-box", position: "relative", overflow: "hidden", background: "#fff", color: "#000", fontFamily: FONT, fontWeight: 600, lineHeight: 1.15, fontSize: `${fs}pt`, textAlign: t.align === "center" ? "center" : "start", padding: `${Math.max(0.7, H * 0.035)}mm ${Math.max(1, W * 0.03)}mm`, display: "flex", flexDirection: "column" };
  const Head = head ? <div dir="auto" style={{ fontSize: "0.72em", fontWeight: 800, letterSpacing: "0.14em", textTransform: "uppercase" }}>{head}</div> : null;
  const Name = nm ? <div dir="auto" style={{ fontSize: "1.05em", fontWeight: 800, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{t.brand && p.brand_name ? <span style={{ fontWeight: 600 }}>{p.brand_name} </span> : null}{nm}</div> : null;
  const Var = t.variant && varTxt ? <div dir="auto" style={{ fontSize: "0.82em", fontWeight: 500 }}>{varTxt}</div> : null;
  const Digits = t.digits && bc ? <div dir="ltr" style={{ fontSize: "0.72em", letterSpacing: "0.16em", textAlign: "center", fontWeight: 600, lineHeight: 1.1 }}>{bc}</div> : null;
  const Code = t.code ? <span style={{ fontSize: "0.7em", letterSpacing: "0.06em", fontWeight: 600 }} dir="ltr">{p.code || v.sku}</span> : null;
  const Price = (s: number) => <span dir="ltr" style={{ fontSize: `${s}em`, fontWeight: 900, letterSpacing: "-0.01em", whiteSpace: "nowrap" }}>{price}{cur ? <span style={{ fontSize: "0.6em", fontWeight: 700, marginInlineStart: "0.6mm" }}>{cur}</span> : null}</span>;
  const Bc = (h: string) => (t.digits || bc) && bc ? <div style={{ flex: "1 1 auto", minHeight: 0, display: "flex", flexDirection: "column", justifyContent: "center" }}><div style={{ padding: "0 2%" }}><Bars value={bc} h={h} /></div>{Digits}</div> : null;
  const corner = (serial || expiry) ? <div dir="auto" style={{ position: "absolute", top: "0.3mm", insetInlineStart: "0.6mm", fontSize: "0.55em", fontWeight: 700, lineHeight: 1.1 }}>{serial || ""}{serial && expiry ? " · " : ""}{expiry ? `صلاحية ${expiry}` : ""}</div> : null;
  const dash = <div style={{ borderTop: "0.25mm dashed #9a9a9a", margin: "0.35mm 0" }} />;

  let body: ReactNode = null;
  if (t.layout === "shop" || t.layout === "classic") {
    /* The owner's design, element for element: the cart and the shop name, a dashed rule, the item
       name, the barcode (with the QR beside it when it is switched on), the digits, a dashed rule,
       the price chip with the currency, then the colour and the size. Nothing here may shrink away:
       the barcode takes whatever height is left. */
    const qr = !!t.qr && !!bc;
    const keep: CSSProperties = { flex: "0 0 auto" };
    body = <>
      <div style={{ ...keep, display: "flex", alignItems: "center", justifyContent: "center", gap: "0.8mm" }}>
        <div style={{ textAlign: "center", lineHeight: 1.02 }}>
          <div style={{ fontSize: "0.92em", fontWeight: 900, letterSpacing: "0.01em" }}>{head || "MAHAL STORE"}</div>
          {tagline ? <div style={{ fontSize: "0.5em", fontWeight: 700, letterSpacing: "0.03em", color: "#3d3d3d" }}>{tagline}</div> : null}
        </div>
        <svg viewBox="0 0 24 24" fill="none" stroke="#111" strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round" style={{ width: "3.4mm", height: "3.4mm", flex: "0 0 auto" }} aria-hidden>
          <circle cx="9.5" cy="19.5" r="1.4" /><circle cx="18" cy="19.5" r="1.4" /><path d="M2.5 3.5h2.7l2.6 11h10.4L21 7H6" />
        </svg>
      </div>
      {dash}
      {nm ? <div style={{ ...keep, fontSize: "0.95em", fontWeight: 900, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }} dir="auto">{t.brand && p.brand_name ? <span style={{ fontWeight: 600 }}>{p.brand_name} </span> : null}{nm}</div> : null}
      <div style={{ flex: "0 1 auto", height: "6.4mm", minHeight: "3mm", overflow: "hidden", display: "flex", alignItems: "center", justifyContent: "center", gap: "0.8mm" }}>
        {qr ? <div style={{ flex: "0 0 auto" }}><Qr value={bc} size="6.4mm" /></div> : null}
        <div style={{ flex: "1 1 auto", minWidth: 0 }}>{bc ? <Bars value={bc} h="6.4mm" /> : null}</div>
      </div>
      {t.digits && bc ? <div style={{ ...keep, fontSize: "0.58em", letterSpacing: "0.14em", fontWeight: 700, lineHeight: 1.1 }} dir="ltr">{bc}</div> : null}
      {dash}
      {t.price ? <div style={{ ...keep, display: "flex", alignItems: "center", justifyContent: "space-between", gap: "1mm" }}>
        <span dir="auto" style={{ fontSize: "0.8em", fontWeight: 800 }}>{cur}</span>
        <span dir="ltr" style={{ background: PU, color: "#fff", borderRadius: "1mm", padding: "0.3mm 1.6mm", fontSize: "1.18em", fontWeight: 900, letterSpacing: "-0.01em", whiteSpace: "nowrap" }}>{price}</span>
      </div> : null}
      {t.variant ? <div style={{ ...keep, display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: "1mm", fontSize: "0.62em", fontWeight: 700 }}>
        <span dir="auto">{v.color_name ? `اللون: ${colorName(v.color_name, "ar")}` : ""}</span>
        <span dir="auto">{v.size_name ? `المقاس: ${v.size_name}` : ""}</span>
      </div> : null}
    </>;
  } else if (t.layout === "price") {
    body = <>
      <div>{Name}{Var}</div>
      {Bc("6mm")}
      <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: "1mm", borderTop: "0.2mm solid #000", paddingTop: "0.3mm" }}>
        {Code}<span>{Price(2.1)}</span>
      </div>
    </>;
  } else if (t.layout === "barcode") {
    body = <>
      {Bc("7mm")}
      <div style={{ borderTop: "0.2mm solid #000", paddingTop: "0.3mm", marginTop: "0.3mm" }}>{Name}</div>
      <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: "1mm" }}>{Var}{Price(1.25)}</div>
    </>;
  } else if (t.layout === "two") {
    body = <>
      <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: "1mm" }}>{Name}{Price(1.3)}</div>
      <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: "1mm", fontSize: "0.82em", fontWeight: 500 }}>{Var}{Code}</div>
      {Bc("5mm")}
    </>;
  } else {
    body = <>
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: "0.2mm" }}>{Head}{Name}{Var}</div>
      {Bc("5mm")}
      <div style={{ display: "flex", justifyContent: "center", borderTop: "0.2mm solid #000", paddingTop: "0.2mm" }}>{Price(1.35)}</div>
    </>;
  }
  return <div data-label className="label-box" style={box}>{corner}{body}</div>;
}

export default function BarcodesPage() {
  const { t, company, toast, err, can } = useApp();
  const router = useRouter();
  const [mounted, setMounted] = useState(false); useEffect(() => setMounted(true), []);
  const [tab, setTab] = useState<"pick" | "manage" | "print" | "templates" | "log">("pick");
  const cat = useAsync<P[]>(() => api("products/overview", { query: { limit: 2000 } }), []);
  const tplsQ = useAsync<Tpl[]>(() => api("labels/templates"), []);
  const logQ = useAsync<any>(() => api("labels/print-log"), []);
  const supQ = useAsync<Sup[]>(() => api("labels/suppliers"), []);
  const [tpls, setTpls] = useState<Tpl[]>([]);
  useEffect(() => { if (tplsQ.data?.length) setTpls(tplsQ.data); }, [tplsQ.data]);
  /* The reference design is always in the list, even on a database that saved its designs before it existed. */
  const list = useMemo<Tpl[]>(() => (tpls.some((x) => x.layout === "shop") ? tpls : [SHOP, ...tpls]), [tpls]);
  const [tplId, setTplId] = useState("shop");
  useEffect(() => { try { const v = localStorage.getItem(K_TPL); if (v) setTplId(v); } catch {} }, []);
  const tpl = list.find((x) => x.id === tplId) ?? list[0] ?? SHOP;
  const [opt, setOpt] = useState({ copies: "1", mode: "roll" as "roll" | "sheet", gap: "2", serial: false, expiry: false, expiryDate: "", printer: "Zebra GT800" });
  useEffect(() => { try { const v = localStorage.getItem(K_OPT); if (v) setOpt((o) => ({ ...o, ...JSON.parse(v) })); } catch {} }, []);
  const setO = (p: Partial<typeof opt>) => setOpt((o) => { const n = { ...o, ...p }; try { localStorage.setItem(K_OPT, JSON.stringify(n)); } catch {} return n; });
  const [f, setF] = useState({ q: "", cat: "", brand: "", sup: "", view: "all", sort: "name", multi: true, byStock: false });
  const [adv, setAdv] = useState(true);
  const [sel, setSel] = useState<Record<number, boolean>>({});
  const [qty, setQty] = useState<Record<number, string>>({});
  const [supSet, setSupSet] = useState<number[] | null>(null);

  /* The supplier filter only keeps the items that supplier really supplied. */
  useEffect(() => {
    const id = parseInt(f.sup, 10);
    if (!id) { setSupSet(null); return; }
    let live = true;
    api<{ variant_ids: number[] }>("labels/supplier-variants", { query: { supplier_id: id } })
      .then((r) => { if (live) setSupSet(r?.variant_ids ?? []); })
      .catch(() => { if (live) setSupSet([]); });
    return () => { live = false; };
  }, [f.sup]);

  const rows = useMemo(() => {
    const out: Row[] = [];
    for (const p of cat.data ?? []) for (const v of p.variants) out.push({ p, v });
    return out;
  }, [cat.data]);
  const cats = useMemo(() => Array.from(new Set(rows.map((r) => r.p.category_name).filter(Boolean))) as string[], [rows]);
  const brands = useMemo(() => Array.from(new Set(rows.map((r) => r.p.brand_name).filter(Boolean))), [rows]);
  const shown = useMemo(() => {
    const q = f.q.trim().toLowerCase();
    let out = rows.filter((r) => (!f.cat || r.p.category_name === f.cat) && (!f.brand || r.p.brand_name === f.brand));
    if (supSet) out = out.filter((r) => supSet.includes(r.v.variant_id));
    if (f.view === "with") out = out.filter((r) => !!r.v.barcode);
    if (f.view === "without") out = out.filter((r) => !r.v.barcode);
    if (q) out = out.filter((r) => [r.p.name, r.p.brand_name, r.p.code ?? "", r.v.sku, r.v.barcode ?? "", r.v.size_name ?? "", r.v.color_name ?? ""].join(" ").toLowerCase().includes(q));
    const key = { name: (r: Row) => r.p.name, code: (r: Row) => r.v.sku, price: (r: Row) => Number(r.v.retail_price), stock: (r: Row) => Number(r.v.on_hand ?? 0) }[f.sort] as (r: Row) => any;
    out = [...out].sort((a, b) => (key(a) > key(b) ? 1 : key(a) < key(b) ? -1 : 0));
    return out.slice(0, 400);
  }, [rows, f, supSet]);
  const picked = useMemo(() => rows.filter((r) => sel[r.v.variant_id]), [rows, sel]);
  const copiesOf = (v: V) => { const x = parseInt(latinDigits(qty[v.variant_id] ?? ""), 10); return Number.isFinite(x) && x > 0 ? x : (sel[v.variant_id] ? 1 : 0); };
  const total = picked.reduce((a, r) => a + copiesOf(r.v) * (parseInt(latinDigits(opt.copies), 10) || 1), 0);
  const printedSet = useMemo(() => new Set<number>((logQ.data?.printed_variant_ids ?? []) as number[]), [logQ.data]);
  const [printSet, setPrintSet] = useState<Row[] | null>(null);

  function toggle(v: V, on?: boolean) {
    setSel((s) => { const nx = { ...s }; const want = on ?? !s[v.variant_id]; if (want) nx[v.variant_id] = true; else delete nx[v.variant_id]; return nx; });
  }
  function setCopies(v: V, val: string) {
    const clean = latinDigits(val).replace(/[^0-9]/g, "");
    setQty((q) => ({ ...q, [v.variant_id]: clean }));
    if (clean && parseInt(clean, 10) > 0) toggle(v, true);
  }
  function addPicked() {
    if (!shown.length) return;
    setSel((s) => ({ ...s, ...Object.fromEntries(shown.map((r) => [r.v.variant_id, true])) }));
    toast(t("الأصناف اتضافت لقائمة الطباعة", "Items added to the print list"));
  }
  const allShown = shown.length > 0 && shown.every((r) => sel[r.v.variant_id]);

  const saveTimer = useRef<any>(null);
  function saveTpls(next: Tpl[], now = false) {
    setTpls(next);
    if (!can("products.update")) { toast(t("التعديل محتاج صلاحية المنتجات", "Editing needs the products permission"), "bad"); return; }
    if (saveTimer.current) clearTimeout(saveTimer.current);
    const send = async () => { try { await api("labels/templates", { method: "PUT", body: { templates: next } }); } catch (e) { err(e); } };
    if (now) send(); else saveTimer.current = setTimeout(send, 600);
  }
  function pickTpl(id: string) { setTplId(id); try { localStorage.setItem(K_TPL, id); } catch {} }
  function editTpl(patch: Partial<Tpl>) { saveTpls(list.map((x) => (x.id === tpl.id ? { ...x, ...patch } : x))); }
  function dupTpl() {
    const id = "t" + Date.now().toString(36);
    const copy: Tpl = { ...tpl, id, name: t("نسخة من ", "Copy of ") + tpl.name };
    saveTpls([...list, copy], true); pickTpl(id);
    toast(t("اتعملت نسخة، عدّلها واحفظها", "Copied. Change it and save"));
  }
  function newTpl() {
    const id = "t" + Date.now().toString(36);
    const fresh: Tpl = { ...SHOP, id, name: t("تصميم جديد", "New design") };
    saveTpls([...list, fresh], true); pickTpl(id);
    toast(t("اتعمل تصميم جديد، عدّله واحفظه", "New design added. Change it and save"));
  }
  function delTpl(id: string) {
    if (list.length < 2) { toast(t("لازم يفضل قالب واحد على الأقل", "At least one design must stay"), "bad"); return; }
    const next = list.filter((x) => x.id !== id);
    saveTpls(next, true); if (tplId === id) pickTpl(next[0].id);
  }

  // اسم المعرض اللي في الإعدادات (display_name) — نفس اللي بيطبع على الفاتورة والعقد
  const shop = (company as any)?.display_name || company?.name || "";
  const brand = useBranding();          // اسم المعرض ووصفه من نفس إعدادات الهوية
  const shopTagline = brand.tagline || "";
  const sample: Row = picked[0] ?? shown[0] ?? SAMPLE;
  const printRows = printSet ?? picked;
  const labels = useMemo(() => {
    const perTpl = parseInt(latinDigits(opt.copies), 10) || 1;
    const out: { r: Row; n: number }[] = [];
    const used = new Set<number>();
    for (const r of printRows) {
      if (!f.multi) { if (used.has(r.p.product_id)) continue; used.add(r.p.product_id); }
      const n = f.byStock ? Math.max(1, Math.floor(Number(r.v.on_hand ?? 0))) : copiesOf(r.v);
      for (let i = 0; i < n * perTpl; i++) out.push({ r, n: out.length + 1 });
    }
    return out;
  }, [printRows, opt.copies, f.multi, f.byStock, qty, sel]);   // eslint-disable-line react-hooks/exhaustive-deps

  async function doPrint(pick?: Row[]) {
    const base = pick ?? picked;
    if (!base.length) { toast(t("اختار صنف الأول", "Pick an item first"), "bad"); return; }
    setPrintSet(pick ?? null);
    const perTpl = parseInt(latinDigits(opt.copies), 10) || 1;
    try {
      await api("labels/print-log", { method: "POST", body: { template: tpl?.name ?? "", items: base.map((r) => ({ variant_id: r.v.variant_id, sku: r.v.sku, label: r.p.name, count: perTpl })) } });
      logQ.reload();
    } catch (e) { /* the label still prints; the log catches up on the next run */ }
    setTimeout(() => window.print(), 450);
  }

  async function generateMissing(ids?: number[]) {
    const ids2 = ids ?? rows.filter((r) => !r.v.barcode).map((r) => r.v.variant_id);
    if (!ids2.length) { toast(t("كل الأصناف عندها باركود", "Every item has a barcode")); return; }
    try { const r = await api<any>("labels/assign-barcodes", { method: "POST", body: { variant_ids: ids2 } }); cat.reload(); toast(t("اتولّد باركود لـ " + (r?.updated?.length ?? ids2.length) + " صنف", `Generated ${r?.updated?.length ?? ids2.length} barcodes`)); } catch (e) { err(e); }
  }

  /* "طباعة باركود المرفوض": the items that have no barcode yet. It gives them their barcode and
     sends them straight to the printer, so a refused label is not left behind. */
  async function printRejected() {
    const noBc = rows.filter((r) => !r.v.barcode);
    setF({ ...f, view: "without" });
    if (!noBc.length) { toast(t("مفيش أصناف مرفوضة، كلها عندها باركود", "Nothing rejected: every item has a barcode")); return; }
    await generateMissing(noBc.map((r) => r.v.variant_id));
    await doPrint(noBc);
  }

  const W = mm(tpl.w, 40), H = mm(tpl.h, 25), gap = Math.max(0, parseFloat(latinDigits(opt.gap)) || 0);
  /* the preview is the real label, scaled up to fill the column so it reads like the reference */
  const k = Math.max(1, Math.min(2.4, 232 / (W * 3.7795)));
  const tabs: [typeof tab, string, string, string][] = [
    ["manage", "إدارة الباركود", "Barcode manager", "barcode"],
    ["pick", "اختيار الأصناف", "Items", "box"],
    ["print", "إعدادات الطباعة", "Print settings", "printer"],
    ["templates", "قوالب التصميم", "Designs", "palette"],
    ["log", "سجل الطباعة", "Print log", "clock"],
  ];
  const softBtn = "flex items-center justify-center gap-1.5 rounded-xl border px-2 py-1.5 text-[11.5px] font-bold transition";
  const soft: CSSProperties = { background: PU_SOFT, borderColor: PU_LINE, color: PU_INK };
  const pickSel = "h-7 w-full rounded-lg border bg-white px-2 text-[11.5px] font-bold outline-none";
  const blockHead = "flex items-center gap-1.5 rounded-t-xl px-2.5 py-1.5 text-[12px] font-extrabold text-white";

  return (
    <div className="space-y-1 px-2 pt-1 pb-0" dir="rtl">
      <style dangerouslySetInnerHTML={{ __html: `@page{size:${opt.mode === "roll" ? `${W}mm ${H}mm` : "A4"};margin:${opt.mode === "roll" ? "0" : "8mm"}}
@media print{body>*:not(.print-root){display:none !important}html,body{background:#fff !important;height:auto !important;overflow:visible !important}.print-root{display:${opt.mode === "roll" ? "block" : "flex"} !important;position:static !important;left:auto !important;margin:0;padding:0}
.print-root .label-box{break-inside:avoid}${opt.mode === "roll" ? ".print-root .label-box{break-after:page;page-break-after:always}" : ""}}` }} />

      {/* banner */}
      <div data-bc-banner className="relative overflow-hidden rounded-2xl px-4 py-0.5 text-white" style={{ background: "linear-gradient(100deg,rgb(var(--accent)) 0%,rgb(var(--accent)) 42%,rgb(var(--accent)) 100%)", boxShadow: "0 8px 18px -12px rgba(60,40,160,.7)" }}>
        <div className="relative z-10 flex items-center justify-between gap-3">
          <div className="text-right">
            <div className="text-[16px] font-black leading-tight">{t("طباعة الباركود", "Barcode printing")}</div>
            <div className="text-[11px] font-semibold leading-tight text-white/85">{t("إدارة متكاملة لإنشاء وطباعة الباركود لجميع الأصناف", "Create and print barcodes for every item")}</div>
          </div>
          <div className="flex items-center gap-1.5 text-white/90">
            <span data-bc-chip-list className="whitespace-nowrap rounded-lg border border-white/35 bg-white/10 px-2 py-1 text-[10.5px] font-extrabold">{t(`قائمة الطباعة: ${total} ملصق`, `Print list: ${total} labels`)}</span>
            <span data-bc-chip-tpl className="whitespace-nowrap rounded-lg border border-white/35 bg-white/10 px-2 py-1 text-[10.5px] font-extrabold">{({ shop: "كلاسيك", classic: "كلاسيك", price: "سعر كبير", barcode: "باركود أول", two: "سطرين", stack: "مركّز" } as Record<string, string>)[tpl.layout] ?? tpl.layout}</span>
          </div>
        </div>
      </div>

      {/* five equal tabs */}
      <div className="grid grid-cols-5 gap-2">
        {tabs.map(([k, ar, en, ic]) => (
          <button key={k} data-bc-tab={k} onClick={() => setTab(k)}
            className="flex items-center justify-center gap-1.5 rounded-xl border px-1 py-1 text-[12px] font-extrabold transition"
            style={tab === k ? { background: PU, borderColor: PU, color: "#fff", boxShadow: "0 6px 14px -8px rgba(70,50,190,.9)" } : { background: "#fff", borderColor: "rgb(var(--mute))", color: PU_INK }}>
            <Ic n={ic} className="h-4 w-4" />{t(ar, en)}
          </button>
        ))}
      </div>

      <div className="grid gap-2 lg:grid-cols-[1fr_17.5rem]">
        <div className="space-y-2">
          {(tab === "pick" || tab === "manage") && <>
            {/* filters */}
            <div className="rounded-2xl border border-line bg-panel p-2">
              <div className="flex flex-wrap items-end gap-1.5">
                <button data-bc-advanced onClick={() => setAdv(!adv)} className="flex h-9 items-center gap-1.5 rounded-xl px-3 text-[12px] font-extrabold text-white" style={{ background: PU }}>
                  <Ic n="funnel" className="h-4 w-4" />{t("بحث متقدم", "Advanced search")}
                </button>
                <div className="w-[7.6rem]">
                  <div className="mb-0.5 text-[10.5px] font-bold text-mute">{t("القسم", "Category")}</div>
                  <select data-bc-cat value={f.cat} onChange={(e) => setF({ ...f, cat: e.target.value })} className={pickSel} style={{ borderColor: PU_LINE, color: PU_INK }}>
                    <option value="">{t("كل الأقسام", "All categories")}</option>{cats.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                </div>
                <div className="w-[7.6rem]">
                  <div className="mb-0.5 text-[10.5px] font-bold text-mute">{t("المورد", "Supplier")}</div>
                  <select data-bc-sup value={f.sup} onChange={(e) => setF({ ...f, sup: e.target.value })} className={pickSel} style={{ borderColor: PU_LINE, color: PU_INK }}>
                    <option value="">{t("كل الموردين", "All suppliers")}</option>{(supQ.data ?? []).map((s) => <option key={s.id} value={String(s.id)}>{s.name}</option>)}
                  </select>
                </div>
                <div className="w-[7.6rem]">
                  <div className="mb-0.5 text-[10.5px] font-bold text-mute">{t("الفرود", "Brand")}</div>
                  <select data-bc-brand value={f.brand} onChange={(e) => setF({ ...f, brand: e.target.value })} className={pickSel} style={{ borderColor: PU_LINE, color: PU_INK }}>
                    <option value="">{t("كل الماركات", "All brands")}</option>{brands.map((b) => <option key={b} value={b}>{b}</option>)}
                  </select>
                </div>
                <div className="relative min-w-[10rem] flex-1">
                  <Input data-bc-search placeholder={t("ابحث باسم الصنف أو الكود ...", "Search name or code ...")} value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} className="!h-9 !rounded-xl !py-1.5 !ps-3 !pe-9 !text-[12px]" style={{ borderColor: PU_LINE }} />
                  <Ic n="search" className="pointer-events-none absolute end-2.5 top-2.5 h-4 w-4 text-mute" />
                </div>
              </div>

              {tab === "manage" && <div className="mt-2 flex flex-wrap items-center gap-2 rounded-xl border border-amber-300 bg-amber-50 px-3 py-1.5 text-[11.5px] font-bold text-amber-900">
                <span>{t(`أصناف بدون باركود: ${rows.filter((r) => !r.v.barcode).length}`, `Items with no barcode: ${rows.filter((r) => !r.v.barcode).length}`)}</span>
                <Btn size="sm" data-bc-gen onClick={() => generateMissing()}>{t("توليد باركود للناقص", "Generate the missing ones")}</Btn>
                <span className="font-normal">{t("التوليد بيحط باركود داخلي 200… ومش بيلمس باركود موجود.", "Generated codes use the in-store 200… range and never overwrite an existing barcode.")}</span>
              </div>}
            </div>

            {/* table */}
            <div className="overflow-hidden rounded-2xl border border-line bg-panel">
              <div className="max-h-[8.6rem] overflow-auto">
                <table dir="rtl" className="w-full text-[12px]">
                  <thead className="sticky top-0 z-10" style={{ background: "rgb(var(--panel2))" }}>
                    <tr>{["__all__", t("كود الصنف", "SKU"), t("اسم الصنف", "Item"), t("الماركة", "Brand"), t("السعر", "Price"), t("المخزون", "Stock"), t("تم طباعة باركود", "Barcode printed")].map((h, i) => <th key={i} className="px-2 py-1.5 text-[11.5px] font-extrabold" style={{ color: PU_INK, borderBottom: `1px solid ${PU_LINE}` }}>{h === "__all__" ? <input type="checkbox" data-bc-allbox checked={allShown} onChange={() => setSel(allShown ? {} : Object.fromEntries(shown.map((r) => [r.v.variant_id, true])))} className="h-3.5 w-3.5 align-middle" style={{ accentColor: PU }} /> : h}</th>)}</tr>
                  </thead>
                  <tbody>
                    {cat.loading && !cat.data ? <tr><td colSpan={7} className="p-4 text-center text-mute">...</td></tr>
                      : shown.length === 0 ? <tr><td colSpan={7} className="p-4 text-center text-mute">{t("مفيش أصناف", "No items")}</td></tr>
                        : shown.map((r) => <tr key={r.v.variant_id} data-bc-row={r.v.variant_id} className="border-b border-line/60" style={sel[r.v.variant_id] ? { background: "rgba(91,75,214,.09)" } : undefined}>
                          <td className="px-2 py-1 text-center"><input type="checkbox" data-bc-check={r.v.variant_id} checked={!!sel[r.v.variant_id]} onChange={(e) => toggle(r.v, e.target.checked)} className="h-3.5 w-3.5" style={{ accentColor: PU }} /></td>
                          <td className="px-2 py-1 text-center"><span className="num" dir="ltr">{r.v.barcode || r.v.sku}</span></td>
                          <td className="px-2 py-1 font-bold">{r.p.name}</td>
                          <td className="px-2 py-1 text-center">{r.p.brand_name}</td>
                          <td className="px-2 py-1 text-center"><span className="num">{Number(r.v.retail_price).toLocaleString("en-US", { maximumFractionDigits: 2 })}</span></td>
                          <td className="px-2 py-1 text-center"><span className="num">{r.v.on_hand ?? 0}</span></td>
                          <td className="px-2 py-1 text-center">{printedSet.has(r.v.variant_id)
                            ? <span className="mx-auto grid h-4 w-4 place-items-center rounded-full bg-emerald-500 text-[10px] font-black text-white">✓</span>
                            : <span className="text-mute">—</span>}</td>
                        </tr>)}
                  </tbody>
                </table>
              </div>
            </div>

            {/* selection bar */}
            <div className="flex flex-wrap items-center gap-1.5 rounded-2xl border border-line bg-panel px-2 py-1">
              <div className="flex items-center gap-1.5 text-[11.5px] font-extrabold" style={{ color: PU_INK }}>
                <span>{t("عدد الأصناف المحددة :", "Selected items:")}</span>
                <span className="grid h-5 min-w-5 place-items-center rounded-full px-1 text-[11px] text-white" style={{ background: PU }}>{picked.length}</span>
              </div>
              <button data-bc-all onClick={() => setSel(allShown ? {} : Object.fromEntries(shown.map((r) => [r.v.variant_id, true])))} className={softBtn} style={soft}>
                <Ic n="x" className="h-3.5 w-3.5" />{allShown ? t("إلغاء التحديد", "Clear") : t("تحديد الكل", "Select all")}
              </button>
              <button data-bc-without onClick={() => { const ids = picked.filter((r) => !r.v.barcode).map((r) => r.v.variant_id); generateMissing(ids.length ? ids : shown.filter((r) => !r.v.barcode).map((r) => r.v.variant_id)); }} className={softBtn} style={soft}>
                <Ic n="warn" className="h-3.5 w-3.5" />{t("إظهار باركود", "Show barcode")}
              </button>
              <button data-bc-add onClick={addPicked} className={softBtn} style={soft}>
                <Ic n="plus" className="h-3.5 w-3.5" />{t("إضافة إلى قائمة الطباعة", "Add to print list")}
              </button>
            </div>
          </>}

          {adv && (tab === "pick" || tab === "manage") && <div className="grid gap-2 lg:grid-cols-[1fr_1fr_1.4fr]">
            {/* search and display options */}
            <section className="overflow-hidden rounded-xl border bg-panel" style={{ borderColor: PU_LINE }}>
              <div className={blockHead} style={{ background: `linear-gradient(270deg,${PU_D},${PU})` }}><Ic n="search" className="h-4 w-4" />{t("خيارات البحث والعرض", "Search and display")}</div>
              <div className="p-2 text-[11px] font-bold">
                <div className="text-mute">{t("عرض الأصناف:", "Show items:")}</div>
                <div className="mt-0.5 space-y-0.5">
                  {([["all", "الكل", "All"], ["with", "التي بها باركود فقط", "With a barcode"], ["without", "التي بدون باركود", "Without a barcode"]] as const).map(([k, ar, en]) => (
                    <label key={k} className="flex items-center gap-1.5"><input type="radio" name="bcview" data-bc-view={k} checked={f.view === k} onChange={() => setF({ ...f, view: k })} className="h-3.5 w-3.5" style={{ accentColor: PU }} />{t(ar, en)}</label>
                  ))}
                </div>
                <div className="mt-1 text-mute">{t("ترتيب النتائج حسب:", "Sort results by:")}</div>
                <select data-bc-sort value={f.sort} onChange={(e) => setF({ ...f, sort: e.target.value })} className={pickSel} style={{ borderColor: PU_LINE, color: PU_INK }}>
                  {([["name", "اسم الصنف", "Item name"], ["code", "كود الصنف", "SKU"], ["price", "السعر", "Price"], ["stock", "المخزون", "Stock"]] as const).map(([k, ar, en]) => <option key={k} value={k}>{t(ar, en)}</option>)}
                </select>
              </div>
            </section>
            {/* advanced options */}
            <section className="overflow-hidden rounded-xl border bg-panel" style={{ borderColor: PU_LINE }}>
              <div className={blockHead} style={{ background: `linear-gradient(270deg,${PU_D},${PU})` }}><Ic n="gear" className="h-4 w-4" />{t("خيارات متقدمة", "Advanced options")}</div>
              <div className="space-y-0.5 p-2 text-[11px] font-bold">
                <label className="flex items-center gap-1.5"><input type="checkbox" data-bc-multi checked={f.multi} onChange={(e) => setF({ ...f, multi: e.target.checked })} className="h-3.5 w-3.5" style={{ accentColor: PU }} />{t("طباعة أصناف متعددة", "Several items per run")}</label>
                <label className="flex items-center gap-1.5"><input type="checkbox" data-bc-bystock checked={f.byStock} onChange={(e) => setF({ ...f, byStock: e.target.checked })} className="h-3.5 w-3.5" style={{ accentColor: PU }} />{t("طباعة حسب الكمية بالمخزون", "Copies = stock on hand")}</label>
                <label className="flex items-center gap-1.5"><input type="checkbox" data-bc-serial checked={opt.serial} onChange={(e) => setO({ serial: e.target.checked })} className="h-3.5 w-3.5" style={{ accentColor: PU }} />{t("إضافة رقم تسلسلي", "Add a serial")}</label>
                <label className="flex items-center gap-1.5"><input type="checkbox" data-bc-expiry checked={opt.expiry} onChange={(e) => setO({ expiry: e.target.checked })} className="h-3.5 w-3.5" style={{ accentColor: PU }} />{t("إضافة تاريخ الصلاحية", "Add an expiry date")}</label>
                <label className="flex items-center gap-1.5"><input type="checkbox" data-bc-qr checked={!!tpl.qr} onChange={(e) => editTpl({ qr: e.target.checked })} className="h-3.5 w-3.5" style={{ accentColor: PU }} />{t("QR Code طباعة", "Print the QR code")}</label>
                {opt.expiry && <Input type="date" dir="ltr" className="!h-7 !py-0 !text-[11px]" value={opt.expiryDate} onChange={(e) => setO({ expiryDate: e.target.value })} />}
              </div>
            </section>

            {/* design templates */}
            <section className="overflow-hidden rounded-xl border bg-panel" style={{ borderColor: PU_LINE }}>
              <div className={blockHead} style={{ background: `linear-gradient(270deg,${PU_D},${PU})` }}><Ic n="palette" className="h-4 w-4" />{t("إدارة قوالب التصميم", "Design templates")}</div>
              <div className="p-2">
                <div className="flex items-center gap-1.5">
                  <span className="whitespace-nowrap text-[11px] font-bold text-mute">{t("القالب الحالي:", "Current design:")}</span>
                  <select data-bc-tplsel value={tpl.id} onChange={(e) => pickTpl(e.target.value)} className={pickSel} style={{ borderColor: PU_LINE, color: PU_INK }}>
                    {list.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
                  </select>
                </div>
                <div className="mt-1.5 grid grid-cols-3 gap-1.5">
                  {list.slice(0, 3).map((x) => <button key={x.id} data-bc-tplpick={x.id} onClick={() => pickTpl(x.id)} title={x.name} className="relative overflow-hidden rounded-lg border-2 bg-white" style={{ height: 46, borderColor: tpl.id === x.id ? PU : "rgb(var(--mute))" }}>
                    <div className="pointer-events-none" style={{ position: "absolute", top: "50%", left: "50%", transform: "translate(-50%,-50%) scale(.5)", width: "40mm" }}><Label p={sample.p} v={sample.v} t={x} shop={shop} tagline={shopTagline} /></div>
                  </button>)}
                </div>
                <div className="mt-1 grid grid-cols-3 gap-1">
                  <button data-bc-new onClick={newTpl} className={softBtn + " !text-[10px] !px-1 !py-1 whitespace-nowrap"} style={soft}><Ic n="pencil" className="h-3.5 w-3.5" />{t("تصميم جديد", "New design")}</button>
                  <button data-bc-edit onClick={() => setTab("templates")} className={softBtn + " !text-[10px] !px-1 !py-1 whitespace-nowrap"} style={soft}><Ic n="palette" className="h-3.5 w-3.5" />{t("تعديل القالب", "Edit design")}</button>
                  <button data-bc-dup onClick={dupTpl} className={softBtn + " !text-[10px] !px-1 !py-1 whitespace-nowrap"} style={soft}><Ic n="save" className="h-3.5 w-3.5" />{t("حفظ كقالب جديد", "Save as new")}</button>
                </div>
              </div>
            </section>

          </div>}

          {tab === "print" && <section className="rounded-2xl border border-line bg-panel p-3">
            <div className="mb-2 flex items-center gap-1.5 text-[13px] font-extrabold" style={{ color: PU_INK }}><Ic n="printer" className="h-4 w-4" />{t("إعدادات الطباعة", "Print settings")}</div>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label={t("مقاس التيكت", "Label size")}>
                <div className="flex flex-wrap gap-1.5">
                  {PRESETS.map(([n, w, h]) => <button key={n} data-preset={n} onClick={() => editTpl({ w, h })} className={softBtn + " px-2.5"} style={tpl.w === w && tpl.h === h ? { background: PU, borderColor: PU, color: "#fff" } : soft}>{n}</button>)}
                </div>
                <div className="mt-2 flex items-center gap-2 text-xs"><Input data-w dir="ltr" className="!w-20" value={tpl.w} onChange={(e) => editTpl({ w: latinDigits(e.target.value) })} aria-label="width" /><span>×</span><Input data-h dir="ltr" className="!w-20" value={tpl.h} onChange={(e) => editTpl({ h: latinDigits(e.target.value) })} aria-label="height" /><span className="text-mute">mm</span></div>
              </Field>
              <div className="space-y-2">
                <Field label={t("عدد النسخ", "Copies")}><Input data-bc-copies dir="ltr" className="!w-24" value={opt.copies} onChange={(e) => setO({ copies: latinDigits(e.target.value) })} /></Field>
                <Field label={t("نوع الورق", "Paper")}><div className="flex gap-2">{(["roll", "sheet"] as const).map((m) => <button key={m} data-mode={m} onClick={() => setO({ mode: m })} className={softBtn + " px-2.5"} style={opt.mode === m ? { background: PU, borderColor: PU, color: "#fff" } : soft}>{m === "roll" ? t("رول", "Roll") : t("شيت A4", "A4 sheet")}</button>)}</div></Field>
              </div>
              <Field label={t("حجم الخط", "Font size")}><Input dir="ltr" className="!w-24" value={tpl.fs} onChange={(e) => editTpl({ fs: latinDigits(e.target.value) })} /></Field>
              <Field label={t("مسافة (مم)", "Gap (mm)")}><Input dir="ltr" className="!w-24" value={opt.gap} onChange={(e) => setO({ gap: latinDigits(e.target.value) })} /></Field>
            </div>
            <div className="mt-3 grid grid-cols-2 gap-1.5 text-[11.5px] font-bold sm:grid-cols-4">
              {([["shop", "اسم المحل", "Shop name"], ["name_on", "اسم الصنف", "Item name"], ["brand", "الماركة", "Brand"], ["variant", "المقاس واللون", "Size and colour"], ["price", "طباعة السعر", "Price"], ["digits", "أرقام الباركود", "Barcode digits"], ["code", "كود الموديل", "Style code"], ["qr", "QR Code", "QR code"]] as const).map(([k, ar, en]) => <label key={k} className="flex items-center gap-1.5 rounded-xl border px-2 py-1.5" style={{ borderColor: PU_LINE, background: PU_SOFT }}><input type="checkbox" data-tog={k === "name_on" ? "name" : k} checked={!!(tpl as any)[k]} onChange={(e) => editTpl({ [k]: e.target.checked } as any)} className="h-3.5 w-3.5" style={{ accentColor: PU }} />{t(ar, en)}</label>)}
            </div>
          </section>}

          {tab === "templates" && <section className="rounded-2xl border border-line bg-panel p-3">
            <div className="mb-2 flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 text-[13px] font-extrabold" style={{ color: PU_INK }}><Ic n="palette" className="h-4 w-4" />{t("قوالب التصميم", "Designs")}</div>
              <div className="flex gap-1.5"><button data-bc-new2 onClick={newTpl} className={softBtn + " !text-[10px] !px-1 !py-1 whitespace-nowrap"} style={soft}><Ic n="pencil" className="h-3.5 w-3.5" />{t("تصميم جديد", "New")}</button><button data-bc-dup2 onClick={dupTpl} className={softBtn} style={soft}><Ic n="save" className="h-3.5 w-3.5" />{t("نسخ التصميم", "Duplicate")}</button></div>
            </div>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {list.map((x) => <div key={x.id} data-bc-tplcard={x.id} className="rounded-2xl border p-2" style={{ borderColor: tpl.id === x.id ? PU : PU_LINE, background: tpl.id === x.id ? PU_SOFT : "#fff" }}>
                <button onClick={() => pickTpl(x.id)} className="block w-full text-center">
                  <div className="mx-auto w-fit origin-top scale-[.95]"><Label p={sample.p} v={sample.v} t={x} shop={shop} tagline={shopTagline} /></div>
                </button>
                <div className="mt-1 flex items-center gap-1">
                  <input defaultValue={x.name} data-bc-tplname={x.id} onBlur={(e) => { const v = e.target.value.trim(); if (v && v !== x.name) saveTpls(list.map((y) => (y.id === x.id ? { ...y, name: v } : y))); }} className="min-w-0 flex-1 bg-transparent text-center text-xs font-bold outline-none focus:text-accent" />
                  <button onClick={() => delTpl(x.id)} aria-label={"del-" + x.id} className="text-xs text-bad">×</button>
                </div>
                <div className="text-center text-[10px] text-mute">{t("ترتيب: ", "Layout: ")}{({ shop: "تصميم المحل", classic: "كلاسيك", price: "السعر كبير", barcode: "باركود أول", two: "سطرين", stack: "مركّز" } as any)[x.layout] ?? x.layout}</div>
              </div>)}
            </div>
            <div className="mt-3 grid gap-2 sm:grid-cols-3">
              <Field label={t("ترتيب التيكت", "Arrangement")}><select data-bc-layout value={tpl.layout} onChange={(e) => editTpl({ layout: e.target.value })} className="h-9 w-full rounded-xl border border-line bg-bg px-2 text-xs font-bold">
                {([["shop", "تصميم المحل (زي الصورة)", "Shop design"], ["price", "السعر كبير تحت", "Big price"], ["barcode", "الباركود أول", "Barcode first"], ["two", "سطرين: اسم وسعر في سطر", "Two lines"], ["stack", "مركّز في النص", "Centred stack"]] as const).map(([k, ar, en]) => <option key={k} value={k}>{t(ar, en)}</option>)}
              </select></Field>
              <Field label={t("اتجاه النص", "Text alignment")}><div className="flex gap-2">{(["center", "start"] as const).map((a) => <button key={a} onClick={() => editTpl({ align: a })} className={softBtn + " px-2.5"} style={tpl.align === a ? { background: PU, borderColor: PU, color: "#fff" } : soft}>{a === "center" ? t("توسيط", "Centre") : t("على الجانب", "Side")}</button>)}</div></Field>
              <Field label={t("العملة على الملصق", "Currency on label")}><Input value={tpl.currency} onChange={(e) => editTpl({ currency: e.target.value })} placeholder="EGP" /></Field>
            </div>
          </section>}

          {tab === "log" && <section className="rounded-2xl border border-line bg-panel p-3">
            <div className="mb-2 flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 text-[13px] font-extrabold" style={{ color: PU_INK }}><Ic n="clock" className="h-4 w-4" />{t("سجل الطباعة", "Print log")}</div>
              <button data-bc-xlsx onClick={() => download("exports/label-print-log.xlsx", "label-print-log.xlsx").catch(err)} className={softBtn} style={soft}><Ic n="excel" className="h-3.5 w-3.5" />{t("تصدير إلى Excel", "Export to Excel")}</button>
            </div>
            {(logQ.data?.entries ?? []).length === 0 ? <Empty>{t("لسه مفيش طباعة", "Nothing printed yet")}</Empty> :
              <div className="max-h-[22rem] overflow-auto rounded-xl border border-line">
                <table dir="rtl" className="w-full text-[12px]">
                  <thead className="sticky top-0" style={{ background: "rgb(var(--panel2))" }}><tr>{[t("التاريخ", "When"), t("بواسطة", "By"), t("القالب", "Design"), t("الأصناف", "Items"), t("عدد الملصقات", "Labels")].map((h, i) => <th key={i} className="px-2 py-1.5 text-[11.5px] font-extrabold" style={{ color: PU_INK, borderBottom: `1px solid ${PU_LINE}` }}>{h === "__all__" ? <input type="checkbox" data-bc-allbox checked={allShown} onChange={() => setSel(allShown ? {} : Object.fromEntries(shown.map((r) => [r.v.variant_id, true])))} className="h-3.5 w-3.5 align-middle" style={{ accentColor: PU }} /> : h}</th>)}</tr></thead>
                  <tbody>{[...(logQ.data?.entries ?? [])].reverse().map((e: any, i: number) => <tr key={i} className="border-b border-line/60">
                    <td className="px-2 py-1 text-center"><span className="num" dir="ltr">{String(e.at).replace("T", " ").slice(0, 16)}</span></td>
                    <td className="px-2 py-1 text-center">{e.by}</td>
                    <td className="px-2 py-1 text-center">{e.template || "—"}</td>
                    <td className="px-2 py-1">{(e.items ?? []).map((it: any) => it.label || it.sku).join(" · ")}</td>
                    <td className="px-2 py-1 text-center"><span className="num">{e.count}</span></td>
                  </tr>)}</tbody>
                </table>
              </div>}
          </section>}
        </div>

        {/* left column: the ticket preview with the print settings under it */}
        {(tab === "pick" || tab === "manage" || tab === "print") && <div className="space-y-2">
          <section className="overflow-hidden rounded-xl border bg-panel" style={{ borderColor: PU_LINE }}>
            <div className="flex items-center justify-center gap-1.5 px-2 py-1.5 text-[12px] font-extrabold text-white" style={{ background: "linear-gradient(90deg,rgb(var(--accent)),rgb(var(--accent)))" }}>
              <Ic n="eye" className="h-4 w-4" />{t("معاينة التيكت", "Ticket preview")}
            </div>
            <div className="p-1.5">
              <div data-preview-box className="overflow-hidden rounded-xl border bg-white p-1.5" style={{ borderColor: PU_LINE, boxShadow: "0 2px 8px rgba(30,20,80,.10)" }}>
                <div className="mx-auto" style={{ width: W * 3.7795 * k, height: H * 3.7795 * k }}>
                  <div data-preview className="origin-top" style={{ transform: `scale(${k})`, transformOrigin: "top right", width: W * 3.7795 }}>
                    <Label p={sample.p} v={sample.v} t={tpl} shop={shop} tagline={shopTagline} serial={opt.serial ? "1/1" : undefined} expiry={opt.expiry ? opt.expiryDate : undefined} />
                  </div>
                </div>
              </div>
              <div className="mt-1.5 grid grid-cols-3 gap-1.5">
                <button data-bc-save onClick={() => { saveTpls(list, true); toast(t("القالب اتحفظ", "Design saved")); }} className={softBtn + " !text-[10px] !px-1 !py-1 whitespace-nowrap"} style={soft}><Ic n="save" className="h-3.5 w-3.5" />{t("حفظ القالب", "Save")}</button>
                <button data-bc-edit2 onClick={() => setTab("templates")} className={softBtn + " !text-[10px] !px-1 !py-1 whitespace-nowrap"} style={soft}><Ic n="palette" className="h-3.5 w-3.5" />{t("تعديل القالب", "Edit")}</button>
                <button data-bc-new3 onClick={newTpl} className={softBtn + " !text-[10px] !px-1 !py-1 whitespace-nowrap"} style={soft}><Ic n="pencil" className="h-3.5 w-3.5" />{t("تصميم جديد", "New")}</button>
              </div>
            </div>
          </section>

          <section className="overflow-hidden rounded-xl border bg-panel" style={{ borderColor: PU_LINE }}>
            <div className="flex items-center justify-center gap-1.5 px-2 py-1.5 text-[12px] font-extrabold text-white" style={{ background: "linear-gradient(90deg,rgb(var(--accent)),rgb(var(--accent)))" }}>
              <Ic n="printer" className="h-4 w-4" />{t("إعدادات الطباعة", "Print settings")}
            </div>
            <div className="space-y-1 p-1.5 text-[11px] font-bold">
              <div className="flex items-center gap-1.5">
                <span className="w-[4.6rem] shrink-0 text-right text-mute">{t("نوع الطابعة:", "Printer:")}</span>
                <select data-bc-printer value={opt.printer} onChange={(e) => setO({ printer: e.target.value })} className={pickSel} style={{ borderColor: PU_LINE, color: PU_INK }}>
                  {["Zebra GT800", "Zebra ZD220", "Zebra GK420d", "Xprinter XP-365B", t("طابعة النظام", "System printer")].map((p) => <option key={p} value={p}>{p}</option>)}
                </select>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="w-[4.6rem] shrink-0 text-right text-mute">{t("مقاس الاستيكر:", "Label size:")}</span>
                <select data-bc-size dir="ltr" value={`${tpl.w}x${tpl.h}`} onChange={(e) => { const [w, h] = e.target.value.split("x"); editTpl({ w, h }); }} className={pickSel} style={{ borderColor: PU_LINE, color: PU_INK }}>
                  {PRESETS.map(([n, w, h]) => <option key={n} value={`${w}x${h}`}>{`${w} x ${h} mm`}</option>)}
                </select>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="w-[4.6rem] shrink-0 text-right text-mute">{t("عدد النسخ:", "Copies:")}</span>
                <Input data-bc-copies2 dir="ltr" type="number" min={1} className="!h-7 !py-0 !text-center !text-[11px]" value={opt.copies} onChange={(e) => setO({ copies: latinDigits(e.target.value) })} />
              </div>
              <div className="space-y-0.5 pt-0.5">
                <label className="flex items-center gap-1.5"><input type="checkbox" data-bc-price checked={!!tpl.price} onChange={(e) => editTpl({ price: e.target.checked })} className="h-3.5 w-3.5" style={{ accentColor: PU }} />{t("طباعة السعر", "Print the price")}</label>
                <label className="flex items-center gap-1.5"><input type="checkbox" data-bc-serial2 checked={opt.serial} onChange={(e) => setO({ serial: e.target.checked })} className="h-3.5 w-3.5" style={{ accentColor: PU }} />{t("طباعة الرقم التسلسلي", "Print the serial")}</label>
                <label className="flex items-center gap-1.5"><input type="checkbox" data-bc-expiry2 checked={opt.expiry} onChange={(e) => setO({ expiry: e.target.checked })} className="h-3.5 w-3.5" style={{ accentColor: PU }} />{t("طباعة تاريخ الصلاحية", "Print the expiry date")}</label>
              </div>
              <button data-print onClick={() => doPrint()} className="mt-0.5 flex w-full items-center justify-center gap-1.5 rounded-xl px-2 py-1.5 text-[12px] font-extrabold text-white" style={{ background: PU }}>
                <Ic n="printer" className="h-4 w-4" />{t(`طباعة الآن${total ? ` (${total})` : ""}`, `Print now${total ? ` (${total})` : ""}`)}
              </button>
            </div>
          </section>
        </div>}
      </div>

      {/* action bar */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        <button data-bc-report onClick={() => setTab("log")} className={softBtn + " py-1"} style={soft}><Ic n="report" className="h-4 w-4" />{t("عرض تقرير الطباعة", "Print report")}</button>
        <button data-bc-xlsx2 onClick={() => download("exports/label-print-log.xlsx", "label-print-log.xlsx").catch(err)} className={softBtn + " py-1"} style={soft}><Ic n="excel" className="h-4 w-4" />{t("تصدير إلى Excel", "Export to Excel")}</button>
        <button data-bc-nobarcode onClick={printRejected} className={softBtn + " py-1"} style={soft}><Ic n="printer" className="h-4 w-4" />{t("طباعة باركود المرفوض", "Print rejected barcodes")}</button>
        <button data-bc-bulk onClick={() => doPrint(shown)} className={softBtn + " py-1"} style={soft}><Ic n="users" className="h-4 w-4" />{t("طباعة جماعية", "Bulk print")}</button>
        <button data-bc-close onClick={() => router.push("/")} className={softBtn + " py-1"} style={{ background: "#F4F4F6", borderColor: "#E2E2E8", color: "#555" }}><Ic n="x" className="h-4 w-4" />{t("إغلاق", "Close")}</button>
      </div>

      {mounted && labels.length > 0 && createPortal(<div className="print-root" data-print-area style={{ position: "absolute", left: "-99999px", top: 0, flexWrap: "wrap", gap: opt.mode === "sheet" ? `${gap}mm` : 0 }}>{labels.map((l, i) => <Label key={i} p={l.r.p} v={l.r.v} t={tpl} shop={shop} tagline={shopTagline} serial={opt.serial ? `${l.n}/${labels.length}` : undefined} expiry={opt.expiry ? opt.expiryDate : undefined} />)}</div>, document.body)}
    </div>
  );
}
