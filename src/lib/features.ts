"use client";
import { useEffect, useState } from "react";
import { api } from "./api";

/** أعلام البروفايل (features) زي ما الباك إند شايفها. الكاش عشان الشل ما يسألش كل مرة. */
let CACHE: Record<string, boolean> | null = null;
let INFLIGHT: Promise<Record<string, boolean>> | null = null;

export function loadFeatures(): Promise<Record<string, boolean>> {
  if (CACHE) return Promise.resolve(CACHE);
  if (!INFLIGHT) {
    INFLIGHT = api<{ features: Record<string, boolean> }>("features")
      .then((r) => { CACHE = r.features ?? {}; return CACHE; })
      .catch(() => { CACHE = {}; return CACHE as Record<string, boolean>; });
  }
  return INFLIGHT;
}

export function useFeatures() {
  const [f, setF] = useState<Record<string, boolean>>(CACHE ?? {});
  useEffect(() => { loadFeatures().then(setF); }, []);
  return { features: f, enabled: (k: string) => !!f[k], loading: CACHE === null };
}
