"use client";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Component, useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { useApp } from "@/lib/ctx";
import { cx } from "./ui";
import { requestLeave } from "@/lib/leaveGuard";

type Tab = { id: string; kind: "pos" | "page"; path: string; no?: number };
type Store = { tabs: Tab[]; active: string; seq: number; posNo: number };
const KEY = "mam_tabs";
const NAMES: Record<string, [string, string]> = {
  "/": ["الرئيسية", "Home"], "/purchases": ["المشتريات", "Purchases"], "/products": ["المنتجات", "Products"], "/barcodes": ["الباركود", "Barcodes"], "/inventory": ["المخزون", "Stock"],
  "/invoices": ["الفواتير", "Invoices"], "/exchange": ["استبدال", "Exchange"], "/returns": ["المرتجعات", "Returns"], "/people": ["العملاء والموردين", "People"], "/credit": ["الآجل", "Credit"],
  "/expenses": ["المصروفات", "Expenses"], "/collect": ["قبض", "Collect"], "/adjust": ["تسوية مخزن", "Adjustment"], "/quote": ["عرض أسعار", "Quotation"], "/reports": ["التقارير", "Reports"], "/sales-report": ["الفواتير والأرباح", "Sales & profit"], "/orders": ["أوامر الشراء", "Orders"], "/shift": ["إقفال الوردية", "Shift"], "/accounting": ["الحسابات", "Accounting"],
  "/stocktake": ["الجرد", "Stocktake"], "/scanner-count": ["جرد الماسح الضوئي", "Scanner count"], "/assets": ["الأصول", "Assets"], "/hrx": ["الحضور والمرتبات", "Payroll"], "/import-export": ["استيراد وتصدير", "Import/Export"], "/admin": ["الإدارة", "Admin"], "/hr": ["الموارد البشرية", "HR"], "/settings": ["الإعدادات", "Settings"], "/clothing": ["الملابس", "Clothing"], "/cars": ["قايمة العربيات", "Cars list"], "/cars/report": ["تقرير المعرض", "Showroom report"], "/cars/customers": ["عملاء المعرض", "Showroom customers"], "/cars/stocktake": ["جرد العربيات", "Vehicle stocktake"], "/cars/batches": ["استلام دفعة", "Batch intake"], "/cars/import": ["استيراد وتصدير Excel", "Excel import & export"], "/cars/purchase": ["شراء عربية", "Buy a car"], "/cars/sell": ["بيع عربية", "Sell a car"], "/cars/quotes": ["عروض الأسعار", "Quotations"], "/cars/brokers": ["السماسرة", "Brokers"], "/cars/reserve": ["حجز وعربون", "Reservations"], "/cars/tradein": ["استبدال", "Trade-in"], "/cars/jobs": ["فحص وأوامر شغل", "Inspections & work orders"], "/cars/commissions": ["عمولات السماسرة", "Broker commissions"], "/cars/returns": ["رد الأموال والاسترجاع", "Refunds & buybacks"], "/electronics": ["الإلكترونيات", "Electronics"], "/restaurants": ["المطاعم", "Restaurants"], "/furniture": ["الأثاث", "Furniture"],
};
const load = (): Store | null => { try { const s = sessionStorage.getItem(KEY); return s ? JSON.parse(s) : null; } catch { return null; } };
export const TAB_H = "2.75rem";
let MEM: Store | null = null; // survives a remount of the bar even if sessionStorage is unavailable
export class TabBoundary extends Component<{ children: ReactNode }, { err: string | null }> {
  state = { err: null as string | null };
  static getDerivedStateFromError(e: unknown) { return { err: String((e as Error)?.message ?? e) }; }
  render() { return this.state.err ? <div style={{ height: TAB_H }} className="noprint flex items-center gap-3 bg-panel2 px-3 text-xs font-bold text-white/80"><span>Tabs error: {this.state.err}</span><button className="rounded bg-white/20 px-2 py-1" onClick={() => { try { sessionStorage.removeItem(KEY); } catch {} MEM = null; this.setState({ err: null }); }}>reset tabs</button></div> : this.props.children; }
}

export default function TabBar() {
  const { t } = useApp(); const router = useRouter(); const path = usePathname(); const sp = useSearchParams(); const tid = sp.get("tab") || "";
  const [st, setSt] = useState<Store | null>(null); const stRef = useRef<Store | null>(null);
  const [info, setInfo] = useState<Record<string, { c: number; total: number }>>({});
  const [menu, setMenu] = useState<{ x: number; y: number } | null>(null); const plus = useRef<HTMLButtonElement>(null);
  const commit = useCallback((s: Store) => { stRef.current = s; MEM = s; setSt(s); try { sessionStorage.setItem(KEY, JSON.stringify(s)); } catch {} }, []);
  const mkPos = (s: Store): Tab => ({ id: "p" + (s.seq + 1), kind: "pos", path: "/sales?tab=p" + (s.seq + 1), no: s.posNo + 1 });
  const addPos = (s: Store): Store => { const tb = mkPos(s); return { ...s, tabs: [...s.tabs, tb], seq: s.seq + 1, posNo: s.posNo + 1, active: tb.id }; };

  // follow navigation
  useEffect(() => {
    let s = stRef.current ?? MEM ?? load() ?? { tabs: [], active: "", seq: 0, posNo: 0 };
    const cur = s.tabs.find((x) => x.id === s.active);
    if (path === "/login") return;
    if (path === "/sales") {
      if (tid) {
        let tb = s.tabs.find((x) => x.id === tid);
        if (!tb) { const k = parseInt(tid.replace(/\D/g, "")) || s.seq + 1; tb = { id: tid, kind: "pos", path: "/sales?tab=" + tid, no: s.posNo + 1 }; s = { ...s, tabs: [...s.tabs, tb], seq: Math.max(s.seq, k), posNo: s.posNo + 1 }; }
        s = { ...s, active: tid };
      } else {
        if (cur && cur.kind === "page") { // opening Sales from a page tab turns THIS tab into an invoice: no second tab
          const nid = "p" + (s.seq + 1); const tb: Tab = { id: nid, kind: "pos", path: "/sales?tab=" + nid, no: s.posNo + 1 };
          s = { ...s, tabs: s.tabs.map((x) => (x.id === cur.id ? tb : x)), seq: s.seq + 1, posNo: s.posNo + 1, active: nid }; commit(s); router.replace(tb.path); return;
        }
        const pos = [...s.tabs].reverse().find((x) => x.kind === "pos");
        if (pos) { s = { ...s, active: pos.id }; commit(s); router.replace(pos.path); return; }
        s = addPos(s); commit(s); router.replace(s.tabs.find((x) => x.id === s.active)!.path); return;
      }
    } else {
      const same = s.tabs.find((x) => x.kind === "page" && x.path === path);
      if (cur && cur.kind === "page") {
        s = { ...s, tabs: s.tabs.map((x) => (x.id === cur.id ? { ...x, path } : x)) };
      } else if (same) s = { ...s, active: same.id };
      else { const tb: Tab = { id: "g" + (s.seq + 1), kind: "page", path }; s = { ...s, tabs: [...s.tabs, tb], seq: s.seq + 1, active: tb.id }; }
    }
    commit(s);
  }, [path, tid]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const f = (e: Event) => { const d = (e as CustomEvent).detail; setInfo((p) => ({ ...p, [d.id]: { c: d.c, total: d.total } })); };
    window.addEventListener("mam-pos-info", f); return () => window.removeEventListener("mam-pos-info", f);
  }, []);
  useEffect(() => { // restore badges after reload
    if (!st) return; const o: Record<string, { c: number; total: number }> = {};
    for (const tb of st.tabs) if (tb.kind === "pos") { try { const j = JSON.parse(sessionStorage.getItem("mam_pos_" + tb.id) || "null"); if (j) o[tb.id] = { c: j.lines?.length ?? 0, total: j.total ?? 0 }; } catch {} }
    setInfo((p) => ({ ...o, ...p }));
  }, [st?.tabs.length]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { const f = () => { if (stRef.current) { const s = addPos(stRef.current); commit(s); router.push(s.tabs.find((x) => x.id === s.active)!.path); } }; window.addEventListener("mam-new-pos", f); return () => window.removeEventListener("mam-new-pos", f); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  if (!st) return <div style={{ height: TAB_H }} className="noprint bg-panel2" />;
  /* The screen we are leaving may hold unsaved work: it is asked first and it decides. */
  const guard = (fn: () => void) => { if (requestLeave(fn)) return; fn(); };
  const go = (tb: Tab) => guard(() => { setMenu(null); if (tb.id !== st.active) { commit({ ...stRef.current!, active: tb.id }); router.push(tb.path); } });
  function close(tb: Tab) { guard(() => {
    const i = (info[tb.id]?.c ?? 0);
    if (tb.kind === "pos" && i > 0 && !window.confirm(t("الفاتورة دي فيها أصناف. تقفلها وتمسحها؟", "This invoice has items. Close and discard it?"))) return;
    try { sessionStorage.removeItem("mam_pos_" + tb.id); } catch {}
    let s = stRef.current!; const idx = s.tabs.findIndex((x) => x.id === tb.id); const rest = s.tabs.filter((x) => x.id !== tb.id);
    if (!rest.length) { const h: Tab = { id: "g" + (s.seq + 1), kind: "page", path: "/" }; s = { ...s, tabs: [h], seq: s.seq + 1, active: h.id }; commit(s); router.push("/"); return; }
    if (tb.id === s.active) { const nx = rest[Math.min(idx, rest.length - 1)]; s = { ...s, tabs: rest, active: nx.id }; commit(s); router.push(nx.path); } else commit({ ...s, tabs: rest });
  }); }
  const newPos = () => guard(() => { setMenu(null); const s = addPos(stRef.current!); commit(s); router.push(s.tabs.find((x) => x.id === s.active)!.path); });
  const newPage = () => guard(() => { setMenu(null); const s = stRef.current!; const tb: Tab = { id: "g" + (s.seq + 1), kind: "page", path: "/" }; commit({ ...s, tabs: [...s.tabs, tb], seq: s.seq + 1, active: tb.id }); router.push("/"); });
  const label = (tb: Tab) => (tb.kind === "pos" ? `${t("فاتورة", "Invoice")} ${tb.no ?? ""}` : (NAMES[tb.path.split("?")[0]] ? t(...NAMES[tb.path.split("?")[0]]) : t("صفحة", "Page")));
  return (
    <div data-tabbar style={{ height: TAB_H }} className="noprint sticky top-0 z-50 flex items-end gap-1 bg-panel2 px-2 pt-1.5">
      <div data-tab-row className="flex h-full min-w-0 flex-row items-end gap-1 overflow-x-auto overflow-y-hidden">
        {st.tabs.map((tb) => {
          const on = tb.id === st.active; const inf = info[tb.id];
          return <div key={tb.id} data-tab={tb.kind} data-active={on ? "1" : "0"} className={cx("group flex h-full min-w-[7rem] max-w-[14rem] shrink-0 flex-row items-center gap-1 whitespace-nowrap rounded-t-xl ps-3 pe-1 text-sm font-bold transition", on ? "text-ink" : "bg-white/10 text-white/80 hover:bg-white/20")} style={on ? { background: "rgb(var(--bg))" } : undefined}>
            <button onClick={() => go(tb)} className="flex min-w-0 flex-1 flex-row items-center gap-2 py-1.5">
              <span className="truncate">{label(tb)}</span>
              {tb.kind === "pos" && inf && inf.c > 0 && <span className={cx("num shrink-0 rounded-full px-2 py-0.5 text-[11px] font-black", on ? "bg-accent text-white" : "bg-white/25 text-white")}>{inf.c} · {Math.round(inf.total).toLocaleString("en-US")}</span>}</button>
            <button onClick={() => close(tb)} aria-label="close-tab" className={cx("grid h-6 w-6 shrink-0 place-items-center rounded-full text-base leading-none", on ? "hover:bg-black/10" : "hover:bg-white/20")}>×</button></div>;
        })}</div>
      <button ref={plus} data-new-tab aria-label="new-tab" title="+" onClick={newPage} className="mb-1 ms-1 grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-white/15 text-xl font-black leading-none text-white hover:bg-white/25">+</button>
      {menu && <><div className="fixed inset-0 z-[60]" onClick={() => setMenu(null)} />
        <div className="fixed z-[70] w-48 overflow-hidden rounded-xl border border-line bg-panel text-sm font-bold text-ink shadow-2xl" style={{ left: menu.x, top: menu.y }}>
          <button data-new-pos onClick={newPos} className="block w-full px-4 py-3 text-start hover:bg-accent/10">{t("+ فاتورة بيع جديدة", "+ New sales invoice")}</button>
          <button data-new-page onClick={newPage} className="block w-full px-4 py-3 text-start hover:bg-accent/10">{t("+ صفحة جديدة", "+ New page")}</button></div></>}
    </div>);
}
