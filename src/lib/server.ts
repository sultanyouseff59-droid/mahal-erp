import type { NextRequest } from "next/server";

export const SESSION_COOKIE = "mam_session";
export const CLIENT_HEADER = "x-mam-client";
export const API_URL = (process.env.API_INTERNAL_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "");
export const TIMEOUT_MS = 30000;
const MAX_AGE = Number(process.env.SESSION_MAX_AGE_MINUTES ?? "480");
export const SESSION_SECONDS = (Number.isFinite(MAX_AGE) && MAX_AGE > 0 ? MAX_AGE : 480) * 60;
const REMEMBER_SECONDS = 30 * 24 * 3600;

export function cookieOptions(remember = false) {
  return { httpOnly: true, secure: process.env.SESSION_COOKIE_SECURE === "true", sameSite: "lax" as const,
    path: "/", maxAge: remember ? REMEMBER_SECONDS : SESSION_SECONDS };
}

/** CSRF guard for anything that changes state: our own header must be present and the origin must match the host. */
export function sameOriginClient(req: NextRequest): boolean {
  if (req.headers.get(CLIENT_HEADER) !== "web") return false;
  const origin = req.headers.get("origin");
  if (origin) {
    try { if (new URL(origin).host !== req.headers.get("host")) return false; } catch { return false; }
  }
  return true;
}

export function errorText(body: unknown): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) {
      const m = d.map((x) => (x && typeof x === "object" && "msg" in x ? String((x as { msg: unknown }).msg) : "")).filter(Boolean).join("; ");
      if (m) return m;
    }
  }
  return "Request failed";
}

export function parseJson(text: string): unknown { if (!text) return null; try { return JSON.parse(text); } catch { return null; } }
