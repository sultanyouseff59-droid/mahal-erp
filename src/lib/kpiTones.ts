"use client";
// ألوان كروت المؤشر: لكل كارت لونه الخاص، ومحفوظ مع ترتيب الشاشات في نفس صف المستخدم
// (/ui/layout) — بيفضل بعد إعادة التشغيل والتحديث. «رجّع الافتراضي» بيمسح الاختيارات.
import { loadLayout, saveLayout } from "@/lib/layouts";

export type KpiTone = "accent" | "amber" | "red" | "charcoal";
export const KPI_TONES: KpiTone[] = ["accent", "amber", "red", "charcoal"];
const KEY = "kpiTones";

let tones: Record<string, string> = {};
let ready = false;
const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());

export function subscribeTones(fn: () => void) {
  subs.add(fn);
  return () => { subs.delete(fn); };
}
export function getTones(): Record<string, string> { return tones; }

async function readBlob(): Promise<Record<string, unknown>> {
  try {
    const raw = await loadLayout();
    const b = JSON.parse(raw || "{}");
    return b && typeof b === "object" && !Array.isArray(b) ? (b as Record<string, unknown>) : {};
  } catch { return {}; }
}

export async function initTones() {
  if (ready) return;
  ready = true;
  const b = await readBlob();
  const t = b[KEY];
  tones = t && typeof t === "object" ? ({ ...(t as Record<string, string>) }) : {};
  emit();
}

export async function setTone(id: string, tone: string | null) {
  const b = await readBlob();
  const next: Record<string, string> = { ...((b[KEY] as Record<string, string>) || {}) };
  if (tone) next[id] = tone; else delete next[id];
  tones = next;
  emit();
  await saveLayout(JSON.stringify({ ...b, [KEY]: next }));
}

export async function resetTones() {
  const b = await readBlob();
  tones = {};
  emit();
  await saveLayout(JSON.stringify({ ...b, [KEY]: {} }));
}
