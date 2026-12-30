"use client";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, friendly } from "./api";
import { applyTheme, loadTheme, saveTheme, themeFor, type Theme, DEFAULT_THEME } from "./theme";

export type Lang = "ar" | "en";
type Me = { id: number; username: string; full_name: string; is_superuser: boolean; permissions: string[]; role_assignments?: { role_code: string }[] };
type Toast = { id: number; text: string; kind: "ok" | "bad" };
type Ctx = {
  lang: Lang; setLang: (l: Lang) => void; t: (ar: string, en: string) => string;
  theme: Theme; setTheme: (t: Theme) => void;
  me: Me | null; can: (p: string) => boolean; reloadMe: () => Promise<void>;
  toast: (text: string, kind?: "ok" | "bad") => void; toasts: Toast[];
  err: (e: unknown) => void;
  lastError: { text: string; at: number } | null; clearError: () => void;
  warehouseId: number | null; setWarehouseId: (n: number) => void; warehouses: { id: number; name: string }[];
  warehousesError: string | null;
  warehousesReady: boolean;
  company: { name: string; currency_code: string } | null;
};
const C = createContext<Ctx>(null as unknown as Ctx);
export const useApp = () => useContext(C);

export function AppProvider({ children, authed }: { children: ReactNode; authed: boolean }) {
  const [lang, setLangS] = useState<Lang>("ar");
  const [theme, setThemeS] = useState<Theme>(DEFAULT_THEME);
  const [me, setMe] = useState<Me | null>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);
  /* آخر رفض من السيرفر — بيفضل مكتوب على الشاشة لحد ما المستخدم يقفله.
     التوست بيطير بعد ثواني، واللي واقف على شاشة مش عارف ليه الزرار مش بيكمّل.
     كل رفض بيمرّ من err() فبيتسجل هنا تلقائيًا، يعني أي شاشة بتاخد السلوك ده من غير كود زيادة. */
  const [lastError, setLastError] = useState<{ text: string; at: number } | null>(null);
  const [warehouses, setWarehouses] = useState<{ id: number; name: string }[]>([]);
  const [warehouseId, setWid] = useState<number | null>(null);
  // ليه مفيش مخزن؟ فرق كبير بين «لسه بيحمّل» و«مالكش صلاحية على المخازن».
  const [warehousesError, setWarehousesError] = useState<string | null>(null);
  // لسه بنقرا المخازن؟ البانر مايظهرش قبل ما القراءة تخلص — كان بيظهر لحظة التحميل
  // على شاشات كتير والمخزن موجود، فيبان كأنه بيكدب.
  const [warehousesReady, setWarehousesReady] = useState(false);
  const [company, setCompany] = useState<Ctx["company"]>(null);

  useEffect(() => {
    // وضع الواجهة بيتقري بعد تسجيل الدخول بس — قبل كده النداء بيرجع 401 ومالوش لازمة.
    if (!authed) return;
    const l = (localStorage.getItem("mam_lang") as Lang) || "ar";
    setLangS(l); document.documentElement.lang = l; document.documentElement.dir = l === "ar" ? "rtl" : "ltr";
    const th = loadTheme(); setThemeS(th); applyTheme(th);
    api<{ mode: string }>("ui/mode").then((r) => {
      const mode = r?.mode === "light" ? "light" : "dark";
      const local = localStorage.getItem("mam_mode") === "light" ? "light" : "dark";
      if (mode !== local) {
        localStorage.setItem("mam_mode", mode);
        const next = themeFor(mode);
        setThemeS(next); applyTheme(next);
        document.documentElement.dataset.mode = mode;
      }
    }).catch(() => {});
  }, []);
  const setLang = useCallback((l: Lang) => {
    setLangS(l); localStorage.setItem("mam_lang", l);
    document.cookie = `mam_lang=${l}; path=/; max-age=31536000; samesite=lax`;
    document.documentElement.lang = l; document.documentElement.dir = l === "ar" ? "rtl" : "ltr";
  }, []);
  const setTheme = useCallback((t: Theme) => { setThemeS(t); saveTheme(t); }, []);
  const t = useCallback((ar: string, en: string) => (lang === "ar" ? ar : en), [lang]);
  const toast = useCallback((text: string, kind: "ok" | "bad" = "ok") => {
    const id = Date.now() + Math.random();
    setToasts((x) => {
      const last = x[x.length - 1];
      if (last && last.text === text && last.kind === kind) return x;
      return [...x, { id, text, kind }];
    });
    setTimeout(() => setToasts((x) => x.filter((i) => i.id !== id)), kind === "bad" ? 7000 : 3500);
  }, []);
  const err = useCallback((e: unknown) => {
    const text = friendly(e);
    toast(text, "bad");
    setLastError({ text, at: Date.now() });
  }, [toast]);
  const clearError = useCallback(() => setLastError(null), []);
  const reloadMe = useCallback(async () => { try { setMe(await api("auth/me")); } catch {} }, []);

  useEffect(() => {
    if (!authed) return;
    reloadMe();
    api("organization/company").then(setCompany).catch(() => {});
    setWarehousesError(null); setWarehousesReady(false);
    api<{ id: number; name: string; is_active: boolean }[]>("organization/warehouses").then((w) => {
      const act = w.filter((x) => x.is_active); setWarehouses(act);
      const saved = Number(localStorage.getItem("mam_wh") || 0);
      setWid(act.find((x) => x.id === saved)?.id ?? act[0]?.id ?? null);
      // فرق بين «مفيش مخزن» و«مش قادر أقرا المخازن»: الأول حالة بيانات، والتاني عطل.
      // البانر كان بيقول «مفيش مخزن مفعّل» على أي فشل قراءة، فيبعت صاحب المعرض يدوّر
      // على مشكلة مش موجودة والمخزن شغال.
      setWarehousesError(act.length ? null : "empty");
      setWarehousesReady(true);
    }).catch((e) => { setWarehousesError("error:" + String((e as any)?.message ?? e)); setWarehousesReady(true); });
  }, [authed, reloadMe]);
  const setWarehouseId = useCallback((n: number) => { setWid(n); localStorage.setItem("mam_wh", String(n)); }, []);
  const can = useCallback((p: string) => !!me && (me.is_superuser || me.permissions.includes(p)), [me]);

  const WH_EN: Record<string, string> = { "المخزن الرئيسي": "Main warehouse", "المخزن": "Warehouse", "المعرض": "Showroom", "الفرع": "Branch", "مخزن الفرع": "Branch warehouse" };
  const whView = useMemo(() => (lang === "en" ? warehouses.map((w) => ({ ...w, name: WH_EN[(w.name ?? "").trim()] ?? w.name })) : warehouses), [lang, warehouses]); // eslint-disable-line react-hooks/exhaustive-deps
  const v = useMemo(() => ({ lang, setLang, t, theme, setTheme, me, can, reloadMe, toast, toasts, err, lastError, clearError, warehouseId, setWarehouseId, warehouses: whView, company, warehousesError, warehousesReady }),
    [lang, setLang, t, theme, setTheme, me, can, reloadMe, toast, toasts, err, lastError, clearError, warehouseId, setWarehouseId, whView, company, warehousesError, warehousesReady]);
  return <C.Provider value={v}>{children}</C.Provider>;
}
