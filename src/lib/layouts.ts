"use client";
import { api } from "@/lib/api";

/**
 * The screen arrangement («تخصيص» / F1) lives in the database, one row per user, so it survives a
 * restart, an update and a reinstall. The browser keeps a copy as a cache: a screen always opens at
 * its default arrangement when the server cannot be reached, and the next successful save writes the
 * truth back. Nothing here can break a screen: an unreadable blob is treated as "no arrangement".
 */
const KEY = "mam_arrangement_v1";
let cache: string | null = null;

function fromBrowser(): string {
  if (typeof window === "undefined") return "{}";
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return "{}";
    JSON.parse(raw);
    return raw;
  } catch { return "{}"; }
}

function toBrowser(data: string) {
  try { localStorage.setItem(KEY, data); } catch {}
}

/** The stored arrangement as a JSON string. Never throws. */
export async function loadLayout(): Promise<string> {
  if (cache !== null) return cache;
  try {
    const r = await api<{ data?: string }>("ui/layout");
    const d = r?.data && r.data.trim() ? r.data : "{}";
    try { JSON.parse(d); } catch { cache = fromBrowser(); return cache; }
    cache = d; toBrowser(d);
    return d;
  } catch {
    cache = fromBrowser();
    return cache;
  }
}

/** Write the whole arrangement back. Returns false when the server refused it (the browser copy stays). */
export async function saveLayout(data: string): Promise<boolean> {
  cache = data; toBrowser(data);
  try {
    await api("ui/layout", { method: "PUT", body: { data } });
    return true;
  } catch {
    return false;
  }
}

/** Back to the default arrangement everywhere: the stored row is deleted. */
export async function clearLayout(): Promise<boolean> {
  cache = "{}"; toBrowser("{}");
  try { await api("ui/layout", { method: "DELETE" }); return true; } catch { return false; }
}

export function cachedLayout(): string { return cache ?? "{}"; }
