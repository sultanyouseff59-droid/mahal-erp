"use client";
/* ستايل كروت الأرقام: لون حر + شفافية + «من غير تلوين»، محفوظ لكل كارت ولكل مستخدم
   في نفس ملف التخطيط (/ui/layout) تحت المفتاح statStyles. */
import { loadLayout, saveLayout } from "@/lib/layouts";

export type StatStyle = { c?: string; a?: number; none?: boolean };
const KEY = "statStyles";
let store: Record<string, StatStyle> = {};
let ready = false;
const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());

export function subscribeStyles(fn: () => void) { subs.add(fn); return () => { subs.delete(fn); }; }
export function getStyles(): Record<string, StatStyle> { return store; }

async function readBlob(): Promise<Record<string, unknown>> {
  try {
    const b = JSON.parse((await loadLayout()) || "{}");
    return b && typeof b === "object" && !Array.isArray(b) ? b : {};
  } catch { return {}; }
}
export async function initStyles() {
  if (ready) return;
  ready = true;
  const b = await readBlob();
  const s = b[KEY];
  store = s && typeof s === "object" ? ({ ...(s as Record<string, StatStyle>) }) : {};
  emit();
}
export async function setStyle(id: string, patch: Partial<StatStyle>) {
  store = { ...store, [id]: { ...(store[id] ?? {}), ...patch } };
  emit();
  const b = await readBlob();
  await saveLayout(JSON.stringify({ ...b, [KEY]: store }));
}
export function tintOf(hex: string, a: number) {
  const h = (hex || "").replace("#", "");
  const n = parseInt(h.length === 3 ? h.split("").map((c) => c + c).join("") : h, 16);
  if (!isFinite(n)) return `rgba(120,130,150,${a})`;
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
}
