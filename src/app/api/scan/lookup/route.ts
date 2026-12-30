import { NextRequest, NextResponse } from "next/server";
import { API_URL, TIMEOUT_MS } from "@/lib/server";

export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  const t = req.nextUrl.searchParams.get("t") ?? "";
  const code = req.nextUrl.searchParams.get("code") ?? "";
  try {
    const res = await fetch(`${API_URL}/api/v1/scan-bridge/lookup?t=${encodeURIComponent(t)}&code=${encodeURIComponent(code)}`, {
      cache: "no-store", signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    const text = await res.text();
    return new NextResponse(text, { status: res.status, headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
  } catch {
    return NextResponse.json({ detail: "اللابتوب مش واصل" }, { status: 502 });
  }
}
