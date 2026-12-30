"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

/** One row of the module library, as the server reports it for this company. */
export type ModuleRow = {
  key: string; name_ar: string; name_en: string; description_ar: string | null;
  icon: string | null; functions_ar: string[]; frontend: string | null;
  available: boolean; enabled: boolean; enabled_at: string | null; disabled_at: string | null;
};

/** Nav path -> the module that owns it. A path whose module is off disappears from the menu. */
export const NAV_MODULES: Record<string, string> = {
  "/clothing": "clothing",
  "/cars": "cars",
  "/electronics": "electronics",
  "/restaurants": "restaurants",
  "/furniture": "furniture",
};

let CACHE: ModuleRow[] | null = null;
let INFLIGHT: Promise<ModuleRow[]> | null = null;

export async function loadModules(force = false): Promise<ModuleRow[]> {
  if (!force && CACHE) return CACHE;
  if (!force && INFLIGHT) return INFLIGHT;
  INFLIGHT = api<{ modules: ModuleRow[] }>("modules")
    .then((r) => { CACHE = r.modules ?? []; return CACHE; })
    .catch(() => CACHE ?? [])
    .finally(() => { INFLIGHT = null; });
  return INFLIGHT;
}

export function forgetModules() { CACHE = null; INFLIGHT = null; }

/** نوع النشاط الحالي من الإعداد. حقول نشاط بتظهر لما النوع يكون هو — مش لما الوحدة مفعّلة. */
let TYPE_CACHE: string | null = null;
export function forgetIndustryType() { TYPE_CACHE = null; }
export function useIndustryType(): string {
  const [type, setType] = useState<string>(TYPE_CACHE ?? "");
  useEffect(() => {
    if (TYPE_CACHE) { setType(TYPE_CACHE); return; }
    let live = true;
    api<{ type: string }>("industry")
      .then((r) => { TYPE_CACHE = r.type ?? ""; if (live) setType(TYPE_CACHE ?? ""); })
      .catch(() => {});
    return () => { live = false; };
  }, []);
  return type;
}

/** The library state for the current screen. Starts empty and fills after mount. */
export function useModules() {
  const [rows, setRows] = useState<ModuleRow[]>(CACHE ?? []);
  const [loading, setLoading] = useState(!CACHE);
  useEffect(() => {
    let live = true;
    loadModules().then((r) => { if (live) { setRows(r); setLoading(false); } });
    return () => { live = false; };
  }, []);
  const reload = async () => { const r = await loadModules(true); setRows(r); return r; };
  return { modules: rows, loading, reload, enabled: (key: string) => rows.some((m) => m.key === key && m.enabled) };
}
