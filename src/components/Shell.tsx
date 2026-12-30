"use client";
import ScreenArrange from "@/components/ScreenArrange";
import LanStatus from "@/components/LanStatus";
import { READ_ERROR_EVENT } from "@/components/ui";
import { PayIcon } from "@/components/PayIcon";
import { requestLeave } from "@/lib/leaveGuard";
import { Wordmark, MahalLockup, DevCredit, whoAmI, useBrand } from "./Brand";
import { HeaderBrand } from "./PrintBrand";
import Link from "next/link";
import { AppIcon } from "@/components/AppIcon";
import { usePathname, useRouter } from "next/navigation";
import { Suspense, useEffect, useState, type ReactNode } from "react";
import TabBar, { TabBoundary } from "./TabBar";
import { BUILD } from "@/lib/build";
const UPDATE_NO = (BUILD.match(/-r(\d+[a-z]?)/) || [])[1] ?? BUILD;
import { useApp } from "@/lib/ctx";
import { useModules } from "@/lib/modules";
import { useFeatures } from "@/lib/features";
import { cx, useAsync } from "./ui";
import { api, DATA_EVENT } from "@/lib/api";
import { LIGHT, PRESETS, REF } from "@/lib/theme";
import { watchLightInk } from "@/lib/inkfix";
import { mountTableNav } from "@/lib/tableNav";
import { watchTableHeads } from "@/lib/tableHeads";
import { ICONS3D } from "@/lib/icons3d";
import { Glyph } from "@/components/Launcher";
import { SBICONS } from "@/lib/sbicons";
import { cancelHold, holdTotal, markSalesRead, POS_HOLDS_EVENT, posHolds, refreshHolds, salesAlerts, salesRead } from "@/lib/salesAlerts";
const SBMAP: Record<string, string> = { "/": "home", "/sales": "cart", "/purchases": "cube", "/products": "tag", "/sales-report": "bars1", "/reports": "bars1", "/inventory": "bars2", "/stocktake": "bars2", "/invoices": "doc", "/barcodes": "doc", "/exchange": "arrows", "/returns": "ret", "/purchases/returns": "ret", "/people": "people", "/admin": "people" };

const ICON: Record<string, string> = {
  home: "M3 11l9-8 9 8v9a1 1 0 01-1 1h-5v-6H9v6H4a1 1 0 01-1-1z",
  cart: "M3 4h2l2.4 11h10.2L20 7H6M9 20a1 1 0 100-2 1 1 0 000 2zm8 0a1 1 0 100-2 1 1 0 000 2z",
  truck: "M3 6h11v10H3zM14 9h4l3 3v4h-7M7 19a2 2 0 100-4 2 2 0 000 4zm10 0a2 2 0 100-4 2 2 0 000 4z",
  box: "M3 7l9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4M12 11v10",
  car: "M3 16.6h1.7a1.9 1.9 0 103.8 0h7a1.9 1.9 0 103.8 0H21v-3.3l-2.7-4.4H8.7L5 13.3H3zM6.7 9h9.4",
  stock: "M4 20V10m6 10V4m6 16v-7m5 7H3",
  scan: "M4 8V6a2 2 0 012-2h2M20 8V6a2 2 0 00-2-2h-2M4 16v2a2 2 0 002 2h2M20 16v2a2 2 0 01-2 2h-2M4 12h16",
  phone: "M8 3h8a2 2 0 012 2v14a2 2 0 01-2 2H8a2 2 0 01-2-2V5a2 2 0 012-2zM11 18.5h2",
  people: "M16 11a3 3 0 100-6 3 3 0 000 6zM8 12a3 3 0 100-6 3 3 0 000 6zM2 20c0-3 3-5 6-5s6 2 6 5M14 15c3 0 8 1 8 5",
  coin: "M12 3a9 9 0 100 18 9 9 0 000-18zM12 7v10M9.5 9.5C9.5 8.5 11 8 12 8s2.5.5 2.5 1.5S13 11 12 11s-2.5.8-2.5 1.8S11 15 12 15s2.5-.5 2.5-1.5",
  chart: "M4 20h16M7 16V9m5 7V5m5 11v-4",
  id: "M4 5h16v14H4zM8 11a2 2 0 100-4 2 2 0 000 4zM5 17c0-2 2-3 3-3s3 1 3 3M14 9h4M14 13h4",
  gear: "M12 15a3 3 0 100-6 3 3 0 000 6zM19 12a7 7 0 00-.1-1.2l2-1.5-2-3.4-2.3.9a7 7 0 00-2-1.2L14.2 3h-4l-.4 2.6a7 7 0 00-2 1.2l-2.3-.9-2 3.4 2 1.5a7 7 0 000 2.4l-2 1.5 2 3.4 2.3-.9a7 7 0 002 1.2l.4 2.6h4l.4-2.6a7 7 0 002-1.2l2.3.9 2-3.4-2-1.5c.1-.4.1-.8.1-1.2z",
  ret: "M9 14L4 9l5-5M4 9h10a6 6 0 010 12h-3",
  doc: "M6 3h9l4 4v14H6zM14 3v5h5M9 13h6M9 17h6",
  swap: "M4 8h13l-3-3M20 16H7l3 3",
  clip: "M9 4h6v3H9zM7 6H5v15h14V6h-2M9 13l2 2 4-4",
  clock: "M12 3a9 9 0 100 18 9 9 0 000-18zM12 7v5l3 2",
  gem: "M6 4h12l3 5-9 11L3 9zM3 9h18M9 4l-2 5 5 11 5-11-2-5",
  book: "M5 4h12a2 2 0 012 2v14H7a2 2 0 01-2-2zM5 18a2 2 0 012-2h12M9 8h6",
  wallet: "M3 7a2 2 0 012-2h13v4M3 7v11a2 2 0 002 2h15V9H5a2 2 0 01-2-2zM16 14h2",
  out: "M15 4h4a1 1 0 011 1v14a1 1 0 01-1 1h-4M10 17l5-5-5-5M15 12H3",
};
export function Icon({ name, className = "h-5 w-5", fill = false, weight = 1.8, style }: { name: string; className?: string; fill?: boolean; weight?: number; style?: React.CSSProperties }) {
  return <svg viewBox="0 0 24 24" className={className} style={style} fill={fill ? "currentColor" : "none"} fillOpacity={fill ? 0.28 : undefined} stroke="currentColor" strokeWidth={weight} strokeLinecap="round" strokeLinejoin="round"><path d={ICON[name] ?? ICON.box} /></svg>;
}

/** Calm icon: thin line glyph in a soft neutral tile, one accent colour. */
export function GlossIcon({ name, size = 40 }: { name: string; size?: number }) {
  return (
    <span className="inline-grid shrink-0 place-items-center border border-line bg-panel2 text-accent" style={{ width: size, height: size, borderRadius: size * 0.28 }}>
      <svg viewBox="0 0 24 24" style={{ width: size * 0.52, height: size * 0.52 }} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d={ICON[name] ?? ICON.box} /></svg>
    </span>
  );
}

export const NAV: { href: string; ar: string; en: string; icon: string; perm: string; module?: string; feature?: string }[] = [
  { href: "/", ar: "الرئيسية", en: "Home", icon: "home", perm: "" },
  { href: "/overview", ar: "النظرة العامة", en: "Overview", icon: "chart", perm: "" },
  { href: "/sales", ar: "المبيعات", en: "Sales", icon: "cart", perm: "sales.view" },
  { href: "/wallets", ar: "محافظ فودافون كاش", en: "Vodafone Cash wallets", icon: "vodafone", perm: "wallets.view" },
  { href: "/purchases", ar: "المشتريات والأصناف", en: "Purchases & items", icon: "truck", perm: "purchases.view" },
  { href: "/products", ar: "المنتجات", en: "Products", icon: "box", perm: "products.view" },
  { href: "/barcodes", ar: "طباعة الباركود", en: "Barcode printing", icon: "doc", perm: "products.view" },
  { href: "/inventory", ar: "المخزون", en: "Stock & transfer", icon: "stock", perm: "inventory.view" },
  { href: "/stocktake", ar: "الجرد", en: "Stocktake", icon: "scan", perm: "inventory.view" },
  { href: "/treasury", ar: "الخزينة", en: "Treasury", icon: "wallet", perm: "accounting.view" },
  { href: "/invoices", ar: "الفواتير وإعادة الطباعة", en: "Invoices & reprint", icon: "doc", perm: "sales.view" },
  { href: "/exchange", ar: "استبدال", en: "Exchange", icon: "swap", perm: "sales.view" },
  { href: "/returns", ar: "المرتجعات", en: "Returns", icon: "ret", perm: "sales.view" },
  { href: "/purchases/returns", ar: "مرتجعات المشتريات", en: "Purchase returns", icon: "ret", perm: "purchases.view" },
  { href: "/people", ar: "العملاء والموردين", en: "Customers & suppliers", icon: "people", perm: "customers.view" },
  { href: "/installments", ar: "التقسيط", en: "Instalments", icon: "clock", perm: "cars.view" },
  { href: "/credit", ar: "الآجل (المديونيات)", en: "Credit (receivables & payables)", icon: "clock", perm: "accounting.view" },
  { href: "/collect", ar: "قبض", en: "Collect payments", icon: "wallet", perm: "accounting.view" },
  { href: "/adjust", ar: "تسوية مخزن", en: "Stock adjustment", icon: "stock", perm: "inventory.view" },
  { href: "/quote", ar: "عرض أسعار", en: "Price list & quotation", icon: "doc", perm: "products.view" },
  { href: "/expenses", ar: "المصروفات", en: "Expenses", icon: "wallet", perm: "accounting.view" },
  { href: "/reports", ar: "التقارير", en: "Reports", icon: "chart", perm: "reports.view" },
  { href: "/reports/center", ar: "مركز التقارير", en: "Reports center", icon: "chart", perm: "pnl.view" },
  { href: "/sales-report", ar: "تقرير الفواتير والأرباح", en: "Sales & profit report", icon: "chart", perm: "pnl.view" },
  { href: "/orders", ar: "أوامر الشراء", en: "Purchase orders", icon: "clip", perm: "purchases.view" },
  { href: "/shift", ar: "إقفال الوردية", en: "Close shift", icon: "clock", perm: "shift.view", feature: "shift_close" },
  { href: "/ask", ar: "اسأل البرنامج", en: "Ask the program", icon: "search", perm: "reports.view" },
  { href: "/accounting", ar: "الحسابات", en: "Accounting", icon: "book", perm: "accounting.view" },
  { href: "/assets", ar: "الأصول", en: "Assets", icon: "gem", perm: "accounting.view" },
  { href: "/hrx", ar: "الحضور والمرتبات", en: "Attendance & payroll", icon: "id", perm: "employees.view" },
  { href: "/import-export", ar: "استيراد وتصدير Excel", en: "Excel import/export", icon: "doc", perm: "" },
  { href: "/admin", ar: "الإدارة", en: "Administration", icon: "people", perm: "" },
  { href: "/hr", ar: "الموارد البشرية", en: "HR", icon: "id", perm: "employees.view" },
  { href: "/clothing", ar: "الملابس (مقاسات وألوان)", en: "Clothing (sizes & colours)", icon: "box", perm: "clothing.view", module: "clothing" },
  { href: "/cars", ar: "السيارات (بيانات العربيات)", en: "Cars (vehicle details)", icon: "box", perm: "cars.view", module: "cars" },
  { href: "/cars/batches", ar: "استلام دفعة", en: "Batch intake", icon: "truck", perm: "cars.view", module: "cars" },
  { href: "/electronics", ar: "الإلكترونيات (سيريال وضمان)", en: "Electronics (serial & warranty)", icon: "box", perm: "electronics.view", module: "electronics" },
  { href: "/restaurants", ar: "المطاعم (طاولات ومكونات)", en: "Restaurants (tables & recipes)", icon: "cup", perm: "restaurants.view", module: "restaurants" },
  { href: "/furniture", ar: "الأثاث (خامات وتفصيل)", en: "Furniture (materials & made to order)", icon: "box", perm: "furniture.view", module: "furniture" },
  { href: "/users", ar: "المستخدمون والصلاحيات", en: "Users & permissions", icon: "people", perm: "users.view" },
  { href: "/phone", ar: "سكانر الموبايل", en: "Phone scanner", icon: "phone", perm: "phone.view" },
  { href: "/settings", ar: "الإعدادات", en: "Settings", icon: "gear", perm: "" },
];

export const SHORT: Record<string, string> = {
  "محافظ فودافون كاش": "محافظ كاش",
  "المشتريات والأصناف": "المشتريات",
  "المخزون والجرد والتحويل": "المخزون",
  "الفواتير وإعادة الطباعة": "الفواتير",
  "العملاء والموردين": "العملاء",
  "الآجل (المديونيات)": "الآجل",
  "الحضور والمرتبات": "الحضور",
  "استيراد وتصدير Excel": "Excel",
  "عرض أسعار": "عروض الأسعار",
};

export function Logo({ size = 44 }: { size?: number }) {
  return (<svg viewBox="0 0 48 48" style={{ width: size, height: size }}><defs><linearGradient id="lg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="rgb(var(--mute))" /><stop offset="1" stopColor="rgb(var(--accent))" /></linearGradient></defs>
    <path d="M5 40V10l9-5 10 17L34 5l9 5v30h-9V20L24 36 14 20v20z" fill="url(#lg)" /></svg>);
}

/** r124: there is no light theme any more, so every screen takes its dark branch. */
export function isDark(bg?: string) {
  const h = (bg || "#111112").replace("#", "");
  const n = parseInt(h.length === 6 ? h : "111112", 16);
  const lum = ((n >> 16) * 0.299 + ((n >> 8) & 255) * 0.587 + (n & 255) * 0.114) / 255;
  return lum < 0.5;
}
export function ThemeToggle({ onDark = false }: { onDark?: boolean }) {
  const { t, theme, setTheme } = useApp();
  const dark = isDark(theme.bg);
  const [busy, setBusy] = useState(false);
  async function flip() {
    if (busy) return;
    setBusy(true);
    const mode = dark ? "light" : "dark";
    try {
      const { saveMode, themeFor } = await import("@/lib/theme");
      saveMode(mode);
      setTheme(themeFor(mode));
      document.documentElement.dataset.mode = mode;
      await api("ui/mode", { method: "PUT", body: { mode } }).catch(() => {});
    } finally { setBusy(false); }
  }
  return (<button onClick={flip} data-theme-toggle aria-label="theme"
    className={cx("flex h-8 items-center gap-1.5 rounded-full border px-2.5 text-[11.5px] font-black", onDark ? "border-white/20 bg-white/10 text-white hover:bg-white/20" : "border-line bg-panel2 text-ink hover:border-accent")}>
    <span className="text-[13px] leading-none">{dark ? "\u2600" : "\u263e"}</span>
    <span>{dark ? t("الوضع النهاري", "Light mode") : t("الوضع الليلي", "Dark mode")}</span>
  </button>);
}

export function BellLink({ onDark = false }: { onDark?: boolean }) {
  const { t, can, me, warehouseId, lang } = useApp();
  const [open, setOpen] = useState(false);
  const low = useAsync<any>(() => (can("reports.view") && warehouseId ? api("reports/low-stock", { query: { warehouse_id: warehouseId } }) : Promise.resolve(null)), [me?.id, warehouseId]);
  const cr = useAsync<any>(() => (can("accounting.view") ? api("credit/reminders/due") : Promise.resolve(null)), [me?.id, open]);
  const rk = "mam_read_alerts_" + (me?.id ?? "0");
  const [read, setRead] = useState<string[]>([]);
  useEffect(() => { try { setRead(JSON.parse(localStorage.getItem(rk) || "[]")); } catch { setRead([]); } }, [rk]);
  const saveRead = (r: string[]) => { const u = Array.from(new Set(r)).slice(-300); setRead(u); try { localStorage.setItem(rk, JSON.stringify(u)); } catch {} };
  const lcAll = low.data?.count ?? 0; const lowKey = "l:" + (warehouseId ?? 0) + ":" + lcAll;
  const lc = read.includes(lowKey) ? 0 : lcAll;
  const items: any[] = cr.data?.items ?? []; const ckey = (x: any) => "c:" + x.kind + x.id;
  const ccAll = cr.data?.count ?? 0; const readItems = items.filter((x) => read.includes(ckey(x))).length;
  const cc = Math.max(0, ccAll - readItems);
  const tot = lc + cc;
  const markAll = () => saveRead([...read, lowKey, ...items.map(ckey)]);
  return (<div className="relative">
    <button onClick={() => setOpen(!open)} data-bell title={t("إشعارات النظام والخارجية", "System notifications")} className={cx("relative grid h-8 w-8 place-items-center rounded-full border", onDark ? "border-white/20 bg-white/10 text-white" : "border-white bg-white/80 text-ink")} style={onDark ? undefined : { boxShadow: "0 8px 20px -8px rgba(79,70,229,.45), inset 0 2px 0 #fff" }} aria-label="alerts">
      <svg viewBox="0 0 24 24" className="h-[17px] w-[17px]" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M6 9a6 6 0 0112 0c0 6 2 7 2 7H4s2-1 2-7M10 20a2 2 0 004 0" /></svg>
      {tot > 0 && <span data-bell-count className="absolute -end-1 -top-1 grid h-4 min-w-4 place-items-center rounded-full bg-[#dc2626] px-1 text-[9px] font-bold text-white">{tot > 99 ? "99+" : tot}</span>}</button>
    {open && <><div className="fixed inset-0 z-40" onClick={() => setOpen(false)} />
      <div dir={lang === "ar" ? "rtl" : "ltr"} data-bell-panel className="absolute end-0 top-10 z-50 w-80 max-w-[90vw] space-y-2 rounded-2xl border border-line bg-panel p-3 text-ink shadow-xl">
        {tot === 0 && <div className="p-3 text-center text-sm text-mute">{t("مفيش إشعارات جديدة", "Nothing new")}</div>}
        {tot > 0 && <button type="button" data-mark-all-read onClick={markAll} className="w-full rounded-lg border border-line px-3 py-1.5 text-xs font-black text-accent hover:bg-panel2">✓ {t("تمت القراءة (للكل)", "Mark all as read")}</button>}
        {cc > 0 && <div><div className="mb-1 text-xs font-bold text-mute">{t("تذكيرات الآجل", "Credit reminders")}</div>
          {items.filter((x) => !read.includes(ckey(x))).slice(0, 5).map((x: any) => <div key={x.kind + x.id} className="mb-1 flex items-center gap-1"><Link href="/credit" onClick={() => setOpen(false)} className="flex min-w-0 flex-1 justify-between rounded-lg bg-panel2 px-3 py-2 text-sm"><span className="truncate font-bold">{x.party_name ?? "-"}</span><span className="num font-black text-accent">{Number(x.remaining).toLocaleString("en-US")}</span></Link><button type="button" data-mark-read title={t("تمت القراءة", "Mark as read")} onClick={() => saveRead([...read, ckey(x)])} className="shrink-0 rounded-lg border border-line px-2 py-2 text-xs font-black text-accent">✓</button></div>)}
          {cc > 5 && <Link href="/credit" onClick={() => setOpen(false)} className="block text-center text-xs font-bold text-accent">{t(`وأكتر (${cc - 5})`, `and ${cc - 5} more`)}</Link>}</div>}
        {lc > 0 && <div className="flex items-center gap-1"><Link href="/inventory" onClick={() => setOpen(false)} className="flex min-w-0 flex-1 justify-between rounded-lg bg-panel2 px-3 py-2 text-sm font-bold"><span>{t("أصناف قاربت على النفاد", "Low stock")}</span><span className="num text-warn">{lc}</span></Link><button type="button" data-mark-read-low title={t("تمت القراءة", "Mark as read")} onClick={() => saveRead([...read, lowKey])} className="shrink-0 rounded-lg border border-line px-2 py-2 text-xs font-black text-accent">✓</button></div>}
      </div></>}
  </div>);
}


/** The sales-screen bell: pending (held) invoices only, no ordinary notifications.
 *  The badge is the number of open held invoices. Opening the list changes nothing;
 *  only resuming (which completes the sale) or cancelling an invoice lowers it. */
export function HoldsBell({ onDark = false }: { onDark?: boolean }) {
  const { t, lang } = useApp();
  const [open, setOpen] = useState(false);
  const [, forceTick] = useState(0);
  useEffect(() => {
    const f = () => forceTick((x) => x + 1);
    window.addEventListener(POS_HOLDS_EVENT, f);
    refreshHolds();                       // held sales come from the server, not this browser
    const t = setInterval(refreshHolds, 60000);
    return () => { window.removeEventListener(POS_HOLDS_EVENT, f); clearInterval(t); };
  }, []);
  const holds = posHolds();
  const n = holds.length;
  const when = (ts: number) => { try { return new Date(ts).toLocaleTimeString(lang === "ar" ? "ar-EG" : "en-GB", { hour: "2-digit", minute: "2-digit" }); } catch { return ""; } };
  const money = (v: number) => v.toLocaleString("en-US", { maximumFractionDigits: 2 });
  const resume = (id: string) => { try { sessionStorage.setItem("mam_resume_hold", id); } catch {} setOpen(false); window.location.href = "/sales"; };
  return (<div className="relative">
    <button onClick={() => setOpen(!open)} data-holds-bell title={t("الفواتير المعلّقة", "Held invoices")} aria-label="held-invoices" className={cx("relative grid h-8 w-8 place-items-center rounded-full border", onDark ? "border-white/20 bg-white/10 text-white" : "border-white bg-white/80 text-ink")} style={onDark ? undefined : { boxShadow: "0 8px 20px -8px rgba(79,70,229,.45), inset 0 2px 0 #fff" }}>
      <svg viewBox="0 0 24 24" className="h-[17px] w-[17px]" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M6 9a6 6 0 0112 0c0 6 2 7 2 7H4s2-1 2-7M10 20a2 2 0 004 0" /></svg>
      {n > 0 && <span data-holds-bell-count className="absolute -end-1 -top-1 grid h-4 min-w-4 place-items-center rounded-full bg-[#dc2626] px-1 text-[9px] font-bold text-white">{n > 99 ? "99+" : n}</span>}</button>
    {open && <><div className="fixed inset-0 z-40" onClick={() => setOpen(false)} />
      <div dir={lang === "ar" ? "rtl" : "ltr"} data-holds-bell-panel className="absolute end-0 top-10 z-50 w-80 max-w-[90vw] space-y-2 rounded-2xl border border-line bg-panel p-3 text-ink shadow-xl">
        <div className="flex items-center justify-between"><span className="text-xs font-black text-mute">{t("الفواتير المعلّقة", "Held invoices")}</span><span className="num text-xs font-black text-accent">{n}</span></div>
        {n === 0 && <div data-holds-empty className="p-3 text-center text-sm text-mute">{t("مفيش فواتير معلّقة", "No held invoices")}</div>}
        {holds.slice(0, 8).map((h: any) => (
          <div key={h.id} data-holds-item className="flex items-center gap-2 rounded-lg bg-panel2 px-2 py-1.5">
            <button type="button" data-holds-resume onClick={() => resume(h.id)} className="min-w-0 flex-1 text-start">
              <div className="truncate text-[13px] font-black">{h.customerName || t("بدون عميل", "No customer")}</div>
              <div className="text-[11px] font-bold text-mute"><span className="num">{money(holdTotal(h))}</span> · <span className="num">{when(h.ts)}</span></div>
            </button>
            <button type="button" data-holds-cancel title={t("إلغاء الفاتورة", "Cancel invoice")} onClick={() => { cancelHold(h.id); }} className="shrink-0 rounded-lg border border-line px-2 py-1 text-xs font-black text-bad">{t("إلغاء", "Cancel")}</button>
          </div>))}
        {n > 8 && <div className="text-center text-xs font-bold text-mute">{t(`وأكتر (${n - 8})`, `and ${n - 8} more`)}</div>}
      </div></>}
  </div>);
}



export function SalesBell({ onDark = false }: { onDark?: boolean }) {
  const { t, me, lang } = useApp();
  const [open, setOpen] = useState(false);
  const [, forceTick] = useState(0);
  useEffect(() => { const f = () => forceTick((x) => x + 1); window.addEventListener("mam-sales-alerts", f); return () => window.removeEventListener("mam-sales-alerts", f); }, []);
  const items = salesAlerts(me?.id);
  const read = salesRead(me?.id);
  const unread = items.filter((x) => !read.includes(x.id));
  const when = (ts: number) => { try { return new Date(ts).toLocaleTimeString(lang === "ar" ? "ar-EG" : "en-GB", { hour: "2-digit", minute: "2-digit" }); } catch { return ""; } };
  const toggle = () => { const next = !open; setOpen(next); if (next) markSalesRead(items.map((x) => x.id), me?.id); };
  return (<div className="relative">
    <button onClick={toggle} data-sales-bell title={t("إشعارات المبيعات", "Sales notifications")} aria-label="sales-alerts" className={cx("relative grid h-8 w-8 place-items-center rounded-full border", onDark ? "border-white/20 bg-white/10 text-white" : "border-white bg-white/80 text-ink")} style={onDark ? undefined : { boxShadow: "0 8px 20px -8px rgba(79,70,229,.45), inset 0 2px 0 #fff" }}>
      <svg viewBox="0 0 24 24" className="h-[17px] w-[17px]" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M6 3h12v18l-3-2-3 2-3-2-3 2V3z" /><path d="M9.5 8h5M9.5 12h5" /></svg>
      {unread.length > 0 && <span data-sales-bell-count className="absolute -end-1 -top-1 grid h-4 min-w-4 place-items-center rounded-full bg-[#dc2626] px-1 text-[9px] font-bold text-white">{unread.length > 99 ? "99+" : unread.length}</span>}</button>
    {open && <><div className="fixed inset-0 z-40" onClick={() => setOpen(false)} />
      <div dir={lang === "ar" ? "rtl" : "ltr"} data-sales-bell-panel className="absolute end-0 top-10 z-50 w-80 max-w-[90vw] space-y-2 rounded-2xl border border-line bg-panel p-3 text-ink shadow-xl">
        <div className="text-xs font-black text-mute">{t("إشعارات المبيعات", "Sales notifications")}</div>
        {items.length === 0 && <div data-sales-empty className="p-3 text-center text-sm text-mute">{t("مفيش إشعارات مبيعات جديدة", "No new sales notifications")}</div>}
        {items.slice(0, 8).map((x) => (
          <Link key={x.id} href={`/sales?hold=${x.id}`} onClick={() => { markSalesRead([x.id], me?.id); setOpen(false); }} data-sales-item className="flex items-center justify-between gap-2 rounded-lg bg-panel2 px-3 py-2 text-sm">
            <span className="truncate font-bold">{t("فاتورة معلقة", "Held invoice")} <span className="num">{x.number}</span></span>
            <span className="flex shrink-0 items-center gap-2"><span className="num font-black text-accent">{x.total.toLocaleString("en-US", { maximumFractionDigits: 2 })}</span><span className="num text-[11px] text-mute">{when(x.ts)}</span></span>
          </Link>))}
      </div></>}
  </div>);
}

function goBack(router: ReturnType<typeof useRouter>) {
  const go = () => { if (typeof window !== "undefined" && window.history.length > 1) router.back(); else router.push("/"); };
  if (requestLeave(go)) return;  // the screen we are leaving holds unsaved work and asks first
  go();
}
/** Fixed back button that sits beside the Mahal wordmark in the top bar, on every screen.
 *  It never moves between screens and never disappears: on home there is nowhere to go back to,
 *  so it stays visible but inert (dimmed) instead of vanishing and shifting the header. */
export function HeaderBack() {
  const { t, lang } = useApp(); const router = useRouter(); const path = usePathname();
  const [hist, setHist] = useState(0);
  useEffect(() => { setHist(typeof window !== "undefined" ? window.history.length : 0); }, [path]);
  const inert = path === "/" || hist <= 1;
  const d = lang === "ar" ? "M9.5 5.5l7 6.5-7 6.5" : "M14.5 5.5l-7 6.5 7 6.5";
  return (
    <button type="button" data-header-back aria-label={t("رجوع", "Back")} title={t("رجوع (Alt + ←)", "Back (Alt + Left)")}
      aria-disabled={inert || undefined} onClick={() => { if (!inert) goBack(router); }}
      className={cx("grid h-9 w-9 shrink-0 place-items-center rounded-xl border", inert ? "cursor-default border-white/10 bg-white/5 text-white/30" : "border-white/25 bg-white/15 text-white hover:bg-white/25")}>
      <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>
    </button>);
}

export function BackButton({ onDark }: { onDark?: boolean }) {
  const { t, lang } = useApp(); const router = useRouter(); const path = usePathname();
  if (path === "/") return null;
  return (<button onClick={() => goBack(router)} aria-label="back" title={t("رجوع (Alt + ←)", "Back (Alt + Left)")}
    className={cx("grid h-8 w-8 shrink-0 place-items-center rounded-full text-[15px] font-extrabold", onDark ? "bg-panel2 text-ink hover:border-accent border border-line" : "border border-line bg-panel text-ink hover:border-accent")}>
    <span className="leading-none">{lang === "ar" ? "→" : "←"}</span></button>);
}

/** الوحدة المختارة: القايمة الجانبية بتتغيّر عليها (شاشة الوحدة بتحل مكان الشاشة العامة). */
export function useModuleProfile() {
  const [p, setP] = useState<{ type: string; name_ar: string; nav: { href: string; ar: string; en: string; icon: string; perm?: string }[] } | null>(null);
  useEffect(() => {
    let live = true;
    api<{ type: string; name_ar: string; nav: any[] }>("modules/profile")
      .then((r) => { if (live) setP({ type: r.type, name_ar: r.name_ar, nav: r.nav ?? [] }); })
      .catch(() => { if (live) setP(null); });
    return () => { live = false; };
  }, []);
  return p;
}

/** The rail for the chosen activity: exactly the screens the server sends, in its order.
 *
 * اللي بيختار نشاط مابيشوفش غير شغل النشاط ده + الشاشات المشتركة اللي السيرفر بيبعتها معاه.
 * «عام» بيرجّع قايمة فاضية، وساعتها بنرجع للقايمة الكاملة زي الأول. */
export function navForProfile<T extends { href: string; ar: string; en: string; icon: string; perm: string; module?: string; feature?: string }>(
  nav: T[], mods: { enabled: (k: string) => boolean }, profile: { type: string; nav: { href: string; ar: string; en: string; icon: string; perm?: string }[] } | null,
  can: (p: string) => boolean, feats?: { enabled: (k: string) => boolean }): T[] {
  const base = nav.filter((i) => (!i.perm || can(i.perm)) && (!i.module || mods.enabled(i.module))
    && (!i.feature || !feats || feats.enabled(i.feature)));
  // تسميات معدّلة بقرار سلطان (٢٦ ديسمبر): «قائمة السيارات» بدل «السيارات (قائمة العربيات)»
  const RENAME: Record<string, string> = { "/cars": "قائمة السيارات" };
  if (!profile || !profile.nav.length) return base;
  const out: T[] = [];
  for (const n of profile.nav) {
    const known = base.find((b) => b.href === n.href);
    const perm = n.perm ?? known?.perm ?? "";
    if (perm && !can(perm)) continue;
    if (known) out.push({ ...known, ar: RENAME[n.href] ?? n.ar, en: n.en, icon: n.icon });
    else out.push(n as unknown as T);   // شاشة النشاط مش في القايمة العامة (زي شراء عربية)
  }
  // «اسأل البرنامج» شاشة أساسية في كل نشاط (قراءة فقط) — مش شاشة نشاط، فبتتضاف بعد قايمة النشاط.
  // «النظرة العامة» بتفضل تحت الرئيسية على طول (قرار سلطان ٢٦ ديسمبر)
  const ov = base.find((b) => b.href === "/overview");
  if (ov && !out.some((o) => o.href === "/overview")) out.splice(1, 0, ov);
  const ask = base.find((b) => b.href === "/ask");
  if (ask && !out.some((o) => o.href === "/ask")) out.push(ask);
  return out;
}

function NavSearch() {
  const { t, lang, can } = useApp();
  const mods = useModules();
  const feats = useFeatures();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const items = navForProfile(NAV, mods, useModuleProfile(), can, feats);
  const hit = q.trim() ? items.filter((i) => i.ar.includes(q.trim()) || i.en.toLowerCase().includes(q.trim().toLowerCase())).slice(0, 8) : [];
  const go = (href: string) => { setQ(""); setOpen(false); router.push(href); };
  // The bar is a button, not an input, so the page keeps its own inputs (scanner boxes, tests).
  return <>
    <button type="button" onClick={() => setOpen(true)} aria-label={t("بحث في النظام", "Search the system")}
      className="flex h-[38px] w-full items-center gap-2 rounded-full border border-line bg-panel px-4 text-[13.5px] font-bold text-mute hover:border-accent">
      <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
      <span className="truncate">{t("بحث في النظام ...", "Search the system ...")}</span>
    </button>
    {open && <div className="fixed inset-0 z-[70] bg-black/50 p-4" onClick={() => setOpen(false)}>
      <div className="mx-auto mt-24 w-full max-w-xl overflow-hidden rounded-2xl border border-line bg-panel shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-2 border-b border-line px-4 py-3">
          <svg viewBox="0 0 24 24" className="h-5 w-5 text-mute" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
          <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} aria-label={t("بحث في النظام", "Search the system")} placeholder={t("اكتب اسم الشاشة ...", "Type a screen name ...")} className="w-full bg-transparent text-[15px] font-bold text-ink outline-none" />
          <button onClick={() => setOpen(false)} className="text-xl leading-none text-mute">×</button>
        </div>
        <div className="max-h-72 overflow-y-auto p-2">
          {hit.length === 0 && <div className="p-3 text-center text-sm text-mute">{q.trim() ? t("مفيش نتيجة", "No match") : t("اكتب واختار الشاشة", "Type and pick a screen")}</div>}
          {hit.map((i) => <button key={i.href} onClick={() => go(i.href)} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-start text-[14px] font-bold text-ink hover:bg-panel2"><AppIcon href={i.href} name={i.icon} size={20} />{lang === "ar" ? i.ar : i.en}</button>)}
        </div>
      </div>
    </div>}
  </>;
}

export default function Shell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const brand = useBrand();
  const { t, lang, setLang, me, can, company, warehouses, warehousesError, warehousesReady, warehouseId, setWarehouseId, theme, setTheme } = useApp();
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const [hide, setHide] = useState(false);
  // The expenses section is drawn edge to edge like the approved design: its own sub-sidebar
  // replaces the main one. A small button brings the main menu back.
  const [peek, setPeek] = useState(false);
  const [um, setUm] = useState(false);
  useEffect(() => { try { setHide(localStorage.getItem("mam_side_hidden") === "1"); } catch {} }, []);
  // The business-type question is asked once per install, right after sign-in. It is shown even to
  // an install that already has a type: its current type is pre-marked, so confirming it changes
  // nothing. After it is answered once, it never comes back.
  useEffect(() => {
    let live = true;
    void (async () => {
      try {
        const r = await api<{ seen: boolean; repick: boolean; current?: string; enabled?: string[] }>("modules/business-type");
        /* شاشة النشاط بتتفرض على المدير بس لما الوحدة مش مفعّلة فعلاً. لو النشاط مفعّل
           (تنصيب نضيف اتظبط أوتوماتيك) مفيش أي توجيه قسري — مفيش لوب يمنع فتح الشاشات. */
        const usable = !!r.current && (r.enabled ?? []).includes(r.current);
        if ((!r.seen || r.repick) && !usable && (me?.is_superuser || can("modules.update")) && !path.startsWith("/welcome")) {
          router.replace("/welcome");
        }
      } catch { /* offline or not signed in yet: the page still works */ }
    })();
    return () => { live = false; };
  }, [path, router]);
  useEffect(() => { document.documentElement.dataset.sideHidden = hide ? "1" : "0"; }, [hide]);
  /* Ctrl+D زي الإكسل: قيمة الخانة اللي فوقها تنزل فيها. شغال في أي جدول إدخال في البرنامج.
     بنكتب القيمة بالسيتر الأصلي وبنبعت حدث input عشان React يحس بالتغيير ويحدّث الإجماليات. */
  useEffect(() => {
    const setVal = (el: HTMLInputElement | HTMLTextAreaElement, v: string) => {
      const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      const setter = Object.getOwnPropertyDescriptor(proto, "value")?.set;
      setter?.call(el, v);
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    };
    const onKey = (e: KeyboardEvent) => {
      if (!e.ctrlKey || e.altKey || e.metaKey) return;
      // e.key بيتغيّر مع لغة الكيبورد (عربي = "ي" أو حرف تاني)، فبنقرا الكود الفيزيائي
      // e.code = "KeyD" — الاختصار بيشتغل مهما كانت لغة الكيبورد.
      const isD = e.code === "KeyD" || (e.key || "").toLowerCase() === "d" || (e.key || "").toLowerCase() === "ي";
      if (!isD) return;
      const el = document.activeElement as HTMLInputElement | null;
      if (!el || !/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName)) return;
      const cell = el.closest("td");
      const row = cell?.parentElement as HTMLTableRowElement | null;
      if (!cell || !row || row.tagName !== "TR") return;
      const prev = row.previousElementSibling as HTMLTableRowElement | null;
      if (!prev || prev.tagName !== "TR") return;
      const idx = Array.prototype.indexOf.call(row.children, cell);
      const srcCell = prev.children[idx] as HTMLElement | undefined;
      if (!srcCell) return;
      // الخانة ممكن يكون فيها أكتر من input (اسم عربي واسم إنجليزي مثلاً). بنطابق بالترتيب
      // وننزّل الاتنين مع بعض — مش أول input بس.
      const fields = (c: HTMLElement) => Array.from(c.querySelectorAll("input,textarea,select"))
        .filter((n) => !["checkbox", "radio", "button", "submit", "file"].includes((n as HTMLInputElement).type || ""));
      const mine = fields(cell);
      const theirs = fields(srcCell);
      if (!mine.length || !theirs.length) return;
      const at = Math.max(0, mine.indexOf(el as any));
      const pairs: [Element, Element][] = [];
      for (let k = 0; k < mine.length; k++) {
        const t = mine[k], srcEl = theirs[k] ?? theirs[0];
        if (srcEl) pairs.push([t, srcEl]);
      }
      if (!pairs.some(([t]) => t === el)) {   // لو التركيز مش على input جوه الخانة، ناخد الأول
        const srcEl = theirs[at] ?? theirs[0];
        if (srcEl) pairs.push([el, srcEl]);
      }
      const hasValue = pairs.some(([, srcEl]) => String((srcEl as HTMLInputElement).value ?? "").trim() !== "");
      if (!hasValue) { e.preventDefault(); return; }   // الخانة اللي فوق فاضية: مفيش حاجة تتنزّل
      e.preventDefault();
      for (const [t, srcEl] of pairs) {
        const v = String((srcEl as HTMLInputElement).value ?? "");
        if (v.trim() === "") continue;   // الخانة الفاضية فوق مبتمسحش اللي تحت
        setVal(t as HTMLInputElement, v);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);
  const [blocked, setBlocked] = useState<string | null>(null);
  const compact = path.startsWith("/expenses");
  const hideNow = hide || (compact && !peek);
  const toggleSide = () => { const v = !hide; setHide(v); try { localStorage.setItem("mam_side_hidden", v ? "1" : "0"); } catch {} };
  const mods = useModules();
  const feats = useFeatures();
  const profile = useModuleProfile();
  // بعد اختيار النشاط، الشاشات المسموحة هي شاشات النشاط بس. أي مسار تاني (كتابته في العنوان،
  // أو لينك قديم محفوظ) بيرجع للرئيسية — يعني مفيش شاشة نشاط تاني بتتفتح من جوه البرنامج.
  useEffect(() => {
    if (!profile || !profile.nav.length || path === "/welcome") return;
    // «النظرة العامة» شاشة أساسية زي «اسأل البرنامج» — مش شاشة نشاط فمش بتتقفل بالقايمة
    const allowed = path === "/ask" || path === "/overview" || profile.nav.some((n) => path === n.href || path.startsWith(n.href + "/"));
    // التحويل الصامت كان بيخلي المستخدم يدوس لينك ويرجع الرئيسية من غير أي تفسير.
    // دلوقتي بنعرض رسالة عربي واضحة تقول الشاشة مش من شاشات النشاط الحالي.
    setBlocked(allowed ? null : path);
  }, [profile, path]);

  const items = navForProfile(NAV, mods, profile, can, feats);
  const dark = (() => { const h = theme.bg.replace("#", ""); const n = parseInt(h.slice(0, 6), 16); return ((n >> 16) * 0.299 + ((n >> 8) & 255) * 0.587 + (n & 255) * 0.114) / 255 < 0.5; })();
  // light mode: repaint any white label left sitting on a light surface (see lib/inkfix)
  useEffect(() => { if (dark) return; return watchLightInk(); }, [dark, path]);
  // tables answer the wheel and the arrow keys (see lib/tableNav)
  useEffect(() => mountTableNav(), []);
  // every table head lines up with the cells under it (see lib/tableHeads)
  useEffect(() => watchTableHeads(), [path]);
  const low = useAsync<any>(() => (can("reports.view") && warehouseId ? api("reports/low-stock", { query: { warehouse_id: warehouseId } }) : Promise.resolve(null)), [me?.id, warehouseId]);
  async function logout() {
    // الخروج مايتعلّقش على طلب واحد: لو النداء اتأخر أو فشل، بنروح لصفحة الدخول برضه
    // وبنسيب الميدلوير يشوف الكوكي. المستخدم مش هيفضل محبوس جوه البرنامج.
    try { await Promise.race([fetch("/api/session/logout", { method: "POST", headers: { "x-mam-client": "web" } }),
                              new Promise((r) => setTimeout(r, 2500))]); } catch {}
    try { localStorage.removeItem("mam_wh"); } catch {}
    location.replace("/login");
  }
  // entry that owns the open screen: the longest matching href, so /cars/report does not also light /cars
  const activeHref = items.reduce((best, i) => {
    const hit = i.href === "/" ? path === "/" : (path === i.href || path.startsWith(i.href + "/"));
    if (!hit) return best;
    return best && best.length >= i.href.length ? best : i.href;
  }, "");
  const nav = (
    <nav className="flex flex-col gap-0">
      {items.map((i) => {
        const on = i.href === activeHref;
        return <Link key={i.href} href={i.href} onClick={() => { setOpen(false); setPeek(false); }}
          className={cx("flex items-center gap-2.5 rounded-xl px-2.5 py-1 text-[14.5px] font-bold", on ? "" : "text-ink/80 hover:bg-panel2")} style={on ? { minHeight: 42, background: "linear-gradient(90deg, rgb(var(--accent)) 0%, color-mix(in srgb, rgb(var(--accent)) 74%, #000) 100%)", color: "rgb(var(--accentink))", boxShadow: "0 10px 22px -16px rgba(249,115,22,.8), inset 0 1px 0 rgba(255,255,255,.2)" } : { minHeight: 42 }}>
          {/* r297: أيقونات التطبيق الجديدة (مربع ملوّن + شكل أبيض) في القائمة الجانبية كمان */}
          <span data-side-icon className="grid h-7 w-7 shrink-0 place-items-center"><AppIcon href={i.href} name={i.icon} size={26} /></span><span className="truncate leading-tight">{lang === "ar" ? i.ar : i.en}</span></Link>;
      })}
    </nav>);
  useEffect(() => { // keep a short error log for diagnostics (shown on the /diag page)
    const add = (m: string) => { try { const a = JSON.parse(sessionStorage.getItem("mam_errlog") || "[]"); a.push(new Date().toISOString().slice(11, 19) + " " + m.slice(0, 300)); sessionStorage.setItem("mam_errlog", JSON.stringify(a.slice(-20))); } catch {} };
    const e1 = (e: ErrorEvent) => add("error: " + e.message + " @" + String(e.filename || "").split("/").pop() + ":" + e.lineno);
    const e2 = (e: PromiseRejectionEvent) => add("rejection: " + String((e.reason && (e.reason.message || e.reason)) || ""));
    window.addEventListener("error", e1); window.addEventListener("unhandledrejection", e2);
    return () => { window.removeEventListener("error", e1); window.removeEventListener("unhandledrejection", e2); };
  }, []);
  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.shiftKey && (e.code === "KeyD" || e.key === "D" || e.key === "d")) { e.preventDefault(); router.push("/diag"); return; }
      if (path === "/") return;
      const el = e.target as HTMLElement | null; const typing = !!el && (/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable);
      if (e.altKey && e.key === "ArrowLeft") { e.preventDefault(); goBack(router); return; }
      // Esc goes back only when nothing else would use it: no open dialog, not typing.
      if (e.key === "Escape" && !typing && !document.querySelector("[role=dialog]")) goBack(router);
    };
    window.addEventListener("keydown", f); return () => window.removeEventListener("keydown", f);
  }, [path, router]);
  const lc = low.data?.count ?? 0;
  const tabs = <TabBoundary><Suspense fallback={null}><TabBar /></Suspense></TabBoundary>;

  // شريط التابات مش بيتعرض على الرئيسية: صفحة البداية مش محتاجة تاب، وكان بياخد 44px فوق
  // الهيدر ويبان زي هيدر مكرر. بيتعرض في الشاشات اللي بتتفتح في تابات فعلًا.
  // الرئيسية زي أي شاشة: شريط التابات (و«+») بيظهر فيها كمان — قرار سلطان ٢٦ ديسمبر
  const showTabs = path !== "/welcome" && path !== "/treasury" && !path.startsWith("/expenses");
  const top = showTabs ? "top-11" : "top-0";
  if (blocked) return (
    <div className="grid min-h-screen place-items-center bg-bg p-6" data-screen-blocked>
      <div className="w-full max-w-md rounded-2xl border border-line bg-panel p-6 text-center shadow-card">
        <div className="text-[17px] font-black text-ink">
          {t(`الشاشة دي مش متاحة لنشاط ${profile?.name_ar || "البرنامج"}`, `This screen is not available for ${profile?.name_ar || "this activity"}`)}
        </div>
        <p className="mt-2 text-[13px] font-bold leading-6 text-mute">
          {t("الشاشة اللي فتحتها مش من شاشات نشاطك الحالي، فمش هتفتح. اختار شاشة من القايمة الجانبية.",
             "The screen you opened is not part of your current activity, so it will not open. Pick a screen from the sidebar.")}
        </p>
        <button onClick={() => router.replace("/")} data-blocked-home
          className="mt-4 w-full rounded-xl bg-accent px-4 py-2.5 text-[14px] font-extrabold text-accentink">
          {t("الرجوع للرئيسية", "Back to home")}
        </button>
      </div>
    </div>);
  if (path === "/welcome") return <>{children}</>; // أول تشغيل: شاشة مستقلة بلا قايمة ولا شريط — التصميم المعتمد
  if (path === "/sales" || path === "/purchases") return <>{tabs}<ScreenArrange screen={path} hostId="pos-cf-controls" />{children}</>; // the point of sale is full screen with its own top bar
  return (<>{showTabs ? tabs : null}
    <div className={cx("flex", showTabs ? "min-h-[calc(100vh-2.75rem)]" : "min-h-screen")}>
      <aside data-side data-sidebar className={cx(cx("noprint fixed inset-y-0 start-0 z-40 w-[264px] shrink-0 flex-col overflow-hidden p-3 lg:sticky lg:h-[calc(100vh-2.75rem)]", top), hideNow ? "lg:hidden" : "lg:flex", open ? "flex" : "hidden")}>
        <div data-side-scroll className="-mx-1 min-h-0 flex-1 overflow-y-auto overscroll-contain px-1 pb-6" style={{ scrollbarColor: "rgb(var(--line)) transparent" }}>{nav}</div>
        <div className="relative z-10 shrink-0 space-y-2 border-t border-line bg-[rgb(var(--bg))] pt-2.5">
          <button onClick={logout} className="flex w-full items-center gap-3 rounded-xl border border-line bg-panel2 px-3.5 py-2 text-[15px] font-bold text-ink hover:border-accent"><svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M12 3v8M7 6.5a7.5 7.5 0 1010 0" /></svg><span className="flex-1">{t("الخروج", "Exit")}</span></button>
          <button onClick={logout} data-switch-user className="flex w-full items-center gap-3 rounded-xl border border-line bg-panel2 px-3.5 py-2 text-[15px] font-bold text-ink hover:border-accent"><svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20c0-3.5 3-5.5 6.5-5.5s6.5 2 6.5 5.5M18 5v5M15.5 7.5h5" /></svg><span className="flex-1">{t("تغيير المستخدم", "Switch user")}</span></button>
          <div className="rounded-xl border border-line bg-panel2/60 px-2.5 py-2 text-center">
            <div className="text-[11.5px] font-semibold leading-5 text-mute"><><div dir="ltr">Developed by {brand.developer}</div><div className="num text-[11px] font-bold text-mute" data-app-version>{BUILD}</div><div>{lang === "ar" ? "جميع الحقوق محفوظة" : "All rights reserved"} © <span dir="ltr">2027</span></div></></div>
            <div data-build title={"Build " + BUILD} className="text-center text-[11.5px] font-semibold leading-5 text-mute">تحديث {UPDATE_NO}</div></div>
        </div>
      </aside>
      {open && <div className="fixed inset-0 z-30 bg-black/50 lg:hidden" onClick={() => setOpen(false)} />}
      {compact && peek && <div className="fixed inset-0 z-30 bg-black/40" onClick={() => setPeek(false)} />}
      {compact && !peek && <button onClick={() => setPeek(true)} data-side-peek aria-label="menu"
        className="noprint fixed bottom-3 start-3 z-40 flex h-9 items-center gap-1.5 rounded-full border border-line bg-panel/95 px-3 text-[12px] font-bold text-ink shadow-lg">
        <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><path d="M4 7h16M4 12h16M4 17h16" /></svg>
        {t("القائمة", "Menu")}</button>}
      <div className="min-w-0 flex-1">
        <header data-topbar className={cx("noprint sticky z-20 flex h-[62px] items-center gap-2 px-3", top)}>
          <div className="flex shrink-0 items-center gap-1.5">
            <button className="grid h-9 w-9 place-items-center rounded-lg text-ink hover:bg-panel2 lg:hidden" onClick={() => setOpen(true)} aria-label="menu"><svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><path d="M4 7h16M4 12h16M4 17h16" /></svg></button>
            <button data-side-toggle onClick={toggleSide} aria-pressed={hide} title={hide ? t("إظهار القائمة", "Show menu") : t("إخفاء القائمة", "Hide menu")} className="hidden h-9 w-9 place-items-center rounded-lg text-ink hover:bg-panel2 lg:grid"><svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><path d="M4 7h16M4 12h16M4 17h16" /></svg></button>
            <Link href="/" aria-label="home" className="ps-1"><HeaderBrand height={34} dark={dark} /></Link>
            <HeaderBack />
          </div>
          <div className="mx-auto hidden w-full max-w-[560px] px-2 md:block"><NavSearch /></div>
          <div className="flex shrink-0 items-center gap-1.5">
            <LanStatus />
            <div className="relative">
              <button onClick={() => setUm(!um)} className="flex h-8 items-center gap-1.5 rounded-full border border-line bg-panel2 pe-2 ps-1 text-[12px] font-bold text-ink hover:border-accent">
                <span className="grid h-6 w-6 place-items-center overflow-hidden rounded-full bg-panel2">{ICONS3D.suit ? <img src={ICONS3D.suit} alt="" className="h-5 w-5 object-contain" /> : null}</span>
                <span dir="auto" data-me-name>{whoAmI(me, lang).name}</span><span data-me-role className="sr-only">{whoAmI(me, lang).role}</span></button>
              {um && <><div className="fixed inset-0 z-40" onClick={() => setUm(false)} /><div className="absolute end-0 top-11 z-50 w-56 space-y-1 rounded-2xl border border-line bg-panel p-2 text-sm font-bold text-ink shadow-xl">
                <button onClick={() => setLang(lang === "ar" ? "en" : "ar")} className="block w-full rounded-lg px-3 py-2 text-start hover:bg-panel2">{lang === "ar" ? "English" : "عربي"}</button>
                <button onClick={logout} className="block w-full rounded-lg px-3 py-2 text-start hover:bg-panel2">{t("تسجيل الخروج", "Sign out")}</button></div></>}
            </div>
            {warehouses.length > 0 && <select value={warehouseId ?? ""} onChange={(e) => setWarehouseId(Number(e.target.value))}
              className={cx("hidden h-8 max-w-[9rem] rounded-full border px-2.5 text-[12px] font-bold lg:block", dark ? "border-white/20 bg-white/10 text-white" : "border-line bg-panel2 text-ink")} aria-label={t("المخزن", "Warehouse")}>
              {warehouses.map((w) => <option key={w.id} value={w.id} className="text-ink">{w.name}</option>)}</select>}
            <button type="button" data-lang-switch onClick={() => setLang(lang === "ar" ? "en" : "ar")} title={t("English", "عربي")} aria-label="language" className={cx("grid h-8 w-8 place-items-center rounded-full text-[11px] font-black", dark ? "bg-white/10 text-white hover:bg-white/20" : "border border-line bg-panel2 text-ink hover:border-accent")}>{lang === "ar" ? "EN" : "ع"}</button>
            <ThemeToggle />
            <Link href="/settings" aria-label="settings" className="grid h-8 w-8 place-items-center rounded-full bg-panel2 text-ink hover:border-accent border border-line"><svg viewBox="0 0 24 24" className="h-[17px] w-[17px]" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="3.2" /><path d="M19.4 15a1.6 1.6 0 00.3 1.8l.1.1a2 2 0 11-2.8 2.8l-.1-.1a1.6 1.6 0 00-1.8-.3 1.6 1.6 0 00-1 1.5V21a2 2 0 11-4 0v-.1a1.6 1.6 0 00-1-1.5 1.6 1.6 0 00-1.8.3l-.1.1a2 2 0 11-2.8-2.8l.1-.1a1.6 1.6 0 00.3-1.8 1.6 1.6 0 00-1.5-1H3a2 2 0 110-4h.1a1.6 1.6 0 001.5-1 1.6 1.6 0 00-.3-1.8l-.1-.1a2 2 0 112.8-2.8l.1.1a1.6 1.6 0 001.8.3H9a1.6 1.6 0 001-1.5V3a2 2 0 114 0v.1a1.6 1.6 0 001 1.5 1.6 1.6 0 001.8-.3l.1-.1a2 2 0 112.8 2.8l-.1.1a1.6 1.6 0 00-.3 1.8V9a1.6 1.6 0 001.5 1H21a2 2 0 110 4h-.1a1.6 1.6 0 00-1.5 1z" /></svg></Link>
            <SalesBell onDark={dark} /><BellLink onDark={dark} />
          </div>
        </header>
        <main>
          {/* مفيش مخزن متحدد = مفيش أرقام. بنقولها بالاسم بدل ما الشاشات تعرض صفر مضلل. */}
          {!warehouseId && warehousesReady && (
            <div data-need-warehouse className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-accent/40 bg-accent/10 px-3 py-2 text-[12.5px] font-bold text-ink">
              {warehouses.length > 0 ? (
                <>
                  <span>{t("اختار المخزن الأول عشان الأرقام تبان — الأرقام اللي تحت مش محسوبة على مخزن.", "Pick a warehouse first - the figures below are not counted for any warehouse.")}</span>
                  <select value="" onChange={(e) => setWarehouseId(Number(e.target.value))} aria-label={t("اختار المخزن", "Pick a warehouse")}
                    className="rounded-lg border border-line bg-panel px-2 py-1 text-[12.5px] font-bold text-ink">
                    <option value="">{t("اختار المخزن...", "Pick a warehouse...")}</option>
                    {warehouses.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
                  </select>
                </>
              ) : (
                <span data-wh-problem>
                  {warehousesError && warehousesError.startsWith("error:")
                    ? t("مش قادر أقرا المخازن دلوقتي — جرّب تحديث الصفحة. المخزن مش بالضرورة ناقص.",
                        "Could not read the warehouses right now - try reloading. The warehouse is not necessarily missing.")
                    : t("مفيش مخزن مفعّل في الشركة — اعمل مخزن من الإعدادات، وبعدها الأرقام هتظهر.",
                        "No active warehouse in the company - create one in settings, then the figures appear.")}
                  <a href="/settings" data-wh-settings className="ms-2 rounded-lg bg-accent px-2 py-1 text-[11.5px] font-black text-accentink">
                    {t("افتح الإعدادات", "Open settings")}
                  </a>
                </span>
              )}
            </div>
          )}
          {children}
        </main>
      </div>
    </div></>
  );
}
