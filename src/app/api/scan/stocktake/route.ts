import { NextRequest, NextResponse } from "next/server";
import { API_URL, TIMEOUT_MS } from "@/lib/server";

export const dynamic = "force-dynamic";

/** جرد العربيات من الموبايل: نفس مستند الجرد اللي على الكمبيوتر (فتح · مسح · قفل). */
async function pass(req: NextRequest, method: "GET" | "POST") {
  const t = req.nextUrl.searchParams.get("t") ?? "";
  const action = req.nextUrl.searchParams.get("action") ?? "state";
  const code = req.nextUrl.searchParams.get("code") ?? "";
  try {
    const res = await fetch(
      `${API_URL}/api/v1/scan-bridge/stocktake?t=${encodeURIComponent(t)}&action=${encodeURIComponent(action)}&code=${encodeURIComponent(code)}`,
      { method, cache: "no-store", signal: AbortSignal.timeout(TIMEOUT_MS) });
    const text = await res.text();
    return new NextResponse(text, { status: res.status,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
  } catch {
    return NextResponse.json({ detail: "اللابتوب مش واصل" }, { status: 502 });
  }
}

export async function GET(req: NextRequest) { return pass(req, "GET"); }
export async function POST(req: NextRequest) { return pass(req, "POST"); }
