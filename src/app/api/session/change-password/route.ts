import { NextRequest, NextResponse } from "next/server";
import { API_URL, SESSION_COOKIE, TIMEOUT_MS, cookieOptions, errorText, parseJson, sameOriginClient } from "@/lib/server";
export const dynamic = "force-dynamic";
const H = { "Cache-Control": "no-store" };
export async function POST(req: NextRequest) {
  if (!sameOriginClient(req)) return NextResponse.json({ detail: "Forbidden" }, { status: 403, headers: H });
  const token = req.cookies.get(SESSION_COOKIE)?.value;
  if (!token) return NextResponse.json({ detail: "Not authenticated" }, { status: 401, headers: H });
  const b = await req.json().catch(() => null);
  if (typeof b?.current_password !== "string" || typeof b?.new_password !== "string")
    return NextResponse.json({ detail: "Invalid request" }, { status: 422, headers: H });
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/v1/auth/change-password`, { method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ current_password: b.current_password, new_password: b.new_password }),
      cache: "no-store", signal: AbortSignal.timeout(TIMEOUT_MS) });
  } catch { return NextResponse.json({ detail: "Backend unreachable" }, { status: 502, headers: H }); }
  const data = parseJson(await res.text()) as { access_token?: string } | null;
  if (!res.ok) {
    const out = NextResponse.json({ detail: errorText(data) }, { status: res.status, headers: H });
    if (res.status === 401) out.cookies.delete(SESSION_COOKIE);
    return out;
  }
  const t = data?.access_token;
  if (typeof t !== "string" || !t) return NextResponse.json({ detail: "Unexpected response from the API" }, { status: 502, headers: H });
  const out = NextResponse.json({ ok: true }, { headers: H });
  out.cookies.set(SESSION_COOKIE, t, cookieOptions());
  return out;
}
