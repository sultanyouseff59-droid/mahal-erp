import { NextRequest, NextResponse } from "next/server";
import { API_URL, SESSION_COOKIE, TIMEOUT_MS, cookieOptions, errorText, parseJson, sameOriginClient } from "@/lib/server";

export const dynamic = "force-dynamic";
const H = { "Cache-Control": "no-store" };

export async function POST(req: NextRequest) {
  if (!sameOriginClient(req)) return NextResponse.json({ detail: "Forbidden" }, { status: 403, headers: H });
  const b = await req.json().catch(() => null);
  const u = b?.username, p = b?.password;
  if (typeof u !== "string" || typeof p !== "string" || !u.trim() || !p || u.length > 254 || p.length > 256)
    return NextResponse.json({ detail: "Invalid request" }, { status: 422, headers: H });
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/v1/auth/login`, { method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ username: u, password: p, remember: b?.remember === true ? "true" : "false",
        activity: typeof b?.activity === "string" ? b.activity.slice(0, 40) : "" }).toString(), cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS) });
  } catch { return NextResponse.json({ detail: "Backend unreachable" }, { status: 502, headers: H }); }
  const data = parseJson(await res.text()) as { access_token?: string } | null;
  if (!res.ok) return NextResponse.json({ detail: errorText(data) }, { status: res.status, headers: H });
  const t = data?.access_token;
  if (typeof t !== "string" || !t) return NextResponse.json({ detail: "Unexpected response from the API" }, { status: 502, headers: H });
  const out = NextResponse.json({ ok: true }, { headers: H });
  out.cookies.set(SESSION_COOKIE, t, cookieOptions(b?.remember === true));
  return out;
}
