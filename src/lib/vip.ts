"use client";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
export function useVip() {
  const [vips, setVips] = useState<Record<string, number>>({});
  const load = useCallback(() => { api<any>("settings/vip").then((r) => setVips(r?.vips ?? {})).catch(() => {}); }, []);
  useEffect(() => { load(); }, [load]);
  const save = useCallback(async (v: Record<string, number>) => { const r = await api<any>("settings/vip", { method: "PUT", body: { vips: v } }); setVips(r.vips ?? {}); }, []);
  return { vips, reload: load, save };
}
