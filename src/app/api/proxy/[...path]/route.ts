import { NextRequest, NextResponse } from "next/server";
import { API_URL, SESSION_COOKIE, TIMEOUT_MS, sameOriginClient } from "@/lib/server";

export const dynamic = "force-dynamic";
const BLOCKED = new Set(["auth/login", "auth/change-password"]);
const PATH_OK = /^[A-Za-z0-9_\-/]+(\.xlsx)?$/;

function fail(status: number, detail: string) {
  return NextResponse.json({ detail }, { status, headers: { "Cache-Control": "no-store" } });
}

async function handle(req: NextRequest, ctx: { params: { path: string[] } }) {
  const path = ctx.params.path.join("/");
  if (!PATH_OK.test(path) || path.includes("//") || path.startsWith("/")) return fail(400, "Invalid path");
  if (BLOCKED.has(path)) return fail(404, "Not found");
  const read = req.method === "GET" || req.method === "HEAD";
  if (!read && !sameOriginClient(req)) return fail(403, "Forbidden");
  const token = req.cookies.get(SESSION_COOKIE)?.value;
  if (!token) return fail(401, "Not authenticated");
  const headers: Record<string, string> = { Authorization: `Bearer ${token}`, Accept: "application/json" };
  let body: BodyInit | undefined;
  const ctype = req.headers.get("content-type") ?? "";
  if (!read && ctype.startsWith("multipart/form-data")) {
    body = await req.arrayBuffer() as ArrayBuffer; headers["Content-Type"] = ctype;  // uploads keep their own boundary
  } else if (!read) { body = await req.text(); if (body) headers["Content-Type"] = "application/json"; }
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/v1/${path}${req.nextUrl.search}`, { method: req.method, headers,
      body: body || undefined, cache: "no-store", redirect: "manual", signal: AbortSignal.timeout(TIMEOUT_MS) });
  } catch { return fail(502, "Backend unreachable"); }
  const type = res.headers.get("content-type") ?? "application/json";
  const payload = type.includes("spreadsheetml") ? await res.arrayBuffer() : await res.text();
  const out = new NextResponse(res.status === 204 ? null : payload, { status: res.status,
    headers: { "Content-Type": type, "Cache-Control": "no-store" } });
  if (res.status === 401) out.cookies.delete(SESSION_COOKIE);
  return out;
}
export const GET = handle, POST = handle, PATCH = handle, PUT = handle, DELETE = handle;
